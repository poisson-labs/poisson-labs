"""`poisson approve` makes the plan again after it asks where a key may go, or is given a cap. The
plan made again may wait for a key this shell has and the running server was started without: the
server is started again with it then too, and the question about the run follows."""

from __future__ import annotations

from typing import Any

import pytest

KEY = "DESK_MODEL_KEY"
HOSTS = {"reason": "hosts_unagreed", "sentence": "S.", "next": None, "hosts": []}
WAITS = {"reason": "key_missing", "sentence": f"the key {KEY} was not found.", "next": "poisson approve desk-smoke-2", "names": [KEY]}


class _Answer:
    def __init__(self, body: Any, status: int = 200) -> None:
        self.body, self.status, self.ok = body, status, status < 300

    def sentence(self) -> str:
        return "refused, for the test"


class _Lab:
    """A running server: `has_key` is whether it was started from a shell with the key."""

    def __init__(self, first: dict[str, Any] | None, has_key: bool) -> None:
        self.first, self.has_key = first, has_key

    def get(self, path: str, **options: Any) -> _Answer:
        if path.endswith("/desk-smoke-1"):
            return _Answer(_plan("desk-smoke-1", self.first))
        assert path == "/plans/desk-smoke-2", path
        return _Answer(_plan("desk-smoke-2", None if self.has_key else WAITS))

    def post(self, path: str, body: Any = None, **options: Any) -> _Answer:
        assert path == "/plans/desk-smoke-1/revise", path
        return _Answer(_plan("desk-smoke-2", None if self.has_key else WAITS), 201)


def _plan(name: str, held: dict[str, Any] | None) -> dict[str, Any]:
    return {"name": name, "system": "desk", "kind": "smoke", "ready": held is None, "not_ready": held, "job": None}


@pytest.fixture
def command(monkeypatch: pytest.MonkeyPatch) -> Any:
    from poisson_labs import setup_cli
    from poisson_labs.server import client

    asked: list[list[str]] = []

    def run(first: dict[str, Any] | None, cap: str | None = None, *, comes_back: bool = True) -> tuple[int, list[list[str]]]:
        old, new = _Lab(first, has_key=False), _Lab(first, has_key=True)

        def with_keys(lab: Any, names: list[str], *, tell: Any = None, failed: Any = None) -> Any:
            asked.append(names)
            tell(f"the lab's server was started again with {KEY}.")
            return new if comes_back else None

        monkeypatch.setattr(client, "started", lambda *a, **k: old)
        monkeypatch.setattr(client, "with_keys", with_keys)
        monkeypatch.setattr(setup_cli, "at_terminal", lambda: True)
        monkeypatch.setattr(setup_cli, "key", lambda allowed, **k: "n")
        monkeypatch.setattr(setup_cli, "_plan_lines", lambda plan: print(f"plan      {plan['name']}"))
        monkeypatch.setattr(setup_cli, "_setup_as_it_stands", lambda lab, system: (False, "d"))
        monkeypatch.setattr(setup_cli, "_agree_hosts", lambda lab, plan, **k: _plan("desk-smoke-2", WAITS))
        return setup_cli.approve("desk-smoke-1", cap), asked

    return run


@pytest.mark.parametrize(("first", "cap"), [(HOSTS, None), (None, "9.00")], ids=["an address agreed to", "a cap typed"])
def test_the_plan_made_again_gets_the_key_of_this_shell(command: Any, capsys: pytest.CaptureFixture[str], first: Any, cap: str | None) -> None:
    _, asked = command(first, cap)
    shown = capsys.readouterr().out
    assert asked == [[KEY]], shown
    assert "was not found" not in shown and "not ready" not in shown, shown
    assert shown.index(f"poisson approve: the lab's server was started again with {KEY}.") < shown.index("plan      desk-smoke-2") \
        < shown.index("Run it? [y/N]"), shown


def test_a_server_that_does_not_come_back_is_said_and_nothing_is_asked(command: Any, capsys: pytest.CaptureFixture[str]) -> None:
    from poisson_labs.setup_cli import NO_SERVER

    code, _ = command(HOSTS, comes_back=False)
    shown = capsys.readouterr().out
    assert code == 1 and shown.splitlines()[-1] == NO_SERVER and "Run it?" not in shown, shown
