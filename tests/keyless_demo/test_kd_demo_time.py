"""Where the demo's time goes, on the real recording, filed with the run's results.

The screen times each of its six steps (`demo_step_seconds`). These tests file what is inside
steps 3 and 5: how long Prove's sweep ran for each of the two runs, and how long the
conversations themselves took, as Prove timed each one. The difference between a step and its
conversations is what the demo spends around them: starting Prove, planning, listing the runs,
scoring.
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime
from typing import Any


def _at(line: dict) -> datetime:
    return datetime.fromisoformat(str(line["at"]).replace("Z", "+00:00"))


def test_the_two_runs_conversations_are_timed_one_by_one(real_ran: Any, record_property: Any) -> None:
    """Each conversation of the demo's two runs has a time of its own in Prove's rows. Filed:
    for each run its count, the sum of its conversations' seconds and the middle one
    (`demo_conversation_seconds`)."""
    from poisson_prove.store import Store

    system = real_ran.ok().shown.address()[2]
    store = real_ran.stage.cwd / system / "prove-runs"
    runs = sorted(one.name for one in store.iterdir() if (one / "manifest.json").is_file())
    assert len(runs) == 2, runs
    filed = []
    for run in runs:
        took = [float(row["wall_time"]) for row in Store(str(store)).read(run).to_dict("records")]
        assert took and all(one > 0 for one in took), run
        filed.append(f"{len(took)}:{sum(took):.1f}:{statistics.median(took):.3f}")
    record_property("demo_conversation_seconds", " ".join(filed))


def test_each_runs_job_says_when_its_sweep_started_and_finished(real_ran: Any, record_property: Any) -> None:
    """Each of the two jobs logs the start of Prove's sweep and its end. Filed: the seconds
    between them, to the second (`demo_sweep_seconds`), baseline first."""
    real_ran.ok()
    jobs = real_ran.stage.lab_home() / "jobs"
    filed = []
    for folder in sorted(jobs.iterdir(), key=lambda one: one.stat().st_mtime):
        log = folder / "log.jsonl"
        if not log.is_file():
            continue
        lines = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
        started = [one for one in lines if one.get("line") == "Prove's sweep started."]
        finished = [one for one in lines if one.get("line") == "Prove's sweep finished."]
        assert len(started) == 1 and len(finished) == 1, (folder.name, lines)
        filed.append(f"{(_at(finished[0]) - _at(started[0])).total_seconds():.0f}")
    assert len(filed) == 2, filed
    record_property("demo_sweep_seconds", " ".join(filed))


def test_each_run_says_when_it_was_planned_and_when_it_finished(real_ran: Any, record_property: Any) -> None:
    """Prove's own events for each run say when the run was planned and when it finished, and
    the job's log when Prove was started and when the job had read its result. Filed for each
    run, baseline first (`demo_sweep_parts`): the seconds from Prove's start to the run being
    planned (starting Prove, importing, planning), the seconds the run's conversations took by
    its events, and the seconds from the run's end to the job's last line."""
    system = real_ran.ok().shown.address()[2]
    store = real_ran.stage.cwd / system / "prove-runs"
    jobs = real_ran.stage.lab_home() / "jobs"
    logs = []
    for folder in sorted(jobs.iterdir(), key=lambda one: one.stat().st_mtime):
        log = folder / "log.jsonl"
        if log.is_file():
            lines = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
            logs.append((_at(next(one for one in lines if one.get("line") == "Prove's sweep started.")), _at(lines[-1])))
    runs = sorted(one for one in store.iterdir() if (one / "manifest.json").is_file())
    assert len(runs) == 2 and len(logs) == 2, (runs, logs)
    filed = []
    for run, (started, ended) in zip(runs, logs, strict=True):
        events = [json.loads(line) for line in (run / "events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        planned = _at(next(one for one in events if one.get("kind") == "planned"))
        finished = _at(next(one for one in events if one.get("kind") == "finished"))
        assert planned <= finished
        filed.append(f"{(planned - started).total_seconds():.1f}:{(finished - planned).total_seconds():.1f}:{(ended - finished).total_seconds():.1f}")
    record_property("demo_sweep_parts", " ".join(filed))
