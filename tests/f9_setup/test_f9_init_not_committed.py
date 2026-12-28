"""`poisson init` writes poisson.toml into the person's checkout. Until it is committed it is in every
diff the lab shows, so the command ends by saying to commit it, once the first conversation has run."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s

LINE = "next  commit poisson.toml, then poisson"
PLAN = {"name": "shop-agent-smoke-1", "system": repos.SYSTEM, "ready": True, "not_ready": None}


def ends(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], folder: Path, *, answer: str = "y", status: str = "done") -> list[str]:
    """The lines `poisson init` ends on, from the question about its first conversation."""
    from poisson_labs import setup_cli
    from poisson_labs.server import client

    monkeypatch.setattr(setup_cli, "key", lambda *_: answer)
    monkeypatch.setattr(setup_cli, "_start", lambda lab, name: SimpleNamespace(status=202, body={"name": name}))
    monkeypatch.setattr(setup_cli, "_follow", lambda lab, name, **_: 1 if status == "failed" else 0)
    monkeypatch.setattr(client, "open_page", lambda lab, route: ("http://localhost:7878" + route, True))
    lab: Any = SimpleNamespace(get=lambda path: SimpleNamespace(ok=True, body={"status": status}))
    setup_cli._first_conversation(lab, PLAN, str(folder))
    return [line for line in capsys.readouterr().out.splitlines() if line.strip()]


@pytest.fixture
def repo(tmp_path: Path) -> repos.Repo:
    made = repos.chat(tmp_path / repos.SYSTEM)
    (made.folder / "poisson.toml").write_text("[system]\n", encoding="utf-8")
    return made


def test_it_ends_on_committing_the_file_it_wrote(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], repo: repos.Repo) -> None:
    lines = ends(monkeypatch, capsys, repo.folder)
    assert lines[-1] == LINE and lines.count(LINE) == 1, lines


def test_an_edit_to_a_committed_file_is_to_be_committed_too(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
                                                            repo: repos.Repo) -> None:
    repo.commit("the setup")
    assert LINE not in ends(monkeypatch, capsys, repo.folder), "it is committed as it stands"
    (repo.folder / "poisson.toml").write_text("[system]\nname = 1\n", encoding="utf-8")
    assert ends(monkeypatch, capsys, repo.folder)[-1] == LINE


@pytest.mark.parametrize(("answer", "status"), [("n", "done"), ("y", "stopped"), ("y", "failed")])
def test_it_is_not_said_where_no_conversation_ran_to_its_end(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
                                                             repo: repos.Repo, answer: str, status: str) -> None:
    assert LINE not in ends(monkeypatch, capsys, repo.folder, answer=answer, status=status)


def test_a_folder_that_is_no_checkout_has_no_such_line(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    (tmp_path / "poisson.toml").write_text("[system]\n", encoding="utf-8")
    assert LINE not in ends(monkeypatch, capsys, tmp_path)


def test_the_command_itself_ends_on_it(served: Any, tmp_path: Path) -> None:
    """At a real terminal, from the four blocks to the end of the first conversation."""
    lab = served()
    made = repos.chat(tmp_path / repos.SYSTEM)
    term = s.Term(["init", "--dir", str(made.folder)], env=lab.environ(), cwd=made.folder)
    term.read(quiet=1.5, limit=60)
    term.key("A")
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.wait_for(s.RUN_IT)
    term.send("y")
    term.end(limit=90)
    lines = [line.rstrip() for line in s.plain(term.out).splitlines() if line.strip()]
    assert lines[-1] == LINE, lines[-8:]
