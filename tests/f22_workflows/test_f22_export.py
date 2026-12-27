"""F22.121: an export is its commit, or it is refused.

`git archive` leaves out what an `export-ignore` rule names, rewrites a file under `export-subst`
and leaves a submodule's folder empty. A run on such an export would not be a run of its commit.
So no export is made of a commit under one of them, nothing is run, and the job says which it was.
A rule that is only the person's own, or the machine's, is no part of the repository: the export is
made without it, whole.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f22_repos as repos
from f22_world import BOTH, said

PLACES = pytest.mark.parametrize("place", ["", repos.SUPPORT], ids=["at_the_top", "in_a_folder"])
EXPORTS = ["compare", "fix", "experiment a", "experiment b"]


def in_a_committed_file(world: Any, where: str, rule: str) -> None:
    repos.put(world.top, where, rule + "\n")


def ignored_at_the_top(world: Any) -> None:
    in_a_committed_file(world, ".gitattributes", f"{world.path('data')} export-ignore")


def ignored_in_a_folder(world: Any) -> None:
    """The rule is in an attributes file of the system's own folder, which only a read of every
    attributes file the commit holds finds."""
    in_a_committed_file(world, f"{world.path('data')}/.gitattributes", "*.jsonl export-ignore")


def ignored_by_the_repository(world: Any) -> None:
    """The rule is in no committed file: it is in the repository's own `info/attributes`."""
    repos.put(world.top, ".git/info/attributes", f"{world.path('data')} export-ignore\n")


def rewritten(world: Any) -> None:
    in_a_committed_file(world, ".gitattributes", "version.txt export-subst")


def a_submodule(world: Any) -> None:
    library = world.person / "library"
    repos.repository(library, {"lib.py": "ONE = 1\n"})
    repos.git(world.top, "submodule", "add", "-q", str(library), "vendor/library")


#: What stands in the way of an export, and the word the job's sentence says of it.
IN_THE_WAY = {"export_ignore": (ignored_at_the_top, "export-ignore"), "export_ignore_below_the_top": (ignored_in_a_folder, "export-ignore"),
              "export_ignore_in_info_attributes": (ignored_by_the_repository, "export-ignore"),
              "export_subst": (rewritten, "export-subst"), "submodule": (a_submodule, "submodule")}


def nothing_ran(world: Any, job: dict, starts: int, stored: set[str]) -> None:
    assert len(world.starts()) == starts, "Prove was started"
    assert world.in_store() == stored, "a run was kept"
    assert world.job_file(job["name"])["runs"] == [], "the job holds a run"
    left = [one.name for one in world.job_folder(job["name"]).iterdir() if one.is_dir() and any(one.rglob("poisson.toml"))]
    assert left == [], f"an export was left behind: {left}"


@pytest.mark.parametrize("kind", EXPORTS)
@pytest.mark.parametrize("what", IN_THE_WAY)
def test_f22_121_no_export_is_made_and_nothing_is_run(worlds: Any, kind: str, what: str) -> None:
    """Not the side on the commit, and not the job's other side either: a side that ran would have
    been paid for, with nothing to compare it with."""
    lay, word = IN_THE_WAY[what]
    world = worlds(conversations=BOTH)
    lay(world)
    sha = repos.commit(world.top, "what stands in the way")
    world.full_run()
    world.edit("agent/app.py", "# a change nobody committed")
    starts, stored = len(world.starts()), world.in_store()
    job, _ = world.on_commit(kind, sha)
    lines = world.log(job["name"])
    assert job["status"] == "failed", (job["status"], lines)
    nothing_ran(world, job, starts, stored)
    others = {one for _, one in IN_THE_WAY.values()} - {word}
    assert word in lines[-1].lower(), f"the job's sentence does not say what stands in the way: {lines[-1]}"
    assert not any(one in lines[-1].lower() for one in others), f"the job's sentence says more than stands in the way: {lines[-1]}"


@pytest.mark.parametrize("what", ["export_ignore", "export_ignore_in_info_attributes", "export_subst", "submodule"])
def test_f22_121_the_same_holds_for_a_system_in_a_folder(worlds: Any, what: str) -> None:
    """The rule and the submodule are read for the whole repository, not for the system's
    folder."""
    lay, word = IN_THE_WAY[what]
    world = worlds(place=repos.SUPPORT)
    lay(world)
    sha = repos.commit(world.top, "what stands in the way")
    world.full_run()
    world.edit(world.path("agent/app.py"), "# a change nobody committed")
    starts, stored = len(world.starts()), world.in_store()
    job, _ = world.on_commit("compare", sha)
    lines = world.log(job["name"])
    assert job["status"] == "failed", (job["status"], lines)
    nothing_ran(world, job, starts, stored)
    assert word in lines[-1].lower(), lines[-1]


@pytest.mark.parametrize("what", IN_THE_WAY)
def test_f22_121_the_one_function_every_export_is_made_by_makes_none(worlds: Any, what: str) -> None:
    """The pinned test's run on the code before, the demo recording's two trees and the fix plan's
    look at the old commit are made by the same function as the three jobs above."""
    from poisson_labs.runs import _arms as arms

    world = worlds()
    IN_THE_WAY[what][0](world)
    sha = repos.commit(world.top, "what stands in the way")
    into = world.notes / "export"
    assert arms.export(world.folder, sha, into) is False
    assert not into.exists(), sorted(p.relative_to(into).as_posix() for p in into.rglob("*"))


