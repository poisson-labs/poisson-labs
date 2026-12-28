"""What the watch hears and does not: whose error an error is, what an event was given, a Python started
anew, another tool's finder, and what a program the agent starts is told of bytecode. No server is
started."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from f21_repos import NOBODYS, put
from f21_watched import Watched, ran, unnamed

Desks = Callable[..., Any]
NOT_READ = (None, "files_not_read", None)


# --- a list that is lost --------------------------------------------------------------------------


def test_a_line_that_went_to_the_agents_own_file(desks: Desks, tmp_path: Path) -> None:
    """Another thread closed the number the list is written by, and opened its own file under it, after
    the lab looked and before it wrote. The line is in the agent's file, and the list is not whole."""
    code = f"""
real, turned = os.fstat, []
def slowly(number):
    held = real(number)
    if not turned:
        turned.append(1)
        os.closerange(3, 256)
        os.open("agent.log", os.O_WRONLY | os.O_CREAT)
    return held
os.fstat = slowly
open({NOBODYS!r}).read()
os.fstat = real"""
    assert ran(desks(), tmp_path, code) == NOT_READ


def test_a_lost_list_is_no_burden(desks: Desks, tmp_path: Path) -> None:
    """The run's file can be neither written nor taken away. The agent goes on at its own speed."""
    if os.geteuid() == 0:
        pytest.skip("the superuser may change every folder")
    run = Watched(desks(), tmp_path)
    folder = run.version.watch
    code = f"""
import signal
signal.signal(signal.SIGALRM, lambda *_: os._exit(87))
os.closerange(3, 256)
os.chmod({str(folder)!r}, 0)
signal.alarm(20)
for _ in range(50):
    open({NOBODYS!r}).read()
signal.alarm(0)
print(seen.whole(), seen._watch.whole)"""
    try:
        assert run.agent(code) == "False False\n"
    finally:
        os.chmod(folder, 0o700)


def test_nothing_is_written_once_a_line_is_lost(desks: Desks, tmp_path: Path) -> None:
    """One line could not be written. The list says nothing more, and the run has no version."""
    run = Watched(desks(), tmp_path)
    lines = run.agent("lines, real = [], os.write\ndef write(number, data):\n    lines.append(data)\n    return 0 if len(lines) == 1 else real(number, data)\n"
                      f"os.write = write\nopen({NOBODYS!r}).read()\nopen('desk/words.py').read()\nopen('prompts/greeting.md').read()\n"
                      "os.write = real\nprint(len(lines))")
    assert lines == "1\n" and run.ended() == NOT_READ


# --- whose an error is ----------------------------------------------------------------------------


@pytest.mark.parametrize("error", ["TimeoutError", "ConnectionError", "OSError"])
def test_an_error_of_pythons_own_class_raised_in_a_thread(desks: Desks, tmp_path: Path, error: str) -> None:
    """A library ends a thread's work by an error it has Python raise there, of one of Python's own
    classes. The system's own come with a number, and this one has none."""
    code = """
import ctypes, threading
ready, go, real, said = threading.Event(), threading.Event(), os.fstat, []
def paused(number):
    ready.set()
    go.wait(5)
    return real(number)
def work():
    try:
        open("notes/readme.txt").read()
    except ERROR:
        said.append("in time")
os.fstat = paused
one = threading.Thread(target=work)
one.start()
assert ready.wait(5)
ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(one.ident), ctypes.py_object(ERROR))
go.set()
one.join()
os.fstat = real
print(*said)""".replace("ERROR", error)
    run = Watched(desks(), tmp_path)
    assert run.agent(code) == "in time\n"
    assert run.ended()[1] is None


@pytest.mark.parametrize("error", ["TimeoutError(errno.ETIMEDOUT, 'the time is up')", "OSError(errno.ETIMEDOUT, 'the time is up')", "TimeoutError('the time is up')",
                                   "InterruptedError(errno.EINTR, 'the time is up')", "InterruptedError('the time is up')"])
