"""The experiment tests' fixture for the shared stand-in Prove (`tests/action_loop/prove_cli.py`).
It holds what these tests script of Prove, from `<stand-in home>/data/f16.json`
(`f16_support.ExLab.prove`), and no Prove behaviour of its own: the shared stand-in takes the
command line, finds the scenarios, prints a refusal, pairs, holds the cap and a person's stop, and
writes the store.

What a test scripts here:

- `replicates`, the setup's, as Prove plans a sweep that names none;
- `gate`: the power gate refuses a dry run below `needs` replicates, with the refusal `released`
  (Prove's newest, `refusal_underpowered.json`) or `text_only` (`refusal_text_only.json`), the
  shared files under `tests/action_loop/documents/prove/` that the fix plan tests read too;
- `each`, and `dry`: one entry for each side's dry run (`each`, `total_usd`), taken in turn;
- `run`: for side `a` (the sweep with no `--pair-with`) and side `b` (the one with it), the
  price of each conversation (`cost_each`), its delay (`delay_ms`), its `outcome`, and `fail` (the
  target could not be loaded).

`refusal_underpowered.json` holds Prove's gate refusal under `--json` as Prove prints it: a JSON
document on standard output that names `replicates_needed`, an `error:` line and `next:` commands
on standard error, exit 1. `refusal_text_only.json` holds a refusal that carries its number only
in a command's text and prints no JSON document; EX.7 uses it, and it never changes.

A model arm: nothing is asked of the command line for it. A side's dry run is priced at what its
own sweep file declares (`[cost] usd_per_rollout`, each side's measured cost), as Prove prices it,
unless the test scripts `each`; with neither, at the default rate.

Each dry run is written down in `<stand-in home>/f16-dry.jsonl` with what it printed, byte for
byte, and each run's facts in its manifest, under `f16`.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import f16_documents as documents  # noqa: E402

def _shared():
    """The shared stand-in: the one that is running, or loaded once by its file."""
    import sys
    held = sys.modules.get("action_loop_prove_cli")
    if held is None:
        spec = importlib.util.spec_from_file_location("action_loop_prove_cli",
                                                      Path(__file__).resolve().parents[1] / "action_loop" / "prove_cli.py")
        held = importlib.util.module_from_spec(spec)
        sys.modules["action_loop_prove_cli"] = held
        spec.loader.exec_module(held)
    return held


shared = _shared()

HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
DATA = HOME / "data"
DRY_LOG = HOME / "f16-dry.jsonl"
DEFAULTS = {"replicates": 3, "gate": None, "each": "0.04", "dry": [{}, {}],
            "run": {"a": {}, "b": {}}}
RUN_DEFAULTS = {"cost_each": "0.04", "delay_ms": 0, "fail": False, "outcome": "resolved"}


def config() -> dict[str, Any]:
    file = DATA / "f16.json"
    held = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    return {**DEFAULTS, **held}


def side(sweep: Any) -> str:
    return "b" if "--pair-with" in sweep.opts else "a"


def how(sweep: Any) -> dict[str, Any]:
    return {**RUN_DEFAULTS, **config()["run"].get(side(sweep), {})}


def replicates(sweep: Any) -> int:
    """The size a sweep that names none runs at: what the test scripted, else the sweep file's own."""
    import tomllib

    if not scripted("replicates"):
        for text in sweep.files.values():
            held = tomllib.loads(text).get("replicates")
            if isinstance(held, int):
                return held
    return int(config()["replicates"])


def refusal(sweep: Any) -> dict[str, Any] | None:
    gate = config().get("gate")
    if not sweep.dry or not gate or sweep.replicates >= int(gate["needs"]):
        return None
    file = "refusal_underpowered.json" if gate.get("refusal") == "released" else "refusal_text_only.json"
    return shared.document(file, needed=int(gate["needs"]), offered="null", run="null", earlier_replicates="null",
                           max_mde=shared.value(sweep.opts, "--max-mde") or "0.2")      # Prove's own, when none is named


def scripted(key: str) -> bool:
    """Whether the test scripted `key` itself, rather than leaving the default."""
    file = DATA / "f16.json"
    return file.is_file() and key in json.loads(file.read_text(encoding="utf-8"))


def declared(sweep: Any) -> str | None:
    """What a rollout costs as the sweep file the lab wrote for this side declares it
    (`[cost] usd_per_rollout`), as Prove reads it; `None` when no file declares one. Each side
    has its own file, so a side on another model is priced at that model's own figure."""
    import tomllib

    for text in sweep.files.values():
        try:
            cost = tomllib.loads(text).get("cost")
        except (tomllib.TOMLDecodeError, AttributeError):
            continue
        if isinstance(cost, dict) and cost.get("usd_per_rollout") is not None:
            return str(cost["usd_per_rollout"])
    return None


