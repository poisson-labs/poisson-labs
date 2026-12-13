"""`demo.json`: the manifest the demo wheel ships, written by the job from what the job left, and
checked by reading it back against those documents.

Every key is written here and none is typed by hand: the system and the models from the base
tree's setup file, the source, the change and the design from the plan, the sides from
`tapes.json` after sealing, the costs from the tapes' own exchanges. It holds no result: no
verdict word, no count of outcomes, no rate, no limit, no figure of a comparison, no salt, no
path, no machine's name. The design is the plan's, byte for byte.
"""

from __future__ import annotations

import hashlib
import importlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

SCHEMA = "poisson.demo/1"
NAME = "demo.json"
PACKAGES_SCHEMA = "poisson.lab.demo_packages/1"
PACKAGES_NAME = "packages.json"
CHANGE_FOLDER = "change"
LABEL_NAME = "LABEL"
SIDES = ("base", "change")
KEYS = ("schema", "system", "source", "scenarios", "replicates", "sides", "change", "smoke", "recorded", "design",
        "cost_when_recorded_usd")


def _tape() -> Any:
    return importlib.import_module("poisson_labs.tape")


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def patch_name(file: str) -> str:
    """The name the patch is kept under in `change/`: the changed file's stem."""
    return f"{Path(file).stem}.patch"


def money(amount: Decimal) -> str:
    return str(_tape().money(amount))


def side_cost(folder: Path, side: str) -> Decimal:
    """What one side cost when it was recorded: the sum of its tapes' exchanges' `cost_usd`.
    It is read from the tapes, never from the gateway's tally."""
    tape = _tape()
    total = Decimal(0)
    for path in tape.tapes_in(folder / "tapes" / side):
        _, exchanges = tape.read_tape(path)
        for exchange in exchanges:
            if exchange.get("cost_usd") is not None:
                total += Decimal(str(exchange["cost_usd"]))
    return total


def write_change(folder: Path, file: str, patch: str, label: str) -> None:
    """`change/`: the plan's patch, byte for byte, and its label."""
    from poisson_labs.server import _files as files

    home = folder / CHANGE_FOLDER
    home.mkdir(mode=0o700, exist_ok=True)
    files.write_atomic(home / patch_name(file), patch.encode("utf-8"))
    files.write_atomic(home / LABEL_NAME, (label + "\n").encode("utf-8"))


def build(folder: Path, *, block: dict[str, Any], system: Any, models: dict[str, Any], prove_version: str, by: str) -> dict[str, Any]:
    """`demo.json` as a document, from the plan's block and the job's own files."""
    listed = _read_json(folder / "tapes.json")["tapes"]
    sides: dict[str, Any] = {}
    for side in SIDES:
        tapes = sorted(({"file": entry["file"], "sha256": entry["sha256"]} for entry in listed if entry.get("side") == side),
                       key=lambda entry: entry["file"])
        tree = {"commit": block["commit"]} if side == "base" else {"commit": block["commit"], "patch_sha256": block["patch_sha256"]}
        sides[side] = {"tree": tree, "count": len(tapes), "tapes": tapes}
    recorded_at = _read_json(folder / "tapes" / "change" / "manifest.json")["created_at"]
    return {
        "schema": SCHEMA,
        "system": system,
        "source": {"repo": block["source_repo"], "commit": block["commit"]},
        "scenarios": list(block["scenarios"]),
        "replicates": block["replicates"],
        "sides": sides,
        "change": {"label": block["label"], "file": block["file"], "patch_sha256": block["patch_sha256"]},
        "smoke": dict(block["smoke"]),
        "recorded": {"at": recorded_at, "by": by, "prove_version": prove_version,
                     "models": {"agent": models["agent"], "user": models["user"]}},
        "design": block["design"],
        "cost_when_recorded_usd": {side: money(side_cost(folder, side)) for side in SIDES},
    }


