"""The rollout for any system, built from its setup file.

`build_rollout(setup_path, repo=None)` is the one call a job's `spec/rollout.py` makes. It
loads the setup (the file names no code folder, so the caller names it; the run records the
folder's `HEAD` as the commit it read) and hands a `GenericApp` to the lifecycle
(`lifecycle.make_rollout`). Building the rollout reads no gateway address, opens no connection
and imports none of the system's code, so a dry run that imports it with no gateway up finds
nothing that can fail for want of one. The process is prepared once, at its first conversation
(the network guard and the placeholder keys, the framework row's variables and the setup's
`[env]`, the tool-host redirects, the framework's `prepare` hook, then the entry module
imported, in that order). The lifecycle drives every conversation: `cfg` checked, the episode opened on the gateway with the call cap, `random`
seeded, the app run, the episode closed, the faults raised, the `Episode` returned.

`GenericApp.run_episode` is the app's side of one conversation: the Agents SDK hook applied
again (the client and the API, never the trace processors), the pinned date and the cell's
extra axes applied and restored, the entry called on the scenario's input inside
`chaos.position("model_call")` (or the simulated customer driving `turn_target` turn by turn,
each inside the position), the tools the span listener saw, and every `metric` rule judged
before the close, whichever rule decides; the listener also keeps each tool span's status and
duration bucket, in end order, as `meta["lab"]["tool_spans"]`: nothing exact, no argument, no
result. `after_close` then judges the outcome from the rules with the close report's
`tool_urls` in the `Sample`, in `[[rule]]` order, and records which rule decided; a raised
conversation is judged by `exception` rules only. What the rollout cannot do is a
`HarnessFault`: an entry that cannot be imported or that raises `ImportError` (`EntryError`),
an Agents SDK app that switched to the Responses API, a judge that cannot decide
(`JudgeError`).

What the gateway's open answer says of a conversation is applied in the app's process: its
pinned date, its `model` (the framework's model variables are set to it, so a model arm's
swap reaches a system that reads its model from a variable) and, in a job that plays a
production conversation again, its `opening`, which takes the place of the scenario's input.

A conversation setup on `[conversation] customer_version = 2` is driven by the version 2
simulated customer: template 2 with the scenario's `steps`, and the marker ending; why each
conversation ended is the sample's `ended`, which the `ended` rule reads, and
`meta["lab"]["ended"]` (None on version 1 and for a call). When the turn target's module is a
file beside the setup (`setup.import_turn_file`), every turn runs that file, imported by its
location before the entry is resolved, and `meta["lab"]["turn_sha256"]` is its digest.

Every reply the agent gave in a conversation reaches the rules as the sample's `replies`, in
order, which the `reply_contains` rule reads; `output` stays the last reply and a call has
none. What the customer was told in each turn, a call's one answer among them, is written to the
row as `meta["lab"]["answers"]` where `[capture] content` keeps text: a reply that the agent's own
code wrote is in no span of a model.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import hashlib
import inspect
import os
import sys
import threading
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Protocol, cast
from urllib.parse import urlsplit

from opentelemetry import trace as otel_trace
from opentelemetry.sdk.trace import SpanLimits, SpanProcessor, TracerProvider
from poisson_prove.chaos import position

import poisson_labs

from . import guard, redirect, seen
from .frameworks import FRAMEWORKS, MODEL_HOSTS, Framework
from .keys import SENTINEL
from .lifecycle import (
    GATEWAY_VARIABLE,
    MODE_VARIABLE,
    AppResult,
    AppWrapper,
    HarnessFault,
    Rollout,
    Session,
    _labelled,
    gateway_url,
    make_rollout,
    process_token,
)
from .rules import JudgeError, decide, judged_score, load_adapter
from .setup import (
    APP_ERROR,
    Rule,
    Scenario,
    Setup,
    SetupError,
    extend_sys_path,
    head_commit,
    import_turn_file,
    load_setup,
    resolve_symbol,
    split_symbol,
)

__all__ = [
    "EntryError",
    "GenericApp",
    "Judge",
    "JudgeError",
    "Judgement",
    "Sample",
    "build_rollout",
]

#: `meta["lab"]["capture_note"]` when no SDK tracer provider exists at the first episode.
NO_PROVIDER = "no tracer provider: tool rules cannot see calls"
#: Printed once when a span arrives with no episode stamp while others of the same episode
#: carry one: a thread pool lost the context.
THREAD_POOL_NOTE = (
    "a span ended with no episode stamp: if a tool offloads work to a "
    "ThreadPoolExecutor, wrap the call in contextvars.copy_context().run(...) "
    "or the work is invisible to the trace"
)
#: The attribute Prove stamps on every span of an episode.
EPISODE_ATTRIBUTES = ("poisson_prove.episode",)
#: The version a row and a recording's manifest carry for a run of this rollout: the package's.
GENERIC_VERSION = poisson_labs.__version__
#: What stands in a kept message where the code folder's path was (no row holds a machine's path).
CODE_FOLDER = "<code folder>"
#: Outcome for an episode the gateway's call cap stopped, when the vocabulary has it.
CALL_CAP = "call_cap"


class EntryError(HarnessFault):
    """The entry point cannot be resolved or called as declared."""


@dataclass(frozen=True)
class Sample:
    """What the rules and judges read of one episode."""

    input: str | Mapping[str, Any]
    output: str | Mapping[str, Any] | None
    expected: str | None
    context: tuple[str, ...]
    tools_called: tuple[str, ...]
    exception: str | None
    scenario: str = ""
    turns: int | None = None
    tool_urls: tuple[str, ...] = ()
    forbidden_tools: tuple[str, ...] = ()
    ended: str | None = None
    #: Every reply the agent gave in a conversation, in order; `output` is the last. Empty
    #: for a call.
    replies: tuple[str, ...] = ()


@dataclass(frozen=True)
class Judgement:
    """What a metric said of one sample: its score, whether the metric itself passed it, the
    metric's and the judge model's names, and what else the metric reported."""

    score: float | None
    passed: bool | None
    metric: str
    model: str | None
    raw: Mapping[str, Any] = field(default_factory=dict)


class Judge(Protocol):
    """What a `metric` rule calls: a metric adapter (`poisson_labs.harness.adapters`)."""

    def judge(self, sample: Sample) -> Judgement: ...

    def requirements(self) -> frozenset[str]: ...


class _Judged:
    """A judgement already made, offered to `decide` as the metric's judge."""

    def __init__(self, judgement: Judgement) -> None:
        self.judgement = judgement

    def judge(self, sample: Sample) -> Judgement:
        return self.judgement

    def requirements(self) -> frozenset[str]:
        return frozenset()


