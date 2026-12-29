"""A Break hunt's runs: where they are, which run is a hunt's, and what Break says of each row.

A hunt is a folder in Break's output folder, which is `[output] folder` of `break.toml` in the
system's folder, or `break-runs`. The hunt's own file is `hunt.json`, and its Prove store is the
folder `store` beside it. A run is a hunt's by Break's own mark on the run's manifest, and never by
how its rows look.

Break is asked, and nothing is worked out here that Break can say: a row's facts are the record
Break keeps on the row, read by Break's own reader, and its share of the hunt's mix is what Break's
own function answers for it.

Imports the standard library only. Break is imported when a row is read, never here.
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: Break's word on the manifest of a run it made.
BACKEND = "poisson-break"
SETTINGS, DEFAULT_OUTPUT, HUNT_FILE = "break.toml", "break-runs", "hunt.json"
#: The runs that hold a hunt's findings to being fixed. Break throws them away at the next such
#: call, and says in their own `hunt.json` that they are these.
FIXED = "fixed"

# The words of Break's that a record may hold. A word on none of these lists is not written.
STAGES = ("control", "search", "shrink", "confirm", "reference", "recheck", "rate")
SURFACES = ("tool", "input", "user", "model")
STRATEGIES = ("screen", "random", "adaptive", "base")
SIGNALS = ("gave_up", "retry_storm", "over_budget")
OUTCOMES = ("ok", "failed")
ANSWERS = ("in_mix", "not_in_mix", "no_mix")
MIX_KINDS = ("declared", "default")
PROBABILITY_KINDS = ("each_draw", "first_draw_no_repeats", "fixed_order", "adaptive_step", "strategy_own", "not_drawn")
#: What stands for a word a team chose for a fault, a strategy or a verdict of its own.
OWN, OWN_VERDICT = "own", "own:"
#: The longest position of a change that is written. A longer one is left out whole.
CALL_LIMIT = 128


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
        return _listed(self.manifest["environment"].get("stage"), STAGES)

    def name(self, system: str) -> str:
        return f"{system}-hunt-{self.own[:12]}"


def _listed(word: Any, words: tuple[str, ...]) -> str | None:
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


def runs_of(hunt: Path) -> tuple[list[Found], list[str]]:
    """The runs of a hunt's store that have Break's mark, and Prove's ids of those whose manifest
    cannot be read. A folder with no manifest and no row is no run: it is what is left where a
    command was ended as it made one, and Break clears it away."""
    found, unread = [], []
    try:
        folders = sorted(path for path in (hunt / "store").iterdir() if path.is_dir() and not path.name.startswith("."))
    except OSError:
        return [], []
    for folder in folders:
        manifest = _document(folder / "manifest.json")
        if manifest is not None:
            found += [Found(hunt, folder.name, manifest)] if _marked(manifest) else []
        elif (folder / "manifest.json").exists() or any((folder / "episodes").glob("*")):
            unread.append(folder.name)
    return found, unread


def of_system(folder: Path) -> Iterable[Found]:
    """Every run of every hunt in a system's output folder."""
    return (found for hunt in hunts(folder) for found in runs_of(hunt)[0])


# --- the hunt's own file --------------------------------------------------------------------------


def _varies(held: Any) -> bool:
    vary = held.get("vary") if isinstance(held, dict) else None
    return isinstance(vary, dict) and bool(vary.get("env"))


def mix_of(hunt: Path) -> dict[str, Any] | None:
    """The mix a hunt draws from, by its id and Break's word for its kind, or `None` for a hunt with
    none. Refuses, with `NoRecord`, a hunt whose file cannot be read, one that varied a setting, as
    it was begun or when it was opened again, and the runs that Break throws away."""
    from poisson_break.distribution import distribution_of

    held = _document(hunt / HUNT_FILE)
    if held is None:
        raise NoRecord("hunt_damaged")
    if held.get("kind") == FIXED:
        raise NoRecord(None)
    later = held.get("later_settings")
    ran_under = [held, *(one for one in (later if isinstance(later, list) else ()) if isinstance(one, dict))]
    if any(_varies(one.get("settings")) for one in ran_under):
        raise NoRecord("hunt_setting")
    try:
        mix = distribution_of(hunt)
    except (OSError, ValueError, RuntimeError):
        raise NoRecord("hunt_damaged") from None
    if mix is None or not isinstance(mix.get("id"), str):
        return None
    return {"id": mix["id"], "kind": _listed(mix.get("kind"), MIX_KINDS)}


