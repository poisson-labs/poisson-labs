"""A stand-in for `poisson-prove` that refuses what real Prove refuses today (Prove at 00daf79).

The frozen stand-in beside the loader (`tests/contract/standins/prove_cli.py`) takes scenario ids
on its command line, holds `--max-cost` on any spec and prints a document when it stops. Real
Prove does none of the three. This one is put in front of it by `test_f0_server_fixes.py`, reads
which of real Prove's behaviours to keep from `$POISSON_STANDIN_HOME/as_it_is.json`, and hands
every other command line to the frozen stand-in unchanged. It runs no model and spends nothing.

    {"no_filter": true}     `sweep` takes one bare word, its spec's path: one bare word that is
                            no file is refused (exit 1), two or more are a wrong command line
                            (exit 2)
    {"no_cost": true}       the spec declares no [cost]: `--max-cost` is refused (exit 1)
    {"refuse_all": true}    every dry run is refused (exit 1), with or without scenarios
    {"refuse_with_next": true}
                            every dry run is refused (exit 1) as Prove refuses a design it
                            cannot power: an `error:` line, then a `next:` line naming a
                            command with figures
    {"exit_3": "none" | "no_key" | "max_rollouts"}
                            a sweep that runs ends with exit 3 after its work: with no document,
                            with a document that has no `stopped_by`, or stopped by
                            `--max-rollouts`
    {"exit_3": "max_cost"}  a priced sweep Prove itself stopped for cost with conversations
                            left: four of six done, its `sweep/1` printed with
                            `stopped_by: "max_cost"`, exit 3. The lab gives Prove
                            no `--max-cost`, so the cap in the document is a made-up one
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
FROZEN = Path(__file__).resolve().parents[1] / "contract" / "standins" / "prove_cli.py"
NO_COST_LINE = ("--max-cost has nothing to hold on this machine: prove.toml declares no [cost], "
                "so your agent's own calls are not priced")
ALL_ERRORED_LINE = "stopped  every rollout errored: 6 of 6 rollouts had no outcome"
COST_STOP_LINE = "stopped  at --max-cost: 4 of 6 rollouts ran, the rest were not started"
REFUSED_WITH_NEXT = ("underpowered design: no single condition can be flagged at this size",
                     "poisson-prove sweep prove.toml --replicates 6417 --max-mde 0.8765")


def _frozen():
    spec = importlib.util.spec_from_file_location("frozen_prove_cli", FROZEN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _refuse(frozen, code: int, line: str) -> int:
    frozen._record("poisson-prove")
    sys.stderr.write(f"error: {line}\n")
    return code


def main(argv: list[str]) -> int:
    frozen = _frozen()
    try:
        how = json.loads((HOME / "as_it_is.json").read_text(encoding="utf-8"))
    except OSError:
        how = {}
    if "sweep" not in argv:
        return frozen.main(argv)
    opts, words = frozen._options(argv)
    bare = [w for w in words if w != "sweep"]
    dry = bool(opts.get("--dry-run"))
    if how.get("refuse_all") and dry:
        return _refuse(frozen, 1, "prove.toml, line 3: target is missing")
    if how.get("refuse_with_next") and dry:
        frozen._record("poisson-prove")
        sys.stderr.write(f"error: {REFUSED_WITH_NEXT[0]}\n  next: {REFUSED_WITH_NEXT[1]}\n")
        return 1
    if how.get("no_filter") and len(bare) > 1:
        return _refuse(frozen, 2, "unrecognized arguments: " + " ".join(bare[1:]))
    if how.get("no_filter") and bare and not Path(bare[0]).is_file():
        return _refuse(frozen, 1, f"no sweep spec at {bare[0]}")
    if how.get("no_cost") and "--max-cost" in opts:
        return _refuse(frozen, 1, NO_COST_LINE)
    if how.get("exit_3") and not dry:
        return _exit_3(frozen, opts, how["exit_3"])
    return frozen.main(argv)


def _exit_3(frozen, opts: dict, how: str) -> int:
    """A sweep that did its work and ended with exit 3: for a reason that is not the cap, or,
    with `max_cost`, stopped by Prove itself at the cap with conversations left."""
    frozen._record("poisson-prove")
    store = frozen._store(opts)
    store.mkdir(parents=True, exist_ok=True)
    run_id = f"prove-run-made-errored-{os.urandom(2).hex()}"
    folder = store / run_id
    folder.mkdir()
    created = "2026-11-25T12:00:00Z"
    (folder / "manifest.json").write_text(json.dumps({"run_id": run_id, "run_name": str(opts.get("--name")), "created_at": created}))
    with open(folder / "events.jsonl", "a", encoding="utf-8") as f:
        for kind, detail in (("planned", {"run_id": run_id, "rollouts": 6}), ("started", {"run_id": run_id}),
                             ("progress", {"done": 4, "kept": 4, "errored": 0, "total": 6} if how == "max_cost" else
                              {"done": 6, "kept": 0, "errored": 6, "total": 6}),
                             ("finished", {"status": "partial", "kept": 4} if how == "max_cost" else {"status": "complete", "kept": 0})):
            f.write(json.dumps({"schema": "poisson.run-event/1", "at": frozen._stamp(), "kind": kind, "detail": detail}) + "\n")
    (folder / "rows.jsonl").write_text("", encoding="utf-8")
    frozen._entry(folder, run_id, created, {"done": 6, "errored": 6, "spent": 0.0}, "complete")
    doc = {"schema": "poisson-prove.sweep/1", "verdict": "stopped", "sentence": "every rollout errored",
           "run_id": run_id, "run_name": str(opts.get("--name")),
           "cost": {"compute_usd": 0.0, "agent_usd_per_rollout": None, "agent_usd": None, "agent_basis": None,
                    "total_usd": None, "cap_usd": None},
           "status": "complete", "rows": 6, "with_outcome": 0, "no_outcome": 6, "next": []}
    if how == "max_rollouts":
        doc["stopped_by"] = "max_rollouts"
    if how == "max_cost":
        cap = float(opts.get("--max-cost") or 5.0)
        doc.update(sentence="stopped at --max-cost", status="partial", rows=4, with_outcome=4, no_outcome=0, stopped_by="max_cost",
                   cost={"compute_usd": 0.0, "agent_usd_per_rollout": cap / 4, "agent_usd": cap, "agent_basis": "declared",
                         "total_usd": cap, "cap_usd": cap})
        frozen._entry(folder, run_id, created, {"done": 4, "errored": 0, "spent": cap}, "partial")
        sys.stdout.write(json.dumps(doc, indent=2) + "\n")
        sys.stderr.write(COST_STOP_LINE + "\n")
        return 3
    if how != "none":
        sys.stdout.write(json.dumps(doc, indent=2) + "\n")
    sys.stderr.write(ALL_ERRORED_LINE + "\n")
    return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
