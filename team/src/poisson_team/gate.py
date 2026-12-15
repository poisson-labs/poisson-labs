"""The gate: TLS, the team login, and the forward to the lab's local server on loopback.

    serve(*, data, team, listen, lab_port, clock, log) -> Gate (.port, .close())

`data` is the team's data folder (`data/`; the local server's home is `data/lab`). `team` is
`{"name", "address", "port", "https", "month_cap_usd"}`. Every connection starts with the edge's
PROXY protocol v1 line, which gives the client's address; then TLS 1.2 or later (HTTPS modes 1
and 2), or plain HTTP to the team's own proxy on the server's loopback (mode 3).

With no valid session, only the sign-in page, its stylesheet, its font and the sign-in post
answer. A page asked answers 303 to the sign-in page keeping the path; anything else answers
the 401 document. With a session, the gate checks `Origin` on every request that is not
`GET` or `HEAD`, refuses a client word other than `dashboard`, the stop route, an import, and a
body that names a person, holds a plan's start to the month's cap, and forwards the rest to the
local server with the local server's own dashboard session, never the browser's cookie or
`Authorization`. It keeps no session file and no list of people: its one record of a sign-in is
one log line.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import html
import http.client
import http.server
import importlib.util
import json
import os
import re
import secrets
import socket
import ssl
import threading
import time
import urllib.parse
from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from . import _common as common
from . import login as logins

COOKIE = "poisson_team"
SESSION_SECONDS = 7 * 24 * 3600
F0_REFRESH = timedelta(days=6)
FAILS_PER_ADDRESS = 5
FAILS_ALL = 50
LIMIT = timedelta(minutes=15)
MAX_BODY = 8 * 1024 * 1024
SESSION_LABEL = b"poisson.team.session/1\x00"
F0_COOKIE = "poisson_session"
F0_CONTRACT = "1.2"
#: How long the accepting thread waits after an `accept()` that failed, before the next.
ACCEPT_PAUSE = 0.05

WRONG = "That passphrase is not right."
TOO_MANY = "Too many wrong passphrases. Signing in from here is refused for 15 minutes."
LOGIN_PATH = "/_team/login"
LOGOUT_PATH = "/_team/logout"
CSS_PATH = "/_team/login.css"
FONT_PATH = "/_team/geist.woff2"

#: What every protected path answers with no session.
NO_SESSION = {"schema": "poisson.api.error/1", "error": "no_token", "reason": "team_login",
              "sentence": "Sign in with the team's passphrase first.", "next": None}
SENTENCES = {
    ("not_allowed", "origin"): "A change is taken only from the team's own address.",
    ("not_allowed", "team_client"): "Only the dashboard reaches the team's server through its address.",
    ("not_allowed", "team_no_names"): "The team container records no person's name.",
    ("not_found", None): "There is nothing at this address.",
    ("unavailable", None): "The team's server is not answering.",
    ("bad_request", None): "This request cannot be read.",
}
STATUS = {"not_allowed": 403, "not_found": 404, "unavailable": 503, "bad_request": 400, "refused": 409, "too_large": 413}

#: Headers a browser's request may carry to the local server. Everything else, `Cookie`,
#: `Authorization`, `X-Poisson-Install` and the forwarding headers among them, stays at the gate.
FORWARDED = ("accept", "accept-language", "content-type", "idempotency-key", "x-poisson-client", "x-poisson-contract",
             "x-poisson-content", "user-agent", "if-none-match", "if-modified-since")
HOP = ("connection", "keep-alive", "transfer-encoding", "content-length", "set-cookie", "proxy-connection", "upgrade")
START = re.compile(r"^/api/v1/plans/([^/]+)/start$")
SESSION_VALUE = re.compile(r"^([0-9a-f]{32})\.([0-9]{1,12})\.([0-9a-f]{64})$")
ADDRESS_CHARS = re.compile(r"^[0-9A-Fa-f.:]{2,45}$")

Answer = tuple[int, list[tuple[str, str]], bytes]


def error(error: str, reason: str | None = None, sentence: str | None = None, status: int | None = None) -> dict[str, Any]:
    return {"schema": "poisson.api.error/1", "error": error, "reason": reason,
            "sentence": sentence or SENTENCES.get((error, reason)) or SENTENCES.get((error, None)) or "The gate refused this.",
            "next": None}


def _json(status: int, document: dict[str, Any]) -> Answer:
    return status, [("Content-Type", "application/json"), ("Cache-Control", "no-store")], json.dumps(document).encode("utf-8")


def refused(err: str, reason: str | None = None, sentence: str | None = None, status: int | None = None) -> Answer:
    return _json(status or STATUS.get(err, 403), error(err, reason, sentence))


def _font() -> bytes:
    """The dashboard's own face (Geist, SIL OFL), served for the sign-in page under `/_team/`."""
    spec = importlib.util.find_spec("poisson_labs")
    if spec is not None and spec.origin:
        found = Path(spec.origin).resolve().parent / "dashboard" / "fonts" / "geist-latin-wght-normal.woff2"
        with contextlib.suppress(OSError):
            return found.read_bytes()
    return b""