# ---------- the span listener ----------


#: The duration buckets a tool span lands in, each edge in the upper bucket: a span of exactly
#: 0.1 s is `under_1s`.
BUCKETS: tuple[tuple[int, str], ...] = (
    (100_000_000, "under_0.1s"),
    (1_000_000_000, "under_1s"),
    (10_000_000_000, "under_10s"),
    (100_000_000_000, "under_100s"),
)
LONGEST_BUCKET = "100s_or_more"


def span_status(span: Any) -> str:
    """`ok`, `error` or `unknown` from the span's status code (unset is unknown)."""
    code = getattr(getattr(span, "status", None), "status_code", None)
    return {"OK": "ok", "ERROR": "error"}.get(str(getattr(code, "name", "")), "unknown")


def duration_bucket(span: Any) -> str:
    """The bucket the span's duration lands in; the exact duration is not kept."""
    start, end = getattr(span, "start_time", None), getattr(span, "end_time", None)
    if start is None or end is None:
        return LONGEST_BUCKET
    for edge, name in BUCKETS:
        if end - start < edge:
            return name
    return LONGEST_BUCKET


class SpanListener(SpanProcessor):
    """One `SpanProcessor` on the process's SDK tracer provider: per episode, the value of
    `gen_ai.tool.name` or `tool.name` on every span that ends (with the span's status and
    duration bucket, in end order), and the count of spans by `openinference.span.kind` or
    `gen_ai.operation.name`. Nothing else is kept and no exporter is registered."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active = False
        self._tools: list[str] = []
        self._spans: list[dict[str, str]] = []
        self._kinds: dict[str, int] = {}
        self._stamped = False
        self._unstamped = False
        self._warned = False
        self._customer: set[int] = set()
        #: The spans of the last episode that were the agent's own: a span with a kind or a tool
        #: name that the simulated customer's turn did not make.
        self.agent_steps = 0

    def on_start(self, span: Any, parent_context: Any = None) -> None:
        attributes = getattr(span, "attributes", None) or {}
        if is_customer(attributes):
            span_id = getattr(getattr(span, "context", None), "span_id", None)
            with self._lock:
                if self._active and isinstance(span_id, int):
                    self._customer.add(span_id)

    def on_end(self, span: Any) -> None:
        attributes = getattr(span, "attributes", None) or {}
        with self._lock:
            if not self._active:
                return
            name = attributes.get("gen_ai.tool.name") or attributes.get("tool.name")
            kind_ = attributes.get("openinference.span.kind") or attributes.get("gen_ai.operation.name")
            parent = getattr(getattr(span, "parent", None), "span_id", None)
            if (name or kind_) and not is_customer(attributes) and parent not in self._customer:
                self.agent_steps += 1
            if name:
                self._tools.append(str(name))
                self._spans.append(
                    {
                        "tool": str(name),
                        "status": span_status(span),
                        "duration_bucket": duration_bucket(span),
                    }
                )
            kind = attributes.get("openinference.span.kind") or attributes.get(
                "gen_ai.operation.name"
            )
            if kind:
                self._kinds[str(kind)] = self._kinds.get(str(kind), 0) + 1
            if all(attributes.get(name) is None for name in EPISODE_ATTRIBUTES):
                self._unstamped = True
            else:
                self._stamped = True

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True

    def begin(self) -> None:
        with self._lock:
            self._active, self._tools, self._kinds, self._spans = True, [], {}, []
            self._stamped = self._unstamped = False
            self._customer, self.agent_steps = set(), 0

    def end(self) -> tuple[list[str], dict[str, int], list[dict[str, str]]]:
        """The episode's tool names in order, its span counts by kind and its tool spans
        (`tool`, `status`, `duration_bucket`, in end order); stops recording."""
        with self._lock:
            self._active = False
            if self._stamped and self._unstamped and not self._warned:
                self._warned = True
                print(THREAD_POOL_NOTE, file=sys.stderr)
            return list(self._tools), dict(self._kinds), [dict(s) for s in self._spans]


def install_tracer(instrument: Any) -> None:
    """An SDK tracer provider, and the named instrumentors, for a
    process that has none (the rollout called outside a Prove sweep, as `check`'s child calls
    it). A process Prove prepared already has one, and is left as it is. A span keeps every
    attribute: a model call late in a long conversation has more than the SDK keeps by default."""
    if isinstance(otel_trace.get_tracer_provider(), TracerProvider):
        return
    provider = TracerProvider(span_limits=SpanLimits(max_span_attributes=SpanLimits.UNSET))
    otel_trace.set_tracer_provider(provider)
    if not isinstance(otel_trace.get_tracer_provider(), TracerProvider):
        return
    from importlib import metadata

    try:
        points = {point.name: point for point in metadata.entry_points(group="opentelemetry_instrumentor")}
    except Exception:  # noqa: BLE001 - an unreadable environment instruments nothing
        return
    for name in instrument or ():
        point = points.get(name)
        if point is None:
            continue
        try:
            point.load()().instrument(tracer_provider=provider)
        except Exception:  # noqa: BLE001 - as Prove's capture, an instrumentor that fails is passed over
            continue


def sdk_listener() -> SpanListener | None:
    """A listener added to the SDK tracer provider, or None when the process has none."""
    provider = otel_trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        return None
    listener = SpanListener()
    provider.add_span_processor(listener)
    return listener


# ---------- calling the app ----------


def call_entry(fn: Callable[..., Any], *args: Any) -> Any:
    """Call the entry and, when it returns an awaitable, run it to completion on a fresh
    event loop (the current context, the chaos position included, is carried along)."""
    out = fn(*args)
    if inspect.isawaitable(out):

        async def wait() -> Any:
            return await out

        return asyncio.run(wait())
    return out


@dataclass
class Patch:
    """A module attribute rebound for one episode."""

    module: ModuleType
    attr: str

    def swap(self, value: Any) -> Callable[[], None]:
        old = getattr(self.module, self.attr)
        setattr(self.module, self.attr, value)
        return lambda: setattr(self.module, self.attr, old)


def _export(variables: Mapping[str, str]) -> Callable[[], None]:
    """Set the variables, held as the run's own, and return what restores the environment."""
    previous = {name: os.environ.get(name) for name in variables}
    give_back = guard.hold(variables)
    for name, value in variables.items():
        os.environ[name] = value

    def restore() -> None:
        give_back()
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    return restore


