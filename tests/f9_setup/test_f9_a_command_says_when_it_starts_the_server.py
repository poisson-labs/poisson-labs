"""A command that starts the lab's local server says so.

`poisson init`, `poisson setup` and `poisson approve` start the local server when it is down.
The server keeps running after the command ends, so the command says in one line that it
started it, where it answers, and that `poisson down` stops it. A server that was already
running is not announced.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

PORT = 7991
LINE = f"started the lab's local server at localhost:{PORT}. it keeps running after this command; poisson down stops it."


class _Reply:
    ok = False
    status = 503
    body: dict[str, Any] = {}

    def sentence(self) -> str:
        return "refused, for the test"


class _Lab:
    port = PORT

    def get(self, path: str, body: Any = None, **options: Any) -> _Reply:
        return _Reply()

    post = put = get

    def system_of(self, folder: str) -> None:
        return None

    def decided_by(self, name: str | None = None) -> dict[str, Any]:
        """As the client's off a team container: the name given, and nothing when none was."""
        return {"by": name} if name else {}


def _world(monkeypatch: pytest.MonkeyPatch, *, running: bool) -> list[list[str]]:
    """The client's two looks at the machine: whether a server answers, and `poisson up`."""
    from poisson_labs import setup_cli
    from poisson_labs.server import client

    ran: list[list[str]] = []
    state = {"up": running}

    def find(name: str, **options: Any) -> _Lab | None:
        return _Lab() if state["up"] else None

    def run(argv: list[str], **options: Any) -> subprocess.CompletedProcess:
        ran.append(list(argv))
        state["up"] = True
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(client, "find", find)
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(setup_cli, "at_terminal", lambda: True)
    return ran


def _call(command: str, folder: Path) -> int:
    from poisson_labs import setup_cli

    if command == "init":
        return setup_cli.init(str(folder))
    if command == "setup":
        (folder / "poisson.toml").write_text('[system]\nname = "desk"\n', encoding="utf-8")
        return setup_cli.setup(str(folder))
    return setup_cli.approve("desk-1")


@pytest.mark.parametrize("command", ["init", "setup", "approve"])
def test_a_command_that_starts_the_server_says_so_in_one_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                               capsys: pytest.CaptureFixture[str], command: str) -> None:
    ran = _world(monkeypatch, running=False)
    _call(command, tmp_path)
    assert [argv[1:] for argv in ran] == [["-m", "poisson_labs", "up"]], ran
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == f"poisson {command}: {LINE}", lines
    assert sum("started the lab's local server" in line for line in lines) == 1, lines


@pytest.mark.parametrize("command", ["init", "setup", "approve"])
def test_a_server_that_was_already_running_is_not_announced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                           capsys: pytest.CaptureFixture[str], command: str) -> None:
    ran = _world(monkeypatch, running=True)
    _call(command, tmp_path)
    assert ran == []
    assert "started the lab's local server" not in capsys.readouterr().out


def test_poisson_open_says_it_too_on_standard_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                     capsys: pytest.CaptureFixture[str]) -> None:
    """`poisson open FILE` prints its own lines on standard error, and this one with them."""
    from poisson_labs.github import _open

    _world(monkeypatch, running=False)
    file = tmp_path / "result.json"
    file.write_text("{}", encoding="utf-8")
    _open.main([str(file)])
    assert f"poisson open: {LINE}" in capsys.readouterr().err.splitlines()
