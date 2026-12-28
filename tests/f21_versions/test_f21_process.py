"""The watch in the agent's process: what follows when its list is not whole, that nobody else's code
is run or kept from running by it, and which bytecode a module is run from. No server is started."""

from __future__ import annotations

import os
import py_compile
import shutil
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import f21_repos as repos
import pytest
from f21_repos import NOBODYS, put
from f21_watched import NO_WORD, WHOLE, Watched, ran

from poisson_labs.runs import _arms as arms
from poisson_labs.runs import _identity as identities

Desks = Callable[..., Any]
#: Nothing more can be written to any file: the disk is full, or the person is at a limit of theirs.
FULL = "import resource; resource.setrlimit(resource.RLIMIT_FSIZE, (0, resource.getrlimit(resource.RLIMIT_FSIZE)[1]))"
NOT_READ = (None, "files_not_read", None)


# --- a list that is not whole ---------------------------------------------------------------------


@pytest.mark.parametrize("code", [f"{FULL}\nopen({NOBODYS!r}).read()",
                                  f"{FULL}\nif not os.fork():\n    open({NOBODYS!r}).read()\n    os._exit(0)\nos.wait()",
                                  f"os.chdir('notes'); import shutil, tempfile\ngone = tempfile.mkdtemp(); os.chdir(gone); os.rmdir(gone)\n"
                                  f"at = os.open({str(NOBODYS)!r}, os.O_RDONLY) if os.path.exists({NOBODYS!r}) else None\ntry:\n    open('x')\nexcept OSError:\n    pass"],
                         ids=["no room for the line", "no room in a forked child", "no folder to count the name from"])
def test_a_list_that_is_not_whole_costs_the_version(desks: Desks, tmp_path: Path, code: str) -> None:
    """The conversation may then end in an error, and give no row that says so. The other rows of the
    run cannot speak for it."""
    desk = desks()
    run = Watched(desk, tmp_path)
    run.agent()
    run.agent(code)
    assert run.ended(WHOLE, NO_WORD) == NOT_READ


@pytest.mark.parametrize("before", ["import resource; resource.setrlimit(resource.RLIMIT_NOFILE, (3, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))",
                                    "sys.addaudithook(lambda event, args: (_ for _ in ()).throw(RuntimeError('no')) if event == 'sys.addaudithook' else None)",
                                    "os.chmod(os.environ['POISSON_LABS_FILES'], 0)"],
                         ids=["too many files open", "a hook refused", "a list it may not open"])
def test_a_process_with_no_watch_costs_the_version(desks: Desks, tmp_path: Path, before: str) -> None:
    """A process whose watch could not be turned on has no list at all, and its conversation may end in
    an error."""
    if "chmod" in before and os.geteuid() == 0:
        pytest.skip("the superuser may open every file")
    desk = desks()
    run = Watched(desk, tmp_path)
    run.agent()
    # The limit is lifted again once the watch has been tried, or the agent itself could not start.
    again = "\nimport resource; resource.setrlimit(resource.RLIMIT_NOFILE, (256, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))" if "NOFILE" in before else ""
    run.agent(f"open({NOBODYS!r}).read()", before=f"from poisson_labs.harness import seen\n{before}\nseen.start()\nseen.start = lambda: None{again}")
    assert run.ended(WHOLE, NO_WORD) == NOT_READ


def test_a_list_that_cannot_be_taken_away_says_so(desks: Desks, tmp_path: Path) -> None:
    """The run's file is in a folder the agent may no longer change, and the disk is full. Once there is
    room again the next file says that one was missed."""
    if os.geteuid() == 0:
        pytest.skip("the superuser may change every folder")
    desk = desks()
    run = Watched(desk, tmp_path)
    run.agent()
    folder = run.version.watch
    run.agent(f"import resource\nlimit = resource.getrlimit(resource.RLIMIT_FSIZE)\nos.chmod({str(folder)!r}, 0o500)\n"
              f"resource.setrlimit(resource.RLIMIT_FSIZE, (0, limit[1]))\nopen({NOBODYS!r}).read()\n"
              "resource.setrlimit(resource.RLIMIT_FSIZE, limit)\nopen('desk/words.py').read()")
    assert '{"lost": true}' in (folder / "files").read_text(encoding="ascii")
    os.chmod(folder, 0o700)
    assert run.ended(WHOLE, NO_WORD) == NOT_READ