#: Where the job asks for the packages of the interpreter that runs the conversations, and the
#: schema of the file written there.
PACKAGES_VARIABLE = "POISSON_LABS_PACKAGES"
PACKAGES_SCHEMA = "poisson.lab.demo_packages/1"


#: The variable that names where the first conversation's captured steps are written down.
FIRST_VARIABLE = "POISSON_LABS_FIRST_CONVERSATION"
#: The model a run on another model than the setup's puts the agent on, as the job names it: the
#: agent's code is imported under it. A run on the setup's own model names none.
AGENT_MODEL_VARIABLE = "POISSON_LABS_AGENT_MODEL"
FIRST_SCHEMA = "poisson.lab.first_conversation/1"
#: The attribute the simulated customer's turn span carries, and the name it carried before,
#: which is written beside it and read as the same thing.
CUSTOMER_ATTRIBUTE = "poisson.simulated_user"
CUSTOMER_ATTRIBUTE_BEFORE = "demo.simulated_user"


def is_customer(attributes: Mapping[str, Any]) -> bool:
    """Whether a span's attributes mark it as the simulated customer's turn, by either name."""
    return bool(attributes.get(CUSTOMER_ATTRIBUTE) or attributes.get(CUSTOMER_ATTRIBUTE_BEFORE))


class NoAgentStep(HarnessFault):
    """The first conversation of a job that asked for the look called the agent's model and
    captured no step of the agent, so no later conversation is run in this process."""


def write_first(agent_steps: int, kinds: Mapping[str, int], agent_calls: int = 0) -> bool:
    """Write down what the first conversation captured, at the path a job names in
    `POISSON_LABS_FIRST_CONVERSATION`: `{schema, agent_steps, agent_calls, span_kinds}`.
    `agent_steps` counts the spans that were the agent's own, the simulated customer's left
    out; `agent_calls` is how many times the conversation called the agent's model, as the
    gateway counted them in its close report; `span_kinds` is every span by kind, the
    customer's included. True when this call wrote the file; a job that names none gets no
    file, and a file already there is left as it is."""
    import json
    import tempfile

    path = os.environ.get(FIRST_VARIABLE)
    if not path or os.path.lexists(path):
        return False
    document = {"schema": FIRST_SCHEMA, "agent_steps": int(agent_steps), "agent_calls": int(agent_calls),
                "span_kinds": dict(sorted(kinds.items()))}
    try:
        handle, held = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".first.")
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(document, out, indent=2)
            out.write("\n")
        os.replace(held, path)
    except OSError:
        return False
    return True


