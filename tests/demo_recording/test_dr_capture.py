"""A demo recording whose first conversation captured no step of the agent.

Every outcome a tool rule decides, and every reach, is read from the agent's captured steps. When
the capture sees none of them (its package is missing where the agent runs, or its processor was
removed), each conversation still runs, is still paid for, and reads as its default outcome. So
the job looks at its first conversation: with no step of the agent captured it stops before
another conversation is paid for, says so in one sentence that names the capture and what to
check, and reports what was spent.

The world here is the fork with its agent's own spans taken out. The simulated customer's spans
are still captured, as they were when this was found: a captured customer is not a captured
agent.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.server

FIRST = "first_conversation.json"
REASON = "no_agent_step"
SPAN_LINE = "            with trace.get_tracer(\"airline\").start_as_current_span(call.function.name, attributes={\"tool.name\": call.function.name}):"


def support() -> Any:
    import dr_support

    return dr_support


def silent_agent() -> str:
    """The fixture agent with the one span it makes taken out: it runs its tools the same and
    no step of its own is there to capture."""
    dr = support()
    code = (dr.FIXTURE / "repo" / "airline" / "agent.py").read_text(encoding="utf-8")
    assert code.count(SPAN_LINE) == 1, "the fixture agent's tool span is not written as this test expects"
    return code.replace(SPAN_LINE, "            if True:")


def first_conversation(world: Any, job: str) -> dict:
    path = world.job_folder(job) / FIRST
    assert path.is_file(), f"the job left no {FIRST}: nothing says what its first conversation captured"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("pilot", [True, False], ids=["a pilot", "a recording"])
def test_dr_a_first_conversation_with_no_step_of_the_agent_stops_the_job(worlds: Any, pilot: bool) -> None:
    """With no step of the agent captured in the first conversation, the job fails as
    `no_agent_step` after that one conversation: no second conversation is asked of a model, the
    change side never starts, nothing is replayed or compared, and what was spent is reported."""
    dr = support()
    world = worlds(files={"airline/agent.py": silent_agent()})
    plan = world.planned_pilot() if pilot else world.planned_recording()
    assert plan["ready"] is True, plan["not_ready"]
    job = world.finished(plan)
    name = job["name"]
    log = world.log(name)
    assert job["status"] == "failed", (job["status"], log)
    assert world.job_file(name)["failed"]["reason"] == REASON, world.job_file(name)["failed"]

    # one conversation, and no call to a model after it
    held = first_conversation(world, name)
    assert held["agent_steps"] == 0, held
    conversations = world.conversations(name)
    assert len(conversations) == 1, f"{len(conversations)} conversations ran after the first captured no step of the agent"
    ledger = world.ledger(name)
    assert ledger, "the first conversation was not priced"
    asked = list(world.provider.got)
    assert len(asked) == len(ledger), f"the provider was asked {len(asked)} times and the ledger holds {len(ledger)} calls"

    # the change side never started; nothing was replayed, compared or shipped
    block = world.block(name)
    assert block["sides"]["change"] is None, block["sides"]
    assert set(world.side_sweeps(name)) == {"base"}, sorted(world.side_sweeps(name))
    assert not world.proves("diff"), "Prove's diff ran on a recording that captured no step of the agent"
    for left_out in ("demo.json", "diff_all.json", "diff_first.json", "replay.json"):
        assert not (world.job_folder(name) / left_out).exists(), left_out
    assert not (world.job_folder(name) / "trees").exists()

    # what was spent is the ledger's sum, on the job and in the sentence
    spent = sum((Decimal(line["cost_usd"]) for line in ledger if line.get("cost_usd") is not None), Decimal(0))
    assert spent > 0
    assert Decimal(job["progress"]["spent_usd"]) == spent, (job["progress"], spent)
    last = log[-1]
    assert "no step of the agent" in last, last
    assert "capture" in last and "openai" in last, f"the sentence does not name the capture to check: {last}"
    assert f"${spent:.2f}" in last or f"${dr.money(spent)}" in last, f"the sentence does not say what was spent ({spent}): {last}"
    for marker in dr.ALL_MARKERS:
        assert marker not in last


def test_dr_a_first_conversation_with_a_step_of_the_agent_is_written_down_and_the_job_goes_on(pilot: Any) -> None:
    """A job whose first conversation captured a step of the agent says so in its folder and
    runs to its end as before."""
    assert pilot.error is None, pilot.error
    assert pilot.job["status"] == "done", pilot.job
    held = json.loads((Path(pilot.folder) / FIRST).read_text(encoding="utf-8"))
    assert isinstance(held["agent_steps"], int) and held["agent_steps"] >= 1, held


def test_dr_only_a_demo_recording_looks_at_its_first_conversation(worlds: Any) -> None:
    """The stop is not the demo recording's alone: it is every paid job's whose setup names a
    `[capture] instrument`, by one rule for every kind, the recording among them. A job is stopped
    only when its first conversation called the agent's model through the gateway and still
    captured no step of the agent (`test_dr_capture_paid_jobs.py`). So the baseline of the same
    system, whose agent's steps are not captured either, is stopped at its first conversation as
    the recording is, for the same reason, and leaves the same file, which also says how many
    times the agent's model was called."""
    world = worlds(files={"airline/agent.py": silent_agent()})
    plan, job = world.run("baseline")
    assert job["status"] == "failed", (job, world.log(job["name"]))
    assert world.job_file(job["name"])["failed"]["reason"] == REASON
    held = first_conversation(world, job["name"])
    assert held["agent_steps"] == 0 and held["agent_calls"] >= 1, held
    assert plan["episodes"] > 1 and len([row for row in world.rows(job["name"]) if row.get("outcome") is not None]) == 1
