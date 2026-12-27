"""F22.112: a system whose `poisson.toml` is in a folder of a larger repository.

It has a commit and a tree digest like any other. The digest is of the whole repository beyond its
commit, but for the system's own store. An export of a commit holds the whole repository, and the
setup file read in it, or read at a commit, is the system's own at its place: beside it, at the
repository's top, is another system's `poisson.toml` that would load and answer.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

import f11_system as system
import f22_repos as repos
from f22_world import BOTH, ONE, said

DIGEST = re.compile(r"[0-9a-f]{64}")
PLACES = pytest.mark.parametrize("place", ["", repos.SUPPORT], ids=["at_the_top", "in_a_folder"])


def tree_now(world: Any) -> str:
    """The tree digest of the repository as it stands, as a run of it records it."""
    tree = said(world.full_run(), "tree")
    assert isinstance(tree, str) and DIGEST.fullmatch(tree), f"the run's record holds no digest of the tree: {tree!r}"
    return tree


def test_f22_112_a_system_in_a_folder_has_a_commit_and_a_tree(worlds: Any) -> None:
    world = worlds(place=repos.SUPPORT)
    sha = repos.head(world.top)
    record = world.full_run()
    assert record["commit"] == {"sha": sha, "branch": "main", "dirty": False}
    clean = said(record, "tree")
    assert DIGEST.fullmatch(clean or ""), "the record holds no digest of the tree"
    # The same repository's commit, reached again with nothing beyond it, reads the same.
    later = repos.commit(world.top, "nothing changed")
    again = world.full_run()
    assert again["commit"]["sha"] == later and said(again, "tree") == clean


@pytest.mark.parametrize("path", [repos.HOUSE_RULES, repos.NOT_A_STORE, "poisson.toml", repos.ODD_NAMES[1], f"{repos.SUPPORT}/agent/app.py"],
                         ids=["outside_the_folder", "outside_in_a_folder_named_as_a_store", "the_other_systems_file", "a_name_git_quotes", "in_the_folder"])
def test_f22_112_an_edit_anywhere_in_the_repository_moves_the_digest(worlds: Any, path: str) -> None:
    """A first edit moves it, a second edit of the same file moves it again (the file's bytes are
    read where they are), and putting the file back brings back the clean value."""
    world = worlds(place=repos.SUPPORT)
    clean = tree_now(world)
    held = (world.top / path).read_bytes()
    world.edit(path, "# one")
    one = tree_now(world)
    world.edit(path, "# two")
    two = tree_now(world)
    assert len({clean, one, two}) == 3, (clean, one, two)
    (world.top / path).write_bytes(held)
    assert tree_now(world) == clean


def test_f22_112_a_file_git_was_never_told_of_outside_the_folder_moves_the_digest(worlds: Any) -> None:
    world = worlds(place=repos.SUPPORT)
    clean = tree_now(world)
    repos.put(world.top, "shared/new-rules.txt", "One.\n")
    one = tree_now(world)
    repos.put(world.top, "shared/new-rules.txt", "Two.\n")
    two = tree_now(world)
    assert len({clean, one, two}) == 3, (clean, one, two)


@PLACES
def test_f22_112_a_submodule_moved_to_another_commit_moves_the_digest(worlds: Any, place: str) -> None:
    """The repository holds another as a submodule. Each commit the submodule is moved to is
    another tree, and back at the commit the repository names the tree is clean."""
    world = worlds(place=place)
    library = world.person / "library"
    commits = [repos.repository(library, {"lib.py": "ONE = 1\n"})]
    for number in (2, 3):
        repos.add_line(library, "lib.py", f"N{number} = {number}")
        commits.append(repos.commit(library, str(number)))
    repos.git(world.top, "submodule", "add", "-q", str(library), "vendor/library")
    inside = world.top / "vendor" / "library"
    repos.git(inside, "checkout", "-q", commits[0])
    repos.commit(world.top, "a submodule")
    clean = tree_now(world)
    trees = [clean]
    for sha in commits[1:]:
        repos.git(inside, "checkout", "-q", sha)
        trees.append(tree_now(world))
    assert len(set(trees)) == 3, f"three commits of the submodule read as {len(set(trees))} trees"
    repos.git(inside, "checkout", "-q", commits[0])
    assert tree_now(world) == clean


@PLACES
@pytest.mark.parametrize("store", ["prove-runs", "kept-runs"], ids=["proves_own_place", "a_place_the_environment_names"])
def test_f22_112_a_run_written_to_the_systems_own_store_does_not_move_the_digest(worlds: Any, place: str, store: str) -> None:
    """The store lies in the system's folder and git was told nothing of it: every run writes files
    there that git would add. They are not the code."""
    world = worlds(place=place, store=store)
    first = tree_now(world)
    listed = repos.git(world.top, "ls-files", "--others", "--exclude-standard").splitlines()
    assert any(one.startswith(world.path(store) + "/") for one in listed), "the store holds nothing git would add"
    assert tree_now(world) == first, "a kept run changed the tree of the next"
    # Nothing beyond its commit but the store: the clean value, as a commit with no store reads.
    beside = worlds(place=place)
    assert tree_now(beside) == first, "the store is part of what the tree holds beyond its commit"
    world.edit(world.path("agent/app.py"), "# a change nobody committed")
    assert tree_now(world) != first


# ---------------------------------------------------------------- an export, and a file at a commit

EXPORTS = ["compare", "fix", "experiment a", "experiment b"]


@pytest.mark.parametrize("kind", EXPORTS)
def test_f22_112_an_export_holds_the_whole_repository_and_runs_the_systems_own_file(worlds: Any, kind: str) -> None:
    """The run on a commit goes to its end in an export of the whole repository. The agent that
    answers is the one in the system's folder, it reads the file outside that folder, and it runs
    under the system's own setup file, at the system's place in the export. The other system's
    file is there, as the commit holds it, and is loaded by nothing."""
    world = worlds(place=repos.SUPPORT, conversations=BOTH)
    world.full_run()
    old = repos.head(world.top)
    held = repos.held_at(world.top, old)
    world.edit(world.path("agent/app.py"), "# a change nobody committed")
    before, reads = len(world.starts()), len(world.seen("read"))
    job, side = world.on_commit(kind, old)
    assert job["status"] == "done", world.log(job["name"])
    start = world.starts()[before + side]
    export = Path(start["export"] or "")
    assert start["export"] is not None and start["files"] == held, "the export is not the whole repository at the commit"
    place = export / repos.SUPPORT
    assert Path(start["setup"]) == place / "poisson.toml", "the run loaded a setup file that is not the system's own"
    assert Path(start["code"]) == place and Path(start["cwd"]) == place
    record = world.records(job["name"])[side]
    own, others = held[world.path("poisson.toml")], held["poisson.toml"]
    assert world.ran_as(record, "setup_sha256") == own != others
    assert said(record, "setup_sha256") == own
    read = [line for line in world.seen("read")[reads:] if Path(line["file"]).is_relative_to(export)]
    assert read and {line["file"] for line in read} == {str(place / "agent" / "app.py")}
    assert {line["rules"] for line in read} == {(world.top / repos.HOUSE_RULES).read_text(encoding="utf-8")}
    assert record["commit"] == {"sha": old, "branch": None, "dirty": False}
    assert not export.exists(), "the export was left behind"


@pytest.mark.parametrize("kind", ["compare", "experiment a"])
def test_f22_112_the_persons_edited_file_is_laid_at_the_systems_place(worlds: Any, kind: str) -> None:
    """A comparison or an experiment on a commit runs under the person's setup file as it stands.
    It takes the place of the system's own in the export, and the file at the top, which is another
    system's, stays the commit's."""
    world = worlds(place=repos.SUPPORT)
    world.full_run()
    old = repos.head(world.top)
    held = repos.held_at(world.top, old)
    world.edit(world.path("poisson.toml"), "# a line nobody committed")
    world.accept()
    before = len(world.starts())
    job, side = world.on_commit(kind, old)
    assert job["status"] == "done", world.log(job["name"])
    start = world.starts()[before + side]
    mine = repos.sha256((world.folder / "poisson.toml").read_bytes())
    assert start["files"] == {**held, world.path("poisson.toml"): mine}
    assert start["setup_sha256"] == mine == said(world.records(job["name"])[side], "setup_sha256")


def test_f22_112_the_setup_file_read_at_a_commit_is_the_systems_own(worlds: Any) -> None:
    """The agent version an earlier commit ran can be run again from that commit, and under the
    model it ran on: the commit's own setup file asks for that model. The one at the repository's
    top asks for another. (A run's agent version is written on its record here, as the contract
    tests write it: no job of the lab records one yet.)"""
    world = worlds(place=repos.SUPPORT)
    old = repos.head(world.top)
    record = world.full_run()
    identity = {"schema": "poisson.lab.agent_version_identity/1", "models": {"agent": system.MODEL}}
    world.rewrite(record["name"], lambda run: run.update(agent_version={"identity": identity, "at_commit": True}))
    version = world.record(record["name"])["agent_version"]
    assert version is not None and system.MODEL != repos.NEIGHBOUR_MODEL
    world.edit(world.path("agent/app.py"), "# a later commit")
    repos.commit(world.top, "later")
    held = world.api.get(f"/systems/{world.sys}/agent-versions/{version['id']}").must_be(200).json
    runnable = held["runnable"]
    assert (runnable["from"], runnable["commit"]) == ("commit", old), runnable
    assert runnable["model"] is None, f"the commit's setup file is read as asking for another model than {runnable['model']}"


def test_f22_112_a_conversations_own_files_at_a_commit_are_the_systems(worlds: Any) -> None:
    """A price measured on the folder holds for the commit it stands on: the digest of a
    conversation, its declared files with it, is one digest read from the folder or at the
    commit."""
    import tomllib

    from poisson_labs.runs import _digest as digests

    world = worlds(place=repos.SUPPORT, conversations=BOTH)
    doc = tomllib.loads((world.folder / "poisson.toml").read_text(encoding="utf-8"))
    for row in doc["scenarios"]:
        row["files"] = [repos.CASES]
    repos.put(world.top, repos.CASES, json.dumps({"order": 9, "state": "another system's"}) + "\n")
    sha = repos.commit(world.top, "the other system's data")
    in_folder = digests.of_folder(doc, world.folder)
    assert digests.of_commit(doc, world.folder, sha) == in_folder
    record = world.full_run(ONE)
    assert said(record, "tree") is not None and record["commit"]["sha"] == sha


def fix_plan(world: Any, base: str) -> dict:
    return world.planned(kind="fix", failing_from=world.failing, base=base, max_mde="0.10")


def test_f22_112_a_fix_checks_plan_reads_the_systems_own_file_at_the_old_commit(worlds: Any) -> None:
    """A fix check runs both sides on one setup file, so its plan holds the file at the old commit
    to the folder's own. That file is the system's: a change to the other system's holds nothing
    back, and a change to the system's own does."""
    world = worlds(place=repos.SUPPORT, conversations=BOTH)
    first = repos.head(world.top)
    world.edit("poisson.toml", "# the other system's change")
    second = repos.commit(world.top, "the other system")
    world.failing = world.full_run()["name"]
    plan = fix_plan(world, first)
    assert plan["ready"] is True, plan["not_ready"]
    world.edit(world.path("poisson.toml"), "# this system's change")
    repos.commit(world.top, "this system")
    world.accept()
    plan = fix_plan(world, second)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "setup_changed", plan["not_ready"]


