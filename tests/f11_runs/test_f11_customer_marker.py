"""The simulated customer's turn is marked by `poisson.simulated_user`.

Every call the harness makes to the customer's model runs inside a span named
`simulated_user.turn`. A reader of the stored conversation tells the customer's turns, and
everything under them, from the agent's by that span's attribute `poisson.simulated_user = true`.
The attribute it carried before, `demo.simulated_user`, is still written beside it, so a reader
that looks for the older name keeps working. The span's name does not change: it is part of a
tape's fingerprint.

In process, on OpenTelemetry's own SDK: the spans the conversation makes are read from an
in-memory exporter, attributes and all.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SPAN = "simulated_user.turn"
MARKER, OLDER = "poisson.simulated_user", "demo.simulated_user"
SRC = Path(__file__).resolve().parents[2] / "src"


@pytest.mark.unit
def test_each_customer_turn_carries_both_attributes_and_keeps_its_name(monkeypatch: pytest.MonkeyPatch) -> None:
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from poisson_labs.harness import simuser

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer", lambda name, *a, **k: provider.get_tracer(name))
    replies = iter(["And another thing", "[DONE]"])
    monkeypatch.setattr(simuser, "_ask_chat", lambda client, model, system, transcript: next(replies))
    card = simuser.Card(id="refund", persona="in a hurry", goal="Get a refund.", facts={}, opening="alpha", max_turns=4,
                        expect={}, sha256="0" * 64)
    simuser.converse(card, lambda turn, message: f"reply to {message}", user_base_url="http://127.0.0.1:9/v1", model="gpt-4.1-mini")

    spans = exporter.get_finished_spans()
    turns = [span for span in spans if span.name == SPAN]
    assert len(turns) == 2, [span.name for span in spans]
    for turn in turns:
        assert dict(turn.attributes) == {MARKER: True, OLDER: True}, dict(turn.attributes)
    # the customer's model call is the turn's child, and carries neither attribute itself
    calls = [span for span in spans if span.name != SPAN]
    assert len(calls) == 2 and {call.parent.span_id for call in calls} == {turn.context.span_id for turn in turns}
    assert not any(MARKER in call.attributes or OLDER in call.attributes for call in calls)


@pytest.mark.unit
@pytest.mark.parametrize("name", [MARKER, OLDER])
def test_the_harness_reads_a_customers_span_by_either_name(name: str) -> None:
    """The harness counts the agent's own steps, and leaves out a span marked as the customer's
    by the new name or the older one.

    Asked of a fresh interpreter: other tests in this folder put a stand-in `poisson_prove` in
    this process, and the harness imports the real one."""
    asked = (
        "import sys; from poisson_labs.harness import generic as g; name = sys.argv[1]; "
        "print(g.CUSTOMER_ATTRIBUTE, g.is_customer({name: True}), g.is_customer({name: False}), "
        "g.is_customer({'gen_ai.operation.name': 'chat'}))"
    )
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    ran = subprocess.run([sys.executable, "-c", asked, name], capture_output=True, text=True, env=env, timeout=120)
    assert ran.returncode == 0, ran.stderr
    assert ran.stdout.split() == [MARKER, "True", "False", "False"], ran.stdout
