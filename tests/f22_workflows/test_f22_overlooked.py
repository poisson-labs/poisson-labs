"""What the working tree holds, where git was told to overlook a file.

git's status says nothing of a file marked `assume-unchanged` or `skip-worktree` (every file a
sparse checkout leaves out). The tree digest and the commit of a run read those files
themselves, so a folder with one of them edited, or not there, is not its commit.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

import f22_repos as repos
from f22_world import said

APP = "agent/app.py"
FLAGS = pytest.mark.parametrize("flag", ["skip-worktree", "assume-unchanged"])
LEVELS = pytest.mark.parametrize("where", ["", "vendor/library"], ids=["at_the_top", "in_a_submodule"])


def overlook(top: Path, flag: str, *paths: str) -> None:
    repos.git(top, "update-index", f"--{flag}", *paths)


@pytest.fixture
def shop(tmp_path: Path) -> Path:
    """A repository of a few files, with another in it as a submodule."""
    files = {"lib.py": "ONE = 1\n", "odd\nname.py": "A = 1\n", ".gitattributes": "*.txt text eol=crlf\n", "notes.txt": "one\ntwo\n"}
    repos.repository(tmp_path / "library", files)
    top = tmp_path / "shop"
    repos.repository(top, files)
    (top / "current").symlink_to("lib.py")
    repos.git(top, "submodule", "add", "-q", str(tmp_path / "library"), "vendor/library")
    repos.commit(top, "a library and a link")
    return top


def digest(top: Path) -> str | None:
    from poisson_labs.server import _tools as tools

    return tools.tree_digest(top)


def clean() -> str:
    from poisson_labs.server import _tools as tools

    return str(tools.CLEAN)


def dirty(top: Path) -> Any:
    from poisson_labs.server import _tools as tools

    held = tools.commit(top)
    assert held is not None
    return held["dirty"]


@LEVELS
@FLAGS
def test_an_edit_of_a_file_git_overlooks_moves_the_digest(shop: Path, flag: str, where: str) -> None:
    """Each edit is another tree, the file gone is another, and the file put back is the commit
    again."""
    file = shop / where / "lib.py"
    held = file.read_bytes()
    overlook(shop / where, flag, "lib.py")
    assert (digest(shop), dirty(shop)) == (clean(), False), "a file as the commit has it is read as an edit"
    trees = []
    for number in (2, 3):
        file.write_text(f"ONE = {number}\n", encoding="utf-8")
        assert dirty(shop) is True
        trees.append(digest(shop))
    file.unlink()
    assert dirty(shop) is True
    trees.append(digest(shop))
    assert len({clean(), *trees}) == 4, trees
    file.write_bytes(held)
    assert (digest(shop), dirty(shop)) == (clean(), False)


@FLAGS
def test_an_edit_reads_the_same_whether_git_overlooks_it_or_not(shop: Path, flag: str) -> None:
    (shop / "lib.py").write_text("ONE = 2\n", encoding="utf-8")
    seen = digest(shop)
    overlook(shop, flag, "lib.py")
    assert digest(shop) == seen != clean()


@FLAGS
def test_a_link_and_a_file_with_other_line_endings_are_the_commits(shop: Path, flag: str) -> None:
    """A file its attributes write with other line endings than the commit holds is the commit's,
    and a link is what it points at."""
    (shop / "notes.txt").unlink()
    repos.git(shop, "checkout", "--", "notes.txt")
    assert (shop / "notes.txt").read_bytes() == b"one\r\ntwo\r\n"
    overlook(shop, flag, "notes.txt", "current")
    assert (digest(shop), dirty(shop)) == (clean(), False)
    (shop / "current").unlink()
    (shop / "current").symlink_to("notes.txt")
    assert digest(shop) != clean() and dirty(shop) is True


def test_no_program_a_checkout_names_is_started_to_read_an_overlooked_file(shop: Path, tmp_path: Path) -> None:
    """git itself reads a file again, through its filter, when it was written in the moment the
    index was. The file is older than that here, so only a read of the lab's own could start it."""
    mark = tmp_path / "started"
    repos.put(shop, ".gitattributes", "lib.py filter=marks\n")
    repos.commit(shop, "a filter")
    repos.git(shop, "config", "filter.marks.clean", f"touch '{mark}'; cat")
    os.utime(shop / "lib.py", (1_700_000_000, 1_700_000_000))
    repos.git(shop, "status")
    overlook(shop, "assume-unchanged", "lib.py")
    (shop / "lib.py").write_text("ONE = 2\n", encoding="utf-8")
    mark.unlink(missing_ok=True)
    assert digest(shop) != clean() and dirty(shop) is True
    assert not mark.exists()