@pytest.mark.parametrize("asked", ["readlink", "fstat", "write"])
def test_a_time_limit_is_the_agents_with_a_number_or_without(desks: Desks, tmp_path: Path, error: str, asked: str) -> None:
    """A signal's handler ends the work while the lab writes a file down. The agent's own code hears of
    it in place of its file, whatever the error's number."""
    code = f"""
import errno, signal
def expired(*_):
    raise {error}
signal.signal(signal.SIGUSR1, expired)
real, late = os.{asked}, []
def slowly(*given):
    if not late:
        late.append(1)
        signal.raise_signal(signal.SIGUSR1)
    return real(*given)
os.{asked} = slowly
try:
    open("prompts/greeting.md").read()
    said = "opened"
except (TimeoutError, InterruptedError):
    said = "in time"
os.{asked} = real
print(said, len(late), seen.whole())"""
    assert Watched(desks(), tmp_path).agent(code) == "in time 1 True\n"


def test_a_time_limit_as_the_watch_is_turned_on(desks: Desks, tmp_path: Path) -> None:
    """The conversation's time was up before it began, and it ends as it would without the watch."""
    before = """
import signal
from poisson_labs.harness import seen
def expired(*_):
    raise TimeoutError("the time is up")
signal.signal(signal.SIGUSR1, expired)
def alarm(event, args):
    if event == "open" and args[0] == os.environ[seen.FILES_VARIABLE]:
        signal.raise_signal(signal.SIGUSR1)
sys.addaudithook(alarm)
begin = seen.start
def start():
    try:
        begin()
    except TimeoutError as late:
        print(late)
        os._exit(0)
seen.start = start
"""
    before = before.replace("        os._exit(0)", "        sys.stdout.flush(); os._exit(0)")
    assert Watched(desks(), tmp_path).agent(before=before) == "the time is up\n"


# --- what an event was given ----------------------------------------------------------------------


def test_a_path_is_asked_for_once(desks: Desks, tmp_path: Path) -> None:
    """An object that says its path itself is asked by the library alone. The watch cannot tell which
    file it was, so the list is not whole."""
    code = """
import sqlite3
class Next:
    names = iter(["desk/first.db", "desk/second.db"])
    def __fspath__(self):
        return next(self.names)
for name in ("first", "second"):
    base = sqlite3.connect(f"desk/{name}.db")
    base.execute(f"create table if not exists {name} (x)")
    base.close()
base = sqlite3.connect(Next())
print(base.execute("select name from sqlite_master").fetchone()[0], next(Next.names))"""
    run = Watched(desks(), tmp_path)
    assert run.agent(code) == "first desk/second.db\n"
    assert run.ended() == NOT_READ


def test_a_path_object_and_an_entry_of_a_folder_are_read(desks: Desks, tmp_path: Path) -> None:
    code = "import pathlib\nheld = os.open({}, os.O_RDONLY)"
    for number, given in enumerate((f"pathlib.Path({NOBODYS!r})", "next(one for one in os.scandir('notes') if one.name == 'readme.txt')", f"{NOBODYS!r}.encode()")):
        assert ran(desks(), tmp_path / str(number), code.format(given)) == unnamed(NOBODYS), given


@pytest.mark.parametrize("call", ["sqlite3.connect(None)", "sqlite3.connect(5)", "sys.audit('sqlite3.connect')", "sys.audit('ctypes.dlopen', 5)",
                                  "sys.audit('import', 'x', 5, 1, 2, 3, 4)", "sys.audit('open', None, None, 0, 1, 2)", "sys.audit('open')", "open(None)"])
def test_what_is_no_path_names_no_file(desks: Desks, tmp_path: Path, call: str) -> None:
    code = f"import sqlite3\ntry:\n    {call}\nexcept TypeError:\n    pass"
    assert ran(desks(), tmp_path, code)[1] is None


