"""The files of the checkout the agent's process opens to be read, written down as it opens them.

An agent version covers the files `poisson.toml` names. An agent that opens another file of its
repository could differ in that file and still have the same version, so the lab has to know which
files were opened. This module tells it, through an audit hook as the network guard's
(`guard.py`); it changes nothing the agent does, runs no code but its own, and nothing that goes
wrong in it reaches the agent. An error that the system did not give is not of it, and a time limit
never is: the agent raised it in the middle of it, by a signal's handler or a thread that ends work
in time, and it goes on to the agent.

`start` turns the watch on, once in a process and before any of the setup's import paths is
added, when the job asks for one by these variables:

    POISSON_LABS_FILES            the run's own file: one line of JSON for each file seen. Without
                                  it the run has no version, and only the bytecode is settled
    POISSON_LABS_FILES_TOP        the top of the code the run was given
    POISSON_LABS_FILES_ELSEWHERE  the person's checkout, for a run of a commit's copy
    POISSON_LABS_FILES_BYTECODE   an empty folder of the job's, for the bytecode of the checkout's
    POISSON_LABS_FILES_PLACE      where the system's folder is under each top, when it is not the top

What is installed for the Python that runs is no part of an agent, so no file of it is written down,
also where its environment lies in the checkout.

A line holds a path from the top under one word: `read` for a file opened, `early` for a module
loaded before the watch was on, `entry` for the file the entry came from (empty when it is none
of the top's), and `elsewhere` for a file of the person's checkout. A file counts as seen only
once its line is written, and it is told apart by where its name ends at that moment, every link
followed.

A process whose list is not whole writes no more of it and takes the run's file away, so that it
costs the version however the process ends: a conversation that ends in an error has no row that
could say so. Where the file cannot be taken away a line `{"lost": true}` says the same. `whole` says
it for a conversation's own row. A process that starts a Python by `multiprocessing` that is no copy
of itself has no whole list either: nobody watches that one. It is known as it is started, whichever
way the module that starts it was loaded, and a module that is loaded and starts nothing costs
nothing.
"""

from __future__ import annotations

import errno
import importlib.machinery
import json
import os
import pathlib
import sys
import types
import urllib.parse
from typing import Any

from poisson_labs import _disk as disk
from poisson_labs import _environments as environments

FILES_VARIABLE = "POISSON_LABS_FILES"
TOP_VARIABLE = "POISSON_LABS_FILES_TOP"
ELSEWHERE_VARIABLE = "POISSON_LABS_FILES_ELSEWHERE"
BYTECODE_VARIABLE = "POISSON_LABS_FILES_BYTECODE"
PLACE_VARIABLE = "POISSON_LABS_FILES_PLACE"
#: The part of an open's flags that says whether it reads, writes or does both.
_ACCESS = getattr(os, "O_ACCMODE", 3)


def _let_go(error: BaseException) -> None:
    """Raise an error caught here that is the agent's own, and it goes on to the agent. The system's
    comes with a number, and so may a time limit, which is always the agent's: nothing the watch
    asks of the disk has one, and Python itself asks again when a signal comes between."""
    if isinstance(error, OSError) and (error.errno is None or isinstance(error, (TimeoutError, InterruptedError))):
        raise error


def passed(path: str) -> list[str]:
    """The links an absolute path goes through, each where it is, and then the file it ends at."""
    links, done, left = [], os.sep, path.split(os.sep)[::-1]
    while left:
        part = left.pop()
        at = os.path.dirname(done) if part == ".." else os.path.join(done, part)
        try:
            to = None if part in ("", ".", "..") else os.readlink(at)
        except OSError as error:
            _let_go(error)
            to = None
        if to is None:
            done = done if part in ("", ".") else at
            continue
        links.append(at)
        if len(links) > disk.MOST_LINKS:
            return links                        # they go round in a circle
        done = os.sep if to.startswith(os.sep) else done
        left += to.split(os.sep)[::-1]
    return [*links, done]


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
                _let_go(error)
                return None                     # there is no such folder
        return below if self._names[above] else None

    def holds(self, at: str) -> bool:
        return at == self.folder or self.inside(at) is not None


