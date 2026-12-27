"""The files of the checkout the agent's process opens to be read, written down as it opens them.

An agent version covers the files `poisson.toml` names. An agent that opens another file of its
repository could differ in that file and still have the same version, so the lab has to know which
files were opened. This module tells it, through an audit hook as the network guard's
(`guard.py`); it changes nothing the agent does, and nothing that goes wrong in it reaches the
agent.

`start` turns the watch on, once in a process and before any of the setup's import paths is
added, when the job asks for one by these variables:

    POISSON_LABS_FILES            the run's own file: one line of JSON for each file seen
    POISSON_LABS_FILES_TOP        the top of the code the run was given
    POISSON_LABS_FILES_ELSEWHERE  the person's checkout, for a run of a commit's copy
    POISSON_LABS_FILES_BYTECODE   an empty folder of the job's, for Python's saved bytecode

A line holds a path from the top under one word: `read` for a file opened, `early` for a module
loaded before the watch was on, `entry` for the file the entry came from (empty when it is none
of the top's), and `elsewhere` for a file of the person's checkout. `{"lost": true}` says that the
process's list is not whole. A file counts as seen only once its line is written, and it is told
apart by where its name ends at that moment, every link followed.

`whole` says whether the process's list can be trusted. A conversation says so on its own row.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import sys
import unicodedata
import urllib.parse
from typing import Any

FILES_VARIABLE = "POISSON_LABS_FILES"
TOP_VARIABLE = "POISSON_LABS_FILES_TOP"
ELSEWHERE_VARIABLE = "POISSON_LABS_FILES_ELSEWHERE"
BYTECODE_VARIABLE = "POISSON_LABS_FILES_BYTECODE"
#: The most links followed for one name, as the system's own limit.
_MOST_LINKS = 40
#: The part of an open's flags that says whether it reads, writes or does both.
_ACCESS = getattr(os, "O_ACCMODE", 3)


def passed(path: str) -> list[str]:
    """The links an absolute path goes through, each where it is, and then the file it ends at."""
    links: list[str] = []
    done, left = os.sep, [one for one in reversed(path.split(os.sep)) if one not in ("", ".")]
    while left:
        part = left.pop()
        if part == "..":
            done = os.path.dirname(done)
            continue
        at = os.path.join(done, part)
        try:
            to = os.readlink(at)
        except OSError:                         # no link, or nothing there
            done = at
            continue
        links.append(at)
        if len(links) > _MOST_LINKS:
            return links
        if to.startswith(os.sep):
            done = os.sep
        left += [one for one in reversed(to.split(os.sep)) if one not in ("", ".")]
    return [*links, done]


def _folded(path: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", path).casefold())


class _Top:
    """A folder, and what is in it."""

    def __init__(self, folder: str) -> None:
        self.folder = os.path.realpath(folder)
        self._depth = self.folder.count(os.sep) + 1
        #: Whether another name is this folder's, by the name: asked of the disk once.
        self._names = {self.folder: True}

    def inside(self, at: str) -> str | None:
        """A resolved path as one from this folder, or `None` for one that is not in it. A disk
        may take another spelling for the folder's own name."""
        if at.startswith(self.folder + os.sep):
            return at[len(self.folder) + 1:]
        parts = at.split(os.sep)
        above, below = os.sep.join(parts[:self._depth]), os.sep.join(parts[self._depth:])
        if not below:
            return None
        if above not in self._names:
            try:
                self._names[above] = _folded(above) == _folded(self.folder) and os.path.samefile(above, self.folder)
            except OSError:
                return None                     # there is no such folder
        return below if self._names[above] else None

    def holds(self, at: str) -> bool:
        return at == self.folder or self.inside(at) is not None


