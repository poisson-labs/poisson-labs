"""The local loader's part for the open calls contract 1.2 adds: fixes and experiments (O47 to O50), pinned tests (O51 to O54), production reads and cases (O55 to O59).

`local_server.Backend` reaches a family through three names and nothing else:

    WRITTEN            {kind: [glob patterns relative to the backend's root]}, added to the backend's
                       `written` (LOADER.md; LT11). Narrow patterns only.
    file(backend)      files the family's records from the fixture's 1.2 additions
                       (`backend.manifest["added"]`, FIXTURE.md "Added at 1.2") as the server keeps them,
                       at the end of `Backend._load`.
    stand_in(backend)  puts the family's stand-ins in place (an engine of `poisson_labs.server.engines`
                       that is another module's), at the end of `Backend._stand_in`. It returns the
                       functions that undo it.

What is filed, each as the server itself keeps it:

- **The eleven fixes** (`added.fixes.fixes`): each a finished `fix` job with its plan, `<home>/jobs/<fix>/job.json`
  and `fix_check.json`, Trace's document byte for byte as the fixture has it. Each started nothing here, so
  `started` is `null`.
- **The eleventh fix's recording** (`added.fixes.fixes[10].tapes`): the fixture's tapes are a made-up JSON of
  its own, so each is written as a tape in the lab's format (one gzip JSON-lines file, a header line
  and one line an exchange) at `tapes/new/<config_hash>-<seed>.jsonl.gz`, and `tapes.json` is written as
  `poisson.lab.tapes/1` with each tape's own digest and size. The fixture's damaged tape (its bytes do not
  match the digest the fixture lists for it) stays damaged: its entry keeps a digest its bytes do not have.
  The outcome and `outcome_by` of each recorded conversation are where the server reads them, in the stand-in
  Prove store: a run of the new side, each row with its root span.
- **The three experiments** (`added.experiments.experiments`): each a finished `experiment` job with its plan
  and `diff.json`, the fixture's own `diff/1` document byte for byte.

What is stood in:

- **The pin's test file** (`engines.pin_source`): in place of `poisson_labs.pinned.source(pin)`, the
  stand-in writes the pinned test's file.
- **The masker of a production case** (`engines.case_masker`): in place of the lab's masker, the
  stand-in replaces e-mail addresses, the one kind the fixture plants, and counts them.
- **Trace's `import` and `conversation`** are verbs of the stand-in command (`standins/trace_cli.py`); they read
  the fixture's two exports under `new_calls/production/`.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import importlib
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import translate

ENGINES_MODULE = "poisson_labs.server.engines"
PRODUCTION_MODULE = "poisson_labs.server._production"
TAPES_SCHEMA = "poisson.lab.tapes/1"
UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

#: The two kinds of file these calls add. Every pattern names the lab's own home, and a `*` takes
#: the folders between (LT11 reads them with `fnmatch`). A recording job's `tapes/<side>/` files
#: and `tapes.json` are of the `jobs` kind, whose pattern `home/jobs/*/*` already takes them.
WRITTEN: dict[str, list[str]] = {
    # `<home>/pins/<pin>/<to>/`: the test file, and `pinned/<pin>/` with `pin.json` and the
    # recordings.
    "pins": ["home/pins/*/test_pinned_*.py", "home/pins/*/pinned/*/pin.json", "home/pins/*/pinned/*/*.jsonl.gz"],
    # `<home>/production/reads/<read>/` with Trace's document, the read, its conversations and Trace's own
    # store; `<home>/production/cases/<case>/` with the case and its script.
    "production": ["home/production/reads/*/import.json", "home/production/reads/*/read.json",
                   "home/production/reads/*/conversations.json", "home/production/reads/*/store/*",
                   "home/production/cases/*/case.json", "home/production/cases/*/script.json",
                   "home/production/cases/*/script.txt"],
}


def _loader(backend: Any) -> Any:
    """The loader's own module, as it was loaded: its ids are the ones every filed record uses."""
    return sys.modules[type(backend).__module__]


def _when(at: str) -> datetime:
    return datetime.strptime(at, UTC_FORMAT).replace(tzinfo=timezone.utc)


