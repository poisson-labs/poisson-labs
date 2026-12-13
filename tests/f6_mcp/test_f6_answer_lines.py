"""F6.13: the server's own lines after the downstream layer's in an answered result, and its
second sentence in a `repo_unknown` refusal.

- `not_known` when `answer.whole` is false: what is not known is not nothing, and the changed
  files do not answer it.
- `install_file` on a working-tree answer whose changes hold files `poisson mcp install` writes
  (its three config files and its skill files) that are untracked: they count as changes until
  they are committed.
- After the downstream layer's sentence in a `repo_unknown` refusal: until then, this tool
  cannot say what the changes reach. No other refusal changes.

None of these sentences holds a name or a path (F6.14).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Any

import pytest
from f6_support import (
    INSTALL_FILE_MANY,
    INSTALL_FILE_ONE,
    NODE,
    NOT_KNOWN,
    NOT_KNOWN_LINE,
    REPO_UNKNOWN_MORE,
    WORDS,
    Box,
    answered,
    refused,
)

GIT = shutil.which("git")
CONFIGS = (".mcp.json", ".cursor/mcp.json", ".codex/config.toml")
SKILLS = (".claude/skills/poisson-setup/SKILL.md", ".agents/skills/poisson-setup/SKILL.md",
          ".cursor/skills/poisson-setup/SKILL.md")


def _git(box: Box, *args: str) -> str:
    assert GIT is not None
    done = subprocess.run([GIT, "-C", str(box.project), *args], capture_output=True, text=True, check=True,
                          env={"HOME": str(box.home), "PATH": os.path.dirname(GIT), "GIT_CONFIG_NOSYSTEM": "1",
                               "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
    return done.stdout


@pytest.fixture
def checkout(box: Box) -> Box:
    """The box's project made a real checkout, with poisson.toml committed, and git on the
    server's PATH beside the box's own folder."""
    if GIT is None:
        pytest.fail("git is not on PATH")
    shutil.rmtree(box.project / ".git")
    _git(box, "init", "-q")
    box.setup()
    _git(box, "add", "poisson.toml")
    _git(box, "commit", "-q", "-m", "setup")
    return box


def _env(box: Box) -> dict[str, str]:
    assert GIT is not None
    return {"PATH": f"{box.bin}{os.pathsep}{os.path.dirname(GIT)}"}


def _write(box: Box, *paths: str) -> None:
    for path in paths:
        file = box.project / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("{}\n", encoding="utf-8")


def _abouts(doc: dict[str, Any]) -> list[str]:
    return [line["about"] for line in doc["answer"]["lines"]]


# --- not_known ------------------------------------------------------------------------------------


def test_an_answer_that_is_not_whole_ends_with_the_not_known_line(box: Box) -> None:
    box.setup()
    doc = box.ask_one(NODE).doc
    assert doc["answer"]["whole"] is False
    assert doc["answer"]["lines"][-1] == NOT_KNOWN_LINE
    assert doc["answer"]["lines"][:-1] == WORDS["lines"], "F7's lines come first, unchanged"
    assert NOT_KNOWN == ("What is not known here is not the same as nothing, and the changed files' contents, "
                         "names and line counts do not answer it.")


def test_a_whole_answer_has_no_not_known_line(box: Box) -> None:
    box.setup()
    box.script(answered(box.envelope(), words={**WORDS, "whole": True}))
    doc = box.ask_one(NODE).doc
    assert doc["answer"]["whole"] is True
    assert "not_known" not in _abouts(doc)
    assert doc["answer"]["lines"] == WORDS["lines"]


def test_the_not_known_line_is_in_every_form_of_one_answer(box: Box) -> None:
    box.setup()
    made = box.ask({**NODE, "brief": False}, NODE, {**NODE, "brief": True})
    assert [call.doc["answer"] for call in made] == [made[0].doc["answer"]] * 3
    assert made[0].doc["answer"]["lines"][-1] == NOT_KNOWN_LINE


# --- install_file ---------------------------------------------------------------------------------


def test_one_untracked_file_install_wrote_gives_the_one_file_line(checkout: Box) -> None:
    _write(checkout, ".mcp.json")
    doc = checkout.ask_one({"ask": "working_tree"}, env=_env(checkout)).doc
    assert doc["result"] == "answered"
    assert doc["answer"]["lines"][-1] == {"about": "install_file", "sentence": INSTALL_FILE_ONE, "next": None}
    assert _abouts(doc)[-2] == "not_known", "not_known first, then install_file"
    assert INSTALL_FILE_ONE == ("One changed file is the one poisson mcp install wrote for this repo; it counts as a "
                                "change until it is committed.")


@pytest.mark.parametrize("paths", [(".mcp.json", SKILLS[0]), (*CONFIGS, *SKILLS)], ids=["two", "all six"])
def test_several_untracked_files_install_wrote_give_their_count(checkout: Box, paths: tuple[str, ...]) -> None:
    _write(checkout, *paths, "agent/new.py")
    doc = checkout.ask_one({"ask": "working_tree"}, env=_env(checkout)).doc
    line = doc["answer"]["lines"][-1]
    assert line == {"about": "install_file", "sentence": INSTALL_FILE_MANY.format(n=len(paths)), "next": None}
    assert line["sentence"].startswith(f"{len(paths)} changed files are the ones poisson mcp install wrote")


def test_install_files_once_committed_or_ignored_give_no_line(checkout: Box) -> None:
    _write(checkout, ".mcp.json", SKILLS[0])
    _git(checkout, "add", ".mcp.json", SKILLS[0])
    _git(checkout, "commit", "-q", "-m", "install")
    (checkout.project / ".mcp.json").write_text('{"changed": true}\n', encoding="utf-8")
    _write(checkout, ".codex/config.toml")
    (checkout.project / ".gitignore").write_text(".codex/\n", encoding="utf-8")
    doc = checkout.ask_one({"ask": "working_tree"}, env=_env(checkout)).doc
    assert doc["result"] == "answered"
    assert "install_file" not in _abouts(doc), "a committed file and an ignored one are not counted"


@pytest.mark.parametrize("given", [NODE, {"ask": "files", "files": [".mcp.json"]}, {"ask": "pull_request"}],
                         ids=["node", "files", "pull_request"])
def test_only_a_working_tree_answer_has_the_install_line(checkout: Box, given: dict[str, Any]) -> None:
    _write(checkout, ".mcp.json")
    doc = checkout.ask_one(given, env=_env(checkout)).doc
    assert doc["result"] == "answered"
    assert "install_file" not in _abouts(doc)


def test_no_checkout_gives_no_install_line(box: Box) -> None:
    box.setup()
    _write(box, ".mcp.json")
    doc = box.ask_one({"ask": "working_tree"}).doc
    assert doc["result"] == "answered"
    assert "install_file" not in _abouts(doc)


def test_the_install_line_is_read_with_git_ls_files_and_nothing_else(checkout: Box) -> None:
    """The server starts one program for it, git, to list untracked files; it writes nothing."""
    _write(checkout, ".mcp.json")
    before = _git(checkout, "status", "--porcelain", "--untracked-files=all")
    checkout.ask_one({"ask": "working_tree"}, env=_env(checkout))
    programs = [entry["args"] for entry in checkout.audit("program")]
    assert programs, "the server asked git"
    for args in programs:
        command = args[1] if len(args) > 1 else args[0]
        assert isinstance(command, list) and os.path.basename(command[0]) == "git", command
        assert "ls-files" in command and "--others" in command and "--exclude-standard" in command, command
    assert _git(checkout, "status", "--porcelain", "--untracked-files=all") == before
    # git's standard input is the null device, opened for reading and writing; no file is written.
    assert [entry for entry in checkout.audit("write") if entry["args"] != [os.devnull]] == []


def test_a_refused_working_tree_ask_has_no_install_line(checkout: Box) -> None:
    _write(checkout, ".mcp.json")
    checkout.script(refused())
    doc = checkout.ask_one({"ask": "working_tree"}, env=_env(checkout)).doc
    assert doc["result"] == "refused" and doc["answer"] is None


# --- repo_unknown ---------------------------------------------------------------------------------


def test_repo_unknown_gains_the_servers_second_sentence(box: Box) -> None:
    box.setup()
    f7 = ("Poisson does not know which repo this checkout is, so it will not answer from the working tree or a "
          "pull request. It does not guess from a folder's name.")
    box.script(refused(reason="repo_unknown", sentence=f7, next="poisson mcp install --here NAME", library=None))
    doc = box.ask_one({"ask": "working_tree"}).doc
    assert doc["refusal"]["sentence"] == f"{f7} {REPO_UNKNOWN_MORE}"
    assert doc["refusal"]["next"] == "poisson mcp install --here NAME"
    assert REPO_UNKNOWN_MORE == ("Until then, this tool cannot say what these changes reach, and their contents do not "
                                 "answer that.")


@pytest.mark.parametrize("reason", ["partial_clone", "git_failed", "invalid_map", "not_a_checkout"])
def test_no_other_refusal_changes(box: Box, reason: str) -> None:
    box.setup()
    given = refused(reason=reason)
    box.script(given)
    doc = box.ask_one({"ask": "working_tree"}).doc
    assert doc["refusal"]["sentence"] == given["sentence"]


def test_the_new_sentences_hold_no_name_or_path() -> None:
    for sentence in (NOT_KNOWN, INSTALL_FILE_ONE, INSTALL_FILE_MANY, REPO_UNKNOWN_MORE):
        assert ".mcp.json" not in sentence and "/" not in sentence and "SKILL" not in sentence
