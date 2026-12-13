"""The fix plans' fixture for the shared stand-in Prove (`tests/action_loop/prove_cli.py`). It
holds what the fix plans' tests script of Prove, from one control file a test writes
(`data/f15/control.json`), and no Prove behaviour of its own: the shared stand-in takes the
command line, finds the scenarios, prints a refusal, pairs, holds the cap and a person's stop, and
writes the store.

What a test scripts here:

- **which side a sweep is**: `old` when it runs outside the system's folder (the export), or,
  for a dry run in the system's folder, when it covers fewer scenarios than the setup holds;
- **the power gate** (`gate.<side>`: `needed`, `document`) and **a pairing Prove refuses**
  (`pairing_refusal`): a refusal is printed as the shared file under `tests/action_loop/documents/
  prove/` holds it, with `@NEEDED@`, `@OFFERED@`, `@RUN@`, `@EARLIER_REPLICATES@`, `@MAX_MDE@`
  filled in;
- **prices** (`cost`), a dry run's own total (`total_usd.<side>`), **outcomes** (`outcomes.<side>`),
  **delays** (`delay_ms`) and `design_mde.<side>`;
- **recording**: with the lab's own recorder at the seam (FP.29), the Prove
  child is given `POISSON_LABS_GATEWAY` and `POISSON_LABS_MODE`, and this fixture does what the
  harness's rollout does for each conversation: opens an episode, makes one model call through the
  gateway's `agent` namespace, closes the episode. The gateway decides what is taped. With the
  stand-in recorder (`f15_recorder.py`, FP.32), `POISSON_F15_RECORD` tells this fixture which
  conversations to record and where, and it writes one tape for each;
- **what a run's document carries beyond today's** (the shared `run_extra.json`).

Every sweep is written down in `data/f15/sweeps.jsonl`: the scenarios the stand-in resolved, the
files the command line named with their text, what it printed, the run it made and when that run
started and ended, and the digest of every file in its working folder.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import importlib.util

HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
DATA = HOME / "data"
F15 = DATA / "f15"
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


def control() -> dict[str, Any]:
    return json.loads((F15 / "control.json").read_text(encoding="utf-8"))


def _by(table: dict, scenario: str, default: object = None) -> object:
    return (table.get("scenarios") or {}).get(scenario, table.get("default", default))


def side(sweep: Any) -> str:
    if "side" not in sweep.mine:
        held = control()
        system = os.path.realpath(held["system_folder"])
        here = os.path.realpath(sweep.cwd)
        if here != system and not here.startswith(system + os.sep):
            sweep.mine["side"] = "old"
        else:
            sweep.mine["side"] = "old" if len(sweep.scenarios) < len(shared.known_scenarios()) else "new"
    return sweep.mine["side"]


def replicates(sweep: Any) -> int:
    return int(control()["replicates"])


def refusal(sweep: Any) -> dict[str, Any] | None:
    """What Prove refuses before it plans or runs anything, as the shared file holds it."""
    held = control()
    mde = shared.value(sweep.opts, "--max-mde")

    def refuse(file: str, **values: object) -> dict[str, Any]:
        return shared.document(file, **values)

    pairing = held.get("pairing_refusal")
    if pairing and sweep.opts.get("--pair-with") and sweep.opts.get("--max-mde"):
        return refuse(pairing.get("document", "refusal_baseline.json"), needed=pairing["needed"], offered="null",
                      run=sweep.opts["--pair-with"], earlier_replicates=pairing.get("earlier_replicates", held["replicates"]),
                      max_mde=mde)
    gate = (held.get("gate") or {}).get(side(sweep))
    if gate and sweep.opts.get("--max-mde") and sweep.replicates < int(gate["needed"]):
        return refuse(gate.get("document", "refusal_underpowered.json"), needed=gate["needed"], offered="null",
                      run="null", earlier_replicates="null", max_mde=mde)
    return None


def _cost(sweep: Any, spent: Decimal | None = None) -> dict[str, Any]:
    """Prove 0.5.0's `cost` object. A scenario priced `null` leaves the sweep not priced."""
    held = control()
    prices = [_by(held["cost"], one) for one in sweep.scenarios]
    cap_value = None if sweep.cap is None else float(sweep.cap)
    if any(price is None for price in prices):
        return {"compute_usd": 0.0, "agent_usd_per_rollout": None, "agent_usd": None, "agent_basis": None,
                "total_usd": None, "cap_usd": cap_value}
    total = spent if spent is not None else sum((Decimal(str(p)) * sweep.replicates for p in prices), Decimal(0))
    fixed = (held.get("total_usd") or {}).get(side(sweep))
    if fixed is not None and spent is None:      # a test's own figure for a dry run's estimate
        total = Decimal(str(fixed))
    per = sum((Decimal(str(p)) for p in prices), Decimal(0)) / len(prices)
    return {"compute_usd": 0.0, "agent_usd_per_rollout": float(per), "agent_usd": float(total), "agent_basis": "spec",
            "total_usd": float(total), "cap_usd": cap_value}


