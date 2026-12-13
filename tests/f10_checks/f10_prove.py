"""F10's fixture for the shared stand-in Prove (`tests/action_loop/prove_cli.py`). It holds
what F10's tests script of Prove, from `<stand-in home>/data/f10.json` (`f10_world.World.prove`),
and no Prove behaviour of its own: the shared stand-in takes the command line, finds the
scenarios, prints a refusal, pairs, holds the cap and a person's stop, and writes the store.

What a test scripts here:

- `replicates`, the setup's, as Prove plans a sweep that names none;
- `each`: what a conversation is priced at in a dry run, or `null` for a spec that declares no cost;
- `cost_each`, `delay_ms`: what a conversation of a run costs and how long it takes;
- `gate`: `{"needs": n}` refuses a dry run below `n` replicates as Prove's power gate does, from the
  shared file `tests/action_loop/documents/prove/refusal_underpowered.json`;
- `resolved`: how many conversations of a baseline resolved. The run's document carries the count
  as Prove 0.6.0 prints it, in `outcomes` (`by_name`, `successes`, `failures`). Prove 0.5.0 prints
  no such count.

Every sweep is written down in `<stand-in home>/f10-sweeps.jsonl`.
"""

from __future__ import annotations

import importlib.util
import json
import os
import signal
import sys
import time
import tomllib
import urllib.error
import urllib.request
from decimal import Decimal
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent


def _shared() -> Any:
    """The shared stand-in: the one that is running, or loaded once by its file."""
    held = sys.modules.get("action_loop_prove_cli")
    if held is None:
        spec = importlib.util.spec_from_file_location("action_loop_prove_cli", HERE.parent / "action_loop" / "prove_cli.py")
        held = importlib.util.module_from_spec(spec)
        sys.modules["action_loop_prove_cli"] = held
        spec.loader.exec_module(held)
    return held


shared = _shared()
HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
STOPS = (signal.SIGINT, signal.SIGTERM)
DATA = HOME / "data"
LOG = HOME / "f10-sweeps.jsonl"
DEFAULTS = {"replicates": 3, "each": "0.01", "cost_each": "0.01", "delay_ms": 0, "gate": None, "resolved": None}
MAX_MDE = "0.250"


def config() -> dict[str, Any]:
    file = DATA / "f10.json"
    held = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    return {**DEFAULTS, **held}


def money(value: Decimal) -> str:
    return f"{value:.2f}" if value == value.quantize(Decimal("0.01")) else format(value.normalize(), "f")


def replicates(sweep: Any) -> int:
    return int(config()["replicates"])


def refusal(sweep: Any) -> dict[str, Any] | None:
    gate = config().get("gate")
    if not sweep.dry or not gate or sweep.replicates >= int(gate["needs"]):
        return None
    return shared.document("refusal_underpowered.json", needed=int(gate["needs"]), offered="null", run="null", earlier_replicates="null",
                           max_mde=MAX_MDE)


def gate_sentence(needs: int) -> str:
    """Prove's own sentence for the gate's refusal: its `error:` line, as the shared file holds it."""
    held = shared.document("refusal_underpowered.json", needed=needs, offered="null", run="null", earlier_replicates="null", max_mde=MAX_MDE)
    return held["stderr"].splitlines()[0].removeprefix("error: ")


def _cost(total: Decimal | None, each: Any, cap: Decimal | None) -> dict[str, Any]:
    priced = each is not None
    return {"compute_usd": 0.0, "agent_usd_per_rollout": float(each) if priced else None,
            "agent_usd": float(total) if priced and total is not None else None, "agent_basis": "spec" if priced else None,
            "total_usd": float(total) if priced and total is not None else None, "cap_usd": None if cap is None else float(cap)}


def dry_document(sweep: Any) -> str:
    cfg = config()
    rollouts = len(sweep.scenarios) * sweep.replicates
    each = cfg["each"]
    total = None if each is None else Decimal(str(each)) * rollouts
    cap = None
    try:
        cap = None if sweep.cap is None else Decimal(sweep.cap)
    except ArithmeticError:
        pass
    doc = {"schema": "poisson-prove.sweep/1", "verdict": "plan",
           "sentence": f"{rollouts:,} rollouts: {len(sweep.scenarios)} cells x {sweep.replicates} replicates on local",
           "run_id": "20261121T090000Z-1a2b", "run_name": "planned", "plan": plan(sweep, rollouts), "cost": _cost(total, each, cap),
           "design_mde": design(sweep), "next": []}
    return json.dumps(doc, indent=2) + "\n"


def before_run(sweep: Any) -> None:
    return None


def refuse_run(sweep: Any) -> str | None:
    return None


def run_label(sweep: Any) -> str:
    return "made"


def manifest(sweep: Any) -> dict[str, Any]:
    return {"f10": {"paired_with": sweep.paired, "replicates": sweep.replicates, "scenarios": sweep.scenarios, "cwd": sweep.cwd}}


def planned_cost(sweep: Any) -> str | None:
    return "about $9.99"


def _model() -> str:
    """The model the system asks for: the setup's `[model] requested`, from the setup file the
    job names for its gateway."""
    try:
        setup = tomllib.loads(Path(os.environ["POISSON_LABS_SETUP"]).read_text(encoding="utf-8"))
        requested = setup.get("model", {}).get("requested")
        return requested if isinstance(requested, str) and requested else "gpt-4.1"
    except (KeyError, OSError, tomllib.TOMLDecodeError):
        return "gpt-4.1"


