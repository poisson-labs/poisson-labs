"""Conversations that ended at an agent, on the map.

A model call's step goes by its agent's name in the run ("Refunds Agent"), and a part of the map by
its own ("orders-api"). The line the setup file cites for a part is where the two meet: the code
there builds the agent with its name written out. A conversation that ended at an agent no part is
known to hold would be left out of every count, so then the map has no count.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from f13_support import add_edge, add_node, edit_map, node

pytestmark = pytest.mark.server

AGENT, ORDERS, POLICY = "agent:cs-agents", "service:orders-api", "service:policy-store"
TRIAGE = 'triage = Agent(\n    name="Triage Agent",\n    instructions="Say who can help.",\n)\n'
REFUNDS = 'refunds = Agent[Desk](name="Refunds Agent", tools=[])\n'


def ends(monkeypatch: pytest.MonkeyPatch, *at: tuple[str, str]) -> None:
    """The latest change's unresolved conversations, one for each of these last steps: an agent's
    model call, under the agent's span, or a tool's."""
    from poisson_labs.server import _tools as tools

    def row(kind: str, name: str) -> dict[str, Any]:
        turn = {"span_id": "a", "parent_id": None, "kind": "agent", "name": "turn", "start_ns": 1, "attrs": {"agent.name": name} if kind == "agent" else {}}
        last = {"span_id": "b", "parent_id": "a", "kind": "tool", "name": name, "start_ns": 2, "attrs": {"tool.name": name}} if kind == "tool" else \
            {"span_id": "b", "parent_id": "a", "kind": "llm", "name": "generation", "start_ns": 2, "attrs": {}}
        return {"outcome": "unresolved", "meta": {"trace": {"spans": [turn, last]}}}

    monkeypatch.setattr(tools, "rows", lambda folder, run: [row(*one) for one in at])


def code(lab: Any, **files: str) -> None:
    """The repo's files as they stand, each with its text at the line the fixture's setup file
    cites: `agent/app.py:12` for the agent, and `agent/tools.py:4` for orders-api."""
    for name, text in files.items():
        above = {"app": 11, "tools": 3}[name]
        (lab.folder / "agent" / f"{name}.py").write_text("# a line\n" * above + text, encoding="utf-8")


def counts(lab: Any) -> dict[str, int]:
    return {one: held["ended_here"] for one, held in lab.facts().items() if held["ended_here"]}


def nulls(lab: Any) -> bool:
    return {held["ended_here"] for held in lab.facts().values()} == {None}


def test_an_ending_at_an_agent_counts_at_the_part_whose_cited_line_builds_it(labs, monkeypatch) -> None:
    lab = labs()
    code(lab, app=TRIAGE, tools=REFUNDS)
    ends(monkeypatch, *[("agent", "Refunds Agent")] * 3, ("agent", "Triage Agent"), ("tool", "lookup_order"))
    # A tool's ending is at the tool and at the part that serves it, as it was.
    assert counts(lab) == {ORDERS: 4, AGENT: 1, "tool:lookup_order": 1}
    assert lab.facts()[POLICY]["ended_here"] == 0


def test_an_ending_at_an_agent_no_part_is_known_to_hold_leaves_the_map_with_no_count(labs, monkeypatch) -> None:
    lab = labs()
    code(lab, app=TRIAGE, tools=REFUNDS)
    ends(monkeypatch, ("agent", "Refunds Agent"), ("agent", "Seat Agent"), ("tool", "lookup_order"))
    assert nulls(lab)


@pytest.mark.parametrize("text", [
    "# moved\n" * 9 + REFUNDS, "NAME = 'Refunds Agent'\nrefunds = Agent(name=NAME)\n", "refunds = Agent('Refunds Agent')\n", "def refunds(:\n",
    'def refunds():\n    return Agent(name="Refunds Agent")\n'],
    ids=["the line has moved", "a name that is not written there", "no name", "no Python", "the line above"])
def test_what_the_cited_line_does_not_say_is_not_guessed(labs, monkeypatch, text: str) -> None:
    """`orders-api` is not the Refunds Agent's by any likeness, nor is a part called nearly so."""
    def mutate(folder: Path) -> None:
        edit_map(folder, lambda doc: add_node(doc, "tool", "refunds-agent"))

    lab = labs(mutate=mutate)
    code(lab, tools=text)
    ends(monkeypatch, ("agent", "Refunds Agent"))
    assert nulls(lab)


def test_an_agent_that_goes_by_its_parts_name_needs_no_code(labs, monkeypatch) -> None:
    lab = labs(mutate=lambda folder: edit_map(folder, lambda doc: node(doc, POLICY).update(names=["Policy Agent"])))
    ends(monkeypatch, ("agent", "orders-api"), ("agent", "Policy Agent"))
    assert counts(lab) == {ORDERS: 1, POLICY: 1}


def test_a_name_a_step_is_not_printed_by_is_matched_as_it_is_printed(labs, monkeypatch) -> None:
    lab, long = labs(), "Refunds " + "and more " * 12 + "Agent"
    code(lab, tools=f'refunds = Agent(name="{long}")\n')
    ends(monkeypatch, ("agent", long))
    assert counts(lab) == {ORDERS: 1}


def test_a_file_outside_the_checkout_is_not_read(labs, monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "theirs.py").write_text("# a line\n" * 3 + REFUNDS, encoding="utf-8")
    lab = labs()
    (lab.folder / "agent" / "tools.py").unlink()
    (lab.folder / "agent" / "tools.py").symlink_to(tmp_path / "theirs.py")
    ends(monkeypatch, ("agent", "Refunds Agent"))
    assert nulls(lab)


def test_with_every_conversation_resolved_every_part_has_none(labs, monkeypatch) -> None:
    lab = labs()
    ends(monkeypatch, ("agent", "Seat Agent"))
    from poisson_labs.server import _tools as tools

    held = tools.rows(None, None)
    monkeypatch.setattr(tools, "rows", lambda folder, run: [{**one, "outcome": "resolved"} for one in held])
    assert {one["ended_here"] for one in lab.facts().values()} == {0}
