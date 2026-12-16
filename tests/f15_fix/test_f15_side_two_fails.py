"""A fix job that fails on its new side has spent what both sides spent: its end is written at
its ledger's total, never at the old side's figure alone."""

from __future__ import annotations

import importlib
import json
from decimal import Decimal
from typing import Any

import pytest

pytestmark = pytest.mark.server

FIX = "poisson_labs.fix._job"
BILLED = {"old": "0.10", "new": "0.20"}


def test_a_fix_whose_new_side_fails_after_a_billed_call_has_spent_both_sides(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each side's gateway is closed as the job closes it, and a ledger line is written for
    the side as its gateway writes one for a billed call: $0.10 on the old side, $0.20 on the
    new. The new side then fails on an error the job did not expect. The job ends failed and
    its spend is the ledger's total, on the job as it is served and as it is kept."""
    job_module = importlib.import_module(FIX)
    close = job_module.session_close
    closed: list[str] = []

    def closing(session: Any) -> None:
        close(session)
        if len(closed) >= len(BILLED):
            return
        side = list(BILLED)[len(closed)]
        closed.append(side)
        folder = max((path for path in (world.home / "jobs").iterdir() if path.is_dir()), key=lambda path: path.stat().st_mtime_ns)
        with open(folder / "ledger.jsonl", "a", encoding="utf-8") as ledger:
            ledger.write(json.dumps({"side": side, "ordinal": 0, "namespace": "agent", "cost_usd": BILLED[side]}) + "\n")
        if len(closed) == len(BILLED):
            raise RuntimeError("the new side failed after its call was billed")

    monkeypatch.setattr(job_module, "session_close", closing)
    _, job = world.run()
    assert closed == ["old", "new"], f"the job closed the gateways of {closed}"
    assert job["status"] == "failed", job
    folder = world.home / "jobs" / job["name"]
    lines = [json.loads(line) for line in (folder / "ledger.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    total = sum((Decimal(str(line["cost_usd"])) for line in lines), Decimal(0))
    assert total >= Decimal("0.30"), lines
    kept = json.loads((folder / "job.json").read_text(encoding="utf-8"))["job"]
    for where, progress in (("served", job["progress"]), ("kept", kept["progress"])):
        assert progress["spent_usd"] is not None and Decimal(progress["spent_usd"]) == total, (
            f"the job's ledger holds ${total} over its two sides; the job as {where} says it spent {progress['spent_usd']}")
