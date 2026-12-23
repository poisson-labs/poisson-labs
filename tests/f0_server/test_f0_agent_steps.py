"""A conversation's steps are the agent's: a simulated customer's spans are not steps.

The harness runs each call to the customer's model inside a span named `simulated_user.turn`
that carries `poisson.simulated_user = true` (and the older `demo.simulated_user = true` beside
it). Trace leaves that span and every span below it out of a conversation's steps, so the last
step of a conversation is the agent's and never the customer's reply. The server counts steps
the same way everywhere it counts them: a row's `steps`, `ended_at` and `ended_at_step`, the
per-step counts beside Trace's document, one conversation's `steps`, the step a piece of
captured text belongs to, and the step names of a result record. A handoff between agents is
still a step.

In process, on the server's own readers: the stored rows are given as Prove's reader would give
them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

TURN = "simulated_user.turn"
SETUP = b'[system]\nname = "desk"\nid = "desk"\n[capture]\ninstrument = ["openai_agents"]\n'


def span(span_id: str, parent: str | None, kind: str, name: str, start: int, attrs: dict[str, Any] | None = None, **more: Any) -> dict[str, Any]:
    return {"span_id": span_id, "parent_id": parent, "kind": kind, "name": name, "start_ns": start, "end_ns": start + 1,
            "error": None, "input": None, "output": None, "attrs": attrs or {}, **more}


def conversation(*, first: str = "poisson.simulated_user", second: str = "demo.simulated_user", value: Any = True) -> list[dict[str, Any]]:
    """Two agents, a tool call, a handoff, and two turns of the customer, the last span of all
    the customer's own model call."""
    return [
        span("a", None, "agent", "Triage Agent", 1),
        span("l1", "a", "llm", "triage_reply", 2),
        span("u1", None, "other", TURN, 3, {first: value}),
        span("u1-llm", "u1", "llm", "customer_reply", 4),
        span("t1", "a", "tool", "lookup_order", 5, {"tool.name": "lookup_order"}),
        span("h", "a", "tool", "handoff to Refunds Agent", 6, {"input.value": "Triage Agent", "output.value": "Refunds Agent"}),
        span("b", None, "agent", "Refunds Agent", 7),
        span("l2", "b", "llm", "refund_reply", 8),
        span("u2", None, "other", TURN, 9, {second: value}),
        span("u2-llm", "u2", "llm", "customer_reply", 10),
        span("u2-deep", "u2-llm", "http", "POST /v1/chat/completions", 11),
    ]


AGENTS_STEPS = ["triage_reply", "lookup_order", "handoff to Refunds Agent", "refund_reply"]


def row(spans: list[dict[str, Any]], replicate: int = 0, outcome: str = "escalated") -> dict[str, Any]:
    return {"run_id": "run-1", "config_hash": "abc", "config": {"scenario": "refund"}, "replicate_index": replicate, "seed": 7 + replicate,
            "outcome": outcome, "t": 3.0, "horizon": 12.0, "error": None, "meta": {"trace": {"spans": spans}}}


def names(steps: list[dict[str, Any]] | None) -> list[str] | None:
    return None if steps is None else [str(s["name"]) for s in steps]


def test_a_customers_turn_and_every_span_below_it_are_not_steps_and_a_handoff_is() -> None:
    from poisson_labs.server import _tools as tools

    spans = tools.spans_of(row(conversation()))
    assert names(tools.steps_of(spans)) == AGENTS_STEPS
    # the older marker alone, and the newer alone, each mark a turn
    for one in ("poisson.simulated_user", "demo.simulated_user"):
        assert names(tools.steps_of(tools.spans_of(row(conversation(first=one, second=one))))) == AGENTS_STEPS


@pytest.mark.parametrize("value", ["true", 1, False, None, {"cut": True}])
def test_only_the_boolean_true_marks_a_customers_turn(value: Any) -> None:
    from poisson_labs.server import _tools as tools

    steps = names(tools.steps_of(tools.spans_of(row(conversation(value=value)))))
    assert steps == ["triage_reply", "customer_reply", "lookup_order", "handoff to Refunds Agent", "refund_reply", "POST /v1/chat/completions"]


