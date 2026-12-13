"""A pilot that leaves out the scenario the change is expected to move.

A pilot of four scenarios at two sizes is two pilot jobs, since one sweep has one replicate
count: one job holds the scenario expected to move, the other holds the rest. The second names
the same outcome as the first, and its scenarios do not include the outcome's. Such a pilot is
planned, says on its plan that the outcome scenario is not in it, and runs. A plan that is not
a pilot still has to hold the outcome scenario.
"""

from __future__ import annotations

import importlib
from typing import Any

import pytest

import test_dr_words as worded

pytestmark = pytest.mark.server


def support() -> Any:
    import dr_support

    return dr_support


def others() -> list[str]:
    """The fork's scenarios without the one the planted change is expected to move."""
    dr = support()
    return [one for one in dr.SCENARIOS if one != dr.WORSE]


def test_dr_a_pilot_may_leave_the_outcome_scenario_out(world: Any) -> None:
    """A pilot whose scenarios leave out `outcome.scenario` answers 201 and is ready. Its design
    states the outcome as it was asked, and its scenarios are the ones it runs."""
    dr = support()
    reply = world.post_plan(world.pilot_body(scenarios=others()))
    assert reply.status == 201, f"a pilot without the outcome scenario was refused: {reply.status} {reply.text[:300]}"
    plan = reply.json
    assert plan["ready"] is True, plan["not_ready"]
    block = plan[dr.KIND]
    assert block["pilot"] is True and block["scenarios"] == others() and plan["scenarios"] == others()
    assert block["design"]["outcome"] == {**dr.OUTCOME, "expected": "worse"}
    assert block["design"]["scenarios"] == others()


def test_dr_a_pilot_without_the_outcome_scenario_runs_to_its_end(world: Any) -> None:
    """Such a pilot records its two sides on the scenarios it names and ships nothing."""
    dr = support()
    plan, job = world.pilot(scenarios=others())
    name = job["name"]
    assert job["status"] == "done", (job, world.log(name))
    for side in dr.SIDES:
        scenarios = {dr.tape_head(tape)["scenario"] for tape in world.tapes(name, side)}
        assert scenarios == set(others()), (side, scenarios)
    assert not world.demo_json(name).exists()


@pytest.mark.parametrize("pilot", [True, False], ids=["a pilot", "a recording"])
def test_dr_an_outcome_scenario_the_setup_does_not_hold_is_refused(world: Any, pilot: bool) -> None:
    """Leaving the outcome scenario out is not naming one that does not exist: an outcome
    scenario that is no scenario of the setup file is a bad request for a pilot too."""
    body = world.pilot_body if pilot else world.body
    reply = world.post_plan(body(outcome={"event": "not_resolved", "scenario": "no_such_scenario"}))
    assert reply.status == 400, (reply.status, reply.text[:300])


def test_dr_a_recording_must_hold_the_outcome_scenario(world: Any) -> None:
    """A plan that is not a pilot is still refused when its scenarios leave the outcome's out."""
    dr = support()
    reply = world.post_plan(world.body(scenarios=others(), smoke={"scenario": others()[0], "replicate": 0}))
    assert reply.status == 400, (reply.status, reply.text[:300])
    assert reply.json.get("reason") == "wrong_field", reply.json
    assert dr.KIND not in {plan["kind"] for plan in world.api.items(f"/systems/{world.sys}/plans")}


@pytest.mark.unit
def test_dr_a_pilots_plan_says_the_outcome_scenario_is_not_in_it() -> None:
    """The plan's lines of a pilot without the outcome scenario carry one row that names the
    scenario and says the pilot does not run it. A pilot that holds it has no such row."""
    words = importlib.import_module("poisson_labs.words")
    plan = worded.plan_record(pilot=True, replicates=2)
    assert worded.row(words.plan(plan), "outcome") is None, "a pilot that holds its outcome scenario says it does not"
    left = [one for one in worded.SCENARIOS if one != "on_time_complaint"]
    plan["scenarios"] = plan["covers"] = list(left)
    plan["demo_recording"]["scenarios"] = list(left)
    plan["demo_recording"]["design"]["scenarios"] = list(left)
    answer = words.plan(plan)
    said = worded.row(answer, "outcome")
    assert said is not None, f"the plan does not say its outcome scenario is left out: {[r.label for r in answer.rows]}"
    assert "on_time_complaint" in said and "not in this pilot" in said, said
    assert worded.row(answer, "design") == "3 scenarios × 2 a side; Prove's gate set to 0.534 (its default is 0.200)"
    assert worded.row(answer, "then") == "nothing is shipped from a pilot"