def design(sweep: Any) -> dict[str, Any]:
    mde = (control().get("design_mde") or {}).get(side(sweep))
    return {"mde": mde, "base_rate": 0.25, "direction": "fall", "test": "mcnemar" if sweep.opts.get("--pair-with") else "fisher",
            "level": 0.00625, "family": 2 * len(sweep.scenarios), "conditions": len(sweep.scenarios), "events": 2, "q": 0.05,
            "power": 0.8, "flaggable": mde is not None}


def plan(sweep: Any) -> dict[str, Any]:
    total = len(sweep.scenarios) * sweep.replicates
    return {"rollouts": total, "cells": len(sweep.scenarios), "replicates": sweep.replicates, "backend": "local",
            "target": "agent/app.py:answer", "cost": "about $%.2f" % (0.04 * total), "lines": []}


def dry_document(sweep: Any) -> str:
    total = len(sweep.scenarios) * sweep.replicates
    made_id = time.strftime("%Y%m%dT%H%M%SZ-", time.gmtime()) + os.urandom(2).hex()
    shape = design(sweep)
    doc = {"schema": shared.SCHEMA, "verdict": "plan",
           "sentence": f"{total} rollouts of cs-agents: {len(sweep.scenarios)} cells x {sweep.replicates} replicates on local",
           "run_id": made_id, "run_name": str(sweep.opts.get("--name") or f"cs-agents {made_id[:8]}"),
           "plan": plan(sweep), "cost": _cost(sweep), "design_mde": shape,
           **({} if sweep.opts.get("--pair-with") else {"design_paired": {**shape, "test": "mcnemar"}}), "next": []}
    return json.dumps(doc, indent=2) + "\n"


def refuse_run(sweep: Any) -> str | None:
    return None


def run_label(sweep: Any) -> str:
    return f"f15-{side(sweep)}"


def manifest(sweep: Any) -> dict[str, Any]:
    return {}


def planned_cost(sweep: Any) -> str | None:
    return plan(sweep)["cost"]


def conversation(sweep: Any, k: int, scenario: str, replicate: int, seed: int) -> dict[str, Any]:
    held = control()
    delay = float(_by(held.get("delay_ms") or {}, scenario, 0)) / 1000
    price = _by(held["cost"], scenario)
    listed = _by((held.get("outcomes") or {}).get(side(sweep)) or {}, scenario, "resolved")
    time.sleep(delay)
    outcome = listed[replicate % len(listed)] if isinstance(listed, list) else listed
    # The stand-in recorder's side of the seam (`f15_recorder.py`): which conversations it was
    # told to record, and where their tapes go.
    recording = json.loads(os.environ["POISSON_F15_RECORD"]) if os.environ.get("POISSON_F15_RECORD") else None
    if os.environ.get("POISSON_LABS_GATEWAY"):
        _on_wire(scenario, seed)
    elif recording is not None and (recording["scenarios"] is None or scenario in recording["scenarios"]):
        tapes = Path(recording["tapes"])
        tapes.mkdir(parents=True, exist_ok=True)
        chash = shared.config_hash(scenario)
        with gzip.open(tapes / f"{chash}-{seed}.jsonl.gz", "wt", encoding="utf-8") as tape:
            tape.write(json.dumps({"config_hash": chash, "seed": seed, "scenario": scenario, "outcome": outcome, "t": 1.0,
                                   "fingerprint": "made-up"}) + "\n")
    return {"outcome": outcome, "t": 1.0, "horizon": 12.0, "meta": {}, "error": None, "wall_time": delay,
            "price": Decimal(str(price)) if price is not None else None}


