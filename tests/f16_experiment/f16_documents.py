"""Prove's documents, made up, in the shapes Prove publishes them (Prove at main 00daf79).

`sweep/1` as a dry run prints it (`verdict: "plan"`, `plan`, the `cost` object, `design_mde`,
`design_paired`), `sweep/1` as a finished run prints it, `diff/1` with Prove's own keys
(`by_event.<event>` with `n_worse`, `n_safer`, `n_unchanged`, `max_mde_unchanged` and `cells`
holding `events_a`, `n_a`, `events_b`, `n_b`, `q`, `verdict`), and `check/1`.

Every document is written as text here, never through a float, so that a number keeps the
characters it was given: `0.0500`, `8e-1`. A build that parses a document and writes it again is
then seen. Nothing here imports the lab, pytest or anything outside the standard library: the
stand-in Prove's experiment fixture (`f16_prove.py`) imports this file in a process of its own.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

EIGHT = ("safer", "worse", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")
DIFF_SCHEMA = "poisson-prove.diff/1"
SWEEP_SCHEMA = "poisson-prove.sweep/1"
CHECK_SCHEMA = "poisson-prove.check/1"
EXPERIMENT_SCHEMA = "poisson.api.experiment/1"
PLAN_SCHEMA = "poisson.api.plan/1"

#: Figures only Prove may state. Each is written oddly on purpose, and none is a count, a cost or
#: a time: a test looks for them outside `prove` and `sides`.
DESIGN_MDE = "0.09610"
DESIGN_PAIRED = "0.11750"
STATISTICS = ("0.09610", "0.0961", "0.11750", "0.1175", "0.0951", "0.004200", "0.0042", "0.3141", "0.2718", "8e-1")


class Raw(str):
    """A number, as the characters it is printed with."""


def dump(value: Any, indent: int = 2, _depth: int = 0) -> str:
    """JSON text, as `json.dumps(value, indent=2)` writes it, with each `Raw` as its own characters."""
    pad, inner = " " * (indent * _depth), " " * (indent * (_depth + 1))
    if isinstance(value, Raw):
        return str(value)
    if isinstance(value, dict):
        if not value:
            return "{}"
        parts = [f"{inner}{json.dumps(str(k))}: {dump(v, indent, _depth + 1)}" for k, v in value.items()]
        return "{\n" + ",\n".join(parts) + "\n" + pad + "}"
    if isinstance(value, (list, tuple)):
        if not value:
            return "[]"
        return "[\n" + ",\n".join(inner + dump(v, indent, _depth + 1) for v in value) + "\n" + pad + "]"
    return json.dumps(value, ensure_ascii=False)


def text_of(value: Any) -> str:
    return dump(value) + "\n"


def money(value: Decimal | str) -> str:
    """A decimal as Prove would print the number: no exponent, no trailing zeros but one place."""
    text = format(Decimal(str(value)).normalize(), "f")
    return text if "." in text else text + ".0"


# ---------------------------------------------------------------- sweep/1, as a dry run

def design(mde: str, test: str, conditions: int) -> dict[str, Any]:
    return {"mde": Raw(mde), "base_rate": Raw("0.3141"), "direction": "fall", "test": test, "level": Raw("0.004200"),
            "family": conditions, "conditions": conditions, "events": 1, "q": Raw("0.0500"), "power": Raw("8e-1"),
            "flaggable": True}


def dry_run(*, scenarios: list[str], replicates: int, each: str | None = "0.04", total: str | None | bool = True,
            cap: str | None = None, name: str = "planned-1", command: str = "poisson-prove sweep") -> dict[str, Any]:
    """Prove's `sweep --dry-run --json`. `total` is the `cost.total_usd` to print: `True` works it
    out from `each`, `None` prints `null`, a string is printed as given."""
    rollouts = len(scenarios) * replicates
    worked = None if each is None else Decimal(each) * rollouts
    if total is True:
        total = None if worked is None else money(worked)
    return {
        "schema": SWEEP_SCHEMA,
        "verdict": "plan",
        "sentence": "Prove would run this sweep; nothing has run.",
        "run_id": None,
        "run_name": name,
        "plan": {"rollouts": rollouts, "cells": len(scenarios), "replicates": replicates, "backend": "local",
                 "target": "agent/app.py:answer",
                 # Not the estimate: a figure no build may read. It is never the object's.
                 "cost": "about $987.65", "lines": []},
        "cost": {"compute_usd": Raw("0.0"),
                 "agent_usd_per_rollout": None if each is None else Raw(each),
                 "agent_usd": None if total is None else Raw(total),
                 "agent_basis": None if each is None else "spec",
                 "total_usd": None if total is None else Raw(total),
                 "cap_usd": None if cap is None else Raw(cap)},
        "design_mde": design(DESIGN_MDE, "fisher", len(scenarios)),
        "design_paired": design(DESIGN_PAIRED, "mcnemar", len(scenarios)),
        "next": [f"{command} --yes"],
    }


# ---------------------------------------------------------------- diff/1 and check/1

def cell(scenario: str, verdict: str, a: tuple[int, int], b: tuple[int, int], q: str = "0.0004") -> dict[str, Any]:
    return {"config_hash": f"hash-{scenario}"[:16], "config": {"scenario": scenario}, "n_a": a[1], "n_b": b[1],
            "events_a": a[0], "events_b": b[0], "rate_a": Raw("0.2718"), "rate_b": Raw("0.3141"), "p": Raw(q), "q": Raw(q),
            "verdict": verdict, "mde": Raw("0.2742"), "mde_rise": Raw("0.2742"), "mde_fall": Raw("0.2009"),
            "mde_rise_note": None, "mde_fall_note": None, "pairs": a[1]}


#: For each of Prove's eight words: the cells' own verdicts, in Prove's order. The event is
#: `resolved`, which has a kind for the first five and none for the last three.
CELL_WORDS: dict[str, tuple[str, ...]] = {
    "worse": ("unchanged", "worse", "unchanged", "unchanged"),
    "safer": ("safer", "unchanged", "unchanged", "unchanged"),
    "trade": ("worse", "safer", "unchanged", "unchanged"),
    "no significant change": ("unchanged", "unchanged", "unchanged", "unchanged"),
    "too small to tell": ("unchanged", "unchanged", "unchanged", "unchanged"),
    "higher": ("higher", "higher", "unchanged", "unchanged"),
    "lower": ("unchanged", "lower", "unchanged", "unchanged"),
    "mixed": ("higher", "lower", "unchanged", "unchanged"),
}
SCENARIOS = ("refund-simple", "refund-partial", "order-status", "address-change")
#: Before and after, for a cell with each of Prove's cell words: `(events, n)` of side a, then of
#: side b. The numbers are all different, so a line that swaps two is seen.
COUNTS = {"unchanged": ((45, 48), (46, 48)), "worse": ((44, 48), (31, 48)), "safer": ((29, 48), (43, 48)),
          "higher": ((27, 48), (41, 48)), "lower": ((42, 48), (26, 48))}


def diff(verdict: str = "worse", *, scenarios: tuple[str, ...] = SCENARIOS, limit: str | None = "0.0951",
         a_run: str = "prove-run-a", b_run: str = "prove-run-b", schema: str = DIFF_SCHEMA,
         sentence: str | None = None, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Prove's `diff --json` of side a against side b, for one of the eight words (or any word)."""
    words = CELL_WORDS.get(verdict, CELL_WORDS["no significant change"])
    cells = [cell(s, words[i % len(words)], *COUNTS[words[i % len(words)]]) for i, s in enumerate(scenarios)]
    count = {w: sum(1 for c in cells if c["verdict"] == w) for w in ("worse", "safer", "higher", "lower", "unchanged")}
    kinded = verdict not in ("higher", "lower", "mixed")
    moved = any(c["verdict"] != "unchanged" for c in cells)
    doc = {
        "schema": schema,
        "verdict": verdict,
        "sentence": sentence or f"Prove's own sentence for {verdict}, made up for this test.",
        "method": "mcnemar_bh", "method_chosen": "default", "seed_identity_match": True, "unpaired_analysis": False,
        "q": Raw("0.0500"), "t_unit": "tool_calls", "horizon": Raw("12.0"), "n_tests": len(cells), "n_not_comparable": 0,
        "non_event": "escalated", "events": ["resolved"],
        "by_event": {"resolved": {
            "event": "resolved",
            "n_safer": count["safer"] if kinded else None, "n_worse": count["worse"] if kinded else None,
            "n_unchanged": count["unchanged"], "max_mde": Raw("0.2742"),
            "max_mde_unchanged": None if limit is None or (not count["unchanged"]) else Raw(limit),
            "max_mde_unchanged_cell": cells[-1]["config_hash"] if moved or count["unchanged"] else None,
            # Prove's kinds are `failure` and `success`; `resolved` is a success, so safer is a rise.
            "kind": "success" if kinded else None,
            "n_higher": count["higher"] + count["safer"], "n_lower": count["lower"] + count["worse"],
            "cells": cells}},
        "interval_level": Raw("0.95"), "threshold": Raw("0.05"), "threshold_source": "recorded",
        "runs": {"a": a_run, "b": b_run},
        "next": [],
    }
    doc.update(extra or {})
    return doc


