"""The OpenAI Agents SDK row's `prepare` hook and the capture's trace processor.

The process is prepared at its first conversation. By then Prove's capture has installed the
Agents SDK instrumentor, whose trace processor is how every step of the agent (its model calls,
its tools, its handoffs) reaches the stored row. The hook has two promises to keep at once: the
SDK's own exporter, which would send the run to OpenAI, is not left installed; and a processor
somebody else installed is.

Each test runs the hook in a child process. The first three use a stand-in `agents` package with
the shape of the SDK's tracing module (a provider that registers the SDK's own batch processor
at first use, `set_trace_processors`, `add_trace_processor`). The last runs the real SDK and the
real instrumentor, which the lane installs (the folder's README); a missing one is its failure.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import f11_support as s

pytestmark = pytest.mark.unit

STAND_IN = {
    "agents/__init__.py": '''
from .tracing import add_trace_processor, set_trace_processors

CLIENT = {"client": None, "api": None, "use_for_tracing": None}


def set_default_openai_client(client, use_for_tracing=True):
    CLIENT.update(client=client, use_for_tracing=use_for_tracing)


def set_default_openai_api(api):
    CLIENT["api"] = api
''',
    "agents/tracing/__init__.py": '''
from .setup import get_trace_provider


def add_trace_processor(span_processor):
    get_trace_provider().register_processor(span_processor)


def set_trace_processors(processors):
    get_trace_provider().set_processors(processors)
''',
    "agents/tracing/setup.py": '''
GLOBAL_TRACE_PROVIDER = None


def get_trace_provider():
    global GLOBAL_TRACE_PROVIDER
    if GLOBAL_TRACE_PROVIDER is None:
        from .processors import default_processor
        from .provider import DefaultTraceProvider

        provider = DefaultTraceProvider()
        provider.register_processor(default_processor())
        GLOBAL_TRACE_PROVIDER = provider
    return GLOBAL_TRACE_PROVIDER
''',
    "agents/tracing/provider.py": '''
class SynchronousMultiTracingProcessor:
    def __init__(self):
        self._processors = ()

    def add_tracing_processor(self, tracing_processor):
        self._processors += (tracing_processor,)

    def set_processors(self, processors):
        self._processors = tuple(processors)


class DefaultTraceProvider:
    def __init__(self):
        self._multi_processor = SynchronousMultiTracingProcessor()

    def register_processor(self, processor):
        self._multi_processor.add_tracing_processor(processor)

    def set_processors(self, processors):
        self._multi_processor.set_processors(processors)
''',
    "agents/tracing/processors.py": '''
class BackendSpanExporter:
    """The SDK's own exporter: it posts a run's traces to OpenAI."""


class BatchTraceProcessor:
    def __init__(self, exporter):
        self._exporter = exporter


_global_processor = None


def default_processor():
    global _global_processor
    if _global_processor is None:
        _global_processor = BatchTraceProcessor(BackendSpanExporter())
    return _global_processor
''',
}

# what the last test imports, and the distribution that brings each
REAL_SDK = {"agents": "openai-agents", "openinference.instrumentation.openai_agents": "openinference-instrumentation-openai-agents"}

HOOK = '''
import json, sys

import agents
from agents.tracing import get_trace_provider
from agents.tracing.processors import BackendSpanExporter, BatchTraceProcessor

from poisson_labs.harness.frameworks import FRAMEWORKS
from poisson_labs.harness.lifecycle import Session


class Capture:
    """What a capture installs: a trace processor of its own."""

    def on_trace_start(self, trace): pass
    def on_trace_end(self, trace): pass
    def on_span_start(self, span): pass
    def on_span_end(self, span): pass
    def shutdown(self): pass
    def force_flush(self): pass


def held():
    return list(get_trace_provider()._multi_processor._processors)


def sdk_exporters():
    return [p for p in held() if isinstance(p, BatchTraceProcessor) and isinstance(getattr(p, "_exporter", None), BackendSpanExporter)]


how = sys.argv[1]
get_trace_provider()                      # the SDK registers its own exporter at first use
assert len(sdk_exporters()) == 1, held()
capture = None
if how == "exclusive":                    # the instrumentor's default: its processor, alone
    capture = Capture()
    agents.set_trace_processors([capture])
elif how == "added":                      # a processor added beside the SDK's own
    capture = Capture()
    agents.add_trace_processor(capture)
elif how == "instrumentor":               # the real instrumentor, as Prove's capture installs it
    from openinference.instrumentation.openai_agents import OpenAIAgentsInstrumentor

    OpenAIAgentsInstrumentor().instrument()
    assert len(held()) == 1, held()
    capture = held()[0]
row = FRAMEWORKS["openai_agents"]
session = Session(gateway="http://127.0.0.1:9", proc="p1", mode="record", scenario=None, pinned_date="")
said = {}
row.prepare(session)
said["after_prepare"] = {"capture": capture in held(), "sdk": len(sdk_exporters()), "count": len(held())}
row.before_episode(session)
said["after_episode_hook"] = {"capture": capture in held(), "sdk": len(sdk_exporters()), "count": len(held())}
print(json.dumps(said), flush=True)
'''


def hook_in_a_child(tmp_path: Path, how: str, *, stand_in: bool) -> dict:
    """Run the row's hooks in a child process, the way the first conversation does, after a
    capture installed its processor `how`; give back what the SDK's provider then held."""
    site = tmp_path / "site"
    if stand_in:
        for name, text in STAND_IN.items():
            path = site / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text.lstrip("\n"), encoding="utf-8")
    script = tmp_path / "hook.py"
    script.write_text(HOOK, encoding="utf-8")
    found = str(Path(s.lab().__file__).resolve().parents[1])
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(site), found] if stand_in else [found]), "PYTHONDONTWRITEBYTECODE": "1"}
    ran = subprocess.run([sys.executable, str(script), how], cwd=str(tmp_path), env=env, capture_output=True, text=True, timeout=120,
                         stdin=subprocess.DEVNULL)
    assert ran.returncode == 0, (ran.stdout, ran.stderr[-2000:])
    lines = [json.loads(line) for line in ran.stdout.splitlines() if line.startswith("{")]
    assert len(lines) == 1, ran.stdout
    return lines[0]


