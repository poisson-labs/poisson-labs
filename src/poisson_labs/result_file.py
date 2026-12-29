"""The result file, `poisson.result_file/1`: what a pull request check leaves on the team's
runner, and the reader the local server's `import` job calls
(`poisson_labs.server.engines.read_result`).

A result file is a zip whose root, or each of whose top-level folders, holds `manifest.json`;
a zip whose only entry is one such zip is read too, one level and no deeper. The reader runs
nothing and trusts nothing in the file: every path is checked before anything is read, every
file but the manifest must be listed in it with its true SHA-256 and size, and nothing outside
the file is written. A file that holds two entries under one path is refused, since a program
that unpacks it may keep the other one. A file it refuses raises `Refused`, whose `line` is one of
the module's fixed lines.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

SCHEMA = "poisson.result_file/1"
MANIFEST = "manifest.json"
MOST_ENTRIES = 10_000
MOST_BYTES = 256 * 1024 * 1024

NEWER = "This result file is from a newer version of the lab."
OUTSIDE = "This result file names a path outside itself, so it was not opened."
MISMATCH = "This result file does not match its own list of files, so it was not opened."
TOO_LARGE = "This result file is too large to open."
TWICE = "This file holds one path twice, so it was not read."


class Refused(Exception):
    """A result file the reader will not open. `line` is the fixed line for why."""

    def __init__(self, line: str) -> None:
        super().__init__(line)
        self.line = line


class NotAResult(Exception):
    """Not a zip at all: the server's own line is said."""


# --- writing ------------------------------------------------------------------------------------------


def write(folder: Path, files: Mapping[str, bytes], manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Write one system's result into `folder` (which is emptied first): every file as given and
    `manifest.json`, whose `files` lists each of them with its SHA-256 and size. Returns the
    manifest as written."""
    if folder.exists():
        for path in sorted(folder.rglob("*"), reverse=True):
            if path.is_file() or path.is_symlink():
                path.unlink()
            elif path.is_dir():
                path.rmdir()
    folder.mkdir(parents=True, exist_ok=True)
    listed = []
    for rel in sorted(files):
        if not _safe(rel) or rel == MANIFEST:
            raise ValueError(f"not a path inside a result: {rel!r}")
        data = bytes(files[rel])
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        listed.append({"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    made = {**manifest, "files": listed}
    (folder / MANIFEST).write_text(json.dumps(made, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return made


# --- reading --------------------------------------------------------------------------------------------


def _safe(path: str) -> bool:
    """A path inside a result: relative, `/`-separated, with no `..`, no empty part, no drive."""
    if not isinstance(path, str) or not path or path.startswith(("/", "\\")) or "\\" in path or "\x00" in path:
        return False
    if len(path) > 1 and path[1] == ":":
        return False
    return all(part not in ("", ".", "..") for part in path.split("/"))


def _is_link(info: zipfile.ZipInfo) -> bool:
    mode = info.external_attr >> 16
    return bool(mode) and stat.S_ISLNK(mode)


def _open(path: Any) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(os.fspath(path))
    except (OSError, zipfile.BadZipFile, ValueError) as error:
        raise NotAResult(str(type(error).__name__)) from None


def _entries(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    infos = archive.infolist()
    if len(infos) > MOST_ENTRIES:
        raise Refused(TOO_LARGE)
    if sum(info.file_size for info in infos) > MOST_BYTES:
        raise Refused(TOO_LARGE)
    for info in infos:
        name = info.filename
        if _is_link(info) or not _safe(name.rstrip("/") if info.is_dir() else name):
            raise Refused(OUTSIDE)
    if len({info.filename.rstrip("/") for info in infos}) != len(infos):
        raise Refused(TWICE)
    return [info for info in infos if not info.is_dir()]


def _bytes(archive: zipfile.ZipFile, info: zipfile.ZipInfo, budget: list[int]) -> bytes:
    """An entry's bytes, read no further than it says it holds and than the file may hold."""
    with archive.open(info) as handle:
        data = handle.read(min(info.file_size, budget[0]) + 1)
    if len(data) > info.file_size or len(data) > budget[0]:
        raise Refused(TOO_LARGE if len(data) > budget[0] else MISMATCH)
    budget[0] -= len(data)
    return data


def read_result(path: Any) -> list[dict[str, Any]]:
    """The results a result file holds: one `{"files": {path: bytes}}` for each, every file of
    that result by its path inside it, `manifest.json` among them, as the file holds them."""
    archive = _open(path)
    with archive:
        infos = _entries(archive)
        if len(infos) == 1 and infos[0].filename.lower().endswith(".zip") and MANIFEST not in infos[0].filename:
            inner = archive.read(infos[0]) if infos[0].file_size <= MOST_BYTES else None
            if inner is None:
                raise Refused(TOO_LARGE)
            try:
                nested = zipfile.ZipFile(io.BytesIO(inner))
            except zipfile.BadZipFile:
                raise NotAResult("BadZipFile") from None
            with nested:
                return _results(nested, _entries(nested))
        return _results(archive, infos)


def _results(archive: zipfile.ZipFile, infos: list[zipfile.ZipInfo]) -> list[dict[str, Any]]:
    names = {info.filename: info for info in infos}
    if MANIFEST in names:
        groups = {"": infos}
    else:
        groups: dict[str, list[zipfile.ZipInfo]] = {}
        for info in infos:
            top, _, rest = info.filename.partition("/")
            if not rest:
                raise Refused(MISMATCH)          # a file at the root of a zip whose results are its folders
            groups.setdefault(top + "/", []).append(info)
        if any(prefix + MANIFEST not in names for prefix in groups):
            raise Refused(MISMATCH)
    budget = [MOST_BYTES]
    out = []
    for prefix in sorted(groups):
        held = {info.filename[len(prefix):]: info for info in groups[prefix]}
        out.append({"files": _one(archive, held, budget)})
    return out


def _one(archive: zipfile.ZipFile, held: dict[str, zipfile.ZipInfo], budget: list[int]) -> dict[str, bytes]:
    raw = _bytes(archive, held[MANIFEST], budget)
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise Refused(NEWER) from None
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
        raise Refused(NEWER)
    listed = manifest.get("files")
    if not isinstance(listed, list) or not all(isinstance(entry, dict) for entry in listed):
        raise Refused(MISMATCH)
    paths = [entry.get("path") for entry in listed]
    if any(not isinstance(one, str) or not _safe(one) for one in paths):
        raise Refused(OUTSIDE)
    if len(set(paths)) != len(paths) or MANIFEST in paths or set(paths) != set(held) - {MANIFEST}:
        raise Refused(MISMATCH)
    files = {MANIFEST: raw}
    for entry in listed:
        info = held[entry["path"]]
        if info.file_size != entry.get("bytes"):
            raise Refused(MISMATCH)
        data = _bytes(archive, info, budget)
        if len(data) != entry.get("bytes") or hashlib.sha256(data).hexdigest() != entry.get("sha256"):
            raise Refused(MISMATCH)
        files[entry["path"]] = data
    return files
