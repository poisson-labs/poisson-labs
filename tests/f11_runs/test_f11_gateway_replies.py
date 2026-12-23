"""The gateway's replies leave at once.

A conversation asks the gateway for every model reply over one connection it keeps open. An
answer written as two small pieces on such a connection is held back on Linux: the second
piece waits for the reader to acknowledge the first, and the reader waits about 40 ms before
it does. On a replay that wait was most of every conversation. The gateway's connections send
each piece when it is written.
"""

from __future__ import annotations

import http.client
import socket
import socketserver
import time
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s

pytestmark = pytest.mark.recorder

ASKS = 60


def _asked(port: int, times: int) -> list[float]:
    """The same question asked `times` times over one connection: how long each answer took.
    The gateway knows no such process, and says so each time, with a status line, headers and
    a body."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    took = []
    try:
        for _ in range(times):
            began = time.perf_counter()
            connection.request("POST", "/p/nobody/episode/close", body=b"{}", headers={"Content-Type": "application/json"})
            answer = connection.getresponse()
            body = answer.read()
            took.append(time.perf_counter() - began)
            assert body and not answer.will_close, "the gateway closed the connection, or answered with no body"
    finally:
        connection.close()
    return took


@pytest.mark.parametrize("mode", ("record", "live", "replay"))
def test_a_connection_to_the_gateway_sends_each_piece_when_it_is_written(bench: Any, mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Each connection the gateway takes has TCP_NODELAY set, in every mode."""
    seen: list[tuple[int, int]] = []
    setup = socketserver.StreamRequestHandler.setup

    def watched(handler: Any) -> None:
        setup(handler)
        seen.append((handler.connection.getsockname()[1], handler.connection.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY)))

    monkeypatch.setattr(socketserver.StreamRequestHandler, "setup", watched)
    session = bench.gateway(mode)
    try:
        port = s.port_of(dict(session.environ)[fmt.GATEWAY_VAR])
        _asked(port, 2)
    finally:
        bench.close(session)
    ours = [nodelay for at, nodelay in seen if at == port]
    assert ours and all(ours), f"a connection to the gateway holds small writes back: {seen}"


def test_sixty_answers_on_one_connection_do_not_wait_on_each_other(bench: Any) -> None:
    """Sixty answers in a row on one kept connection take under a second and a half in all.
    Held back on Linux, each of them but the first few waits about 40 ms, and the sixty take
    over two seconds."""
    session = bench.gateway("replay")
    try:
        took = _asked(s.port_of(dict(session.environ)[fmt.GATEWAY_VAR]), ASKS)
    finally:
        bench.close(session)
    slow = sorted(took)[len(took) // 2]
    assert sum(took) < 1.5, f"{ASKS} answers took {sum(took):.2f} s; the middle one took {slow * 1000:.0f} ms"
