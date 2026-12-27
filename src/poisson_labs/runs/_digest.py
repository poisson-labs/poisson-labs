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
The files looked at are the ones git lists for the folder: tracked, and untracked but not
ignored, and those of a repository inside it by the same rule. A file git ignores is never among
them. A folder git does not list (an exported
commit, a folder that is no checkout) is read as it stands on disk. One that is not on the disk
is left out; with one that is there and cannot be read, its scenario has no digest.

Nothing else of the setup is in a digest: not its cap, its hosts, its rules or its sweep, and
no code outside a scenario's own files.
"""

from __future__ import annotations

import hashlib
import json
import os
import tarfile
from collections.abc import Callable, Collection, Mapping
from pathlib import Path
from typing import Any

from poisson_labs import _disk as disk
from poisson_labs import scenario_files

from . import _git as git
from . import _sources as sources

#: The bytes of one listed file, by its path from the setup file's folder, or `None` when it is
#: not there. `OSError` says that it is there and cannot be read.
Reader = Callable[[str], "bytes | None"]


def canonical(value: Any) -> bytes:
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


def _walked(folder: Path) -> dict[str, str]:
    """The files of a folder as they stand, by their path from it."""
    out: dict[str, str] = {}
    for top, _, held in os.walk(folder):
        out.update({os.path.relpath(os.path.join(top, one), folder).replace(os.sep, "/"): os.path.join(top, one) for one in held})
    return out


def of_folder(doc: Mapping[str, Any] | None, folder: Path, *, only: Collection[str] | None = None) -> dict[str, str]:
    """Each scenario's digest for a setup whose scenario files are read from `folder`, or of the
    scenarios `only` names."""
    def listed() -> dict[str, str]:
        try:
            files = sources.files_in(folder)
        except sources.Unread:
            return _walked(folder)
        return {path: files.listed[name].at for path, name in files.beneath("").items()}

    return of_files(doc, listed, only=only)


def of_files(doc: Mapping[str, Any] | None, listed: Callable[[], Mapping[str, str]], *, only: Collection[str] | None = None) -> dict[str, str]:
    """Each scenario's digest, its files read from the disk. `listed` says where each file is, by
    its path from the setup file's folder."""
    held: dict[str, str] = {}

    def names() -> list[str]:
        held.update(listed())
        return sorted(held)

    def read(path: str) -> bytes | None:
        try:
            return disk.regular(held[path])
        except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
            return None

    return of(doc, names, read, only=only)


def of_commit(doc: Mapping[str, Any] | None, folder: Path, commit: str) -> dict[str, str]:
    """Each scenario's digest for a setup whose scenario files are the ones a commit holds
    under `folder`, read from `git archive` of that commit. The archive is asked for only when
    a scenario declares files."""
    held: dict[str, bytes] = {}
    patterns = scenario_files.patterns(doc)

    def names() -> list[str]:
        try:
            child = git.stream(folder, "archive", "--format=tar", commit)
        except (OSError, ValueError):
            return []
        try:
            assert child.stdout is not None
            with tarfile.open(fileobj=child.stdout, mode="r|", encoding="utf-8", errors="surrogateescape") as archive:
                for member in archive:
                    if member.isfile() and scenario_files.is_scenario_file(patterns, member.name):
                        data = archive.extractfile(member)
                        if data is not None:
                            held[member.name] = data.read()
        except (tarfile.TarError, OSError, ValueError):
            pass
        finally:
            if child.stdout is not None:
                child.stdout.close()
            try:
                child.wait(git.TIMEOUT)
            except Exception:  # noqa: BLE001 - an archive that does not end is ended
                child.kill()
                child.wait()
        return sorted(held)

    return of(doc, names, held.get)


def of(doc: Mapping[str, Any] | None, names: Callable[[], list[str]], read: Reader, *, only: Collection[str] | None = None) -> dict[str, str]:
    """Each scenario's digest, by its id. `names` gives the paths there are to match, asked for
    only when some scenario declares files, and sorted; `read` gives one file's bytes; and `only`
    names the scenarios to work out, all of them when not given. A scenario with a file that is
    there and cannot be read has no digest: it is not the one of a scenario without it."""
    conversation = (doc or {}).get("conversation")
    conversation = conversation if isinstance(conversation, Mapping) else None
    listed: list[str] | None = None
    hashed: dict[str, str | None] = {}
    unread: set[str] = set()
    out: dict[str, str] = {}
    for ident, table in tables(doc).items():
        if only is not None and ident not in only:
            continue
        patterns = [one for one in table.get("files") or [] if isinstance(one, str)] if isinstance(table.get("files"), list) else []
        files: list[dict[str, str]] = []
        whole = True
        if patterns:
            if listed is None:
                listed = names()
            for path in scenario_files.found(patterns, listed):
                if path not in hashed:
                    try:
                        data = read(path)
                    except OSError:
                        data = None
                        unread.add(path)
                    hashed[path] = None if data is None else hashlib.sha256(data).hexdigest()
                whole = whole and path not in unread
                if hashed[path] is not None:
                    files.append({"path": path, "sha256": str(hashed[path])})
        if whole:
            out[ident] = digest(table, conversation, files)
    return out
