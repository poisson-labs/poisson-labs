"""A stand-in for `poisson-trace` that refuses what real Trace refuses (poisson-trace 0.2.0).

The frozen stand-in beside the loader (`tests/contract/standins/trace_cli.py`) prints its stored
document for any `where` or `compare` command line. Real Trace does not: with no `trace.toml` it
needs the outcomes that count as a failure named, one `--event` each, and it refuses a name that
no conversation of the run (for `compare`, of either run) ended with. This one is put in front
of the frozen stand-in by `test_f0_trace_events.py`, refuses those two command lines with real
Trace's own exit codes and lines, and hands every other command line on unchanged.

    no `--event`                 exit 2, "--event is required: no trace.toml here gives the failures"
    an `--event` nothing carries exit 1, "unknown event X; the run carries the outcomes: ..."

A run's outcomes are read from the stand-in store the command names with `--store`.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
FROZEN = Path(__file__).resolve().parents[1] / "contract" / "standins" / "trace_cli.py"


def _frozen() -> object:
    spec = importlib.util.spec_from_file_location("frozen_trace_cli", FROZEN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _outcomes(store: str, run: str) -> set[str]:
    file = Path(store) / run / "rows.jsonl"
    if not file.is_file():
        return set()
    rows = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {row["outcome"] for row in rows if isinstance(row.get("outcome"), str)}


def _refuse(code: int, line: str, verb: str, argv: list[str]) -> int:
    with open(HOME / "commands.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"tool": "poisson-trace", "argv": argv, "cwd": os.getcwd(), "refused": code}) + "\n")
    sys.stderr.write(f"error: {line}\n  next: poisson-trace {verb} --help\n")
    return code


def main(argv: list[str]) -> int:
    frozen = _frozen()
    verb = next((a for a in argv if a in ("where", "compare")), None)
    if verb is None:
        return frozen.main(argv)
    runs, events, store = [], [], ""
    i = 0
    while i < len(argv):
        name, eq, value = argv[i].partition("=")
        if name in frozen.TAKES:
            if not eq:
                i += 1
                value = argv[i] if i < len(argv) else ""
            if name == "--event":
                events.append(value)
            elif name == "--store":
                store = value
        elif not argv[i].startswith("--") and argv[i] != verb:
            runs.append(argv[i])
        i += 1
    if not events:
        return _refuse(2, "--event is required: no trace.toml here gives the failures", verb, argv)
    carried = set().union(*(_outcomes(store, run) for run in runs)) if runs else set()
    missing = sorted(set(events) - carried)
    if missing:
        whose = "the run carries" if verb == "where" else "the runs carry"
        return _refuse(1, f"unknown event {', '.join(missing)}; {whose} the outcomes: {', '.join(sorted(carried)) or 'none'}", verb, argv)
    return frozen.main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
