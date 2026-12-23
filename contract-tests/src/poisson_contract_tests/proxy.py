"""A stand-in for a company's proxy, on this machine.

It takes `CONNECT host:port`, opens the tunnel to the loopback address a test gave for that host
and port, and carries the bytes both ways. It looks no name up and reaches nothing but the
addresses it was given: any other host is answered 502. Anything that is not a `CONNECT` is
answered 405 and kept as it arrived, so a test can see a client that hands the proxy the request
itself in place of asking for a tunnel.

    with Proxy({("cloud.example.test", 443): ("127.0.0.1", port)}) as proxy:
        ... run the client with HTTPS_PROXY=proxy.address ...
        assert proxy.asked_for() == [("cloud.example.test", 443)]
        assert b"Bearer" not in proxy.seen()
"""

from __future__ import annotations

import socket
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

Place = tuple[str, int]


@dataclass
class Asked:
    """One connection to the proxy: its request's head as it arrived, and what the client then sent."""

    head: bytes
    sent: bytearray = field(default_factory=bytearray)

    @property
    def line(self) -> str:
        return self.head.split(b"\r\n", 1)[0].decode("latin-1")

    @property
    def method(self) -> str:
        return self.line.split(" ", 1)[0]

    @property
    def headers(self) -> dict[str, str]:
        """The headers it was sent, names in lower case."""
        pairs = (one.partition(b":") for one in self.head.split(b"\r\n")[1:] if one)
        return {name.decode("latin-1").strip().lower(): value.decode("latin-1").strip() for name, _, value in pairs}

    @property
    def place(self) -> Place | None:
        """The host and port a `CONNECT` asked for."""
        words = self.line.split(" ")
        if self.method != "CONNECT" or len(words) != 3:
            return None
        host, _, port = words[1].rpartition(":")
        return (host.strip("[]"), int(port)) if port.isdecimal() else None


class Proxy:
    """One running stand-in. `address` is what a client's `HTTPS_PROXY` names."""

    def __init__(self, leads_to: Mapping[Place, Place] | None = None) -> None:
        self.leads_to: dict[Place, Place] = dict(leads_to or {})
        self.asked: list[Asked] = []
        self._server = socket.create_server(("127.0.0.1", 0))
        self.port: int = self._server.getsockname()[1]
        self.address = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self._serve, daemon=True).start()

    def __enter__(self) -> "Proxy":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def close(self) -> None:
        # A shutdown wakes the thread that waits in `accept`, which a close alone does not everywhere.
        for end in (lambda: self._server.shutdown(socket.SHUT_RDWR), self._server.close):
            try:
                end()
            except OSError:
                pass

    def asked_for(self) -> list[Place | None]:
        """The host and port of every request, in order: `None` for one that was no `CONNECT`."""
        return [one.place for one in self.asked]

    def seen(self) -> bytes:
        """Every byte any client sent it, the tunnels' own among them."""
        return b"".join(one.head + bytes(one.sent) for one in self.asked)

    def _serve(self) -> None:
        while True:
            try:
                client, _ = self._server.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(client,), daemon=True).start()

    def _one(self, client: socket.socket) -> None:
        with client:
            client.settimeout(30)
            held = b""
            try:
                while b"\r\n\r\n" not in held and len(held) < 65536:
                    more = client.recv(4096)
                    if not more:
                        break
                    held += more
            except OSError:
                return
            if not held:
                return
            head, _, rest = held.partition(b"\r\n\r\n")
            one = Asked(head, bytearray(rest))
            self.asked.append(one)
            try:
                if one.place is None:
                    client.sendall(b"HTTP/1.1 405 Method Not Allowed\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                    return
                to = self.leads_to.get(one.place)
                if to is None:
                    client.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                    return
                with socket.create_connection(to, timeout=30) as far:
                    client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                    if rest:
                        far.sendall(rest)
                    back = threading.Thread(target=self._carry, args=(far, client, None), daemon=True)
                    back.start()
                    self._carry(client, far, one.sent)
                    back.join(timeout=30)
            except OSError:
                return

    @staticmethod
    def _carry(of: socket.socket, to: socket.socket, kept: bytearray | None) -> None:
        try:
            while True:
                some = of.recv(65536)
                if not some:
                    break
                if kept is not None:
                    kept.extend(some)
                to.sendall(some)
        except OSError:
            pass
        finally:
            try:
                to.shutdown(socket.SHUT_WR)
            except OSError:
                pass
