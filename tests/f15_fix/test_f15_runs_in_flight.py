"""A fix check's two runs, by their names, while the job goes.

A fix job runs two sweeps, the old side's and then the new side's, and holds each run under its
job's name and its side (`<job>-old`, `<job>-new`) once that side's sweep ends. Prove lists each
run from the moment its sweep starts writing it. While a side runs, the list of runs does not give
that run a name made from Prove's number (`<system>-run-N`), and the conversations the side has
finished so far are served under the name the job will hold it by, so a page showing the running
job can draw them.
"""

from __future__ import annotations

import json
import time
from typing import Any

import pytest

from f15_support import TERMINAL, q, until

pytestmark = pytest.mark.server

SLOW_OLD = {"delay_ms": {"default": 0, "scenarios": {"refund-simple": 400}}}
SLOW_NEW = {"delay_ms": {"default": 0, "scenarios": {"sc-slow": 400}}}


def side_going(world: Any, side: str) -> bool:
    """Whether the given side's sweep has finished at least one conversation."""
    made = [p for p in world.store.iterdir() if p.is_dir() and p.name.startswith(f"prove-run-f15-{side}-")]
    return any("progress" in (p / "events.jsonl").read_text(encoding="utf-8") for p in made if (p / "events.jsonl").is_file())


def listed(world: Any) -> list[str]:
    return [run["name"] for run in world.api.items(f"/systems/{world.s}/runs")]


def started(world: Any) -> str:
    plan = world.planned()
    assert plan["ready"] is True, plan["not_ready"]
    return world.start(plan["name"]).must_be(202).json["name"]


def stop(world: Any, job: str) -> None:
    world.api.post(f"/jobs/{q(job)}/stop", {}).must_be(200)
    world.wait(job)


def test_while_the_old_side_runs_its_conversations_are_served_as_the_jobs_old_run(worlds: Any) -> None:
    world = worlds(control=SLOW_OLD)
    before = set(listed(world))
    job = started(world)
    until(lambda: side_going(world, "old"), 30)
    assert world.job(job)["status"] == "running"
    extra = [name for name in listed(world) if name not in before]
    assert extra == [], f"while {job}'s old side runs the list of runs holds {extra}"
    rows = world.api.get(f"/runs/{q(job + '-old')}/rows").must_be(200).json
    assert rows["kind"] == "row" and len(rows["items"]) >= 1, "no finished conversation is served under the old side's name"
    for row in rows["items"]:
        assert row["scenario"] and "outcome" in row and "seed" in row
    world.api.get(f"/runs/{q(job + '-new')}/rows").must_be_error(404, "not_found")
    stop(world, job)


def test_while_the_new_side_runs_its_conversations_are_served_as_the_jobs_new_run(worlds: Any) -> None:
    world = worlds(control=SLOW_NEW)
    before = set(listed(world))
    job = started(world)
    until(lambda: side_going(world, "new"), 60)
    assert world.job(job)["status"] == "running"
    extra = [name for name in listed(world) if name not in before]
    assert extra == [f"{job}-old"], f"while {job}'s new side runs the list of runs holds {extra}"
    world.api.get(f"/runs/{q(job + '-old')}/rows").must_be(200)
    rows = world.api.get(f"/runs/{q(job + '-new')}/rows").must_be(200).json
    assert rows["kind"] == "row" and len(rows["items"]) >= 1, "no finished conversation is served under the new side's name"
    stop(world, job)


def test_from_start_to_end_the_list_of_runs_names_only_the_jobs_own_runs(worlds: Any) -> None:
    """Read again and again from the job's start to its end, between its sweeps too: every run
    the list gains is one of the job's two, by its name."""
    world = worlds(control=SLOW_NEW)
    before = set(listed(world))
    job = started(world)
    seen: set[str] = set()
    deadline = time.monotonic() + 90
    while world.job(job)["status"] not in TERMINAL:
        assert time.monotonic() < deadline, f"{job} did not end"
        seen |= {name for name in listed(world) if name not in before}
    seen |= {name for name in listed(world) if name not in before}
    assert seen <= {f"{job}-old", f"{job}-new"}, f"the list of runs named {sorted(seen - {f'{job}-old', f'{job}-new'})}"
    assert world.job(job)["status"] == "done", json.dumps(world.job(job))
    assert {f"{job}-old", f"{job}-new"} <= set(listed(world))