@pytest.mark.parametrize("how", ["exclusive", "added"])
def test_f11_the_agents_hook_keeps_a_processor_the_capture_installed(tmp_path: Path, how: str) -> None:
    """A trace processor installed before the process is prepared (Prove's capture installs the
    instrumentor's before the first conversation) is still installed after the hook ran, and
    after the hook that runs before each conversation."""
    said = hook_in_a_child(tmp_path, how, stand_in=True)
    for moment in ("after_prepare", "after_episode_hook"):
        assert said[moment]["capture"] is True, \
            f"the capture's trace processor was removed ({moment}): no step of the agent would reach the stored row"


@pytest.mark.parametrize("how", ["none", "exclusive", "added"])
def test_f11_the_agents_hook_leaves_the_sdks_own_exporter_out(tmp_path: Path, how: str) -> None:
    """Whatever a capture installed, and with none, the SDK's own batch processor (the one whose
    exporter posts the run to OpenAI) is not installed after the hook ran."""
    said = hook_in_a_child(tmp_path, how, stand_in=True)
    for moment in ("after_prepare", "after_episode_hook"):
        assert said[moment]["sdk"] == 0, f"the SDK's own exporter is still installed ({moment})"
    assert said["after_prepare"]["count"] == (0 if how == "none" else 1), said


def test_f11_the_agents_hook_on_the_real_sdk_keeps_the_instrumentors_processor(tmp_path: Path) -> None:
    """On the real Agents SDK with the real instrumentor installed as Prove's capture installs
    it, the instrumentor's processor is the one processor held after the hook ran.

    The test runs in every lane and never skips; a missing package is its failure, with a line
    naming the package."""
    for package, distribution in REAL_SDK.items():
        try:
            missing = importlib.util.find_spec(package) is None
        except ModuleNotFoundError:
            missing = True
        assert not missing, f"{distribution} is not installed for this Python: the lane needs it ({package} cannot be imported)"
    said = hook_in_a_child(tmp_path, "instrumentor", stand_in=False)
    for moment in ("after_prepare", "after_episode_hook"):
        assert said[moment] == {"capture": True, "sdk": 0, "count": 1}, (moment, said)
