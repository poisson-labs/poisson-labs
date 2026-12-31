"""The tools of the agents an entry's agent hands a conversation to.

An entry may run one `Agent` by its name, which hands the conversation to others. A run of the entry
can call the tools of each of them, wherever they are written, so each is the agent's. One of them
whose tools cannot all be read is said, like the entry's own.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_first_run import RECORD
from test_f9_first_run import lay as lay_files

DESK = '''from agents import Runner

from team import triage


def answer(message):
    Runner.run_sync(triage, message)
    return {"status": "resolved"}
'''
TEAM = '''from agents import Agent, function_tool, handoff

from returns import returns


@function_tool
def look_up(order: str) -> str:
    return order


@function_tool
def refund(order: str) -> str:
    return order


@function_tool
def not_reached(order: str) -> str:
    return order


refunds = Agent(name="refunds", model="gpt-4.1", tools=[refund], handoffs=[returns])
alone = Agent(name="alone", model="gpt-4.1", tools=[not_reached])
triage = Agent(name="triage", model="gpt-4.1", tools=[look_up], handoffs=[@HANDOFF@])
refunds.handoffs.append(triage)
'''
RETURNS = '''from agents import Agent, function_tool


def more():
    return []


@function_tool
def send_label(order: str) -> str:
    return order


returns = Agent(name="returns", model="gpt-4.1", tools=@TOOLS@)
'''


def build(folder: Path, handoff: str = "refunds", tools: str = "[send_label]") -> repos.Repo:
    return lay_files(folder, {"desk.py": DESK, "team.py": TEAM.replace("@HANDOFF@", handoff), "returns.py": RETURNS.replace("@TOOLS@", tools),
                              "scenarios/desk.jsonl": RECORD})


def tools_of(proposal: dict[str, Any]) -> dict[str, list[str]]:
    return {one["value"]: one["cited"] for one in s.block(proposal, "system")["findings"] if one["what"] == "tool"}


@pytest.mark.parametrize("handoff", ["refunds", "handoff(agent=refunds)"])
def test_the_tools_of_every_agent_it_hands_off_to_are_the_agents(tmp_path: Path, handoff: str) -> None:
    repo = build(tmp_path / "desk", handoff)
    proposal = s.propose(repo.folder)
    assert tools_of(proposal) == {name: [f"{rel}:{repos.line_of(repo.read(rel), f'def {name}')}"] for name, rel in
                                  (("look_up", "team.py"), ("refund", "team.py"), ("send_label", "returns.py"))}
    part = s.toml(s.accepted_text(proposal))["depends"]["desk"]
    assert part["tools"] == ["look_up", "refund", "send_label"] and part["paths"] == ["desk.py", "returns.py", "team.py"]
    assert not [one for one in s.block(proposal, "system")["not_found"] if one["what"] == "tools"]


def test_the_tools_of_an_agent_it_hands_off_to_that_cannot_be_read_are_said(tmp_path: Path) -> None:
    repo = build(tmp_path / "desk", tools="more()")
    proposal = s.propose(repo.folder)
    assert sorted(tools_of(proposal)) == ["look_up", "refund"]
    [gone] = [one for one in s.block(proposal, "system")["not_found"] if one["what"] == "tools"]
    assert f"returns.py:{repos.line_of(repo.read('returns.py'), 'tools=')}" in gone["looked_for"]


def test_setup_offers_a_tool_added_to_an_agent_it_hands_off_to(tmp_path: Path) -> None:
    repo = build(tmp_path / "desk", tools="[]")
    repo.write("poisson.toml", s.accepted_text(s.propose(repo.folder)))
    assert s.pending(repo.folder, None) == []
    repo.write("returns.py", RETURNS.replace("@TOOLS@", "[send_label]"))
    [change] = [one for one in s.pending(repo.folder, None) if not one["citation_only"]]
    assert "send_label" in change["evidence"][0]["value"]
