"""The edge: an inbound TCP relay and an outbound allow-list proxy.

    relay(*, listen, gate) -> (.port, .close())
    proxy(*, listen, egress, resolve, log, clients=None) -> (.port, .close())

The relay reads no byte of what it carries. For each connection it sends the gate one PROXY
protocol v1 line naming the client's address, then the client's bytes, both ways, unread.

The proxy answers `CONNECT host:443` only, for a host on `egress.txt` matched whole and
case-blind, read at every CONNECT. A Poisson host is refused before the list is read and
before the host is looked up, whatever the list says. It never terminates TLS and never reads a
byte after the tunnel opens. It logs one line a tunnel: the time, the host, `allowed` or
`refused`.

`python -m poisson_team edge` runs both in the `edge` container, and ends at once on SIGTERM
(as PID 1 a process with no handler ignores Docker's stop signal).
"""

from __future__ import annotations

import contextlib
import ipaddress
import os
import re
import signal
import socket
import sys
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from . import GATE_PORT, PROXY_PORT
from . import _common as common

HOST = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
HEAD_LIMIT = 8192
#: How long an accepting thread waits after an `accept()` that failed, before the next.
ACCEPT_PAUSE = 0.05


def _pipe(source: socket.socket, sink: socket.socket) -> None:
    try:
        while True:
            data = source.recv(65536)
            if not data:
                break
            sink.sendall(data)
    except OSError:
        pass
    finally:
        with contextlib.suppress(OSError):
            sink.shutdown(socket.SHUT_WR)


def _join(a: socket.socket, b: socket.socket) -> None:
    """Carry bytes both ways until both sides are done, then close both."""
    back = threading.Thread(target=_pipe, args=(b, a), daemon=True)
    back.start()
    _pipe(a, b)
    back.join(3600)
    for one in (a, b):
        with contextlib.suppress(OSError):
            one.close()


class _Listener:
    def __init__(self, listen: tuple[str, int], handle: Callable[[socket.socket, Any], None], name: str) -> None:
        family = socket.AF_INET6 if ":" in listen[0] else socket.AF_INET
        self._server = socket.create_server(listen, family=family, backlog=128)
        self.port = self._server.getsockname()[1]
        self._handle = handle
        self._closed = False
        threading.Thread(target=self._accept, name=name, daemon=True).start()

    def _accept(self) -> None:
        while not self._closed:
            try:
                conn, peer = self._server.accept()
            except OSError:
                # A closed listener ends here. Any other failure is one connection's or one
                # moment's (no descriptor free, a connection reset before it was taken): the
                # listener goes on, after a pause so that a lasting error does not spin.
                if self._closed:
                    return
                time.sleep(ACCEPT_PAUSE)
                continue
            threading.Thread(target=self._safe, args=(conn, peer), daemon=True).start()

    def _safe(self, conn: socket.socket, peer: Any) -> None:
        try:
            self._handle(conn, peer)
        except OSError:
            with contextlib.suppress(OSError):
                conn.close()

    def close(self) -> None:
        self._closed = True
        with contextlib.suppress(OSError):
            self._server.shutdown(socket.SHUT_RDWR)   # wakes the accept() thread; close() alone does not on Linux
        with contextlib.suppress(OSError):
            self._server.close()


def proxy_line(conn: socket.socket, peer: Any) -> bytes:
    """PROXY protocol v1's line (haproxy.org proxy-protocol.txt, 107 bytes at most)."""
    source, sport = peer[0], peer[1]
    dest, dport = conn.getsockname()[:2]
    try:
        a, b = ipaddress.ip_address(source), ipaddress.ip_address(dest)
    except ValueError:
        return b"PROXY UNKNOWN\r\n"
    if a.version == 6 and a.ipv4_mapped is not None:
        a = a.ipv4_mapped
    if b.version == 6 and b.ipv4_mapped is not None:
        b = b.ipv4_mapped
    if a.version != b.version:
        return b"PROXY UNKNOWN\r\n"
    family = "TCP4" if a.version == 4 else "TCP6"
    return f"PROXY {family} {a} {b} {sport} {dport}\r\n".encode("ascii")