def test_f22_112_a_fix_checks_plan_looks_for_the_agent_in_the_systems_place(worlds: Any) -> None:
    """The old commit holds the system's setup file and not its agent. The other system's agent is
    there, at the same path from the repository's top, and is not the old code."""
    world = worlds(place=repos.SUPPORT, conversations=BOTH)
    agent = world.folder / "agent"
    agent.rename(world.notes / "agent")
    without = repos.commit(world.top, "the agent is not there")
    (world.notes / "agent").rename(agent)
    repos.commit(world.top, "the agent is there")
    world.failing = world.full_run()["name"]
    plan = fix_plan(world, without)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "old_side_not_old_code", plan["not_ready"]


def test_f22_112_a_pinned_tests_look_at_the_code_before_runs_at_the_systems_place(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The check of a pinned test runs on the folder, then on the commit before it. That side is
    started in the system's place in the export, with the system's setup file there."""
    from poisson_labs.server import _pinjob as pins

    world = worlds(place=repos.SUPPORT)
    sha = repos.head(world.top)
    held = repos.held_at(world.top, sha)
    ran: list[tuple[Path, str, str]] = []

    def check_in(copy: Path, cwd: Path, folder: Path | None = None) -> dict[str, Any]:
        base = Path(cwd)
        for _ in Path(repos.SUPPORT).parts:
            base = base.parent
        there = [hash_of(one) for one in (Path(cwd) / "poisson.toml", base / "poisson.toml")]
        ran.append((Path(cwd), *there))
        return {"holds": True, "message": None, "ran": True}

    def hash_of(file: Path) -> str:
        return repos.sha256(file.read_bytes()) if file.is_file() else "not there"

    monkeypatch.setattr(pins, "check_in", check_in)
    work = world.notes / "work"
    work.mkdir()
    answer = pins.pin_check(pin={"before": {"commit": sha}}, copy=world.notes, folder=world.folder, work=work)
    assert answer["before"] is not None and answer["before"]["commit"] == sha
    (here, *_), (before, own, others) = ran
    assert here == world.folder and before.is_relative_to(work)
    assert before.parts[-len(Path(repos.SUPPORT).parts):] == Path(repos.SUPPORT).parts, f"the code before was started in {before}"
    assert (own, others) == (held[world.path("poisson.toml")], held["poisson.toml"])
    assert not any(work.iterdir()), "the export was left behind"