def _plan(backend: Any, loader: Any, kind: str, name: str, at: str, scenarios: Any, **more: Any) -> dict:
    """A filed plan, in the shape `Backend._file_records` files the fixture's others in."""
    when = _when(at)
    plan = {
        "schema": "poisson.api.plan/1", "id": loader.made_id("pln", when, "plan/" + name), "name": name,
        "tenant": "local", "install": backend.install, "by": {"id": "local", "name": None}, "created_at": at,
        "system": backend.system, "kind": kind, "arm": None, "from_node": None, "scenarios": scenarios, "where": "this_machine",
        "does": None, "calls": None, "episodes": None, "estimate_usd": None, "estimate_source": None,
        "cap_usd": "5.00", "covers": None, "leaves_out": None, "sweep": None, "keys": None, "ready": True,
        "not_ready": None, "approve_with": {"command": f"poisson approve {name}", "url": None},
        "expires_at": (when + timedelta(hours=24)).strftime(UTC_FORMAT), "made_by": None, "replaced_by": None,
        "job": name, "ran": None, "made_by_name": None, "setup_behind": None, "same_conversations": None, "sides": None,
    }
    plan.update(more)
    backend._write(backend.home / "plans" / f"{name}.json",
                   {"schema": loader.PLAN_FILE_SCHEMA, "plan": plan, "idempotency_key": None, "body_sha256": None})
    return plan


def _job(backend: Any, loader: Any, kind: str, word: str, name: str, at: str, runs: list[dict], result: dict) -> Path:
    """A filed job that ended `done` and started nothing here. Its record's id is the job's own 26 characters
    under the record's kind word, as the server makes it."""
    when = _when(at)
    job_id = loader.made_id("job", when, "job/" + name)
    job = {
        "schema": "poisson.api.job/1", "id": job_id, "name": name,
        "tenant": "local", "install": backend.install, "by": {"id": "local", "name": None}, "created_at": at,
        "system": backend.system, "kind": kind, "status": "done", "started": None, "started_at": at, "ended_at": at,
        "progress": {"episodes_done": None, "episodes_total": None, "spent_usd": None, "cap_usd": "5.00",
                     "failed_not_agent": 0, "eta_s": None},
        "result": {"kind": kind, "id": f"{word}_{job_id.partition('_')[2]}", "name": name, **result},
        "stop_reason": None, "queued_behind": None, "where": "this_machine",
    }
    folder = backend.home / "jobs" / name
    backend._write(folder / "job.json", {"schema": loader.JOB_FILE_SCHEMA, "job": job, "plan": name, "runs": runs, "comparison": None})
    (folder / "log.jsonl").write_text(json.dumps({"n": 1, "at": at, "line": "Filed from the fixture."}) + "\n", encoding="utf-8")
    return folder


# ---------------------------------------------------------------- fixes and experiments


