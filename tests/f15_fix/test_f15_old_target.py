"""The old side's code is checked before anything is spent.

A fix check whose old side would not run the old commit's code starts no sweep. The plan looks
at the old commit's own tree and is not ready, `old_side_not_old_code`; a job whose export does
not hold the setup's entry point fails with that reason before the old side's sweep, having
spent nothing.
"""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = [pytest.mark.server, pytest.mark.git]

REASON = "old_side_not_old_code"


def test_a_plan_whose_old_commit_holds_the_entry_point_is_ready(world: Any) -> None:
    plan = world.planned()
    assert plan["ready"] is True, plan["not_ready"]
    assert not (world.job_folder(plan["name"]) / "old-check").exists(), "the plan left its look at the old commit behind"


def test_a_plan_whose_old_commit_lacks_the_entry_point_is_not_ready_and_starts_nothing(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.fix import _plan as plans

    looked: list[str] = []

    def outside(export: Any) -> bool:
        looked.append(str(export))
        return True

    monkeypatch.setattr(plans, "entry_outside", outside)
    plan = world.planned()
    assert looked, "the plan did not look at the old commit's tree"
    assert plan["ready"] is False and plan["not_ready"]["reason"] == REASON, plan["not_ready"]
    assert plan["not_ready"]["sentence"], plan["not_ready"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert world.runs_made() == [], "a sweep ran"
    assert not (world.job_folder(plan["name"]) / "old-check").exists(), "the plan left its look at the old commit behind"


def test_a_job_whose_export_lacks_the_entry_point_fails_before_the_old_sides_sweep(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.fix import _plan as plans

    plan = world.planned()
    assert plan["ready"] is True, plan["not_ready"]
    monkeypatch.setattr(plans, "entry_outside", lambda export: True)
    started = world.start(plan["name"]).must_be(202).json
    job = world.wait(started["name"])
    assert (job["status"], job["result"]) == ("failed", None), job
    assert REASON in str(job.get("stop_reason")) or any("old code" in line for line in world.log(job["name"])), world.log(job["name"])
    assert world.runs_made() == [], "the old side's sweep ran before its code was checked"
    assert job["progress"]["spent_usd"] in (None, "0"), job["progress"]
    assert not (world.job_folder(job["name"]) / "old").exists(), "the export was left behind"