def test_f22_121_it_is_the_commit_that_is_asked_and_not_the_folder(worlds: Any) -> None:
    """The commit that holds the rule is refused though the folder no longer holds it; the commit
    that does not is exported whole though the folder has a rule nobody committed."""
    world = worlds()
    world.full_run()
    ignored_at_the_top(world)
    under_a_rule = repos.commit(world.top, "a rule")
    (world.top / ".gitattributes").unlink()
    free = repos.commit(world.top, "the rule is gone")
    starts = len(world.starts())
    job, _ = world.on_commit("compare", under_a_rule)
    assert job["status"] == "failed" and "export-ignore" in world.log(job["name"])[-1]
    assert len(world.starts()) == starts
    ignored_at_the_top(world)
    job, _ = world.on_commit("compare", free)
    assert job["status"] == "done", world.log(job["name"])
    assert world.starts()[-1]["files"] == repos.held_at(world.top, free)


def the_persons_file(world: Any, rule: str) -> None:
    repos.put(world.person, ".config/git/attributes", rule)


def a_file_the_persons_configuration_names(world: Any, rule: str) -> None:
    file = repos.put(world.person, "my-attributes", rule)
    repos.put(world.person, ".gitconfig", f"[core]\n\tattributesFile = {file}\n")


def the_machines_file(world: Any, rule: str) -> None:
    world.machine.write_text(rule, encoding="utf-8")


@PLACES
@pytest.mark.parametrize("rule", ["export-ignore", "export-subst"])
@pytest.mark.parametrize("whose", [the_persons_file, a_file_the_persons_configuration_names, the_machines_file])
def test_f22_121_a_rule_that_is_not_the_repositorys_leaves_the_export_whole(worlds: Any, place: str, rule: str, whose: Any) -> None:
    """The same rules, written where only this person's git, or this machine's, reads them. The
    export is made, and holds exactly the commit's paths with the commit's bytes."""
    world = worlds(place=place)
    world.full_run()
    sha = repos.head(world.top)
    whose(world, f"data export-ignore\n*.jsonl export-ignore\n{repos.HOUSE_RULES} export-ignore\n" if rule == "export-ignore"
          else "version.txt export-subst\n")
    world.edit(world.path("agent/app.py"), "# a change nobody committed")
    job, _ = world.on_commit("compare", sha)
    assert job["status"] == "done", world.log(job["name"])
    held, files = repos.held_at(world.top, sha), world.starts()[-1]["files"]
    assert set(files) == set(held), sorted(set(files) ^ set(held))
    assert files == held, sorted(path for path in held if files[path] != held[path])
    read = world.seen("read")[-1]
    assert read["cases"] == (world.folder / repos.CASES).read_text(encoding="utf-8"), "the conversations ran without their data"
    assert said(world.records(job["name"])[-1], "tree") is not None


@pytest.mark.parametrize("whose", [the_persons_file, the_machines_file])
def test_f22_121_a_conversations_digest_at_a_commit_does_not_follow_the_persons_rules(worlds: Any, whose: Any) -> None:
    """The files a conversation declares are read at a commit for its digest, which says whether a
    price measured on them holds. A rule of the person's own takes none of them away."""
    import tomllib

    from poisson_labs.runs import _digest as digests

    world = worlds()
    doc = tomllib.loads((world.folder / "poisson.toml").read_text(encoding="utf-8"))
    doc["scenarios"][0]["files"] = [repos.CASES]
    whose(world, "data export-ignore\n*.jsonl export-ignore\n")
    assert digests.of_commit(doc, world.folder, repos.head(world.top)) == digests.of_folder(doc, world.folder)


def test_f22_121_the_exports_paths_are_the_commits_whatever_they_are_named(worlds: Any) -> None:
    """Paths git prints quoted, a link, an empty file and a file git holds as a program are each in
    the export, and nothing else is: not a file git was never told of, and not one it ignores."""
    world = worlds()
    clean = world.full_run()
    names = ("odd/a\ttab.txt", 'odd/"quoted".txt', "odd/-dash.txt", "odd/\u65e5\u672c.txt")
    for name in names:
        repos.put(world.top, name, name + "\n")
    repos.put(world.top, "odd/empty.txt", "")
    program = repos.put(world.top, "odd/run.sh", "#!/bin/sh\n")
    program.chmod(0o755)
    (world.top / "odd" / "link.txt").symlink_to("empty.txt")
    repos.put(world.top, ".gitignore", "kept-out.txt\n")
    sha = repos.commit(world.top, "odd names")
    repos.put(world.top, "kept-out.txt", "ignored\n")
    repos.put(world.top, "never-added.txt", "unknown to git\n")
    job, _ = world.on_commit("compare", sha)
    assert job["status"] == "done", world.log(job["name"])
    files = world.starts()[-1]["files"]
    held = {**repos.held_at(world.top, sha), "odd/link.txt": "-> empty.txt"}
    assert set(names) < set(files) and files == held
    record = world.records(job["name"])[-1]
    assert Path(world.starts()[-1]["export"]).exists() is False
    assert said(record, "tree") == said(clean, "tree"), "an export that is its commit does not read as clean"
