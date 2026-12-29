"""A Break hunt's runs: where they are, which run is a hunt's, and which hunts give no record.

A hunt is a folder in Break's output folder, which is `[output] folder` of `break.toml` in the
system's folder, or `break-runs`. The hunt's own file is `hunt.json`, and its Prove store is the
folder `store` beside it. A run is a hunt's by Break's own mark on the run's manifest, and never by
how its rows look.

What Break says of a row is asked of Break in `server/_hunt_rows.py`. Nothing here needs Break.

Imports the standard library only.
"""

from __future__ import annotations

import hashlib
import json
import os
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: Break's word on the manifest of a run it made.
BACKEND = "poisson-break"
SETTINGS, DEFAULT_OUTPUT, HUNT_FILE = "break.toml", "break-runs", "hunt.json"
#: The runs that hold a hunt's findings to being fixed. Break throws them away at the next such
#: call, and says in their own `hunt.json` that they are these.
FIXED = "fixed"

#: Break's stages, in the order it runs them.
STAGES = ("control", "search", "shrink", "confirm", "reference", "recheck", "rate")
#: A row's two outcomes, which are Break's verdict.
OUTCOMES = ("ok", "failed")


class NoRecord(Exception):
    """No record is made of this hunt's runs. `reason` is the word it is refused with, or `None`
    for runs that are no record's to have."""

    def __init__(self, reason: str | None) -> None:
        super().__init__(reason)
        self.reason = reason


# --- where a hunt is ------------------------------------------------------------------------------


def settings(folder: Path) -> dict[str, Any]:
    """Break's settings file of a system's folder, or an empty table where it cannot be read:
    Break says what is wrong with its own file."""
    try:
        return tomllib.loads((folder / SETTINGS).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}


def output_name(folder: Path) -> str:
    """Break's output folder, as its settings write it."""
    output = settings(folder).get("output")
    named = output.get("folder") if isinstance(output, dict) else None
    return named if isinstance(named, str) and named else DEFAULT_OUTPUT


def hunts(folder: Path) -> list[Path]:
    """Each hunt's folder in a system's output folder, by name."""
    try:
        inside = sorted((folder / output_name(folder)).iterdir())
        return [path for path in inside if (path / HUNT_FILE).exists() or (path / "store").is_dir()]
    except (OSError, ValueError):
        return []


def hunt_named(folder: Path, name: str) -> Path | None:
    """The hunt of this name. A name is looked for among the hunts there are and never joined to a
    path, so one that would lead elsewhere names nothing."""
    return next((hunt for hunt in hunts(folder) if hunt.name == name), None)


# --- a hunt's run ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Found:
    """One run of a hunt, by what its files say."""

    hunt: Path
    prove_id: str
    manifest: dict[str, Any]

    @property
    def store(self) -> Path:
        return self.hunt / "store"

    @property
    def own(self) -> str:
        """What the run is known by: the SHA-256 of Prove's id for it, a line break, and the time
        its manifest was made, as the manifest writes it. Two hunts of one name share Prove's ids."""
        return hashlib.sha256(f"{self.prove_id}\n{self.manifest.get('created_at')}".encode()).hexdigest()

    @property
    def stage(self) -> str | None:
        return listed(self.manifest["environment"].get("stage"), STAGES)

    def name(self, system: str) -> str:
        return f"{system}-hunt-{self.own[:12]}"


def listed(word: Any, words: tuple[str, ...]) -> str | None:
    return word if isinstance(word, str) and word in words else None


def _document(path: Path) -> dict[str, Any] | None:
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return held if isinstance(held, dict) else None


def _marked(manifest: dict[str, Any] | None) -> bool:
    environment = manifest.get("environment") if manifest is not None and manifest.get("backend") == BACKEND else None
    return isinstance(environment, dict) and isinstance(environment.get("hunt"), str) and bool(environment["hunt"])


def in_store(store: Path, prove_id: str) -> Found | None:
    """A run of a store, when it has Break's mark. Its hunt's folder is the one the store lies in."""
    manifest = _document(store / prove_id / "manifest.json")
    return Found(store.parent, prove_id, manifest) if manifest is not None and _marked(manifest) else None