def test_the_marker_on_a_span_of_another_name_marks_nothing_and_a_turn_with_no_attributes_is_a_step() -> None:
    from poisson_labs.server import _tools as tools

    spans = [span("a", None, "agent", "Triage Agent", 1), span("x", "a", "llm", "reply", 2, {"poisson.simulated_user": True}),
             {**span("u", None, "other", TURN, 3), "attrs": None}]
    assert names(tools.steps_of(spans)) == ["reply", TURN]


def test_a_turn_with_nothing_below_it_is_left_out_and_a_conversation_with_no_turn_is_unchanged() -> None:
    from poisson_labs.server import _tools as tools

    spans = [span("a", None, "agent", "Triage Agent", 1), span("l", "a", "llm", "reply", 2), span("u", None, "other", TURN, 3, {"poisson.simulated_user": True})]
    assert names(tools.steps_of(spans)) == ["reply"]
    assert names(tools.steps_of(spans[:2])) == ["reply"] and tools.steps_of(None) is None and tools.steps_of([]) == []


def test_an_agents_span_that_holds_only_the_customers_turn_is_itself_the_step() -> None:
    """With the customer's spans left out, a span whose only child was the customer's turn
    parents none of the agent's spans, as Trace reads it."""
    from poisson_labs.server import _tools as tools

    spans = [span("a", None, "agent", "Triage Agent", 1), span("l", "a", "llm", "reply", 2), span("w", "a", "other", "wait_for_customer", 3),
             span("u", "w", "other", TURN, 4, {"poisson.simulated_user": True}), span("u-llm", "u", "llm", "customer_reply", 5)]
    assert names(tools.steps_of(spans)) == ["reply", "wait_for_customer"]


def test_a_parent_chain_that_comes_back_on_itself_is_followed_once() -> None:
    from poisson_labs.server import _tools as tools

    spans = [span("a", None, "agent", "Triage Agent", 1), span("l", "a", "llm", "reply", 2),
             span("u", "v", "other", TURN, 3, {"poisson.simulated_user": True}), span("v", "u", "llm", "customer_reply", 4)]
    assert names(tools.steps_of(spans)) == ["reply"]


