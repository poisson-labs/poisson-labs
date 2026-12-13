"""A stand-in for `poisson-prove` whose `runs --json` is shaped as Prove 0.5.0 prints it.

The frozen stand-in beside the loader (`tests/contract/standins/prove_cli.py`) lists each run with
`episodes`, `cost_usd`, `captured_steps` and `captured_text`. Prove 0.5.0 prints none of the four.
An entry of its `poisson-prove.runs/1` holds exactly these keys:

    number, run_id, run_name, status, backend, target_id, t_unit, rows, no_outcome, created_at,
    poisson_prove_version

Prove 0.6.0 adds keys and takes none away. One of them is read by the server: `cost`, an object
whose `total_usd` is what a priced run cost. With `PROVE_RUNS_COST_TOTAL` set, each entry here
carries that object with that total, after the eleven keys.

This one is put in front of the frozen stand-in by `test_f0_real_prove_runs.py`. It hands every
command line to the frozen stand-in unchanged, and for `runs` prints the frozen document with each
entry rewritten to those eleven keys: `rows` and `no_outcome` are the frozen entry's own counts,
and nothing says whether steps or text were captured or what the run cost. The store's rows are
untouched, so a run's stored spans are what they were. It runs no model and spends nothing.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import sys
from pathlib import Path

FROZEN = Path(__file__).resolve().parents[1] / "contract" / "standins" / "prove_cli.py"

#: The keys of one entry of Prove 0.5.0's `runs/1`, in the order it prints them.
ENTRY_KEYS = ("number", "run_id", "run_name", "status", "backend", "target_id", "t_unit", "rows", "no_outcome", "created_at",
              "poisson_prove_version")


def _frozen():
    spec = importlib.util.spec_from_file_location("frozen_prove_cli", FROZEN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def as_0_5(entry: dict, number: int) -> dict:
    """One frozen entry as Prove 0.5.0 would list the same run."""
    tally = entry.get("tally") if isinstance(entry.get("tally"), dict) else {}
    rows = entry.get("rows", tally.get("rows", entry.get("episodes")))
    return {"number": number, "run_id": entry["run_id"], "run_name": entry.get("run_name") or entry["run_id"],
            "status": entry.get("status", "complete"), "backend": "local", "target_id": "agent", "t_unit": "turns",
            "rows": rows, "no_outcome": entry.get("no_outcome", tally.get("no_outcome", 0)), "created_at": entry.get("created_at"),
            "poisson_prove_version": "0.5.0"}


def main(argv: list[str]) -> int:
    frozen = _frozen()
    if "runs" not in argv:
        return frozen.main(argv)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = frozen.main(argv)
    if code != 0:
        sys.stdout.write(out.getvalue())
        return code
    doc = json.loads(out.getvalue())
    listed = [e for e in doc["runs"] if isinstance(e, dict)]
    # Prove numbers its runs from the newest, 1 first.
    doc["runs"] = [as_0_5(entry, len(listed) - index) for index, entry in enumerate(listed)]
    total = os.environ.get("PROVE_RUNS_COST_TOTAL")
    if total:
        for entry in doc["runs"]:
            rows = entry["rows"] or 0
            entry["cost"] = {"agent_usd_per_rollout": None, "agent_basis": None, "rollouts": rows, "agent_usd": None,
                             "compute_usd": None, "total_usd": float(total)}
    sys.stdout.write(json.dumps(doc, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