def write_packages() -> None:
    """Write down, once, every distribution installed in this interpreter, the one the
    conversations run in: `{schema, python, packages: {name: version}}`, at the path the job
    names in `POISSON_LABS_PACKAGES`. A job that names none gets no file, a file already there is
    left as it is, and a file that cannot be written stops no conversation."""
    import json
    import platform
    import tempfile
    from importlib import metadata

    path = os.environ.get(PACKAGES_VARIABLE)
    if not path or os.path.lexists(path):
        return
    try:
        packages: dict[str, str] = {}
        for dist in metadata.distributions():
            name = dist.metadata["Name"]
            if isinstance(name, str) and name and name not in packages:
                packages[name] = str(dist.version)
        document = {"schema": PACKAGES_SCHEMA, "python": platform.python_version(), "packages": dict(sorted(packages.items()))}
        handle, held = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".packages.")
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(document, out, indent=2)
            out.write("\n")
        os.replace(held, path)
    except Exception:  # noqa: BLE001, S110 - the list is a record beside the run, never a reason to stop one
        pass


def _kept(text: str, most: str | int) -> str:
    """A text as the capture keeps one: whole, or its first `max_observation_bytes`."""
    return text if not isinstance(most, int) else text.encode("utf-8")[:most].decode("utf-8", "ignore")


@dataclass
class _Raw:
    """What one episode produced, before the close report arrives."""

    scenario: Scenario
    axes: dict[str, Any] = field(default_factory=dict)
    given: str | Mapping[str, Any] = ""
    output: str | Mapping[str, Any] | None = None
    error: BaseException | None = None
    turns: int | None = None
    tools: tuple[str, ...] = ()
    kinds: Mapping[str, int] = field(default_factory=dict)
    spans: list[dict[str, str]] = field(default_factory=list)
    judgements: list[dict[str, Any]] = field(default_factory=list)
    judged: dict[str, Judgement] = field(default_factory=dict)
    ended: str | None = None
    replies: tuple[str, ...] = ()
    #: What the customer was told, one text for each of the agent's turns: what the entry point
    #: gave back, whether a model wrote it or the agent's own code did.
    answers: tuple[str, ...] = ()
    #: The spans of the conversation that were the agent's own, as the listener counted them.
    agent_steps: int = 0
    #: The condition the conversation ran under and the date it was given: its rules are judged
    #: under both.
    cfg: Mapping[str, Any] = field(default_factory=dict)
    pinned_date: str = ""


