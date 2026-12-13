"""Every paid job looks at its first conversation, not the demo recording alone.

A baseline or a comparison whose agent's steps are not captured loses them as silently as a
recording does: every conversation runs, is paid for, and reads as its default outcome. So a
paid job whose setup names a `[capture] instrument` stops when its first conversation called the
agent's model through the gateway and still captured no step of the agent, before another
conversation is paid for, with the same reason word and sentence as the recording: what to
check, by the names the setup gives, and what was spent.

Two jobs are not stopped. A setup that names no instrument asked for no capture. And an agent
that called no model in its first conversation has nothing a capture of its model's client
could have seen: the gateway's own count of that conversation's `agent` calls is 0, so the job
runs on, whatever the capture holds.

The world is the demo recording's: the fork, with its agent's own spans taken out.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import pytest

from test_dr_capture import FIRST, REASON, first_conversation, silent_agent, support

pytestmark = pytest.mark.server

CAPTURE_TABLE = '[capture]\ninstrument = ["openai"]\n'
TURN_LINE = "def turn(history, message):"


def no_model_agent(reply: str = "I cannot help with that here.") -> str:
    """The fixture agent with its turn answering in fixed words: it asks no model, runs no tool
    and makes no span, so its first conversation captures no step of it and calls no model."""
    code = (support().FIXTURE / "repo" / "airline" / "agent.py").read_text(encoding="utf-8")
    assert code.count(TURN_LINE) == 1, "the fixture agent's turn is not written as this test expects"
    return code[:code.index(TURN_LINE)] + f"{TURN_LINE}\n    return {reply!r}\n"


def no_instrument(text: str) -> str:
    """The setup with an empty `[capture] instrument`: it asks for no capture."""
    assert CAPTURE_TABLE in text
    return text.replace(CAPTURE_TABLE, "[capture]\ninstrument = []\n")


def ran_on(world: Any, job: dict, plan: dict) -> None:
    """The job ran every conversation it planned and ended `done`."""
    assert job["status"] == "done", (job, world.log(job["name"]), world.job_file(job["name"]).get("failed"))
    assert job["progress"]["episodes_done"] == plan["episodes"] > 1, (job["progress"], plan["episodes"])


def stopped_for_no_step(world: Any, job: dict, plan: dict) -> None:
    """The job failed as `no_agent_step` after one conversation, and its last line says what to
    check and what was spent."""
    dr = support()
    name = job["name"]
    log = world.log(name)
    assert job["status"] == "failed", (job["status"], log)
    assert world.job_file(name)["failed"]["reason"] == REASON, world.job_file(name)["failed"]
    held = first_conversation(world, name)
    assert held["agent_steps"] == 0 and held["agent_calls"] >= 1, held
    ran = [row for row in world.rows(name) if row.get("outcome") is not None]
    assert len(ran) == 1 and plan["episodes"] > 1, f"{len(ran)} of {plan['episodes']} conversations ran to an outcome, and were paid for"
    ledger = world.ledger(name)
    assert ledger, "the first conversation was not priced"
    spent = sum((Decimal(line["cost_usd"]) for line in ledger if line.get("cost_usd") is not None), Decimal(0))
    assert spent > 0 and Decimal(job["progress"]["spent_usd"]) == spent, (job["progress"], spent)
    last = log[-1]
    assert "The first conversation captured no step of the agent" in last, last
    assert "[capture] instrument in poisson.toml" in last and "openai" in last, f"the sentence does not name the capture to check: {last}"
    assert f"${dr.money(spent)}" in last, f"the sentence does not say what was spent ({spent}): {last}"
    assert "recording" not in last, f"a job that records nothing is called a recording: {last}"


def test_dr_a_paid_baseline_whose_first_conversation_captured_nothing_is_stopped(worlds: Any) -> None:
    world = worlds(files={"airline/agent.py": silent_agent()})
    plan, job = world.run("baseline")
    stopped_for_no_step(world, job, plan)
    asked_after_one = len(world.provider.got)
    assert asked_after_one == len(world.ledger(job["name"])), "a model was asked for a conversation nobody was told of"
    # It made no baseline.
    assert job["result"] is None
    world.api.get(f"/systems/{world.sys}/baseline").must_be_error(404, "not_found")


def test_dr_a_paid_comparison_whose_first_conversation_captured_nothing_is_stopped(worlds: Any) -> None:
    """The baseline's steps were captured. The capture is then lost (here, the agent's span is
    taken out of the working tree), and the comparison stops at its first conversation: no
    diff, no check, no comparison record."""
    world = worlds()
    _, base = world.run("baseline")
    assert base["status"] == "done", world.log(base["name"])
    assert first_conversation(world, base["name"])["agent_steps"] >= 1
    (world.folder / "airline" / "agent.py").write_text(silent_agent_of(world), encoding="utf-8")
    plan, job = world.run("compare")
    stopped_for_no_step(world, job, plan)
    assert job["result"] is None
    assert not [c for c in world.commands() if "diff" in c or "check" in c], "Prove compared runs whose steps were not captured"
    world.api.get(f"/comparisons/{job['name']}").must_be_error(404, "not_found")


def silent_agent_of(world: Any) -> str:
    """This world's own agent file with its tool span taken out."""
    code = (world.folder / "airline" / "agent.py").read_text(encoding="utf-8")
    lines = [line for line in code.splitlines() if "start_as_current_span(call.function.name" in line]
    assert len(lines) == 1, "the fork agent's tool span is not written as this test expects"
    return code.replace(lines[0], "            if True:")


