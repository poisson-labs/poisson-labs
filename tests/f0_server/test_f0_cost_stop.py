"""A sweep Prove itself stops for cost is a cap stop.

The server passes `--max-cost` to no Prove command: the gateway holds a job's cap, and the one
cap stop a job meets is the gateway's. Should Prove ever stop a run for cost itself, it prints
its `sweep/1` with `stopped_by: "max_cost"` and exits 3, and that end is still read as the
gateway's cap stop is: the job is `stopped`, `stop_reason` `cap`, with no verdict, and it is not
a failure of Prove's. Any other exit 3 is still a failed job with Prove's own line
(`test_f0_server_fixes.py`, 3).

Prove's stop is played by `prove_as_it_is.py`, beside this file.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from f0_support import Lab, q, shared_support, value_of

HERE = Path(__file__).resolve().parent
CAP_LINE = "Stopped at the cap, with no verdict."


def stops_at_the_cap(lab: Lab) -> None:
    (lab.tools.folder / "as_it_is.json").write_text(json.dumps({"exit_3": "max_cost"}), encoding="utf-8")
    command = lab.tools.bin / "poisson-prove"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "prove_as_it_is.py"}" "$@"\n', encoding="utf-8")
    command.chmod(0o755)


def sweeps(lab: Lab) -> list[list[str]]:
    return [c for c in lab.ran("poisson-prove") if "sweep" in c and "--dry-run" not in c]


def log_lines(lab: Lab, job: str) -> list[str]:
    return [one["line"] for one in lab.api.items(f"/jobs/{q(job)}/log")]


def test_a_priced_baseline_prove_stopped_at_the_cap_is_stopped_at_the_cap(lab: Lab) -> None:
    stops_at_the_cap(lab)
    plan, job = shared_support.run_to_end(lab.api, lab.fx, "baseline")
    assert value_of(sweeps(lab)[-1], "--max-cost") == [] and "--max-cost" not in sweeps(lab)[-1], "the sweep was given Prove's own cap"
    assert (job["status"], job["stop_reason"], job["result"]) == ("stopped", "cap", None), log_lines(lab, job["name"])
    assert job["progress"]["episodes_done"] == 4 and job["progress"]["episodes_total"] == 6
    lines = log_lines(lab, job["name"])
    assert lines[-1].startswith(CAP_LINE), lines
    assert not [line for line in lines if "error" in line.lower()], lines
    # It is no baseline: the system's baseline is the one it had.
    held = lab.api.get(f"/systems/{lab.s}/baseline").must_be(200).json
    assert held["run"]["name"] != job["name"]


def test_a_priced_comparison_prove_stopped_at_the_cap_has_no_verdict(lab: Lab) -> None:
    stops_at_the_cap(lab)
    plan, job = shared_support.run_to_end(lab.api, lab.fx, "compare")
    assert value_of(sweeps(lab)[-1], "--max-cost") == [] and "--max-cost" not in sweeps(lab)[-1]
    assert (job["status"], job["stop_reason"], job["result"]) == ("stopped", "cap", None), log_lines(lab, job["name"])
    assert log_lines(lab, job["name"])[-1].startswith(CAP_LINE)
    # No diff and no check were asked of a run that stopped early, and what is served has no verdict.
    assert not [c for c in lab.ran("poisson-prove") if "diff" in c or "check" in c]
    served = lab.api.get(f"/comparisons/{q(job['name'])}").must_be(200).json
    assert served["verdict"] is None


def test_the_file_of_a_job_prove_stopped_at_the_cap_names_no_failure(lab: Lab) -> None:
    """It ended as a cap stop ends, and its file says nothing failed."""
    stops_at_the_cap(lab)
    _, job = shared_support.run_to_end(lab.api, lab.fx, "baseline")
    assert job["status"] == "stopped"
    files = [p for p in (lab.home / "jobs").rglob("job.json")] if (lab.home / "jobs").is_dir() else []
    held = [json.loads(p.read_text(encoding="utf-8")) for p in files]
    mine = [h for h in held if h.get("job", {}).get("name") == job["name"]]
    assert mine and all(not h.get("failed") for h in mine), mine