class _Python:
    """The Python that runs, and what is installed for it. Its environment may lie in the checkout."""

    def __init__(self, tops: list[_Top], place: str) -> None:
        folders, links = environments.running([os.path.realpath(os.path.join(top.folder, place)) for top in tops], passed)
        self.folders = [_Top(one) for one in folders]
        #: The links on the way to it: `.venv` may be one.
        self.links = set(links)

    def holds(self, at: str) -> bool:
        return at in self.links or any(folder.holds(at) for folder in self.folders)


class Watch:
    """One process's list. A forked child goes on with its parent's, and writes its own lines."""

    def __init__(self, record: str, tops: list[tuple[str, _Top]], python: _Python) -> None:
        self.record, self.tops, self.python, self.whole, self.heard = record, tops, python, True, False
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
        sys.addaudithook(self.hook)
        sys.audit("open", os.devnull, None, os.O_RDONLY)
        if not self.heard:
            self.lose()
        for module in list(sys.modules.values()):
            where = _file_of(module)
            if where is not None:
                self.note(where, "early")

    def hook(self, event: str, args: tuple[Any, ...]) -> None:
        if event not in _OPENS:
            return
        try:
            # What the watch opens itself it opens to be written alone, and that names no file here.
            if event == "open" and args and type(args[0]) is int and _starts_anew(sys._getframe().f_back):
                raise OSError(errno.ENOTSUP, "nobody watches the Python that is started now")
            path = _OPENS[event](*args)
            if path == os.devnull:
                self.heard = True
            elif path and self.whole:
                self.note(path)
            elif path and self.owed:
                self.lose()
        except (OSError, MemoryError) as error:
            _let_go(error)                      # and the file is not opened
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
                if self.python.holds(at):
                    break
                said = word if name == "read" else name
                if (said, inside) not in self.seen:
                    self.write({said: _text(inside)})
                    self.seen.add((said, inside))
                break

    def lose(self) -> None:
        """The list is not whole, and nothing more is written to it: take the run's file away, or
        where that cannot be done say so in it. Where neither can be, it is tried again with the next
        file."""
        self.whole, self.owed = False, True
        try:
            os.unlink(self.record)
        except OSError as error:
            _let_go(error)
            if not isinstance(error, FileNotFoundError) and not self._written({"lost": True}):
                return
        self.owed = False

    def write(self, line: dict[str, Any]) -> None:
        """Add one whole line to the run's file."""
        if not self._written(line):
            self.lose()

    def _written(self, line: dict[str, Any]) -> bool:
        """Whether a whole line was added. The agent may have closed the file's number and opened one
        of its own under it, so the number is looked at before the line and after it."""
        data = (json.dumps(line) + "\n").encode("ascii")
        try:
            if not self._is_ours():
                self._open()
            return os.write(self.fd, data) == len(data) and self._is_ours()
        except (OSError, MemoryError) as error:
            _let_go(error)
            return False

    def _is_ours(self) -> bool:
        try:
            held = os.fstat(self.fd)
        except OSError as error:
            _let_go(error)
            return False
        return (held.st_dev, held.st_ino) == self.file


def _text(name: str) -> str:
    """A name as the lab reads git's: by UTF-8, with each byte that is no letter kept as itself."""
    return name if name.isascii() else os.fsencode(name).decode("utf-8", "surrogateescape")


# --- what is an open ------------------------------------------------------------------------------


#: A path's own classes, whose code is Python's.
_PATHS = (pathlib.PosixPath, pathlib.PurePosixPath, os.DirEntry)
#: The modules by which `multiprocessing` starts a Python anew. Each hands the one it started its work
#: through a pipe that it opens by its number, and nothing else in them opens one.
_ANEW = ("multiprocessing.popen_spawn_posix", "multiprocessing.popen_forkserver")


