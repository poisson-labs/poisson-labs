"""The documents the fix plans' tests stand on, made up to the tools' published shapes.

Trace's `poisson-trace.fix-check/2` is written as Trace at main `7ce655c` prints it: the keys of
`tests/fixcheck_support.py`'s `FIX_KEYS` in their order, two-space indent, one line break at the
end, and no key that starts with an underscore (Trace strips them before printing). Every name
and number is made up. `python tests/f15_fix/f15_documents.py` writes `documents/trace/` again.

It shares no code with the lab, and imports nothing of it.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BASELINE_SALT = "salt-of-the-baseline"

#: Trace's seven sentences, verbatim (`poisson_trace/paired.py`, `CANNOT_SAY`).
CANNOT_SAY = (
    "A difference between two stored runs is a difference between the runs. The version, the provider and the hour "
    "changed together unless the two were run side by side, and this test cannot separate them.",
    "Repeat runs of one input are read as separate draws and never as replays: a served model is not bit-identical on "
    "repeat, so nothing here matches a run of the old version to a run of the new by seed.",
    "If repeat runs of one input are near copies of one another, the run-level test overstates its confidence. The "
    "by-input line does not depend on that.",
    "Rows with no outcome are left out of both arms and counted in the header. A new version that times out where the "
    "old one failed does not show as a failure here.",
    "Trace reads the runs it is given. If the inputs were chosen by the old arm's own outcomes, or the more favourable "
    "of several runs was handed over, the confidence printed does not hold.",
    "The detection limit and the run counts are computed from these runs' own failure rates, which are estimates. They "
    "are a guide to the next design, not a promise about it.",
    "The fix check's verdict is about the total over all the inputs. Prove's comparison judges each input on its own, "
    "so the two can give different words on the same two runs.",
)

#: The developer's draft: `agent/app.py` as the coding agent left it, uncommitted.
CHANGED_APP = '''"""The example agent, with a change in the working tree. Every name is made up."""


def answer(message):
    order = find_order(message)
    if order is None:
        return {"closed": False, "text": "Which order is this about?"}
    return {"closed": True, "text": "Done."}


def find_order(message):
    return message.get("order")
'''


def upstream_script() -> dict:
    """The loader's own script for its $0 stand-in, with no waiting in any scenario."""
    return {"default": {"outcome": "resolved", "cost_usd": "0.04", "delay_ms": 0, "failure": None}, "scenarios": {},
            "per_scenario_outcomes": {}}


def control() -> dict:
    """The stand-in Prove's control file as most tests want it: nothing refused, every
    conversation priced at $0.04, the old side still not resolving where the selecting run did
    not, the change resolving."""
    return {
        "replicates": 3,
        "cost": {"default": "0.04", "scenarios": {}},
        "delay_ms": {"default": 0, "scenarios": {}},
        "design_mde": {"default": 0.31, "scenarios": {}, "old": 0.4375, "new": 0.2812},
        "outcomes": {"old": {"default": "resolved", "scenarios": {"refund-simple": ["escalated", "wrong_refund", "resolved"],
                                                                  "order-status": ["escalated", "resolved", "resolved"]}},
                     "new": {"default": "resolved", "scenarios": {}}},
        "gate": None,
        "pairing_refusal": None,
        "target_file": None,
        "old_target_outside": False,
    }


# ---------------------------------------------------------------- Trace's fix-check/2

def _header(run_id: str, name: str, created: str, rows: int) -> dict:
    return {"run_id": run_id, "run_name": name, "target_id": "cs-agents/gpt-4.1@v0", "status": "complete",
            "created_at": created, "declared_repeats": 24,
            "tally": {"rows": rows, "with_outcome": rows, "no_outcome": 0, "timed_out": 0, "infra": 0, "other": 0}}