def check_demo(folder: Path, *, design_sha256: str | None = None) -> list[str]:
    """Read a job's `demo.json` back against the documents beside it, and give what
    does not hold, each as one plain line; an empty list when everything does.

    Held: the eleven keys; the system and the commit against each side manifest; the scenarios
    against `tapes.json`, each with a tape on each side and no more than `replicates`; each
    side's count against its tapes; each tape's bytes hashed again; the
    patch in `change/` against the change's digest; a base tape for the smoke conversation; the
    models against each side manifest, with no model swapped; the design's digest; the costs
    against the tapes."""
    from . import _plan as plans

    tape = _tape()
    wrong: list[str] = []
    try:
        doc = _read_json(folder / NAME)
    except (OSError, ValueError):
        return ["demo.json cannot be read"]
    if not isinstance(doc, dict) or tuple(doc) != KEYS:
        return ["demo.json does not hold its eleven keys"]
    try:
        listed = _read_json(folder / "tapes.json")["tapes"]
        manifests = {side: _read_json(folder / "tapes" / side / "manifest.json") for side in SIDES}
    except (OSError, ValueError, KeyError, TypeError):
        return ["the job's tapes.json or a side's manifest cannot be read"]
    if doc["schema"] != SCHEMA:
        wrong.append("schema")
    salts = {manifests[side].get("run_salt") for side in SIDES}
    if len(salts) != 1 or None in salts:
        wrong.append("the two sides are not on one salt")
    for side in SIDES:
        held, manifest = doc["sides"].get(side) or {}, manifests[side]
        if manifest.get("fork_repo") != doc["system"]:
            wrong.append(f"{side}: the side manifest's system is not demo.json's")
        if manifest.get("fork_commit") != doc["source"]["commit"] or (held.get("tree") or {}).get("commit") != doc["source"]["commit"]:
            wrong.append(f"{side}: the side manifest's commit is not demo.json's")
        if manifest.get("model") != doc["recorded"]["models"]["agent"] or manifest.get("user_model") != doc["recorded"]["models"]["user"]:
            wrong.append(f"{side}: the side manifest's models are not demo.json's")
        if manifest.get("model_map") != {}:
            wrong.append(f"{side}: a model was swapped")
        on_disk = sorted((path.name, _sha(path)) for path in tape.tapes_in(folder / "tapes" / side))
        if sorted((entry["file"], entry["sha256"]) for entry in held.get("tapes") or []) != on_disk:
            wrong.append(f"{side}: a tape named does not match its bytes hashed again")
        if sorted((entry["file"], entry["sha256"]) for entry in listed if entry.get("side") == side) != on_disk:
            wrong.append(f"{side}: tapes.json does not list the tapes as they are")
        if sorted((entry["file"], entry["sha256"]) for entry in manifest.get("tapes") or []) != on_disk:
            wrong.append(f"{side}: the side manifest does not list the tapes as they are")
        if held.get("count") != len(on_disk):
            wrong.append(f"{side}: the count of tapes")
        counted: dict[str, int] = {}
        for entry in listed:
            if entry.get("side") == side:
                counted[entry.get("scenario")] = counted.get(entry.get("scenario"), 0) + 1
        # A conversation left out of a side has no tape, so a scenario may hold fewer tapes than
        # replicates: never more, and never none.
        if set(counted) != set(doc["scenarios"]) or not all(1 <= n <= doc["replicates"] for n in counted.values()):
            wrong.append(f"{side}: a scenario has no tape, or more tapes than replicates")
        if Decimal(str(doc["cost_when_recorded_usd"].get(side))) != side_cost(folder, side):
            wrong.append(f"{side}: the cost is not the sum of the tapes'")
    patch = folder / CHANGE_FOLDER / patch_name(str(doc["change"]["file"]))
    try:
        if _sha(patch) != doc["change"]["patch_sha256"] or doc["sides"]["change"]["tree"].get("patch_sha256") != doc["change"]["patch_sha256"]:
            wrong.append("the patch in change/ is not the change's")
    except OSError:
        wrong.append("change/ holds no patch")
    smoke = doc["smoke"]
    # The smoke conversation is replicate 0, or a later one when replicate 0 was left out.
    at = smoke.get("replicate")
    if not isinstance(at, int) or isinstance(at, bool) or not 0 <= at < doc["replicates"] or not any(entry.get("side") == "base" and entry.get("scenario") == smoke.get("scenario") for entry in listed):
        wrong.append("no base tape is named for the smoke conversation")
    if design_sha256 is not None and plans.design_digest(doc["design"]) != design_sha256:
        wrong.append("the design is not the plan's")
    return wrong


def write_demo(folder: Path, *, block: dict[str, Any], system: Any, models: dict[str, Any], prove_version: str, by: str) -> str | None:
    """Write the job's `demo.json`, read it back, and give its SHA-256. A manifest that does
    not read back the same as the job's other documents is removed again, and `None` given: a
    `demo.json` that disagrees with its own tapes is never left behind."""
    from poisson_labs.server import _files as files
    from poisson_labs.server import _wire as wire

    path = folder / NAME
    try:
        doc = build(folder, block=block, system=system, models=models, prove_version=prove_version, by=by)
        files.write_atomic(path, wire.pretty(doc).encode("utf-8"))
        wrong = check_demo(folder, design_sha256=block.get("design_sha256"))
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
        wrong = ["demo.json could not be written from the job's documents"]
    if wrong:
        path.unlink(missing_ok=True)
        return None
    return _sha(path)
