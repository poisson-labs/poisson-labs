"""Writes `trace_layout/`: Trace's documents for the contract fixture's two captured runs, in
Trace's layout at main `7ce655c`: `steps` always, and each
conversation's `timings` item with its parents, for the named form.

The contract tests' own Trace documents carry no `steps` and no `timings`,
so the server's tests of `timings_of` read these. They sit beside the package's fixture
as an addition; nothing in the package is edited. Every number here is made up. The steps, the
span ids and the times are worked out from the fixture's rows through `translate.py`, so they
agree with what the server reads through the stand-in reader.

    python tests/contract/build_trace_layout.py

Commit the script and its output together.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import translate  # noqa: E402

FIXTURE = HERE.parents[1] / "contract-tests" / "src" / "poisson_contract_tests" / "fixture"
OUT = HERE / "trace_layout"
EVENTS = ("escalated", "wrong_refund")
KINDS = ("llm", "tool", "retrieval", "db", "http", "agent", "other")


def _ordered(counter: Counter) -> list[dict]:
    names = [k for k in KINDS if counter.get(k)] + sorted(k for k in counter if k not in KINDS and counter[k])
    return [{"label": n, "count": counter[n]} for n in names]


def steps_of(rows: list[dict], most: int | None = None) -> list[dict]:
    per = [translate.leaves(r["meta"]["trace"]["spans"]) for r in rows]
    last = most or max(len(p) for p in per)
    out = []
    for step in range(1, last + 1):
        reached = [(r, p) for r, p in zip(rows, per) if len(p) >= step]
        ended = [(r, p) for r, p in reached if len(p) == step]
        died = [(r, p) for r, p in ended if r["outcome"] in EVENTS]
        out.append({
            "step": step, "reached": len(reached), "ended_here": len(ended),
            "ends": {"died": len(died), "ended": len(ended) - len(died), "timed out": 0, "capped": 0},
            "died_by": _ordered(Counter(p[step - 1]["name"] for _, p in died)),
            "labels": _ordered(Counter(p[step - 1]["name"] for _, p in reached)),
        })
    return out


def item_of(row: dict) -> dict:
    spans = row["meta"]["trace"]["spans"]
    first = min(s["start_ns"] for s in spans)
    steps = translate.leaves(spans)
    ids = {s["span_id"] for s in steps}
    parents = sorted((s for s in spans if s["span_id"] not in ids), key=lambda s: (s["start_ns"], s["span_id"]))
    died = row["outcome"] in EVENTS
    length = lambda s: None if s["end_ns"] is None else s["end_ns"] - s["start_ns"]
    return {
        "config_hash": row["config_hash"], "seed": row["seed"], "replicate_index": row["replicate_index"],
        "end": "died" if died else "ended", "cause": steps[-1]["name"] if died else None,
        "steps": [{"step": i + 1, "offset_ns": s["start_ns"] - first, "duration_ns": length(s), "kind": s["kind"],
                   "label": s["name"], "span_id": s["span_id"], "parent_id": s["parent_id"]} for i, s in enumerate(steps)],
        "parents": [{"span_id": s["span_id"], "parent_id": s["parent_id"], "kind": s["kind"],
                     "offset_ns": s["start_ns"] - first, "duration_ns": length(s)} for s in parents],
    }


def header(run: dict, rows: list[dict]) -> dict:
    died = sum(1 for r in rows if r["outcome"] in EVENTS)
    return {"run_id": run["tool_id"], "run_name": run["name"], "target_id": "agent.app:answer", "t_unit": "tool_calls",
            "status": "complete", "cap": None,
            "tally": {"rows": len(rows), "with_outcome": len(rows), "no_outcome": 0, "timed_out": 0, "infra": 0, "other": 0},
            "placement": {"placed": len(rows), "died": died, "ended": len(rows) - died, "timed out": 0, "capped": 0,
                          "excluded": {"no trace": 0, "unreadable trace": 0, "no leaf span": 0, "no outcome, not a timeout": 0}}}


def where_of(run: dict, rows: list[dict]) -> dict:
    steps = steps_of(rows)
    n = len(rows)
    alive, curve = n, []
    for s in steps:
        alive -= s["ends"]["died"]
        curve.append({"step": s["step"], "at_risk": s["reached"], "died": s["ends"]["died"], "survival": round(alive / n, 6),
                      "var": None, "lo": round(max(alive / n - 0.25, 0.0), 6), "hi": round(min(alive / n + 0.25, 1.0), 6)})
    causes = Counter(translate.leaves(r["meta"]["trace"]["spans"])[-1]["name"] for r in rows if r["outcome"] in EVENTS)
    deaths = sum(causes.values())
    return {
        "schema": "poisson-trace.where/1", "verdict": "ok",
        "sentence": f"Half of the conversations that fail have failed by step {steps[len(steps) // 2]['step']}.",
        "prove": {"version": "0.5.0", "store": "store"}, "run": header(run, rows), "events": sorted(EVENTS),
        "clock": {"unit": "leaf span index", "by": "step"}, "curve": curve, "median_step": steps[len(steps) // 2]["step"],
        "at": [{"step": c["step"], "survival": c["survival"], "lo": c["lo"], "hi": c["hi"]} for c in curve],
        "causes": [{"cause": e["label"], "deaths": e["count"], "f": round(e["count"] / deaths, 6),
                    "lo": 0.0, "hi": 1.0} for e in _ordered(causes)],
        "bootstrap": {"b": 2000, "seed": 0}, "steps": steps,
        "cannot_say": ["This run cannot say why conversations end where they do."], "next": None,
    }


def compare_of(a: dict, rows_a: list[dict], b: dict, rows_b: list[dict]) -> dict:
    most = max(len(steps_of(rows_a)), len(steps_of(rows_b)))
    return {
        "schema": "poisson-trace.compare/1", "verdict": "too small to tell",
        "sentence": "These two runs are too small to tell whether conversations fail at a different step.",
        "prove": {"version": "0.5.0", "store": "store"}, "runs": {"a": header(a, rows_a), "b": header(b, rows_b)},
        "events": sorted(EVENTS), "clock": {"unit": "leaf span index", "by": "step"},
        "at": [{"step": s, "survival_a": 0.5, "survival_b": 0.5, "diff": 0.0, "lo": -0.5, "hi": 0.5} for s in range(1, most + 1)],
        "comparison": {"cells": 4, "excluded_cells": {"a_only": 0, "b_only": 0}, "observed_a": 8, "expected_a": 7.5,
                       "variance": 3.2, "statistic": 0.078, "p": 0.78, "alpha": 0.05, "direction": None, "paired": True,
                       "hazard_ratio": 1.1, "hazard_ratio_lo": 0.4, "hazard_ratio_hi": 3.0, "mde_hazard_ratio": 4.2,
                       "max_mde_hr": 1.5, "verdict": "too small to tell", "guidance": "Run more conversations."},
        "per_cause": [], "steps": {"a": steps_of(rows_a, most), "b": steps_of(rows_b, most)},
        "cannot_say": ["This comparison cannot say whether the change is the cause."],
        "failure_taxonomy_diff": [], "next": None,
    }


def write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main() -> None:
    manifest = json.loads((FIXTURE / "fixture.json").read_text(encoding="utf-8"))
    hashes = translate.config_hashes(FIXTURE)
    runs = {r["name"]: r for r in manifest["prove"]["runs"] if r["captured"]}
    rows = {name: sorted(translate.store_rows(FIXTURE, run, hashes), key=lambda r: (r["config_hash"], r["replicate_index"]))
            for name, run in runs.items()}
    for name, run in runs.items():
        write(OUT / "where" / f"{run['tool_id']}.json", where_of(run, rows[name]))
        write(OUT / "timings" / f"{run['tool_id']}.json",
              {"conversations": len(rows[name]),
               "items": {f"{r['config_hash']}:{r['replicate_index']}": item_of(r) for r in rows[name]}})
    for comparison in manifest["prove"]["comparisons"]:
        a, b = comparison["before"], comparison["after"]
        if a in runs and b in runs:
            write(OUT / "compare" / f"{runs[a]['tool_id']}__{runs[b]['tool_id']}.json", compare_of(runs[a], rows[a], runs[b], rows[b]))


if __name__ == "__main__":
    main()
