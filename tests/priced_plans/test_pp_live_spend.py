"""A running job's spend is the gateway's tally as it goes: a person watching a run sees what it
has spent so far, not $0 until a side ends. O26's `progress.spent_usd`, which the dashboard and
the chat print as they follow a job, is the job's spend before this sweep plus what its gateway
has counted in it so far. When the job ends it is the gateway's tally, as before."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import f11_support as s
import pp_support as pp

SLOW = [{"id": "order-status", "input": "tool lookup_order; ask One; sleep 3000; ask Two"}]


def test_a_running_jobs_spend_is_what_its_gateway_has_counted(worlds: Any) -> None:
    world = worlds(system_options={"scenarios": SLOW})
    pp.smoke(world, "order-status")
    plan = world.planned(kind="baseline", scenarios=["order-status"])
    assert plan["ready"] is True, plan["not_ready"]
    name = world.start(plan["name"]).must_be(202).json["name"]
    asked = world.provider.count()
    s.until(lambda: world.job(name)["status"] == "running" and world.provider.count() > asked)
    # The provider has the first call before the gateway has its answer, and counts it. The second
    # call leaves three seconds after that answer: the spend is read above 0 before it, or not at all.
    looks: list[Any] = []

    def counted_or_too_late() -> bool:
        second = world.provider.count() > asked + 1
        looks.append(world.job(name)["progress"]["spent_usd"])
        return second or (looks[-1] is not None and Decimal(looks[-1]) > 0)

    s.until(counted_or_too_late)
    spent = looks[-1]
    world.stop(name)
    world.wait(name)
    assert spent is not None and Decimal(spent) > 0, f"a running job's spend reads {spent!r} after a priced call"
