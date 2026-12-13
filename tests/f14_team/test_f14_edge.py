"""The edge: its outbound proxy and its inbound relay (TC.51, TC.52's relay, and TC.50's proxy
half).

`edge.proxy(listen, egress, resolve, log)` and `edge.relay(listen, gate)` run in this process.
`resolve(host, port)` gives the address and port a tunnel's host is reached at, so a
made-up host can stand on loopback; the tests record every name the proxy asked it for.
"""

from __future__ import annotations

import re
import socket
import ssl
import threading
import time
from pathlib import Path
from typing import Any

import f14_support as s
import pytest

ALLOWED = "model.example.test"


class Upstreams:
    """The made-up hosts the agents may reach, each a TLS echo server on loopback."""

    def __init__(self, tmp: Path) -> None:
        self.cert = s.make_cert(tmp / "certs", ALLOWED)
        self.echo = s.Echo(self.cert)
        self.asked: list[tuple[str, int]] = []

    def resolve(self, host: str, port: int) -> tuple[str, int]:
        self.asked.append((host, port))
        return ("127.0.0.1", self.echo.port)

    def close(self) -> None:
        self.echo.close()


@pytest.fixture
def proxy(tmp_path: Path) -> Any:
    made: list[Any] = []

    def make(hosts: list[str]) -> tuple[Any, Upstreams, Path, list[str]]:
        up = Upstreams(tmp_path / f"up{len(made)}")
        egress = tmp_path / f"egress{len(made)}.txt"
        egress.write_text("".join(h + "\n" for h in hosts))
        lines: list[str] = []
        running = s.team("edge").proxy(listen=("127.0.0.1", 0), egress=egress, resolve=up.resolve, log=lines.append)
        made.append((running, up))
        return running, up, egress, lines

    yield make
    for running, up in made:
        running.close()
        up.close()


def tunnel_tls(proxy_port: int, host: str, cert: Path) -> str:
    status, sock, head = s.connect_through(proxy_port, host)
    assert status == 200, head
    context = ssl.create_default_context(cafile=str(cert))
    with context.wrap_socket(sock, server_hostname=host.lower()) as tls:
        tls.sendall(b"hello through the tunnel")
        got = tls.recv(100)
        assert got == b"hello through the tunnel"
        return tls.getpeercert()["subject"][0][0][1]


