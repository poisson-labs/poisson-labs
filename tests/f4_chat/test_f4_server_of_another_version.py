"""The chat as it opens after an upgrade: a server the release before started is moved to this
version, or left while a run is going on, and one line says which. Nothing is started where none
was running."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import poisson_labs
from poisson_labs.server import client, command
from test_f4_first_run_dashboard import Out, _session

NOW = poisson_labs.__version__
MOVED = f"The lab's server was still version 0.0.9. It now runs {NOW}."
LEFT = "The lab's server is still version 0.0.9 and a run is going on. When the run ends: poisson down, then poisson up."


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, Any]:
    """One running server, as the chat's client finds it, and what was done to it."""
    held: dict[str, Any] = {"up": True, "version": "0.0.9", "going": False, "holds": True, "did": []}

    class Lab(client.Lab):
        def get(self, path: str, *_: Any, **__: Any) -> Any:
            assert path == "/contract", path
            return client.Reply(200, {"backend": {"name": "poisson-labs", "version": held["version"]}})

    def find(word: str, **_: Any) -> Any:
        return Lab(7878, "token", "install", word, tmp_path) if held["up"] else None

    def end(home: Path, port: int) -> bool:
        held["did"].append("stopped")
        held["up"] = False
        return True

    def run(args: list[str], **_: Any) -> Any:
        held["did"].append("started")
        held.update(up=True, version=NOW)
        return type("Done", (), {"returncode": 0, "stderr": b""})()

    monkeypatch.setattr(client, "find", find)
    monkeypatch.setattr(command, "end_server", end)
    monkeypatch.setattr(command, "serving", lambda home: held["holds"])
    monkeypatch.setattr(command, "free", lambda home, port: not held["going"])
    monkeypatch.setattr("subprocess.run", run)
    monkeypatch.delenv(client.TEAM_VARIABLE, raising=False)
    return held


def opened(tmp_path: Path) -> list[str]:
    session = _session(tmp_path)
    out: Out = session.out
    session._server_of_this_version()
    return out.lines


def test_a_server_of_the_release_before_is_moved_and_one_line_says_so(server: dict[str, Any], tmp_path: Path) -> None:
    assert opened(tmp_path) == [MOVED]
    assert server["did"] == ["stopped", "started"]


def test_one_with_a_run_going_on_is_left(server: dict[str, Any], tmp_path: Path) -> None:
    server["going"] = True
    assert opened(tmp_path) == [LEFT] and server["did"] == []


@pytest.mark.parametrize("state", [{"version": NOW}, {"up": False}, {"holds": False}, {"version": "99.0.0"}, {"version": "0.0.9+ours"}],
                         ids=["this version", "none running", "no server holds this home", "a later version", "a version with no place in the order"])
def test_nothing_is_said_or_started_otherwise(server: dict[str, Any], tmp_path: Path, state: dict[str, Any]) -> None:
    server.update(state)
    assert opened(tmp_path) == [] and server["did"] == []


@pytest.mark.parametrize("before", [True, False])
def test_the_chat_looks_as_it_opens(server: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, before: bool) -> None:
    """A first opening looks as well as a later one: the folder already holds a setup file."""
    session = _session(tmp_path)
    session.out.banner = lambda **_: None
    monkeypatch.setattr(session.files, "opened_before", lambda: before)
    monkeypatch.setattr(session, "_setup_look", lambda: None)
    monkeypatch.setattr(session, "send_results", lambda **_: None)
    monkeypatch.setattr(session, "_choose", lambda: None)
    monkeypatch.setattr(session.results, "probe", lambda *_: None)
    monkeypatch.setattr(session.runs, "look", lambda: None)
    session.open()
    assert session.out.lines.count(MOVED) == 1 and server["did"] == ["stopped", "started"]
