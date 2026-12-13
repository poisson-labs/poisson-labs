"""The local loader's part for the open calls contract 1.2 adds: agent versions, tags and boards (O60 to O67).

`local_server.Backend` reaches a family through three names and nothing else:

    WRITTEN            {kind: [glob patterns relative to the backend's root]}, added to the backend's
                       `written` (LOADER.md; LT11). Narrow patterns only.
    file(backend)      files the family's records from the fixture's 1.2 additions
                       (`backend.manifest["added"]`, FIXTURE.md "Added at 1.2") as the server keeps them,
                       at the end of `Backend._load`.
    stand_in(backend)  puts the family's stand-ins in place (an engine of `poisson_labs.server.engines`
                       that is another module's), at the end of `Backend._stand_in`. It returns the
                       functions that undo it.

What is filed, from the fixture's `versions` block (`fixture_1_2/versions.json`), as the server
keeps it:

- **The agent versions** are no file of their own. Each exists because a run names it: the
  `runs[]` entry of the job that made the run carries `agent_version` (its digest and identity) and
  `not_versioned: null`. The fixture's two are named by the baseline's run and by the model swap's arm.
- **The tag** `v1` is a line of `<home>/tags/<system>.json`, `poisson.lab.tags/1`.
- **The board** is a finished `board` job with its plan: the plan holds the `board` block and the
  `sides`, the job's `runs[]` an entry for each side with `side`, and the job's folder Prove's
  `diff/1` for each pair as printed, `diff-<a>-<b>.json`. The fixture gives a board's sides as agent
  versions and no run of its own, so each side's entry is the entry of the run that names that agent
  version, as its own job holds it, with `side` beside it: what the server reads of that run is
  unchanged.

What is stood in: the lab's reading of a folder's identity, `poisson_labs.server.engines.identity`.
The fixture's identities are made up (`code` is no digest of the fixture's files), so no reading of
the folder could give them; the stand-in answers the identity the fixture says the folder stands at
(`here`).
"""

from __future__ import annotations

import hashlib
import importlib
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

ENGINES_MODULE = "poisson_labs.server.engines"
TAGS_SCHEMA = "poisson.lab.tags/1"
UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"

#: `tags`: one file a system, `<home>/tags/<system slug>.json`, and nothing else there.
WRITTEN: dict[str, list[str]] = {"tags": ["home/tags/*.json"]}


def _made_id(kind: str, at: datetime, seed: str) -> str:
    """An id for a record filed as if the backend had made it: time-ordered, and the same on every run
    of a test (as `local_server.made_id`)."""
    number = (int(at.timestamp() * 1000) << 80) | int.from_bytes(hashlib.sha256(seed.encode()).digest()[:10], "big")
    digits = ""
    for _ in range(26):
        digits = ALPHABET[number % 32] + digits
        number //= 32
    return f"{kind}_{digits}"


def _derived_id(install: str, kind: str, own: str) -> str:
    """An id read from another record's, as `local_server.derived_id`."""
    number = int.from_bytes(hashlib.sha256("\n".join((install, kind, own)).encode("utf-8")).digest()[:16], "big")
    digits = ""
    for _ in range(26):
        digits = ALPHABET[number % 32] + digits
        number //= 32
    return f"{kind}_{digits}"


def _when(text: str) -> datetime:
    return datetime.strptime(text, UTC_FORMAT).replace(tzinfo=timezone.utc)


def _block(backend: Any) -> dict | None:
    return (backend.manifest.get("added") or {}).get("versions")


def _entries(backend: Any) -> dict[str, tuple[Path, dict, dict]]:
    """Every filed run by its name: the job file that holds its `runs[]` entry, that file's document, and
    the entry."""
    found: dict[str, tuple[Path, dict, dict]] = {}
    for file in sorted((backend.home / "jobs").glob("*/job.json")):
        document = json.loads(file.read_text(encoding="utf-8"))
        for entry in document.get("runs") or []:
            found.setdefault(entry["name"], (file, document, entry))
    return found


