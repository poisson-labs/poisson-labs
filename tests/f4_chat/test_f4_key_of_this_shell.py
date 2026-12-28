"""A plan made in the chat, on a server that was started before this shell's key was set.

A run is given the keys of the server that starts it. The chat starts that server again with the key
of its own shell, says so in one line, and shows the same plan as it is then. With a run going on the
server is left, and the line says what to do when the run ends.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import poisson_labs
from poisson_labs.server import client, command
from test_f4_first_run_dashboard import SYSTEM, _session

KEY = "PLANTED_MODEL_KEY"
AGAIN = f"The lab's server was started again with {KEY}."
LEFT = f"The lab's server started before {KEY} was set and a run is going on. When the run ends: poisson down, then poisson up."
SET_IT = f"This plan is not ready: the key {KEY} was not found. Set {KEY} in your shell or in this folder's .env, then run this again."
NAME = f"{SYSTEM}-base-1"


def plan(ready: bool) -> dict[str, Any]:
    return {"name": NAME, "kind": "baseline", "system": SYSTEM, "ready": ready, "episodes": 4, "estimate_usd": "0.01", "cap_usd": "1.00",
            "covers": ["one"], "leaves_out": [], "scenarios": None, "says": [], "keys": [{"name": KEY, "needed_for": "model", "found": ready, "where": None}],
            "not_ready": None if ready else {"reason": "key_missing", "sentence": SET_IT, "next": f"poisson approve {NAME}", "names": [KEY]}}


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, Any]:
    """A running server that finds no key until it is started again."""
    held: dict[str, Any] = {"key": False, "going": False, "did": [], "up": True, "version": poisson_labs.__version__}

    class Lab(client.Lab):
        def post(self, path: str, body: Any = None, **_: Any) -> Any:
            held["did"].append(f"POST {path}")
            return SimpleNamespace(status=201, ok=True, body=plan(held["key"]))

        def get(self, path: str, **_: Any) -> Any:
            if path == "/contract":
                return SimpleNamespace(status=200, ok=True, body={"backend": {"name": "poisson-labs", "version": held["version"]}})
            held["did"].append(f"GET {path}")
            return SimpleNamespace(status=200, ok=True, body=plan(held["key"]))

    def end(home: Path, port: int) -> bool:
        held["did"].append("stopped")
        held["up"] = False
        return True

    def run(args: list[str], **_: Any) -> Any:
        held["did"].append("started")
        held.update(up=True, key=True)
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(client, "find", lambda word, **_: Lab(7878, "token", "install", word, tmp_path) if held["up"] else None)
    monkeypatch.setattr(command, "end_server", end)
    monkeypatch.setattr(command, "serving", lambda home: True)
    monkeypatch.setattr(command, "free", lambda home, port: not held["going"])
    monkeypatch.setattr("subprocess.run", run)
    monkeypatch.delenv(client.TEAM_VARIABLE, raising=False)
    return held


def asked(tmp_path: Path) -> list[str]:
    session = _session(tmp_path)
    session.system = SYSTEM
    session.out.ask = lambda _question: False
    session._plan(["baseline"])
    return session.out.lines


def test_the_server_is_started_again_and_the_same_plan_is_shown_ready(server: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(KEY, "PLANTED-value")
    lines = asked(tmp_path)
    assert lines.count(AGAIN) == 1 and not [line for line in lines if "not ready" in line], lines
    assert server["did"] == [f"POST /systems/{SYSTEM}/plans", "stopped", "started", f"GET /plans/{NAME}"], "one plan was made"
    assert "PLANTED-value" not in "\n".join(lines)


def test_with_a_run_going_on_it_is_left(server: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(KEY, "PLANTED-value")
    server["going"] = True
    lines = asked(tmp_path)
    assert LEFT in lines and [line for line in lines if SET_IT in line], lines
    assert server["did"] == [f"POST /systems/{SYSTEM}/plans"]


def test_a_later_labs_server_is_left_and_the_plan_says_where_to_put_the_key(server: dict[str, Any], tmp_path: Path,
                                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(KEY, "PLANTED-value")
    server["version"] = "99.0.0"
    lines = asked(tmp_path)
    assert [line for line in lines if SET_IT in line] and not [line for line in lines if "started" in line and "server" in line], lines
    assert server["did"] == [f"POST /systems/{SYSTEM}/plans"]


def test_with_no_key_in_this_shell_the_plan_says_where_to_put_one(server: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(KEY, raising=False)
    lines = asked(tmp_path)
    assert [line for line in lines if SET_IT in line] and [line for line in lines if f"poisson approve {NAME}" in line], lines
    assert server["did"] == [f"POST /systems/{SYSTEM}/plans"]
