"""After `poisson init` writes the setup file it asks, at the same terminal, whether to run the
plan for one conversation it shows. Only `y` starts it (O24, once); Enter, `n` and the end of
input start nothing, and the plan stays, named with the command that approves it later. A plan
that is not ready says why and asks nothing."""

from __future__ import annotations

from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s

NOT_STARTED = "not started."


def _accepted(lab, repo: repos.Repo) -> s.Term:
    """`poisson init` at a terminal, all four blocks accepted and the cap typed."""
    term = s.Term(["init", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    term.key("A")
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.wait_for(s.WROTE)
    return term


def test_the_question_is_asked_after_the_file_is_written_and_the_plan_shown(served, tmp_path: Path) -> None:
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    mark = lab.mark()
    term = _accepted(lab, repo)
    term.wait_for(s.RUN_IT)
    shown = s.plain(term.out)
    assert shown.index(s.WROTE) < shown.index(" plan ") < shown.index(s.RUN_IT), shown[-1500:]
    sent = lab.calls(since=mark)
    assert sent.index("O12") < sent.index("O20") and "O24" not in sent, sent
    term.send("\r")
    term.end()


@pytest.mark.parametrize("answer", ["enter", "n", "end of input", "Y"])
def test_anything_but_y_starts_nothing_and_names_the_command_for_later(served, tmp_path: Path, answer: str) -> None:
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    mark = lab.mark()
    term = _accepted(lab, repo)
    term.wait_for(s.RUN_IT)
    if answer == "end of input":
        term.close_input()
    else:
        term.send("\r" if answer == "enter" else answer)
    code = term.end()
    shown = s.plain(term.out)
    assert "O24" not in lab.calls(since=mark), lab.calls(since=mark)
    assert NOT_STARTED in shown[shown.index(s.RUN_IT):], shown[-800:]
    assert "next  poisson approve " in shown[shown.index(s.RUN_IT):], shown[-800:]
    assert code == 0, code


def test_y_starts_the_plan_shown_once(served, tmp_path: Path) -> None:
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    mark = lab.mark()
    term = _accepted(lab, repo)
    term.wait_for(s.RUN_IT)
    term.send("y")
    term.wait_for("started  ")
    term.end(limit=90)
    sent = lab.calls(since=mark)
    assert sent.count("O24") == 1, sent
    assert sent.index("O12") < sent.index("O20") < sent.index("O24"), sent
    started = [c for c in lab.proxy.seen[mark:] if s.call_id(c["method"], c["path"]) == "O24"][0]
    plans = [c for c in lab.proxy.seen[mark:] if s.call_id(c["method"], c["path"]) == "O20"]
    assert len(plans) == 1, "more than one plan was made"
    assert "/plans/" in started["path"] and started["path"].endswith("/start")
    assert NOT_STARTED not in s.plain(term.out)
