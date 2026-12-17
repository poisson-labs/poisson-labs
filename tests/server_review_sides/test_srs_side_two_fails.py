"""A job of two sides that fails on its second side has spent what both sides spent.

The job's own ledger holds a line for every call its gateways billed, on either side. A second
side that fails before the job has written its progress leaves the progress at the first side's
figure; the job's end is then written at the ledger's total, which is what was spent.
"""

from __future__ import annotations

import importlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

EXPERIMENT = "poisson_labs.experiment._job"


def fail_the_second_side(monkeypatch: pytest.MonkeyPatch, module: str, home: Path, billed: dict[str, str]) -> list[str]:
    """Make the job's second side fail the way no job expects, straight after its gateway
    closed: each side's gateway is closed as the job closes it, a ledger line is written for
    the side as its gateway writes one for a billed call, and the second side then raises.
    Returns the list the sides closed are added to."""
    job = importlib.import_module(module)
    close = job.session_close
    sides = list(billed)
    closed: list[str] = []

    def closing(session: Any) -> None:
        close(session)
        if len(closed) >= len(sides):
            return
        side = sides[len(closed)]
        closed.append(side)
        folder = max((path for path in (home / "jobs").iterdir() if path.is_dir()), key=lambda path: path.stat().st_mtime_ns)
        with open(folder / "ledger.jsonl", "a", encoding="utf-8") as ledger:
            ledger.write(json.dumps({"side": side, "ordinal": 0, "namespace": "agent", "cost_usd": billed[side]}) + "\n")
        if len(closed) == len(sides):
            raise RuntimeError("the second side failed after its call was billed")

    monkeypatch.setattr(job, "session_close", closing)
    return closed


def test_an_experiment_whose_second_side_fails_after_a_billed_call_has_spent_both_sides(lab: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """An experiment whose side a billed $0.10 and whose side b billed $0.20 and then failed
    on an error the job did not expect: the job ends failed and its spend is $0.30, the
    ledger's total, on the job as it is served and as it is kept."""
    lab.measured()
    closed = fail_the_second_side(monkeypatch, EXPERIMENT, lab.home, {"a": "0.10", "b": "0.20"})
    _, job = lab.run()
    assert closed == ["a", "b"], f"the job closed the gateways of {closed}"
    assert job["status"] == "failed", job
    kept = json.loads((lab.home / "jobs" / job["name"] / "job.json").read_text(encoding="utf-8"))["job"]
    for where, progress in (("served", job["progress"]), ("kept", kept["progress"])):
        assert progress["spent_usd"] is not None and Decimal(progress["spent_usd"]) == Decimal("0.30"), (
            f"the job's ledger holds $0.30 over its two sides; the job as {where} says it spent {progress['spent_usd']}")


@pytest.mark.parametrize("progress, ledger, spent", [
    ("0.10", ["0.10", "0.20"], "0.30"),        # the second side's calls were never added to the progress
    ("0.30", ["0.10", "0.20"], "0.30"),        # the two agree
    (None, ["0.10", "0.20"], "0.30"),          # no tally was handed over
    ("0.10", [], "0.10"),                      # a job with no ledger keeps what its progress says
    ("0", ["0.000001"], "0.000001"),
])
def test_a_jobs_end_is_written_at_its_ledgers_total_when_that_is_the_larger(tmp_path: Path, progress: str | None, ledger: list[str],
                                                                             spent: str) -> None:
    """The one place a job's end is written takes the larger of what its progress says and what
    its ledger adds up to: the ledger holds every billed call, so the job never ends at less."""
    jobs = importlib.import_module("poisson_labs.server._jobs")
    folder = tmp_path / "job"
    folder.mkdir()
    if ledger:
        (folder / "ledger.jsonl").write_text("".join(json.dumps({"side": side, "cost_usd": cost}) + "\n"
                                                     for side, cost in zip(("old", "new"), ledger)), encoding="utf-8")
    saved: list[dict[str, Any]] = []

    class Lab:
        jobs = {"j": {"job": {"status": "running", "progress": {"spent_usd": progress, "episodes_done": 3}}, "plan": "p"}}

        def log(self, name: str, line: str) -> None:
            pass

        def job_folder(self, name: str) -> Path:
            return folder

        def stamp(self) -> str:
            return "2026-12-16T00:00:00Z"

        def save_job(self, name: str, job: dict[str, Any] | None = None) -> None:
            saved.append(dict(job or {}))

    worker = jobs.Worker.__new__(jobs.Worker)
    worker.lab = Lab()
    worker._ended("j", Lab.jobs["j"]["job"], {"status": "failed"}, "The job stopped on a failure the lab did not expect.")
    assert saved and saved[-1]["status"] == "failed", saved
    assert Decimal(saved[-1]["progress"]["spent_usd"]) == Decimal(spent), saved[-1]["progress"]
    assert saved[-1]["progress"]["episodes_done"] == 3, saved[-1]["progress"]
