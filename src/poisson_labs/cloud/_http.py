"""The one client for a cloud address.

- A call goes to the address it is given and nowhere else: a redirect is an answer like any
  other, and is not followed.
- Over https the certificate and the host's name are always checked, against the certificates
  OpenSSL finds, `SSL_CERT_FILE` and `SSL_CERT_DIR` among them. Nothing turns that off. No key log
  is written, whatever `SSLKEYLOGFILE` says.
- `HTTPS_PROXY`, but for the hosts in `NO_PROXY`, is asked for a tunnel, and TLS is spoken to the
  cloud inside it: the proxy learns the host's name and the port. No other proxy variable is read.
- A plain http address is this machine's own: it uses no proxy, and `localhost` is never looked up.
- A call has one limit, for all of it together: the name looked up, the connection, every byte written
  and every byte read. When it is up the connection is closed and the call got no answer.
- An answer whose body was cut short is no answer, but where its status says all there is to know.
- A call that gets no answer raises `CallFailed`, which holds its method and its path and nothing of
  what was sent. An error of `http.client`'s can hold a header, so none is carried or chained."""

from __future__ import annotations

import http.client
import json
import os
import re
import ssl
import threading
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

from poisson_labs.cloud import _address
from poisson_labs.cloud._clean import is_token

#: The contract this client speaks.
CONTRACT = "1.3"
#: The longest a call takes, whole.
TIMEOUT_S = 30
#: What a socket is told so that nothing more is written to it or read from it.
_BOTH_WAYS = 2
#: The most of an answer that is read. Every document it asks for is far smaller.
ANSWER_BYTES = 1 << 20
#: The statuses that say what became of a call by themselves, whatever their body adds.
_SAY_ALL = (*range(300, 400), 401, 403, 413, 429, *range(500, 600))
_PROXY = re.compile(r"http://([^/@:\s\[\]]+|\[[0-9A-Fa-f:.]+\]):([0-9]{1,5})/?")


class CallFailed(Exception):
    """A call that got no answer.

    note    what a person can do something about, in brackets, or nothing.
    sent    whether the request had left, or begun to: if so, it may have been carried out.
    """

    def __init__(self, method: str, path: str, note: str = "", *, sent: bool = False) -> None:
        super().__init__(f"{method} {path}: no answer")
        self.note, self.sent = note, sent


@dataclass(frozen=True)
class Answer:
    """An answer's status, and its document: `None` where the body is no JSON, or did not come whole."""

    status: int
    doc: Any


def _context() -> ssl.SSLContext:
    # Not `ssl.create_default_context()`, which would write the key log.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_default_certs()
    return context


def _excepted(host: str) -> bool:
    """Whether `NO_PROXY` names this host, a domain above it, or every host."""
    for one in (os.environ.get("no_proxy") or os.environ.get("NO_PROXY") or "").split(","):
        name = one.strip().lower().lstrip(".")
        if name == "*" or (name and (host.lower() == name or host.lower().endswith("." + name))):
            return True
    return False


def _connection(address: str, method: str, path: str) -> http.client.HTTPConnection:
    """A connection to make, not yet open."""
    scheme, host, port = _address.split(address)
    bare = host.strip("[]")
    if scheme == "http":        # this machine's own address: `_address.split` takes no other
        return http.client.HTTPConnection("127.0.0.1" if bare == "localhost" else bare, port, timeout=TIMEOUT_S)
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    if not proxy or _excepted(bare):
        return http.client.HTTPSConnection(bare, port, timeout=TIMEOUT_S, context=_context())
    found = _PROXY.fullmatch(proxy)
    if found is None or not 1 <= int(found[2]) <= 65535:
        raise CallFailed(method, path, "(HTTPS_PROXY is not an http://host:port address)")
    tunnel = http.client.HTTPSConnection(found[1].strip("[]"), int(found[2]), timeout=TIMEOUT_S, context=_context())
    tunnel.set_tunnel(bare, port)
    return tunnel


def call(address: str, method: str, path: str, *, client: str, token: str | None = None, body: Any = None,
         more: dict[str, str] | None = None) -> Answer:
    """One call, and its answer, whatever its status. Raises `CallFailed` where none came. A `body` of
    bytes is posted as it is, and any other as JSON; `more` are the headers a call adds of its own."""
    if token is not None and not is_token(token):
        raise CallFailed(method, path)
    headers = {"X-Poisson-Client": client, "X-Poisson-Contract": CONTRACT, "Accept": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    headers.update(more or {})
    raw = None
    if method == "POST":
        headers["Content-Type"] = "application/json"
        raw = body if isinstance(body, bytes) else json.dumps({} if body is None else body).encode("utf-8")
    try:
        going = _Going(_connection(address, method, path), method, _address.PATH + path, raw, headers)
    except (OSError, ValueError):       # certificates that cannot be read
        going = None
    if going is not None:
        going.wait()
    if going is None or going.answer is None:   # raised here, out of any `except`, so that it carries no other error
        raise CallFailed(method, path, sent=going is not None and going.sent)
    return going.answer


class _Going:
    """One request, made on a thread of its own so that nothing it does can outlast the limit. Once
    it is left, by the limit or by Ctrl-C, nothing more of it is written: a request that had not begun
    to leave never does."""

    def __init__(self, connection: http.client.HTTPConnection, *request: Any) -> None:
        self.answer: Answer | None = None
        self.sent = False
        self._connection, self._request = connection, request
        self._left, self._turn = False, threading.Lock()

    def wait(self) -> None:
        thread = threading.Thread(target=self._make, daemon=True)
        try:
            thread.start()
            thread.join(TIMEOUT_S)
        finally:
            self._leave()

    def _make(self) -> None:
        # Whatever a connection closed under it raises, there is no answer.
        with suppress(Exception):
            try:
                self._connection.connect()
                with self._turn:
                    if self._left:
                        return
                    self.sent = True
                _write(self._connection, *self._request)
                reply = self._connection.getresponse()
                if reply.status in _SAY_ALL:
                    self._came(Answer(reply.status, None))
                raw = reply.read(ANSWER_BYTES)
                if not reply.length or len(raw) == ANSWER_BYTES:    # else more was to come
                    self._came(Answer(reply.status, _document(raw)))
            finally:
                self._connection.close()

    def _came(self, answer: Answer) -> None:
        with self._turn:
            if not self._left:
                self.answer = answer

    def _leave(self) -> None:
        with self._turn:
            self._left = True
        at = self._connection.sock
        if at is not None:
            with suppress(OSError):
                # The socket's own, and not TLS's, which would leave the rest to go out in the clear.
                (super(ssl.SSLSocket, at) if isinstance(at, ssl.SSLSocket) else at).shutdown(_BOTH_WAYS)


def _write(connection: http.client.HTTPConnection, method: str, path: str, raw: bytes | None, headers: dict[str, str]) -> None:
    """Write a request out. A large one can be answered at its first bytes and the rest refused, which
    breaks the write: the answer is there all the same, and is looked for."""
    try:
        connection.request(method, path, body=raw, headers=headers)
    except TimeoutError:
        raise
    except OSError:
        pass


def _document(raw: bytes) -> Any:
    try:
        return json.loads(raw)
    except (ValueError, RecursionError):
        return None
