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

`hold(names)` names the variables that are the run's to set, and `hold_env_files()` keeps them as
the run set them when the agent loads a `.env` file of its own: python-dotenv writes to the
environment in one place, whichever way its loader is imported, and there a held name keeps its
value and every other name is set as the file says. The lab imports no python-dotenv: it is held
when the agent's own import loads it.
"""

from __future__ import annotations

import ipaddress
import os
import socket
import sys
import threading
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from .keys import SENTINEL
from .lifecycle import NetworkEscape

_state_lock = threading.Lock()
_installed = False
_refusals: list[str] = []

#: The variables that are the run's to set, each with how many times it is held.
_held: dict[str, int] = {}
#: The module in which python-dotenv writes a file's variables to the environment.
ENV_FILE_LOADER = "dotenv.main"
#: What the lab's own variables start with: each is the run's, set or not.
OWN_PREFIX = "POISSON_"
#: The variables that turn LangSmith's tracing on, under each name its package reads. A run sends
#: no trace to a service, so none of them is taken from a file, set by the run or not.
TRACING = ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2")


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
    """Install the guard and put the placeholder in every key variable, held there."""
    install()
    hold(("OPENAI_API_KEY", *key_vars))
    for name in ("OPENAI_API_KEY", *key_vars):
        os.environ[name] = SENTINEL


def hold(names: Iterable[str]) -> Callable[[], None]:
    """Say that these variables are the run's to set, and return what gives them back. A name
    held twice stays held until both have given it back: a setting of one conversation ends
    with it, and one of the whole run does not."""
    taken = tuple(dict.fromkeys(names))
    with _state_lock:
        for name in taken:
            _held[name] = _held.get(name, 0) + 1
    given_back = False

    def give_back() -> None:
        nonlocal given_back
        with _state_lock:
            if given_back:
                return
            given_back = True
            for name in taken:
                left = _held.get(name, 0) - 1
                if left > 0:
                    _held[name] = left
                else:
                    _held.pop(name, None)

    return give_back


def is_held(name: str) -> bool:
    """Whether a variable is the run's to set, so a file the agent loads does not set it."""
    return name in _held or name in TRACING or name.startswith(OWN_PREFIX)


def _set_as_environment_variables(self: Any) -> bool:
    """python-dotenv's `DotEnv.set_as_environment_variables`, but for the names the run holds."""
    values = self.dict()
    if not values:
        return False
    for name, value in values.items():
        if value is None or is_held(name) or (name in os.environ and not self.override):
            continue
        os.environ[name] = value
    return True


def _hold_loader(module: Any) -> None:
    """Hold the run's variables in python-dotenv's own module. One that is not as python-dotenv
    writes it is left as it is."""
    loader = getattr(module, "DotEnv", None)
    if callable(getattr(loader, "set_as_environment_variables", None)):
        loader.set_as_environment_variables = _set_as_environment_variables  # type: ignore[union-attr]


class _WhenLoaded:
    """Stands first among the finders. It finds nothing itself: when the agent imports
    python-dotenv's module, the other finders find it, and it is held once it has been run and
    before the agent has it. A finder that asks every finder in its turn, as this one does, is
    given no second look."""

    def __init__(self) -> None:
        self._looking = threading.local()

    def find_spec(self, name: str, path: Any = None, target: Any = None) -> Any:
        if name != ENV_FILE_LOADER or getattr(self._looking, "now", False):
            return None
        self._looking.now = True
        try:
            for finder in list(sys.meta_path):
                look = getattr(finder, "find_spec", None)
                spec = look(name, path, target) if look is not None else None
                if spec is not None:
                    self._hold_after(spec.loader)
                    return spec
            return None
        finally:
            self._looking.now = False

    @staticmethod
    def _hold_after(loader: Any) -> None:
        run = getattr(loader, "exec_module", None)
        if run is None:
            return

        def exec_module(module: Any) -> None:
            run(module)
            if getattr(module, "__name__", None) == ENV_FILE_LOADER:
                _hold_loader(module)

        loader.exec_module = exec_module


def hold_env_files() -> None:
    """Keep the run's variables from a `.env` file the agent loads, from now on. This is called
    before any of the agent's code is imported. python-dotenv is held at once where something has
    loaded it, and otherwise when the agent's import does. An agent that never imports it meets no
    difference, and a module of the agent's own by that name is left as it is. Nothing is read
    from a file here."""
    if not any(isinstance(finder, _WhenLoaded) for finder in sys.meta_path):
        sys.meta_path.insert(0, _WhenLoaded())
    _hold_loader(sys.modules.get(ENV_FILE_LOADER))


def take_escapes() -> list[str]:
    """The refusals since the last call, oldest first, and forget them."""
    with _state_lock:
        out = list(_refusals)
        _refusals.clear()
    return out
