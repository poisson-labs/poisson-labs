"""A pilot whose scenarios leave the smoke scenario out.

A pilot of four scenarios at two sizes is two pilot jobs, and both are planned from one command
line, so both carry the recording's `--smoke`. The job that holds the scenario expected to move
alone then names a smoke scenario it does not run. A pilot runs no smoke replay and ships
nothing, so there is nothing for the named scenario to do there: the pilot is planned, and its
smoke is the first scenario of its own list, at replicate 0.

A recording still has to hold its smoke scenario, a smoke scenario the setup file does not hold
is still no plan at all, and a replicate other than 0 is still refused.
"""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.server


def support() -> Any:
    import dr_support

    return dr_support


def without_the_smoke() -> list[str]:
    """The scenarios without the one the recording's smoke conversation plays."""
    dr = support()
    return [one for one in dr.SCENARIOS if one != dr.SMOKE["scenario"]]


def test_dr_a_pilot_may_leave_the_smoke_scenario_out(world: Any) -> None:
    """Such a pilot answers 201 and is ready. Its smoke is the first scenario it runs."""
    dr = support()
    left = without_the_smoke()
    reply = world.post_plan(world.pilot_body(scenarios=left, smoke=dict(dr.SMOKE)))
    assert reply.status == 201, f"a pilot without the smoke scenario was refused: {reply.status} {reply.text[:300]}"
    plan = reply.json
    assert plan["ready"] is True, plan["not_ready"]
    block = plan[dr.KIND]
    assert block["pilot"] is True and block["scenarios"] == left and plan["scenarios"] == left
    assert block["smoke"] == {"scenario": left[0], "replicate": 0}, block["smoke"]


def test_dr_the_first_scenario_is_the_plans_own_first_whatever_order_was_asked(world: Any) -> None:
    """The plan keeps its scenarios in the setup's order: the smoke is the first of those."""
    dr = support()
    left = without_the_smoke()
    plan = world.planned_pilot(scenarios=list(reversed(left)), smoke=dict(dr.SMOKE))
    assert plan[dr.KIND]["scenarios"] == left
    assert plan[dr.KIND]["smoke"] == {"scenario": left[0], "replicate": 0}, plan[dr.KIND]["smoke"]


def test_dr_a_pilot_that_holds_its_smoke_scenario_keeps_it(world: Any) -> None:
    dr = support()
    plan = world.planned_pilot(smoke=dict(dr.SMOKE))
    assert plan[dr.KIND]["smoke"] == dr.SMOKE
    assert world.planned_pilot()[dr.KIND]["smoke"] is None, "a pilot that names no smoke was given one"


def test_dr_a_pilot_without_the_smoke_scenario_runs_to_its_end(world: Any) -> None:
    """It records its two sides on the scenarios it names and ships nothing."""
    dr = support()
    left = without_the_smoke()
    plan, job = world.pilot(scenarios=left, smoke=dict(dr.SMOKE))
    name = job["name"]
    assert job["status"] == "done", (job, world.log(name))
    for side in dr.SIDES:
        assert {dr.tape_head(tape)["scenario"] for tape in world.tapes(name, side)} == set(left), side
    assert not world.demo_json(name).exists()


def test_dr_a_pilots_smoke_scenario_the_setup_does_not_hold_is_refused(world: Any) -> None:
    """Leaving the smoke scenario out is not naming one that does not exist."""
    reply = world.post_plan(world.pilot_body(scenarios=without_the_smoke(), smoke={"scenario": "no_such_scenario", "replicate": 0}))
    assert reply.status == 400 and reply.error == "bad_request", (reply.status, reply.text[:300])
    assert reply.json.get("reason") == "unknown_scenario", reply.json


@pytest.mark.parametrize("replicate", [1, -1, "0"])
def test_dr_a_pilots_smoke_at_a_replicate_other_than_0_is_refused(world: Any, replicate: Any) -> None:
    dr = support()
    reply = world.post_plan(world.pilot_body(scenarios=without_the_smoke(), smoke={"scenario": dr.SMOKE["scenario"], "replicate": replicate}))
    assert reply.status == 400 and reply.error == "bad_request", (reply.status, reply.text[:300])


def test_dr_a_recording_must_hold_its_smoke_scenario(world: Any) -> None:
    """A plan that is not a pilot is still refused when its scenarios leave the smoke's out."""
    dr = support()
    reply = world.post_plan(world.body(scenarios=without_the_smoke(), smoke=dict(dr.SMOKE)))
    assert reply.status == 400, (reply.status, reply.text[:300])
    assert reply.json.get("reason") == "wrong_field", reply.json
    assert dr.KIND not in {plan["kind"] for plan in world.api.items(f"/systems/{world.sys}/plans")}