def test_dr_a_setup_that_names_no_instrument_is_not_stopped(worlds: Any) -> None:
    """With an empty `[capture] instrument` the setup asked for no capture. The same baseline, whose
    agent's steps are not captured either, runs every conversation and is not looked at."""
    world = worlds(files={"airline/agent.py": silent_agent()}, setup_edit=no_instrument)
    plan, job = world.run("baseline")
    ran_on(world, job, plan)
    assert not (world.job_folder(job["name"]) / FIRST).exists()


def test_dr_a_comparison_on_a_setup_that_names_no_instrument_is_not_stopped(worlds: Any) -> None:
    """The same for a comparison: the capture is lost before it as before the baseline, the
    setup asked for none, and it runs every conversation and is compared."""
    world = worlds(setup_edit=no_instrument)
    _, base = world.run("baseline")
    assert base["status"] == "done", world.log(base["name"])
    (world.folder / "airline" / "agent.py").write_text(silent_agent_of(world), encoding="utf-8")
    plan, job = world.run("compare")
    ran_on(world, job, plan)
    assert not (world.job_folder(job["name"]) / FIRST).exists()
    assert job["result"]["kind"] == "comparison"


def test_dr_a_paid_baseline_whose_agent_called_no_model_runs_on(worlds: Any) -> None:
    """The setup names an instrument and the first conversation captured no step of the agent,
    but the agent asked no model in it: the gateway counted no `agent` call. Nothing a capture
    could have seen was lost, so the job is not stopped and runs every conversation."""
    world = worlds(files={"airline/agent.py": no_model_agent()})
    plan, job = world.run("baseline")
    ran_on(world, job, plan)
    held = first_conversation(world, job["name"])
    assert held["agent_steps"] == 0 and held["agent_calls"] == 0, held
    assert {line["namespace"] for line in world.ledger(job["name"])} == {"user"}, "the agent's model was asked after all"
    assert job["result"]["kind"] == "baseline"


def test_dr_a_paid_comparison_whose_agent_called_no_model_runs_on(worlds: Any) -> None:
    """The same for a comparison, on a working tree whose agent still asks no model."""
    world = worlds(files={"airline/agent.py": no_model_agent()})
    _, base = world.run("baseline")
    assert base["status"] == "done", world.log(base["name"])
    (world.folder / "airline" / "agent.py").write_text(no_model_agent("I still cannot help with that here."), encoding="utf-8")
    plan, job = world.run("compare")
    ran_on(world, job, plan)
    held = first_conversation(world, job["name"])
    assert held["agent_steps"] == 0 and held["agent_calls"] == 0, held
    assert job["result"]["kind"] == "comparison"
    assert world.commands("diff") and world.commands("check"), "Prove did not compare the two runs"


def test_dr_a_paid_job_whose_first_conversation_captured_a_step_goes_on(worlds: Any) -> None:
    world = worlds()
    plan, job = world.run("baseline")
    assert job["status"] == "done", (job, world.log(job["name"]))
    held = json.loads((world.job_folder(job["name"]) / FIRST).read_text(encoding="utf-8"))
    assert held["agent_steps"] >= 1 and held["agent_calls"] >= 1, held
    assert job["progress"]["episodes_done"] == plan["episodes"]


def test_dr_a_demo_recording_whose_agent_called_no_model_is_not_stopped_for_it(worlds: Any) -> None:
    """The rule is one for every kind, the recording among them: a pilot whose agent asked no
    model in its first conversation is not stopped as `no_agent_step`, and its base side runs
    past that conversation. What becomes of it after is the recording's own gates'."""
    world = worlds(files={"airline/agent.py": no_model_agent()})
    plan = world.planned_pilot()
    assert plan["ready"] is True, plan["not_ready"]
    job = world.finished(plan)
    name = job["name"]
    failed = world.job_file(name).get("failed")
    assert not failed or failed["reason"] != REASON, (failed, world.log(name))
    held = first_conversation(world, name)
    assert held["agent_steps"] == 0 and held["agent_calls"] == 0, held
    assert len(world.conversations(name)) > 1, "the base side ran no conversation after its first"
