"""A fix check is the one a person said yes to: when the setup file is another one by the time its
job starts, or by the time its second side does, the run is not made and the job says to plan again."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import f15_support as f15
import pytest
from lab_queue import waiting

pytestmark = pytest.mark.server

SETUP_CHANGED = "poisson.toml changed after this plan was made, so it is not the plan you approved. Plan again."


def edited(world: Any) -> None:
    file = Path(world.folder) / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8") + "\n# Another line.\n", encoding="utf-8")


def test_a_setup_file_changed_while_it_waited_stops_it_before_a_side_runs(worlds: Any) -> None:
    world = worlds()
    plan = world.planned()
    assert plan["ready"] is True, plan["not_ready"]
    with waiting(world.backend):
        world.start(plan["name"]).must_be(202)
        edited(world)
    job = world.wait(plan["name"])
    assert job["status"] == "failed" and world.log(plan["name"])[-1] == SETUP_CHANGED, world.log(plan["name"])
    assert world.runs_made() == []


def test_one_changed_as_the_old_side_runs_stops_it_before_the_new(worlds: Any) -> None:
    world = worlds(control={"delay_ms": {"default": 0, "scenarios": {f15.FAILING[0]: 400}}})
    plan = world.planned()
    world.start(plan["name"]).must_be(202)
    f15.until(world.runs_made)
    edited(world)
    job = world.wait(plan["name"])
    assert job["status"] == "failed" and world.log(plan["name"])[-1] == SETUP_CHANGED, world.log(plan["name"])
    assert len(world.runs_made()) == 1, "the new side was run on a file nobody was shown"
