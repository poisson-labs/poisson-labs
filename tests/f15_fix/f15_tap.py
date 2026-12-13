"""A tap in front of the local server: every request a client makes is written down, then passed
on unchanged, and the answer comes back unchanged.

The MCP server and the chat run as child processes with a lab home of the tap's own
(`POISSON_LAB_HOME`): its `service.address` names the tap, and its `service.token` and `install`
are the real server's. So what a client sent is seen from outside the client, and what it was
answered is the real server's answer.

Standard library only. It shares no code with the lab.
"""

from __future__ import annotations

import http.client
import json
import re
import shutil
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

#: The contract's calls a test names, as (method, path under /api/v1). A `{}` part is one name.
CALLS: dict[str, tuple[str, str]] = {
    "O1": ("GET", "/health"),
    "O6": ("GET", "/systems"),
    "O20": ("POST", "/systems/{}/plans"),
    "O22": ("GET", "/plans/{}"),
    "O23": ("POST", "/plans/{}/revise"),
    "O24": ("POST", "/plans/{}/start"),
    "O25": ("GET", "/jobs"),
    "O26": ("GET", "/jobs/{}"),
    "O27": ("GET", "/jobs/{}/log"),
    "O28": ("POST", "/jobs/{}/stop"),
    "O32": ("GET", "/systems/{}/comparisons"),
    "O33": ("GET", "/comparisons/{}"),
    "O47": ("GET", "/systems/{}/fixes"),
    "O48": ("GET", "/fixes/{}"),
    # The pinned tests' verify call (contract 1.2): refused for the `mcp` client. A request to it
    # is seen whether or not the server serves it.
    "O54": ("POST", "/pins/{}/verify"),
}


def _pattern(path: str) -> re.Pattern[str]:
    return re.compile("^" + re.escape(path).replace(re.escape("{}"), "[^/]+") + "$")


_PATTERNS = {name: (method, _pattern(path)) for name, (method, path) in CALLS.items()}


@dataclass
class Seen:
    """One request as the tap saw it."""

    method: str
    path: str                 # under /api/v1, without the query
    query: str
    headers: dict[str, str]   # names in lower case
    body: bytes
    status: int = 0

    @property
    def client(self) -> str | None:
        return self.headers.get("x-poisson-client")

    @property
    def call(self) -> str | None:
        """The contract's id for this request when it is one of `CALLS`, else `None`."""
        for name, (method, pattern) in _PATTERNS.items():
            if method == self.method and pattern.match(self.path):
                return name
        return None

    @property
    def json(self) -> Any:
        return json.loads(self.body) if self.body else None


@dataclass
class Tap:
    """Serves on a loopback port of its own and passes everything to `address`."""

    address: str              # the real server's, ending /api/v1
    real_home: Path
    home: Path                # the lab home a client is given
    seen: list[Seen] = field(default_factory=list)
    _server: Any = None

    def __post_init__(self) -> None:
        target = urlsplit(self.address)
        tap = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: Any) -> None:  # nothing on standard error
                return

            def _pass(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                parts = urlsplit(self.path)
                under = parts.path.removeprefix("/api/v1")
                one = Seen(self.command, under, parts.query, {k.lower(): v for k, v in self.headers.items()}, body)
                tap.seen.append(one)
                conn = http.client.HTTPConnection(target.hostname, target.port, timeout=60)
                try:
                    headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "connection")}
                    conn.request(self.command, self.path, body=body or None, headers=headers)
                    answer = conn.getresponse()
                    raw = answer.read()
                    one.status = answer.status
                    self.send_response(answer.status)
                    for k, v in answer.getheaders():
                        if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                            self.send_header(k, v)
                    self.send_header("Content-Length", str(len(raw)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(raw)
                finally:
                    conn.close()
                self.close_connection = True

            do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, name="f15-tap", daemon=True).start()
        self.home.mkdir(parents=True, exist_ok=True)
        self.home.chmod(0o700)
        port = self._server.server_address[1]
        (self.home / "service.address").write_text(f"http://127.0.0.1:{port}/api/v1\n", encoding="ascii")
        for name in ("service.token", "install"):
            shutil.copyfile(self.real_home / name, self.home / name)
            (self.home / name).chmod(0o600)
        (self.home / "service.address").chmod(0o600)

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def clear(self) -> None:
        self.seen.clear()

    def calls(self, client: str | None = None) -> list[Seen]:
        return [s for s in list(self.seen) if client is None or s.client == client]

    def named(self, *ids: str, client: str | None = None) -> list[Seen]:
        return [s for s in self.calls(client) if s.call in ids]