class Watch:
    """One process's list. A forked child goes on with its parent's, and writes its own lines."""

    def __init__(self, record: str, top: str, elsewhere: str | None = None) -> None:
        self.record, self.whole, self.heard = record, True, False
        self.tops = [("read", _Top(top)), *([("elsewhere", _Top(elsewhere))] if elsewhere else [])]
        self.seen: set[tuple[str, str]] = set()
        self.fd, self.file = -1, (-1, -1)
        self._open()

    def _open(self) -> None:
        self.fd = os.open(self.record, os.O_WRONLY | os.O_APPEND)
        held = os.fstat(self.fd)
        self.file = (held.st_dev, held.st_ino)

    def watch(self) -> None:
        """Put the hook on, and see that it hears. One that is there first can keep it out, and
        Python says nothing of it."""
        try:
            sys.addaudithook(self.hook)
        except Exception:  # noqa: BLE001, S110 - found out below, as the silent refusal is
            pass
        with open(os.devnull, "rb"):
            pass
        if not self.heard:
            self.lose()
        for module in list(sys.modules.values()):
            where = getattr(module, "__file__", None)
            if isinstance(where, str):
                self.note(where, "early")

    def hook(self, event: str, args: tuple[Any, ...]) -> None:
        try:
            if event not in _OPENS:
                return
            path = _OPENS[event](*args)
            if path == os.devnull:
                self.heard = True
            elif path:
                self.note(path)
        except (OSError, ValueError, TypeError, AttributeError, RecursionError):
            self.whole = False                  # never the agent's to hear of

    def note(self, path: str, word: str = "read") -> None:
        """Write down a file, by every link on the way to it and by the file itself."""
        if "\0" in path:
            return                              # no file has such a name, and the open will say so
        path = _source(path)
        for at in passed(path if os.path.isabs(path) else os.path.join(os.getcwd(), path)):
            for name, top in self.tops:
                inside = top.inside(at)
                if inside is None:
                    continue
                said = word if name == "read" else name
                if (said, inside) not in self.seen:
                    self.write({said: inside})
                    self.seen.add((said, inside))
                break

    def lose(self) -> None:
        self.whole = False
        self.write({"lost": True})

    def write(self, line: dict[str, Any]) -> None:
        """Add one whole line to the run's file. The agent may have closed the file's number and
        opened one of its own under it, so the file is looked at before each line."""
        data = (json.dumps(line) + "\n").encode("ascii")
        try:
            if not self._is_ours():
                self._open()
            if os.write(self.fd, data) != len(data):
                self.whole = False
        except OSError:
            self.whole = False

    def _is_ours(self) -> bool:
        try:
            held = os.fstat(self.fd)
        except OSError:
            return False
        return (held.st_dev, held.st_ino) == self.file


# --- what is an open ------------------------------------------------------------------------------


def _opened(path: Any, _mode: Any = None, flags: Any = 0) -> str | None:
    """`open`, however it was called. A file opened to be written alone was not read, and a file
    opened by its number was opened before."""
    if isinstance(path, int) or path is None or (isinstance(flags, int) and flags & _ACCESS == os.O_WRONLY):
        return None
    return os.fsdecode(path)


def _connected(database: Any, *_: Any) -> str | None:
    """`sqlite3.connect`: the library opens its file by itself, so Python tells of no other open.
    The name may be an address, and a database in memory is no file."""
    name = os.fsdecode(database)
    if not name.startswith("file:"):
        return None if name in ("", ":memory:") else name
    parts = urllib.parse.urlsplit(name)
    path = os.fsdecode(urllib.parse.unquote_to_bytes(os.fsencode(parts.path)))
    in_memory = "memory" in urllib.parse.parse_qs(parts.query).get("mode", ())
    return None if in_memory or path in ("", ":memory:") else path


def _imported(_name: Any, file: Any = None, *_: Any) -> str | None:
    """`import`: for a module in a compiled library, its file, which no `open` tells of."""
    return os.fsdecode(file) if file else None


def _loaded(name: Any = None, *_: Any) -> str | None:
    """`ctypes.dlopen`: a library by its path. One by its name alone is the system's."""
    said = os.fsdecode(name) if name else ""
    return said if os.sep in said else None


