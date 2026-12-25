"""A run an earlier version kept still reads.

A run version 0.1.2 kept holds its name, its role, Prove's own id for it, the commit it ran on, a
digest of the agent's core, its arm and what it spent, and nothing of what these tests hold. The
lab says what that record says, says it does not know the rest, and guesses none of it.
"""

from __future__ import annotations

from typing import Any

import pytest

import f22_repos as repos
from f22_world import BOTH, MEASURED, ONE, said

#: Every key a run's kept entry has in version 0.1.2 (`runs` in a job's `job.json`).
KEPT_BY_0_1_2 = ("name", "role", "prove_run", "commit", "core_sha256", "arm", "spent_usd")


def as_0_1_2(world: Any, job: str) -> None:
    def older(run: dict) -> None:
        for key in [one for one in run if one not in KEPT_BY_0_1_2]:
            del run[key]

    world.rewrite(job, older)


@pytest.mark.parametrize("place", ["", repos.SUPPORT], ids=["at_the_top", "in_a_folder"])
def test_f22_111_an_old_full_run_reads_and_nothing_is_guessed(worlds: Any, place: str) -> None:
    """The folder still stands exactly as the run ran it, with nothing beyond its commit, so every
    value could be worked out. None is said."""
    world = worlds(place=place)
    before = world.full_run()
    said(before, *MEASURED[:3], "repeats")
    as_0_1_2(world, before["name"])
    after = world.record(before["name"])
    assert said(after, *MEASURED) == (None,) * len(MEASURED)
    for key in ("id", "name", "role", "commit", "episodes", "cost_usd", "created_at", "started", "prove"):
        assert after[key] == before[key], key


@pytest.mark.parametrize("kind", ["compare", "fix", "experiment a"])
def test_f22_111_an_old_run_of_a_commit_is_not_read_as_clean(worlds: Any, kind: str) -> None:
    """An export's old record says `dirty: false` of its commit. That is not a clean tree on
    record: `dirty` never saw a file git was not told of."""
    world = worlds(conversations=BOTH)
    world.full_run()
    old = repos.head(world.top)
    world.edit("agent/app.py", "# a change nobody committed")
    job, side = world.on_commit(kind, old)
    before = world.records(job["name"])
    said(before[side], "tree")
    as_0_1_2(world, job["name"])
    after = world.records(job["name"])
    assert after[side]["commit"] == before[side]["commit"] and after[side]["commit"]["dirty"] is False
    for record, was in zip(after, before, strict=True):
        assert said(record, *MEASURED) == (None,) * len(MEASURED), record["name"]
        assert (record["role"], record["commit"], record["cost_usd"]) == (was["role"], was["commit"], was["cost_usd"])


def test_f22_111_a_new_run_beside_an_old_one_says_everything(worlds: Any) -> None:
    """An old baseline is still the one a comparison is paired with; the comparison's own run is
    made by this version, and its record is whole."""
    world = worlds()
    before = world.full_run()
    as_0_1_2(world, before["name"])
    world.edit("agent/app.py", "# a change nobody committed")
    _, job = world.compare(scenarios=ONE)
    assert job["status"] == "done", world.log(job["name"])
    record = world.records(job["name"])[-1]
    tree, setup, date, counts = said(record, "tree", "setup_sha256", "pinned_date", "repeats")
    assert tree and setup == world.ran_as(record, "setup_sha256") and date == world.today() and counts == {"order-status": 2}
    comparison = world.comparison(job["name"])
    assert comparison["runs"]["before"]["name"] == before["name"] and comparison["runs"]["after"]["name"] == record["name"]
    assert said(world.record(before["name"]), *MEASURED) == (None,) * len(MEASURED)