CSS = """@font-face { font-family: "Geist"; src: url("%s") format("woff2"); font-weight: 100 900; font-display: swap; }
:root { color-scheme: light dark; --ink: #1c1c1a; --paper: #fbfaf7; --muted: #6b6a66; --line: #dddad3; }
@media (prefers-color-scheme: dark) { :root { --ink: #ecebe7; --paper: #161615; --muted: #a3a19b; --line: #3a3936; } }
* { box-sizing: border-box; }
body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: var(--paper); color: var(--ink);
       font: 15px/1.5 "Geist", system-ui, sans-serif; }
main { width: min(380px, calc(100vw - 32px)); }
h1 { font-size: 20px; font-weight: 600; margin: 0 0 20px; }
label { display: block; color: var(--muted); font-size: 13px; margin-bottom: 6px; }
input { width: 100%%; font: inherit; padding: 9px 11px; border: 1px solid var(--line); border-radius: 6px; background: transparent; color: inherit; }
button { margin-top: 14px; font: inherit; font-weight: 600; padding: 8px 16px; border-radius: 6px; border: 1px solid var(--ink);
         background: var(--ink); color: var(--paper); cursor: pointer; }
p.said { margin: 14px 0 0; }
""" % FONT_PATH


def sign_in_page(team: str, said: str | None = None) -> bytes:
    """The sign-in page: the team's name, one passphrase field, one button. Nothing else, and no
    data. The form names no action, so it posts to the address it was opened at, `next` and all."""
    note = f'<p class="said" role="alert">{html.escape(said)}</p>' if said else ""
    page = ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n<meta name=\"referrer\" content=\"same-origin\">\n"
            f"<title>{html.escape(team)} · sign in</title>\n<link rel=\"stylesheet\" href=\"{CSS_PATH}\">\n</head>\n<body>\n<main>\n"
            f"<h1>{html.escape(team)}</h1>\n<form method=\"post\">\n<label for=\"passphrase\">The team's passphrase</label>\n"
            "<input id=\"passphrase\" name=\"passphrase\" type=\"password\" autocomplete=\"current-password\" required autofocus>\n"
            f"<button type=\"submit\">Sign in</button>\n</form>\n{note}\n</main>\n</body>\n</html>\n")
    return page.encode("utf-8")


def _html(status: int, body: bytes, more: list[tuple[str, str]] | None = None) -> Answer:
    # `same-origin`, not `no-referrer`: under `no-referrer` a browser sends `Origin: null` with the
    # sign-in form, and the gate takes a post from the team's own origin only.
    headers = [("Content-Type", "text/html; charset=utf-8"), ("Cache-Control", "no-store"), ("Referrer-Policy", "same-origin"),
               ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
               ("Content-Security-Policy", "default-src 'self'; form-action 'self'; frame-ancestors 'none'")]
    return status, headers + (more or []), body


def _see(where: str, more: list[tuple[str, str]] | None = None) -> Answer:
    return 303, [("Location", where), ("Cache-Control", "no-store")] + (more or []), b""