_OPENS = {"open": _opened, "sqlite3.connect": _connected, "import": _imported, "ctypes.dlopen": _loaded}


def _source(path: str) -> str:
    """The source a file of saved bytecode stands for; any other file is itself."""
    if path.endswith(".pyc"):
        try:
            return importlib.util.source_from_cache(path)
        except (ValueError, NotImplementedError):
            pass                                # bytecode with no source beside it: a file as any other
    return path


# --- saved bytecode -------------------------------------------------------------------------------


class _Beside(importlib.machinery.SourceFileLoader):
    """Loads a module with the bytecode saved beside its source, as Python does when no other
    folder is named for bytecode."""

    def _beside(self, path: str) -> str:
        prefix = sys.pycache_prefix
        if not prefix or not path.startswith(prefix.rstrip(os.sep) + os.sep):
            return path
        return os.path.join(os.path.dirname(self.path), "__pycache__", os.path.basename(path))

    def get_data(self, path: str) -> bytes:
        return super().get_data(self._beside(path))

    def set_data(self, path: str, data: Any, *, _mode: int = 0o666) -> None:
        super().set_data(self._beside(path), data, _mode=_mode)


def _own_bytecode(folder: str, tops: list[_Top]) -> None:
    """Have Python keep its bytecode in the job's folder, here and in every Python this process
    starts: a module of the checkout then runs from its source as it is, and leaves nothing beside
    it. Here, a module that is not the checkout's goes on using the bytecode beside it: an
    installed package is no part of a version, and compiling them all again would make each run a
    second or two longer. The packages of the running Python may lie in the checkout too."""
    sys.pycache_prefix = os.environ["PYTHONPYCACHEPREFIX"] = folder
    pythons = [_Top(prefix) for prefix in {sys.prefix, sys.exec_prefix}]
    pythons = [one for one in pythons if not any(one.holds(top.folder) for top in tops)]
    machinery = importlib.machinery
    finder = machinery.FileFinder.path_hook((machinery.ExtensionFileLoader, machinery.EXTENSION_SUFFIXES),
                                            (_Beside, machinery.SOURCE_SUFFIXES),
                                            (machinery.SourcelessFileLoader, machinery.BYTECODE_SUFFIXES))

    def not_the_checkouts(path: str) -> Any:
        at = os.path.realpath(path)
        if any(top.holds(at) for top in tops) and not any(python.holds(at) for python in pythons):
            raise ImportError("a folder of the checkout", path=path)
        return finder(path)

    sys.path_hooks.insert(0, not_the_checkouts)
    sys.path_importer_cache.clear()


# --- one process ----------------------------------------------------------------------------------

_watch: Watch | None = None


def start() -> None:
    """Turn the watch on, once in a process, when a job asks for one."""
    global _watch
    record, top = os.environ.get(FILES_VARIABLE), os.environ.get(TOP_VARIABLE)
    if _watch is not None or not record or not top:
        return
    try:
        watch = Watch(record, top, os.environ.get(ELSEWHERE_VARIABLE))
        if os.environ.get(BYTECODE_VARIABLE):
            _own_bytecode(os.environ[BYTECODE_VARIABLE], [held for _, held in watch.tops])
        watch.watch()
    except (OSError, ValueError):
        return                                  # no row says that its list is whole
    _watch = watch


def entry_from(module: str) -> None:
    """Say which file the entry's module came from."""
    if _watch is None:
        return
    where = getattr(sys.modules.get(module), "__file__", None)
    try:
        inside = _watch.tops[0][1].inside(os.path.realpath(where)) if isinstance(where, str) else None
    except (OSError, ValueError):
        inside = None
    _watch.write({"entry": inside or ""})


def whole() -> bool:
    """Whether a job asked for this process's list, and it is whole."""
    return _watch is not None and _watch.whole


__all__ = ["BYTECODE_VARIABLE", "ELSEWHERE_VARIABLE", "FILES_VARIABLE", "TOP_VARIABLE", "Watch", "entry_from", "passed", "start", "whole"]

