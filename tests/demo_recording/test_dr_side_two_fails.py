"""A recording that fails on its change side has spent what both sides spent: its end is written
at its ledger's total, never at the base side's figure alone."""

from __future__ import annotations

import importlib
import json
from decimal import Decimal
from typing import Any

import pytest

pytestmark = pytest.mark.server

RECORDING = "poisson_labs.demo_recording._job"


def test_a_recording_whose_change_side_fails_after_its_calls_were_billed_has_spent_both_sides(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A pilot whose change side made its calls, each billed and written to the job's ledger
    by the side's gateway, and then failed on an error the job did not expect, straight after
    its gateway closed. The job ends failed, and its spend is the ledger's total over the base
    and the change side, on the job as it is served and as it is kept."""
    import dr_read

    job_module = importlib.import_module(RECORDING)
    close = job_module.session_close
    closed: list[int] = []

    def closing(session: Any) -> None:
        close(session)
        closed.append(1)
        if len(closed) == 2:
            raise RuntimeError("the change side failed after its calls were billed")

    monkeypatch.setattr(job_module, "session_close", closing)
    rec = dr_read.run_once(world, pilot=True)
    assert rec.job is not None, rec.error
    job = rec.job
    assert job["status"] == "failed", job
    by_side: dict[str, Decimal] = {}
    for line in rec.ledger:
        by_side[line["side"]] = by_side.get(line["side"], Decimal(0)) + Decimal(str(line["cost_usd"]))
    assert set(by_side) == {"base", "change"} and all(spent > 0 for spent in by_side.values()), by_side
    total = sum(by_side.values(), Decimal(0))
    kept = json.loads((rec.folder / "job.json").read_text(encoding="utf-8"))["job"]
    for where, progress in (("served", job["progress"]), ("kept", kept["progress"])):
        assert progress["spent_usd"] is not None and Decimal(progress["spent_usd"]) == total, (
            f"the job's ledger holds ${total} ({by_side}); the job as {where} says it spent {progress['spent_usd']}")