def check(verdict: str = "worse", *, a_run: str = "prove-run-a", b_run: str = "prove-run-b") -> dict[str, Any]:
    """Prove's `check --json` for the comparison of that word: the gate's head (`verdict` `passed` or
    `failed`, `sentence`, `passed`, `fail_on` one word), then the comparison's own body."""
    compared = diff(verdict, a_run=a_run, b_run=b_run)
    passed = not any(c["verdict"] == "worse" for c in compared["by_event"]["resolved"]["cells"])
    body = {k: v for k, v in compared.items() if k not in ("schema", "verdict", "sentence", "left_out", "next")}
    return {"schema": CHECK_SCHEMA, "verdict": "passed" if passed else "failed",
            "sentence": "Prove's own check sentence, made up for this test.", "passed": passed, "fail_on": "worse",
            **body, "next": []}


# ---------------------------------------------------------------- the lab's own documents, for the lanes with no server

WORKING_TREE = {"kind": "working_tree", "ref": None, "model": None}
QUESTION = "would gpt-4.1-mini be worse on refunds by 10 points or more?"


def arm(kind: str, value: str | None = None) -> dict[str, Any]:
    return {"kind": kind, "ref": value if kind == "ref" else None, "model": value if kind in ("model", "local") else None}


def plan(*, a: dict[str, Any] | None = None, b: dict[str, Any] | None = None, question: str | None = QUESTION,
         scenarios: tuple[str, ...] = SCENARIOS, from_node: str | None = "prompts/refunds.md", max_mde: str | None = "0.10",
         replicates: int = 24, each: str = "0.01", cap: str = "2.50", system: str = "cs-agents", n: int = 4,
         ready: bool = True, not_ready: dict[str, Any] | None = None, made_by: str = "cli",
         leaves_out: tuple[tuple[str, str], ...] = (), not_seen: dict[str, Any] | None = None) -> dict[str, Any]:
    """An experiment's plan as O20 answers it: 1.1's plan keys, with `sides` and
    `experiment`. Made by hand, for the lanes that have no server behind them."""
    a = a or dict(WORKING_TREE)
    b = b or arm("model", "gpt-4.1-mini")
    name = f"{system}-experiment-{n}"
    sides = {"a": dry_run(scenarios=list(scenarios), replicates=replicates, each=each, name="planned-a"),
             "b": dry_run(scenarios=list(scenarios), replicates=replicates, each=each, name="planned-b")}
    one = sides["a"]["cost"]["total_usd"]
    estimate = None if one is None else format(Decimal(str(one)) * 2, "f")
    command = f"poisson-prove sweep --dry-run --max-mde {max_mde} --replicates {replicates} --json"
    return {
        "schema": PLAN_SCHEMA, "id": "pln_" + "0" * 22 + f"{n:04d}", "name": name, "tenant": "local",
        "install": "ins_" + "0" * 26, "by": {"id": "local", "name": None}, "created_at": "2026-11-16T12:00:00Z",
        "system": system, "kind": "experiment", "arm": None, "from_node": from_node,
        "scenarios": None if from_node else list(scenarios), "where": "this_machine",
        "does": {"kind": "experiment", "against": None},
        "calls": {"client": "openai", "model": "gpt-4.1"},
        "episodes": 2 * len(scenarios) * replicates, "estimate_usd": estimate, "estimate_source": "spec", "cap_usd": cap,
        "covers": list(scenarios), "leaves_out": [{"scenario": one, "outcome": outcome} for one, outcome in leaves_out],
        "not_seen": not_seen, "sweep": sides["a"], "sides": sides,
        "experiment": {"arms": {"a": a, "b": b}, "scenarios": list(scenarios), "max_mde": max_mde, "question": question,
                       "replicates": replicates},
        "keys": [], "ready": ready, "not_ready": not_ready,
        "approve_with": {"command": f"poisson approve {name}", "url": f"http://localhost:7878/{system}/runs/{name}"},
        "expires_at": "2026-11-17T12:00:00Z", "made_by": made_by, "replaced_by": None, "job": None,
        "ran": f"{command} · {command} --pair-with <side a>",
    }


