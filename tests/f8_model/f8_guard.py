"""The watch F8's tests keep on the process the lab's model access runs in.

It is used twice: inside pytest's own process, for the tests that call `poisson_labs.model`
directly (`f8_support.py` installs it for each test), and inside every child process the tests
start (`f8_site/sitecustomize.py` installs it from a file named by `F8_GUARD`).

What it does:

- **No program is started.** Every way Python has of starting one is seen by an audit hook,
  written down, and refused, unless the tests' own code is starting it (`Watch.mine`). With
  the lab run whole (`starts_allowed`) a start is written down and let through, so that the
  chat's other parts can run `git`; the tests then hold that none was `ollama`.
- **No call leaves this machine.** A connection is let through only to a port of this machine
  the test listed. Any other is written down and refused. A name is looked up only if the test
  mapped it to one of those ports (that is how `api.anthropic.com` reaches the local stand-in);
  any other name is written down and refused, and nothing is asked of DNS.
- **Free space is what the test says**, and the path it was asked for is written down.
- **`/Applications/Ollama.app` is there or not as the test says**, whatever the machine holds.

It imports nothing but the standard library.
"""

from __future__ import annotations

import ipaddress
import json
import os
import socket
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

APP = "/Applications/Ollama.app"

_STARTS = (
    "subprocess.Popen",
    "os.system",
    "os.exec",
    "os.posix_spawn",
    "os.spawn",
    "os.fork",
    "os.forkpty",
    "os.startfile",
    "pty.spawn",
)

_REAL_GETADDRINFO = socket.getaddrinfo
_REAL_STATVFS = getattr(os, "statvfs", None)
_REAL_STAT = os.stat

_CURRENT: Watch | None = None
_HOOKED = False


def loopback(host: object) -> bool:
    """Whether `host` is an address of this machine, written as a number."""
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if not isinstance(host, str):
        return False
    try:
        return ipaddress.ip_address(host.strip("[]").split("%")[0]).is_loopback
    except ValueError:
        return False


def _platform_probe(entry: dict[str, Any]) -> bool:
    argv = entry.get("argv") or []
    return argv[:2] in (["uname", "-p"], ["file", "-b"]) or argv[:3] == ["file", "-b", "--"]


class Watch:
    """What one test, or one child process, allows and what it saw."""

    def __init__(self, log: str | None = None) -> None:
        self.ports: set[int] = set()
        self.hosts: dict[str, int] = {}
        self.free: int | Callable[[str], int] | None = None
        self.app: bool | None = None
        #: With the lab run whole, the chat's other parts may start what they start (`git`).
        #: Each start is still written down, and none may be `ollama`.
        self.starts_allowed = False
        self.log = log
        self.seen: list[dict[str, Any]] = []
        self._own = threading.local()
        self._lock = threading.Lock()

    # --- what was seen ---------------------------------------------------------------------

    def note(self, what: str, **more: Any) -> None:
        entry = {"what": what, **more}
        with self._lock:
            self.seen.append(entry)
            if self.log:
                with open(self.log, "a", encoding="utf-8") as out:
                    out.write(json.dumps(entry, default=repr) + "\n")

    def of(self, what: str) -> list[dict[str, Any]]:
        with self._lock:
            return [entry for entry in self.seen if entry["what"] == what]

    @property
    def started(self) -> list[dict[str, Any]]:
        """Every program something tried to start, but the two Python's own `platform` module
        starts to learn the machine's processor and architecture (`uname -p`, `file -b`),
        which a provider's package asks it for. Those are refused like any other."""
        return [entry for entry in self.of("start") if not _platform_probe(entry)]

    @property
    def refused(self) -> list[dict[str, Any]]:
        """Every connection and every lookup that was not to a listed port of this machine."""
        return self.of("refused")

    @property
    def connects(self) -> list[dict[str, Any]]:
        """Every connection attempted, let through or not."""
        return self.of("connect") + self.of("refused")

    @property
    def lookups(self) -> list[dict[str, Any]]:
        return self.of("lookup")

    @property
    def space(self) -> list[str]:
        """Every path whose free space was asked for."""
        return [entry["path"] for entry in self.of("statvfs")]

    # --- the tests' own doing ---------------------------------------------------------------

    @contextmanager
    def mine(self) -> Iterator[None]:
        """While this is open, what this thread starts is the tests' own and is not noted."""
        before = getattr(self._own, "on", False)
        self._own.on = True
        try:
            yield
        finally:
            self._own.on = before

    def _is_mine(self) -> bool:
        return bool(getattr(self._own, "on", False))


