"""The network guard and key isolation of the app's process.

`install()` adds a `sys.addaudithook` hook that refuses, by raising `NetworkEscape`, every way
the process names or reaches a host but a loopback address, `localhost` or a Unix socket:
`socket.connect`, datagrams (`socket.sendto`, `socket.sendmsg`) and lookups
(`socket.getaddrinfo`, `socket.gethostbyname` and `_ex`, `socket.gethostbyaddr`,
`socket.getnameinfo`). A lookup must be refused too: on macOS `requests` asks `gethostbyname`
about a URL's host before it connects, and swallows an `OSError`. Every refusal is also
remembered, so the lifecycle can raise it at close even when the app's code swallowed it.

`prepare_process(key_vars)` installs the guard and sets `OPENAI_API_KEY` and every name in
`key_vars` to the placeholder (`keys.SENTINEL`).
"""

from __future__ import annotations

import ipaddress
import os
import socket
import sys
import threading
from collections.abc import Sequence
from typing import Any

from .keys import SENTINEL
from .lifecycle import NetworkEscape

_state_lock = threading.Lock()
_installed = False
_refusals: list[str] = []


def is_local_host(host: Any) -> bool:
    """True for `localhost`, any loopback address (v4, v6 or v4-mapped v6) or a wildcard."""
    if host is None:
        return True
    if isinstance(host, (bytes, bytearray)):
        try:
            host = bytes(host).decode("ascii")
        except UnicodeDecodeError:
            return False
    if not isinstance(host, str):
        return False
    name = host.strip().rstrip(".").lower()
    if name.startswith("[") and name.endswith("]"):
        name = name[1:-1]
    if name == "localhost" or name.endswith(".localhost"):
        return True
    name = name.split("%", 1)[0]
    try:
        address = ipaddress.ip_address(name)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_loopback


def _refuse(what: str) -> None:
    with _state_lock:
        _refusals.append(what)
    raise NetworkEscape(f"the network guard refused {what}")


_REACH = {
    "socket.connect": "a connection to",
    "socket.sendto": "a datagram to",
    "socket.sendmsg": "a datagram to",
}
_LOOKUPS = ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr")


def _audit(event: str, args: tuple[Any, ...]) -> None:
    if event in _REACH:
        if len(args) < 2:
            return
        sock, address = args[0], args[1]
        if address is None:
            return  # a send on a connected socket: its connect was checked
        if getattr(sock, "family", None) == getattr(socket, "AF_UNIX", object()):
            return
        if isinstance(address, (str, bytes, bytearray)):
            return  # a path, so a Unix socket
        host = address[0] if isinstance(address, tuple) and address else address
        if not is_local_host(host):
            _refuse(f"{_REACH[event]} {address!r}")
    elif event in _LOOKUPS:
        host = args[0] if args else None
        if not is_local_host(host):
            _refuse(f"a lookup of {host!r}")
    elif event == "socket.getnameinfo":
        sockaddr = args[0] if args else None
        host = sockaddr[0] if isinstance(sockaddr, tuple) and sockaddr else sockaddr
        if not is_local_host(host):
            _refuse(f"a lookup of {sockaddr!r}")


def install() -> None:
    """Add the hook to this process, once. An audit hook cannot be removed."""
    global _installed
    with _state_lock:
        if _installed:
            return
        sys.addaudithook(_audit)
        _installed = True


def installed() -> bool:
    """Whether this process has the guard."""
    return _installed


def prepare_process(key_vars: Sequence[str] = ()) -> None:
    """Install the guard and put the placeholder in every key variable."""
    install()
    for name in ("OPENAI_API_KEY", *key_vars):
        os.environ[name] = SENTINEL


def take_escapes() -> list[str]:
    """The refusals since the last call, oldest first, and forget them."""
    with _state_lock:
        out = list(_refusals)
        _refusals.clear()
    return out