def test_an_error_alone_costs_nothing(desks: Desks, tmp_path: Path) -> None:
    """A conversation that ended in an error, or at its time limit, with every line written."""
    desk = desks()
    run = Watched(desk, tmp_path)
    run.agent()
    run.agent("open('desk/words.py').read()")
    digest, reason, _ = run.ended(WHOLE, NO_WORD)
    assert digest is not None, reason


# --- nobody else's code ---------------------------------------------------------------------------

_LAZY = """
import importlib.util
spec = importlib.util.spec_from_file_location("lazy", {file!r})
spec.loader = importlib.util.LazyLoader(spec.loader)
lazy = importlib.util.module_from_spec(spec)
sys.modules["lazy"] = lazy
spec.loader.exec_module(lazy)
"""
_LOUD = """
import types
class Loud(types.ModuleType):
    def __getattribute__(self, name):
        raise RuntimeError("asked for " + name)
class Proxy:
    @property
    def __dict__(self):
        raise RuntimeError("asked for a dictionary")
    @property
    def __class__(self):
        raise RuntimeError("asked for a class")
    def __getattr__(self, name):
        raise RuntimeError("asked for " + name)
class Name(str):
    def __contains__(self, one):
        raise RuntimeError("a name that is no plain text")
sys.modules.update(loud=Loud("loud"), proxy=Proxy(), nothing=None)
named = types.ModuleType("named")
named.__file__ = Name("x.py")
sys.modules["named"] = named
"""


@pytest.mark.parametrize("before", ["lazy", "loud"])
def test_turning_the_watch_on_runs_nobody_elses_code(desks: Desks, tmp_path: Path, before: str) -> None:
    """A module that is loaded when it is first used, and an object that answers for one, are left
    alone: looking at them could run code, and stop the agent before it began."""
    file = put(tmp_path, "outside/lazy.py", "raise RuntimeError('an optional backend is not installed')\n")
    run = Watched(desks(), tmp_path)
    run.agent(before=_LAZY.format(file=str(file)) if before == "lazy" else _LOUD)
    assert run.ended()[1] is None


@pytest.mark.parametrize("fault", ["os.open", "os.readlink", "importlib.machinery.FileFinder.path_hook"])
def test_nothing_comes_out_of_the_watch(desks: Desks, tmp_path: Path, fault: str) -> None:
    """Whatever goes wrong as the watch is turned on, the agent runs, and the run has no version."""
    run = Watched(desks(), tmp_path)
    before = (f"import importlib.machinery\nfrom poisson_labs.harness import seen\nreal = {fault}\ndef bad(*args, **how):\n    raise MemoryError('no more')\n"
              f"{fault} = bad\nseen.start()\nseen.entry_from('sys')\n{fault} = real\nassert not seen.whole()")
    assert run.agent("print(desk.app.answer('say hello'))", before=before) == "hello\n"
    assert run.ended() == NOT_READ


_THEIR_LIMIT = """
import signal
class Late(Exception):
    pass
def ring(*_):
    raise {error}
signal.signal(signal.SIGUSR1, ring)
real, rung = {step}, []
def slow(*args, **how):
    # The agent's own time is up while the watch is at this step.
    if not rung:
        rung.append(1)
        signal.raise_signal(signal.SIGUSR1)
    return real(*args, **how)
{before}
{step} = slow
try:
    open("desk/new.txt").read()
except {error} as late:
    assert not isinstance(late, OSError) or late.errno is None
    print("in time")
{step} = real
assert rung
"""


