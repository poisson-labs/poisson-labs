"""An environment that lies in the repository. What is installed in it is no file of the agent's,
also where git lists it: not in the version, not in what changed, not in what a run is seen to use.

`python -m venv` on Python 3.11 and 3.12 tells git nothing of the folder it makes, so git lists all
of it until its person writes an ignore file.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import f21_repos as repos
import f21_rules as rules
import pytest
from f21_repos import CODE, PROMPT, put
from f21_watched import Watched, ran, unnamed
from f21_world import kept
from f21_world import said as record_said

from poisson_labs import downstream, look
from poisson_labs.runs import _arms as arms
from poisson_labs.runs import _core as core
from poisson_labs.server import _map as maps
from poisson_labs.server import _measured as measured
from poisson_labs.server import _setup as setups
from poisson_labs.server import _tools as tools
from poisson_labs.setup import _listing as listing

Desks = Callable[..., Any]
#: Where Python puts what is installed, under an environment.
SITE = f"lib/python{sys.version_info[0]}.{sys.version_info[1]}/site-packages"
WHOLE = [*CODE, repos.JUDGE, repos.NOBODYS, ".gitignore"]


def _environment(top: Path, name: str = "env311", *, marked: bool = True) -> Path:
    """An environment as Python makes one, with one package in it."""
    if marked:
        put(top, f"{name}/pyvenv.cfg", "home = /usr/bin\n")
    put(top, f"{name}/bin/activate", "# made up\n")
    put(top, f"{name}/{SITE}/package/__init__.py", "SAID = 'one'\n")
    return top / name


def _whole(desk: Any) -> Any:
    """Every file of the repository is the agent's."""
    desk.agent["paths"] = []
    desk.write()
    return desk


def _runs_here(monkeypatch: pytest.MonkeyPatch, prefix: Path) -> str:
    """The Python that runs is this environment's: here, and as a line for another process."""
    monkeypatch.setattr(sys, "prefix", str(prefix))
    monkeypatch.setattr(sys, "exec_prefix", str(prefix))
    return f"import sys; sys.prefix = sys.exec_prefix = {str(prefix)!r}"


# --- the version ----------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["with Python's mark", "the running Python's, with no mark", "a link to the running Python's"])
def test_an_environment_git_lists_is_not_in_the_version(desks: Desks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: str) -> None:
    """With every file of the repository the agent's, the version is the one the repository has with
    no environment in it, and stays so when a package is installed."""
    desk = _whole(desks())
    before = measured.identity(desk.folder)
    if how.startswith("a link"):
        _environment(tmp_path)
        (desk.top / ".venv").symlink_to(tmp_path / "env311")
        _runs_here(monkeypatch, desk.top / ".venv")
    else:
        made = _environment(desk.top, marked=how.startswith("with"))
        if "running" in how:
            _runs_here(monkeypatch, made)
        assert f"env311/{SITE}/package/__init__.py" in repos.git(desk.top, "ls-files", "--others", "--exclude-standard").splitlines()
    assert measured.identity(desk.folder) == before == rules.expected(desk.top, desk.doc, WHOLE, (PROMPT,))
    if not how.startswith("a link"):
        put(desk.top, f"env311/{SITE}/another.py", "NEW = 1\n")
    assert measured.identity(desk.folder) == before


def test_an_environment_around_the_agent_is_told_apart_by_its_packages(desks: Desks, monkeypatch: pytest.MonkeyPatch) -> None:
    """`python -m venv .` puts the environment around the agent's own code, which stays the agent's."""
    desk = _whole(desks())
    _environment(desk.top, ".")
    _runs_here(monkeypatch, desk.top)
    held = measured.identity(desk.folder)
    assert held == rules.expected(desk.top, desk.doc, [*WHOLE, "pyvenv.cfg", "bin/activate"], (PROMPT,))
    put(desk.top, f"{SITE}/another.py", "NEW = 1\n")
    assert measured.identity(desk.folder) == held
    put(desk.top, "desk/words.py", 'HELLO = "hi"\n')
    assert rules.moved(held, measured.identity(desk.folder)) == {"code"}