def _path(given: Any) -> str | None:
    """The path an event was given, and `None` for what is none. No code of the given object's is
    run: one that only its own code can tell the path of is an `OSError`."""
    kind = type(given)
    if issubclass(kind, str):
        return "".join((given,))
    if issubclass(kind, bytes) or kind in _PATHS:
        return os.fsdecode(b"".join((given,)) if issubclass(kind, bytes) else given)
    try:
        type.__getattribute__(kind, "__fspath__")
    except AttributeError:
        return None
    raise OSError(errno.EINVAL, "a path that only its own code can tell")


def _opened(path: Any = None, _mode: Any = None, flags: Any = 0, *_: Any) -> str | None:
    """`open`, however it was called. A file opened to be written alone was not read, and a file
    opened by its number was opened before."""
    return None if type(flags) is int and flags & _ACCESS == os.O_WRONLY else _path(path)


def _connected(database: Any = None, *_: Any) -> str | None:
    """`sqlite3.connect`: the library opens its file by itself, so Python tells of no other open.
    The name may be an address, and a database in memory is no file."""
    name = _path(database) or ""
    if name.startswith("file:"):
        name = name[5:].partition("#")[0].partition("?")[0]
        name = f"/{name[2:].partition('/')[2]}" if name.startswith("//") else name
        name = os.fsdecode(urllib.parse.unquote_to_bytes(os.fsencode(name)))
    return None if name == ":memory:" else name


def _starts_anew(caller: types.FrameType | None) -> bool:
    """Whether what opens a number is `multiprocessing`, about to give a new Python its work."""
    name = None if caller is None else dict.get(caller.f_globals, "__name__")
    return type(name) is str and name in _ANEW


def _imported(_name: Any = None, file: Any = None, *_: Any) -> str | None:
    """`import`: for a module in a compiled library, its file, which no `open` tells of."""
    return _path(file)


def _loaded(name: Any = None, *_: Any) -> str | None:
    """`ctypes.dlopen`: a library by its path. One by its name alone is the system's."""
    said = _path(name) or ""
    return said if os.sep in said else None


_OPENS = {"open": _opened, "sqlite3.connect": _connected, "import": _imported, "ctypes.dlopen": _loaded}


def _source(path: str) -> str:
    """The source a file of saved bytecode stands for; any other file is itself."""
    folder, name = os.path.split(path)
    prefix = sys.pycache_prefix
    if not name.endswith(".pyc"):
        return path
    if prefix and folder.startswith(prefix + os.sep):
        folder = folder[len(prefix):]
    elif os.path.basename(folder) == "__pycache__":
        folder = os.path.dirname(folder)
    else:
        return path                             # bytecode with no source: a file as any other
    return os.path.join(folder, f"{name.partition('.')[0]}.py")


# --- saved bytecode -------------------------------------------------------------------------------


class _Bytecode:
    """Which modules are the checkout's. Those run from their source as it is and leave nothing
    beside it: Python keeps their bytecode in the job's folder. An installed package is no part of a
    version, and to compile them all again would make each run a second or two longer: a module that
    is not the checkout's goes on using the bytecode where Python had it. The packages of the running
    Python may lie in the checkout too."""

    def __init__(self, tops: list[_Top], python: _Python, theirs: str | None) -> None:
        #: `theirs` is the folder the person had Python keep its bytecode in, where they named one.
        self.tops, self.python, self.theirs = tops, python, theirs

    def is_the_checkouts(self, source: str) -> bool:
        """Whether a module's source is of the checkout, by any link on the way to it or by where it
        ends. Its bytecode beside it could be of what the file held before, or would be left there."""
        return any(any(top.holds(at) for top in self.tops) and not self.python.holds(at) for at in passed(_whole(source)))


_bytecode: _Bytecode | None = None


