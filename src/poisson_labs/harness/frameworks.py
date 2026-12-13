"""The framework table: which client an app uses, which instrumentor sees it, and how the
rollout routes it to the gateway.

Each row names packages and copies none of their code. `instrument` names the entry points
Prove's `[capture]` resolves, `packages` the pip requirements that provide them,
`base_url_env` the variables the rollout sets to the gateway's `agent` route, `env` the
variables that turn the framework's own telemetry and cost map off, `model_env` the variables
set to the model the conversation runs on, and `provider` the model host the row's client talks
to (which the setup's `[[hosts]]` must name). A row with a `prepare` hook configures the client
in code instead of through variables: the OpenAI Agents SDK's client and API, and its own trace
exporter taken out, run once when the process is prepared at its first conversation, before the
app is imported. By then Prove's capture has installed the instrumentor's trace processor, so
the hook removes the SDK's own exporter and nothing else: clearing every processor would drop
every step of the agent from the stored conversation. Its `before_episode` applies the client
and the API again before each conversation and does not touch the trace processors.

`detect(repo)` lists the rows whose imports appear in a folder's Python files, in table order.
"""

from __future__ import annotations

import ast
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .keys import SENTINEL

if TYPE_CHECKING:
    from .lifecycle import Session


@dataclass(frozen=True)
class Framework:
    """One row of the table."""

    name: str
    imports: tuple[str, ...]
    instrument: tuple[str, ...]
    packages: tuple[str, ...]
    base_url_env: tuple[str, ...]
    prepare: Callable[[Session], None] | None
    env: Mapping[str, str]
    #: The model host the client talks to: the `[[hosts]]` row that must be present.
    provider: str = "openai"
    #: Variables set to the model the conversation runs on.
    model_env: tuple[str, ...] = ()
    #: Run before each episode, after this row's `prepare` hook.
    before_episode: Callable[[Session], None] | None = None


def _route_openai_agents(session: Session) -> None:
    """The Agents SDK's default client on the gateway's `agent` route with the placeholder key, and
    Chat Completions (the gateway speaks nothing else)."""
    import agents  # type: ignore[import-not-found]
    from openai import AsyncOpenAI

    client = AsyncOpenAI(base_url=session.base_url("agent"), api_key=SENTINEL, max_retries=0)
    agents.set_default_openai_client(client, use_for_tracing=False)
    agents.set_default_openai_api("chat_completions")


def _is_sdk_exporter(processor: object) -> bool:
    """Whether a trace processor is the Agents SDK's own: the batch processor whose exporter
    posts a run's traces to OpenAI."""
    from agents.tracing import processors  # type: ignore[import-not-found]

    batch = getattr(processors, "BatchTraceProcessor", None)
    backend = getattr(processors, "BackendSpanExporter", None)
    if batch is None or backend is None or not isinstance(processor, batch):
        return False
    return isinstance(getattr(processor, "_exporter", None), backend)


def _drop_sdk_exporter() -> None:
    """Take the SDK's own exporter out of the trace processors and leave every other one in.

    The SDK registers its exporter the first time its trace provider is asked for, and offers
    no call that lists what is registered, so the list is read from the provider itself. A
    capture's processor (the instrumentor's, installed before the first conversation) stays.
    A provider that keeps its processors some other way is left as it is: the network guard
    still refuses the exporter's host, and that refusal fails the conversation loudly."""
    import agents
    from agents.tracing import get_trace_provider

    held = getattr(getattr(get_trace_provider(), "_multi_processor", None), "_processors", None)
    if not isinstance(held, (tuple, list)):
        return
    kept = [processor for processor in held if not _is_sdk_exporter(processor)]
    if len(kept) != len(held):
        agents.set_trace_processors(kept)


def _prepare_openai_agents(session: Session) -> None:
    """When the process is prepared, before the app is imported: the client, Chat Completions,
    and the SDK's own exporter taken out, so it never sends the run to OpenAI. Any other trace
    processor is kept: it is how a capture sees the agent's steps."""
    _route_openai_agents(session)
    _drop_sdk_exporter()