def test_a_committed_environment_is_not_in_the_version_of_a_commit(desks: Desks, tmp_path: Path) -> None:
    """A commit is read from git's own store, where there is no disk to ask."""
    desk = _whole(desks())
    _environment(desk.top)
    sha = desk.commit()
    run = Watched(desk, tmp_path, commit=sha)
    assert run.version.reading.document == rules.expected(desk.top, desk.doc, WHOLE, (PROMPT,))
    assert run.version.at_commit is True


def test_a_mark_that_is_only_in_gits_list_makes_no_environment(desks: Desks, tmp_path: Path) -> None:
    """git's list still names Python's mark, and the folder no longer has it. The folder's other files
    are the agent's, so an edit to one is another version, and a run that opens one says so."""
    desk = _whole(desks())
    put(desk.top, "lib/pyvenv.cfg", "home = /usr/bin\n")
    put(desk.top, "lib/data.txt", "red\n")
    sha = desk.commit()
    (desk.top / "lib/pyvenv.cfg").unlink()
    held = measured.identity(desk.folder)
    assert held == rules.expected(desk.top, desk.doc, [*WHOLE, "lib/data.txt"], (PROMPT,))
    first = ran(desk, tmp_path / "red", "open('lib/data.txt').read()")
    put(desk.top, "lib/data.txt", "blue\n")
    second = ran(desk, tmp_path / "blue", "open('lib/data.txt').read()")
    assert first[0] == rules.digest(held) and second[0] is not None and first[0] != second[0]
    assert arms.export(desk.folder, sha, tmp_path / "copy")
    of_the_commit = Watched(desk, tmp_path / "commit", commit=sha, export=tmp_path / "copy").version.reading.document
    assert of_the_commit == rules.expected(desk.top, desk.doc, WHOLE, (PROMPT,)), "the commit has the mark"


def test_a_mark_git_ignores_makes_an_environment(desks: Desks) -> None:
    """The other way round: the folder has the mark, and git's list does not name it."""
    desk = _whole(desks())
    before = rules.expected(desk.top, desk.doc, WHOLE, (PROMPT,))["code"]
    put(desk.top, ".git/info/exclude", "pyvenv.cfg\n")
    _environment(desk.top)
    assert "env311/pyvenv.cfg" not in _untracked(desk.top) and f"env311/{SITE}/package/__init__.py" in _untracked(desk.top)
    assert measured.identity(desk.folder)["code"] == before


# --- what a run is seen to use --------------------------------------------------------------------


@pytest.mark.parametrize("place", ["", "app"], ids=["at the top", "in a folder"])
def test_a_run_that_uses_an_installed_package_keeps_its_version(desks: Desks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str) -> None:
    """Also one loaded before the watch is on, as the lab itself is."""
    desk = desks(place=place)
    made = _environment(desk.top)
    put(made, f"{SITE}/first.py", "SAID = 'first'\n")
    before = f"{_runs_here(monkeypatch, made)}\nsys.path.insert(0, {str(made / SITE)!r}); import first"
    digest, reason, files = ran(desk, tmp_path, "import package\nopen(package.__file__).read()", before=before)
    assert (reason, files) == (None, None)
    assert digest == rules.digest(measured.identity(desk.folder))


