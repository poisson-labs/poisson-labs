"""One failed `accept()` does not end a listener.

`accept()` fails now and then on a server that is otherwise well: the process is out of file
descriptors for a moment, or a connection was reset before it was taken. The gate, the edge's
relay and the edge's proxy each accept in a thread of their own; if that thread ended on the
first such error, the team's address would take no connection again until the container was
restarted. Each must go on to the next connection, and still end when it is closed.
"""

from __future__ import annotations

import errno
import socket
import threading
from pathlib import Path
from typing import Any

import f14_support as s
import pytest


class FailsOnce:
    """A listening socket whose next `accept()` fails, as it does when the process is out of
    descriptors, and whose later ones are the real socket's."""

    def __init__(self, real: socket.socket, error: int) -> None:
        self.real, self.error, self.failed = real, error, 0

    def accept(self) -> Any:
        if not self.failed:
            self.failed += 1
            raise OSError(self.error, "accept() failed once")
        return self.real.accept()

    def __getattr__(self, name: str) -> Any:
        return getattr(self.real, name)


def asked(call: Any, timeout: float = 20.0) -> Any:
    """`call()`'s answer, or "no answer" when none came in `timeout` seconds."""
    out: dict[str, Any] = {}

    def run() -> None:
        try:
            out["answer"] = call()
        except OSError as error:
            out["answer"] = f"failed: {error!r}"

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout)
    return out.get("answer", "no answer")


ERRORS = [errno.EMFILE, errno.ECONNABORTED]


@pytest.mark.parametrize("error", ERRORS, ids=["out-of-descriptors", "reset-before-taken"])
@pytest.mark.parametrize("which", ["gate", "relay"])
def test_after_one_failed_accept_the_teams_address_still_answers(teams: Any, which: str, error: int) -> None:
    team = teams()
    held = getattr(team, which)
    held._server = wrapped = FailsOnce(held._server, error)
    sign_in = lambda: team.client().get("/_team/login").status  # noqa: E731
    assert asked(sign_in) == 200          # taken by the accept() that was already waiting
    assert asked(sign_in) == 200, f"the {which} took no connection after one accept() failed"
    assert wrapped.failed == 1, "the planted failure was never met, so this test held nothing"
    assert asked(sign_in) == 200


def test_after_one_failed_accept_the_proxy_still_answers(tmp_path: Path) -> None:
    egress = tmp_path / "egress.txt"
    egress.write_text("", encoding="utf-8")
    proxy = s.team("edge").proxy(listen=("127.0.0.1", 0), egress=egress, resolve=lambda host, port: (host, port), log=lambda line: None)
    try:
        proxy._server = wrapped = FailsOnce(proxy._server, errno.EMFILE)
        refused = lambda: s.connect_through(proxy.port, "not-on-the-list.example")[0]  # noqa: E731
        assert asked(refused) == 403
        assert asked(refused) == 403, "the proxy took no connection after one accept() failed"
        assert wrapped.failed == 1
    finally:
        proxy.close()


@pytest.mark.parametrize("which", ["gate", "relay"])
def test_a_closed_listener_still_ends_its_accepting_thread(teams: Any, which: str) -> None:
    name = {"gate": "poisson-team-gate", "relay": "poisson-team-relay"}[which]
    before = [t for t in threading.enumerate() if t.name == name]
    team = teams()
    mine = [t for t in threading.enumerate() if t.name == name and t not in before]
    assert len(mine) == 1
    team.stop()
    mine[0].join(10)
    assert not mine[0].is_alive(), f"the {which}'s accepting thread went on after it was closed"
