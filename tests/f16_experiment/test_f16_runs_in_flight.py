"""An experiment's two runs, by their names, while the job goes.

An experiment runs side `a`'s sweep and then side `b`'s, and holds each run under its job's name
and its side (`<job>-a`, `<job>-b`) once that side's sweep ends. Prove lists each run from the
moment its sweep starts writing it. While a side runs, the list of runs does not give that run a
name made from Prove's number (`<system>-run-N`), and the conversations the side has finished so
far are served under the name the job will hold it by, so a page showing the running job can
draw them.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from f16_support import ExLab, q, shared_support, wait

TERMINAL = ("done", "stopped", "failed")


def side_going(lab: ExLab, side: str) -> bool:
    """Whether the given side's sweep has finished at least one conversation."""
    for manifest in lab.tools.store.glob("prove-run-made-*/manifest.json"):
        held = json.loads(manifest.read_text(encoding="utf-8"))
        events = Path(manifest).parent / "events.jsonl"
        if held.get("f16", {}).get("side") == side and events.is_file() and "progress" in events.read_text(encoding="utf-8"):
            return True
    return False


def until(what: Any, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < deadline, "the side did not start in time"
        time.sleep(0.05)


def listed(lab: ExLab) -> list[str]:
    return [run["name"] for run in lab.api.items(f"/systems/{lab.s}/runs")]


def started(lab: ExLab) -> str:
    plan = lab.plan()
    return shared_support.start(lab.api, plan["name"]).must_be(202).json["name"]


def stop(lab: ExLab, job: str) -> None:
    lab.api.post(f"/jobs/{q(job)}/stop", {}).must_be(200)
    wait(lab.api, job)


def test_while_side_a_runs_its_conversations_are_served_as_the_jobs_a_run(lab: ExLab) -> None:
    lab.prove(run={"a": {"delay_ms": 400}})
    before = set(listed(lab))
    job = started(lab)
    until(lambda: side_going(lab, "a"), 30)
    assert lab.api.get(f"/jobs/{q(job)}").must_be(200).json["status"] == "running"
    extra = [name for name in listed(lab) if name not in before]
    assert extra == [], f"while {job}'s side a runs the list of runs holds {extra}"
    rows = lab.api.get(f"/runs/{q(job + '-a')}/rows").must_be(200).json
    assert rows["kind"] == "row" and len(rows["items"]) >= 1, "no finished conversation is served under side a's name"
    for row in rows["items"]:
        assert row["scenario"] and "outcome" in row and "seed" in row
    lab.api.get(f"/runs/{q(job + '-b')}/rows").must_be_error(404, "not_found")
    stop(lab, job)


def test_while_side_b_runs_its_conversations_are_served_as_the_jobs_b_run(lab: ExLab) -> None:
    lab.prove(run={"b": {"delay_ms": 400}})
    before = set(listed(lab))
    job = started(lab)
    until(lambda: side_going(lab, "b"), 60)
    assert lab.api.get(f"/jobs/{q(job)}").must_be(200).json["status"] == "running"
    extra = [name for name in listed(lab) if name not in before]
    assert extra == [f"{job}-a"], f"while {job}'s side b runs the list of runs holds {extra}"
    lab.api.get(f"/runs/{q(job + '-a')}/rows").must_be(200)
    rows = lab.api.get(f"/runs/{q(job + '-b')}/rows").must_be(200).json
    assert rows["kind"] == "row" and len(rows["items"]) >= 1, "no finished conversation is served under side b's name"
    stop(lab, job)


def test_from_start_to_end_the_list_of_runs_names_only_the_jobs_own_runs(lab: ExLab) -> None:
    """Read again and again from the job's start to its end, between its sweeps too: every run
    the list gains is one of the job's two, by its name."""
    lab.prove(run={"b": {"delay_ms": 200}})
    before = set(listed(lab))
    job = started(lab)
    seen: set[str] = set()
    deadline = time.monotonic() + 90
    while lab.api.get(f"/jobs/{q(job)}").must_be(200).json["status"] not in TERMINAL:
        assert time.monotonic() < deadline, f"{job} did not end"
        seen |= {name for name in listed(lab) if name not in before}
    seen |= {name for name in listed(lab) if name not in before}
    own = {f"{job}-a", f"{job}-b"}
    assert seen <= own, f"the list of runs named {sorted(seen - own)}"
    assert lab.api.get(f"/jobs/{q(job)}").must_be(200).json["status"] == "done"
    assert own <= set(listed(lab))
