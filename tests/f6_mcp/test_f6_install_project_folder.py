"""Which folder `poisson mcp install` takes as the project when no repo of its own holds the
folder it is run in. Install writes only inside the project.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from f6_support import Box

SAID = (
    "no  this folder is in no repo of its own, and the repo above it is your home folder, so nothing was written. "
    "run git init here, then run this again."
)
OPTIONS = [
    ("--for", "claude-code"),
    ("--for", "claude-code", "--skill"),
    ("--for", "cursor", "--skill"),
    ("--for", "codex", "--skill"),
    ("--for", "generic"),
    ("--here", "cs-agents"),
    ("--accept",),
]
IDS = ["claude-code", "claude-code-skill", "cursor-skill", "codex-skill", "generic", "here", "accept"]


def _home_in_git(box: Box, *below: str) -> Path:
    """The home folder is a repo, and a folder in it that is none holds a setup file."""
    (box.home / ".git").mkdir()
    folder = box.home.joinpath(*below)
    folder.mkdir(parents=True, exist_ok=True)
    box.setup(at=folder)
    for client in ("claude-code", "cursor", "codex"):
        box.client(client)
    return folder


@pytest.mark.parametrize("options", OPTIONS, ids=IDS)
@pytest.mark.parametrize("by", ["cwd", "dir"])
def test_install_writes_only_inside_the_project_below_the_home_folder(box: Box, options: tuple[str, ...], by: str) -> None:
    folder = _home_in_git(box, "code", "desk")
    before = box.picture()
    if by == "cwd":
        ran = box.install(*options, cwd=folder)
    else:
        ran = box.install(*options, "--dir", str(folder), cwd=box.root)
    assert box.picture() == before, "something was written"
    assert (ran.code, ran.out, ran.err) == (1, "", SAID + "\n")
    assert box.calls("write_registration") == []


def test_it_is_said_before_a_missing_setup_file_is(box: Box) -> None:
    folder = _home_in_git(box, "code", "desk")
    (folder / "poisson.toml").unlink()
    ran = box.install("--accept", cwd=folder)
    assert (ran.code, ran.err) == (1, SAID + "\n")


@pytest.mark.parametrize("by", ["cwd", "dir"])
def test_the_home_folder_is_the_project_when_the_command_is_run_in_it(box: Box, by: str) -> None:
    _home_in_git(box)
    ran = box.install("--for", "claude-code", "--skill", *(("--dir", str(box.home)) if by == "dir" else ()),
                      cwd=box.home if by == "cwd" else box.root)
    assert ran.code == 0, ran.said
    assert (box.home / ".mcp.json").is_file()


def test_after_git_init_the_folder_is_the_project(box: Box) -> None:
    folder = _home_in_git(box, "code", "desk")
    (folder / ".git").mkdir()
    ran = box.install("--for", "claude-code", "--skill", cwd=folder)
    assert ran.code == 0, ran.said
    assert (folder / ".mcp.json").is_file() and not (box.home / ".mcp.json").exists()
    assert not (box.home / ".claude").exists()


def test_with_no_repo_above_the_folder_itself_is_the_project(box: Box) -> None:
    folder = _home_in_git(box, "code", "desk")
    (box.home / ".git").rmdir()
    ran = box.install("--for", "claude-code", cwd=folder)
    assert ran.code == 0, ran.said
    assert (folder / ".mcp.json").is_file() and not (box.home / ".mcp.json").exists()


def test_a_repo_below_the_home_folder_is_the_project_from_any_folder_of_it(box: Box) -> None:
    _home_in_git(box, "code", "desk", "agent")
    (box.home / "code" / "desk" / ".git").mkdir()
    ran = box.install("--for", "claude-code", cwd=box.home / "code" / "desk" / "agent")
    assert ran.code == 0, ran.said
    assert (box.home / "code" / "desk" / ".mcp.json").is_file()
