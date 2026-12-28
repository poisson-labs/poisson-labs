"""A pin job is the one a person said yes to: when the setup file, or the finding it was planned from,
is another one by the time the job starts, nothing is recorded and the job says to plan again. One that
runs on an earlier job's recorded replies starts only while that recording is there."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import f17_support  # noqa: F401 - puts tests/contract on the path, where the queue's helper is
import pytest
from lab_queue import waiting

SETUP_CHANGED = "poisson.toml changed after this plan was made, so it is not the plan you approved. Plan again."
FINDING_CHANGED = "The finding's file changed after this plan was made, so it is not the plan you approved. Plan again."


@pytest.mark.parametrize("what", ["the setup file", "the finding"])
def test_a_file_changed_while_it_waited_stops_it_before_anything_is_recorded(world: Any, what: str) -> None:
    finding = Path(world.lay_hunt())
    plan = world.planned({"finding": str(finding)})
    assert plan["ready"] is True, plan["not_ready"]
    file = Path(world.folder) / "poisson.toml" if what == "the setup file" else finding
    before = len(world.runs_made())
    with waiting(world.backend):
        world.start(plan["name"]).must_be(202)
        file.write_text(file.read_text(encoding="utf-8") + "\n# Another line.\n", encoding="utf-8")
    job = world.wait(plan["name"])
    assert job["status"] == "failed", job
    assert world.log(plan["name"])[-1] == (SETUP_CHANGED if what == "the setup file" else FINDING_CHANGED)
    assert len(world.runs_made()) == before


def test_a_plan_whose_finding_is_another_one_is_not_ready(world: Any) -> None:
    finding = Path(world.lay_hunt())
    plan = world.planned({"finding": str(finding)})
    finding.write_text(finding.read_text(encoding="utf-8") + "\n# Another line.\n", encoding="utf-8")
    now = world.api.get(f"/plans/{plan['name']}").must_be(200).json
    assert now["ready"] is False and now["not_ready"]["reason"] == "setup_changed" and now["not_ready"]["sentence"] == FINDING_CHANGED
    refused = world.start(plan["name"])
    refused.must_be_error(409, "refused", "setup_changed")
    assert refused.json["sentence"] == FINDING_CHANGED


@pytest.mark.parametrize("waited", [False, True], ids=["ready", "waited"])
def test_a_plan_on_a_job_s_recording_that_is_gone_starts_nothing(world: Any, waited: bool) -> None:
    _, first = world.recorded()
    assert first["status"] == "done", world.log(first["name"])
    plan = world.planned(recording=first["name"])
    assert plan["ready"] is True, plan["not_ready"]
    if waited:
        world.backend._running.lab.plans[plan["name"]]["plan"].update(
            ready=False, not_ready={"reason": "key_missing", "sentence": "A key was not found.", "next": None, "names": None})
    assert world.api.get(f"/plans/{plan['name']}").must_be(200).json["ready"] is True, "it waits for nothing now"
    [tape] = world.tapes(first["name"])["new"]
    tape.unlink()
    before = len(world.runs_made())
    now = world.api.get(f"/plans/{plan['name']}").must_be(200).json
    assert now["ready"] is False and now["not_ready"]["reason"] == "no_recording", now["not_ready"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert len(world.runs_made()) == before