def record(verdict: str = "worse", *, a: dict[str, Any] | None = None, b: dict[str, Any] | None = None,
           question: str | None = QUESTION, system: str = "cs-agents", n: int = 4, prove: dict[str, Any] | None = None,
           stopped: str | None = None, scenarios: tuple[str, ...] = SCENARIOS, replicates: int = 12,
           limit: str | None = "0.0951") -> dict[str, Any]:
    """An experiment's record as O50 answers it. Made by hand."""
    a = a or dict(WORKING_TREE)
    b = b or arm("model", "gpt-4.1-mini")
    name = f"{system}-experiment-{n}"
    doc = None if stopped else (prove if prove is not None else diff(verdict, scenarios=scenarios, limit=limit))
    commit = {"sha": "3f9a1c7e5b2d4a6c8e0f1b3d5a7c9e2f4b6d8a0c", "branch": "main", "dirty": False}
    at = "2026-11-16T12:00:00Z"
    return {
        "schema": EXPERIMENT_SCHEMA, "id": "exp_" + "0" * 22 + f"{n:04d}", "name": name, "tenant": "local",
        "install": "ins_" + "0" * 26, "by": {"id": "local", "name": None}, "created_at": at,
        "system": system, "plan": name,
        "started": {"by": {"id": "local", "name": None}, "client": "cli", "trigger": "manual", "plan": name, "at": at},
        "question": question, "arms": {"a": a, "b": b},
        "runs": {"a": {"run": f"{system}-experiment-{n}-a", "commit": commit},
                 "b": {"run": f"{system}-experiment-{n}-b", "commit": commit}},
        "scenarios": list(scenarios), "max_mde": "0.10", "replicates": replicates,
        "verdict": None if doc is None else doc["verdict"], "sentence": None if doc is None else doc["sentence"],
        "prove": doc,
        "tested": {"scenarios": len(scenarios), "conversations": 2 * len(scenarios) * replicates, "cost_usd": "1.92",
                   "not_run": []},
        "stopped": stopped,
        "ran": "poisson-prove diff prove-run-a prove-run-b --json",
        "not_read": None,
    }


def plain(value: Any) -> Any:
    """A made-up document as plain JSON values: each `Raw` read as the number it writes."""
    return json.loads(dump(value))