def dry_document(sweep: Any) -> str:
    cfg = config()
    done = 0
    if DRY_LOG.is_file():
        done = sum(1 for line in DRY_LOG.read_text(encoding="utf-8").splitlines() if json.loads(line)["code"] == 0)
    held = {**(cfg["dry"][done % 2] if cfg.get("dry") else {})}
    each = held.get("each", cfg["each"] if scripted("each") else declared(sweep) or cfg["each"])
    total = held["total_usd"] if "total_usd" in held else True
    doc = documents.dry_run(scenarios=sweep.scenarios, replicates=sweep.replicates, each=each, total=total,
                            cap=sweep.cap, name=f"planned-{done + 1}")
    return documents.text_of(doc)


def before_run(sweep: Any) -> None:
    return None


def refuse_run(sweep: Any) -> str | None:
    return "the target could not be loaded" if how(sweep)["fail"] else None


def run_label(sweep: Any) -> str:
    return "made"


def manifest(sweep: Any) -> dict[str, Any]:
    """The run's facts, kept in its manifest under `f16`: taken once, when the run's folder is
    made, and the end time added when it ends."""
    facts = sweep.mine.get("facts")
    if facts is None:
        marker = Path("agent/app.py")
        facts = {"side": side(sweep), "paired_with": sweep.paired, "replicates": sweep.replicates, "scenarios": sweep.scenarios,
                 "max_mde": sweep.opts.get("--max-mde"), "max_cost": sweep.opts.get("--max-cost"), "cwd": sweep.cwd,
                 "cwd_has_git": Path(".git").exists(), "began_ns": sweep.began_ns, "ended_ns": None,
                 "marker_sha256": hashlib.sha256(marker.read_bytes()).hexdigest() if marker.is_file() else None,
                 "files": sorted(str(p) for p in Path(".").rglob("*") if p.is_file() and ".git/" not in str(p) + "/")[:400]}
        sweep.mine["facts"] = facts
    facts["ended_ns"] = sweep.ended_ns
    return {"f16": facts}


def planned_cost(sweep: Any) -> str | None:
    return "about $987.65"


def conversation(sweep: Any, k: int, scenario: str, replicate: int, seed: int) -> dict[str, Any]:
    held = how(sweep)
    time.sleep(held["delay_ms"] / 1000)
    start = 1_000_000_000 * k
    base = shared.loader()
    spans = [base._span(f"m{k}-0", None, "agent", "answer", start, start + 900_000_000),
             base._span(f"m{k}-1", f"m{k}-0", "llm", "greet", start + 10_000_000, start + 300_000_000),
             base._span(f"m{k}-2", f"m{k}-0", "tool", "lookup_order", start + 310_000_000, start + 600_000_000)]
    return {"outcome": held["outcome"], "t": 1.0, "horizon": 12.0, "meta": {"trace": base._trace(spans)}, "error": None,
            "wall_time": held["delay_ms"] / 1000, "price": Decimal(str(held["cost_each"]))}


def plan(sweep: Any) -> dict[str, Any]:
    return {"rollouts": sweep.total, "cells": len(sweep.scenarios), "replicates": sweep.replicates, "backend": "local",
            "target": "agent/app.py:answer", "cost": "about $987.65", "lines": []}


def cost(sweep: Any) -> dict[str, Any]:
    total = documents.Raw(documents.money(sweep.spent))
    return {"compute_usd": documents.Raw("0.0"), "agent_usd_per_rollout": documents.Raw(str(how(sweep)["cost_each"])),
            "agent_usd": total, "agent_basis": "spec", "total_usd": total,
            "cap_usd": None if sweep.cap_value is None else documents.Raw(documents.money(sweep.cap_value))}


def design(sweep: Any) -> Any:
    return documents.design(documents.DESIGN_MDE, "mcnemar" if side(sweep) == "b" else "fisher", len(sweep.scenarios))


def extra(sweep: Any) -> dict[str, Any]:
    return {}


def entry(sweep: Any) -> dict[str, Any]:
    return {}


def printed(sweep: Any, doc: dict[str, Any]) -> str:
    return documents.text_of(doc)


def note(sweep: Any) -> None:
    """Each dry run, a refused one too, with what it printed."""
    if sweep.end not in ("dry", "refused"):
        return
    with open(DRY_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"argv": sweep.argv, "cwd": sweep.cwd, "code": sweep.exit, "stdout": sweep.printed,
                            "stderr": sweep.stderr, "replicates": sweep.replicates, "scenarios": sweep.scenarios}) + "\n")
