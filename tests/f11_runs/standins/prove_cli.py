"""F11's stand-in for `poisson-prove`: it runs the job's own spec, for real, and no model.

Where the frozen stand-in beside the loader (`tests/contract/standins/prove_cli.py`) prints
scripted rows, this one does what real Prove does with a sweep spec (Prove at 00daf79, read from
its published documents): it reads `prove.toml`, imports the spec's `target`, and calls it once
for every cell and replicate with a seed, keeping each `Episode` as a row. The target is the
lab's rollout, so each conversation really passes through the lab's gateway to the loopback
stand-in hosts. Nothing here calls a model, reads a key or spends.

It keeps what real Prove refuses today, as `tests/f0_server/prove_as_it_is.py` does:

- `sweep` takes one bare word, its spec's path. Two or more are a wrong command line (exit 2);
  one that is no file is refused (exit 1). There is no scenario filter.
- `--max-cost` is held only before the start, against `[cost] usd_per_rollout`; it is refused
  when the spec declares no `[cost]` (exit 1) and never stops a sweep that is running.
- A sweep that is interrupted prints no document with `--json`; it exits 130.
- A sweep whose every rollout errored exits 3, with no document.

`runs`, `diff` and `check` are the frozen stand-in's, unchanged.

Seeds: a run has a salt (16 hex); `--pair-with RUN` inherits that run's. The seed of a cell's
replicate is a function of the salt, the cell's config hash and the replicate, so two runs with
one salt give the same conversations the same seeds.

What a test may script, in `$POISSON_STANDIN_HOME/f11.json` (every key optional):

    {"now": "2026-11-25T10:00:00Z"}        the run's `created_at`
    {"schema": {"sweep": "…/2"}}           the id a verb's document carries
    {"plan_cost": "about $999.00"}         the plan's cost string, the `cost` object untouched
    {"cost_null": ["total_usd"]}           `cost` keys given as null; {"cost_absent": true} leaves `cost` out
    {"exit": {"sweep": 3, "check": 4, …}}  the code a verb ends with, after its work
                                           ("dry" for the dry run); `stderr` is its last line
    {"left_out": ["latency"]}              `left_out` on the diff document; absent leaves it out
    {"no_capture": true}                   rows carry no trace: steps not captured
    {"delay_ms": 200}                      a pause before each rollout

Every document it prints is also kept, as printed, under `$POISSON_STANDIN_HOME/printed/`.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import itertools
import json
import os
import signal
import sys
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
FROZEN = Path(__file__).resolve().parents[2] / "contract" / "standins" / "prove_cli.py"
NO_COST_LINE = ("--max-cost has nothing to hold on this machine: prove.toml declares no [cost], "
                "so your agent's own calls are not priced")
OVER_CAP_LINE = "the plan's cost is over --max-cost"
ALL_ERRORED = "stopped  every rollout errored: {n} of {n} rollouts had no outcome"
SPEC_KEYS = {"target", "target_id", "t_unit", "replicates", "axes", "declare", "capture", "cost", "scenarios",
             "retain_traces_for", "chaos", "modal", "cloud"}


def _frozen() -> Any:
    spec = importlib.util.spec_from_file_location("frozen_prove_cli", FROZEN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _how() -> dict:
    try:
        return json.loads((HOME / "f11.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _refuse(code: int, line: str) -> int:
    sys.stderr.write(f"error: {line}\n")
    return code


def _ended(how: dict, verb: str, code: int) -> int:
    forced = (how.get("exit") or {}).get(verb)
    if forced is None:
        return code
    if how.get("stderr"):
        sys.stderr.write(str(how["stderr"]) + "\n")
    return int(forced)


def _print(verb: str, text: str) -> None:
    """Print a document, and keep the exact text printed where a test can read it back
    (`$POISSON_STANDIN_HOME/printed/<n>-<verb>.txt`), for F11.3."""
    folder = HOME / "printed"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{len(list(folder.iterdir())) + 1:04d}-{verb}.txt").write_text(text, encoding="utf-8")
    sys.stdout.write(text)


def _salt() -> str:
    return os.urandom(8).hex()


def seed_of(salt: str, config_hash: str, replicate: int) -> int:
    return int(hashlib.sha256(f"{salt}:{config_hash}:{replicate}".encode()).hexdigest()[:8], 16)


# ---------------------------------------------------------------- capture: the trace of one rollout

class _Capture:
    """Prove's capture, stood in: every span that ends during a rollout, kept as Prove's trace
    keeps one (`span_id`, `parent_id`, `kind`, `name`, `error`). A tool span is one that names a
    tool (`gen_ai.tool.name` or `tool.name`)."""

    def __init__(self) -> None:
        self.spans: list[dict] = []
        self.on = False
        try:
            from opentelemetry import trace
            from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
        except ImportError:
            return
        capture = self

        class Keep(SpanProcessor):
            def on_end(self, span: Any) -> None:
                if not capture.on:
                    return
                attrs = dict(getattr(span, "attributes", None) or {})
                tool = attrs.get("gen_ai.tool.name") or attrs.get("tool.name")
                kind = "tool" if tool else ("llm" if attrs.get("gen_ai.operation.name") == "chat" else "other")
                parent = getattr(span, "parent", None)
                status = getattr(getattr(span, "status", None), "status_code", None)
                error = "error" if str(getattr(status, "name", "")) == "ERROR" else None
                capture.spans.append({
                    "span_id": format(span.context.span_id, "016x"),
                    "parent_id": format(parent.span_id, "016x") if parent is not None else None,
                    "kind": kind, "name": str(tool or span.name), "start_ns": span.start_time, "end_ns": span.end_time,
                    "input": None, "output": None, "tokens": None, "confidence": None, "error": error, "code": None,
                    "attrs": {}, "operation": None, "step_name": None, "outcome": None, "outcome_by": None,
                    "attempt": None, "gate": None, "truncated": None, "bytes_original": None})

        provider = TracerProvider()
        provider.add_span_processor(Keep())
        trace.set_tracer_provider(provider)

    def begin(self) -> None:
        self.spans, self.on = [], True

    def end(self) -> dict:
        self.on = False
        return {"schema": "poisson-prove.trace/1", "source": "record", "source_version": None, "dropped": 0,
                "spans": list(self.spans), "truncated": None, "alias_map_version": None}


# ---------------------------------------------------------------- sweep

def _cost(spec: dict, rollouts: int, cap: float | None, how: dict) -> dict | None:
    declared = spec.get("cost")
    if declared is None:
        cost: dict[str, Any] = {"compute_usd": 0.0, "agent_usd_per_rollout": None, "agent_usd": None, "agent_basis": None,
                                "total_usd": None, "cap_usd": cap}
    else:
        per = float(declared["usd_per_rollout"])
        cost = {"compute_usd": 0.0, "agent_usd_per_rollout": per, "agent_usd": round(per * rollouts, 6),
                "agent_basis": declared.get("basis", "spec"), "total_usd": round(per * rollouts, 6), "cap_usd": cap}
    for key in how.get("cost_null") or []:
        cost[key] = None
    return None if how.get("cost_absent") else cost


def sweep(frozen: Any, argv: list[str]) -> int:
    how = _how()
    opts, words = frozen._options(argv)
    bare = [w for w in words if w != "sweep"]
    dry = bool(opts.get("--dry-run"))
    if len(bare) > 1:
        return _refuse(2, "unrecognized arguments: " + " ".join(bare[1:]))
    path = Path(bare[0]) if bare else Path("prove.toml")
    if not path.is_file():
        return _refuse(1, f"no sweep spec at {path}")
    try:
        spec = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        return _refuse(1, f"{path.name}: not TOML: {exc}")
    unknown = sorted(set(spec) - SPEC_KEYS)
    if unknown:
        return _refuse(1, f"{path.name}: unknown key {unknown[0]}")
    for key in ("target", "target_id", "t_unit"):
        if not spec.get(key):
            return _refuse(1, f"{path.name}: {key} is missing")
    axes = spec.get("axes") or {}
    if "scenario" not in axes:
        return _refuse(1, f"{path.name}: [axes.scenario] is missing")
    names = list(axes)
    cells = [dict(zip(names, values)) for values in itertools.product(*[axes[n]["values"] for n in names])]
    replicates = int(opts.get("--replicates") or spec.get("replicates") or 1)
    total = len(cells) * replicates
    cap = float(opts["--max-cost"]) if opts.get("--max-cost") else None
    if cap is not None and spec.get("cost") is None:
        return _refuse(1, NO_COST_LINE)
    cost = _cost(spec, total, cap, how)
    if cap is not None and float(spec["cost"]["usd_per_rollout"]) * total > cap:
        return _refuse(1, OVER_CAP_LINE)
    store = frozen._store(opts)
    pair = opts.get("--pair-with")
    salt = _salt()
    if pair:
        manifest = store / str(pair) / "manifest.json"
        if not manifest.is_file():
            return _refuse(1, f'no run "{pair}" in the store')
        salt = json.loads(manifest.read_text(encoding="utf-8")).get("run_salt") or salt
    plan = {"rollouts": total, "cells": len(cells), "replicates": replicates, "backend": "local", "target": spec["target"],
            "cost": how.get("plan_cost") or ("about $%.2f" % (cost["total_usd"] or 0) if cost and cost["total_usd"] is not None else "not priced"),
            "lines": []}
    schema = (how.get("schema") or {}).get("sweep", "poisson-prove.sweep/1")
    if dry:
        doc = {"schema": schema, "verdict": "plan", "sentence": f"{total} rollouts over {len(cells)} cells.", "plan": plan,
               "design_mde": {"mde": 0.25, "base_rate": 0.5, "direction": "either", "test": "paired"},
               "design_paired": bool(pair), "next": []}
        if cost is not None:
            doc["cost"] = cost
        _print("dry", json.dumps(doc, indent=2) + "\n")
        return _ended(how, "dry", 0)
    if not opts.get("--yes"):
        return _refuse(1, "this sweep spends, and nobody is at the keyboard to agree; pass --yes")

    store.mkdir(parents=True, exist_ok=True)
    n = len([p for p in store.iterdir() if p.is_dir()]) + 1
    run_id = f"prove-run-f11-{n}-{os.urandom(2).hex()}"
    run_name = str(opts.get("--name") or f"run-{n}")
    folder = store / run_id
    folder.mkdir()
    created = how.get("now") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest_doc = {"run_id": run_id, "run_name": run_name, "created_at": created, "run_salt": salt,
                    "paired_with": str(pair) if pair else None, "stopped_by": None}
    (folder / "manifest.json").write_text(json.dumps(manifest_doc), encoding="utf-8")
    events = folder / "events.jsonl"

    def event(kind: str, detail: dict) -> None:
        with open(events, "a", encoding="utf-8") as f:
            f.write(json.dumps({"schema": "poisson.run-event/1", "at": frozen._stamp(), "kind": kind, "detail": detail}) + "\n")

    event("planned", {"run_id": run_id, "rollouts": total, "backend": "local", "cost": plan["cost"]})
    event("started", {"run_id": run_id})
    state = {"done": 0, "errored": 0, "spent": 0.0}

    def interrupted(*_: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, interrupted)
    signal.signal(signal.SIGTERM, interrupted)
    rows = folder / "rows.jsonl"
    rows.write_text("", encoding="utf-8")
    try:
        capture = _Capture() if (spec.get("capture") or {}).get("instrument") and not how.get("no_capture") else None
        sys.path.insert(0, str(path.resolve().parent))          # Prove puts the spec's folder first
        module_name, _, attr = str(spec["target"]).partition(":")
        target = getattr(importlib.import_module(module_name), attr)
        config_hash = importlib.import_module("poisson_prove.store").config_hash
        for cfg in cells:
            ch = config_hash(cfg)
            for replicate in range(replicates):
                time.sleep(float(how.get("delay_ms") or 0) / 1000)
                seed = seed_of(salt, ch, replicate)
                began = time.monotonic()
                if capture:
                    capture.begin()
                outcome = t = horizon = error = None
                meta: dict[str, Any] = {}
                try:
                    episode = target(dict(cfg), seed)
                    outcome, t, horizon, meta = episode.outcome, float(episode.t), episode.horizon, dict(episode.meta or {})
                except KeyboardInterrupt:
                    raise
                except SystemExit:
                    raise
                except Exception as exc:                        # the rollout raised: an errored row
                    error = f"{type(exc).__name__}: {exc}"[:800]
                    state["errored"] += 1
                if capture:
                    trace = capture.end()
                    if error is None:
                        meta["trace"] = trace
                row = {"run_id": run_id, "config_hash": ch, "config": dict(cfg), "seed": seed, "replicate_index": replicate,
                       "outcome": outcome, "t": t, "horizon": horizon, "confidence": None, "meta": meta, "error": error,
                       "wall_time": round(time.monotonic() - began, 3), "backend_meta": {}, "case_id": None}
                with open(rows, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")
                state["done"] += 1
                event("progress", {"done": state["done"], "kept": state["done"] - state["errored"],
                                   "errored": state["errored"], "total": total})
    except KeyboardInterrupt:
        event("interrupted", {"kept": state["done"], "status": "partial"})
        frozen._entry(folder, run_id, created, state, "partial")
        sys.stderr.write(f'interrupted: {state["done"]} of {total} rollouts kept in run "{run_name}" (partial)\n')
        return 130                                              # with --json, no document
    except SystemExit:
        frozen._entry(folder, run_id, created, state, "partial")
        sys.stderr.write("stopped  the target called sys.exit\n")
        return 3
    kept = state["done"] - state["errored"]
    event("finished", {"status": "complete", "kept": kept})
    frozen._entry(folder, run_id, created, state, "complete")
    if total and kept == 0:
        sys.stderr.write(ALL_ERRORED.format(n=total) + "\n")
        return 3                                                # every rollout errored; no document
    doc = {"schema": schema, "verdict": "done", "sentence": f"{state['done']} of {total} rollouts ran.", "run_id": run_id,
           "run_name": run_name, "plan": plan, "design_mde": None, "status": "complete", "rows": state["done"],
           "with_outcome": kept, "no_outcome": state["errored"], "timed_out": 0, "wall_time_s": 0.0, "next": []}
    if cost is not None:
        doc["cost"] = cost
    _print("sweep", json.dumps(doc, indent=2) + "\n")
    return _ended(how, "sweep", 0)


# ---------------------------------------------------------------- the other verbs: the frozen stand-in's

def _others(frozen: Any, verb: str, argv: list[str]) -> int:
    import contextlib
    import io

    how = _how()
    schema = (how.get("schema") or {}).get(verb)
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = frozen.main(argv)
    text = printed.getvalue()
    if code == 0 and (schema or (verb == "diff" and "left_out" in how)):
        doc = json.loads(text)
        if schema:
            doc = {"schema": schema, **{k: v for k, v in doc.items() if k != "schema"}}
        if verb == "diff" and "left_out" in how:
            doc["left_out"] = how["left_out"]
        text = json.dumps(doc, indent=2) + "\n"
    if text:
        _print(verb, text)
    return _ended(how, verb, code) if code == 0 else code


def main(argv: list[str]) -> int:
    frozen = _frozen()
    lead, rest = [], list(argv)
    while rest and rest[0].startswith("--"):
        lead.append(rest.pop(0))
        if lead[-1] == "--store" and rest:
            lead.append(rest.pop(0))
    if rest and rest[0] == "sweep":
        frozen._record("poisson-prove")
        return sweep(frozen, lead + rest[1:])
    if rest and rest[0] in ("runs", "diff", "check"):
        return _others(frozen, rest[0], list(argv))
    return frozen.main(list(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