class GenericApp(AppWrapper):
    """The app of one setup file, driven by the lifecycle."""

    WRAPPER_VERSION = GENERIC_VERSION
    #: The turns a conversation runs before its customer's marker may end it: none in a run.
    at_least = 0

    def __init__(self, setup: Setup, setup_sha256: str) -> None:
        self.setup = setup
        self.setup_sha256 = setup_sha256
        self.framework: Framework = FRAMEWORKS[setup.model.client]
        conversation = setup.conversation
        # The lifecycle reads a wrapper's declarations as class attributes; one runtime serves
        # any setup, so it declares them per instance.
        self.APP = setup.system  # type: ignore[misc]
        turns = setup.sweep.t_unit == "turns" and conversation is not None
        horizon = conversation.horizon if turns and conversation else setup.sweep.horizon
        self.HORIZON = horizon  # type: ignore[misc]
        self.T_UNIT = "turns" if setup.sweep.t_unit == "turns" else "model_calls"  # type: ignore[misc]
        self.OUTCOMES = setup.outcomes.vocabulary  # type: ignore[misc]
        self.CFG_KEYS = frozenset({"scenario", *setup.extra_axes})  # type: ignore[misc]
        self.SCENARIOS = {card.id: card for card in setup.scenarios}  # type: ignore[misc]
        self.KEY_VARS = ("ANTHROPIC_API_KEY", *(host.env for host in setup.hosts))  # type: ignore[misc]
        self.MODEL = setup.model.requested  # type: ignore[misc]
        # The row names the system by its id, the same on every machine, never by a path.
        self.SYSTEM_ID = str(setup.system.id)  # type: ignore[misc]
        self.COMMIT = head_commit(setup.repo)  # type: ignore[misc]
        self.ENV: dict[str, str] = {}  # type: ignore[misc]
        self.routed_for: str | None = None
        self.entry: Callable[..., Any] | None = None
        self.custom: dict[str, Callable[..., Any]] = {}
        self.date_patches: list[Patch] = []
        self.axis_patches: dict[str, Patch] = {}
        self.listener: SpanListener | None = None
        self.listener_taken = False
        self._pending: _Raw | None = None
        self.turn_sha256: str | None = None
        self._prepared = False
        self._prepare_fault: BaseException | None = None
        self._prepare_lock = threading.Lock()
        self._first_seen = False
        self._no_agent_step: NoAgentStep | None = None

    # ----- step 1: once per process, at its first conversation -----

    def prepare(self) -> None:
        """Prepare the process the first time a conversation runs in it, and never again: a
        forked child starts prepared, as its parent was. A process that could not be prepared
        is not prepared a second time; each of its conversations raises what the first met."""
        with self._prepare_lock:
            if self._no_agent_step is not None:
                raise self._no_agent_step
            if self._prepared:
                return
            if self._prepare_fault is not None:
                raise self._prepare_fault
            # The watch goes on first: what is loaded before it is on is not seen.
            seen.start()
            # Outside a Prove sweep, with no SDK tracer provider, the harness installs one and the
            # instrumentors the setup's `[capture] instrument` names, as Prove does for a sweep.
            install_tracer(self.setup.capture.instrument)
            if not os.environ.get(GATEWAY_VARIABLE):
                # No gateway named yet (`rollout.prepare` called before a conversation is set
                # up): the guard and the placeholder keys now, the rest at the first conversation.
                guard.prepare_process(self.KEY_VARS)
                return
            try:
                self.prepare_process()
            except BaseException as fault:
                self._prepare_fault = fault
                raise
            self._prepared = True
            write_packages()

    def prepare_process(self) -> None:
        """Guard, keys, variables, redirects, the framework hook, then the entry import. The
        gateway's address is read here, when a conversation is about to run, and not before.
        The model variables carry the run's model before anything of the agent's is imported: a
        module that picks its options by the name picks them for the model that answers."""
        setup, framework = self.setup, self.framework
        model = os.environ.get(AGENT_MODEL_VARIABLE) or setup.model.requested
        gateway = gateway_url()
        session = Session(
            gateway=gateway,
            proc=process_token(),
            mode=os.environ.get(MODE_VARIABLE, ""),
            scenario=None,
            pinned_date="",
        )
        guard.prepare_process(self.KEY_VARS)
        variables: dict[str, str] = dict(setup.env)
        variables.update(framework.env)
        if setup.model.model_env:
            variables[setup.model.model_env] = model
        for name in framework.model_env:
            variables[name] = model
        self.ENV = variables  # type: ignore[misc]
        _export(variables)
        self._route(session)
        if framework.prepare is not None:
            framework.prepare(session)
        extend_sys_path(setup, setup.repo)
        guard.hold_env_files()
        self._import_turn_file()
        self.entry = self._import_entry()
        seen.entry_from(split_symbol(self._entry_ref())[0])
        for rule in setup.rules:
            if rule.when == "custom" and rule.target and rule.target not in self.custom:
                self.custom[rule.target] = self._import_judge(rule.target)
        self.date_patches = [
            self._import_patch("[pin] date_symbols", ref) for ref in setup.pin.date_symbols
        ]
        for name in setup.extra_axes:
            apply = setup.axes[name].apply or {}
            if "symbol" in apply:
                self.axis_patches[name] = self._import_patch(
                    f"[axes.{name}] apply", apply["symbol"]
                )

    def _route(self, session: Session) -> None:
        """Point this process at the gateway under its own token: the framework's base-address
        variables at the `agent` route, and each tool host's name at its `tool` route."""
        for name in self.framework.base_url_env:
            self.ENV[name] = agent_route(session, self.framework.provider)  # type: ignore[index]
        _export({name: self.ENV[name] for name in self.framework.base_url_env})
        table = {}
        for host in self.setup.hosts:
            hostname = (urlsplit(host.url).hostname or "").lower()
            if host.name not in MODEL_HOSTS and hostname:
                table[hostname] = session.tool_url(host.name)
        if table:
            redirect.redirect_requests(table)
            redirect.redirect_httpx(table)
        self.routed_for = session.proc

    def episode_env(self, session: Session) -> Mapping[str, str]:
        """The process's variables for one conversation. A forked child has a token of its
        own, so its routes are pointed again; the model variables carry the model the gateway
        says the agent runs on, which is the setup's own but under a model arm."""
        if session.proc != self.routed_for:
            self._route(session)
        variables = dict(self.ENV)
        model = session.model or self.setup.model.requested
        if self.setup.model.model_env:
            variables[self.setup.model.model_env] = model
        for name in self.framework.model_env:
            variables[name] = model
        return variables

    def _placeless(self, text: str) -> str:
        """`text` without the code folder's path or the setup folder's: no row, tape or kept
        log line holds a machine's path."""
        folders = {str(self.setup.repo)}
        if self.setup.directory is not None:
            folders.add(str(self.setup.directory))
        for folder in sorted(folders, key=len, reverse=True):
            text = text.replace(folder, CODE_FOLDER)
        return text

    def _entry_ref(self) -> str:
        setup = self.setup
        if setup.entry.kind == "call" and setup.entry.target:
            return setup.entry.target
        if setup.conversation is not None:
            return setup.conversation.turn_target
        raise EntryError("the setup names no entry point")

    def _import_entry(self) -> Callable[..., Any]:
        ref = self._entry_ref()
        try:
            fn = resolve_symbol(ref)
        except HarnessFault:
            raise
        except Exception as exc:
            raise EntryError(
                self._placeless(f"the entry point {ref} cannot be imported: {type(exc).__name__}: {exc}")
            ) from exc
        if not callable(fn):
            raise EntryError(f"the entry point {ref} is not callable")
        return cast(Callable[..., Any], fn)

    def _import_turn_file(self) -> None:
        """The turn module from its file beside the setup, when there is one, registered under
        its name before the entry is resolved; its digest is recorded on every episode."""
        try:
            where = import_turn_file(self.setup)
        except HarnessFault:
            raise
        except Exception as exc:
            raise EntryError(
                self._placeless(
                    f"the entry point {self._entry_ref()} cannot be imported: {type(exc).__name__}: {exc}"
                )
            ) from exc
        if where is not None:
            self.turn_sha256 = hashlib.sha256(where.read_bytes()).hexdigest()

    def _import_judge(self, ref: str) -> Callable[..., Any]:
        try:
            fn = resolve_symbol(ref)
        except HarnessFault:
            raise
        except Exception as exc:
            raise JudgeError(
                self._placeless(f"the custom judge {ref} cannot be imported: {type(exc).__name__}: {exc}")
            ) from exc
        if not callable(fn):
            raise JudgeError(f"the custom judge {ref} is not callable")
        return cast(Callable[..., Any], fn)

    def _import_patch(self, where: str, ref: str) -> Patch:
        """The module and attribute a `[pin]` date symbol or an axis symbol names, imported."""
        module_name, attr = split_symbol(ref)
        if "." in attr:
            raise SetupError(f"{where}: {ref} must name a module attribute, not a path")
        try:
            resolve_symbol(ref)
        except HarnessFault:
            raise
        except Exception as exc:
            raise SetupError(
                self._placeless(f"{where}: {ref} cannot be imported: {type(exc).__name__}: {exc}")
            ) from exc
        return Patch(sys.modules[module_name], attr)

    # ----- the episode -----

    def pin_date(self, date: str) -> None:
        """Nothing to keep: the episode reads the pinned date from its session and patches the
        date symbols around the entry call, restoring them after."""
        return None

    def _take_listener(self) -> SpanListener | None:
        if not self.listener_taken:
            self.listener_taken = True
            self.listener = sdk_listener()
        return self.listener

    def _check_responses_api(self) -> None:
        """An Agents SDK app that called `set_default_openai_api("responses")` after the
        hook cannot run here: the gateway speaks Chat Completions only."""
        if self.framework.name != "openai_agents":
            return
        try:
            from agents.models import _openai_shared  # type: ignore[import-not-found]
        except ImportError:
            return
        responses_by_default = getattr(_openai_shared, "get_use_responses_by_default", None)
        if responses_by_default is not None and responses_by_default():
            raise EntryError(
                'the app calls set_default_openai_api("responses") after the '
                "rollout's hook; the gateway speaks Chat Completions only, so this "
                "agent cannot run here"
            )

    @contextlib.contextmanager
    def _applied(self, cfg: Mapping[str, Any], pinned_date: str) -> Iterator[None]:
        """The pinned date on every date symbol and each extra axis on its variable or symbol,
        for the episode and again for its outcome rules, restored after in reverse order."""
        setup = self.setup
        shown = date.fromisoformat(pinned_date).strftime(setup.pin.date_format)
        undo: list[Callable[[], None]] = []
        try:
            for patch in self.date_patches:
                undo.append(patch.swap(lambda *args, _shown=shown, **kwargs: _shown))
            for name in setup.extra_axes:
                value = cfg[name]
                apply = setup.axes[name].apply or {}
                if "env" in apply:
                    undo.append(_export({apply["env"]: str(value)}))
                else:
                    undo.append(self.axis_patches[name].swap(value))
            yield
        finally:
            for restore in reversed(undo):
                restore()

    def run_episode(self, cfg: Mapping[str, Any], seed: int, session: Session) -> AppResult:
        """One conversation of the system: the entry called, or the customer's turns driven,
        with what the open answer said applied; then every `metric` rule judged."""
        setup = self.setup
        card = self.SCENARIOS[str(cfg["scenario"])]
        self._check_responses_api()
        if self.framework.before_episode is not None:
            self.framework.before_episode(session)
        listener = self._take_listener()
        # A played customer's first line takes the place of the scenario's input.
        given: str | Mapping[str, Any] = card.input if session.opening is None else session.opening
        raw = _Raw(card, axes={name: cfg[name] for name in setup.extra_axes}, given=given, cfg=dict(cfg),
                   pinned_date=session.pinned_date)
        with self._applied(cfg, session.pinned_date):
            if listener is not None:
                listener.begin()
            try:
                if setup.entry.kind == "call":
                    raw.output = self._call(given)
                    # A dict or an object is no reply in words: its text is the lab's own of it.
                    if setup.entry.result_kind == "str":
                        raw.answers = (str(raw.output or ""),)
                else:
                    raw.output, raw.turns = self._converse(card, session, raw)
            except HarnessFault:
                raise
            except ImportError as exc:
                raise EntryError(self._placeless(f"the entry point raised {type(exc).__name__}: {exc}")) from exc
            except Exception as exc:
                raw.error = exc
                raw.answers = (*raw.answers, "")          # the turn that raised told the customer nothing
            finally:
                if listener is not None:
                    tools, kinds, spans = listener.end()
                    raw.tools, raw.kinds, raw.spans = tuple(tools), kinds, spans
                    raw.agent_steps = listener.agent_steps
        if raw.error is None:
            self._judge_metrics(raw, session)
        self._pending = raw
        if setup.sweep.t_unit == "turns":
            return AppResult(setup.outcomes.default, float(raw.turns or 0))
        return AppResult(setup.outcomes.default, 0.0, t_from="agent_calls")

    def _look_at_the_first(self, raw: _Raw, closed: Mapping[str, Any]) -> None:
        """For a job that names `POISSON_LABS_FIRST_CONVERSATION`: write down what the first
        conversation captured, once the gateway has closed it and said how many times it called
        the agent's model. The first conversation is the first that ran to its end, or the first
        that raised after it had called the agent's model: that one was paid for as any other,
        and what it captured says as much. One that raised before any call of that model shows
        nothing of the capture, and the look waits for the next. When the conversation called
        the model and still captured no step of the agent, it is still returned as it came out,
        and every later one in this process raises `NoAgentStep` before it asks anything of a
        model: a run whose agent is not captured decides nothing a tool rule or a reach reads,
        and is not worth paying for. An agent that called no model has nothing a capture of its
        model's client could have seen, so its job runs on."""
        if self._first_seen or not os.environ.get(FIRST_VARIABLE):
            return
        calls = (closed.get("calls_by_ns") or {}).get("agent") or 0
        if raw.error is not None and calls <= 0:
            return
        self._first_seen = True
        if write_first(raw.agent_steps, raw.kinds, calls) and raw.agent_steps == 0 and calls > 0:
            self._no_agent_step = NoAgentStep(
                "the first conversation called the agent's model and captured no step of the agent, "
                "so no later conversation is run"
            )

    def _call(self, said: str | Mapping[str, Any]) -> str | Mapping[str, Any] | None:
        assert self.entry is not None
        given: Any = copy.deepcopy(said) if isinstance(said, Mapping) else said
        with position("model_call"):
            result = call_entry(self.entry, given)
        kind = self.setup.entry.result_kind
        if kind == "dict":
            if not isinstance(result, Mapping):
                raise EntryError(
                    f"the entry point returned {type(result).__name__}, not the "
                    f"dict its result_kind declares"
                )
            return dict(result)
        if kind == "object":
            return str(result)
        if result is None or isinstance(result, str):
            return result
        return str(result)

    def _converse(self, card: Scenario, session: Session, raw: _Raw) -> tuple[str, int]:
        """The harness's simulated customer drives `turn_target` from the card's persona,
        goal and facts; `history` is the conversation from the agent's side; the customer
        turns completed are `t`. On version 2 the customer also has the card's steps, ends on
        its marker, and says why in `raw.ended`."""
        from .simuser import Card, converse

        conversation = self.setup.conversation
        assert conversation is not None and self.entry is not None
        entry = self.entry
        history: list[dict[str, str]] = []
        last = [""]

        def agent_turn(turn: int, message: str) -> str:
            with position("model_call"):
                reply = call_entry(entry, [dict(m) for m in history], message)
            text = "" if reply is None else str(reply)
            history.append({"role": "user", "content": message})
            history.append({"role": "assistant", "content": text})
            last[0] = text
            return text

        prompt_card = Card(
            id=card.id,
            persona=card.persona or "",
            goal=card.goal or "",
            facts=dict(card.facts),
            opening=str(raw.given),
            max_turns=conversation.horizon,
            expect={},
            sha256=self.setup_sha256,
            steps=tuple(card.steps),
        )
        try:
            outcome = converse(
                prompt_card,
                agent_turn,
                user_base_url=session.base_url("user"),
                model=conversation.simuser_model,
                ending="marker" if conversation.customer_version == 2 else "done",
                at_least=self.at_least,
            )
        except BaseException:
            raw.turns = len(history) // 2
            raise
        finally:
            raw.replies = raw.answers = tuple(m["content"] for m in history if m["role"] == "assistant")
        raw.ended = outcome.ended
        return last[0], outcome.t

    def _judge_metrics(self, raw: _Raw, session: Session) -> None:
        """Every `metric` rule judged, before the close, whatever rule decides."""
        rules = [rule for rule in self.setup.rules if rule.when == "metric"]
        if not rules:
            return
        card = raw.scenario
        sample = Sample(
            input=raw.given,
            output=raw.output,
            expected=card.expected,
            context=card.context,
            tools_called=raw.tools,
            exception=None,
            scenario=card.id,
            turns=raw.turns,
            forbidden_tools=card.forbidden_tools,
        )
        judge_url = f"{session.gateway.rstrip('/')}/p/{session.proc}/judge/v1"
        for rule in rules:
            judgement = _judge_metric(rule, sample, judge_url)
            raw.judged[str(rule.metric)] = judgement
            raw.judgements.append(
                {
                    "score": judgement.score,
                    "passed": judgement.passed,
                    "metric": judgement.metric,
                    "model": judgement.model,
                    "raw": dict(judgement.raw),
                }
            )

    def after_close(self, result: AppResult, closed: Mapping[str, Any]) -> AppResult:
        """The outcome from the rules, now that the close report's `tool_urls` are known. The
        conversation's date is applied while they are judged, as it was while it ran: a rule of
        the system's own that asks what day it is gets the conversation's day, on any replay."""
        raw, self._pending = self._pending, None
        if raw is None:
            raise HarnessFault("the close report arrived for an episode that did not run")
        self._look_at_the_first(raw, closed)
        setup, card = self.setup, raw.scenario
        meta: dict[str, Any] = {
            "setup_sha256": self.setup_sha256,
            "axes": dict(raw.axes),
            "tools_called": list(raw.tools),
            "tool_spans": list(raw.spans),
            "span_kinds": dict(raw.kinds),
            "judgements": list(raw.judgements),
            "framework": setup.model.client,
            "rule": None,
            "ended": raw.ended,
            "turn_sha256": self.turn_sha256,
        }
        if raw.answers and setup.capture.content:
            meta["answers"] = [_kept(text, setup.capture.max_observation_bytes) for text in raw.answers]
        if closed.get("call_capped"):
            if CALL_CAP in self.OUTCOMES:
                outcome = CALL_CAP
            else:
                outcome = APP_ERROR
                meta["error"] = {
                    "type": "CallCap",
                    "message": f"the gateway refused an agent call past the "
                    f"episode's call cap of {self.HORIZON}",
                }
        else:
            sample = Sample(
                input=raw.given,
                output=None if raw.error is not None else raw.output,
                expected=card.expected,
                context=card.context,
                tools_called=raw.tools,
                exception=type(raw.error).__name__ if raw.error is not None else None,
                scenario=card.id,
                turns=raw.turns,
                tool_urls=tuple(str(url) for url in closed.get("tool_urls") or ()),
                forbidden_tools=card.forbidden_tools,
                ended=raw.ended,
                replies=raw.replies,
            )
            with self._applied(raw.cfg, raw.pinned_date):
                outcome, index = decide(
                    setup.rules,
                    sample,
                    judges={k: _Judged(v) for k, v in raw.judged.items()},
                    custom=self.custom,
                    default=APP_ERROR if raw.error is not None else setup.outcomes.default,
                )
            meta["rule"] = index
            if raw.error is not None:
                meta["error"] = {k: self._placeless(v) for k, v in _labelled(raw.error).items()}
        if self.listener is None:
            meta["capture_note"] = NO_PROVIDER
        return AppResult(outcome, result.t, meta=meta, t_from=result.t_from)


