"""The files of the checkout the agent's process opens to be read, written down as it opens them.

An agent version covers the files `poisson.toml` names. An agent that opens another file of its
repository could differ in that file and still have the same version, so the lab has to know which
files were opened. This module tells it, through an audit hook as the network guard's
(`guard.py`); it changes nothing the agent does, runs no code but its own, and nothing that goes
wrong in it reaches the agent. An error the agent raises itself in the middle of it, by a signal's
handler that ends its work in time, is the agent's and goes on to it.

`start` turns the watch on, once in a process and before any of the setup's import paths is
added, when the job asks for one by these variables:

    POISSON_LABS_FILES            the run's own file: one line of JSON for each file seen. Without
                                  it the run has no version, and only the bytecode is settled
    POISSON_LABS_FILES_TOP        the top of the code the run was given
    POISSON_LABS_FILES_ELSEWHERE  the person's checkout, for a run of a commit's copy
    POISSON_LABS_FILES_BYTECODE   an empty folder of the job's, for Python's saved bytecode

A line holds a path from the top under one word: `read` for a file opened, `early` for a module
loaded before the watch was on, `entry` for the file the entry came from (empty when it is none
of the top's), and `elsewhere` for a file of the person's checkout. A file counts as seen only
once its line is written, and it is told apart by where its name ends at that moment, every link
followed.

A process whose list is not whole takes the run's file away, so that it costs the version however
the process ends: a conversation that ends in an error has no row that could say so. Where the file
cannot be taken away a line `{"lost": true}` says the same. `whole` says it for a conversation's own
row.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import sys
import types
import urllib.parse
from typing import Any

from poisson_labs import _disk as disk

FILES_VARIABLE = "POISSON_LABS_FILES"
TOP_VARIABLE = "POISSON_LABS_FILES_TOP"
ELSEWHERE_VARIABLE = "POISSON_LABS_FILES_ELSEWHERE"
BYTECODE_VARIABLE = "POISSON_LABS_FILES_BYTECODE"
#: The part of an open's flags that says whether it reads, writes or does both.
_ACCESS = getattr(os, "O_ACCMODE", 3)


def passed(path: str) -> list[str]:
    """The links an absolute path goes through, each where it is, and then the file it ends at."""
    links, end = disk.followed(path)
    return links if end is None else [*links, end]


def _whole(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(os.getcwd(), path)


def _file_of(module: Any) -> str | None:
    """The file a module says it came from, read from the module's own dictionary. Asked in any
    other way a module may run code: one that is loaded when it is first used would be loaded."""
    if not issubclass(type(module), types.ModuleType):
        return None                             # some other object that stands for a module
    held = _DICTIONARY.__get__(module)
    where = held.get("__file__") if type(held) is dict else None
    return where if type(where) is str else None


_DICTIONARY: Any = types.ModuleType.__dict__["__dict__"]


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
                self._names[above] = disk.folded(above) == disk.folded(self.folder) and os.path.samefile(above, self.folder)
            except OSError as error:
                if disk.anothers(error):
                    raise
                return None                     # there is no such folder
        return below if self._names[above] else None

    def holds(self, at: str) -> bool:
        return at == self.folder or self.inside(at) is not None


class Watch:
    """One process's list. A forked child goes on with its parent's, and writes its own lines."""

    def __init__(self, record: str, tops: list[tuple[str, _Top]]) -> None:
        self.record, self.tops, self.whole, self.heard = record, tops, True, False
        self.seen: set[tuple[str, str]] = set()
        #: Whether the run has yet to be told that this list is not whole.
        self.owed = False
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
            sys.audit("open", os.devnull, None, os.O_RDONLY)
        except Exception:  # noqa: BLE001, S110 - found out below, as the silent refusal is
            pass
        if not self.heard:
            self.lose()
        for module in list(sys.modules.values()):
            where = _file_of(module)
            if where is not None:
                self.note(where, "early")

    def hook(self, event: str, args: tuple[Any, ...]) -> None:
        try:
            if event not in _OPENS:
                return
            if self.owed:
                self.lose()
            path = _OPENS[event](*args)
            if path == os.devnull:
                self.heard = True
            elif path:
                self.note(path)
        except Exception as error:  # noqa: BLE001 - never the agent's to hear of
            if disk.anothers(error):
                raise                           # the agent's own, and the file is not opened
            self.lose()

    def note(self, path: str, word: str = "read") -> None:
        """Write down a file, by every link on the way to it and by the file itself."""
        if "\0" in path:
            return                              # no file has such a name, and the open will say so
        for at in passed(_whole(_source(path))):
            for name, top in self.tops:
                inside = top.inside(at)
                if inside is None:
                    continue
                said = word if name == "read" else name
                if (said, inside) not in self.seen:
                    self.write({said: _text(inside)})
                    self.seen.add((said, inside))
                break

    def lose(self) -> None:
        """The list is not whole: take the run's file away, or where that cannot be done say so in
        it. Where neither can be, it is tried again with the next file."""
        self.whole, self.owed = False, True
        try:
            os.unlink(self.record)
        except OSError as error:
            if disk.anothers(error):
                raise
            if not isinstance(error, FileNotFoundError) and not self._written({"lost": True}):
                return
        self.owed = False

    def write(self, line: dict[str, Any]) -> None:
        """Add one whole line to the run's file."""
        if not self._written(line):
            self.lose()

    def _written(self, line: dict[str, Any]) -> bool:
        """Whether a whole line was added. The agent may have closed the file's number and opened one
        of its own under it, so the file is looked at before each line."""
        data = (json.dumps(line) + "\n").encode("ascii")
        try:
            if not self._is_ours():
                self._open()
            return os.write(self.fd, data) == len(data)
        except OSError as error:
            if disk.anothers(error):
                raise
            return False

    def _is_ours(self) -> bool:
        try:
            held = os.fstat(self.fd)
        except OSError as error:
            if disk.anothers(error):
                raise
            return False
        return (held.st_dev, held.st_ino) == self.file