def log_line_ok(line: str, host: str, outcome: str) -> bool:
    words = line.strip().split()
    stamp = [w for w in words if re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", w)]
    rest = [w for w in words if w not in stamp and w.lower() != host.lower() and w != outcome]
    return len(stamp) == 1 and host.lower() in [w.lower() for w in words] and outcome in words and not rest


def test_tc51_a_host_on_the_list_is_tunnelled_whole_and_tls_is_never_terminated(proxy: Any) -> None:
    running, up, egress, lines = proxy([ALLOWED])
    subject = tunnel_tls(running.port, ALLOWED, up.cert[0])
    assert subject == ALLOWED, "the agent sees the host's own certificate: the proxy terminates no TLS (planted mistake 11)"
    assert up.asked == [(ALLOWED, 443)]
    assert len(lines) == 1 and log_line_ok(lines[0], ALLOWED, "allowed"), lines


def test_tc51_hosts_are_matched_whole_and_case_blind(proxy: Any) -> None:
    running, up, egress, lines = proxy([ALLOWED])
    assert s.connect_through(running.port, "MODEL.Example.TEST")[0] == 200
    for host in ("sub.model.example.test", "model.example.test.evil.test", "example.test", "odel.example.test"):
        status, sock, _ = s.connect_through(running.port, host)
        sock.close()
        assert status != 200, f"{host} is not on the list"
    assert all(h.lower() == ALLOWED for h, _ in up.asked), up.asked


@pytest.mark.parametrize("host", s.POISSON_HOSTS)
def test_tc51_poisson_hosts_are_refused_even_when_listed_by_hand(proxy: Any, host: str) -> None:
    running, up, egress, lines = proxy([ALLOWED, host, host.lower()])
    before = up.echo.connections
    status, sock, _ = s.connect_through(running.port, host)
    sock.close()
    assert status != 200, f"{host} was tunnelled (planted mistake 10)"
    assert all(h.lower() != host.lower() for h, _ in up.asked), "a Poisson host is refused before it is looked up"
    assert up.echo.connections == before
    assert lines and log_line_ok(lines[-1], host, "refused"), lines


def test_tc51_every_cloud_address_the_labs_code_names_is_refused(proxy: Any) -> None:
    named = set()
    for path in (s.SRC / "poisson_labs").rglob("*"):
        if path.suffix in (".py", ".js", ".html", ".css", ".toml", ".json", ".md", ".txt"):
            for m in re.finditer(r"(?i)\b([a-z0-9.-]*poisson[a-z0-9.-]*\.[a-z]{2,})\b", path.read_text(errors="replace")):
                host = m.group(1).strip(".").lower()
                if "." in host and not host.endswith((".py", ".toml", ".json", ".md", ".js", ".css", ".txt", ".html")):
                    named.add(host.split("@")[-1])
    named |= {"poissonlabs.ai"}
    running, up, egress, lines = proxy([ALLOWED, *sorted(named)])
    for host in sorted(named):
        if not (host == "poissonlabs.ai" or host.endswith(".poissonlabs.ai")):
            continue
        status, sock, _ = s.connect_through(running.port, host)
        sock.close()
        assert status != 200, host


def test_tc51_a_port_other_than_443_is_refused(proxy: Any) -> None:
    running, up, egress, lines = proxy([ALLOWED])
    for port in (80, 22, 8443, 7878):
        status, sock, _ = s.connect_through(running.port, ALLOWED, port)
        sock.close()
        assert status != 200, f"port {port}"
    assert up.asked == []


def test_tc51_only_connect_is_answered(proxy: Any) -> None:
    running, up, egress, lines = proxy([ALLOWED])
    with socket.create_connection(("127.0.0.1", running.port), timeout=10) as sock:
        sock.sendall(f"GET http://{ALLOWED}/v1/models HTTP/1.1\r\nHost: {ALLOWED}\r\n\r\n".encode())
        head = sock.recv(200)
    assert not head.startswith(b"HTTP/1.1 200") and not head.startswith(b"HTTP/1.0 200")
    assert up.asked == []


def test_tc51_the_list_is_read_at_every_connect(proxy: Any) -> None:
    running, up, egress, lines = proxy([])
    status, sock, _ = s.connect_through(running.port, ALLOWED)
    sock.close()
    assert status != 200
    egress.write_text(ALLOWED + "\n")
    assert s.connect_through(running.port, ALLOWED)[0] == 200, "a host added to egress.txt joins at once"


def test_tc51_the_log_holds_the_host_the_time_and_the_outcome_only(proxy: Any) -> None:
    running, up, egress, lines = proxy([ALLOWED])
    tunnel_tls(running.port, ALLOWED, up.cert[0])
    status, sock, _ = s.connect_through(running.port, "other.example.test")
    sock.close()
    assert len(lines) == 2
    assert log_line_ok(lines[0], ALLOWED, "allowed") and log_line_ok(lines[1], "other.example.test", "refused"), lines
    assert not any("hello" in ln or "/v1" in ln for ln in lines)


# ---------------------------------------------------------------- TC.52, the relay

class Catch:
    """The gate's place: keeps what arrives and answers with fixed bytes."""

    def __init__(self) -> None:
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(4)
        self.port = self.server.getsockname()[1]
        self.got = b""
        self.done = threading.Event()
        threading.Thread(target=self._one, daemon=True).start()

    def _one(self) -> None:
        conn, _ = self.server.accept()
        conn.settimeout(5)
        try:
            while b"END" not in self.got:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                self.got += chunk
            conn.sendall(b"\x16\x03\x01 bytes back, unread\x00\xff")
        finally:
            conn.close()
            self.done.set()


def test_tc52_the_relay_forwards_bytes_unread_after_one_proxy_v1_line() -> None:
    catch = Catch()
    relay = s.team("edge").relay(listen=("127.0.0.1", 0), gate=("127.0.0.1", catch.port))
    try:
        sent = b"\x16\x03\x01\x02\x00 a client hello, or anything at all \r\n\r\nEND"
        with socket.create_connection(("127.0.0.1", relay.port), timeout=10) as sock:
            own = sock.getsockname()
            sock.sendall(sent)
            back = b""
            sock.settimeout(5)
            try:
                while chunk := sock.recv(65536):
                    back += chunk
            except OSError:
                pass
        assert catch.done.wait(10)
    finally:
        relay.close()
    line, sep, rest = catch.got.partition(b"\r\n")
    assert sep and rest == sent, "the bytes after the PROXY line are the client's, unread"
    assert line == f"PROXY TCP4 {own[0]} 127.0.0.1 {own[1]} {relay.port}".encode(), line
    assert len(line) + 2 <= 107
    assert back == b"\x16\x03\x01 bytes back, unread\x00\xff"
