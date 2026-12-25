"""The one client for a cloud address.

- A call goes to the address it is given and nowhere else: a redirect is an answer like any
  other, and is not followed.
- Over https the certificate and the host's name are always checked, against the certificates
  OpenSSL finds, `SSL_CERT_FILE` and `SSL_CERT_DIR` among them. Nothing turns that off. No key log
  is written, whatever `SSLKEYLOGFILE` says.
- `HTTPS_PROXY`, but for the hosts in `NO_PROXY`, is asked for a tunnel, and TLS is spoken to the
  cloud inside it: the proxy learns the host's name and the port. No other proxy variable is read.
- A plain http address is this machine's own: it uses no proxy, and `localhost` is never looked up.
- A call that gets no answer raises `CallFailed`, which holds its method and its path and nothing of
  what was sent. An error of `http.client`'s can hold a header, so none is carried or chained."""

from __future__ import annotations

import http.client
import json
import os
import re
import ssl
from dataclasses import dataclass
from typing import Any

from poisson_labs.cloud import _address
from poisson_labs.cloud._clean import is_token

#: The contract this client speaks.
CONTRACT = "1.3"
#: The longest a connection, or any one read of an answer, is waited for.
TIMEOUT_S = 30
#: The most of an answer that is read. Every document it asks for is far smaller.
ANSWER_BYTES = 1 << 20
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
    """An answer's status, and its document: `None` where the body is no JSON."""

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
    answer, sent = None, False
    try:
        connection = _connection(address, method, path)
        try:
            connection.connect()
            sent = True
            _write(connection, method, _address.PATH + path, raw, headers)
            reply = connection.getresponse()
            answer = Answer(reply.status, _document(reply.read(ANSWER_BYTES)))
        finally:
            connection.close()
    except (OSError, http.client.HTTPException, ValueError):
        pass
    if answer is None:          # raised here, out of the `except`, so that it carries no other error
        raise CallFailed(method, path, sent=sent)
    return answer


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
