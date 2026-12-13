"""A handoff between agents is not a tool call in the runs file.

The OpenAI Agents SDK's instrumentation stores a handoff as a span of kind `tool`: its name is
made from the agent handed to, it carries no `tool.name` (which every function tool's span
carries), and its `input.value` and `output.value` are the two agents' names. Read as a tool,
it is one no setup declares, and the change library then answers `unknown`, `undeclared_tool`,
for every scenario whose conversations hand off, where it should say `not_seen`. A fact's tools
are the tools the conversation called; a handoff is not one of them.

The conversations here are the stand-in system's own, with the spans a handoff leaves added to
each stored row as the instrumentation writes them.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

import f11_support as s

T1, T2 = "2026-11-25T10:00:00Z", "2026-11-25T11:00:00Z"
SCENARIOS = [
    {"id": "orders", "input": "tool lookup_order"},
    {"id": "policy", "input": "tool check_policy"},
    {"id": "nothing", "input": "say hello"},
]
RULES = [{"outcome": "resolved", "when": "tool_not_called", "value": "issue_refund"}]
FROM, TO = "Triage Agent", "Booking and Cancellation Agent"


def handed_off(row: dict, *, with_tool_name: bool = False) -> dict:
    """The row with an agent's span and a handoff's span added, as the Agents SDK's
    instrumentation stores them. `with_tool_name` makes the second span a function tool's."""
    spans = row["meta"]["trace"]["spans"]
    first = min(span["start_ns"] for span in spans)
    blank = {key: None for key in spans[0]}
    agent = {**blank, "span_id": "agent-" + spans[0]["span_id"], "parent_id": None, "kind": "agent", "name": FROM,
             "start_ns": first, "end_ns": first + 10, "attrs": {}, "operation": "agent"}
    attrs = {"otel.status_code": "OK", "input.value": FROM, "output.value": TO}
    if with_tool_name:
        attrs["tool.name"] = "handoff to " + TO
    handoff = {**blank, "span_id": "handoff-" + spans[0]["span_id"], "parent_id": agent["span_id"], "kind": "tool",
               "name": "handoff to " + TO, "start_ns": first + 1, "end_ns": first + 2, "attrs": attrs, "operation": "tool"}
    spans += [agent, handoff]
    return row


def rewrite(world: Any, run: str, change: Any) -> int:
    """Change every stored row of a run in place; how many were changed."""
    file = world.tools.store / run / "rows.jsonl"
    rows = [change(json.loads(line)) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]
    file.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return len(rows)


def world_of(worlds: Any, **how: Any) -> tuple[Any, str]:
    """A world whose baseline of `orders` and `policy`, thirty conversations each, is stored
    with a handoff in every conversation, and whose runs file was then written again."""
    world = worlds(system_options={"scenarios": SCENARIOS, "rules": RULES, "replicates": 30})
    world.how(now=T1)
    job = world.baseline(scenarios=["orders", "policy"])
    assert job["status"] == "done"
    run = world.prove_runs(job["name"])[-1]
    assert rewrite(world, run, lambda row: handed_off(row, **how)) == 60
    world.how(now=T2)
    assert world.baseline(scenarios=["nothing"])["status"] == "done"       # a job's end writes the file again
    return world, run


@pytest.mark.server
def test_a_handoff_is_not_among_a_conversations_tools(worlds: Any) -> None:
    world, _ = world_of(worlds)
    called = {tools for (scenario, tools) in world.layer_runs() if scenario in ("orders", "policy")}
    assert called == {("lookup_order",), ("check_policy",)}, called


@pytest.mark.server
def test_a_scenario_that_hands_off_reads_not_seen_for_a_tool_it_did_not_call(worlds: Any) -> None:
    """Thirty captured conversations of `orders` called `lookup_order` and handed off. For
    `check_policy`, which none called, the change library says not seen, and not `unknown`
    for a tool the map places nowhere. The tool they did call still counts."""
    world, _ = world_of(worlds)
    answer = world.downstream("check_policy")
    assert answer["orders"][:2] != ("unknown", "undeclared_tool"), answer["orders"]
    assert answer["orders"][0] == "not_seen", answer["orders"]
    assert answer["policy"][0] == "reached"
    assert world.downstream("lookup_order")["orders"][0] == "reached"


@pytest.mark.server
def test_a_tool_span_that_names_its_tool_is_a_tool_whatever_it_is_called(worlds: Any) -> None:
    """A handoff is told by what its span carries, never by its name: the same span with a
    `tool.name`, as every function tool's span has, is a tool call and is kept."""
    world, _ = world_of(worlds, with_tool_name=True)
    called = {frozenset(tools) for (scenario, tools) in world.layer_runs() if scenario == "orders"}
    assert called == {frozenset({"lookup_order", "handoff to " + TO})}, called