def _text(name: str) -> str:
    """A name as the lab reads git's: by UTF-8, with each byte that is no letter kept as itself."""
    return name if name.isascii() else os.fsencode(name).decode("utf-8", "surrogateescape")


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
        except (ValueError, NotImplementedError) as error:
            if disk.anothers(error):
                raise
            pass                                # bytecode with no source beside it: a file as any other
    return path


# --- saved bytecode -------------------------------------------------------------------------------


class _Bytecode:
    """Which modules are the checkout's. Those run from their source as it is and leave nothing
    beside it: Python keeps their bytecode in the job's folder, and in this process and every Python
    it starts. An installed package is no part of a version, and to compile them all again would
    make each run a second or two longer: here, a module that is not the checkout's goes on using
    the bytecode beside it. The packages of the running Python may lie in the checkout too."""

    def __init__(self, tops: list[_Top]) -> None:
        self.tops = tops
        prefixes = {_whole(prefix) for prefix in (sys.prefix, sys.exec_prefix)}
        pythons = [_Top(prefix) for prefix in prefixes]
        self.pythons = [one for one in pythons if not any(one.holds(top.folder) for top in tops)]
        #: The links on the way to the running Python: `.venv` may be one.
        self.to_python = {link for prefix in prefixes for link in passed(prefix)[:-1]}

    def is_the_checkouts(self, source: str) -> bool:
        """Whether a module's source is of the checkout, by any link on the way to it or by where it
        ends. Its bytecode beside it could be of what the file held before, or would be left there."""
        return any(at not in self.to_python and any(top.holds(at) for top in self.tops) and not any(python.holds(at) for python in self.pythons)
                   for at in passed(_whole(source)))


_bytecode: _Bytecode | None = None


class _Beside(importlib.machinery.SourceFileLoader):
    """Python's own loader of source, with the bytecode of a module that is not the checkout's
    beside its source, as Python keeps it when no other folder is named for bytecode."""

    def _beside(self, path: str) -> str:
        prefix = sys.pycache_prefix
        if not prefix or not path.startswith(prefix.rstrip(os.sep) + os.sep):
            return path
        try:
            if _bytecode is None or _bytecode.is_the_checkouts(self.path):
                return path
        except Exception as error:  # noqa: BLE001 - not known, so it is taken for the checkout's
            if disk.anothers(error):
                raise
            return path
        return os.path.join(os.path.dirname(self.path), "__pycache__", os.path.basename(path))

    def get_data(self, path: str) -> bytes:
        return super().get_data(self._beside(path))

    def set_data(self, path: str, data: Any, *, _mode: int = 0o666) -> None:
        super().set_data(self._beside(path), data, _mode=_mode)