class _Beside(importlib.machinery.SourceFileLoader):
    """Python's own loader of source, with the bytecode of a module that is not the checkout's where
    it is when the lab names no folder for it."""

    def _beside(self, path: str) -> str:
        prefix = sys.pycache_prefix
        if not prefix or not path.startswith(prefix + os.sep):
            return path
        try:
            if _bytecode is None or _bytecode.is_the_checkouts(self.path):
                return path
        except (OSError, MemoryError) as error:
            _let_go(error)
            return path                         # not known, so it is taken for the checkout's
        if _bytecode.theirs:
            return _bytecode.theirs + path[len(prefix):]
        return os.path.join(os.path.dirname(self.path), "__pycache__", os.path.basename(path))

    def create_module(self, spec: Any) -> None:
        spec.cached = self._beside(spec.cached) if spec.cached else None

    def get_data(self, path: str) -> bytes:
        return super().get_data(self._beside(path))

    def set_data(self, path: str, data: Any, *, _mode: int = 0o666) -> None:
        super().set_data(self._beside(path), data, _mode=_mode)


def _details(source: Any) -> tuple[Any, ...]:
    """What Python's own finder of files is made with, by its loader of source."""
    held = importlib.machinery
    return ((held.ExtensionFileLoader, held.EXTENSION_SUFFIXES), (source, held.SOURCE_SUFFIXES), (held.SourcelessFileLoader, held.BYTECODE_SUFFIXES))


def _own_bytecode(folder: str, tops: list[_Top], python: _Python) -> None:
    """Have Python keep its bytecode in the job's folder, but for the modules that are not the
    checkout's. The lab's finder takes the place of Python's own among the hooks, so every other
    tool's stays before or after it as it was, and one that is made of Python's own is made of the
    lab's. Where Python's own is not there, all bytecode goes to the job's folder. Another Python the
    agent starts reads what bytecode there is and saves none, or goes on with the person's folder."""
    global _bytecode
    machinery, theirs = importlib.machinery, sys.pycache_prefix
    _bytecode = _Bytecode(tops, python, theirs.rstrip(os.sep) if theirs else None)
    sys.pycache_prefix = folder
    if not theirs:
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    # Another tool's finder may be of the same class, and made the same way, of other loaders.
    own = _details(machinery.SourceFileLoader)
    for at, hook in enumerate(sys.path_hooks):
        if type(hook) is types.FunctionType and hook.__code__.co_freevars == ("cls", "loader_details"):
            made_by, of = (cell.cell_contents for cell in hook.__closure__ or ())
            if made_by is machinery.FileFinder and type(of) is tuple and tuple(map(tuple, of)) == own:
                sys.path_hooks[at] = machinery.FileFinder.path_hook(*_details(_Beside))
                break
    else:
        return
    held = [(suffix, loader) for loader, suffixes in own for suffix in suffixes]
    for path, finder in list(sys.path_importer_cache.items()):
        if type(finder) is machinery.FileFinder and finder._loaders == held:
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
        python = _Python([held for _, held in tops], os.environ.get(PLACE_VARIABLE, ""))
        if folder:
            _own_bytecode(folder, [held for _, held in tops], python)
        if record:
            watch = Watch(record, tops, python)
            watch.watch()
            _watch = watch
    except (OSError, MemoryError) as error:
        _let_go(error)
        _take_away(record)


def _take_away(record: str | None) -> None:
    """Remove the run's file, for a process that could not turn its watch on: no row need say so."""
    try:
        os.unlink(record or "")
    except OSError as error:
        _let_go(error)                          # and no row of this process says its list is whole


def entry_from(module: str) -> None:
    """Say which file the entry's module came from."""
    if _watch is None:
        return
    try:
        where = _file_of(sys.modules.get(module))
        inside = None if where is None else _watch.tops[0][1].inside(os.path.realpath(where))
        _watch.write({"entry": _text(inside or "")})
    except (OSError, MemoryError) as error:
        _let_go(error)
        _watch.lose()


def whole() -> bool:
    """Whether a job asked for this process's list, and it is whole."""
    return _watch is not None and _watch.whole


__all__ = ["BYTECODE_VARIABLE", "ELSEWHERE_VARIABLE", "FILES_VARIABLE", "PLACE_VARIABLE", "TOP_VARIABLE", "Watch", "entry_from", "passed", "start", "whole"]

