"""What the import call's job (`POST /imports`) keeps of a result file, and how it is served.

A result file is `poisson.result_file/1`: what a pull request check on a team's own runner
wrote. Reading the zip is the GitHub check's engine, `engines.read_result`. What it gives is
kept here as it came, one folder for each result under `<home>/imports/<manifest sha256>/`, with
one file of the server's own beside it, `import.json`: the digest of the file that was opened,
when, its place in the order imports were made in, and the manifest's `pr` and `started_by`.

An imported comparison and its two runs are not this machine's. They are served by name, with
`started: null` and `imported` beside it, from the file's own documents and from nothing else:
the comparison's own read, its check, its "where" and its rows; a run's own read, its "where",
its rows, one row and a row's text. They are in no list of runs or comparisons, in no part's
`changes` on the system map, move no system's `state`, need no system of their name here, and
are never sent anywhere. The same file opened twice makes one record; the 10 newest are kept.

Which import is newer is the order they were made in. `at` is told to the second, so two imports
of one second would be the same age by it; each note also carries `sequence`, one more than the
highest any kept import has, and imports are ordered by the stamp and then by it. A note written
before there was a sequence has none and is read as the oldest of its second.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from . import _files as files
from . import _measured as measured
from . import _wire as wire

SCHEMA = "poisson.result_file/1"
IMPORT_SCHEMA = "poisson.lab.import/1"
IMPORT_NAME = "import.json"
MANIFEST_NAME = "manifest.json"
KEPT = 10
SIDES = ("before", "after")

NOT_A_RESULT = "This is not a result file this version of the lab can read."
NAMED_NOTHING = "The result file was read. It holds no comparison."


class Unreadable(Exception):
    """A result the server will not keep. `line` is the one fixed line the job's log ends with."""

    def __init__(self, line: str = NOT_A_RESULT) -> None:
        super().__init__(line)
        self.line = line


# --- keeping ----------------------------------------------------------------------------------------


def folder(home: Path) -> Path:
    return home / "imports"


def safe(path: Any) -> bool:
    """A file's path inside a result: relative, with no `..`, no empty part and nothing that
    climbs or hides. The engine checks this too; nothing in a file is trusted here either."""
    if not isinstance(path, str) or not path or "\\" in path or "\x00" in path or path.startswith("/"):
        return False
    parts = path.split("/")
    return all(part not in ("", ".", "..") for part in parts) and len(parts) <= 2


def keep(lab: Any, opened: str, records: Any) -> dict[str, Any] | None:
    """Keep each result `read_result` gave, and return the job's `result`: the comparison the
    file made, and one for each result where the file holds several. `None` when it holds none."""
    if not isinstance(records, (list, tuple)):
        raise Unreadable()
    if not records:
        return None             # the engine read the file and found no result in it
    try:
        with open(opened, "rb") as handle:
            digest = wire.sha256_hex(handle.read())
    except OSError as error:
        raise Unreadable() from error
    made: list[dict[str, Any]] = []
    for record in records:
        held = record.get("files") if isinstance(record, dict) else None
        if not isinstance(held, dict) or not isinstance(held.get(MANIFEST_NAME), (bytes, bytearray)):
            raise Unreadable()
        if not all(safe(path) and isinstance(data, (bytes, bytearray)) for path, data in held.items()) or IMPORT_NAME in held:
            raise Unreadable()
        raw = bytes(held[MANIFEST_NAME])
        try:
            manifest = wire.plain(wire.loads_exact(raw.decode("utf-8")))
        except (ValueError, UnicodeDecodeError, RecursionError) as error:
            raise Unreadable() from error
        if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
            raise Unreadable()
        where = folder(lab.home) / wire.sha256_hex(raw)
        if not (where / IMPORT_NAME).is_file():
            # The same file opened twice makes one record: what was kept the first time stands.
            where.mkdir(mode=0o700, parents=True, exist_ok=True)
            for path, data in held.items():
                target = where / path
                target.parent.mkdir(mode=0o700, exist_ok=True)
                files.write_atomic(target, bytes(data))
            pr = manifest.get("pr")
            started_by = manifest.get("started_by")
            files.write_json(where / IMPORT_NAME, {
                "schema": IMPORT_SCHEMA, "sha256": digest, "at": lab.stamp(), "sequence": _next_sequence(lab),
                "pr": pr if isinstance(pr, dict) else None, "started_by": started_by if isinstance(started_by, str) else None})
        found = _read(where)
        if found is not None and found.comparison is not None:
            made.append({"id": found.comparison.get("id"), "name": found.comparison.get("name")})
    _forget_older(lab)
    if not made:
        return None
    return {"kind": "comparison", "id": made[0]["id"], "name": made[0]["name"], "comparisons": made}


def _forget_older(lab: Any) -> None:
    """Keep the 10 newest imports. An older one is removed here, at the next import; its file is
    still the developer's to open again."""
    for old in every(lab)[KEPT:]:
        if old.where.parent == folder(lab.home) and old.where.is_dir():
            shutil.rmtree(old.where, ignore_errors=True)


# --- reading back -----------------------------------------------------------------------------------


