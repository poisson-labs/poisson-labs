"""The connections of the lab's model access, and the limit on how long a call may take.

Every connection a model call opens is opened here, with the standard library, so that it can
be shut from another thread: a call that is past its limit or cancelled comes back at once,
its connection is closed, and nothing that had been read of the reply is given to anyone.
"""

from __future__ import annotations

import http.client
import socket
import ssl
import threading
import time
from collections.abc import Callable
from threading import Event
from typing import Any, TypeVar

T = TypeVar("T")


class Stopped(BaseException):
    """The call this connection belongs to has been given up. Not an `Exception`, so that
    nothing between here and the call's own thread takes it for a failure to try again."""


class Line:
    """One call's connections."""

    def __init__(self, seconds: float) -> None:
        self.deadline = time.monotonic() + seconds
        self.stopped = False
        self._lock = threading.Lock()
        self._open: list[http.client.HTTPConnection] = []

    def left(self) -> float:
        left = self.deadline - time.monotonic()
        if self.stopped or left <= 0:
            raise Stopped
        return left

    def connect(self, scheme: str, host: str, port: int, context: ssl.SSLContext | None = None) -> http.client.HTTPConnection:
        """A connection to `host`, opened now, that `stop` will shut."""
        timeout = self.left()
        if scheme == "https":
            made: http.client.HTTPConnection = http.client.HTTPSConnection(host, port, timeout=timeout, context=context or ssl.create_default_context())
        else:
            made = http.client.HTTPConnection(host, port, timeout=timeout)
        made.connect()
        with self._lock:
            self._open.append(made)
            stopped = self.stopped
        if stopped:
            shut(made)
            raise Stopped
        return made

    def stop(self) -> None:
        """Shut every connection, so that a read waiting on one comes back."""
        with self._lock:
            self.stopped = True
            held = list(self._open)
        for one in held:
            shut(one)


def shut(connection: http.client.HTTPConnection) -> None:
    """Closing a socket from another thread does not wake a read that waits on it; shutting it
    down does."""
    sock = connection.sock
    if sock is None:
        return
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


def bounded(work: Callable[[Line], T], *, seconds: float, cancel: Event | None) -> T | None:
    """What `work` gives, or None when it failed, took longer than `seconds`, or `cancel` was
    set. `work` runs in a thread of its own and is not waited for once it is given up."""
    if cancel is not None and cancel.is_set():
        return None
    line = Line(seconds)
    held: dict[str, Any] = {}
    done = threading.Event()

    def run() -> None:
        try:
            held["value"] = work(line)
        except BaseException:  # noqa: BLE001 - a call that fails gives nothing, and says nothing
            pass
        finally:
            done.set()

    threading.Thread(target=run, name="poisson-model-call", daemon=True).start()
    while not done.wait(0.02):
        if (cancel is not None and cancel.is_set()) or time.monotonic() >= line.deadline:
            line.stop()
            return None
    if line.stopped:
        return None
    return held.get("value")
