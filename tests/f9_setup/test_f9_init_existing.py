"""`poisson init` in a folder that already holds a `poisson.toml`.

A setup file can be there before `poisson init` is ever run: a coding agent wrote it, or it came
with the repo. `poisson init` then has nothing to propose. It registers the folder, shows the
file's own four decisions for a person to accept, writes the acceptance when each was accepted,
and plans nothing. Before this, the only way to accept such a file was inside `poisson approve`
on some plan, which goes on to ask whether to run that plan.

A folder with no setup file keeps the proposal, held by the tests of the proposal's walk.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s

#: Another model than the proposal's own, one the price table holds: the file says something the
#: lab's own read of the repo does not, so a screen that shows it is showing the file.
FILE_MODEL = "gpt-4.1-mini"
NOT_PROPOSED = ("O11", "O20", "O23", "O24")


def _own_file(tmp_path: Path) -> tuple[repos.Repo, str]:
    """A repo that came with its own setup file: markers kept, the cap empty, and a model the
    lab's read of the repo would not propose. Not registered. Gives the repo and the file's text."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    proposal = s.propose(repo.folder)
    text = proposal["text"]
    assert text.count(f'requested = "{repos.MODEL}"') == 1
    text = text.replace(f'requested = "{repos.MODEL}"', f'requested = "{FILE_MODEL}"')
    (repo.folder / "poisson.toml").write_text(text, encoding="utf-8")
    return repo, text


def _init(lab: Any, repo: repos.Repo) -> s.Term:
    term = s.Term(["init", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    return term


def _sent_text(lab: Any, mark: int) -> str:
    o12 = [c for c in lab.proxy.seen[mark:] if s.call_id(c["method"], c["path"]) == "O12"]
    assert len(o12) == 1, [s.call_id(c["method"], c["path"]) for c in lab.proxy.seen[mark:]]
    return json.loads(o12[0]["body"])["text"]


def test_f9_init_on_a_folder_with_a_setup_file_walks_that_file_and_accepts_it(served, tmp_path: Path) -> None:
    """The four blocks shown are the file's own; after an `a` on each (the cap typed) the file
    is sent as it stands, markers removed, and `wrote poisson.toml` is printed. Nothing is
    proposed, no plan is made and nothing is asked about a run."""
    lab = served()
    repo, text = _own_file(tmp_path)
    mark = lab.mark()
    term = _init(lab, repo)
    assert f'requested = "{FILE_MODEL}"' in s.plain(term.out), f"the first block shown is not the file's own:\n{s.plain(term.out)[-1500:]}"
    for _ in s.BLOCKS[:3]:
        assert "O12" not in lab.calls(since=mark)
        term.key("a")
    term.key("a")
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.wait_for(s.WROTE)
    code = term.end()
    shown = s.plain(term.out)
    assert code == 0, shown[-1500:]
    sent = lab.calls(since=mark)
    assert not set(NOT_PROPOSED) & set(sent), f"poisson init proposed, planned or started something: {sent}"
    want = s.with_cap(s.unmarked(text), "2.00")
    assert _sent_text(lab, mark) == want
    assert (repo.folder / "poisson.toml").read_text(encoding="utf-8") == want
    assert s.RUN_IT not in shown and "poisson approve" not in shown, "poisson init went on to a plan"
    held = s.registration(repo.folder)
    assert held is not None and held["accepted_at"] is not None


@pytest.mark.parametrize("ending", ["s", "enter", "end of input"])
def test_f9_init_on_a_folder_with_a_setup_file_writes_nothing_when_a_block_is_not_accepted(served, tmp_path: Path, ending: str) -> None:
    """Any `s`, Enter or end of input during the walk ends it: no acceptance is sent and the
    file is as it was."""
    lab = served()
    repo, text = _own_file(tmp_path)
    mark = lab.mark()
    term = _init(lab, repo)
    term.key("a")
    if ending == "s":
        term.key("s")
    elif ending == "enter":
        term.send("\r")
        term.read()
    else:
        term.close_input()
        term.read()
    code = term.end()
    assert code is not None
    sent = lab.calls(since=mark)
    assert "O12" not in sent and not set(NOT_PROPOSED) & set(sent), sent
    assert (repo.folder / "poisson.toml").read_text(encoding="utf-8") == text
    assert s.WROTE not in s.plain(term.out)
    held = s.registration(repo.folder)
    assert held is None or held["accepted_at"] is None


def test_f9_init_on_a_file_already_accepted_as_it_stands_asks_nothing(served, tmp_path: Path) -> None:
    """A file a person accepted and nobody changed since has nothing to accept: `poisson init`
    says so, asks nothing, sends no acceptance and proposes nothing."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    before = (repo.folder / "poisson.toml").read_text(encoding="utf-8")
    mark = lab.mark()
    term = _init(lab, repo)
    code = term.end()
    shown = s.plain(term.out)
    assert code == 0, shown[-1500:]
    sent = lab.calls(since=mark)
    assert "O12" not in sent and not set(NOT_PROPOSED) & set(sent), sent
    assert "accepted as it stands" in shown, shown[-800:]
    assert s.CAP_PROMPT not in shown and s.WROTE not in shown
    assert (repo.folder / "poisson.toml").read_text(encoding="utf-8") == before


def test_f9_init_on_a_file_changed_since_acceptance_shows_only_what_changed(served, tmp_path: Path) -> None:
    """For a file accepted before and changed since, only the decision whose lines differ from
    the accepted text is shown, as a diff; one `a` accepts the file as it now stands."""
    lab = served()
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    file = repo.folder / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8").replace(f'requested = "{repos.MODEL}"', f'requested = "{FILE_MODEL}"'), encoding="utf-8")
    want = file.read_text(encoding="utf-8")
    mark = lab.mark()
    term = _init(lab, repo)
    term.key("a")
    term.wait_for(s.WROTE)
    code = term.end()
    shown = s.plain(term.out)
    assert code == 0, shown[-1500:]
    assert f'+requested = "{FILE_MODEL}"' in shown, shown[-1500:]
    assert "[[scenarios]]" not in shown and s.CAP_PROMPT not in shown, "an unchanged decision was shown again"
    assert _sent_text(lab, mark) == want
    assert not set(NOT_PROPOSED) & set(lab.calls(since=mark))


@pytest.mark.parametrize("piped", ["", "a\na\na\na\n2.00\n"])
def test_f9_init_on_a_folder_with_a_setup_file_and_input_not_a_terminal_writes_nothing(served, tmp_path: Path, piped: str) -> None:
    """With standard input not a terminal the file's own blocks are printed, nothing is sent
    and the file is as it was, whatever is piped in."""
    lab = served()
    repo, text = _own_file(tmp_path)
    mark = lab.mark()
    done = s.poisson("init", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder, stdin=piped)
    assert done.returncode == 0, done.stderr
    assert not {"O12", "O14", "O15"} & set(lab.calls(since=mark)), lab.calls(since=mark)
    assert (repo.folder / "poisson.toml").read_text(encoding="utf-8") == text
    assert f'requested = "{FILE_MODEL}"' in done.stdout, "what was printed is not the file that is there"
    assert "nothing was written" in done.stdout