FRAMEWORKS: Mapping[str, Framework] = {
    "openai_agents": Framework(
        "openai_agents",
        ("agents",),
        ("openai_agents",),
        ("openinference-instrumentation-openai-agents==2.5.0",),
        (),
        _prepare_openai_agents,
        {},
        model_env=("OPENAI_DEFAULT_MODEL",),
        before_episode=_route_openai_agents,
    ),
    "langchain": Framework(
        "langchain",
        ("langgraph", "langchain", "langchain_openai"),
        ("langchain",),
        ("openinference-instrumentation-langchain==0.1.76",),
        ("OPENAI_BASE_URL",),
        None,
        {"LANGSMITH_TRACING": "false"},
    ),
    "crewai": Framework(
        "crewai",
        ("crewai",),
        ("crewai", "openai"),
        (
            "openinference-instrumentation-crewai==1.1.18",
            "openinference-instrumentation-openai==0.1.61",
        ),
        ("OPENAI_API_BASE", "OPENAI_BASE_URL"),
        None,
        {
            "CREWAI_DISABLE_TELEMETRY": "true",
            "CREWAI_DISABLE_VERSION_CHECK": "true",
            "LITELLM_LOCAL_MODEL_COST_MAP": "True",
        },
        model_env=("MODEL",),
    ),
    "openai": Framework(
        "openai",
        ("openai",),
        ("openai",),
        ("openinference-instrumentation-openai==0.1.61",),
        ("OPENAI_BASE_URL",),
        None,
        {},
    ),
    "anthropic": Framework(
        "anthropic",
        ("anthropic",),
        ("anthropic",),
        ("openinference-instrumentation-anthropic==2.1.7",),
        ("ANTHROPIC_BASE_URL",),
        None,
        {},
        provider="anthropic",
    ),
    "litellm": Framework(
        "litellm",
        ("litellm",),
        ("litellm",),
        ("openinference-instrumentation-litellm==0.1.46",),
        ("OPENAI_API_BASE",),
        None,
        {"LITELLM_LOCAL_MODEL_COST_MAP": "True"},
    ),
}

#: The entry-point group Prove's capture resolves a `[capture] instrument` name in.
INSTRUMENTOR_GROUP = "opentelemetry_instrumentor"


def _distribution(requirement: str) -> str:
    """The distribution a pip requirement names, as pip compares names."""
    name = re.split(r"[<>=!~;\[ ]", requirement.strip(), maxsplit=1)[0]
    return re.sub(r"[-_.]+", "-", name).lower()


def missing_capture(instrument: Sequence[str], packages: Sequence[str] = ()) -> tuple[list[str], list[str]]:
    """The `[capture] instrument` names no installed package provides here, and the pip
    requirements that provide them.

    A requirement is the setup's own (`[capture] packages`) when it names that distribution,
    and the table's pin otherwise. A name the table does not know is given the setup's
    packages whole, or nothing: no requirement is made up. An environment that cannot be read
    names nothing as missing."""
    from importlib import metadata

    try:
        installed = {point.name for point in metadata.entry_points(group=INSTRUMENTOR_GROUP)}
    except Exception:  # noqa: BLE001 - an unreadable environment names nothing
        return [], []
    missing = [name for name in dict.fromkeys(instrument) if name not in installed]
    pins: dict[str, str] = {}
    for row in FRAMEWORKS.values():
        for name, requirement in zip(row.instrument, row.packages, strict=True):
            pins.setdefault(name, requirement)
    own = {_distribution(one): one for one in packages}
    install: list[str] = []
    for name in missing:
        pin = pins.get(name)
        if pin is not None:
            install.append(own.get(_distribution(pin), pin))
        else:
            install += list(packages)
    return missing, list(dict.fromkeys(install))


#: The model hosts: every `[[hosts]]` row with another name is a tool host the rollout
#: redirects to the gateway's `tool` route.
MODEL_HOSTS: frozenset[str] = frozenset(fw.provider for fw in FRAMEWORKS.values())

#: Directories `detect` never enters: an installed environment names every framework.
_SKIPPED_DIRS = frozenset({"__pycache__", "node_modules", "site-packages"})


def imported_names(source: str) -> set[str]:
    """The top-level names `import X` and `from X import` statements in `source` name; a
    relative import names nothing outside the repo."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.partition(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.partition(".")[0])
    return names


def detect(repo: Path) -> tuple[str, ...]:
    """The rows whose `imports` appear in the repo's `.py` files, in table order; hidden
    directories, `__pycache__`, `node_modules` and `site-packages` are not scanned."""
    seen: set[str] = set()
    for root, dirs, files in os.walk(Path(repo)):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in _SKIPPED_DIRS)
        for name in files:
            if name.endswith(".py"):
                try:
                    source = (Path(root) / name).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                seen |= imported_names(source)
    return tuple(name for name, fw in FRAMEWORKS.items() if seen & set(fw.imports))