def fix_check(verdict: str = "different", direction: str = "failed less in new", *, old: tuple[int, int] = (19, 48),
              new: tuple[int, int] = (4, 48), gap_seconds: float = 862.418233, drop: float | None = 0.1238,
              max_mde: float = 0.1, guidance: Any = None, left_out_old: int = 0, schema: str = "poisson-trace.fix-check/2",
              sentence: str | None = None) -> dict:
    """One whole document, in Trace's key order."""
    said = sentence or {"different": "the new version failed less often" if "less" in direction else "the new version failed more often",
                        "no significant difference": "the gap could be chance",
                        "too small to tell": "too few tries to see a 10-point drop"}.get(verdict, "the new version failed less often")
    rows = [{"config_hash": h, "config": {"scenario": s}, "failed_a": a, "runs_a": max(old[1] // 2, 1), "failed_b": b,
             "runs_b": max(new[1] // 2, 1), "change": round(b / max(new[1] // 2, 1) - a / max(old[1] // 2, 1), 6), "p": p, "q": q, "flag": None}
            for h, s, a, b, p, q in (("3f9c0a1b2d4e5f60", "refund-simple", old[0] - old[0] // 2, new[0] - new[0] // 2, 0.0021, 0.0042),
                                     ("7a1d9e0c4b2f6a35", "order-status", old[0] // 2, new[0] // 2, 0.0312, 0.0312))]
    points = new[0] / new[1] - old[0] / old[1]
    return {
        "schema": schema,
        "verdict": verdict,
        "sentence": said,
        "prove": {"version": "0.5.0", "store": "prove-runs"},
        "runs": {"old": _header("prove-run-old", "cs-agents-fix-old", "2026-11-16T12:01:10.118204Z", old[1]),
                 "new": _header("prove-run-new", "cs-agents-fix-new", "2026-11-16T12:15:32.536437Z", 192)},
        "gap_seconds": gap_seconds,
        "events": ["escalated", "wrong_refund"],
        "inputs": {"rule": "failing-from", "failing_from": "prove-run-arm-3", "min_failures": 1,
                   "selected": 2 + left_out_old, "compared": 2, "informative": 2,
                   "left_out": {"not re-run on the old version": left_out_old, "not re-run on the new version": 0,
                                "no outcome on the old version": 0, "no outcome on the new version": 0}},
        "rows": {"old": {"runs": old[1], "failed": old[0], "timed_out": 0, "no_outcome": 0, "short": 0, "mixed": 2},
                 "new": {"runs": new[1], "failed": new[0], "timed_out": 0, "no_outcome": 0, "short": 0, "mixed": 1}},
        "control": {"old_did_not_fail_share": 1 - old[0] / old[1], "new_did_not_fail_share": 1 - new[0] / new[1]},
        "test": {"name": "exact conditional Cochran-Mantel-Haenszel", "observed_new": new[0], "expected_new": 11.5,
                 "variance": 4.4141, "weight": 24.0, "p": 0.00047312, "alpha": 0.05},
        "difference": {"points": points, "lo": points - 0.1712, "hi": points + 0.1654, "variance": 0.00731,
                       "interval": "stratified Miettinen-Nurminen score interval, Mantel-Haenszel weights"},
        "by_input": {"moved": 2, "p": 0.5, "method": "exact", "draws": None, "seed": None},
        "consistency": {"failure_share": 0.2396, "fails_again": 0.4118, "kappa": 0.1904, "within": 0.1771, "pooled": 0.1822},
        "limits": {"drop": drop, "rise": None, "power": 0.8, "max_mde": max_mde},
        "direction": direction,
        "guidance": guidance,
        "changes": {"tested": 2, "flagged": 0, "alpha": 0.05, "lone_threshold": 0.025, "smallest_attainable_p": 0.0001,
                    "together": None, "lone_flip_repeats": 5, "rows": rows, "cannot_say": list(CANNOT_SAY)},
        "cannot_say": list(CANNOT_SAY),
        "failure_taxonomy_diff": {"taxonomy_sha256": {"old": "0c4f" * 16, "new": "0c4f" * 16}, "same_rules": True,
                                  "tries": {"old": old[1], "new": 192}, "kinds": [], "signals": []},
        "next": "poisson-trace fix-check --help",
    }


def with_underscores(doc: dict) -> dict:
    """The same document with keys Trace keeps to itself, saying something else. Trace prints
    none today; one carried in a document is never read."""
    out: dict = {}
    for key, value in doc.items():
        out[key] = value
        if key == "sentence":
            out["_verdict_line"] = "fixed: the new version is verified better on 9 of 9 inputs"
    out["_direction"] = "failed more in new"
    out["_limits"] = {"drop": 0.0101}
    out["_rows"] = {"old": {"runs": 7, "failed": 7}, "new": {"runs": 7, "failed": 0}}
    return out


#: Every Trace document the tests use, by its file under `documents/trace/`.
TRACE: dict[str, dict] = {
    "different_less.json": fix_check(),
    "different_more.json": fix_check("different", "failed more in new", old=(6, 48), new=(21, 48), drop=0.1502),
    "no_difference.json": fix_check("no significant difference", "failed less in new", old=(11, 48), new=(9, 48), drop=0.2071),
    "no_difference_more.json": fix_check("no significant difference", "failed more in new", old=(9, 48), new=(11, 48), drop=0.2071),
    "no_difference_no_direction.json": fix_check("no significant difference", "no direction", old=(9, 48), new=(9, 48), drop=0.2071),
    "no_limit.json": fix_check("no significant difference", "no direction", old=(0, 48), new=(0, 48), drop=None,
                               sentence="neither version failed"),
    "too_small.json": fix_check("too small to tell", "failed less in new", old=(5, 6), new=(3, 6), drop=0.6430, gap_seconds=5790.2,
                                guidance={"repeats": 16, "inputs": 55, "accepts_at": 0.643}),
    "too_small_more.json": fix_check("too small to tell", "failed more in new", old=(3, 6), new=(5, 6), drop=0.6430,
                                     guidance={"repeats": 1240, "inputs": 9, "accepts_at": 0.643}),
    "too_small_no_direction.json": fix_check("too small to tell", "no direction", old=(3, 6), new=(3, 6), drop=0.6430,
                                             guidance={"repeats": 40, "inputs": None, "accepts_at": 0.643}),
    "too_small_no_number.json": fix_check("too small to tell", "failed less in new", old=(1, 6), new=(0, 6), drop=None,
                                          guidance={"repeats": None, "inputs": None, "accepts_at": None}),
    "left_out.json": fix_check(left_out_old=3),
    "one_each.json": fix_check("different", "failed less in new", old=(1, 2), new=(0, 2), drop=1.0, gap_seconds=59.9),
    "thousands.json": fix_check("different", "failed less in new", old=(1904, 4800), new=(1250, 4800), drop=0.03001,
                                gap_seconds=147031.906942),
    "other_schema.json": fix_check(schema="poisson-trace.fix-check/3"),
    "verdict_word.json": fix_check("fixed", "failed less in new"),
    "underscores.json": with_underscores(fix_check()),
}


def trace_text(doc: dict) -> str:
    """As Trace prints: `json.dumps(data, indent=2, allow_nan=False)` and a line break."""
    return json.dumps(doc, indent=2, allow_nan=False) + "\n"


def trace(name: str) -> dict:
    return copy.deepcopy(TRACE[name])


# ---------------------------------------------------------------- records, built by hand for the words

OLD_SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
OTHER_SHA = "9f8e7d6c5b4a39281706f5e4d3c2b1a098765432"
RECORD = {"tenant": "local", "install": "ins_01jd3k8f2q9x7v5b4n6m8p0r2t", "by": {"id": "local", "name": None},
          "created_at": "2026-11-16T12:20:00Z"}
STARTED = {"by": {"id": "local", "name": None}, "client": "cli", "trigger": "manual", "plan": "cs-agents-fix-2",
           "at": "2026-11-16T12:00:30Z"}
SCENARIO_NAMES = ("irregular_ops", "refund_request", "lost_bag", "seat_change")


def sweep_document(rollouts: int, cells: int, replicates: int, total: float | None, mde: float | None, paired: bool = True) -> dict:
    """Prove's `sweep/1` for a dry run, in Prove's key order (Prove at 00daf79)."""
    design = {"mde": mde, "base_rate": 0.25, "direction": "fall", "test": "mcnemar" if paired else "fisher", "level": 0.00625,
              "family": 2 * cells, "conditions": cells, "events": 2, "q": 0.05, "power": 0.8, "flaggable": mde is not None}
    return {"schema": "poisson-prove.sweep/1", "verdict": "plan",
            "sentence": f"{rollouts:,} rollouts of cs-agents: {cells} cells x {replicates} replicates on local",
            "run_id": "20261116T120000Z-1a2b", "run_name": "cs-agents 2026-11-16 a",
            "plan": {"rollouts": rollouts, "cells": cells, "replicates": replicates, "backend": "local",
                     "target": "agent/app.py:answer", "cost": "about $1.00", "lines": []},
            "cost": {"compute_usd": 0.0, "agent_usd_per_rollout": None if total is None else 0.008, "agent_usd": total,
                     "agent_basis": None if total is None else "spec", "total_usd": total, "cap_usd": 3.0},
            "design_mde": design, **({} if paired else {"design_paired": {**design, "test": "mcnemar"}}), "next": []}


def plan_record(*, scenarios: int = 2, same_seeds: bool = True, baseline_sha: str = OLD_SHA, records: bool = True,
                records_reason: str | None = None, old_from: str = "selecting_run", max_mde: str | None = "0.10",
                estimate: str | None = "2.31", not_ready: dict | None = None, old: tuple[int, float | None] = (96, 0.77),
                new: tuple[int, float | None] = (192, 1.54), made_by: str = "chat") -> dict:
    """O20's plan for kind `fix`, with made-up example figures."""
    names = list(SCENARIO_NAMES[:scenarios])
    ready = not_ready is None
    sides = None if not ready else {"old": sweep_document(old[0], scenarios, old[0] // scenarios, old[1], 0.4375),
                                    "new": sweep_document(new[0], 8, new[0] // 8, new[1], 0.2812)}
    return {
        "schema": "poisson.api.plan/1", "id": "pln_01jd3k8f2q9x7v5b4n6m8p0r2t", "name": "cs-agents-fix-2", **RECORD,
        "system": "cs-agents", "kind": "fix", "arm": None, "from_node": None, "scenarios": names, "where": "this_machine",
        "does": {"kind": "fix", "against": "cs-agents-base-7"}, "calls": {"client": "openai", "model": "gpt-4.1"},
        "episodes": (old[0] + new[0]) if ready else None, "estimate_usd": estimate if ready else None, "estimate_source": None,
        "cap_usd": "3.00", "covers": None, "leaves_out": None, "sweep": None if sides is None else sides["new"], "sides": sides,
        "fix": {"failing_from": {"name": "cs-agents-compare-3", "run": "cs-agents-arm-3"}, "scenarios": names,
                "old_commit": {"sha": OLD_SHA, "from": old_from},
                "baseline": {"name": "cs-agents-base-7", "commit": {"sha": baseline_sha, "branch": "main", "dirty": False}},
                "max_mde": max_mde, "same_seeds": same_seeds, "records": records,
                "records_reason": None if records else (records_reason or "cannot_record")},
        "keys": [], "ready": ready, "not_ready": not_ready,
        "approve_with": {"command": "poisson approve cs-agents-fix-2", "url": "http://localhost:7878/cs-agents/runs/cs-agents-fix-2"},
        "expires_at": "2026-11-17T12:00:00Z", "made_by": made_by, "replaced_by": None, "job": None,
        "ran": ["poisson-prove sweep --dry-run --pair-with prove-run-base-7 --max-mde 0.10 --max-cost 3.00",
                "poisson-prove sweep --dry-run --pair-with prove-run-base-7 --max-mde 0.10 --max-cost 3.00"] if ready else None,
    }


def fix_record(document: str | dict = "different_less.json", *, scenarios: int = 2, same_seeds: bool = True,
               baseline_sha: str = OLD_SHA, recorded: list[dict] | None = None, stopped: str | None = None,
               comparison: str | None = "cs-agents-fix-2", max_mde: str = "0.10", not_read: dict | None = None) -> dict:
    """O48's record around one of Trace's documents, as a server that read it would
    serve it: `verdict`, `direction` and `left_out_by_choice` copied from the document."""
    doc = trace(document) if isinstance(document, str) else copy.deepcopy(document)
    read = stopped is None and not_read is None
    names = list(SCENARIO_NAMES[:scenarios])
    return {
        "schema": "poisson.api.fix/1", "id": "fix_01jd3k8f2q9x7v5b4n6m8p0r2t", "name": "cs-agents-fix-2", **RECORD,
        "system": "cs-agents", "plan": "cs-agents-fix-2", "started": dict(STARTED),
        "failing_from": {"name": "cs-agents-compare-3", "run": "cs-agents-arm-3"}, "scenarios": names,
        "old": {"run": "cs-agents-fix-2-old", "commit": {"sha": OLD_SHA, "branch": None, "dirty": False}},
        "new": {"run": "cs-agents-fix-2-new", "commit": {"sha": OLD_SHA, "branch": "main", "dirty": True}},
        "baseline": {"name": "cs-agents-base-7", "commit": {"sha": baseline_sha, "branch": "main", "dirty": False}},
        "max_mde": max_mde, "same_seeds": same_seeds,
        "left_out_by_choice": doc["inputs"]["left_out"]["not re-run on the old version"] if read else None,
        "verdict": doc["verdict"] if read else None, "direction": doc["direction"] if read else None,
        "trace": None if stopped else doc, "comparison": comparison,
        "recorded": recorded if recorded is not None else [], "stopped": stopped,
        "ran": ["poisson-trace fix-check prove-run-old prove-run-new --event escalated --event wrong_refund "
                "--failing-from prove-run-arm-3 --max-mde 0.10 --json", "poisson-prove diff prove-run-base-7 prove-run-new --json"],
        "not_read": not_read,
    }


def comparison_record(diff: dict, *, stopped: str | None = None) -> dict:
    """O33's comparison around one of Prove's `diff/1` documents: what a fix job's comparison
    is: `arm.kind` `working_tree` and no label."""
    run = {"schema": "poisson.api.run/1", "id": "run_01jd3k8f2q9x7v5b4n6m8p0r2t", **RECORD, "system": "cs-agents", "episodes": 192,
           "cost_usd": "1.54", "captured": {"steps": False, "text": False}, "started": dict(STARTED)}
    return {
        "schema": "poisson.api.comparison/1", "id": "cmp_01jd3k8f2q9x7v5b4n6m8p0r2t", "name": "cs-agents-fix-2", **RECORD,
        "runs": {"before": {**run, "name": "cs-agents-base-7", "role": "baseline",
                            "commit": {"sha": OLD_SHA, "branch": "main", "dirty": False}},
                 "after": {**run, "name": "cs-agents-fix-2-new", "role": "arm",
                           "commit": {"sha": OLD_SHA, "branch": "main", "dirty": True}}},
        "arm": {"kind": "working_tree", "ref": None, "model": None}, "started": dict(STARTED), "label": None,
        "files": ["agent/app.py"], "verdict": None if stopped else diff["verdict"], "sentence": None if stopped else diff["sentence"],
        "prove": None if stopped else diff, "tested": {"scenarios": 8, "conversations": 192, "cost_usd": "1.54", "not_run": []},
        "setup_behind": 0, "stopped": stopped, "ran": "poisson-prove diff prove-run-base-7 prove-run-new --json", "not_read": None,
    }


if __name__ == "__main__":
    folder = HERE / "documents" / "trace"
    folder.mkdir(parents=True, exist_ok=True)
    for name, doc in TRACE.items():
        (folder / name).write_text(trace_text(doc), encoding="utf-8")
    print(f"wrote {len(TRACE)} documents to {folder}")
