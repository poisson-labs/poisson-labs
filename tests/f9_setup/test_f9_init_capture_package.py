"""`poisson init` for an agent whose framework needs a capture package that is not installed.

The setup file it writes names the instrumentor that records the agent's steps. The package of the
plain OpenAI client and of the OpenAI Agents SDK comes with the lab. For any other framework `init`
says, as it writes the file, the one command that installs it, and ends with the command that then
runs the plan it made: the same plan starts once the package is there.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s

PACKAGE = "openinference-instrumentation-anthropic==2.1.7"
SAID = "to record this agent's steps, install its capture package: "


def _anthropic(folder: Path) -> repos.Repo:
    """The Anthropic client's agent, on a model the price table holds, so nothing else holds its plan back."""
    repo = repos.anthropic(folder, checkout=False)
    app = folder / "agent" / "app.py"
    text = app.read_text(encoding="utf-8")
    assert text.count("claude-sonnet-4-5") == 1
    app.write_text(text.replace("claude-sonnet-4-5", "claude-sonnet-5-5"), encoding="utf-8")
    repos.git(folder, "init", "-q", "-b", "main")
    repo.commit("the shop's agent")
    return repo


def _to_the_end(lab: Any, repo: repos.Repo, *, ready: bool) -> list[str]:
    term = s.Term(["init", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    term.key("A")
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.wait_for(s.WROTE)
    if ready:
        term.wait_for(s.RUN_IT)
        term.send("\r")
    term.end()
    return [line.rstrip() for line in s.plain(term.out).splitlines()]


def test_the_command_is_said_as_the_file_is_written_and_the_plan_waits(served: Any, tmp_path: Path) -> None:
    lines = _to_the_end(served(), _anthropic(tmp_path / repos.SYSTEM), ready=False)
    said = [line for line in lines if line.startswith(SAID)]
    assert len(said) == 1 and PACKAGE in said[0], lines[-25:]
    assert lines[lines.index(s.WROTE) + 1] == said[0]
    command = said[0].removeprefix(SAID)
    end = [line for line in lines if line][-3:]
    assert end[0].startswith("not ready  The capture package for [capture] instrument in poisson.toml is not installed here"), end
    assert end[1] == f"next       {command}" and end[2].startswith("then       poisson approve "), end


@pytest.mark.parametrize("shape", ["chat", "agents"])
def test_nothing_is_said_where_the_package_came_with_the_lab(served: Any, tmp_path: Path, shape: str) -> None:
    lines = _to_the_end(served(), repos.BUILDERS[shape](tmp_path / repos.SYSTEM), ready=True)
    assert not [line for line in lines if "capture package" in line], lines[-25:]


def test_a_file_that_was_there_and_is_accepted_as_it_stands_says_it_too(served: Any, tmp_path: Path) -> None:
    lab, repo = served(), _anthropic(tmp_path / repos.SYSTEM)
    (repo.folder / "poisson.toml").write_text(s.accepted_text(s.propose(repo.folder)), encoding="utf-8")
    term = s.Term(["init", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    for _ in s.BLOCKS:
        term.key("a")
    term.wait_for(s.WROTE)
    term.end()
    lines = [line.rstrip() for line in s.plain(term.out).splitlines() if line.strip()]
    assert lines[-2] == s.WROTE and lines[-1].startswith(SAID) and PACKAGE in lines[-1], lines[-8:]