@pytest.mark.parametrize("error", ["Late", "TimeoutError", "ValueError"])
@pytest.mark.parametrize("step", ["os.readlink", "os.fstat", "os.write", "json.dumps"])
def test_an_agents_own_time_limit_reaches_it(desks: Desks, tmp_path: Path, step: str, error: str) -> None:
    """An agent may end its own work by a signal whose handler raises. Python runs the handler wherever
    the process is, in the watch too, and what it raises is the agent's. The file was not opened, so
    the list is whole."""
    run = Watched(desks(files={"desk/new.txt": "made up\n"}), tmp_path)
    assert run.agent("import json" + _THEIR_LIMIT.format(step=step, error=error, before="") + "print(seen.whole())") == "in time\nTrue\n"
    assert run.ended()[1] is None


def test_a_time_limit_of_a_thread_reaches_it(desks: Desks, tmp_path: Path) -> None:
    """A library may end a thread's work by an error of its own that it has Python raise there."""
    run = Watched(desks(), tmp_path)
    code = """
import ctypes, threading, time
class Late(Exception):
    pass
def work(got):
    try:
        while True:
            open("desk/words.py").read()
    except Late:
        got.append(1)
for _ in range(40):
    got = []
    one = threading.Thread(target=work, args=(got,), daemon=True)
    one.start()
    time.sleep(0.002)
    ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(one.ident), ctypes.py_object(Late))
    one.join(5)
    assert got and not one.is_alive(), "the thread was not ended"
print(seen.whole())"""
    assert run.agent(code) == "True\n"
    assert run.ended()[1] is None


def test_a_time_limit_while_a_list_is_lost(desks: Desks, tmp_path: Path) -> None:
    """The agent's own limit is reached just as its list is taken away: the agent is told, and the list
    is taken away with the next file."""
    run = Watched(desks(files={"desk/new.txt": "made up\n"}), tmp_path)
    before = "watch = seen._watch.record\nreal_write = os.write\nos.write = lambda *_: 0"
    said = run.agent(_THEIR_LIMIT.format(step="os.unlink", error="Late", before=before) + "os.write = real_write\nopen('desk/app.py').read()\nprint(os.path.exists(watch))")
    assert said == "in time\nFalse\n"
    assert run.ended() == NOT_READ


# --- the import system ----------------------------------------------------------------------------

_THEIR_HOOK = """
import importlib.machinery as machinery
class Theirs(machinery.SourceFileLoader):
    def exec_module(self, module):
        super().exec_module(module)
        module.LOADED_BY = "theirs"
def take():
    # As beartype's: made of Python's own hook, and put in front of it.
    kind = "FileFinder.path_hook.<locals>.path_hook_for_FileFinder"
    at = next(n for n, hook in enumerate(sys.path_hooks) if getattr(hook, "__qualname__", "") == kind)
    held = dict(zip(sys.path_hooks[at].__code__.co_freevars, (cell.cell_contents for cell in sys.path_hooks[at].__closure__)))
    details = [(Theirs, names) if names == machinery.SOURCE_SUFFIXES else (loader, names) for loader, names in held["loader_details"]]
    assert any(loader is Theirs for loader, _ in details)
    sys.path_hooks.insert(at, machinery.FileFinder.path_hook(*details))
    sys.path_importer_cache.clear()
"""


@pytest.mark.parametrize("when", ["before the watch", "after it"])
def test_another_tools_import_hook_goes_first(desks: Desks, tmp_path: Path, when: str) -> None:
    """A tool that checks or rewrites the modules it loads does so with the watch as without it, for a
    module of the checkout and for one that is not."""
    put(tmp_path, "packages/theirs.py", "SAID = 1\n")
    desk = desks(files={"desk/late.py": "SAID = 2\n"})
    code = ("import theirs, desk.late\nprint(getattr(theirs, 'LOADED_BY', None), getattr(desk.late, 'LOADED_BY', None))")
    hook = {"before the watch": (_THEIR_HOOK + "take()", ""), "after it": (_THEIR_HOOK, "take()\n")}[when]
    run = Watched(desk, tmp_path)
    assert run.agent(hook[1] + code, before=hook[0], path=[tmp_path / "packages"]) == "theirs theirs\n"
    assert run.ended()[1] is None
    assert not list(desk.top.rglob("*.pyc"))