def _pythons_own() -> int | None:
    """Where the finder of files Python starts with is among its hooks, or `None` where it is not.
    Another tool's may be made the same way, of other loaders."""
    machinery = importlib.machinery
    loaders = [(machinery.ExtensionFileLoader, machinery.EXTENSION_SUFFIXES), (machinery.SourceFileLoader, machinery.SOURCE_SUFFIXES),
               (machinery.SourcelessFileLoader, machinery.BYTECODE_SUFFIXES)]
    for at, hook in enumerate(sys.path_hooks):
        if type(hook) is types.FunctionType and hook.__code__.co_freevars == ("cls", "loader_details"):
            made_by, of = (cell.cell_contents for cell in hook.__closure__ or ())
            if made_by is machinery.FileFinder and type(of) is tuple and [tuple(one) for one in of] == loaders:
                return at
    return None


def _own_bytecode(folder: str, tops: list[_Top]) -> None:
    """Have Python keep its bytecode in the job's folder, but for the modules that are not the
    checkout's. The lab's finder takes the place of Python's own among the hooks, so every other
    tool's stays before or after it as it was, and one that is made of Python's own is made of the
    lab's. Where Python's own is not there, all bytecode goes to the job's folder."""
    global _bytecode
    _bytecode = _Bytecode(tops)
    sys.pycache_prefix = os.environ["PYTHONPYCACHEPREFIX"] = folder
    machinery, at = importlib.machinery, _pythons_own()
    if at is None:
        return
    sys.path_hooks[at] = machinery.FileFinder.path_hook((machinery.ExtensionFileLoader, machinery.EXTENSION_SUFFIXES),
                                                        (_Beside, machinery.SOURCE_SUFFIXES),
                                                        (machinery.SourcelessFileLoader, machinery.BYTECODE_SUFFIXES))
    for path, finder in list(sys.path_importer_cache.items()):
        if type(finder) is machinery.FileFinder:
            del sys.path_importer_cache[path]


# --- one process ----------------------------------------------------------------------------------

_watch: Watch | None = None


def start() -> None:
    """Settle the bytecode, and turn the watch on, once in a process, when a job asks for them."""
    global _watch
    record, top, elsewhere, folder = map(os.environ.get, (FILES_VARIABLE, TOP_VARIABLE, ELSEWHERE_VARIABLE, BYTECODE_VARIABLE))
    if _watch is not None or not top:
        return
    try:
        tops = [("read", _Top(top)), *([("elsewhere", _Top(elsewhere))] if elsewhere else [])]
        if folder:
            _own_bytecode(folder, [held for _, held in tops])
        if record:
            watch = Watch(record, tops)
            watch.watch()
            _watch = watch
    except Exception:  # noqa: BLE001 - never the agent's to hear of
        if record:
            _take_away(record)


def _take_away(record: str) -> None:
    """Remove the run's file, for a process that could not turn its watch on: no row need say so."""
    try:
        os.unlink(record)
    except OSError:
        pass                                    # and no row of this process says its list is whole


def entry_from(module: str) -> None:
    """Say which file the entry's module came from."""
    if _watch is None:
        return
    try:
        where = _file_of(sys.modules.get(module))
        inside = None if where is None else _watch.tops[0][1].inside(os.path.realpath(where))
        _watch.write({"entry": _text(inside or "")})
    except Exception as error:  # noqa: BLE001 - never the agent's to hear of
        if disk.anothers(error):
            raise
        _watch.lose()


def whole() -> bool:
    """Whether a job asked for this process's list, and it is whole."""
    return _watch is not None and _watch.whole


__all__ = ["BYTECODE_VARIABLE", "ELSEWHERE_VARIABLE", "FILES_VARIABLE", "TOP_VARIABLE", "Watch", "entry_from", "passed", "start", "whole"]