@pytest.mark.parametrize("address", ["file:notes/readme.txt?mode=memory&mode=ro", "file:notes/readme.txt?mode=ro", "file:notes/readme%2Etxt", "file:{top}/notes/readme.txt#x",
                                     "file://localhost{top}/notes/readme.txt"])
def test_an_address_that_names_a_file_is_that_file(desks: Desks, tmp_path: Path, address: str) -> None:
    desk = desks()
    code = f"import sqlite3\nsqlite3.connect({address.format(top=desk.top.resolve())!r}, uri=True).close()"
    assert ran(desk, tmp_path / "run", code) == unnamed(NOBODYS)


def test_a_database_in_memory_is_no_file(desks: Desks, tmp_path: Path) -> None:
    assert ran(desks(), tmp_path, "import sqlite3\nfor at in (':memory:', '', 'file::memory:?cache=shared'):\n    sqlite3.connect(at, uri=True).close()")[1] is None


# --- a Python that is started anew ----------------------------------------------------------------


@pytest.mark.parametrize("how", ["spawn", "forkserver", "fork"])
def test_a_pool_of_processes(desks: Desks, tmp_path: Path, how: str) -> None:
    """A forked worker goes on with the watch. One that starts anew, as on a Mac when nobody chooses, has
    none: what it opened is not known."""
    desk = desks(files={"desk/work.py": "import multiprocessing\n\n\ndef read(path):\n    with open(path) as file:\n        return file.read()\n\n\n"
                                        "def pool(how, path):\n    with multiprocessing.get_context(how).Pool(1) as made:\n        return made.map(read, [path])\n"})
    run = Watched(desk, tmp_path)
    main = f"import desk.work\nsys.modules['__main__'].__spec__ = None\nprint(desk.work.pool({how!r}, {NOBODYS!r}), seen.whole())"
    more = {"PYTHONPATH": os.pathsep.join([str(desk.top), str(Path(__file__).resolve().parents[2] / "src")])}
    assert run.agent(main, **more) == f"['Nobody named this file.\\n'] {how == 'fork'}\n"
    assert run.ended() == (unnamed(NOBODYS) if how == "fork" else NOT_READ)


def test_multiprocessing_alone_costs_nothing(desks: Desks, tmp_path: Path) -> None:
    """Many a library imports it and starts nothing."""
    assert ran(desks(), tmp_path, "import multiprocessing, concurrent.futures\nmultiprocessing.get_context('spawn')\nmultiprocessing.get_context('fork').Queue()")[1] is None


# --- finders and bytecode -------------------------------------------------------------------------


def test_another_tools_finder_in_use_stays(desks: Desks, tmp_path: Path) -> None:
    """A tool put its own finder for a folder where Python keeps those in use, and in no list of hooks."""
    put(tmp_path, "plugins/addon.pysrc", "SAID = 42\n")
    folder = str(tmp_path / "plugins")
    before = (f"import importlib.machinery as machinery\nsys.path_importer_cache[{folder!r}] = machinery.FileFinder({folder!r}, (machinery.SourceFileLoader, ['.pysrc']))")
    assert Watched(desks(), tmp_path).agent("import addon; print(addon.SAID)", before=before, path=[tmp_path / "plugins"]) == "42\n"


_CHILD = """
import subprocess
print(subprocess.run([sys.executable, "-c", "import sys; print(sys.pycache_prefix, sys.dont_write_bytecode)"], capture_output=True, text=True).stdout.strip())
import package
print(package.__cached__, os.path.exists(package.__cached__))"""