def relay(*, listen: tuple[str, int], gate: tuple[str, int]) -> _Listener:
    def handle(conn: socket.socket, peer: Any) -> None:
        try:
            upstream = socket.create_connection(gate, timeout=30)
        except OSError:
            conn.close()
            return
        upstream.settimeout(None)
        conn.settimeout(None)
        upstream.sendall(proxy_line(conn, peer))
        _join(conn, upstream)

    return _Listener(listen, handle, "poisson-team-relay")


def allowed_hosts(egress: Path) -> set[str]:
    try:
        text = Path(egress).read_text(encoding="utf-8")
    except OSError:
        return set()
    return {line.strip().lower().rstrip(".") for line in text.splitlines() if line.strip() and not line.strip().startswith("#")}


def proxy(*, listen: tuple[str, int], egress: Path, resolve: Callable[[str, int], tuple[str, int]], log: Callable[[str], None],
          clients: Callable[[], Iterable[str]] | None = None) -> _Listener:
    """`clients()`, when given, names the addresses the proxy serves (the `lab` container's):
    nothing else on a network the edge is on can use it."""

    def answer(conn: socket.socket, status: str) -> None:
        with contextlib.suppress(OSError):
            conn.sendall(f"HTTP/1.1 {status}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode("ascii"))
            conn.close()

    def handle(conn: socket.socket, peer: Any) -> None:
        conn.settimeout(30)
        if clients is not None and peer[0] not in set(clients()):
            answer(conn, "403 Forbidden")
            return
        head = b""
        while b"\r\n\r\n" not in head:
            if len(head) > HEAD_LIMIT:
                answer(conn, "431 Request Header Fields Too Large")
                return
            chunk = conn.recv(1024)
            if not chunk:
                conn.close()
                return
            head += chunk
        request, _, rest = head.partition(b"\r\n\r\n")
        first = request.split(b"\r\n", 1)[0].decode("latin-1", "replace").split(" ")
        if len(first) != 3 or first[0] != "CONNECT":
            answer(conn, "405 Method Not Allowed")
            return
        host, colon, port_text = first[1].rpartition(":")
        host = host.strip("[]").lower().rstrip(".")
        if not colon or not host:
            answer(conn, "400 Bad Request")
            return
        stamp = common.utc(common.now())
        if common.poisson_host(host):
            log(f"{stamp} {host} refused")
            answer(conn, "403 Forbidden")
            return
        if port_text != "443" or not HOST.match(host) or host not in allowed_hosts(egress):
            log(f"{stamp} {host} refused")
            answer(conn, "403 Forbidden")
            return
        try:
            upstream = socket.create_connection(resolve(host, 443), timeout=30)
        except OSError:
            log(f"{stamp} {host} refused")
            answer(conn, "502 Bad Gateway")
            return
        log(f"{stamp} {host} allowed")
        conn.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
        if rest:
            upstream.sendall(rest)
        conn.settimeout(None)
        upstream.settimeout(None)
        _join(conn, upstream)

    return _Listener(listen, handle, "poisson-team-proxy")


def _lab_addresses() -> list[str]:
    try:
        return [info[4][0] for info in socket.getaddrinfo("lab", None, proto=socket.IPPROTO_TCP)]
    except OSError:
        return []


def _resolve(host: str, port: int) -> tuple[str, int]:
    info = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return info[0][4][0], port


def main(argv: list[str]) -> int:
    """`poisson-team edge`: the relay on the published port, to the gate in the `lab`
    container, and the proxy on the `inside` network for the `lab` container alone."""
    egress = Path(os.environ.get("POISSON_TEAM_EGRESS", "/team/egress.txt"))
    gate_host = os.environ.get("POISSON_TEAM_GATE_HOST", "lab")
    done = threading.Event()
    for name in ("SIGTERM", "SIGINT", "SIGHUP"):
        signal.signal(getattr(signal, name), lambda *_: done.set())

    def log(line: str) -> None:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()

    relayed = relay(listen=("0.0.0.0", GATE_PORT), gate=(gate_host, GATE_PORT))
    proxied = proxy(listen=("0.0.0.0", PROXY_PORT), egress=egress, resolve=_resolve, log=log, clients=_lab_addresses)
    done.wait()
    relayed.close()
    proxied.close()
    return 0
