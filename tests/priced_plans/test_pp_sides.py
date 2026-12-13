"""PP.28 and PP.32 on one-sided jobs: each side is measured by its own agent model, and the
gateway alone holds the cap.

A compare's one running side is the change side: under a `model` or `local` arm it is measured
by lines of the arm's model only. The two-sided kinds hold the same beside their own worlds
(`tests/f15_fix/test_f15_priced.py`, `tests/f15_fix/test_f15_job.py`,
`tests/demo_recording/test_dr_priced.py`, `tests/demo_recording/test_dr_paid_path.py`).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

import f11_system as system
import pp_support as pp
from gateway_watch import watch_gateways


def test_pp_28_a_side_is_measured_by_its_own_agent_model(pair: Any) -> None:
    """PP.28: a compare's side on another model is measured apart from the baseline's: lines of
    the setup's model leave it unmeasured, its estimate null and the plan not ready; lines of its
    own model price it, at that model's row."""
    arm = {"kind": "model", "model": system.CUSTOMER_MODEL}
    pp.smoke(pair, pp.A, pp.B)
    pair.baseline()
    assert pair.planned(kind="compare")["ready"] is True
    plan = pair.planned(kind="compare", arm=arm)
    pp.is_not_measured(plan, [pp.A, pp.B])
    assert plan["measure"]["conversations"] == 0
    pp.smoke(pair, pp.A, arm=arm)
    pp.is_not_measured(pair.planned(kind="compare", arm=arm), [pp.B])
    pp.smoke(pair, pp.B, arm=arm)
    again = pair.planned(kind="compare", arm=arm)
    costly = pp.the_line(pair, again["measure"]["costliest"]["job"], pp.B)
    pp.is_priced(again, pp.line_usd(costly), 4)
    assert costly["agent_model"] == system.CUSTOMER_MODEL


LATER = "the experiment and board kinds of job"


@pytest.mark.parametrize("kind", (pytest.param("experiment", marks=pytest.mark.waits(LATER)), "pin",
                                  pytest.param("board", marks=pytest.mark.waits(LATER))))
def test_pp_28_each_side_of_a_later_kind_is_measured_separately(pair: Any, kind: str) -> None:
    """PP.28: a plan of several sides carries one measure block a side, in the order of its
    `sides`; one unmeasured side makes its estimate null and the plan not ready, `not_measured`.

    The pin plan is asked for with `pin_of` and no `arm`, a field a pin plan refuses. Its one
    side is the working tree, on the scenario `pin_of` names: with no conversation of that
    scenario on record the side is unmeasured."""
    if kind == "pin":
        pp.smoke(pair, pp.A)
        pair.baseline(scenarios=[pp.A])
        run = pair.api.get(f"/systems/{pair.sys}/runs").must_be(200).json["items"][0]["name"]
        plan = pair.planned(kind="pin", pin_of={"run": run, "scenario": pp.B, "seed": 0})
        assert list(plan["sides"]) == ["new"]
    else:
        pp.smoke(pair, pp.A, pp.B)
        pair.baseline()
        arm = {"kind": "model", "model": system.CUSTOMER_MODEL}
        body = {"kind": kind, "arms": {"b": arm}, "max_mde": "0.10"} if kind == "experiment" else {"kind": kind, "arm": arm}
        plan = pair.planned(**body)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_measured", plan["not_ready"]
    assert plan["estimate_usd"] is None
    assert isinstance(plan["sides"], dict) and list(plan["measure"]) == list(plan["sides"])
    assert any(block["unmeasured"] for block in plan["measure"].values())


@pytest.mark.parametrize("kind, priced", [("smoke", False), ("smoke", True), ("baseline", True), ("compare", True)])
def test_pp_32_no_command_carries_max_cost_and_the_gateway_is_given_the_cap(pair: Any, monkeypatch: Any, kind: str, priced: bool) -> None:
    """PP.32: across a job, priced or not, no Prove command (dry run or sweep) carries
    `--max-cost`. The job's gateway is given the plan's cap."""
    if priced:
        pp.smoke(pair, pp.A, pp.B)
    if kind == "compare":
        pair.baseline()
    seen = watch_gateways(monkeypatch)
    plan = pair.planned(kind=kind, scenarios=[pp.A, pp.B], cap_usd="3.75")
    assert plan["ready"] is True and (plan["estimate_usd"] is not None) is priced, plan["not_ready"]
    job = pp.ended(pair, plan)
    assert job["status"] == "done", pair.log(job["name"])
    assert not [c for c in pair.commands() if any("--max-cost" in word for word in c)], "a Prove command carries --max-cost"
    assert seen and [Decimal(one["cap_usd"]) for one in seen] == [Decimal("3.75")] * len(seen), seen
    assert Decimal(job["progress"]["spent_usd"]) == sum((pp.line_usd(line) for line in pp.lines(pair, job["name"])), Decimal(0))


def test_pp_32_the_jobs_spend_is_the_gateways_and_not_proves(pair: Any, monkeypatch: Any) -> None:
    """PP.32: a job's `spent_usd` is its gateway's tally. Where Prove's own document reports
    another spend, the gateway's figure stands."""
    pp.smoke(pair, pp.A, pp.B)
    watch_gateways(monkeypatch, spent=["0.123456"])
    job = pp.ended(pair, pair.planned(kind="baseline"))
    assert job["status"] == "done", pair.log(job["name"])
    assert Decimal(job["progress"]["spent_usd"]) == Decimal("0.123456")