def test_a_finder_for_other_files_is_not_displaced(desks: Desks, tmp_path: Path) -> None:
    """A folder another tool's finder claims stays its, and so does a zip file."""
    put(tmp_path, "extras/plugin.pysrc", "SAID = 42\n")
    with zipfile.ZipFile(tmp_path / "packed.zip", "w") as out:
        out.writestr("packed.py", "SAID = 43\n")
    before = ("import importlib.machinery as machinery\n"
              "def extras(path):\n"
              f"    if path != {str(tmp_path / 'extras')!r}:\n"
              "        raise ImportError('no folder of these', path=path)\n"
              "    return machinery.FileFinder(path, (machinery.SourceFileLoader, ['.pysrc']))\n"
              "sys.path_hooks.insert(0, extras)")
    run = Watched(desks(), tmp_path)
    said = run.agent("import plugin, packed; print(plugin.SAID, packed.SAID)", before=before, path=[tmp_path / "extras", tmp_path / "packed.zip"])
    assert said == "42 43\n" and run.ended()[1] is None


def test_the_watch_adds_no_hook_of_its_own(desks: Desks, tmp_path: Path) -> None:
    """The lab's finder stands where Python's own stood."""
    before = "hooks = list(sys.path_hooks)"
    code = "print(len(hooks) == len(sys.path_hooks), [one is other for one, other in zip(hooks, sys.path_hooks)])"
    assert Watched(desks(), tmp_path).agent(code, before=before) == "True [True, False]\n"


# --- saved bytecode -------------------------------------------------------------------------------


def _stale(file: Path) -> None:
    """Bytecode beside a file, of other source, with the time and size of the file's own."""
    now = file.read_text(encoding="utf-8")
    file.write_text(now.replace("source", "stale!"), encoding="utf-8")
    os.utime(file, (1_700_000_000, 1_700_000_000))
    assert py_compile.compile(str(file))
    file.write_text(now, encoding="utf-8")
    os.utime(file, (1_700_000_000, 1_700_000_000))


@pytest.mark.parametrize("how", ["a linked file", "a linked folder", "a link in the checkout's own environment"])
def test_a_module_of_the_checkout_runs_from_its_source_wherever_it_is_found(desks: Desks, tmp_path: Path, how: str) -> None:
    """Python keeps a module's bytecode beside the name it found it by. For a file of the checkout
    found through a link, that is somewhere else, and may be of what the file held before."""
    desk = desks(files={"desk/plugin.py": "SAID = 'source'\n"})
    site = desk.top / "ignored/env/lib" if "environment" in how else tmp_path / "site"
    site.mkdir(parents=True)
    if how == "a linked folder":
        (site / "linked").symlink_to(desk.top / "desk")
        path, file = site / "linked", site / "linked/plugin.py"
    else:
        (site / "plugin.py").symlink_to(desk.top / "desk/plugin.py")
        path, file = site, site / "plugin.py"
    _stale(file)
    before = f"import sys; sys.prefix = {str(desk.top / 'ignored/env')!r}" if "environment" in how else ""
    run = Watched(desk, tmp_path)
    assert run.agent("import plugin; print(plugin.SAID)", before=before, path=[path]) == "source\n"
    assert run.ended()[1] is None


def test_an_environment_reached_by_a_link_keeps_its_bytecode(desks: Desks, tmp_path: Path) -> None:
    """An installed package is run from the bytecode beside it also where `.venv` is a link of the
    checkout, or a package's files are links into a store. To compile them all again would slow every
    run."""
    desk = desks(files={".gitignore": "ignored/\n.venv\n"})
    lib, store = tmp_path / "envs/one/lib", tmp_path / "store"
    put(store, "package.py", "SAID = 'source'\n")
    lib.mkdir(parents=True)
    (lib / "package.py").symlink_to(store / "package.py")
    (desk.top / ".venv").symlink_to(tmp_path / "envs/one")
    _stale(lib / "package.py")
    run = Watched(desk, tmp_path)
    before = f"import sys; sys.prefix = {str(desk.top / '.venv')!r}"
    assert run.agent("import package; print(package.SAID)", before=before, path=[desk.top / ".venv/lib"]) == "stale!\n"