def _tape_bytes(tape: dict, config_hash: str, outcome: str | None) -> bytes:
    """One of the fixture's made-up tapes as a tape of the lab's format: a header line, then one
    line for each exchange in order, gzipped, the same bytes on every run."""
    lines = [{"config_hash": config_hash, "seed": tape["seed"], "scenario": tape["scenario"], "outcome": outcome, "t": 1.0,
              "fingerprint": hashlib.sha256(json.dumps(tape, sort_keys=True).encode()).hexdigest()}]
    seen: dict[str, int] = {}
    for exchange in tape.get("exchanges", []):
        namespace = str(exchange.get("namespace"))
        body = json.dumps(exchange.get("request")).encode()
        key = hashlib.sha256(json.dumps({"ns": namespace, "method": "POST", "path": "/", "body": body.decode()},
                                        sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        seen[key] = seen.get(key, 0) + 1
        lines.append({"ordinal": exchange.get("n"), "namespace": namespace, "key": key, "occurrence": seen[key], "method": "POST",
                      "path": "/", "request_body": base64.b64encode(body).decode(), "status": 200,
                      "content_type": "application/json",
                      "response_body": base64.b64encode(json.dumps(exchange.get("reply")).encode()).decode(),
                      "usage": None, "cost_usd": None})
    return gzip.compress("".join(json.dumps(line) + "\n" for line in lines).encode("utf-8"), mtime=0)


def _file_recording(backend: Any, fix: dict, folder: Path, run: dict) -> None:
    """The fix's recording: its tapes under `tapes/new/`, `tapes.json`, and the new side's run in the stand-in
    Prove store with each recorded conversation's outcome and the `outcome_by` of its root span."""
    source = backend.fixture / fix["tapes"]
    hashes = translate.config_hashes(backend.fixture)
    entries, rows = [], []
    for index, tape in enumerate(json.loads(source.read_text(encoding="utf-8"))["tapes"]):
        found = (source.parent / tape["file"]).read_bytes()
        config_hash = hashes[tape["scenario"]]
        data = _tape_bytes(json.loads(found), config_hash, tape.get("outcome"))
        rel = f"tapes/new/{config_hash}-{tape['seed']}.jsonl.gz"
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(data)
        # A tape the fixture damaged (its bytes are not the ones its listed digest names) stays damaged.
        intact = hashlib.sha256(found).hexdigest() == tape["sha256"]
        entries.append({"side": "new", "file": rel, "sha256": hashlib.sha256(data).hexdigest() if intact else tape["sha256"],
                        "bytes": len(data), "scenario": tape["scenario"], "config_hash": config_hash, "seed": tape["seed"],
                        "run": run["prove_run"]})
        start = translate.EPOCH_NS + index * 60_000 * translate.MS
        root = translate.span_record(f"fix-{index}-0", None, "agent", "answer", start, start + 900 * translate.MS)
        root.update(outcome=tape.get("outcome"), outcome_by=tape.get("outcome_by"))
        rows.append({"run_id": run["prove_run"], "config_hash": config_hash, "config": {"scenario": tape["scenario"]},
                     "seed": tape["seed"], "replicate_index": index, "outcome": tape.get("outcome"), "t": 1.0, "horizon": 12.0,
                     "confidence": None, "meta": {"trace": translate.trace_record([root])}, "error": None, "wall_time": 1.5,
                     "backend_meta": {}, "case_id": None})
    backend._write(folder / "tapes.json", {"schema": TAPES_SCHEMA, "tapes": entries})
    store = backend.tools.store / run["prove_run"]
    store.mkdir(parents=True, exist_ok=True)
    backend._write(store / "manifest.json", {"run_id": run["prove_run"], "run_name": run["name"], "created_at": fix["created_at"]})
    (store / "rows.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _file_fixes(backend: Any, loader: Any) -> None:
    m = backend.manifest
    runs = {r["name"]: r for r in m["prove"]["runs"]}
    comparisons = {c["name"]: c for c in m["prove"]["comparisons"]}
    for fix in m["added"]["fixes"]["fixes"]:
        name, at = fix["name"], fix["created_at"]
        selecting = comparisons.get(fix["failing_from"], {}).get("after")
        head = dict((runs.get(selecting) or runs[m["prove"]["baseline"]["name"]])["commit"])
        sides = [{"name": f"{name}-old", "role": "old", "prove_run": f"prove-run-{name}-old",
                  "commit": {"sha": fix["old"], "branch": None, "dirty": False}},
                 {"name": f"{name}-new", "role": "new", "prove_run": f"prove-run-{name}-new", "commit": {**head, "dirty": True}}]
        _plan(backend, loader, "fix", name, at, fix["scenarios"], fix={
            "failing_from": {"name": fix["failing_from"], "run": selecting}, "scenarios": fix["scenarios"],
            "old_commit": {"sha": fix["old"], "from": "base"},
            "baseline": {"name": fix["baseline"], "commit": (runs.get(fix["baseline"]) or {}).get("commit")},
            "max_mde": fix["max_mde"], "same_seeds": True, "records": bool(fix.get("tapes")),
            "records_reason": None if fix.get("tapes") else "cannot_record"})
        folder = _job(backend, loader, "fix", "fix", name, at, sides,
                      {"verdict": fix["verdict"] if fix["schema"] == "poisson-trace.fix-check/2" else None,
                       "direction": fix["direction"] if fix["schema"] == "poisson-trace.fix-check/2" else None})
        shutil.copyfile(backend.fixture / fix["trace"], folder / "fix_check.json")
        if fix.get("tapes"):
            _file_recording(backend, fix, folder, sides[1])


def _file_experiments(backend: Any, loader: Any) -> None:
    m = backend.manifest
    head = m["prove"]["baseline"]["commit"]
    for experiment in m["added"]["experiments"]["experiments"]:
        name, at = experiment["name"], experiment["created_at"]
        arms = dict(zip(("a", "b"), experiment["arms"]))
        doc = json.loads((backend.fixture / experiment["diff"]).read_text(encoding="utf-8"))
        sides = [{"name": f"{name}-{side}", "role": side, "prove_run": f"prove-run-{name}-{side}", "commit": dict(head)} for side in arms]
        _plan(backend, loader, "experiment", name, at, None,
              experiment={"arms": arms, "scenarios": None, "max_mde": None, "question": experiment["question"], "replicates": 3})
        folder = _job(backend, loader, "experiment", "exp", name, at, sides, {"verdict": doc.get("verdict"), "sentence": doc.get("sentence")})
        shutil.copyfile(backend.fixture / experiment["diff"], folder / "diff.json")


def file(backend: Any) -> None:
    added = backend.manifest.get("added") or {}
    loader = _loader(backend)
    if "fixes" in added:
        _file_fixes(backend, loader)
    if "experiments" in added:
        _file_experiments(backend, loader)


# ---------------------------------------------------------------- the stand-ins


def _slug(scenario: str, seed: Any, number: str) -> str:
    """The pinned test function's name."""
    made = re.sub(r"[^a-z0-9]+", "_", str(scenario).lower()).strip("_")[:60]
    if not made or made[0].isdigit():
        made = f"pin_{number}"
    return f"test_{made}_seed_{seed}"


def pin_source(pin: Any) -> str:
    """A stand-in for `poisson_labs.pinned.source(pin)`: the test file's text for a `pin.json`
    document, in the pinned test file's shape."""
    name, scenario, seed = str(pin["name"]), str(pin["scenario"]), pin["seed"]
    shown = scenario if re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", scenario) else str(pin.get("config_hash"))[:12]
    commit = ((pin.get("recorded") or {}).get("commit") or {}).get("sha") or "your code"
    return (f"# A pinned test made by poisson: {name}, scenario {shown}, seed {seed},\n"
            f"# as it resolved on {str(commit)[:7]} with your change. It replays its recording with no network and\n"
            "# no key. If your code now asks something the recording does not hold, the test says so;\n"
            f"# record it again with /plan pin {name}.\n"
            "from pathlib import Path\n\n"
            "from poisson_labs.pinned import check\n\n\n"
            f"def {_slug(scenario, seed, name.rsplit('-', 1)[-1])}() -> None:\n"
            f'    check(Path(__file__).parent / "pinned" / "{name}")\n')


def case_masker(conversation: Any, *, keep_customer_text: bool, environ: Any = None) -> dict:
    """A stand-in for the case masker: what a production case keeps of Trace's conversation
    document. It replaces e-mail addresses (the one kind the fixture plants), the same address by
    the same stand-in, and counts them by kind. Production's own replies are never among the turns
    it gives back."""
    found: dict[str, str] = {}

    def mask(value: Any) -> Any:
        if isinstance(value, str):
            return value if keep_customer_text else EMAIL.sub(lambda e: found.setdefault(e.group(0), f"customer-{len(found) + 1}@example.com"), value)
        if isinstance(value, list):
            return [mask(v) for v in value]
        if isinstance(value, dict):
            return {k: mask(v) for k, v in value.items()}
        return value

    turns = [mask(turn) for turn in conversation.get("turns") or [] if isinstance(turn, str)]
    occurrences: dict[str, int] = {}
    calls = []
    for call in conversation.get("tool_calls") or []:
        name = str(call.get("name"))
        occurrences[name] = occurrences.get(name, 0) + 1
        calls.append({"name": name, "arguments": mask(call.get("arguments")), "result": mask(call.get("result")), "occurrence": occurrences[name]})
    return {"turns": turns, "tool_calls": calls, "masked": {"email": len(found)} if found else {}}


def stand_in(backend: Any) -> list[Callable[[], None]]:
    engines = importlib.import_module(ENGINES_MODULE)
    undo: list[Callable[[], None]] = []
    for name, held in (("pin_source", pin_source), ("case_masker", case_masker)):
        old = getattr(engines, name, None)
        setattr(engines, name, held)
        undo.append(lambda name=name, old=old: setattr(engines, name, old))
    # Production reads are held back from the version the lab ships (`_production.AVAILABLE`). The
    # shared tests still hold their calls, so this loader turns them on, as it stands in the masker.
    production = importlib.import_module(PRODUCTION_MODULE)
    was = production.AVAILABLE
    production.AVAILABLE = True
    undo.append(lambda: setattr(production, "AVAILABLE", was))
    return undo
