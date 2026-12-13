"""F17's fixture for the shared stand-in Prove (`tests/action_loop/prove_cli.py`). It holds
what F17's tests script of Prove, from `data/f17/control.json` and the loader's
`data/script.json` and `data/sweep.json`, and no Prove behaviour of its own: the shared stand-in
takes the command line, finds the scenarios, pairs, holds the cap and a person's stop, and writes
the store.

A pin job's one conversation is a trial, `sweep --try`, which the shared stand-in answers itself
(`trial`): it calls the spec's own target, the job's `spec/rollout.py`, which builds F11's rollout
(stood in by `f17_rollout.build_rollout`) and, for a finding, wraps it in Break's real
`conditioned`. That rollout runs the stand-in system for real: it calls `converse(config,
seed=seed)`, which calls the stand-in hosts over HTTP at whatever addresses its environment gives
(the hosts' own, or a recording gateway's). This fixture writes the trial down (`"trial": true`,
its condition, seed, outcome or how it ended, Break's record from the returned `meta`) and
refuses one before the call when the control file's `try_refused` says so (`{"exit": 1 or 2,
"line": …}`, nothing on standard output). A sweep that is not a trial (none of F17's jobs runs one)
runs the spec's own target too, never `agent.sim`.

STAND-IN, each a thing real Prove at 00daf79 cannot say or do:

- `plan.target`, `FILE.py:FUNCTION`: the conversation Prove calls, here always
  `agent/sim.py:converse`;
- a dry run's cost is what the spec it was given declares, as Prove prints it: with `[cost]
  usd_per_rollout` in the spec, `cost.agent_usd_per_rollout` is that figure and `cost.total_usd`
  is it times the conversations, `agent_basis` `spec`; a spec that declares no `[cost]` gets a
  document with no cost. The control file's `cost` is only what a conversation that runs spends.
  Each dry run is written down with what its spec declared;
- `outcome_by` is written on the root span of each conversation's trace by the harness's tracer
  (`f17_rollout.py`), from the control file;
- telling the recording gateway which conversation is running: on F11's published wire, as the
  open harness's rollout does (`f17_rollout.py`), when Prove's child was given
  `POISSON_LABS_GATEWAY`; else on the stand-in gateway's own `/__begin` and `/__end`
  (`f17_gateway.py`).

Each sweep is written down in `data/f17/sweeps.jsonl`.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import os
import sys
import urllib.request
from decimal import Decimal
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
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
F17 = DATA / "f17"
TARGET = "agent/sim.py:converse"
CONTROL = "POISSON_F17_GATEWAY"
#: F11's published wire: the gateway's address and mode in Prove's child.
WIRE, WIRE_MODE = "POISSON_LABS_GATEWAY", "POISSON_LABS_MODE"
CLIENTS =("OPENAI_BASE_URL", "ANTHROPIC_BASE_URL", "CS_TOOLS_BASE_URL", "CS_JUDGE_BASE_URL")


def control() -> dict[str, Any]:
    file = F17 / "control.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


def _note(entry: dict[str, Any]) -> None:
    F17.mkdir(parents=True, exist_ok=True)
    with open(F17 / "sweeps.jsonl", "a", encoding="utf-8") as out:
        out.write(json.dumps(entry) + "\n")


def code_digest(cwd: str) -> str | None:
    file = Path(cwd) / "agent" / "sim.py"
    return hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else None


def price(scenario: str) -> Decimal | None:
    cost = control().get("cost", {"default": "0.04"})
    if cost is None:
        return None
    one = cost.get(scenario, cost.get("default"))
    return None if one is None else Decimal(str(one))


def tell(path: str, body: dict[str, Any]) -> None:
    base = os.environ.get(CONTROL)
    if not base:
        return
    request = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310 - the gateway's loopback address
        answer.read()


def _spec_target(sweep: Any) -> Any:
    """The target the sweep's spec names, imported with the spec's folder first on the path, as
    Prove imports it: the job's `spec/rollout.py`, never the system's own code."""
    import tomllib

    for path, held in sweep.files.items():
        if path.endswith(".toml") and "target" in held:
            target = str(tomllib.loads(held).get("target") or "")
            module, _, function = target.partition(":")
            folder = str(Path(path).parent)
            if folder not in sys.path:
                sys.path.insert(0, folder)
            return getattr(importlib.import_module(module), function)
    raise LookupError("the sweep names no spec with a target")


def converse(sweep: Any, scenario: str, seed: int) -> tuple[Any, str | None]:
    """One conversation of a sweep that is not a trial, through the spec's own target."""
    try:
        return _spec_target(sweep)({"scenario": scenario}, seed), None
    except Exception as exc:  # noqa: BLE001 - a conversation that ended with an error has no outcome
        return None, f"{type(exc).__name__}: {exc}"[:200]


def replicates(sweep: Any) -> int:
    return int(json.loads((DATA / "script.json").read_text()).get("replicates", 3))


def refusal(sweep: Any) -> dict[str, Any] | None:
    """A trial Prove refuses before its call, as the control file scripts it: nothing on standard
    output, the line on standard error, exit 1 or 2."""
    held = control().get("try_refused")
    if not sweep.mine.get("trial") or not held:
        return None
    return {"stdout": "", "stderr": f"error: {held['line']}\n", "exit": int(held["exit"])}


