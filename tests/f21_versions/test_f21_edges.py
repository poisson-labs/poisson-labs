"""Agent versions at their edges: a recorded checkout whose entry is somewhere else, tables that
hold nothing of the agent's, another system's own lab folder, a table the lab does not read, two runs
measured alike, files a process loads by other ways than an open, saved bytecode, and
many files."""

from __future__ import annotations

import json
import py_compile
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import f21_repos as repos
import f21_rules as rules
import pytest
from f21_engine import identity, said
from f21_world import kept, none_for
from f21_world import said as record_said

from poisson_labs.harness import seen
from poisson_labs.harness import setup as loader
from poisson_labs.server import _measured as measured
from poisson_labs.server import _versions as versions

Desks = Callable[..., Any]


# --- a checkout with a recorded name --------------------------------------------------------------


@pytest.mark.parametrize("here", [None, repos.REPO])
def test_no_version_where_the_entry_is_not_in_the_checkout(desks: Desks, tmp_path: Path, here: str | None) -> None:
    """A folder whose entry is imported from somewhere else has no version, also when a person said
    which repository it is: the code that runs is in no file git lists here."""
    desk = desks(here=here)
    assert isinstance(said(desk.folder), dict)
    outside = tmp_path / "elsewhere"
    repos.put(outside, "bot/app.py", "def answer(message):\n    return 'ok'\n")
    desk.doc["entry"].update(target="bot.app:answer", pythonpath=[str(outside)])
    desk.write()
    assert said(desk.folder) == "repo_unknown"


# --- what a table without the agent's keys adds ---------------------------------------------------


@pytest.mark.parametrize("table", [{"conversation": {}}, {"conversation": {"horizon": 3, "simuser_model": repos.MODEL}}, {"agent": {}},
                                   {"agent": {"note": "made up"}}])
def test_a_table_with_none_of_the_agents_keys_adds_nothing(desks: Desks, table: dict[str, Any]) -> None:
    """A table that holds none of the keys the version reads leaves the version as it was."""
    desk = desks()
    before = identity(desk.folder)
    desk.doc.update(table)
    desk.write()
    assert identity(desk.folder) == before


@pytest.mark.parametrize("held", [{"note": "made up"}, {"extra": {"kind": "service", "on": True, "n": [1, 2]}}, {}])
def test_the_audit_table_loads_and_is_not_read(desks: Desks, held: dict[str, Any]) -> None:
    """A setup with an `[audit]` table loads whatever is in it, as the same setup does without, and
    is the same agent."""
    desk = desks()
    before, plain = identity(desk.folder), loader.load_document(desk.doc, desk.folder / "poisson.toml", repo=desk.folder)
    desk.doc["audit"] = held
    desk.write()
    assert loader.load_document(desk.doc, desk.folder / "poisson.toml", repo=desk.folder) == plain
    assert identity(desk.folder) == before


# --- another system's lab folder ------------------------------------------------------------------


def _with_a_neighbour(desk: Any) -> Path:
    """Another folder's `.poisson/` in the same repository, one file of it tracked."""
    file = repos.put(desk.top, "other/.poisson/lab/registration.json", "{}\n")
    repos.git(desk.top, "add", "-f", "other/.poisson/lab/registration.json")
    desk.commit("a neighbour")
    return file


def test_another_folders_lab_files_are_no_code(desks: Desks) -> None:
    """The lab writes in a neighbour's `.poisson/` as it does in the system's own, so what changes
    there is not another agent, also where the agent's code is the whole repository."""
    desk = desks()
    desk.agent["paths"] = []
    desk.write()
    file = _with_a_neighbour(desk)
    before = identity(desk.folder)
    file.write_text('{"here": "help-desk"}\n', encoding="utf-8")
    assert identity(desk.folder) == before


@pytest.mark.parametrize("path", ["other/.poisson", "other/.poisson/lab", "other/.poisson/lab/registration.json"])
def test_another_folders_lab_files_are_code_when_a_part_names_them(desks: Desks, path: str) -> None:
    desk = desks()
    file = _with_a_neighbour(desk)
    desk.names(path)
    before = identity(desk.folder)
    file.write_text('{"here": "help-desk"}\n', encoding="utf-8")
    after = identity(desk.folder)
    assert rules.moved(before, after) == {"code"}


def test_an_agent_that_reads_another_folders_lab_files_says_so(worlds: Any) -> None:
    """Left out of the version is not the same as looked over: a run that opens one has none until
    a part names it."""
    name = "other/.poisson/lab/registration.json"
    world = worlds(steps={"one": f"read {name}"})
    _with_a_neighbour(world.desk)
    assert record_said(world.smoke()) == none_for("files_not_named", name)
    world.change(lambda doc: world.desk.agent["paths"].append("other/.poisson"))
    kept(world, world.smoke())


# --- files that are loaded and not opened ---------------------------------------------------------