def local_next(value: str | None) -> str:
    """Where sign-in goes on to: a local path only, else `/`."""
    if not value or not value.startswith("/") or value.startswith("//") or value.startswith("/\\"):
        return "/"
    if any(c in value for c in "\r\n\x00\\") or urllib.parse.urlsplit(value).netloc:
        return "/"
    return value


def is_page(path: str) -> bool:
    """A page is an address a browser opens: not the API, not the dashboard's files, not the
    gate's own paths."""
    return not (path == "/api" or path.startswith("/api/") or path.startswith("/_dashboard") or path.startswith("/_team"))


def names_a_person(value: Any) -> bool:
    """A body holding `by` with a name: `by` a string, or `by.name` set."""
    if isinstance(value, dict):
        for key, held in value.items():
            if key == "by":
                if isinstance(held, str) and held.strip():
                    return True
                if isinstance(held, dict) and held.get("name") not in (None, ""):
                    return True
            if names_a_person(held):
                return True
    elif isinstance(value, list):
        return any(names_a_person(v) for v in value)
    return False


def _parse_utc(text: Any) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=common.now().tzinfo)
    except ValueError:
        return None


def _decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def month_figures(jobs: list[dict[str, Any]], now: datetime) -> tuple[Decimal, Decimal]:
    """What the month's cap counts. *Spent*: each ended job started this calendar month in
    UTC, at its `progress.spent_usd`, or at its `cap_usd` when that is null. *Held*: each queued
    or running job at its `cap_usd`. Each job is counted once."""
    spent, held = Decimal(0), Decimal(0)
    for job in jobs:
        progress = job.get("progress") or {}
        cap = _decimal(progress.get("cap_usd")) or Decimal(0)
        if job.get("status") in ("queued", "running"):
            held += cap
            continue
        at = _parse_utc((job.get("started") or {}).get("at"))
        if at is None or (at.year, at.month) != (now.year, now.month):
            continue
        used = _decimal(progress.get("spent_usd"))
        spent += used if used is not None else cap
    return spent, held


def month_sentence(cap: str) -> str:
    return (f"This plan's cap is more than is left of this month's {common.dollars(cap)}. "
            "Lower its cap or wait for next month.")