def test_packages_already_in_use_keep_their_bytecode(desks: Desks, tmp_path: Path) -> None:
    """The lab itself is imported from the folder the agent's packages are in, before the watch is on."""
    for name in ("first", "second"):
        _stale(put(tmp_path, f"packages/{name}.py", f"SAID = '{name} source'\n"))
    run = Watched(desks(), tmp_path)
    before = f"sys.path.insert(0, {str(tmp_path / 'packages')!r}); import first"
    assert run.agent("import second; print(second.SAID)", before=before) == "second stale!\n"


def test_a_link_out_of_the_checkout_leaves_nothing_in_it(desks: Desks, tmp_path: Path) -> None:
    """The bytecode of a module the checkout only links to would be kept beside the link."""
    put(tmp_path, "outside/vendor.py", "SAID = 1\n")
    desk = desks()
    (desk.top / "desk/vendor.py").symlink_to(tmp_path / "outside/vendor.py")
    run = Watched(desk, tmp_path)
    run.agent("import desk.vendor")
    assert run.ended()[1] is None
    assert not list(desk.top.rglob("*.pyc")) and not list((tmp_path / "outside").rglob("*.pyc"))


# --- nothing is left in the checkout --------------------------------------------------------------


@pytest.mark.parametrize("why", ["a version", "repo_unknown", "files_not_read", "a commit's copy"])
def test_a_run_leaves_no_bytecode_in_a_git_checkout(desks: Desks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, why: str) -> None:
    """With a version to lose or without one."""
    desk, how = desks(here=None if why == "repo_unknown" else repos.REPO), {}
    if why == "repo_unknown":
        desk.doc["depends"]["other"] = {"kind": "service", "repo": "another", "paths": ["etc"]}
        desk.write()
    elif why == "files_not_read":
        monkeypatch.setattr(identities, "read", lambda *args, **more: 1 / 0)
    elif why == "a commit's copy":
        desk.doc["depends"]["other"] = {"kind": "service", "repo": "another", "paths": ["etc"]}
        desk.register(None)
        desk.write()
        sha = desk.commit()
        assert arms.export(desk.folder, sha, tmp_path / "copy")
        how = {"commit": sha, "export": tmp_path / "copy"}
    run = Watched(desk, tmp_path, **how)
    assert run.agent("print(desk.app.answer('say hello'), sys.dont_write_bytecode)") == "hello False\n"
    assert run.ended()[1] == (None if why == "a version" else "repo_unknown" if why == "a commit's copy" else why)
    assert not list(desk.top.rglob("*.pyc")) and not list((tmp_path / "copy").rglob("*.pyc"))
    assert not list((tmp_path / "job").glob(".watch-*"))


def test_outside_a_git_checkout_python_does_as_it_does(desks: Desks, tmp_path: Path) -> None:
    desk = desks()
    shutil.rmtree(desk.top / ".git")
    run = Watched(desk, tmp_path)
    assert run.version.environ() == {}
    run.agent()
    assert run.ended()[1] == "not_a_checkout"
    assert list((desk.top / "desk/__pycache__").glob("words.*.pyc"))


def test_a_run_that_reads_its_own_files_has_a_version(desks: Desks, tmp_path: Path) -> None:
    """What the tests of this file rest on: with nothing in the way the run has a version, and a file
    nobody named costs it."""
    desk = desks()
    digest, reason, _ = ran(desk, tmp_path / "one", "open('desk/words.py').read()")
    assert digest is not None, reason
    assert ran(desk, tmp_path / "two", f"open({NOBODYS!r}).read()")[1] == "files_not_named"
