"""A stand-in for the `poisson-prove` command. It runs no model, reads no key and spends nothing.

It answers `runs`, `sweep`, `diff` and `check` from the files the loader put under
`$POISSON_STANDIN_HOME`, records its own command line and working folder, and keeps a small
store of its own that the stand-in reader (`site/poisson_prove/store.py`) reads back.

What it takes from the real command (Prove at 00daf79): the verbs, `--store`, `--json`,
`--dry-run`, `--yes`, `--max-cost`, `--name`; the exit codes 0, 1, 2 and 130; the event log
`<store>/<run>/events.jsonl` with its `planned`, `started`, `progress`, `finished` and
`interrupted` lines; the `cost` object of `sweep/1`. Where real Prove has no way to say a thing
the lab needs, the stand-in's own way is marked STAND-IN and listed in `tests/f0_server/README.md`.

The cap (OT31 and F0.59): Prove never stops
a running sweep for cost on this machine, and neither does this stand-in. `--max-cost` is taken
and written into the `cost` object, and nothing more: no run stops at it, no document carries
`stopped_by: "max_cost"`, and no exit 3 is a cap. The cap stop is the lab's gateway's, which
interrupts Prove: exit 130, as a person's stop. (Until poisson-contract-tests 1.1.7 the stand-in
stopped itself at `--max-cost` and printed `stopped_by: "max_cost"` with exit 3, which real Prove
never does.)
"""

from __future__ import annotations

import hashlib
import json
import os
import signal
import sys
import time
import tomllib
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
DATA = HOME / "data"