# --- what Break says of a row ---------------------------------------------------------------------


def one_each(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A run's rows, each cell of it there once."""
    if len({(row.get("config_hash"), row.get("replicate_index")) for row in rows}) != len(rows):
        raise NoRecord("hunt_damaged")
    return rows


def record_of(row: dict[str, Any]) -> Any:
    """Break's record on a row, read by Break's own reader, or `None` for a row it does not take."""
    from poisson_break.records import META_KEY, RunRecord

    meta = row.get("meta")
    try:
        return RunRecord.from_dict(meta[META_KEY])  # type: ignore[index]
    except Exception:  # noqa: BLE001 - whatever stops Break's reader, it does not take the row
        return None


def version_of(records: list[Any]) -> tuple[str | None, str | None]:
    """The digest of the agent version every row of a run has, or the word for why there is none."""
    held = {getattr(record, "agent_version", None) for record in records}
    if not held or None in held:
        return None, "not_recorded"
    return (held.pop(), None) if len(held) == 1 else (None, "version_changed")


def target_of(records: list[Any]) -> str | None:
    """The function Break called for every row of a run, or `None` where the rows do not agree."""
    held = {getattr(record, "target", None) for record in records}
    return held.pop() if len(held) == 1 else None


def reader(hunt: Path) -> Callable[[Any], dict[str, Any] | None]:
    """What reads a row's facts from Break's record of it, each name still as Break has it. It gives
    `None` for a row Break's reader did not take, and for one that names a tool with nothing: a row
    with a nameless tool cannot be read by whoever the record is for.

    A condition with a word of the team's own, or with a position too long to write, is not written
    whole. It has no name, since the name holds the word, and no share of the mix, since two such
    conditions would look like one with two shares."""
    from poisson_break.changes import CATALOG
    from poisson_break.distribution import base_probability

    catalogue = {(line.surface, line.name) for line in CATALOG}

    def facts(record: Any) -> dict[str, Any] | None:
        if record is None:
            return None
        named = [*(change.tool for change in record.condition.changes if change.tool is not None), *(call.tool for call in record.calls)]
        if not all(name.strip() for name in named):
            return None
        whole, changes = True, []
        for change in record.condition.changes:
            surface, fault, call = _listed(change.surface, SURFACES), change.fault, change.call
            if surface is None or (surface, fault) not in catalogue:
                fault, whole = OWN, False
            if call is not None and len(call) > CALL_LIMIT:
                call, whole = None, False
            changes.append({"surface": surface, "tool": None if surface is None else change.tool, "fault": fault, "call": call,
                            "applied": change.applied, "applied_call": change.applied_call})
        try:
            answer = base_probability(record, hunt)
        except Exception:  # noqa: BLE001 - whatever stops it, Break has no answer for this row
            answer = None
        kind, strategy = record.failure.kind, record.selection.strategy
        said = _listed(getattr(answer, "state", None), ANSWERS)
        return {
            "case": record.case,
            "condition": {"name": record.condition.name if whole else None, "changes": changes},
            "calls": [call.tool for call in record.calls],
            "failure": {"kind": OWN if kind is not None and kind.startswith(OWN_VERDICT) else kind,
                        "signals": {name: getattr(record.failure.signals, name) for name in SIGNALS}},
            "selection": {"strategy": strategy if strategy in STRATEGIES else OWN, "probability": record.selection.probability,
                          "probability_kind": _listed(getattr(answer, "probability_kind", None), PROBABILITY_KINDS)},
            "mix": None if said is None or not whole else {
                "answer": said, **{part: None if getattr(answer, part) is None else str(getattr(answer, part)) for part in ("weight", "total")}},
        }

    return facts
