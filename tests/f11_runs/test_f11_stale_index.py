"""A comparison's changed files are the files whose content changed, whatever the index's stat data says.

A checkout that was copied (`cp -Rp`), synced or restored keeps every file's content and
modification time, but its files are new inodes, so the stat data git keeps in its index no longer
matches any of them. Asked read-only, without refreshing the index, `git diff --name-only HEAD`
then names every tracked file. The comparison of a working-tree job must still name only the files
whose content differs from HEAD, and the server still writes nothing to the person's index.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from test_f11_arms import ONE, changed_tree

READ_ONLY = ("--no-optional-locks", "-c", "diff.autoRefreshIndex=false")


def _git_read_only(folder: Path, *args: str) -> str:
    done = subprocess.run(["git", *READ_ONLY, *args], cwd=str(folder), capture_output=True, text=True, check=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    return done.stdout


def _copied_back(folder: Path) -> None:
    """Copy the checkout aside with its modification times and back, as `cp -Rp` and a restore do."""
    aside = folder.with_name(folder.name + "-copy")
    shutil.copytree(folder, aside, symlinks=True, copy_function=shutil.copy2)
    shutil.rmtree(folder)
    os.rename(aside, folder)


@pytest.mark.git
def test_a_working_tree_comparison_names_only_the_files_whose_content_changed_on_a_copied_checkout(world: Any) -> None:
    world.baseline(scenarios=ONE)
    changed_tree(world)
    expected = sorted(line[3:] for line in _git_read_only(world.folder, "status", "--porcelain", "--untracked-files=no").splitlines())
    assert expected, "the working tree holds no change"
    _copied_back(world.folder)
    stale = _git_read_only(world.folder, "diff", "--name-only", "HEAD").splitlines()
    assert len(stale) > len(expected), "the copy left the index's stat data matching: nothing to test"
    index = (world.folder / ".git" / "index").read_bytes()
    plan, job = world.compare(arm={"kind": "working_tree"}, scenarios=ONE)
    assert job["status"] == "done", world.log(job["name"])
    comparison = world.api.get(f"/comparisons/{job['name']}").must_be(200).json
    assert sorted(comparison["files"]) == expected, (comparison["files"], expected)
    assert (world.folder / ".git" / "index").read_bytes() == index, "the server wrote the person's index"
