"""A scenario's digest: what says a finished conversation still measures the scenario a plan
would run.

The digest of a scenario is the hex SHA-256 of the canonical JSON (keys sorted, separators `,`
and `:`, UTF-8 with non-ASCII written as itself, array order kept) of

    {"scenario": <its [[scenarios]] table>, "conversation": <the [conversation] table, or null>,
     "files": [{"path": <path>, "sha256": <hex>}, ...]}

The two tables are the setup file's own, as TOML parses them: a string, a whole number, a
float, a boolean, an array or a table is itself, and a date or a time is its ISO 8601 text.
`files` holds each file one of the scenario's `files` patterns matches, sorted by path, its
path written with `/` from the setup file's folder and its digest the hex SHA-256 of its bytes.
The files looked at are the source's own (`_sources.py`): the ones git lists for the folder or that
a commit holds, and every file of a folder that is in no checkout. A file that is not there is left
out, and so is a link that leads nowhere. With one that is there and cannot be read, and where git
cannot say which there are, a scenario that names files has no digest.

Nothing else of the setup is in a digest: not its cap, its hosts, its rules or its sweep, and
no code outside a scenario's own files.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Collection, Mapping
from pathlib import Path
from typing import Any

from . import _git as git
from . import _sources as sources


def canonical(value: Any) -> bytes:
    """A value's canonical JSON. A byte of a file's name that is no letter is in it as the surrogate
    Python reads it as, so these bytes are not always UTF-8."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8", "surrogatepass")


def plain(value: Any) -> Any:
    """A parsed TOML value as JSON holds it: a date or a time becomes its ISO 8601 text."""
    if isinstance(value, Mapping):
        return {str(key): plain(held) for key, held in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(one) for one in value]
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def tables(doc: Mapping[str, Any] | None) -> dict[str, Mapping[str, Any]]:
    """Each `[[scenarios]]` table of a parsed setup file, by its id, in the file's order."""
    held = (doc or {}).get("scenarios")
    return {table["id"]: table for table in (held if isinstance(held, list) else [])
            if isinstance(table, Mapping) and isinstance(table.get("id"), str)}


def digest(scenario: Mapping[str, Any] | None, conversation: Mapping[str, Any] | None, files: list[dict[str, str]]) -> str:
    """One scenario's digest, from its table, the conversation table and its files' digests."""
    return hashlib.sha256(canonical({"scenario": None if scenario is None else plain(scenario),
                                     "conversation": None if conversation is None else plain(conversation),
                                     "files": files})).hexdigest()


def of_folder(doc: Mapping[str, Any] | None, folder: Path) -> dict[str, str]:
    """Each scenario's digest for a setup whose scenario files are read from `folder`."""
    return of_files(doc, lambda: (sources.files_in(folder), ""))


def of_commit(doc: Mapping[str, Any] | None, folder: Path, commit: str) -> dict[str, str]:
    """Each scenario's digest for a setup whose scenario files are the ones a commit holds
    under `folder`."""
    def held() -> tuple[sources.Files, str]:
        top, place, inside = git.top(folder), git.place(folder), git.tree(folder, commit)
        if top is None or place is None or inside is None:
            raise sources.Unread(commit)
        return sources.stored(top, inside), place

    return of_files(doc, held)


def of_files(doc: Mapping[str, Any] | None, held: Callable[[], tuple[sources.Files, str]], *, only: Collection[str] | None = None) -> dict[str, str]:
    """Each scenario's digest, by its id: of the scenarios `only` names, all of them when not
    given. `held` gives the files and where the setup file's folder is among them, and is asked only
    when a scenario names some."""
    conversation = (doc or {}).get("conversation")
    wanted = {ident: table for ident, table in tables(doc).items() if only is None or ident in only}
    named = {ident: [one for one in given if isinstance(one, str)] if isinstance(given := table.get("files"), list) else []
             for ident, table in wanted.items()}
    found: dict[str, dict[str, str]] = {ident: {} for ident, patterns in named.items() if not patterns}
    hashed: dict[str, str | None] = {}
    out: dict[str, str] = {}
    try:
        if len(found) < len(named):
            files, place = held()
            found = {ident: files.matching(patterns, place) for ident, patterns in named.items()}
            files.fetch({name for paths in found.values() for name in paths.values()})
    except sources.Unread:
        found = {ident: {} for ident, patterns in named.items() if not patterns}
    for ident, paths in found.items():
        try:
            for name in paths.values():
                if name not in hashed:
                    data = files.data(files.listed[name].at)
                    hashed[name] = None if data is None else hashlib.sha256(data).hexdigest()
        except sources.Unread:
            continue
        out[ident] = digest(wanted[ident], conversation if isinstance(conversation, Mapping) else None,
                            [{"path": path, "sha256": said} for path, name in sorted(paths.items()) if (said := hashed[name]) is not None])
    return out
