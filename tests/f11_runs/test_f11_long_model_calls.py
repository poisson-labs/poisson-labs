"""A model call late in a long conversation is recorded whole.

An instrumentor writes a model call as one span, with an attribute or more for each message of
its prompt, then the reply, then the token counts. OpenTelemetry's SDK keeps 128 attributes a
span unless it is told otherwise. Past that, a release before 1.46 drops the oldest, so the span
is no longer known as a model call and the step is gone from the conversation; a later release
drops the newest, so the step stays with no reply and no token count.

The two places a tracer is made for a run are held here: the process a job starts Prove in, by
its environment, and the harness's own tracer where Prove made none (a pinned test's `check`).
Each is asked for one span of far more than 128 attributes, in a child process, and gives back
every one. On the real recording the same is held in
`tests/keyless_demo/test_kd_same_turn.py`.
"""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
from typing import Any

import pytest

pytestmark = pytest.mark.unit

LIMIT = "OTEL_SPAN_ATTRIBUTE_COUNT_LIMIT"
MESSAGES = 2000

#: One model call as an instrumentor writes it: its kind first, its reply and its counts last.
#: The provider is made by the line put in the place of PROVIDER.
CHILD = '''
import json
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

PROVIDER
kept = InMemorySpanExporter()
provider.add_span_processor(SimpleSpanProcessor(kept))
with trace.get_tracer("a-call", tracer_provider=provider).start_as_current_span("generation") as span:
    span.set_attribute("openinference.span.kind", "LLM")
    for n in range(MESSAGES):
        span.set_attribute(f"llm.input_messages.{n}.message.content", "a message")
    span.set_attribute("llm.output_messages.0.message.content", "the reply")
    span.set_attribute("llm.token_count.completion", 7)
(one,) = kept.get_finished_spans()
print(json.dumps({"held": len(one.attributes), "dropped": one.dropped_attributes, "kind": one.attributes.get("openinference.span.kind"),
                  "reply": one.attributes.get("llm.output_messages.0.message.content"),
                  "tokens": one.attributes.get("llm.token_count.completion")}))
'''
WHOLE = {"held": MESSAGES + 3, "dropped": 0, "kind": "LLM", "reply": "the reply", "tokens": 7}
AS_PROVE_DOES = "provider = TracerProvider()"
AS_THE_HARNESS_DOES = '''
from poisson_labs.harness.generic import install_tracer
install_tracer(())
provider = trace.get_tracer_provider()
'''


class Setup:
    model_key = None
    cloud: dict[str, Any] = {}

    def agent_env(self) -> list[str]:
        return []

    def host_rows(self) -> list[dict[str, Any]]:
        return []


def one_call(provider: str, env: dict[str, str]) -> dict[str, Any]:
    done = subprocess.run([sys.executable, "-c", CHILD.replace("PROVIDER", provider).replace("MESSAGES", str(MESSAGES))],
                          env=env, capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.splitlines()[-1])


def own(**more: str) -> dict[str, str]:
    """This process's environment with no limit of its own, and `more`."""
    return {**{name: value for name, value in os.environ.items() if not name.startswith("OTEL_")}, **more}


def test_the_sdks_own_limit_would_cut_this_call() -> None:
    """The limit is there to be lifted: with nothing said, the same span loses attributes."""
    assert one_call(AS_PROVE_DOES, own())["dropped"] > 0


@pytest.mark.parametrize("theirs", [{}, {LIMIT: "16"}, {"OTEL_ATTRIBUTE_COUNT_LIMIT": "16"}], ids=["none", "a-span-limit", "a-general-limit"])
def test_a_jobs_process_keeps_every_attribute_of_a_long_model_call(theirs: dict[str, str]) -> None:
    """Whatever limit the person's own environment sets: it is for what their program sends
    elsewhere, and a run's record cut to it would count its steps wrong."""
    jobs = importlib.import_module("poisson_labs.server._jobs")
    given = own(**theirs)
    before = dict(given)
    assert one_call(AS_PROVE_DOES, jobs.child_environment(given, Setup())) == WHOLE
    assert given == before, "the job's own environment is not changed"


@pytest.mark.parametrize("theirs", [{}, {LIMIT: "16"}, {"OTEL_ATTRIBUTE_COUNT_LIMIT": "16"}], ids=["none", "a-span-limit", "a-general-limit"])
def test_the_harnesss_own_tracer_keeps_every_attribute_of_a_long_model_call(theirs: dict[str, str]) -> None:
    assert one_call(AS_THE_HARNESS_DOES, own(**theirs)) == WHOLE