def _record(tool: str) -> None:
    if "POISSON_STANDIN_HOME" not in os.environ:
        return          # started without a home, as `poisson doctor` asks a version: nowhere to keep it
    line = json.dumps({"tool": tool, "argv": sys.argv[1:], "cwd": os.getcwd()})
    with open(HOME / "commands.jsonl", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _options(argv: list[str]) -> tuple[dict[str, str | bool], list[str]]:
    """Options and bare words. `--name=value` and `--name value` are both read."""
    takes = {"--store", "--max-cost", "--name", "--pair-with", "--replicates", "--event", "--fail-on",
             "--method", "--q", "--target", "--note", "--backend", "--salt", "--max-rollouts"}
    opts: dict[str, str | bool] = {}
    words: list[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--") and "=" in a:
            k, _, v = a.partition("=")
            opts[k] = v
        elif a in takes and i + 1 < len(argv):
            opts[a] = argv[i + 1]
            i += 1
        elif a.startswith("--"):
            opts[a] = True
        else:
            words.append(a)
        i += 1
    return opts, words


def _store(opts: dict) -> Path:
    given = opts.get("--store") or os.environ.get("POISSON_PROVE_STORE") or "prove-runs"
    return Path(str(given))


def _fail(code: int, line: str) -> int:
    sys.stderr.write(f"error: {line}\n")
    return code


def config_hash(scenario: str) -> str:
    known = json.loads((DATA / "config_hashes.json").read_text()) if (DATA / "config_hashes.json").is_file() else {}
    return known.get(scenario) or hashlib.sha256(f"scenario={scenario}".encode()).hexdigest()[:16]


# ---------------------------------------------------------------- runs

def runs_document(store: Path) -> str:
    """The `runs/1` document: the loader's document as found, with this store's new runs added. Each
    entry holds the keys Prove 0.5.0 prints, and Prove numbers its runs from the newest, 1 first."""
    extra = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(store.glob("*/entry.json"), key=lambda p: p.stat().st_mtime_ns)]
    head = store / "runs.head.json"
    if head.is_file():
        text = head.read_text(encoding="utf-8")
        if not extra:
            return text
        doc = json.loads(text)
    else:
        doc = {"schema": "poisson-prove.runs/1", "verdict": "ok", "sentence": "", "store": str(store), "runs": [], "next": []}
    doc["runs"] = [*doc["runs"], *extra]
    listed = [entry for entry in doc["runs"] if isinstance(entry, dict)]
    for index, entry in enumerate(listed):
        if "number" in entry:
            entry["number"] = len(listed) - index
    if "sentence" in doc:
        doc["sentence"] = f"{len(doc['runs'])} runs in {doc.get('store')}"
    return json.dumps(doc, indent=2) + "\n"


# ---------------------------------------------------------------- the gateway (1.2.2)

def _model() -> str:
    """The model the system asks for: the setup's `[model] requested`, from the setup file the job
    names for its gateway (`POISSON_LABS_SETUP`); the fixture's `gpt-4.1` where none is named."""
    try:
        setup = tomllib.loads(Path(os.environ["POISSON_LABS_SETUP"]).read_text(encoding="utf-8"))
        requested = setup.get("model", {}).get("requested")
        return requested if isinstance(requested, str) and requested else "gpt-4.1"
    except (KeyError, OSError, tomllib.TOMLDecodeError):
        return "gpt-4.1"


def _post(url: str, body: dict) -> tuple[int, dict]:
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


def through_gateway(gateway: str, proc: str, scenario: str, seed: int) -> str | None:
    """STAND-IN, 1.2.2. One conversation's one model call, through the job's gateway on its
    wire: the episode opened, the `agent` call, the episode closed. The call goes on to the
    address of the setup's `[[hosts]]` row, which the loader carries to its stand-in provider; the
    gateway prices the answer and holds the plan's cap. Gives `None` when the call was answered, else
    the gateway's word for the refusal (`cap` once the tally has reached the cap)."""
    base = f"{gateway.rstrip('/')}/p/{proc}"
    status, opened = _post(f"{base}/episode/open", {"app": "standin", "config_hash": config_hash(scenario), "seed": seed,
                                                     "scenario": scenario, "call_cap": None})
    if status != 200:
        return str((opened.get("error") or {}).get("type") or status)
    try:
        status, said = _post(f"{base}/agent/v1/chat/completions",
                             {"model": _model(), "messages": [{"role": "user", "content": f"scenario {scenario}"}]})
        return None if status == 200 else str((said.get("error") or {}).get("type") or status)
    finally:
        _post(f"{base}/episode/close", {})


# ---------------------------------------------------------------- sweep

def _scenarios(argv: list[str]) -> list[str]:
    """STAND-IN. Real Prove has no option that picks scenarios. The setup's scenario
    ids are its `[[scenarios]]` tables' (the loader writes them to `scenarios.json`, in the
    file's order). The stand-in runs every one it finds on its command line, as an argument of
    its own or inside a comma list or a `name=value` pair, or quoted in the text of a file the
    command line names (the job's spec, whose `[axes.scenario] values` are the plan's scenarios).
    Those on the command line come in the order found there, those in a file in the setup's order.
    With none it runs the first scenario of the setup."""
    known = json.loads((DATA / "scenarios.json").read_text())
    found: list[str] = []
    texts: list[str] = []
    for a in argv:
        for part in a.replace("=", ",").split(","):
            if part in known and part not in found:
                found.append(part)
        try:
            path = Path(a)
            if path.is_file() and path.stat().st_size < 1_000_000:
                texts.append(path.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            pass
    for one in known:
        if one not in found and any(f'"{one}"' in text or f"'{one}'" in text for text in texts):
            found.append(one)
    return found or known[:1]


def sweep(argv: list[str]) -> int:
    opts, words = _options(argv)
    store = _store(opts)
    # The scene's flag `scenario_filter: false` (contract 1.2, OT99; LOADER.md "Changed at 1.2"): this
    # stand-in is then a Prove with no scenario filter, as real Prove is today. It takes one bare
    # word, its spec's path, and refuses a `name=value` word, dry run or not: exit 2, no document.
    picks = [word for word in words if "=" in word]
    if picks and (DATA / "no_scenario_filter").is_file():
        return _fail(2, f"unrecognized arguments: {' '.join(picks)}")
    if opts.get("--dry-run"):
        sys.stdout.write((DATA / "sweep.json").read_text(encoding="utf-8"))
        return 0
    if not opts.get("--yes"):
        return _fail(1, "this sweep spends, and nobody is at the keyboard to agree; pass --yes")
    script = json.loads((DATA / "script.json").read_text())
    scenarios = _scenarios(argv)
    replicates = int(opts.get("--replicates") or script.get("replicates", 3))
    cap = float(opts["--max-cost"]) if opts.get("--max-cost") else None
    store.mkdir(parents=True, exist_ok=True)
    n = len([p for p in store.iterdir() if p.is_dir()]) + 1
    run_id = f"prove-run-made-{n}-{os.urandom(2).hex()}"
    run_name = str(opts.get("--name") or f"run-{n}")
    folder = store / run_id
    folder.mkdir()
    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (folder / "manifest.json").write_text(json.dumps({"run_id": run_id, "run_name": run_name, "created_at": created}))
    total = len(scenarios) * replicates
    events = folder / "events.jsonl"

    def event(kind: str, detail: dict) -> None:
        with open(events, "a", encoding="utf-8") as f:
            f.write(json.dumps({"schema": "poisson.run-event/1", "at": _stamp(), "kind": kind, "detail": detail}) + "\n")

    event("planned", {"run_id": run_id, "rollouts": total, "backend": "local", "cost": "about $%.2f" % (0.04 * total)})
    event("started", {"run_id": run_id})
    state = {"done": 0, "errored": 0, "spent": 0.0}

    def interrupted(*_: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, interrupted)
    signal.signal(signal.SIGTERM, interrupted)
    rows = folder / "rows.jsonl"
    # STAND-IN, 1.2.2: a sweep sends its conversations through the job's gateway only when every
    # scenario it runs is marked `through_gateway` (the `reaches_cap` plan's `sc-costly` alone). A
    # sweep of the setup's whole list (a `smoke` plan, which names no scenarios) runs as before
    # 1.2.2, so its cap of 1.00 is never reached by `sc-costly`'s 0.50 a conversation: the frozen
    # tests that run `smoke` to `done` (tests/f0_server, tests/f14_team) hold.
    marked = all((script.get("scenarios", {}).get(one) or {}).get("through_gateway") for one in scenarios)
    gateway = os.environ.get("POISSON_LABS_GATEWAY") if marked else None
    proc = f"prove-{os.getpid()}"
    # The loader's `fail_after`: this sweep breaks off by a failure of Prove's own once it has kept that many
    # conversations. What it kept stays in the store, and it prints no document.
    fails_after = int((DATA / "fails_after").read_text()) if (DATA / "fails_after").is_file() else None

    def broke_off() -> int:
        event("interrupted", {"kept": state["done"], "status": "partial"})
        _entry(folder, run_id, created, state, "partial")
        return _fail(1, "the sweep's worker process ended early")

    try:
        k = 0
        for scenario in scenarios:
            how = {**script["default"], **script.get("scenarios", {}).get(scenario, {})}
            outcomes = script.get("per_scenario_outcomes", {}).get(scenario)
            for replicate in range(replicates):
                if fails_after is not None and k == fails_after:
                    return broke_off()
                k += 1
                time.sleep(how["delay_ms"] / 1000)
                failure = how.get("failure")
                failed = bool(failure) and k % failure["every"] == 0
                error = None
                if failed:
                    error = "infra: " + failure["kinds"][(k // failure["every"]) % len(failure["kinds"])].replace("_", " ")
                    state["errored"] += 1
                cost = float(how["cost_usd"])
                if not failed and gateway and how.get("through_gateway"):
                    # 1.2.2: the conversation's call passes the job's gateway, which prices it; a call the
                    # gateway refuses (its cap reached) ends the conversation with an error and costs nothing.
                    refused = through_gateway(gateway, proc, scenario, 101 + replicate)
                    if refused is not None:
                        failed, error, cost = True, f"infra: the gateway refused the call ({refused})", 0.0
                        state["errored"] += 1
                outcome = None if failed else (outcomes[replicate % len(outcomes)] if outcomes else how["outcome"])
                base = 1_000_000_000 * k
                spans = [] if failed else [
                    _span(f"m{k}-0", None, "agent", "answer", base, base + 900_000_000),
                    _span(f"m{k}-1", f"m{k}-0", "llm", "greet", base + 10_000_000, base + 300_000_000),
                    _span(f"m{k}-2", f"m{k}-0", "tool", "lookup_order", base + 310_000_000, base + 600_000_000),
                ]
                row = {"run_id": run_id, "config_hash": config_hash(scenario), "config": {"scenario": scenario},
                       "seed": 101 + replicate, "replicate_index": replicate, "outcome": outcome,
                       "t": None if failed else 1.0, "horizon": None if failed else 12.0, "confidence": None,
                       "meta": {} if failed else {"trace": _trace(spans)}, "error": error, "wall_time": how["delay_ms"] / 1000,
                       "backend_meta": {}, "case_id": None}
                with open(rows, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")
                state["done"] += 1
                state["spent"] += cost
                event("progress", {"done": state["done"], "kept": state["done"], "errored": 0, "total": total})
                # No cost stop here: `--max-cost` stops no running sweep. The lab's gateway
                # holds the cap, and the lab interrupts Prove (exit 130, below).
    except KeyboardInterrupt:
        event("interrupted", {"kept": state["done"], "status": "partial"})
        _entry(folder, run_id, created, state, "partial")
        sys.stdout.write(json.dumps({"schema": "poisson-prove.sweep/1", "verdict": "stopped",
                                     "sentence": f'interrupted: {state["done"]} of {total} rollouts kept in run "{run_name}" (partial)',
                                     "next": [f"poisson-prove sweep --resume {run_id}"]}, indent=2) + "\n")
        return 130
    kept = state["done"] - state["errored"]
    event("progress", {"done": state["done"], "kept": kept, "errored": state["errored"], "total": total})
    status = "complete"
    event("finished", {"status": status, "kept": kept})
    _entry(folder, run_id, created, state, status)
    # A sweep that ran to its end: `stopped_by` is null. Nothing here stops a run but an
    # interrupt (above), so the stand-in never exits 3 for the cap.
    doc = {"schema": "poisson-prove.sweep/1", "verdict": "done",
           "sentence": f"{state['done']} of {total} rollouts ran.", "run_id": run_id, "run_name": run_name,
           "plan": {"rollouts": total, "cells": len(scenarios), "replicates": replicates, "backend": "local",
                    "target": "agent/app.py:answer", "cost": "about $%.2f" % (0.04 * total), "lines": []},
           "cost": {"compute_usd": 0.0, "agent_usd_per_rollout": 0.04, "agent_usd": round(state["spent"], 6),
                    "agent_basis": "spec", "total_usd": round(state["spent"], 6), "cap_usd": cap},
           "design_mde": None, "status": status, "rows": state["done"], "with_outcome": kept,
           "no_outcome": state["errored"], "timed_out": 0, "wall_time_s": 0.0, "stopped_by": None, "next": []}
    sys.stdout.write(json.dumps(doc, indent=2) + "\n")
    return 0


def _span(span_id: str, parent: str | None, kind: str, name: str, start: int, end: int | None) -> dict:
    return {"span_id": span_id, "parent_id": parent, "kind": kind, "name": name, "start_ns": start, "end_ns": end,
            "input": None, "output": None, "tokens": None, "confidence": None, "error": None, "code": None, "attrs": {},
            "operation": None, "step_name": None, "outcome": None, "outcome_by": None, "attempt": None, "gate": None,
            "truncated": None, "bytes_original": None}


def _trace(spans: list[dict]) -> dict:
    return {"schema": "poisson-prove.trace/1", "source": "record", "source_version": None, "dropped": 0,
            "spans": spans, "truncated": None, "alias_map_version": None}


def _entry(folder: Path, run_id: str, created: str, state: dict, status: str) -> None:
    # Prove 0.5.0's eleven keys, in its order. `number` is set when the list is printed.
    manifest = folder / "manifest.json"
    run_name = (json.loads(manifest.read_text(encoding="utf-8")).get("run_name") if manifest.is_file() else None) or run_id
    entry = {"number": 0, "run_id": run_id, "run_name": run_name, "status": status, "backend": "local",
             "target_id": "agent", "t_unit": "turns", "rows": state["done"], "no_outcome": state["errored"],
             "created_at": created, "poisson_prove_version": "0.5.0"}
    # Whole or absent: a `runs` asked while this run is being written must never read half a file.
    part = folder / "entry.json.part"
    part.write_text(json.dumps(entry, indent=2), encoding="utf-8")
    os.replace(part, folder / "entry.json")


# ---------------------------------------------------------------- diff and check

def _pair(verb: str, argv: list[str]) -> int:
    opts, words = _options(argv)
    if len(words) != 2:
        return _fail(2, f"{verb} takes two runs here")
    if verb == "check" and not opts.get("--event"):
        return _fail(1, "check needs --event NAME")
    store = _store(opts)
    for run in words:
        if not (store / run / "manifest.json").is_file():
            return _fail(1, f'no run "{run}" in the store')
    one = DATA / verb / f"{words[0]}__{words[1]}.json"
    text = (one if one.is_file() else DATA / f"{verb}_default.json").read_text(encoding="utf-8")
    sys.stdout.write(text)
    return 0


def main(argv: list[str]) -> int:
    _record("poisson-prove")
    argv = list(argv)
    lead: list[str] = []
    while argv and argv[0].startswith("--"):          # --store PATH may come before the verb
        lead.append(argv.pop(0))
        if lead[-1] == "--store" and argv:
            lead.append(argv.pop(0))
    if not argv:
        return _fail(2, "a verb is needed")
    verb, rest = argv[0], lead + argv[1:]
    if verb == "runs":
        opts, _ = _options(rest)
        sys.stdout.write(runs_document(_store(opts)))
        return 0
    if verb == "sweep":
        return sweep(rest)
    if verb in ("diff", "check"):
        return _pair(verb, rest)
    if verb == "serve":
        # Never to be run by the lab. It answers, so that a build that runs it
        # is caught by what it then serves and by the record of this command line.
        sys.stdout.write(json.dumps({"schema": "poisson-prove.viewpair/7", "verdict": "ok", "sentence": "a page"}) + "\n")
        return 0
    return _fail(2, f'no verb "{verb}"')


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