def test_a_submodule_git_overlooks_counts_by_the_commit_it_stands_on(shop: Path) -> None:
    inside = shop / "vendor/library"
    overlook(shop, "assume-unchanged", "vendor/library")
    assert (digest(shop), dirty(shop)) == (clean(), False)
    repos.add_line(inside, "lib.py", "TWO = 2")
    repos.commit(inside, "another commit")
    assert digest(shop) != clean() and dirty(shop) is True


def test_a_sparse_checkout_is_not_its_commit(shop: Path) -> None:
    """The files it leaves out are not there to be read, so a run in it is of another tree; two
    looks at it, with nothing changed between, are of one."""
    repos.put(shop, "docs/guide.md", "one\n")
    repos.commit(shop, "a guide")
    assert digest(shop) == clean()
    repos.git(shop, "sparse-checkout", "set", "--no-cone", "/*", "!/docs/")
    assert not (shop / "docs").exists()
    one = digest(shop)
    assert one not in (None, clean()) and digest(shop) == one and dirty(shop) is True
    repos.git(shop, "sparse-checkout", "disable")
    assert (digest(shop), dirty(shop)) == (clean(), False)


@LEVELS
@pytest.mark.parametrize("tracked", [True, False], ids=["tracked", "never_added"])
def test_a_file_name_that_holds_a_line_break_is_one_name(shop: Path, where: str, tracked: bool) -> None:
    file = shop / where / ("odd\nname.py" if tracked else "new\nname.py")
    trees = []
    for number in (2, 3):
        file.write_text(f"A = {number}\n", encoding="utf-8")
        trees.append(digest(shop))
    assert len({clean(), *trees}) == 3, trees


def test_two_line_endings_of_one_edit_are_told_apart_alike_at_the_top_and_in_a_submodule(shop: Path) -> None:
    """The bytes a run opens are what counts, wherever in the repository the file is."""
    for where in ("", "vendor/library"):
        file = shop / where / "lib.py"
        held = file.read_bytes()
        trees = []
        for data in (b"ONE = 2\n", b"ONE = 2\r\n"):
            file.write_bytes(data)
            trees.append(digest(shop))
        assert len({clean(), *trees}) == 3, (where, trees)
        file.write_bytes(held)


# ---------------------------------------------------------------- a run


@FLAGS
def test_a_run_under_an_overlooked_edit_does_not_stand_for_its_commit(worlds: Any, flag: str) -> None:
    from poisson_labs.server import _measured as measured

    world = worlds()
    held = (world.top / APP).read_bytes()
    overlook(world.top, flag, APP)
    world.edit(APP, "# an edit git was told to overlook")
    under = world.full_run()
    assert said(under, "tree") != clean() and under["commit"]["dirty"] is True
    assert under["commit"]["sha"] == repos.head(world.top)
    assert measured.stands(under, world.folder), "nothing has moved since the run"
    (world.top / APP).write_bytes(held)
    assert not measured.stands(under, world.folder), "a run of the edit stands for the commit"
    of_commit = world.full_run()
    assert said(of_commit, "tree") == clean() and measured.stands(of_commit, world.folder)
    world.edit(APP, "# an edit git was told to overlook")
    assert not measured.stands(of_commit, world.folder), "a run of the commit stands for the edit"
    assert os.path.exists(world.top / APP)
