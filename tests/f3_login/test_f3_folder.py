"""A yes is one folder's: which folder is a system, and which folder a yes was given for."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import f3_lab
import f3_lines as lines
import pytest
from f3_support import Box, StandIn

QUESTION = lines.QUESTION


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


def git(folder: Path, *words: str) -> None:
    subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@b.example", "-c", "commit.gpgsign=false", *words], cwd=folder, check=True,
                   capture_output=True, env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull})


def a_repo(box: Box) -> None:
    git(box.project, "init", "-q")
    git(box.project, "add", "poisson.toml")
    git(box.project, "commit", "-q", "-m", "the setup")


def named(text: str, name: str) -> str:
    return text.replace('name = "cs-agents"', f'name = "{name}"')


def sends_nothing_until_asked(box: Box, cloud: StandIn, lab: f3_lab.LabStand, folder: Path, name: str) -> None:
    """A folder registered under this name, with the first folder's `[system] id` and the setting on."""
    lab.set_send(True, name)
    lab.made(f"{name}-compare-1", system=name)
    box.clock.advance(5)
    cloud.requests.clear()
    for word in ("now", "earlier", f"{name}-compare-1"):
        assert box.at_terminal("cloud", "send", word, cwd=folder).out == lines.missing("no yes")
    assert "not asked yet. poisson cloud send on" in box.run("cloud", cwd=folder).out
    # The chat asks, and says from where these results are sent already.
    ran = box.chat("n\n", cwd=folder)
    assert lines.ask_elsewhere(str(box.project)) + QUESTION.replace("cs-agents'", f"{name}'s") in ran.out, ran.out
    assert cloud.received("C1") == cloud.received("C2") == []
    assert [(one["folder"], one["send"]) for one in box.answers()] == [(str(box.project), "yes"), (str(folder), "no")]


# --- (a) the same name: no system ---------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["a copy", "a clone", "a git worktree"])
def test_f3_53_a_second_folder_under_the_same_name_is_no_system(box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: str) -> None:
    box.sends(cloud)
    a_repo(box)
    other = box.home / "work" / "second"
    if how == "a copy":
        shutil.copytree(box.project, other)
    elif how == "a clone":
        git(box.project, "clone", "-q", str(box.project), str(other))
    else:
        git(box.project, "worktree", "add", "-q", str(other))
    assert (other / "poisson.toml").read_bytes() == (box.project / "poisson.toml").read_bytes()
    lab.made(lines.RESULT)
    before = box.answers_file.read_bytes()
    cloud.requests.clear()
    for word in ("on", "off", "now", "earlier", lines.RESULT):
        ran = box.at_terminal("cloud", "send", word, cwd=other)
        assert (ran.code, ran.out) == (1, lines.NO_SYSTEM)
    assert QUESTION not in box.chat(cwd=other).out
    assert box.answers_file.read_bytes() == before and cloud.received("C1") == [] and cloud.received("C2") == []
    # The first folder's yes stands.
    assert box.at_terminal("cloud", "send", "now").out == lines.sent()


# --- (b), (c) another name and the same id -----------------------------------------------------------------------------


