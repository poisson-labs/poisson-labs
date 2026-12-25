"""A plan to pin a conversation is refused because the folder still holds the code it failed on
only when the run's record says all of what the run measured: its tree, its setup file's digest
and its counts. A record that lacks one stands for nothing, and the plan is made."""

from __future__ import annotations

import json
from typing import Any

import pytest

from test_kd_pin_still_fails import planned, worse_pair

pytestmark = pytest.mark.server


@pytest.mark.parametrize("key", ["tree", "setup_sha256", "repeats"])
def test_a_record_that_lacks_one_of_them_is_not_the_folders_code(world: Any, key: str) -> None:
    comparison, pair = worse_pair(world)
    of = {"comparison": comparison["name"], "scenario": pair["scenario"], "seed": pair["seed"]}
    world.plan("pin", pin_of=of).must_be_error(409, "refused", "not_resolved_here")
    file = world.job_folder(comparison["name"]) / "job.json"
    held = json.loads(file.read_text(encoding="utf-8"))
    for run in held["runs"]:
        run.pop(key, None)
    file.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
    world.backend.restart()
    planned(world, of)