def agent_route(session: Session, provider: str) -> str:
    """The gateway's `agent` route as the provider's SDK expects its base URL: with `/v1`
    for the OpenAI-style clients, without it for Anthropic's (which appends `/v1/messages`)."""
    if provider == "anthropic":
        return f"{session.gateway.rstrip('/')}/p/{session.proc}/agent"
    return session.base_url("agent")


def _judge_metric(rule: Rule, sample: Sample, judge_url: str) -> Judgement:
    try:
        adapter_class = load_adapter(rule.adapter)
    except Exception as exc:
        raise JudgeError(
            f"the metric {rule.metric} needs the adapter {rule.adapter}, which is not "
            f"installed (install poisson-labs[{rule.adapter}])"
        ) from exc
    try:
        adapter = adapter_class(
            rule.metric,
            model=rule.model,
            gateway_judge_url=judge_url,
            sentinel=SENTINEL,
            params=dict(rule.params),
            cut=rule.cut,
            below=rule.below,
        )
        judgement = adapter.judge(sample)
    except JudgeError:
        raise
    except Exception as exc:
        raise JudgeError(f"the metric {rule.metric} raised {type(exc).__name__}: {exc}") from exc
    judged_score(judgement, str(rule.metric))
    return Judgement(
        score=float(judgement.score),
        passed=judgement.passed,
        metric=str(judgement.metric),
        model=judgement.model,
        raw=dict(judgement.raw or {}),
    )


def build_rollout(setup_path: Path, *, repo: Path | None = None) -> Rollout:
    """The rollout for the setup at `setup_path`: the lifecycle's `rollout(cfg, seed)`, which
    prepares the process at its first conversation. Nothing here reads the gateway's address,
    so the rollout is built the same with none named. `repo` is the code folder, given as
    `load_setup` takes it: a setup kept outside its code folder names the folder here, and the
    run records the folder's `HEAD` as the commit it read."""
    path = Path(setup_path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    setup = load_setup(path, repo=repo, cap_typed=False)
    if setup.cap is None:
        # A proposed file whose cap nobody has typed yet: the rollout is built, so a plan can be
        # made on it, and its first conversation refuses as the file's own reading does.
        def no_cap(cfg: Mapping[str, Any], seed: int) -> Any:
            load_setup(path, repo=repo)
            raise SetupError("[cap] usd: missing; the most one run may spend in US dollars")

        return no_cap
    return make_rollout(GenericApp(setup, digest))