# ---- the lab's own recorder: the gateway's published wire

_proc: tuple[int, str] | None = None


def _post(url: str, body: dict[str, Any]) -> dict[str, Any]:
    import urllib.request

    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310 - the gateway's loopback address
        return json.loads(answer.read() or b"{}")


def _on_wire(scenario: str, seed: int) -> None:
    """What the harness's rollout does in a Prove child that was given a gateway: open an episode
    for the conversation, make the system's one model call through the gateway's `agent`
    namespace, and close the episode on every end. The gateway decides which conversations are
    taped (the scenarios it was told to record); this fixture tells it nothing."""
    import secrets
    import tomllib

    global _proc
    if _proc is None or _proc[0] != os.getpid():
        _proc = (os.getpid(), secrets.token_hex(8))
    base = f"{os.environ['POISSON_LABS_GATEWAY']}/p/{_proc[1]}"
    setup = tomllib.loads(Path(os.environ["POISSON_LABS_SETUP"]).read_text(encoding="utf-8"))
    _post(f"{base}/episode/open", {"app": setup["system"]["name"], "config_hash": shared.config_hash(scenario), "seed": seed,
                                   "scenario": scenario, "call_cap": None})
    try:
        _post(f"{base}/agent/v1/chat/completions", {"model": setup["model"]["requested"],
                                                    "messages": [{"role": "user", "content": f"{scenario} {seed}"}]})
    finally:
        _post(f"{base}/episode/close", {})


def cost(sweep: Any) -> dict[str, Any]:
    return _cost(sweep, sweep.spent)


def extra(sweep: Any) -> dict[str, Any]:
    """What a run's document carries beyond today's, from the shared `run_extra.json`.
    Today's Prove carries nothing more, so the repo's file is `{}`."""
    held = control()
    outside = bool(held.get("old_target_outside")) and side(sweep) == "old"
    base = held["system_folder"] if outside or side(sweep) == "new" else sweep.cwd
    return shared.document("run_extra.json", target=json.dumps(os.path.join(os.path.realpath(base), "agent", "app.py")))


def entry(sweep: Any) -> dict[str, Any]:
    return {}


def printed(sweep: Any, doc: dict[str, Any]) -> str:
    return json.dumps(doc, indent=2) + "\n"


def _tree(root: Path) -> dict[str, str]:
    """Every file under the working folder with the digest of its bytes, but git's own, the
    lab's and a store's: what code a run would have loaded."""
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if rel.split("/")[0] in (".git", ".poisson", "prove-runs") or not path.is_file() or path.is_symlink():
            continue
        out[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def note(sweep: Any) -> None:
    if sweep.end == "bad_command":
        return
    ran = sweep.end not in ("dry", "refused")
    entry = {"at": sweep.at, "argv": sweep.argv, "cwd": sweep.cwd, "dry_run": sweep.dry, "side": side(sweep),
             "scenarios": sweep.scenarios, "replicates": sweep.replicates, "files": sweep.files,
             "printed": sweep.printed if sweep.end not in ("no_yes", "no_pair", "refused_run") else None,
             "exit": sweep.exit, "run_id": sweep.run_id, "started_at": sweep.started_at, "ended_at": sweep.ended_at,
             "tree": sweep.mine.get("tree") if ran else None}
    with open(F15 / "sweeps.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def before_run(sweep: Any) -> None:
    """Before anything of a run's is written: the code it would load. The lab gives a sweep no
    `--max-cost`, so a test that has Prove stop a run for cost itself names the amount in the
    control file (`stops_for_cost_at`)."""
    sweep.mine["tree"] = _tree(Path(sweep.cwd))
    stop = control().get("stops_for_cost_at")
    if sweep.cap is None and stop is not None:
        sweep.cap = str(stop)
