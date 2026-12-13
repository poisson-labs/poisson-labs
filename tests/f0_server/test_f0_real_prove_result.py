"""What Prove's `runs/1` does not say of a run is read from the run's rows, in the result record
and in a conversation's facts.

Prove's entry for a run (0.5.0 and 0.6.0) holds no `mode`, no `model` and no `pinned_date`. The
lab's own harness writes all three on every row it runs, under `meta.lab`; the result record's
run reads them there, and says `null` where the rows hold none or do not agree. Prove 0.6.0
prints what a priced run cost as the entry's `cost.total_usd`; a run with no kept document of
its job reads its cost there.

A handoff between agents is stored as a span of kind `tool` and is no tool call. A
conversation's facts leave it out of `tools_called`, as the result record and the runs file do.
"""

from __future__ import annotations

import copy
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import prove_0_5_runs
from f0_support import Lab
from test_f0_result_handoffs import HANDOFF, ROW, SETUP, _Lab

HERE = Path(__file__).resolve().parent

#: A run as the server holds it when Prove 0.5.0 listed it: the entry's own eleven keys.
RUN = {"name": "desk-base-1", "role": "baseline", "started": None, "captured": {"steps": False},
       "prove": {"number": 1, "run_id": "run-1", "run_name": "desk-base-1", "status": "complete", "backend": "local",
                 "target_id": "desk", "t_unit": "turns", "rows": 2, "no_outcome": 0, "created_at": "2026-12-07T16:00:21Z",
                 "poisson_prove_version": "0.5.0"}}
LAB = {"mode": "replay", "model": "gpt-5.2", "pinned_date": "2024-12-09"}


def rows(*records: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Stored rows, each with the lab's own record given for it (`None`: the row holds none)."""
    out = []
    for index, record in enumerate(records):
        row = copy.deepcopy(ROW)
        row["replicate_index"] = index
        if record is not None:
            row["meta"]["lab"] = dict(record)
        out.append(row)
    return out


def run_part(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stored: list[dict[str, Any]]) -> dict[str, Any]:
    from poisson_labs.server import _result as results
    from poisson_labs.server import _setup as setups
    from poisson_labs.server import _tools as tools

    monkeypatch.setattr(tools, "rows", lambda folder, run_id: stored)
    setup = setups.Setup(SETUP)
    return results.run_part(_Lab(), tmp_path, setup, copy.deepcopy(RUN), results.Names(setup))


def test_the_entry_here_is_proves_own() -> None:
    assert tuple(RUN["prove"]) == prove_0_5_runs.ENTRY_KEYS


def test_a_runs_mode_model_and_pinned_date_are_read_from_its_rows(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    part = run_part(monkeypatch, tmp_path, rows(LAB, LAB))
    assert (part["mode"], part["model"], part["pinned_date"]) == ("replay", "gpt-5.2", "2024-12-09"), part


def test_rows_with_no_record_of_the_labs_say_nothing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    part = run_part(monkeypatch, tmp_path, rows(None, None))
    assert (part["mode"], part["model"], part["pinned_date"]) == (None, None, None), part


def test_a_fact_the_rows_do_not_agree_on_is_not_said(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """One run has one mode, one model and one date. Rows that hold two are not summed up as
    either; the facts they agree on are still said."""
    part = run_part(monkeypatch, tmp_path, rows(LAB, {**LAB, "model": "gpt-4.1"}))
    assert (part["mode"], part["model"], part["pinned_date"]) == ("replay", None, "2024-12-09"), part


def test_a_row_with_no_record_beside_rows_with_one_does_not_hide_theirs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    part = run_part(monkeypatch, tmp_path, rows(LAB, None))
    assert (part["mode"], part["model"], part["pinned_date"]) == ("replay", "gpt-5.2", "2024-12-09"), part


def test_a_conversations_facts_leave_a_handoff_out_of_tools_called() -> None:
    from poisson_labs.server import _lab as labs

    record = labs.Lab.row_record(_Lab(), "run-1", copy.deepcopy(ROW))
    assert record["tools_called"] == ["lookup_order", "issue_refund"], record["tools_called"]
    assert HANDOFF not in record["tools_called"]


def test_a_priced_runs_cost_is_its_jobs_spend_and_never_proves_entry(labs: Any) -> None:
    """Prove 0.6.0 lists a priced run with `cost`, an object whose `total_usd` is what Prove
    says the run cost. A run a job of this lab made says the job's `progress.spent_usd` as its
    cost, the gateway's tally, whatever Prove's entry or kept document says; only a run no job of
    this lab made reads Prove's entry."""
    lab: Lab = labs()
    command = lab.tools.bin / "poisson-prove"
    command.write_text(f'#!/bin/sh\nPROVE_RUNS_COST_TOTAL=0.37 exec "{sys.executable}" "{HERE / "prove_0_5_runs.py"}" "$@"\n',
                       encoding="utf-8")
    command.chmod(0o755)
    runs = lab.api.items(f"/systems/{lab.s}/runs")
    assert runs
    made_by = {}
    for record in (lab.home / "jobs").glob("*/job.json"):
        held = json.loads(record.read_text(encoding="utf-8"))
        for one in held.get("runs") or []:
            made_by[one.get("prove_run")] = held["job"]["name"]
    for run in runs:
        assert Decimal(str(run["prove"]["cost"]["total_usd"])) == Decimal("0.37"), run["prove"]
        job_name = made_by.get(run["prove"].get("run_id")) or made_by.get(run.get("tool_id"))
        if job_name is not None:
            spent = lab.api.get(f"/jobs/{job_name}").must_be(200).json["progress"].get("spent_usd")
            assert run["cost_usd"] == spent or (spent is not None and run["cost_usd"] is not None
                                                and Decimal(run["cost_usd"]) == Decimal(spent)), (run["name"], run["cost_usd"], spent)
        else:
            assert isinstance(run["cost_usd"], str) and Decimal(run["cost_usd"]) == Decimal("0.37"), (run["name"], run["cost_usd"])