def _watched(tmp_path: Path, code: str, *, before: str = "", **more: str) -> list[dict[str, Any]]:
    """The lines a process writes that runs `before`, turns the watch on for `tmp_path/top` and
    runs `code`. `more` is what else is in its environment."""
    record = tmp_path / "files"
    record.touch()
    src = str(Path(seen.__file__).parents[2])
    done = subprocess.run([sys.executable, "-c", f"from poisson_labs.harness import seen\n{before}\nseen.start()\n{code}\nassert seen.whole()"], cwd=tmp_path,
                          env={"PYTHONPATH": src, seen.FILES_VARIABLE: str(record), seen.TOP_VARIABLE: str(tmp_path / "top"), "PATH": "/usr/bin:/bin", **more},
                          capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return [json.loads(line) for line in record.read_text(encoding="ascii").splitlines()]


def _library(tmp_path: Path) -> Path:
    """A compiled extension module of an installed package, put in the checkout."""
    from pydantic_core import _pydantic_core as made

    (tmp_path / "top").mkdir()
    file = tmp_path / "top" / Path(made.__file__).name
    file.write_bytes(Path(made.__file__).read_bytes())
    return file


@pytest.mark.parametrize("how", ["import sys; sys.path[:0] = ['top', {packages!r}]; import _pydantic_core", "import ctypes; ctypes.CDLL({name!r})"])
def test_a_compiled_library_is_seen(tmp_path: Path, how: str) -> None:
    """A module or a library of compiled code raises no `open`, and is seen all the same."""
    import typing_extensions

    file, packages = _library(tmp_path), str(Path(typing_extensions.__file__).parent)
    assert {"read": file.name} in _watched(tmp_path, how.format(name=str(file), packages=packages))


def test_a_file_seen_after_its_number_was_taken(tmp_path: Path) -> None:
    """An agent that closes every open file and opens its own still has its files written down, and
    nothing of the lab's in them."""
    for name in ("a.txt", "b.txt"):
        repos.put(tmp_path, f"top/{name}", "held\n")
    lines = _watched(tmp_path, "import os\nos.closerange(3, 64)\nout = open('out.txt', 'w')\nmore = [open('top/a.txt') for _ in range(9)]\n"
                               "open('top/b.txt').read()\nout.close()")
    assert {"read": "a.txt"} in lines and {"read": "b.txt"} in lines
    assert (tmp_path / "out.txt").read_text(encoding="utf-8") == ""


def test_a_library_by_name_alone_is_no_file() -> None:
    assert seen._loaded("libc.so.6") is None and seen._loaded(None) is None


# --- saved bytecode -------------------------------------------------------------------------------


def _saved(folder: Path, name: str) -> Path:
    """A module whose saved bytecode says something else than its source, and is taken unchecked."""
    file = repos.put(folder, f"{name}.py", "SAID = 'saved'\n")
    kept_at = py_compile.compile(str(file), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
    file.write_text("SAID = 'source'\n", encoding="utf-8")
    assert kept_at is not None
    return Path(kept_at)


def test_only_the_checkouts_modules_are_compiled_again(tmp_path: Path) -> None:
    """A module of the checkout runs from its source, and its bytecode goes to the job's folder. An
    installed package runs from the bytecode beside it, also where the environment lies in the
    checkout, and a package with none gets it there, as in any Python."""
    folders = {"mine": tmp_path / "top", "theirs": tmp_path / "packages", "inside": tmp_path / "top/venv/lib"}
    beside = {name: _saved(folder, name) for name, folder in folders.items()}
    held = {name: file.read_bytes() for name, file in beside.items()}
    repos.put(tmp_path, "packages/fresh.py", "SAID = 'source'\n")
    (tmp_path / "bytecode").mkdir()
    code = (f"import sys\nsys.path[:0] = {[str(one) for one in folders.values()]!r}\nimport fresh, inside, mine, theirs\n"
            "assert (mine.SAID, theirs.SAID, inside.SAID, fresh.SAID) == ('source', 'saved', 'saved', 'source')")
    _watched(tmp_path, code, before="import sys; sys.prefix = 'top/venv'", **{seen.BYTECODE_VARIABLE: str(tmp_path / "bytecode")})
    assert [file.name.partition(".")[0] for file in (tmp_path / "bytecode").rglob("*.pyc")] == ["mine"]
    assert {name: file.read_bytes() for name, file in beside.items()} == held
    assert [file.name.partition(".")[0] for file in (tmp_path / "packages/__pycache__").iterdir() if file.name.startswith("fresh")] == ["fresh"]


# --- many files -----------------------------------------------------------------------------------


def test_one_file_among_many_is_told_apart(desks: Desks, tmp_path: Path) -> None:
    """Many files are read several at once. The version is the one the rules give, the files edited
    while a run goes on are named, and one that cannot be read leaves the folder with none."""
    desk, spec = desks(), repos.put(tmp_path, "job/spec.toml", '[axes.scenario]\ntype = "categorical"\nvalues = ["one"]\n')
    made = [f"desk/many/m{n:03}.py" for n in range(403)]
    for path in made:
        repos.put(desk.top, path, f"NAME = {path!r}\n")
    assert identity(desk.folder) == rules.expected(desk.top, desk.doc, (*repos.CODE, *made), (repos.PROMPT,))
    version = measured.Version.at_start(desk.folder, desk.folder / "poisson.toml", commit=None, export=None, model=None, spec=spec,
                                        watch=tmp_path / "job/.watch-run")
    (version.watch / "files").write_text('{"entry": "desk/app.py"}\n', encoding="ascii")
    repos.put(desk.top, made[398], "NAME = 'edited'\n")
    (desk.top / made[1]).unlink()
    ended = version.at_end([{"meta": {"lab": {"files_seen": True}}}])
    assert ended == {"agent_version": None, "not_versioned": "version_changed", "not_versioned_files": {"count": 2, "first": [made[1], made[398]]}}
    (desk.top / made[202]).chmod(0)
    assert said(desk.folder) == "files_not_read"


# --- what a job leaves ----------------------------------------------------------------------------


def test_a_watch_the_server_stopped_under_is_removed(worlds: Any) -> None:
    """A server that went from under a run leaves its watch in the job's folder. The next one takes
    it away as it ends the job."""
    world = worlds()
    folder = world.home / "jobs" / world.smoke()["name"]
    held = json.loads((folder / "job.json").read_text(encoding="utf-8"))
    assert not list(folder.glob(".watch-*"))
    held["job"]["status"] = "running"
    (folder / "job.json").write_text(json.dumps(held), encoding="utf-8")
    repos.put(folder, ".watch-run/bytecode/x.pyc", "")
    world.backend.restart()
    assert not list(folder.glob(".watch-*"))
    assert json.loads((folder / "job.json").read_text(encoding="utf-8"))["job"]["status"] == "failed"


# --- whose code ran -------------------------------------------------------------------------------


def test_a_commits_run_that_used_the_persons_own_files_has_no_version(worlds: Any) -> None:
    """A run of a commit runs a copy of it. One whose agent reads the same file in the person's own
    folder, by its whole path, ran neither the commit nor the folder."""
    world = worlds(saves=True)
    world.says(one=f"read {world.top / 'desk/words.py'}")
    kept(world, world.full_run(["one"]))
    job = world.job_of("compare", arm={"kind": "ref", "ref": world.desk.head()}, scenarios=["one"])
    (record,) = [one for one in world.records(job["name"]) if one["role"] == "arm"]
    assert record_said(record) == none_for("files_not_read")


def test_a_run_whose_entry_was_never_loaded_has_no_version(desks: Desks, tmp_path: Path) -> None:
    """Conversations may come back from a process that failed before it had the agent. Which agent
    that was is not known."""
    desk, spec = desks(), repos.put(tmp_path, "job/spec.toml", '[axes.scenario]\ntype = "categorical"\nvalues = ["one"]\n')
    ended = []
    for lines in ('{"read": "desk/app.py"}\n', '{"read": "desk/app.py"}\n{"entry": "desk/app.py"}\n', '{"entry": ""}\n'):
        version = measured.Version.at_start(desk.folder, desk.folder / "poisson.toml", commit=None, export=None, model=None, spec=spec,
                                            watch=tmp_path / "job/.watch-run")
        (version.watch / "files").write_text(lines, encoding="ascii")
        ended.append(version.at_end([{"meta": {"lab": {"files_seen": True}}}])["not_versioned"])
    assert ended == ["files_not_read", None, "files_not_read"]


# --- two runs measured alike ----------------------------------------------------------------------


def _run_of(repeats: dict[str, int], scenarios: dict[str, str | None]) -> dict[str, Any]:
    return {"repeats": repeats, "agent_version": {"measured_with": {"rules": "a" * 64, "scenarios": scenarios}}}


def test_only_a_scenario_both_runs_had_can_leave_them_not_known_alike() -> None:
    """A scenario that one run alone simulated says nothing of the two, also when its files could
    not be read. One both simulated has to be known in each."""
    one, other = "b" * 64, "c" * 64
    whole = _run_of({"one": 1}, {"one": one})
    assert versions.measured_alike(whole, _run_of({"one": 1, "two": 1}, {"one": one, "two": None})) == (True, None)
    assert versions.measured_alike(whole, _run_of({"one": 1, "two": 1}, {"one": other, "two": None})) == (False, {"rules": True, "scenarios_edited": 1})
    assert versions.measured_alike(whole, _run_of({"one": 1}, {"one": None})) == (None, None)
    assert versions.measured_alike(whole, _run_of({"one": 1, "two": 1}, {"one": one})) == (None, None)
