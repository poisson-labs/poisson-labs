"""Finished conversations laid on record, so a scripted world's live plans are priced.

A live plan is priced from the finished conversations of its system's jobs: each line of a
job's `conversations.jsonl` that names one of the plan's scenarios, carries that scenario's
digest and the setup's models, and whose row in the job's run ended with an outcome. A world
whose provider is scripted runs no real conversation, so its support lays those lines: one
finished conversation of each scenario of the setup, in a job the world already holds, with a
run of their rows in the store.

The digest is worked out here from the setup file and git alone, by the rule the lab states
for it, and never by the lab's own code: the hex SHA-256 of the canonical JSON (keys sorted,
separators `,` and `:`, UTF-8, non-ASCII as itself) of

    {"scenario": <the scenario's [[scenarios]] table>, "conversation": <the [conversation] table or null>,
     "files": [{"path": <path from the setup's folder, with />, "sha256": <hex of the file's bytes>}, ...]}

with both tables as TOML parses them, and `files` each file one of the scenario's `files`
patterns matches among the files git lists for the folder (tracked, and untracked but not
ignored), sorted by path.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import tomllib
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from poisson_labs import scenario_files  # the one glob rule of a scenario's `files`

SIDE = "measured"
RUN = "prove-run-measured"
#: How a job's record names the laid lines' run.
ENTRY = {"name": None, "role": SIDE, "prove_run": RUN, "commit": None}
#: What the stand-in provider reports for one call.
USAGE = {"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1200}
#: A call that reported no tokens: its conversation measures its scenario at $0.
FREE = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _plain(held) for key, held in value.items()}
    if isinstance(value, list):
        return [_plain(one) for one in value]
    return value.isoformat() if hasattr(value, "isoformat") else value


def listed(folder: Path) -> list[str]:
    """The folder's files as git lists them; where git lists none, the files on disk."""
    done = subprocess.run(["git", "-C", str(folder), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                          capture_output=True)
    if done.returncode != 0:
        return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
    return sorted({name for name in done.stdout.decode("utf-8", "replace").split("\x00") if name})


def digests(folder: Path, doc: Mapping[str, Any] | None = None) -> dict[str, str]:
    """Each scenario's digest, by its id, for the setup file of a folder."""
    doc = tomllib.loads((folder / "poisson.toml").read_text(encoding="utf-8")) if doc is None else doc
    conversation = doc.get("conversation") if isinstance(doc.get("conversation"), dict) else None
    names: list[str] | None = None
    out: dict[str, str] = {}
    for table in doc.get("scenarios") or []:
        if not isinstance(table, dict) or not isinstance(table.get("id"), str):
            continue
        patterns = [one for one in table.get("files") or [] if isinstance(one, str)]
        files = []
        if patterns:
            names = listed(folder) if names is None else names
            for path in names:
                if scenario_files.is_scenario_file(patterns, path) and (folder / path).is_file():
                    files.append({"path": path, "sha256": hashlib.sha256((folder / path).read_bytes()).hexdigest()})
        out[table["id"]] = hashlib.sha256(canonical({
            "scenario": _plain(table), "conversation": None if conversation is None else _plain(conversation), "files": files,
        })).hexdigest()
    return out


def models(doc: Mapping[str, Any]) -> tuple[Any, Any, list[str]]:
    """The agent's model, the simulated customer's (or `None`) and the judges', sorted."""
    conversation = doc.get("conversation") if isinstance(doc.get("conversation"), dict) else None
    judges = sorted({str(rule["model"]) for rule in doc.get("rule") or []
                     if isinstance(rule, dict) and rule.get("when") == "metric" and rule.get("model")})
    return (doc.get("model") or {}).get("requested"), None if conversation is None else conversation.get("simuser_model"), judges


def standing(folder: Path) -> dict[str, str]:
    """What a measuring of the folder's setup holds of it: each scenario's digest and the models.
    A world lays its lines again when this has moved."""
    doc = tomllib.loads((folder / "poisson.toml").read_text(encoding="utf-8"))
    return {**digests(folder, doc), "": json.dumps(models(doc))}


def lines(folder: Path, *, at: datetime, commit: str | None = None, side: str = SIDE, scenarios: list[str] | None = None,
          agent_model: str | None = None, hashes: Mapping[str, str] | None = None, seed: int = 1,
          usage: Mapping[str, int] | None = None, local: bool = False, output_limit: Any = ..., input_held: Any = ...) -> list[dict[str, Any]]:
    """One finished conversation's line for each scenario of the setup (or of those named), as a
    job's gateway writes it: one agent call, on the setup's models, closed at `at`. `usage` is
    what the call reported (`USAGE` when not given; `FREE` measures the scenario at $0).
    `agent_model` and `local` are an arm's: another model, or one the local server answers.
    `output_limit` is the output limit the agent's call named, written on the call as the
    gateway writes it (`None` for a call that named none); not given, the call carries no such
    key, as a line written before the gateway kept it. `input_held` is the input the call was
    held at against its cap, written the same way; not given, the call carries no such key."""
    doc = tomllib.loads((folder / "poisson.toml").read_text(encoding="utf-8"))
    agent, user, judges = models(doc)
    agent = agent_model or agent
    held = digests(folder, doc)
    return [{"side": side, "scenario": scenario, "config_hash": (hashes or {}).get(scenario) or hashlib.sha256(scenario.encode()).hexdigest()[:16],
             "seed": seed, "calls": [{"namespace": "agent", "model": agent, "usage": dict(USAGE if usage is None else usage), **({"local": True} if local else {}),
                        **({} if output_limit is ... else {"output_limit": output_limit}),
                        **({} if input_held is ... else {"input_held": input_held})}],
             "agent_model": agent, "user_model": user, "judge_model": judges, "scenario_sha256": digest, "commit": commit,
             "at": at.strftime("%Y-%m-%dT%H:%M:%SZ")}
            for scenario, digest in held.items() if scenarios is None or scenario in scenarios]


def rows(laid: list[dict[str, Any]], outcome: str, run: str = RUN) -> list[dict[str, Any]]:
    """The stored rows of the laid lines' conversations: each ended with `outcome`."""
    return [{"run_id": run, "config_hash": line["config_hash"], "config": {"scenario": line["scenario"]}, "seed": line["seed"],
             "replicate_index": 0, "outcome": outcome, "t": 1.0, "horizon": 12.0, "confidence": None, "meta": {}, "error": None,
             "wall_time": 1.5, "backend_meta": {}, "case_id": None} for line in laid]


def success(folder: Path) -> str:
    doc = tomllib.loads((folder / "poisson.toml").read_text(encoding="utf-8"))
    held = (doc.get("outcomes") or {}).get("success")
    return held if isinstance(held, str) and held else "resolved"


def write(job_folder: Path, laid: list[dict[str, Any]]) -> None:
    job_folder.mkdir(parents=True, exist_ok=True)
    with (job_folder / "conversations.jsonl").open("a", encoding="utf-8") as out:
        for line in laid:
            out.write(json.dumps(line, ensure_ascii=False) + "\n")


def lay(*, home: Path, store: Path, folder: Path, job: str, at: datetime, hashes: Mapping[str, str] | None = None,
        usage: Mapping[str, int] | None = None, scenarios: list[str] | None = None, agent_model: str | None = None,
        local: bool = False, output_limit: Any = ..., input_held: Any = ...) -> bool:
    """Lay one finished conversation of each scenario (or of those named) in a job the home
    already holds: its lines in the job's folder, the rows of every line laid there as a run of
    their own in the store, and that run named by the job's record for the lines' side. `False`
    when the setup file cannot be read."""
    try:
        laid = lines(folder, at=at, hashes=hashes, usage=usage, scenarios=scenarios, agent_model=agent_model, local=local,
                     output_limit=output_limit, input_held=input_held)
        outcome = success(folder)
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError, AttributeError, TypeError):
        return False
    record = home / "jobs" / job / "job.json"
    if not laid or not record.is_file():
        return False
    held = json.loads(record.read_text(encoding="utf-8"))
    if not any(one.get("prove_run") == RUN for one in held.get("runs", [])):
        held["runs"] = [*held.get("runs", []), dict(ENTRY, name=f"{job}-{SIDE}")]
        record.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
    write(home / "jobs" / job, laid)
    every = [json.loads(line) for line in (home / "jobs" / job / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    mine = list({(line["config_hash"], line["seed"]): line for line in every if line.get("side") == SIDE}.values())
    run = store / RUN
    run.mkdir(parents=True, exist_ok=True)
    stamp = at.strftime("%Y-%m-%dT%H:%M:%SZ")
    (run / "manifest.json").write_text(json.dumps({"run_id": RUN, "run_name": f"{job}-{SIDE}", "created_at": stamp}), encoding="utf-8")
    (run / "rows.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows(mine, outcome)), encoding="utf-8")
    return True


def file_job(*, home: Path, store: Path, folder: Path, install: str, system: str, name: str, at: datetime,
             hashes: Mapping[str, str] | None = None, plan: bool = True, usage: Mapping[str, int] | None = None,
             laid: bool = True) -> bool:
    """File a finished smoke job of this name in a home that holds none for the system, with one
    finished conversation of each scenario laid in it (`lay`). The server reads it when it next
    starts. `plan=False` files the job with no plan of its own, for a home whose plans a test
    counts. `laid=False` files the job with nothing laid in it yet: `lay` adds to it while the
    server runs. `False` when the setup file cannot be read."""
    stamp = at.strftime("%Y-%m-%dT%H:%M:%SZ")
    record = {"tenant": "local", "install": install, "by": {"id": "local", "name": None}, "created_at": stamp}
    held = {"schema": "poisson.api.plan/1", "id": "pln_" + hashlib.sha256(name.encode()).hexdigest()[:20], "name": name, **record,
            "system": system, "kind": "smoke", "arm": None, "from_node": None, "scenarios": None, "where": "this_machine",
            "does": None, "calls": None, "episodes": None, "estimate_usd": None, "estimate_source": None, "cap_usd": "5.00",
            "covers": None, "leaves_out": None, "sweep": None, "keys": None, "ready": True, "not_ready": None,
            "approve_with": {"command": f"poisson approve {name}", "url": None}, "expires_at": stamp, "made_by": None,
            "replaced_by": None, "job": name, "ran": None, "made_by_name": None, "setup_behind": None, "same_conversations": None}
    job = {"schema": "poisson.api.job/1", "id": "job_" + hashlib.sha256(name.encode()).hexdigest()[:20], "name": name, **record,
           "system": system, "kind": "smoke", "status": "done", "started": None, "started_at": stamp, "ended_at": stamp,
           "progress": {"episodes_done": 0, "episodes_total": 0, "spent_usd": None, "cap_usd": "5.00", "failed_not_agent": 0, "eta_s": None},
           "result": None, "stop_reason": None, "queued_behind": None, "where": "this_machine"}
    if plan:
        (home / "plans").mkdir(parents=True, exist_ok=True)
        (home / "plans" / f"{name}.json").write_text(json.dumps(
            {"schema": "poisson.lab.plan/1", "plan": held, "idempotency_key": None, "body_sha256": None}, indent=2) + "\n", encoding="utf-8")
    (home / "jobs" / name).mkdir(parents=True, exist_ok=True)
    (home / "jobs" / name / "job.json").write_text(json.dumps(
        {"schema": "poisson.lab.job/1", "job": job, "plan": name if plan else None, "runs": [dict(ENTRY, name=f"{name}-{SIDE}")],
         "comparison": None}, indent=2) + "\n", encoding="utf-8")
    return lay(home=home, store=store, folder=folder, job=name, at=at, hashes=hashes, usage=usage) if laid else True