def _hook(event: str, args: tuple[Any, ...]) -> None:
    watch = _CURRENT
    if watch is None:
        return
    if event in _STARTS:
        if watch._is_mine():
            return
        # The program and its arguments only. Never the environment it was to be given.
        program = args[0] if args else None
        argv = args[1] if len(args) > 1 and isinstance(args[1], (list, tuple)) else None
        watch.note(
            "start" if not watch.starts_allowed else "start-allowed",
            event=event,
            program=os.fsdecode(program) if isinstance(program, (str, bytes)) else None,
            argv=[os.fsdecode(one) if isinstance(one, (str, bytes)) else "?" for one in argv] if argv else None,
        )
        if watch.starts_allowed:
            return
        raise PermissionError(f"F8's tests let no program start ({event})")
    if event == "socket.connect":
        if watch._is_mine():
            return
        address = args[1] if len(args) > 1 else None
        if isinstance(address, tuple) and len(address) >= 2:
            host, port = address[0], address[1]
            if loopback(host) and port in watch.ports:
                watch.note("connect", host=host, port=port)
                return
            watch.note("refused", host=host, port=port)
        else:
            watch.note("refused", host=repr(address), port=None)
        raise ConnectionRefusedError(61, "F8's tests let no call leave this machine")


def _getaddrinfo(host: Any, port: Any, *more: Any, **named: Any) -> Any:
    watch = _CURRENT
    if watch is None or watch._is_mine():
        return _REAL_GETADDRINFO(host, port, *more, **named)
    name = host.decode("ascii", "replace") if isinstance(host, bytes) else host
    if name is None or name == "localhost":
        return _REAL_GETADDRINFO(host, port, *more, **named)
    try:
        ipaddress.ip_address(str(name).strip("[]").split("%")[0])
    except ValueError:
        pass
    else:
        return _REAL_GETADDRINFO(host, port, *more, **named)
    key = str(name).lower().rstrip(".")
    watch.note("lookup", host=key, port=port)
    if key in watch.hosts:
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", watch.hosts[key]))]
    watch.note("refused", host=key, port=port)
    raise socket.gaierror(socket.EAI_NONAME, "F8's tests look no name up")


def _statvfs(path: Any) -> Any:
    watch = _CURRENT
    assert _REAL_STATVFS is not None
    if watch is None or watch.free is None or watch._is_mine() or isinstance(path, int):
        return _REAL_STATVFS(path)
    real = _REAL_STATVFS(path)  # a path that is not there fails as it would
    text = os.path.abspath(os.fspath(path))
    watch.note("statvfs", path=text)
    free = watch.free(text) if callable(watch.free) else watch.free
    fields = list(real)[:10]
    # block size, fragment size, blocks, free blocks, blocks free to this user
    fields[0], fields[1], fields[2], fields[3], fields[4] = 1, 1, max(free * 4, 1), free, free
    return os.statvfs_result(tuple(fields))


def _stat(path: Any, *more: Any, **named: Any) -> Any:
    watch = _CURRENT
    if watch is not None and watch.app is not None and not isinstance(path, int):
        try:
            text = os.fspath(path)
        except TypeError:
            text = ""
        if isinstance(text, bytes):
            text = os.fsdecode(text)
        if text == APP or text.startswith(APP + "/"):
            if not watch.app:
                raise FileNotFoundError(2, "No such file or directory", text)
            return _REAL_STAT(os.path.expanduser("~") if text == APP else os.devnull, *more, **named)
    return _REAL_STAT(path, *more, **named)


def install(watch: Watch) -> None:
    """Put `watch` on duty for this process. The audit hook, once added, cannot be taken off
    again, so `remove` leaves it in place with nothing to report to."""
    global _CURRENT, _HOOKED
    if not _HOOKED:
        sys.addaudithook(_hook)
        _HOOKED = True
    socket.getaddrinfo = _getaddrinfo
    if _REAL_STATVFS is not None:
        os.statvfs = _statvfs
    os.stat = _stat
    _CURRENT = watch


def remove() -> None:
    global _CURRENT
    _CURRENT = None
    socket.getaddrinfo = _REAL_GETADDRINFO
    if _REAL_STATVFS is not None:
        os.statvfs = _REAL_STATVFS
    os.stat = _REAL_STAT


def from_file(path: str) -> Watch:
    """A watch for a child process, as the test wrote it down: `{"ports", "hosts", "free",
    "app", "log"}`."""
    with open(path, encoding="utf-8") as handle:
        given = json.load(handle)
    watch = Watch(log=given.get("log"))
    watch.ports = set(given.get("ports", ()))
    watch.hosts = dict(given.get("hosts", {}))
    watch.free = given.get("free")
    watch.app = given.get("app")
    watch.starts_allowed = bool(given.get("starts_allowed"))
    return watch
