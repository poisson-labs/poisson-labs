"""The month's cap of the pull request check: a job stopped before it started spent nothing, and
counts at nothing."""

from __future__ import annotations

from decimal import Decimal
from typing import Any


def action(world: Any) -> Any:
    return world.api.with_(client="action")


def action_plan(world: Any, cap: str = "2.00") -> dict[str, Any]:
    body = {"kind": "baseline", "where": "this_machine", "cap_usd": cap}
    world.measure(body)
    made = action(world).post(f"/systems/{world.sys}/plans", body)
    assert made.status == 201 and made.json["ready"] is True, (made.status, made.json)
    return made.json


def o24(world: Any, plan: dict[str, Any], month: str) -> Any:
    return action(world).post(f"/plans/{plan['name']}/start", {"month_cap_usd": month})


def test_a_job_stopped_while_it_waited_has_spent_nothing_and_takes_nothing_of_the_month(world: Any) -> None:
    """One check's job runs and a second, on another commit, waits behind it. The second is
    stopped before it starts: it ends `stopped` with `progress.spent_usd` "0", and the month's
    cap counts it at nothing, so a later plan that fits what the first job spent starts."""
    world.how(delay_ms=600)
    first = o24(world, action_plan(world), "100.00")
    assert first.status == 202, (first.status, first.json)
    try:
        world.commit("another commit")
        second = o24(world, action_plan(world), "100.00")
        assert second.status == 202, (second.status, second.json)
        waiting = world.job(second.json["name"])
        assert waiting["status"] == "queued", f"the second job did not wait behind the first: {waiting['status']}"
        world.stop(second.json["name"])
        stopped = world.job(second.json["name"])
        assert stopped["status"] == "stopped", stopped
        world.stop(first.json["name"])
        one = world.wait(first.json["name"], 120)
        spent = Decimal(one["progress"]["spent_usd"])
        world.commit("a third commit")
        later = o24(world, action_plan(world), str(Decimal("2.00") + spent))
        assert stopped["progress"]["spent_usd"] is not None and Decimal(stopped["progress"]["spent_usd"]) == 0, (
            f"a job stopped before it started says it spent {stopped['progress']['spent_usd']!r}; with {spent} spent this month "
            f"and a month cap of {Decimal('2.00') + spent}, a $2.00 plan answered {later.status} {(later.json or {}).get('reason')}")
        assert later.status == 202, (later.status, later.json)
    finally:
        for job in world.api.items("/jobs"):
            if job["status"] in ("queued", "running"):
                world.api.post(f"/jobs/{job['name']}/stop")
