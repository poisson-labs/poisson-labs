"""The stand-in servers this folder's tests start in the test process end when they are closed.

Each one accepts connections in a thread of its own. Closing a listening socket from another
thread does not wake a thread waiting in `accept()` on Linux (it does on macOS): the thread
stays, and the socket with it. A signal that needs no handler, such as a child process ending,
makes the kernel start the thread's `accept()` again, by the socket's descriptor number, which
by then belongs to the next test's listener. The closed stand-in then takes one of that
listener's connections: a closed `Recorder` sends a later test's request to a local server
that is gone, and the gate answers 503 for it. So a closed stand-in's thread must have ended,
on every system, before `close()` returns.
"""

from __future__ import annotations

import socket
import threading
from typing import Any

import f14_support as s
import pytest


def waiting(name: str) -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == name and t.is_alive()]


@pytest.mark.parametrize("make, name", [(lambda: s.Recorder(s.free_port()), "f14-recorder"), (lambda: s.Echo(), "f14-echo")],
                         ids=["recorder", "echo"])
def test_a_closed_stand_in_leaves_no_thread_waiting_for_connections(make: Any, name: str) -> None:
    before = waiting(name)
    made = [make() for _ in range(3)]
    try:
        assert len(waiting(name)) == len(before) + 3, f"the stand-in's accepting thread is not named {name}"
    finally:
        for one in made:
            one.close()
    assert waiting(name) == before, "a closed stand-in is still waiting in accept()"


@pytest.mark.parametrize("make", [lambda: s.Recorder(s.free_port()), lambda: s.Echo()], ids=["recorder", "echo"])
def test_a_closed_stand_in_no_longer_listens_on_its_port(make: Any) -> None:
    one = make()
    with socket.create_connection(("127.0.0.1", one.port), timeout=5):
        pass
    one.close()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", one.port), timeout=5).close()


@pytest.mark.parametrize("make", [lambda: s.Recorder(s.free_port()), lambda: s.Echo()], ids=["recorder", "echo"])
def test_closing_a_stand_in_twice_is_the_same_as_once(make: Any) -> None:
    one = make()
    one.close()
    one.close()