def file(backend: Any) -> None:
    block = _block(backend)
    if not block:
        return
    versions = block["versions"]
    by = {"id": "local", "name": None}

    # The agent versions: each run that names one carries its identity.
    entries = _entries(backend)
    for version in versions:
        for name in version["runs"]:
            path, document, entry = entries[name]
            entry["agent_version"] = {"digest": version["digest"], "identity": version["identity"], "measured_with": None,
                                      "declared": {"version": None, "parent": None}}
            entry["not_versioned"] = None
            backend._write(path, document)

    # The tags file.
    tags = [{"id": _made_id("tag", _when(t["tagged_at"]), "tag/" + t["tag"]), "tag": t["tag"], "digest": versions[t["version"]]["digest"],
             "tagged_at": t["tagged_at"], "moved_at": None, "by": by, "install": backend.install} for t in block["tags"]]
    backend._write(backend.home / "tags" / f"{backend.system}.json", {"schema": TAGS_SCHEMA, "system": backend.system, "tags": tags})

    # The boards: a finished `board` job each, with its plan.
    entries = _entries(backend)
    for board in block["boards"]:
        name, at = board["name"], board["created_at"]
        when = _when(at)
        record = {"tenant": "local", "install": backend.install, "by": by, "created_at": at}
        sides = [{"side": n, **{k: v for k, v in entries[versions[index]["runs"][0]][2].items() if k != "side"}}
                 for n, index in enumerate(board["sides"], start=1)]
        pairs = [[gap["a"], gap["b"]] for gap in board["gaps"]]
        episodes = sum(run["episodes"] for run in backend.manifest["prove"]["runs"] if run["name"] in {s["name"] for s in sides})
        plan = {
            "schema": "poisson.api.plan/1", "id": _made_id("pln", when, "plan/" + name), "name": name, **record,
            "system": backend.system, "kind": "board", "arm": None, "from_node": None, "scenarios": board["scenarios"],
            "where": "this_machine", "does": None, "calls": None, "episodes": episodes, "estimate_usd": None,
            "estimate_source": None, "cap_usd": "5.00", "covers": None, "leaves_out": None, "sweep": None, "keys": None,
            "ready": True, "not_ready": None, "approve_with": {"command": f"poisson approve {name}", "url": None},
            "expires_at": (when + timedelta(hours=24)).strftime(UTC_FORMAT), "made_by": None, "replaced_by": None,
            "job": name, "ran": None, "made_by_name": None, "setup_behind": None, "same_conversations": None,
            "sides": [{"side": s["side"], "agent_version": None, "from": "commit", "commit": (s.get("commit") or {}).get("sha"),
                       "model": None, "sweep": None} for s in sides],
            "board": {"agent_versions": [versions[index]["digest"][:8] for index in board["sides"]], "against": None,
                      "comparisons": len(pairs), "pairs": pairs, "level": board["level"], "max_mde": board["max_mde"],
                      "scenarios": board["scenarios"], "question": board["question"], "replicates": board["replicates"]},
        }
        backend._write(backend.home / "plans" / f"{name}.json",
                       {"schema": "poisson.lab.plan/1", "plan": plan, "idempotency_key": None, "body_sha256": None})
        job = {
            "schema": "poisson.api.job/1", "id": _made_id("job", when, "job/" + name), "name": name, **record,
            "system": backend.system, "kind": "board", "status": "done", "started": None, "started_at": at, "ended_at": at,
            "progress": {"episodes_done": episodes, "episodes_total": episodes, "spent_usd": None, "cap_usd": "5.00",
                         "failed_not_agent": 0, "eta_s": None},
            "result": None, "stop_reason": None, "queued_behind": None, "where": "this_machine",
        }
        # The board's id is made from its job's (`_versions.board_id`).
        job["result"] = {"kind": "board", "id": _derived_id(backend.install, "brd", job["id"]), "name": name}
        folder = backend.home / "jobs" / name
        backend._write(folder / "job.json", {"schema": "poisson.lab.job/1", "job": job, "plan": name, "runs": sides, "comparison": None})
        (folder / "log.jsonl").write_text(json.dumps({"n": 1, "at": at, "line": "Filed from the fixture."}) + "\n", encoding="utf-8")
        for gap in board["gaps"]:
            shutil.copyfile(backend.fixture / gap["prove"], folder / f"diff-{gap['a']}-{gap['b']}.json")


def stand_in(backend: Any) -> list[Callable[[], None]]:
    """The lab's reading of a folder's identity, stood in: the identity the fixture says the
    system's folder stands at.
    Of any other folder the fixture says nothing, and the stand-in fails, as an engine that could not read
    it (the server then answers 503). `backend.identity_calls` records every ask."""
    engines = importlib.import_module(ENGINES_MODULE)
    block = _block(backend)
    here = block["versions"][block["here"]]["identity"] if block else None
    system = Path(backend.folder).resolve()
    backend.identity_calls = []

    def identity(folder: Any) -> Any:
        backend.identity_calls.append(str(folder))
        if here is not None and Path(str(folder)).resolve() == system:
            return json.loads(json.dumps(here))
        raise LookupError(f"the fixture gives no identity for {folder}")

    old = engines.identity
    engines.identity = identity
    return [lambda: setattr(engines, "identity", old)]
