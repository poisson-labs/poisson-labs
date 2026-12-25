"""The package's own client against a server that answers before it has read the body, and closes."""

from __future__ import annotations

import socket
import threading
import urllib.error

import pytest

from poisson_contract_tests.wire import send

#: One byte over C1's limit, which no socket takes in one write, and a body that fits in one.
OVER, SMALL = 33_554_433, 1_000
TRIES = 20
BODY = b'{"schema": "poisson.api.error/1", "error": "too_large", "reason": null, "sentence": "Too large.", "next": null}'
HEAD = b"HTTP/1.1 413 Payload Too Large\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n" % len(BODY)


class Hasty:
    """A server that reads a request's headers, sends `parts`, and closes with the body unread.

    It sends each part at once (`TCP_NODELAY`). Without that a second part can wait in the server's own kernel for the
    first to be acknowledged, and closing on an unread body throws it away: no client can read what was never sent.
    """

    def __init__(self, *parts: bytes):
        self.parts, self.connections = parts, 0
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.url = "http://127.0.0.1:%d/results" % self._listener.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                connection, _ = self._listener.accept()
            except OSError:
                return
            self.connections += 1
            with connection:
                connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                read = b""
                while b"\r\n\r\n" not in read:
                    read += connection.recv(1024)
                for part in self.parts:
                    connection.sendall(part)

    def close(self) -> None:
        self._listener.close()


@pytest.fixture()
def hasty():
    made: list[Hasty] = []
    yield lambda *parts: made.append(Hasty(*parts)) or made[-1]
    for server in made:
        server.close()


@pytest.mark.parametrize("size", [OVER, SMALL])
@pytest.mark.parametrize("parts", [(HEAD + BODY,), (HEAD, BODY)], ids=["one-part", "two-parts"])
def test_an_answer_sent_before_the_body_is_read_is_read(hasty, parts, size):
    """Every time, and from the one request: nothing is sent again."""
    server = hasty(*parts)
    for n in range(1, TRIES + 1):
        reply = send("POST", server.url, {"Content-Type": "application/json"}, b" " * size)
        assert (reply.status, reply.raw, server.connections) == (413, BODY, n)


@pytest.mark.parametrize("size", [OVER, SMALL])
def test_no_answer_is_an_error_as_before(hasty, size):
    server = hasty()
    for n in range(1, TRIES + 1):
        with pytest.raises(OSError) as raised:
            send("POST", server.url, {"Content-Type": "application/json"}, b" " * size)
        assert server.connections == n
        if size == OVER:  # the write broke, and its own error is the one raised
            assert isinstance(raised.value, urllib.error.URLError)
        cause = raised.value.reason if isinstance(raised.value, urllib.error.URLError) else raised.value
        assert isinstance(cause, ConnectionError), repr(cause)


def test_an_address_nobody_listens_at_is_an_error_as_before():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
    with pytest.raises(urllib.error.URLError) as raised:
        send("POST", f"http://127.0.0.1:{port}/results", {}, b" " * SMALL)
    assert isinstance(raised.value.reason, ConnectionRefusedError)