class Imported:
    """One kept result: its folder, the server's own note of the import, the manifest, and the
    comparison and runs the file names."""

    def __init__(self, where: Path, meta: dict[str, Any], manifest: dict[str, Any]) -> None:
        self.where, self.meta, self.manifest = where, meta, manifest
        self.comparison = self.document("comparison.json")
        self.runs = {side: self.document(f"runs/{side}.json") for side in SIDES}

    def document(self, path: str) -> Any:
        """One JSON document of the file, as it was written, or `None`."""
        text = files.read_text(self.where / path)
        if text is None:
            return None
        try:
            held = wire.loads_exact(text)
        except ValueError:
            return None
        return held if isinstance(held, dict) else None

    def lines(self, path: str) -> list[dict[str, Any]]:
        """A file of one JSON object a line."""
        out = []
        for line in (files.read_text(self.where / path) or "").splitlines():
            try:
                held = wire.loads_exact(line)
            except ValueError:
                continue
            if isinstance(held, dict):
                out.append(held)
        return out

    @property
    def imported(self) -> dict[str, Any]:
        return {"sha256": self.meta.get("sha256"), "at": self.meta.get("at"), "pr": self.meta.get("pr"),
                "started_by": self.meta.get("started_by")}

    def stands_apart(self, document: dict[str, Any]) -> dict[str, Any]:
        """A record of the file as it is served here: nobody started it on this machine, and it
        says where it came from."""
        return {**document, "started": None, "imported": self.imported}


def _read(where: Path) -> Imported | None:
    try:
        meta, manifest = files.read_json(where / IMPORT_NAME), files.read_json(where / MANIFEST_NAME)
    except (OSError, ValueError):
        return None
    if not isinstance(meta, dict) or meta.get("schema") != IMPORT_SCHEMA or not isinstance(manifest, dict):
        return None
    return Imported(where, wire.plain(meta), wire.plain(manifest))


def _sequence(one: Imported) -> int:
    held = one.meta.get("sequence")
    return held if isinstance(held, int) and not isinstance(held, bool) and held > 0 else 0


def _next_sequence(lab: Any) -> int:
    return max((_sequence(one) for one in every(lab)), default=0) + 1


def every(lab: Any) -> list[Imported]:
    """Every kept result, the newest first: by the second it was noted in, then by the order it
    was made in, then, for notes with neither to tell them apart, by its folder's name."""
    try:
        names = sorted(os.listdir(folder(lab.home)))
    except OSError:
        return []
    found = [_read(folder(lab.home) / name) for name in names if not name.startswith(".")]
    return sorted((one for one in found if one is not None),
                  key=lambda one: (str(one.meta.get("at") or ""), _sequence(one), one.where.name), reverse=True)


def _named(document: Any, key: str) -> bool:
    return isinstance(document, dict) and key in (document.get("name"), document.get("id")) and bool(key)


def comparison(lab: Any, key: str) -> Imported | None:
    """The kept result whose comparison has this name or id."""
    return next((one for one in every(lab) if _named(one.comparison, key)), None)


def run(lab: Any, key: str) -> tuple[Imported, str] | None:
    """The kept result one of whose two runs has this name or id, and which side it is."""
    for one in every(lab):
        for side in SIDES:
            if _named(one.runs[side], key):
                return one, side
    return None


# --- the answers ------------------------------------------------------------------------------------


def _measured(run: Any) -> Any:
    """A file's run record with every key that says what the run measured. A check's file never
    holds `repos`, and an earlier version's holds none of them: a key that is missing is not
    known, `null`, and nothing is read off this machine in its place."""
    return {**run, **{key: None for key in measured.KEYS if key not in run}} if isinstance(run, dict) else run


def comparison_record(held: Imported) -> dict[str, Any]:
    assert held.comparison is not None
    record = held.stands_apart(held.comparison)
    if isinstance(record.get("runs"), dict):
        record["runs"] = {side: _measured(run) for side, run in record["runs"].items()}
    return record


def run_record(held: Imported, side: str) -> dict[str, Any]:
    document = held.runs[side]
    assert document is not None
    return held.stands_apart(_measured(document))


def check(held: Imported) -> dict[str, Any]:
    found = held.document("check.json")
    return found if found is not None else {"schema": "poisson.api.check/1", "check": None, "fail_on": None}


def where_pair(held: Imported) -> dict[str, Any]:
    found = held.document("where.json")
    if found is not None:
        return found
    none = {"captured": False, "setting": None, "where": None, "steps": None}
    return {"schema": "poisson.api.where/1", "before": dict(none), "after": dict(none), "compare": None, "ran": None}


def where_side(held: Imported, side: str) -> dict[str, Any]:
    found = where_pair(held).get(side)
    one = found if isinstance(found, dict) else {"captured": False, "setting": None, "where": None, "steps": None}
    return {"schema": "poisson.api.where/1", **one, "ran": None}


def rows(held: Imported, side: str) -> list[dict[str, Any]]:
    return held.lines(f"rows/{side}.jsonl")


def pairs(held: Imported) -> list[dict[str, Any]]:
    return held.lines("pairs.jsonl")


def row(held: Imported, side: str, key: str) -> dict[str, Any]:
    """One row: the file's own document for it where the file holds its spans, else its facts."""
    facts = next((one for one in rows(held, side) if one.get("id") == key), None)
    if facts is None or not safe(f"spans/{key}.json"):
        raise wire.Refuse("not_found")
    spans = held.document(f"spans/{key}.json")
    if spans is not None:
        return spans
    return {"schema": "poisson.api.row/1", **facts, "steps": None, "spans": None, "pair": None}


def content(held: Imported, side: str, key: str) -> dict[str, Any]:
    """A row's text, where the file holds it. A file made with no text answers 404 `not_found`,
    `content_not_in_file`."""
    if not any(one.get("id") == key for one in rows(held, side)) or not safe(f"content/{key}.json"):
        raise wire.Refuse("not_found")
    found = held.document(f"content/{key}.json") if held.manifest.get("text") is True else None
    if found is None:
        raise wire.Refuse("not_found", "content_not_in_file")
    return found