def test_a_run_of_a_commits_copy_keeps_its_version(desks: Desks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The copy holds no environment. The packages are the ones in the person's own checkout, which
    are not that checkout's files."""
    desk = desks()
    sha = desk.commit()
    made = _environment(desk.top)
    assert arms.export(desk.folder, sha, tmp_path / "copy")
    run = Watched(desk, tmp_path, commit=sha, export=tmp_path / "copy")
    run.agent("import package", before=f"{_runs_here(monkeypatch, made)}\nsys.path.insert(0, {str(made / SITE)!r})")
    assert run.ended()[1:] == (None, None)


def test_the_agents_own_file_in_an_environment_around_it_is_still_seen(desks: Desks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The folder that holds the agent is no environment's, wherever its Python says it is."""
    desk = desks(place="app", files={"notes/more.txt": "Nobody named this either.\n"})
    _environment(desk.folder, ".")
    before = _runs_here(monkeypatch, desk.folder)
    opened = "open(desk.app.at('app/notes/more.txt')).read()"
    assert ran(desk, tmp_path, opened, before=before, F21_TOP=str(desk.top)) == unnamed("app/notes/more.txt")
    package = f"open({str(desk.folder / SITE / 'package/__init__.py')!r}).read()"
    assert ran(desk, tmp_path, package, before=before)[1] is None


def test_a_job_with_an_environment_in_the_repository_has_a_version(worlds: Any) -> None:
    """The lab's server, its harness and an agent that reads a file of an environment git lists."""
    name = f"env311/{SITE}/package/__init__.py"
    world = worlds(steps={"one": f"read {name}"})
    _environment(world.top)
    kept(world, world.smoke())
    repos.put(world.top, "env311/pyvenv.cfg", "home = /usr/bin\n").unlink()
    assert record_said(world.smoke())[1] == "files_not_named", "a folder that is no environment is the person's"


# --- what changed ---------------------------------------------------------------------------------


def _standing(desk: Any) -> tuple[Any, ...]:
    """What the lab says of a checkout as it stands: its changed files, whether it has any, what it
    holds beyond its commit, and its core."""
    commit = tools.commit(desk.folder)
    assert commit is not None
    return (tools.changed_files(desk.folder), commit["dirty"], tools.tree_digest(desk.folder),
            core.digest(desk.folder, (desk.folder / "poisson.toml").read_bytes(), store=Path(tools.store_of(desk.folder)), repo=repos.REPO))


@pytest.mark.parametrize("committed", [False, True], ids=["listed", "committed"])
@pytest.mark.parametrize("what", ["an environment", "the store of the runs"])
def test_neither_is_ever_a_changed_file(desks: Desks, what: str, committed: bool) -> None:
    """A package installed and a run kept are nobody's edit, also where git holds their files."""
    desk = _whole(desks())
    desk.commit()
    clean = _standing(desk) if not committed else None
    name = f"env311/{SITE}/package/__init__.py" if what == "an environment" else "prove-runs/run-a/rows.jsonl"
    if what == "an environment":
        _environment(desk.top)
    put(desk.top, name, "first\n")
    if committed:
        desk.commit()
        clean = _standing(desk)
    assert _standing(desk) == clean
    put(desk.top, name, "second\n")
    assert _standing(desk) == clean
    assert clean is not None and clean[:3] == ("", False, tools.CLEAN)
    put(desk.top, "desk/words.py", 'HELLO = "hi"\n')
    changed = _standing(desk)
    assert changed[:2] == ("desk/words.py\n", True) and changed[2] != clean[2] and changed[3] != clean[3]


@pytest.mark.parametrize("store", ["..", "../..", "."], ids=["the folder above", "the top", "its own folder"])
def test_a_store_around_the_system_hides_no_edit_of_it(desks: Desks, monkeypatch: pytest.MonkeyPatch, store: str) -> None:
    """The runs are kept in a folder that holds the system's own too. An edit to the agent, or to what
    lies beside it, is an edit: in the changed files, in what the checkout holds beyond its commit,
    in its core and on the map."""
    desk = desks(place="apps/bot", files={"shared/tone.txt": "kind\n"})
    desk.agent["paths"] = []
    desk.write()
    monkeypatch.setenv("POISSON_PROVE_STORE", store)
    sha = desk.commit()
    clean = _standing(desk)
    assert clean[:3] == ("", False, tools.CLEAN)
    lab = SimpleNamespace(registration=setups.read_registration)
    seen = [clean]
    for name in ("desk/words.py", "shared/tone.txt"):
        put(desk.folder, name, "HELLO = 'hi'\n")
        now = _standing(desk)
        assert f"apps/bot/{name}" in now[0].splitlines() and now[1] is True
        assert now[2] not in [one[2] for one in seen] and now[3] not in [one[3] for one in seen]
        assert maps.Asked(lab, desk.folder).changed({"sha": sha}) == {f"agent:{repos.SYSTEM}": True}
        seen.append(now)


def test_a_look_at_a_folder_copies_no_environment_and_counts_no_file_of_it(desks: Desks, tmp_path: Path) -> None:
    """`poisson look` works on a copy of the checkout, with the edits of its person in it."""
    desk = _whole(desks())
    desk.commit()
    _environment(desk.top)
    put(desk.top, "prove-runs/run-a/rows.jsonl", "kept\n")
    put(desk.top, "desk/words.py", 'HELLO = "hi"\n')
    work = tmp_path / "work"
    work.mkdir()
    _, edits, _ = look._Look()._clone(desk.top, work, work / "copy")
    assert edits == 1 and (work / "copy" / "desk" / "words.py").read_text(encoding="utf-8") == 'HELLO = "hi"\n'
    assert not (work / "copy" / "env311").exists() and not (work / "copy" / "prove-runs").exists()


def test_the_map_shows_no_part_changed_by_an_environment_or_a_run(desks: Desks) -> None:
    """The map marks the parts whose files changed since the full run."""
    desk = _whole(desks())
    sha = desk.commit()
    lab = SimpleNamespace(registration=setups.read_registration)

    def changed() -> dict[str, bool] | None:
        return maps.Asked(lab, desk.folder).changed({"sha": sha})

    assert changed() == {f"agent:{repos.SYSTEM}": False}
    _environment(desk.top)
    put(desk.top, "prove-runs/run-a/rows.jsonl", "{}\n")
    assert changed() == {f"agent:{repos.SYSTEM}": False}
    put(desk.top, "desk/words.py", 'HELLO = "hi"\n')
    assert changed() == {f"agent:{repos.SYSTEM}": True}


def test_an_environment_of_any_name_is_not_read_for_an_agent(desks: Desks) -> None:
    """`poisson init` looks for the agent in the person's own files."""
    desk = desks()
    before = listing.listing(desk.folder).files
    _environment(desk.top)
    assert listing.listing(desk.folder).files == before


# --- git's own list -------------------------------------------------------------------------------


def _untracked(top: Path) -> list[str]:
    return repos.git(top, "ls-files", "--others", "--exclude-standard").split()


def test_git_overlooks_the_store_and_the_running_environment(desks: Desks, monkeypatch: pytest.MonkeyPatch) -> None:
    """The change library asks git itself which files changed. So the lab gives the two folders the
    ignore file that uv and Python 3.13 give an environment they make."""
    desk = desks()
    desk.commit()
    _runs_here(monkeypatch, _environment(desk.top))
    put(desk.top, "prove-runs/run-a/rows.jsonl", "{}\n")
    put(desk.top, "mine.txt", "The person's own.\n")
    assert len(_untracked(desk.top)) == 5
    tools.overlook(desk.folder)
    assert _untracked(desk.top) == ["mine.txt"]
    assert {(desk.top / one / ".gitignore").read_text() for one in ("prove-runs", "env311")} == {"*\n"}


@pytest.mark.parametrize("why", ["git holds a file of it", "it has an ignore file", "it is not there", "the agent's code is in it"])
def test_a_folder_its_person_keeps_is_left_as_it_is(desks: Desks, monkeypatch: pytest.MonkeyPatch, why: str) -> None:
    desk = desks()
    if why != "it is not there":
        put(desk.top, "prove-runs/run-a/rows.jsonl", "{}\n")
    if why == "git holds a file of it":
        desk.commit()
    elif why == "it has an ignore file":
        put(desk.top, "prove-runs/.gitignore", "*.tmp\n")
    elif why == "the agent's code is in it":
        monkeypatch.setenv("POISSON_PROVE_STORE", ".")
    before = {str(file): file.read_bytes() for file in desk.top.rglob("*") if file.is_file() and ".git/" not in str(file)}
    tools.overlook(desk.folder)
    assert {str(file): file.read_bytes() for file in desk.top.rglob("*") if file.is_file() and ".git/" not in str(file)} == before


@pytest.mark.parametrize("held", [True, False], ids=["with a file of its person's", "with none yet"])
def test_a_store_that_is_a_repository_of_its_own_is_left_as_it_is(desks: Desks, held: bool) -> None:
    """The repository around it says nothing of the files the one inside holds."""
    desk = desks()
    put(desk.top, "prove-runs/notes.txt", "The person's own.\n")
    repos.git(desk.top, "init", "-q", "prove-runs")
    if held:
        repos.git(desk.top / "prove-runs", "add", "notes.txt")
    for make in (False, True):
        tools.overlook(desk.folder, make=make)
        assert not (desk.top / "prove-runs/.gitignore").exists()


def test_a_store_in_a_repository_inside_the_systems_is_asked_of_that_one(desks: Desks, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = desks()
    put(desk.top, "kept/runs/notes.txt", "The person's own.\n")
    repos.git(desk.top, "init", "-q", "kept")
    monkeypatch.setenv("POISSON_PROVE_STORE", "kept/runs")
    repos.git(desk.top / "kept", "add", "runs/notes.txt")
    tools.overlook(desk.folder)
    assert not (desk.top / "kept/runs/.gitignore").exists()
    repos.git(desk.top / "kept", "rm", "-q", "--cached", "runs/notes.txt")
    tools.overlook(desk.folder)
    assert (desk.top / "kept/runs/.gitignore").read_text() == "*\n" and _untracked(desk.top / "kept") == []


def test_an_ignore_file_written_in_the_meantime_is_kept(desks: Desks, monkeypatch: pytest.MonkeyPatch) -> None:
    """A person, or another tool, writes one while the lab asks git."""
    desk = desks()
    put(desk.top, "prove-runs/run-a/rows.jsonl", "{}\n")
    asked = tools.git

    def meanwhile(folder: Path, *args: str) -> str | None:
        said = asked(folder, *args)
        if args[0] == "ls-files":
            put(desk.top, "prove-runs/.gitignore", "*.log\n")
        return said

    monkeypatch.setattr(tools, "git", meanwhile)
    tools.overlook(desk.folder)
    assert (desk.top / "prove-runs/.gitignore").read_text() == "*.log\n"
    assert sorted(one.name for one in (desk.top / "prove-runs").iterdir()) == [".gitignore", "run-a"], "nothing is left beside it"


def test_a_first_run_and_a_plan_of_a_comparison_do_it(worlds: Any) -> None:
    """The first run of a system, a smoke, makes its store. One that an earlier version left is seen
    to before the change library is asked which files a comparison is of."""
    world = worlds(store="prove-runs")
    world.smoke()
    ignore = world.folder / "prove-runs/.gitignore"
    assert ignore.read_text() == "*\n"
    assert not [one for one in _untracked(world.top) if one.startswith("prove-runs/")]
    ignore.unlink()
    world.baseline()
    assert not ignore.exists(), "a full run writes its run and nothing else"
    world.plan(kind="compare", arm={"kind": "working_tree"}, scenarios=["one"])
    assert ignore.read_text() == "*\n"


def test_the_change_librarys_answer_names_neither(desks: Desks, monkeypatch: pytest.MonkeyPatch) -> None:
    """A person who asked what an edit touches was told that thousands of changed files match no
    part of the map. One such file also makes every scenario's reach not known."""
    desk = desks()
    desk.commit()
    _runs_here(monkeypatch, _environment(desk.top))
    put(desk.top, "prove-runs/run-a/rows.jsonl", "{}\n")
    tools.overlook(desk.folder)
    asked = downstream.Question(ask="working_tree", node=None, change_kind=None, files=(), since=None, base=None, head=None, repo=None)

    def paths() -> list[str]:
        found = downstream.answer(project=str(desk.folder), setup=None, question=asked, now=datetime(2026, 12, 1, tzinfo=UTC))
        assert isinstance(found, downstream.Answered), found
        return re.findall(rf'"{repos.REPO}:([^"]+)"', json.dumps(json.loads(found.envelope)["walk"]))

    assert paths() == []
    put(desk.top, "mine.txt", "The person's own.\n")
    assert paths() == ["mine.txt"]


def test_a_real_environment_is_known(tmp_path: Path) -> None:
    """One this Python makes holds the mark the lab knows one by."""
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(tmp_path / "made")], check=True, capture_output=True)
    assert os.path.isfile(tmp_path / "made/pyvenv.cfg")
