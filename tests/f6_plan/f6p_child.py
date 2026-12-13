"""How the plan tools' tests start the lab's command in a child process.

It is `tests/f6_mcp/f6_child.py`, which it runs, with two more switches read from the
environment before the lab's code is loaded:

- `F6P_NET`: a file. Every connection tried and every name looked up is written to it, one JSON
  line each, before it happens.
- `F6P_LOOPBACK_ONLY`: a connection to any address but this machine's loopback raises, and so
  does the lookup of any name (F6.41). A loopback address written as digits is let through.
"""

from __future__ import annotations

import ipaddress
import json
import os
import socket
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "f6_mcp"))


def _loopback(host: object) -> bool:
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if not isinstance(host, str):
        return False
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def _watch(log: str | None, loopback_only: bool) -> None:
    out = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600) if log else None

    def note(what: str, to: object) -> None:
        if out is not None:
            os.write(out, (json.dumps({"what": what, "to": to if isinstance(to, (str, int)) else repr(to)}) + "\n").encode())

    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def checked(self: socket.socket, address: object) -> None:
        if self.family in (socket.AF_INET, socket.AF_INET6) and isinstance(address, tuple):
            note("connect", address[0])
            if loopback_only and not _loopback(address[0]):
                raise OSError("the plan tools' tests allow no connection but loopback")

    def connect(self: socket.socket, address: object) -> object:
        checked(self, address)
        return real_connect(self, address)  # type: ignore[arg-type]

    def connect_ex(self: socket.socket, address: object) -> object:
        checked(self, address)
        return real_connect_ex(self, address)  # type: ignore[arg-type]

    def getaddrinfo(host: object, port: object, *args: object, **kwargs: object) -> object:
        if _loopback(host):
            return real_getaddrinfo(host, port, *args, **kwargs)  # type: ignore[arg-type]
        note("lookup", host)
        if loopback_only:
            raise OSError("the plan tools' tests allow no name lookup")
        return real_getaddrinfo(host, port, *args, **kwargs)  # type: ignore[arg-type]

    def refuse(host: object, *args: object, **kwargs: object) -> object:
        note("lookup", host)
        raise OSError("the plan tools' tests allow no name lookup")

    socket.socket.connect = connect  # type: ignore[method-assign,assignment]
    socket.socket.connect_ex = connect_ex  # type: ignore[method-assign,assignment]
    socket.getaddrinfo = getaddrinfo  # type: ignore[assignment]
    if loopback_only:
        for name in ("gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
            setattr(socket, name, refuse)


if __name__ == "__main__":
    if os.environ.get("F6P_NET") or os.environ.get("F6P_LOOPBACK_ONLY"):
        _watch(os.environ.get("F6P_NET"), bool(os.environ.get("F6P_LOOPBACK_ONLY")))
    import f6_child

    f6_child.main()
