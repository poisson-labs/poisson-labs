"""A model call's step is named by the agent it belongs to, as Trace names it.

Trace names a step by the nearest name at or above its leaf span: a step name, a tool's name,
or the `graph.node.id`, `gen_ai.agent.name` or `agent.name` attribute of a span above it. A
model call's span (`llm`) carries none of those of its own, so Trace names its step by the
agent above it. The OpenAI Agents instrumentation writes every model call as `generation`,
with a span of no name of its own ("turn") between it and the agent, so a server that took the
span's own name would call every such step `generation` where Trace says "Refunds Agent".

The server names a model call's step the same way wherever it names the step a conversation
reached or ended at: a row's `ended_at`, the per-step counts beside Trace's document, one
conversation's `steps` and the step its pair first differs at, and the ended-at list of the
setup's map. A model call with no name above it keeps its span's own name. A tool call and a
handoff keep theirs.

In process, on the server's own readers: the stored rows are given as Prove's reader would give
them.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest

from test_f0_agent_steps import _Lab, _Request, row, span

AGENT = {"agent.name": "Refunds Agent", "graph.node.id": "Refunds Agent"}


def recorded(attrs: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """An agent named in its attributes, a span of no name between it and its calls, a tool
    call, a handoff, and a last model call."""
    return [
        span("w", None, "agent", "Agent workflow", 1),
        span("a", "w", "agent", "Refunds Agent", 2, AGENT if attrs is None else attrs),
        span("t", "a", "agent", "turn", 3),
        span("l1", "t", "llm", "generation", 4),
        span("x", "a", "tool", "issue_compensation", 5, {"tool.name": "issue_compensation"}),
        span("h", "a", "tool", "handoff to Triage Agent", 6, {"input.value": "Refunds Agent", "output.value": "Triage Agent"}),
        span("t2", "a", "agent", "turn", 7),
        span("l2", "t2", "llm", "generation", 8),
    ]


STEPS = ["Refunds Agent", "issue_compensation", "handoff to Triage Agent", "Refunds Agent"]


def named(spans: list[dict[str, Any]]) -> list[str]:
    from poisson_labs.server import _tools as tools

    return tools.step_names(spans, tools.steps_of(spans) or [])


@pytest.mark.parametrize("attrs", [AGENT, {"agent.name": "Refunds Agent"}, {"gen_ai.agent.name": "Refunds Agent"},
                                   {"graph.node.id": "Refunds Agent"}])
def test_a_model_calls_step_is_named_by_the_agent_above_it(attrs: dict[str, Any]) -> None:
    assert named(recorded(attrs)) == STEPS


def test_the_nearest_name_wins_and_a_step_name_of_its_own_first() -> None:
    spans = recorded()
    spans[2]["attrs"] = {"agent.name": "Inner Agent"}
    assert named(spans)[0] == "Inner Agent"
    spans[3]["step_name"] = "draft the reply"
    assert named(spans)[0] == "draft the reply"


@pytest.mark.parametrize("attrs", [{}, {"agent.name": ""}, {"agent.name": "   "}, {"agent.name": 7}, {"agent.name": None}])
def test_a_model_call_with_no_name_above_it_keeps_its_spans_own_name(attrs: dict[str, Any]) -> None:
    assert named(recorded(attrs)) == ["generation", "issue_compensation", "handoff to Triage Agent", "generation"]


@pytest.mark.parametrize("given", ["x" * 81, "two\nlines", " Refunds Agent"])
def test_a_name_trace_would_not_print_as_it_is_is_its_digest(given: str) -> None:
    """Trace writes a name that is not printable, is longer than 80 characters or has a space at
    either end as `sha256:` and the first 16 hex of its digest; so does the server."""
    digest = "sha256:" + hashlib.sha256(given.encode("utf-8")).hexdigest()[:16]
    assert named(recorded({"agent.name": given}))[0] == digest


def test_a_parent_chain_that_comes_back_on_itself_is_followed_once() -> None:
    spans = [span("a", "l", "agent", "turn", 1), span("l", "a", "llm", "generation", 2)]
    from poisson_labs.server import _tools as tools

    assert tools.step_names(spans, [spans[1]]) == ["generation"]


def test_a_rows_ended_at_is_the_agents_name(tmp_path: Path) -> None:
    from poisson_labs.server import _lab as labs

    served = labs.Lab.row_record(_Lab([], tmp_path), "run-1", row(recorded()))  # type: ignore[arg-type]
    assert (served["ended_at"], served["ended_at_step"]) == ("Refunds Agent", 4)
    assert served["tools_called"] == ["issue_compensation"]


def test_the_counts_beside_traces_document_name_the_agent() -> None:
    from poisson_labs.server import _lab as labs

    counts = labs.step_counts([row(recorded()), row(recorded()[:4], 1)])
    assert [c["name"] for c in counts] == STEPS
    assert counts[0] == {"step": 0, "name": "Refunds Agent", "reached": 2, "ended_here": 1}


def test_one_conversations_steps_and_the_rows_of_a_step_name_the_agent(tmp_path: Path) -> None:
    from poisson_labs.server import _calls as calls

    lab = _Lab([row(recorded()), row(recorded()[:4], 1)], tmp_path)
    status, doc = calls.o39(lab, _Request(), "desk-base-1", "row-0")  # type: ignore[arg-type]
    assert status == 200 and [s["name"] for s in doc["steps"]] == STEPS
    assert [s["kind"] for s in doc["steps"]] == ["llm", "tool", "tool", "llm"]
    assert "generation" in [s["name"] for s in doc["spans"]], "the spans themselves keep their own names"
    status, page = calls.o38(lab, _Request(step="Refunds Agent"), "desk-base-1")  # type: ignore[arg-type]
    assert status == 200 and [item["id"] for item in page["items"]] == ["row-0", "row-1"]
    status, page = calls.o38(lab, _Request(step="generation"), "desk-base-1")  # type: ignore[arg-type]
    assert status == 200 and page["items"] == []



SETUP = b'[system]\nname = "desk"\nid = "desk"\n[capture]\ninstrument = ["openai_agents"]\n'


def _record(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stored: list[dict[str, Any]], setup_text: bytes = SETUP) -> dict[str, Any]:
    from poisson_labs.server import _result as results
    from poisson_labs.server import _setup as setups
    from poisson_labs.server import _tools as tools

    monkeypatch.setattr(tools, "rows", lambda folder, run_id: stored)
    setup = setups.Setup(setup_text)
    run = {"name": "desk-base-1", "role": "baseline", "started": None, "captured": {"steps": False},
           "prove": {"run_id": "run-1", "mode": "live", "model": "gpt-4.1", "pinned_date": None, "status": "complete", "tally": None}}
    return results.run_part(_Lab([], tmp_path), tmp_path, setup, run, results.Names(setup))


def test_a_result_records_declared_steps_name_a_model_call_by_its_agent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The result record's declared steps are the run's step names, each once, in the order first
    reached: a model call's by the agent it belongs to, as every other answer of the server's."""
    part = _record(monkeypatch, tmp_path, [row(recorded()), row(recorded()[:4], 1)])
    assert part["manifest"]["declared"]["steps"] == ["Refunds Agent", "issue_compensation", "handoff to Triage Agent"]


def test_a_result_records_declared_steps_keep_a_nameless_model_calls_own_name(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    part = _record(monkeypatch, tmp_path, [row(recorded({}))])
    assert part["manifest"]["declared"]["steps"] == ["generation", "issue_compensation", "handoff to Triage Agent"]