class Limits:
    """Five failures from one address in 15 minutes refuse that address for 15 minutes;
    fifty from all addresses refuse every sign-in for 15 minutes. Kept in memory only."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.by_address: dict[str, list[datetime]] = {}
        self.everyone: list[datetime] = []
        self.address_until: dict[str, datetime] = {}
        self.all_until: datetime | None = None

    def locked(self, address: str, at: datetime) -> bool:
        with self.lock:
            if self.all_until is not None:
                if at < self.all_until:
                    return True
                self.all_until, self.everyone = None, []
            until = self.address_until.get(address)
            if until is not None:
                if at < until:
                    return True
                del self.address_until[address]
                self.by_address.pop(address, None)
            return False

    def failed(self, address: str, at: datetime) -> None:
        with self.lock:
            mine = [t for t in self.by_address.get(address, []) if at - t < LIMIT] + [at]
            self.by_address[address] = mine
            if len(mine) >= FAILS_PER_ADDRESS:
                self.address_until[address] = at + LIMIT
            self.everyone = [t for t in self.everyone if at - t < LIMIT] + [at]
            if len(self.everyone) >= FAILS_ALL:
                self.all_until = at + LIMIT


class Gate:
    def __init__(self, *, data: Path, team: dict[str, Any], listen: tuple[str, int], lab_port: int,
                 clock: Callable[[], datetime], log: Callable[[str], None]) -> None:
        self.data, self.team, self.lab_port, self.clock, self.log = Path(data), dict(team), int(lab_port), clock, log
        self.name = str(team["name"])
        self.https = int(team.get("https") or 1)
        self.limits = Limits()
        self.revoked: set[str] = set()
        self._login: tuple[tuple[int, int, int], dict[str, Any]] | None = None
        self._login_lock = threading.Lock()
        self._secret = (self.data / "gate" / "secret").read_bytes()
        self._f0: tuple[str, datetime] | None = None
        self._f0_lock = threading.Lock()
        self._start_lock = threading.Lock()
        self.font = _font()
        self.context: ssl.SSLContext | None = None
        if self.https != 3:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(str(self.data / "tls" / "cert.pem"), str(self.data / "tls" / "key.pem"))
            self.context = context
        self.origins = self._origins()
        self._server = socket.create_server(listen, family=socket.AF_INET6 if ":" in listen[0] else socket.AF_INET, backlog=128,
                                            reuse_port=False)
        self.port = self._server.getsockname()[1]
        self._closed = False
        threading.Thread(target=self._accept, name="poisson-team-gate", daemon=True).start()

    # ---- the address and the origin

    def _origins(self) -> set[str]:
        address, port = str(self.team["address"]), int(self.team["port"])
        host = f"[{address}]" if ":" in address else address
        found = {f"https://{host}" + ("" if port == 443 else f":{port}")}
        if self.https == 3:
            # The team's own HTTPS proxy is in front, on this server's loopback: the page
            # was opened at its address, by `https`, or by plain HTTP on the published port.
            found |= {f"https://{host}", f"https://{host}:{port}", f"http://{host}:{port}"}
        return found

    # ---- connections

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
            threading.Thread(target=self._connection, args=(conn, peer), daemon=True).start()

    @staticmethod
    def _proxy_line(conn: socket.socket) -> tuple[str, int] | None:
        """The edge's PROXY protocol v1 line: `PROXY TCP4|TCP6|UNKNOWN src dst sport dport`.
        Read a byte at a time, so nothing after it is taken from the TLS that follows."""
        line = b""
        while not line.endswith(b"\r\n"):
            if len(line) >= 107:
                return None
            byte = conn.recv(1)
            if not byte:
                return None
            line += byte
        parts = line[:-2].decode("ascii", "replace").split(" ")
        if parts[0] != "PROXY":
            return None
        if len(parts) >= 2 and parts[1] == "UNKNOWN":
            return ("unknown", 0)
        if len(parts) != 6 or parts[1] not in ("TCP4", "TCP6") or not ADDRESS_CHARS.match(parts[2]) or not parts[4].isdigit():
            return None
        return parts[2], int(parts[4])

    def _connection(self, conn: socket.socket, peer: Any) -> None:
        try:
            conn.settimeout(30)
            source = self._proxy_line(conn)
            if source is None:
                conn.close()
                return
            if self.context is not None:
                try:
                    conn = self.context.wrap_socket(conn, server_side=True)
                except (ssl.SSLError, OSError):
                    conn.close()
                    return
            _Handler(conn, source, self)
        except (OSError, ValueError):
            pass
        finally:
            with contextlib.suppress(OSError):
                conn.close()

    def close(self) -> None:
        self._closed = True
        with contextlib.suppress(OSError):
            self._server.shutdown(socket.SHUT_RDWR)   # wakes the accept() thread; close() alone does not on Linux
        with contextlib.suppress(OSError):
            self._server.close()

    # ---- the login and the session

    def login(self) -> dict[str, Any]:
        file = self.data / "gate" / "login.json"
        info = file.stat()
        key = (info.st_ino, info.st_mtime_ns, info.st_size)
        with self._login_lock:
            if self._login is None or self._login[0] != key:
                self._login = (key, logins.read(self.data / "gate"))
            return self._login[1]

    def _key(self, epoch: str) -> bytes:
        return hmac.new(self._secret, SESSION_LABEL + epoch.encode("utf-8"), hashlib.sha256).digest()

    def new_session(self) -> tuple[str, int]:
        ident = secrets.token_hex(16)
        ends = int(self.clock().timestamp()) + SESSION_SECONDS
        body = f"{ident}.{ends}"
        mac = hmac.new(self._key(str(self.login()["epoch"])), body.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{body}.{mac}", ends

    def session(self, headers: Any) -> str | None:
        """The session id of a valid `poisson_team` cookie, or None."""
        value = None
        for header in headers.get_all("Cookie") or []:
            for part in header.split(";"):
                name, equals, held = part.strip().partition("=")
                if equals and name == COOKIE:
                    value = held
        if not value:
            return None
        found = SESSION_VALUE.match(value)
        if found is None:
            return None
        ident, ends = found.group(1), int(found.group(2))
        if ends <= self.clock().timestamp() or ident in self.revoked:
            return None
        try:
            epoch = str(self.login()["epoch"])
        except (OSError, ValueError, KeyError):
            return None
        want = hmac.new(self._key(epoch), f"{ident}.{ends}".encode("ascii"), hashlib.sha256).hexdigest()
        return ident if hmac.compare_digest(want, found.group(3)) else None

    def _line(self, address: str, what: str) -> None:
        self.log(f"{common.utc(self.clock())} {address} {what}")

    # ---- the answer

    def answer(self, method: str, target: str, headers: Any, body: bytes, address: str) -> Answer:
        split = urllib.parse.urlsplit(target)
        path = split.path
        if path in (LOGIN_PATH, CSS_PATH, FONT_PATH):
            return self._open(method, path, split.query, headers, body, address)
        session = self.session(headers)
        if path == LOGOUT_PATH and method == "POST":
            if headers.get("Origin") not in self.origins:
                return refused("not_allowed", "origin")
            if session is not None:
                self.revoked.add(session)
            return _see(LOGIN_PATH, [("Set-Cookie", f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict")])
        if session is None:
            if method in ("GET", "HEAD") and is_page(path):
                return _see(LOGIN_PATH + "?next=" + urllib.parse.quote(target, safe=""))
            return _json(401, NO_SESSION)
        if path.startswith("/_team") or path.startswith("/_server"):
            return refused("not_found")
        if method not in ("GET", "HEAD") and headers.get("Origin") not in self.origins:
            return refused("not_allowed", "origin")
        client = headers.get("X-Poisson-Client")
        if client is not None and client != "dashboard":
            return refused("not_allowed", "team_client")
        if method == "POST" and path.rstrip("/") == "/api/v1/imports":
            # No client from the network starts an import; none is the dashboard's.
            return refused("not_allowed", "team_client")
        if body:
            try:
                doc = json.loads(body)
            except (ValueError, UnicodeDecodeError):
                doc = None
            if names_a_person(doc):
                return refused("not_allowed", "team_no_names")
        if "code" in urllib.parse.parse_qs(split.query, keep_blank_values=True):
            # A one-time code from the network never reaches the local server.
            kept = [(k, v) for k, v in urllib.parse.parse_qsl(split.query, keep_blank_values=True) if k != "code"]
            target = path + ("?" + urllib.parse.urlencode(kept) if kept else "")
        started = START.match(path) if method == "POST" else None
        if started is not None:
            with self._start_lock:
                over = self._over_month(urllib.parse.unquote(started.group(1)))
                if over is not None:
                    return over
                return self.forward(method, target, headers, body)
        return self.forward(method, target, headers, body)

    def _open(self, method: str, path: str, query: str, headers: Any, body: bytes, address: str) -> Answer:
        """The sign-in page, its stylesheet, its font and the sign-in post: the only paths that
        answer with no session."""
        if path == CSS_PATH and method in ("GET", "HEAD"):
            return 200, [("Content-Type", "text/css; charset=utf-8"), ("Cache-Control", "no-store")], CSS.encode("utf-8")
        if path == FONT_PATH and method in ("GET", "HEAD"):
            return 200, [("Content-Type", "font/woff2"), ("Cache-Control", "no-store")], self.font
        if path != LOGIN_PATH:
            return refused("not_found")
        if method in ("GET", "HEAD"):
            return _html(200, sign_in_page(self.name))
        if method != "POST":
            return refused("not_found")
        if headers.get("Origin") not in self.origins:
            return refused("not_allowed", "origin")
        if self.https == 3:
            # Mode 3: the team's own proxy is in front, and the port is published on this
            # server's loopback only, so the last X-Forwarded-For entry names the person.
            forwarded = [a.strip() for a in (headers.get("X-Forwarded-For") or "").split(",") if a.strip()]
            if forwarded and ADDRESS_CHARS.match(forwarded[-1]):
                address = forwarded[-1]
        at = self.clock()
        if self.limits.locked(address, at):
            self._line(address, "refused")
            return _html(429, sign_in_page(self.name, TOO_MANY))
        form = urllib.parse.parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True)
        given = (form.get("passphrase") or [""])[0]
        try:
            right = bool(given) and logins.matches(self.login(), given)
        except (OSError, ValueError):
            right = False
        if not right:
            self.limits.failed(address, at)
            self._line(address, "refused")
            return _html(401, sign_in_page(self.name, WRONG))
        value, _ = self.new_session()
        wanted = (form.get("next") or urllib.parse.parse_qs(query).get("next") or [None])[0]
        self._line(address, "signed in")
        return _see(local_next(wanted), [("Set-Cookie", f"{COOKIE}={value}; Path=/; Max-Age={SESSION_SECONDS}; HttpOnly; Secure; SameSite=Strict")])

    # ---- the month's cap

    def _f0_get(self, path: str) -> tuple[int, Any]:
        status, _, raw = self.forward("GET", path, None, b"", dashboard=True)
        try:
            return status, json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return status, None

    def _over_month(self, plan_name: str) -> Answer | None:
        cap_text = str(self.team.get("month_cap_usd") or "")
        month_cap = _decimal(cap_text)
        if month_cap is None:
            return None
        status, plan = self._f0_get(f"/api/v1/plans/{urllib.parse.quote(plan_name, safe='')}")
        if status != 200 or not isinstance(plan, dict):
            return None                         # the server answers for a plan it does not know
        jobs: list[dict[str, Any]] = []
        cursor = None
        for _ in range(1000):
            query = "?limit=200" + (f"&cursor={urllib.parse.quote(cursor, safe='')}" if cursor else "")
            status, page = self._f0_get("/api/v1/jobs" + query)
            if status != 200 or not isinstance(page, dict):
                return refused("unavailable")
            jobs.extend(item for item in page.get("items") or [] if isinstance(item, dict))
            cursor = page.get("next_cursor")
            if not cursor:
                break
        spent, held = month_figures(jobs, self.clock())
        left = max(Decimal(0), month_cap - spent - held)
        cap = _decimal(plan.get("cap_usd"))
        if cap is None or cap > left:
            return refused("refused", "over_month_cap", month_sentence(cap_text), status=409)
        return None

    # ---- the forward

    def _f0_session(self, *, renew: bool = False) -> str | None:
        """The local server's own dashboard session, held in memory: a one-time code from the
        session-code call as the `cli` client with the local server's token, then `/?code=` on
        loopback."""
        with self._f0_lock:
            if self._f0 is not None and not renew and self.clock() - self._f0[1] < F0_REFRESH:
                return self._f0[0]
            home = self.data / "lab"
            try:
                token = (home / "service.token").read_text(encoding="utf-8").strip()
                install = (home / "install").read_text(encoding="utf-8").strip()
            except OSError:
                return None
            host = f"127.0.0.1:{self.lab_port}"
            try:
                c = http.client.HTTPConnection("127.0.0.1", self.lab_port, timeout=30)
                c.request("POST", "/api/v1/session/code", body=b"{}", headers={
                    "Host": host, "Authorization": f"Bearer {token}", "X-Poisson-Client": "cli", "X-Poisson-Contract": F0_CONTRACT,
                    "X-Poisson-Install": install, "Content-Type": "application/json", "Idempotency-Key": "team-gate-" + secrets.token_hex(8)})
                reply = c.getresponse()
                made = json.loads(reply.read() or b"null")
                c.close()
                if reply.status != 201 or not isinstance(made, dict) or not isinstance(made.get("code"), str):
                    return None
                c = http.client.HTTPConnection("127.0.0.1", self.lab_port, timeout=30)
                c.request("GET", "/?code=" + urllib.parse.quote(made["code"], safe=""), headers={"Host": host})
                reply = c.getresponse()
                reply.read()
                cookies = reply.headers.get_all("Set-Cookie") or []
                c.close()
            except (OSError, http.client.HTTPException, ValueError):
                return None
            for cookie in cookies:
                name, _, value = cookie.split(";")[0].strip().partition("=")
                if name == F0_COOKIE and value:
                    self._f0 = (value, self.clock())
                    return value
            return None

    def forward(self, method: str, target: str, headers: Any, body: bytes, *, dashboard: bool = False) -> Answer:
        out: list[tuple[str, str]] = [("Host", f"127.0.0.1:{self.lab_port}")]
        if headers is not None:
            for name in FORWARDED:
                for value in headers.get_all(name) or []:
                    out.append((name, value))
        if dashboard:
            out += [("X-Poisson-Client", "dashboard"), ("X-Poisson-Contract", F0_CONTRACT), ("Accept", "application/json")]
        if method not in ("GET", "HEAD"):
            out.append(("Origin", f"http://127.0.0.1:{self.lab_port}"))
        for attempt in (0, 1):
            cookie = self._f0_session(renew=attempt == 1)
            sent = out + ([("Cookie", f"{F0_COOKIE}={cookie}")] if cookie else [])
            try:
                c = http.client.HTTPConnection("127.0.0.1", self.lab_port, timeout=600)
                c.putrequest(method, target, skip_host=True, skip_accept_encoding=True)
                for name, value in sent:
                    c.putheader(name, value)
                if body or method not in ("GET", "HEAD"):
                    c.putheader("Content-Length", str(len(body)))
                c.endheaders(body if body else None)
                reply = c.getresponse()
                data = reply.read()
                status, got = reply.status, reply.getheaders()
                c.close()
            except (OSError, http.client.HTTPException):
                return refused("unavailable")
            if status == 401 and attempt == 0:
                # Its session ended (its clock, or a restart): a new one, once.
                continue
            break
        kept = [(k, v) for k, v in got if k.lower() not in HOP]
        return status, kept, data


class _Handler(http.server.BaseHTTPRequestHandler):
    """One connection's requests, after the PROXY line and TLS."""

    protocol_version = "HTTP/1.1"
    server_version = "poisson-team"
    sys_version = ""
    timeout = 30

    def __init__(self, conn: Any, source: tuple[str, int], gate: Gate) -> None:
        self.gate = gate
        super().__init__(conn, source, None)  # type: ignore[arg-type]

    def _serve(self) -> None:
        length = self.headers.get("Content-Length")
        if self.headers.get("Transfer-Encoding"):
            self._send(*_json(411, error("bad_request")), close=True)
            return
        body = b""
        if length is not None:
            if not (length.isascii() and length.isdigit()) or int(length) > MAX_BODY:
                self._send(*_json(413, error("too_large", sentence="The request's body is over this server's limit.")), close=True)
                return
            body = self.rfile.read(int(length))
        address = self.client_address[0]
        try:
            status, headers, data = self.gate.answer(self.command, self.path, self.headers, body, address)
        except Exception:  # noqa: BLE001 - one fixed answer, nothing of the machine's
            status, headers, data = _json(503, error("unavailable"))
        self._send(status, headers, data)

    def _send(self, status: int, headers: list[tuple[str, str]], data: bytes, close: bool = False) -> None:
        try:
            self.send_response(status)
            for name, value in headers:
                self.send_header(name, value)
            self.send_header("X-Poisson-Team", self.gate.name)
            self.send_header("Content-Length", str(len(data)))
            if close:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
            self.wfile.flush()
        except OSError:
            self.close_connection = True

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _serve  # noqa: N815

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - only sign-in lines are logged
        pass

    def log_request(self, code: Any = "-", size: Any = "-") -> None:
        pass


def serve(*, data: Path, team: dict[str, Any], listen: tuple[str, int], lab_port: int, clock: Callable[[], datetime],
          log: Callable[[str], None]) -> Gate:
    return Gate(data=Path(data), team=team, listen=listen, lab_port=lab_port, clock=clock, log=log)
