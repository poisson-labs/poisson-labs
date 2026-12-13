"""PP.31: a plan of any kind whose cap comes out as none.

It is made (201) and priced as far as its other checks let it, and is not ready, `no_cap`: its
sentence says what to do, its `next` is the approve command, and no figure stands in for the cap.
The fix kind's and the recording kind's own tests hold the same beside their worlds
(`tests/f15_fix/test_f15_priced.py`, `tests/demo_recording/test_dr_plan.py`).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

import f11_system as system
import pp_support as pp


def plans(world: Any) -> str:
    return f"/systems/{world.sys}/plans"


def capless(worlds: Any) -> Any:
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A, pp.B)})
    pp.smoke(world, pp.A, pp.B)
    world.baseline()
    world.relay(drop=["cap"])
    return world


def is_no_cap(world: Any, plan: dict) -> None:
    assert plan["ready"] is False and plan["cap_usd"] is None, plan
    assert plan["not_ready"]["reason"] == "no_cap" and plan["not_ready"]["sentence"] == pp.NO_CAP, plan["not_ready"]
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']}", plan["not_ready"]
    assert "$0" not in str(plan["not_ready"]) and "capped" not in str(plan["not_ready"]).lower()
    ran = len(world.sweeps(dry=False))
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert len(world.sweeps(dry=False)) == ran and not (world.job_folder(plan["name"]) / "job.json").is_file()
    assert not [c for c in world.commands() if any("--max-cost" in word for word in c)]


@pytest.mark.parametrize("kind, rollouts", [("smoke", 2), ("baseline", 4), ("compare", 4)])
def test_pp_31_a_measured_plan_with_no_cap_is_made_priced_and_not_ready(worlds: Any, kind: str, rollouts: int) -> None:
    """PP.31: with no cap in the request and none in the setup file, a measured plan answers
    201, carries its estimate, its dry run and its measure, has `cap_usd` null, and is not ready,
    `no_cap`. Starting it is refused and no job exists."""
    world = capless(worlds)
    plan = world.api.post(plans(world), {"where": "this_machine", "kind": kind, "scenarios": [pp.A, pp.B]}).must_be(201).json
    is_no_cap(world, plan)
    assert plan["episodes"] == rollouts and plan["sweep"]["plan"]["rollouts"] == rollouts
    assert plan["measure"]["unmeasured"] == [] and plan["estimate_source"]
    assert Decimal(plan["estimate_usd"]) == Decimal(plan["measure"]["usd_per_rollout"]) * rollouts > 0


@pytest.mark.parametrize("kind", ("smoke", "baseline"))
def test_pp_31_an_unmeasured_plan_with_no_cap_says_no_cap_first(worlds: Any, kind: str) -> None:
    """PP.31, PP.27: with no cap and no measure the reason is `no_cap`; the estimate is null,
    never "0", and the measure block is carried."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A, pp.B), "drop": ["cap"]})
    plan = world.api.post(plans(world), {"where": "this_machine", "kind": kind, "scenarios": [pp.A, pp.B]}).must_be(201).json
    is_no_cap(world, plan)
    assert plan["estimate_usd"] is None and plan["measure"]["unmeasured"] == [pp.A, pp.B]


def test_pp_31_an_experiment_plan_with_no_cap_says_no_cap(worlds: Any) -> None:
    """PP.31: an experiment plan with no cap is made and is not ready, `no_cap`, as any kind."""
    world = capless(worlds)
    body = {"where": "this_machine", "kind": "experiment", "max_mde": "0.10", "arms": {"b": {"kind": "model", "model": system.CUSTOMER_MODEL}}}
    plan = world.api.post(plans(world), body).must_be(201).json
    assert plan["ready"] is False and plan["cap_usd"] is None
    assert plan["not_ready"]["reason"] == "no_cap" and plan["not_ready"]["sentence"] == pp.NO_CAP, plan["not_ready"]
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']}"
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")


@pytest.mark.parametrize("kind", ("pin", pytest.param("board", marks=pytest.mark.waits("the board kind of plan"))))
def test_pp_31_a_pin_or_board_plan_with_no_cap_says_no_cap(worlds: Any, kind: str) -> None:
    """PP.31: a pin's and a board's plan with no cap is made and is not ready, `no_cap`.

    The pin plan is asked for with `pin_of` naming one conversation of a run on record, as a
    pin plan must be: a request with no `pin_of` is a bad request."""
    world = capless(worlds)
    body: dict[str, Any] = {"where": "this_machine", "kind": kind}
    if kind == "pin":
        run = world.api.get(f"/systems/{world.sys}/runs").must_be(200).json["items"][0]["name"]
        body["pin_of"] = {"run": run, "scenario": pp.A, "seed": 0}
    plan = world.api.post(plans(world), body).must_be(201).json
    assert plan["ready"] is False and plan["cap_usd"] is None
    assert plan["not_ready"]["reason"] == "no_cap" and plan["not_ready"]["sentence"] == pp.NO_CAP, plan["not_ready"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")


@pytest.mark.parametrize("bad", [5, 5.5, "-5.00", "5e2", "", "five", "$5.00"])
def test_pp_31_a_cap_that_is_not_a_money_string_is_a_bad_request(worlds: Any, bad: Any) -> None:
    """PP.31: a `cap_usd` sent that is not a money string is still 400 `bad_request`, and no
    plan is made."""
    world = capless(worlds)
    asked = len(world.sweeps(dry=True))
    world.api.post(plans(world), {"where": "this_machine", "kind": "baseline", "cap_usd": bad}).must_be_error(400, "bad_request")
    assert len(world.sweeps(dry=True)) == asked


def test_pp_31_a_cap_sent_with_a_file_that_holds_none_is_the_plans_cap(worlds: Any) -> None:
    """PP.31: on the same file, a plan sent a cap carries it and is not `no_cap`. The file is
    still one nobody accepted with a cap in it, and the plan says that."""
    world = capless(worlds)
    plan = world.planned(kind="baseline", cap_usd="4.25")
    assert plan["cap_usd"] == "4.25" and plan["estimate_usd"] is not None
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "setup_unaccepted", plan["not_ready"]
