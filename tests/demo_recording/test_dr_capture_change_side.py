"""A demo recording looks at the first conversation of its change side too.

The change is new code. It can lose the capture the base side had: an instrument's processor
removed, a client made another way. Every conversation of the change side would then run, be
paid for, and read as its default outcome. So the change side's first conversation is written
down and looked at as the base side's is: one that called the agent's model and captured no
step of the agent stops the job, `no_agent_step`, before another change conversation is paid
for.

The world here is the fork as it is, with a change that takes the agent's own span out.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from test_dr_capture import FIRST, REASON, support

pytestmark = pytest.mark.server

FIRST_OF_CHANGE = "first_conversation.change.json"


def silent_change(world: Any) -> str:
    """A patch to the agent's one file under which it makes no span of its own."""
    dr = support()
    code = world.text_at_commit("airline/agent.py")
    assert code.count(dr.TOOL_SPAN_READ_BY_PROVE) == 1, "the fork's agent's tool span is not written as this test expects"
    start = code.index("            with trace.get_tracer(")
    line = code[start:code.index("\n", start)]
    assert dr.TOOL_SPAN_READ_BY_PROVE in line, line
    return world.patch_of({"airline/agent.py": code.replace(line, "            if True:")})


def test_dr_a_change_side_whose_first_conversation_captured_no_step_stops_the_job(worlds: Any) -> None:
    """A pilot, which records its change side whatever the changed file reaches. The base side
    ran whole with its steps captured. The change side's first conversation
    called the agent's model and captured no step of the agent: the job fails `no_agent_step`
    after that one conversation of the change side, with the sentence that says what to check
    and what was spent, and nothing is replayed or compared."""
    world = worlds()
    plan = world.planned_pilot(patch=silent_change(world))
    assert plan["ready"] is True, plan["not_ready"]
    job = world.finished(plan)
    name = job["name"]
    log = world.log(name)
    assert job["status"] == "failed", (job["status"], log)
    assert world.job_file(name)["failed"]["reason"] == REASON, world.job_file(name)["failed"]

    folder = world.job_folder(name)
    base = json.loads((folder / FIRST).read_text(encoding="utf-8"))
    assert base["agent_steps"] >= 1 and base["agent_calls"] >= 1, base
    change = json.loads((folder / FIRST_OF_CHANGE).read_text(encoding="utf-8"))
    assert change["agent_steps"] == 0 and change["agent_calls"] >= 1, change

    # the base side ran every conversation; the change side ran one
    sweeps = world.side_sweeps(name)
    assert set(sweeps) == {"base", "change"}, sorted(sweeps)
    sides = world.block(name)["sides"]
    whole = len(world.stored(name, sides["base"]["run"]))
    assert whole == plan["episodes"] // 2 > 1, (whole, plan["episodes"])
    assert len(world.conversations(name)) == whole + 1, \
        f"{len(world.conversations(name)) - whole} conversations of the change side ran after its first captured no step of the agent"
    assert len(world.provider.got) == len(world.ledger(name)), "the provider was asked for a call the ledger does not hold"

    # nothing was replayed, compared or shipped
    assert not world.proves("diff"), "Prove's diff ran on a recording whose change side captured no step of the agent"
    for left_out in ("demo.json", "diff_all.json", "diff_first.json", "replay.json"):
        assert not (folder / left_out).exists(), left_out
    last = log[-1]
    assert "no step of the agent" in last and "capture" in last and "openai" in last and "Spent so far: $" in last, last


def test_dr_a_change_side_with_its_steps_captured_is_written_down_and_the_job_goes_on(pilot: Any) -> None:
    """A recording whose change side captured the agent's steps says so in its own file, beside
    the base side's, and runs to its end."""
    assert pilot.error is None, pilot.error
    assert pilot.job["status"] == "done", pilot.job
    from pathlib import Path

    held = json.loads((Path(pilot.folder) / FIRST_OF_CHANGE).read_text(encoding="utf-8"))
    assert held["agent_steps"] >= 1 and held["agent_calls"] >= 1, held