@pytest.mark.parametrize("theirs", [False, True], ids=["as Python does", "a folder of the person's"])
def test_where_a_program_the_agent_starts_keeps_its_bytecode(desks: Desks, tmp_path: Path, theirs: bool) -> None:
    """It reads the bytecode there is and leaves none in the checkout. A folder the person had set stays
    theirs, for it and for the packages of the agent's own process, whose modules say where it is."""
    put(tmp_path, "packages/package.py", "SAID = 1\n")
    kept = tmp_path.resolve() / "kept"
    run = Watched(desks(), tmp_path)
    child, package = run.agent(_CHILD, path=[tmp_path.resolve() / "packages"], **({"PYTHONPYCACHEPREFIX": str(kept)} if theirs else {})).splitlines()
    assert child == (f"{kept} False" if theirs else "None True")
    at = f"{kept}{tmp_path.resolve()}/packages" if theirs else f"{tmp_path.resolve()}/packages/__pycache__"
    assert package.startswith(f"{at}/package.") and package.endswith(".pyc True")
    assert run.ended()[1] is None


@pytest.mark.parametrize("own", [None, "kept"], ids=["beside the file", "a folder of its own"])
def test_a_module_from_bytecode_the_agent_had_saved(desks: Desks, tmp_path: Path, own: str | None) -> None:
    """The agent has Python keep its bytecode from one run to the next. The import opens the saved file
    alone, and the file that was made from counts as used."""
    desk = desks(files={"notes/again.py": "SAID = 1\n", ".gitignore": "__pycache__/\n"})
    code = f"sys.pycache_prefix = {own and str(tmp_path.resolve() / own)!r}\nimport notes.again"
    subprocess.run([sys.executable, "-c", f"import sys\nsys.dont_write_bytecode = False\n{code}"], cwd=desk.folder, check=True)
    assert len([*(tmp_path / "kept").rglob("again.*.pyc"), *desk.top.rglob("again.*.pyc")]) == 1
    assert ran(desk, tmp_path, code) == unnamed("notes/again.py")


_STARTS = """import multiprocessing

{loaded}


def child(out):
    with open("notes/readme.txt") as file:
        out.send(file.read())


def start(how):
    here, there = multiprocessing.get_context(how).Pipe()
    one = multiprocessing.get_context(how).Process(target=child, args=(there,))
    one.start()
    said = here.recv()
    one.join(20)
    return said
"""
#: Ways the module that starts a Python is there before the watch could hear it imported.
_LOADED = {"by a from": "from multiprocessing import popen_spawn_posix, popen_forkserver", "by importlib": "import importlib\nimportlib.import_module('multiprocessing.popen_spawn_posix')\nimportlib.import_module('multiprocessing.popen_forkserver')",
           "before the watch": "", "as it starts": ""}


@pytest.mark.parametrize("loaded", _LOADED)
@pytest.mark.parametrize("how", ["spawn", "forkserver"])
def test_a_python_started_anew_costs_the_version_however_its_module_was_loaded(desks: Desks, tmp_path: Path, how: str, loaded: str) -> None:
    desk = desks(files={"desk/work.py": _STARTS.format(loaded=_LOADED[loaded])})
    run = Watched(desk, tmp_path)
    before = "import multiprocessing.popen_spawn_posix, multiprocessing.popen_forkserver" if loaded == "before the watch" else ""
    code = f"import desk.work\nsys.modules['__main__'].__spec__ = None\nprint(seen.whole(), repr(desk.work.start({how!r})), seen.whole())"
    more = {"PYTHONPATH": os.pathsep.join([str(desk.top), str(Path(__file__).resolve().parents[2] / "src")])}
    assert run.agent(code, before=before, **more) == "True 'Nobody named this file.\\n' False\n"
    assert run.ended() == NOT_READ


@pytest.mark.parametrize("loaded", ["import multiprocessing.popen_spawn_posix, multiprocessing.popen_forkserver", "from multiprocessing import popen_spawn_posix",
                                    "import importlib; importlib.import_module('multiprocessing.popen_forkserver')",
                                    "import multiprocessing; multiprocessing.get_context('spawn').Lock(); multiprocessing.get_context('spawn').Queue()"])
def test_a_module_that_could_start_one_costs_nothing(desks: Desks, tmp_path: Path, loaded: str) -> None:
    """A library loads what it may need, and starts nothing."""
    assert ran(desks(), tmp_path, loaded)[1] is None