def dry_document(sweep: Any) -> str:
    doc = json.loads((DATA / "sweep.json").read_text(encoding="utf-8"))
    total = len(sweep.scenarios) * sweep.replicates
    doc.setdefault("plan", {})
    doc["plan"].update(rollouts=total, cells=len(sweep.scenarios), replicates=sweep.replicates, target=TARGET)
    one = declared(sweep)
    if one is None:
        doc.pop("cost", None)
    else:
        each = one * total
        doc["cost"] = {"compute_usd": 0.0, "agent_usd_per_rollout": float(one), "agent_usd": float(each),
                       "agent_basis": "spec", "total_usd": float(each), "cap_usd": None if sweep.cap is None else float(sweep.cap)}
    return json.dumps(doc, indent=2) + "\n"


def declared(sweep: Any) -> Decimal | None:
    """What the sweep's spec declares a rollout to cost, `[cost] usd_per_rollout`; `None` for a
    spec with no `[cost]` table."""
    import tomllib

    for path, held in sweep.files.items():
        if path.endswith(".toml") and "target" in held:
            cost = tomllib.loads(held).get("cost")
            if isinstance(cost, dict) and cost.get("usd_per_rollout") is not None:
                return Decimal(str(cost["usd_per_rollout"]))
    return None


def before_run(sweep: Any) -> None:
    return None


def refuse_run(sweep: Any) -> str | None:
    return control().get("sweep_fails") or None


def run_label(sweep: Any) -> str:
    return "made"


def manifest(sweep: Any) -> dict[str, Any]:
    return {}


def planned_cost(sweep: Any) -> str | None:
    return None


def conversation(sweep: Any, k: int, scenario: str, replicate: int, seed: int) -> dict[str, Any]:
    chash = shared.config_hash(scenario)
    episode, error = converse(sweep, scenario, seed)
    outcome = getattr(episode, "outcome", None)
    sweep.conversations.append({"scenario": scenario, "seed": seed, "config_hash": chash, "outcome": outcome, "error": error})
    return {"outcome": outcome, "t": None if error else episode.t, "horizon": None if error else episode.horizon,
            "meta": {} if error else dict(episode.meta), "error": error, "wall_time": 0.01,
            "price": price(scenario) or Decimal("0")}


def plan(sweep: Any) -> dict[str, Any]:
    return {"rollouts": sweep.done, "cells": len(sweep.scenarios), "replicates": sweep.replicates, "backend": "local",
            "target": TARGET, "cost": "about $%.2f" % float(sweep.spent), "lines": []}


def per_conversation(sweep: Any) -> float | None:
    """The price of one conversation, as Prove's `cost.agent_usd_per_rollout` gives it when the
    spec declares `[cost]`: the scenarios' prices, averaged as F15's fixture does; `None`
    when any of them has none."""
    prices = [price(s) for s in sweep.scenarios]
    if control().get("cost", {}) is None or not prices or any(p is None for p in prices):
        return None
    return float(sum(prices, Decimal("0")) / len(prices))


def cost(sweep: Any) -> dict[str, Any]:
    return {"compute_usd": 0.0, "agent_usd_per_rollout": per_conversation(sweep), "agent_usd": float(sweep.spent), "agent_basis": "spec",
            "total_usd": float(sweep.spent), "cap_usd": None if sweep.cap is None else float(sweep.cap)}


def design(sweep: Any) -> Any:
    return None


def extra(sweep: Any) -> dict[str, Any]:
    return {}


def entry(sweep: Any) -> dict[str, Any]:
    return {}


def printed(sweep: Any, doc: dict[str, Any]) -> str:
    return json.dumps(doc, indent=2) + "\n"


def note(sweep: Any) -> None:
    if sweep.mine.get("trial"):
        meta = sweep.mine.get("meta") or {}
        _note({"tool": sweep.tool, "trial": True, "dry_run": False, "argv": sweep.argv, "cwd": sweep.cwd,
               "end": sweep.end, "exit": sweep.exit, "config": sweep.mine.get("config"), "seed": sweep.seed,
               "scenarios": sweep.scenarios, "target": sweep.mine.get("target"), "spec": sweep.mine.get("spec"),
               "outcome": sweep.mine.get("outcome"), "ended": sweep.mine.get("ended"), "error": sweep.mine.get("error"),
               "reapplied": meta.get("poisson_break_reapplied"), "max_cost": sweep.cap, "code": code_digest(sweep.cwd),
               "printed": sweep.printed or None, "stderr": sweep.stderr or None,
               "recording": os.environ.get(WIRE) or os.environ.get(CONTROL),
               "wire": {"gateway": os.environ.get(WIRE), "mode": os.environ.get(WIRE_MODE),
                        "setup": os.environ.get("POISSON_LABS_SETUP")},
               "clients": {name: os.environ.get(name) for name in CLIENTS},
               "first_conversation": os.environ.get("POISSON_LABS_FIRST_CONVERSATION")})
        return
    if sweep.end == "dry":
        one = declared(sweep)
        _note({"tool": sweep.tool, "dry_run": True, "argv": sweep.argv, "cwd": sweep.cwd, "scenarios": sweep.scenarios,
               "replicates": sweep.replicates, "seed": sweep.seed, "declared_usd": None if one is None else str(one)})
    elif sweep.run_id is not None:
        _note({"tool": sweep.tool, "dry_run": False, "argv": sweep.argv, "cwd": sweep.cwd, "scenarios": sweep.scenarios,
               "replicates": sweep.replicates, "seed": sweep.seed, "run_id": sweep.run_id, "run_name": sweep.run_name,
               "max_cost": sweep.cap, "code": code_digest(sweep.cwd), "conversations": sweep.conversations,
               "printed": sweep.printed or None,
               "recording": os.environ.get(WIRE) or os.environ.get(CONTROL),
               "wire": {"gateway": os.environ.get(WIRE), "mode": os.environ.get(WIRE_MODE),
                        "setup": os.environ.get("POISSON_LABS_SETUP")},
               "clients": {name: os.environ.get(name) for name in CLIENTS}})