def test_f3_53_a_copy_under_another_name_is_asked_and_told_which_folder_sends_already(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    other = box.home / "work" / "second"
    shutil.copytree(box.project, other)
    (other / "poisson.toml").write_text(named((other / "poisson.toml").read_text(encoding="utf-8"), "second"), encoding="utf-8")
    lab.register(other, "second")
    sends_nothing_until_asked(box, cloud, lab, other, "second")


@pytest.mark.parametrize("how", ["a .git file", "a HEAD and a commondir", "a worktree's own entry"])
def test_f3_53_what_a_folder_says_of_git_gets_it_no_yes(box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: str) -> None:
    """Each makes git answer the first repository's store."""
    box.sends(cloud)
    a_repo(box)
    store = box.project / ".git"
    other = box.home / "work" / "second"
    other.mkdir()
    if how == "a .git file":
        (other / ".git").write_text(f"gitdir: {store}\n", encoding="utf-8")
        folder = other
    elif how == "a HEAD and a commondir":
        folder = other / "inner"
        for part in ("objects", "refs"):
            (folder / part).mkdir(parents=True)
        (folder / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (folder / "commondir").write_text(f"{store}\n", encoding="utf-8")
    else:
        git(box.project, "worktree", "add", "-q", "--detach", str(box.home / "work" / "third"))
        (other / ".git").write_text(f"gitdir: {store / 'worktrees' / 'third'}\n", encoding="utf-8")
        folder = other
    (folder / "poisson.toml").write_text(named(lab.box.project.joinpath("poisson.toml").read_text(encoding="utf-8"), "second"), encoding="utf-8")
    lab.register(folder, "second")
    sends_nothing_until_asked(box, cloud, lab, folder, "second")


# --- (d) another folder at the same path ---------------------------------------------------------------------------------


def test_f3_53_another_folder_moved_to_its_path_is_asked(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    other = box.home / "work" / "another"
    shutil.copytree(box.project, other)         # made while the first stands, so it has a number of its own on disk
    box.project.rename(box.home / "work" / "moved-away")
    other.rename(box.project)
    lab.made(lines.RESULT)
    cloud.requests.clear()
    assert box.at_terminal("cloud", "send", "now").out == lines.missing("no yes")
    assert QUESTION in box.chat("n\n").out and cloud.received("C1") == []


def test_f3_53_the_first_folder_moved_is_asked_where_it_is_now(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    moved = box.home / "work" / "moved"
    box.project.rename(moved)
    lab.register(moved, "cs-agents")
    lab.made(lines.RESULT)
    assert box.at_terminal("cloud", "send", "now", cwd=moved).out == lines.missing("no yes")


# --- (e), (f) links ------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("by", ["a symbolic link", "a subfolder", "--dir and a link"])
def test_f3_53_the_first_folder_by_another_way_in_sends_under_its_yes(box: Box, cloud: StandIn, lab: f3_lab.LabStand, by: str) -> None:
    box.sends(cloud)
    a_repo(box)
    inner = box.project / "src" / "agents"
    inner.mkdir(parents=True)
    link = box.home / "a-link"
    link.symlink_to(box.project)
    lab.made(lines.RESULT)
    if by == "--dir and a link":
        ran = box.at_terminal("cloud", "send", "now", "--dir", str(link), cwd=box.home)
    else:
        ran = box.at_terminal("cloud", "send", "now", cwd=link if by == "a symbolic link" else inner)
    assert ran.out == lines.sent()
    assert QUESTION not in box.chat(cwd=link if by == "a symbolic link" else inner if by == "a subfolder" else None).out


def test_f3_53_a_setup_file_above_a_link_into_the_first_folder_is_its_own_folders(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """`--dir` takes a path by its names, so `outer/link` is looked in and then `outer`, though git stands
    where the link leads."""
    box.sends(cloud)
    a_repo(box)
    inner = box.project / "src"
    inner.mkdir()
    outer = box.home / "work" / "outer"
    outer.mkdir()
    (outer / "poisson.toml").write_text(named(box.project.joinpath("poisson.toml").read_text(encoding="utf-8"), "outer"), encoding="utf-8")
    (outer / "link").symlink_to(inner)
    git(outer, "init", "-q")
    lab.made(lines.RESULT)
    lab.made("outer-compare-1", system="cs-agents")
    where = ("--dir", str(outer / "link"))
    cloud.requests.clear()
    assert box.at_terminal("cloud", "send", "now", *where, cwd=box.home).out == lines.NO_SYSTEM
    lab.register(outer, "outer")
    assert box.at_terminal("cloud", "send", "now", *where, cwd=box.home).out == lines.missing("no yes")
    assert cloud.requests == []


# --- which folder is a system -------------------------------------------------------------------------------------------------------


def test_a_folder_is_no_system_by_what_a_file_inside_it_says(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    other = box.home / "work" / "second"
    inside = other / ".poisson" / "lab" / "systems"
    inside.mkdir(parents=True)
    (other / "poisson.toml").write_bytes((box.project / "poisson.toml").read_bytes())
    (inside / "cs-agents.json").write_text(json.dumps({"schema": "poisson.lab.system_pointer/1", "folder": str(other)}), encoding="utf-8")
    assert box.at_terminal("cloud", "send", "now", cwd=other).out == lines.NO_SYSTEM


def test_an_answer_in_a_folder_is_not_read(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """A yes that came with a repository, wherever in it, is nobody's on this machine."""
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    lab.set_send(True)
    box.signed_in(cloud)
    entry = {"address": cloud.address, "team": lines.TEAM, "folder": str(box.project), "folder_id": str(box.project.stat().st_ino),
             "system_id": "cs-agents-prod", "send": "yes", "at": "2026-01-01T00:00:00Z", "earlier": None}
    for at in (".poisson/cloud", ".poisson/lab", ".poisson"):
        (box.project / at).mkdir(parents=True, exist_ok=True)
        (box.project / at / "answers.json").write_text(json.dumps({"schema": "poisson.lab.cloud_answers/1", "answers": [entry]}), encoding="utf-8")
    lab.made(lines.RESULT)
    assert box.at_terminal("cloud", "send", "now").out == lines.missing("no yes") and cloud.received("C1") == []
