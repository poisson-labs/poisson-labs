"""Hold a process to one loopback port: every other connection it opens is refused.

    only_port(port, refuse)   a context: while open, a connection to anywhere else raises `refuse()`
    shut_to(port, refuse)     the same for the rest of the process's life

Both give back a list that gains one `True` for each connection refused. Nothing here opens a
connection: the two methods a socket connects with are wrapped, and a call to the port on this
machine goes through as it was.
"""

from __future__ import annotations

import contextlib
import socket
from collections.abc import Callable, Iterator
from typing import Any

METHODS = ("connect", "connect_ex")


def is_port_here(address: Any, family: int, port: int) -> bool:
    """Whether `address` is `port` on this machine's loopback."""
    if family not in (socket.AF_INET, socket.AF_INET6) or not isinstance(address, tuple) or len(address) < 2:
        return False
    host = address[0].decode("ascii", "replace") if isinstance(address[0], bytes) else str(address[0])
    host = host.strip("[]").lower()
    return address[1] == port and (host in ("localhost", "::1") or host.startswith("127."))


def _guarded(real: Any, port: int, refuse: Callable[[], BaseException], stopped: list[bool]) -> Any:
    def method(self: Any, address: Any, *more: Any) -> Any:
        if not is_port_here(address, self.family, port):
            stopped.append(True)
            raise refuse()
        return real(self, address, *more)
    return method


def shut_to(port: int, refuse: Callable[[], BaseException]) -> list[bool]:
    """From now on the process reaches `port` on this machine and nothing else."""
    stopped: list[bool] = []
    cls = socket.socket
    for name in METHODS:
        setattr(cls, name, _guarded(getattr(cls, name), port, refuse, stopped))
    return stopped


@contextlib.contextmanager
def only_port(port: int, refuse: Callable[[], BaseException]) -> Iterator[list[bool]]:
    """While this is open the process reaches `port` on this machine and nothing else."""
    cls = socket.socket
    missing = object()
    was = {name: cls.__dict__.get(name, missing) for name in METHODS}
    real = {name: getattr(cls, name) for name in METHODS}
    stopped: list[bool] = []
    for name in METHODS:
        setattr(cls, name, _guarded(real[name], port, refuse, stopped))
    try:
        yield stopped
    finally:
        for name, old in was.items():
            if old is missing:
                delattr(cls, name)
            else:
                setattr(cls, name, old)