class _Lab:
    """The few things of the lab the readers below ask of it."""

    def __init__(self, rows: list[dict[str, Any]], folder: Path) -> None:
        self.stored, self.folder = rows, folder
        self.record = {"name": "desk-base-1", "captured": {"steps": True, "text": True}, "prove": {"run_id": "run-1"}}

    def row_id(self, run_id: str, row: dict[str, Any]) -> str:
        return f"row-{row['replicate_index']}"

    def run(self, key: str) -> tuple[str, Path, dict[str, Any]]:
        return "desk", self.folder, self.record

    def rows(self, folder: Path, run: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        from poisson_labs.server import _lab as labs

        return [(one, labs.Lab.row_record(self, "run-1", one)) for one in self.stored]  # type: ignore[arg-type]

    def comparisons(self, slug: str) -> list[Any]:
        return []


class _Request:
    def __init__(self, **query: str) -> None:
        self.query = {key: [value] for key, value in query.items()}

    def one(self, name: str) -> str | None:
        return (self.query.get(name) or [None])[0]


def test_a_rows_steps_and_the_step_it_ended_at_are_the_agents(tmp_path: Path) -> None:
    from poisson_labs.server import _lab as labs

    served = labs.Lab.row_record(_Lab([], tmp_path), "run-1", row(conversation()))  # type: ignore[arg-type]
    assert (served["steps"], served["ended_at_step"], served["ended_at"]) == (4, 4, "refund_reply")
    assert served["tools_called"] == ["lookup_order"]


def test_the_counts_beside_traces_document_are_of_the_agents_steps() -> None:
    from poisson_labs.server import _lab as labs

    short = [s for s in conversation() if s["span_id"] in ("a", "l1", "u1", "u1-llm")]
    counts = labs.step_counts([row(conversation()), row(short, 1)])
    assert counts == [
        {"step": 0, "name": "triage_reply", "reached": 2, "ended_here": 1},
        {"step": 1, "name": "lookup_order", "reached": 1, "ended_here": 0},
        {"step": 2, "name": "handoff to Refunds Agent", "reached": 1, "ended_here": 0},
        {"step": 3, "name": "refund_reply", "reached": 1, "ended_here": 1},
    ]


def test_one_conversations_steps_are_the_agents_and_its_spans_are_every_stored_span(tmp_path: Path) -> None:
    from poisson_labs.server import _calls as calls

    lab = _Lab([row(conversation())], tmp_path)
    status, doc = calls.o39(lab, _Request(), "desk-base-1", "row-0")  # type: ignore[arg-type]
    assert status == 200 and [s["name"] for s in doc["steps"]] == AGENTS_STEPS
    assert [s["kind"] for s in doc["steps"]] == ["llm", "tool", "tool", "llm"]
    assert len(doc["spans"]) == len(conversation()) and TURN in [s["name"] for s in doc["spans"]]


def test_the_rows_of_a_step_are_the_rows_whose_last_agents_step_it_is(tmp_path: Path) -> None:
    from poisson_labs.server import _calls as calls

    short = [s for s in conversation() if s["span_id"] in ("a", "l1", "u1", "u1-llm")]
    lab = _Lab([row(conversation()), row(short, 1)], tmp_path)

    def ids(step: str) -> list[str]:
        status, page = calls.o38(lab, _Request(step=step), "desk-base-1")  # type: ignore[arg-type]
        assert status == 200
        return [item["id"] for item in page["items"]]

    assert ids("3") == ["row-0"] and ids("0") == ["row-1"]
    assert ids("refund_reply") == ["row-0"] and ids("triage_reply") == ["row-1"]
    assert ids("customer_reply") == [] and ids("5") == []


def test_captured_text_of_the_customers_spans_belongs_to_no_step(tmp_path: Path) -> None:
    from poisson_labs.server import _calls as calls

    spans = conversation()
    for one in spans:
        if one["kind"] == "llm":
            one["output"] = f"said at {one['span_id']}"
    status, doc = calls.o40(_Lab([row(spans)], tmp_path), _Request(), "desk-base-1", "row-0")  # type: ignore[arg-type]
    assert status == 200 and doc["captured"] is True
    at = {item["span_id"]: item["step"] for item in doc["items"]}
    assert at == {"l1": 0, "u1-llm": None, "l2": 3, "u2-llm": None}


def test_a_result_records_step_names_are_the_agents(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from poisson_labs.server import _result as results
    from poisson_labs.server import _setup as setups
    from poisson_labs.server import _tools as tools

    seen: list[list[str]] = []
    real = tools.steps_of
    monkeypatch.setattr(tools, "rows", lambda folder, run_id: [row(conversation(), outcome="resolved")])
    monkeypatch.setattr(tools, "steps_of", lambda spans: seen.append(names(real(spans)) or []) or real(spans))
    setup = setups.Setup(SETUP)
    run = {"name": "desk-base-1", "role": "baseline", "started": None, "captured": {"steps": False},
           "prove": {"run_id": "run-1", "mode": "live", "model": "gpt-4.1", "pinned_date": None, "status": "complete", "tally": None}}
    (served,) = results.run_part(_Lab([], tmp_path), tmp_path, setup, run, results.Names(setup))["rows"]
    assert seen == [AGENTS_STEPS]
    assert served["tools_called"] == [results.Names(setup).tool("lookup_order")]
    assert served["span_kinds"] == {"agent": 2, "llm": 4, "other": 2, "tool": 2, "http": 1}