def _post(url: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            return answer.status, json.loads(answer.read() or b"{}")
    except urllib.error.HTTPError as refused:
        try:
            return refused.code, json.loads(refused.read() or b"{}")
        except ValueError:
            return refused.code, {}


def through_gateway(gateway: str, scenario: str, seed: int) -> str | None:
    """One conversation's one model call, through the job's gateway: the episode opened, the
    `agent` call, the episode closed. The call goes on to the loader's stand-in provider, which
    answers at the price `World.prove` scripted (`cost_each`); the gateway prices the answer and
    holds the plan's cap. `None` when the call was answered, else the gateway's word for the
    refusal (`cap` once the tally has reached the cap)."""
    base = f"{gateway.rstrip('/')}/p/prove-{os.getpid()}"
    status, opened = _post(f"{base}/episode/open", {"app": "standin", "config_hash": shared.config_hash(scenario), "seed": seed,
                                                     "scenario": scenario, "call_cap": None})
    if status != 200:
        return str((opened.get("error") or {}).get("type") or status)
    try:
        status, said = _post(f"{base}/agent/v1/chat/completions",
                             {"model": _model(), "messages": [{"role": "user", "content": f"scenario {scenario}"}]})
        return None if status == 200 else str((said.get("error") or {}).get("type") or status)
    finally:
        _post(f"{base}/episode/close", {})


def conversation(sweep: Any, k: int, scenario: str, replicate: int, seed: int) -> dict[str, Any]:
    cfg = config()
    signal.pthread_sigmask(signal.SIG_UNBLOCK, STOPS)
    time.sleep(float(cfg["delay_ms"]) / 1000)
    gateway = os.environ.get("POISSON_LABS_GATEWAY")
    if gateway:
        # Prove holds no cap: the conversation's price passes the job's gateway, which does. A
        # call the gateway refuses is the cap reached, and the lab then stops this process: the
        # conversation waits for that stop, as one cut short does, and is no row.
        #
        # The call that reaches the cap is answered and paid for, so its conversation is kept:
        # a stop that arrives during the call or while its row is being written waits until
        # the next conversation begins, and the count of conversations done is then the same
        # on every run.
        signal.pthread_sigmask(signal.SIG_BLOCK, STOPS)
        refused = through_gateway(gateway, scenario, seed)
        if refused is not None:
            signal.pthread_sigmask(signal.SIG_UNBLOCK, STOPS)
        if refused is not None:
            time.sleep(30)
            return {"outcome": None, "t": None, "horizon": None, "meta": {}, "error": f"infra: the gateway refused the call ({refused})",
                    "wall_time": 0.0, "price": Decimal(0)}
    start = 1_000_000_000 * k
    base = shared.loader()
    spans = [base._span(f"m{k}-0", None, "agent", "answer", start, start + 900_000_000),
             base._span(f"m{k}-1", f"m{k}-0", "llm", "greet", start + 10_000_000, start + 300_000_000),
             base._span(f"m{k}-2", f"m{k}-0", "tool", "lookup_order", start + 310_000_000, start + 600_000_000)]
    return {"outcome": "resolved", "t": 1.0, "horizon": 12.0, "meta": {"trace": base._trace(spans)}, "error": None,
            "wall_time": float(cfg["delay_ms"]) / 1000, "price": Decimal(str(cfg["cost_each"]))}


def plan(sweep: Any, rollouts: int | None = None) -> dict[str, Any]:
    return {"rollouts": sweep.total if rollouts is None else rollouts, "cells": len(sweep.scenarios), "replicates": sweep.replicates,
            "backend": "local", "target": "agent/app.py:answer", "cost": "about $9.99", "lines": []}


def cost(sweep: Any) -> dict[str, Any]:
    return _cost(sweep.spent, config()["cost_each"], sweep.cap_value)


def design(sweep: Any) -> Any:
    return {"mde": 0.1684, "base_rate": 0.25, "direction": "fall", "test": "mcnemar" if sweep.pair_with else "fisher"}


def extra(sweep: Any) -> dict[str, Any]:
    held = config().get("resolved")
    if held is None or sweep.pair_with:
        return {}
    good, rest = int(held), max(int(sweep.done) - int(held), 0)
    return {"outcomes": {"by_name": {"resolved": good, "unresolved": rest}, "successes": good, "failures": rest}}


def entry(sweep: Any) -> dict[str, Any]:
    return {}


def printed(sweep: Any, doc: dict[str, Any]) -> str:
    # Money with two places, as Prove writes it, so `progress.spent_usd` reads `2.00`.
    text = json.dumps(doc, indent=2)
    for key in ("agent_usd", "total_usd", "cap_usd"):
        held = (doc.get("cost") or {}).get(key)
        if isinstance(held, float):
            text = text.replace(f'"{key}": {json.dumps(held)}', f'"{key}": {money(Decimal(str(held)))}', 1)
    return text + "\n"


def note(sweep: Any) -> None:
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"argv": sweep.argv, "cwd": sweep.cwd, "end": sweep.end, "code": sweep.exit, "dry": sweep.dry,
                            "scenarios": sweep.scenarios, "replicates": sweep.replicates, "pair_with": sweep.pair_with,
                            "paired": sweep.paired, "cap": sweep.cap, "store": str(sweep.store), "run_id": sweep.run_id,
                            "run_name": sweep.run_name, "done": sweep.done, "total": sweep.total}) + "\n")