def _inside(folder: Path) -> list[str]:
    """The names in a folder, and none where nothing is. Raises `OSError` for what is there and is no
    folder that can be read: a file, a folder closed to us, a link that leads nowhere."""
    try:
        return sorted(os.listdir(folder))
    except FileNotFoundError:
        if folder.is_symlink():
            raise
        return []


def _is_a_run(folder: Path) -> bool:
    """Whether a folder of a store with no manifest to read is a run. One that can be read, with no
    manifest and no row, is none: it is what is left where a command was ended as it made one, and
    Break clears it away."""
    try:
        return "manifest.json" in _inside(folder) or bool(_inside(folder / "episodes"))
    except NotADirectoryError:
        return folder.is_dir()         # a file that lies in the store is no run's folder
    except OSError:
        return True


def runs_of(hunt: Path) -> tuple[list[Found], list[str]]:
    """The runs of a hunt's store that have Break's mark, and Prove's ids of those whose manifest
    cannot be read; the hunt's own name in their place where its store cannot be. A hunt with no
    store has no run yet."""
    found, unread = [], []
    try:
        folders = [hunt / "store" / name for name in _inside(hunt / "store") if not name.startswith(".")]
    except OSError:
        return [], [hunt.name]
    for folder in folders:
        manifest = _document(folder / "manifest.json")
        if manifest is not None:
            found += [Found(hunt, folder.name, manifest)] if _marked(manifest) else []
        elif _is_a_run(folder):
            unread.append(folder.name)
    return found, unread


def of_system(folder: Path, name: str | None = None) -> Iterable[Found]:
    """Every run of every hunt in a system's output folder, or of the hunt of this name alone."""
    return (found for hunt in hunts(folder) if name in (None, hunt.name) for found in runs_of(hunt)[0])


# --- the hunt's own file --------------------------------------------------------------------------


def _varies(held: Any) -> bool:
    vary = held.get("vary") if isinstance(held, dict) else None
    return isinstance(vary, dict) and bool(vary.get("env"))


def check(hunt: Path) -> None:
    """Refuses, with `NoRecord`, a hunt whose file cannot be read, one that varied a setting, as it
    was begun or when it was opened again, and the runs that Break throws away."""
    held = _document(hunt / HUNT_FILE)
    if held is None:
        raise NoRecord("hunt_damaged")
    if held.get("kind") == FIXED:
        raise NoRecord(None)
    later = held.get("later_settings")
    ran_under = [held, *(one for one in (later if isinstance(later, list) else ()) if isinstance(one, dict))]
    if any(_varies(one.get("settings")) for one in ran_under):
        raise NoRecord("hunt_setting")


# --- a run's rows ---------------------------------------------------------------------------------


def check_rows(run: Path) -> None:
    """Refuses, with `NoRecord`, a run whose rows cannot be looked for: Prove's reader gives such a
    run as one with no row. A run with no folder for them has none yet."""
    try:
        _inside(run / "episodes")
    except OSError:
        raise NoRecord("hunt_damaged") from None


def one_each(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A run's rows, each cell of it there once."""
    if len({(row.get("config_hash"), row.get("replicate_index")) for row in rows}) != len(rows):
        raise NoRecord("hunt_damaged")
    return rows


def version_of(records: list[dict[str, Any] | None]) -> tuple[str | None, str | None]:
    """The digest of the agent version every row of a run has, or the word for why there is none.
    `records` is Break's record of each row, `None` for a row Break does not take."""
    held = {None if record is None else record["agent_version"] for record in records}
    if not held or None in held:
        return None, "not_recorded"
    return (held.pop(), None) if len(held) == 1 else (None, "version_changed")


def target_of(records: list[dict[str, Any] | None]) -> str | None:
    """The function Break called for every row of a run, or `None` where the rows do not agree."""
    held = {None if record is None else record["target"] for record in records}
    return held.pop() if len(held) == 1 else None
