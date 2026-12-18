"""The stand-in API: a small local server the dashboard's tests drive the pages against.

It does two things a local server does for a page, and nothing else:

- it serves the dashboard's own files (the one HTML document for every route, the rest under
  `/_dashboard/`), with the local server's content security policy and session rules;
- it answers `/api/v1` from `recorded/`: what a local server answered for the contract
  fixture (`record.py`), plus the little behaviour a page needs to be driven: paging, the
  scenario and `timings_of` fields, plans (O20, O23), a job that is started and stopped (O24,
  O26, O28) and setup changes (O14, O15).

It is not a server and shares no code with one. It works out no number. A test changes what it
answers with `answer`, `alter`, `hold`, `stop` and `start`, and reads what a page asked for in
`requests`.

Standard library only.
"""

from __future__ import annotations

import copy
import hashlib
import datetime as dt
import http.server
import json
import mimetypes
import re
import secrets
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Iterable

HERE = Path(__file__).resolve().parent
RECORDED = HERE / "recorded"
API = "/api/v1"
FILES = "/_dashboard/"
COOKIE = "poisson_session"
CONTRACT = "1.1"

#: The policy every dashboard file is served with.
CSP = "default-src 'self'; form-action 'none'; frame-ancestors 'none'"

#: The server's two fixed pages, as the server's own tests hold them.
OPENS_FROM_TERMINAL = "This page opens from your terminal. Run <code>poisson up</code> and it opens here."
USED_OR_OLD = "This link has been used or is more than a minute old. Run <code>poisson up</code> for a new one."

#: Every open call of contract 1.1: its id, method and path.
CALLS: list[tuple[str, str, str]] = [
    ("O1", "GET", "/health"), ("O2", "GET", "/contract"), ("O3", "GET", "/whoami"), ("O4", "GET", "/doctor"),
    ("O5", "GET", "/keys"), ("O6", "GET", "/systems"), ("O7", "GET", "/systems/{}"), ("O8", "POST", "/systems"),
    ("O9", "GET", "/systems/{}/setup"), ("O10", "POST", "/setup/check"), ("O11", "POST", "/systems/{}/setup/proposals"),
    ("O12", "PUT", "/systems/{}/setup"), ("O13", "GET", "/systems/{}/setup/changes"),
    ("O14", "POST", "/systems/{}/setup/changes/{}/accept"), ("O15", "POST", "/systems/{}/setup/changes/{}/skip"),
    ("O16", "GET", "/systems/{}/send"), ("O17", "PUT", "/systems/{}/send"), ("O18", "GET", "/systems/{}/map"),
    ("O19", "POST", "/systems/{}/downstream"), ("O20", "POST", "/systems/{}/plans"), ("O21", "GET", "/systems/{}/plans"),
    ("O22", "GET", "/plans/{}"), ("O23", "POST", "/plans/{}/revise"), ("O24", "POST", "/plans/{}/start"),
    ("O25", "GET", "/jobs"), ("O26", "GET", "/jobs/{}"), ("O27", "GET", "/jobs/{}/log"), ("O28", "POST", "/jobs/{}/stop"),
    ("O29", "GET", "/systems/{}/runs"), ("O30", "GET", "/runs/{}"), ("O31", "GET", "/systems/{}/baseline"),
    ("O32", "GET", "/systems/{}/comparisons"), ("O33", "GET", "/comparisons/{}"), ("O34", "GET", "/comparisons/{}/diff"),
    ("O35", "GET", "/comparisons/{}/check"), ("O36", "GET", "/runs/{}/where"), ("O37", "GET", "/comparisons/{}/where"),
    ("O38", "GET", "/runs/{}/rows"), ("O39", "GET", "/runs/{}/rows/{}"), ("O40", "GET", "/runs/{}/rows/{}/content"),
    ("O41", "POST", "/wording"), ("O42", "POST", "/imports"), ("O43", "GET", "/results/{}/preview"),
    ("O44", "GET", "/comparisons/{}/rows"), ("O45", "POST", "/session/code"), ("O46", "GET", "/results/format"),
    ("O46", "GET", "/results/format.html"),
]
_CALL_RES = [(i, m, re.compile("^" + re.escape(p).replace(r"\{\}", "([^/]+)") + "$")) for i, m, p in CALLS]

#: The query fields each call takes, `timings_of` among them. A field outside these is refused,
#: as a server refuses it (OT6).
QUERY = {
    "O6": {"limit", "cursor"}, "O13": {"limit", "cursor"}, "O21": {"limit", "cursor"}, "O25": {"limit", "cursor", "system"},
    "O27": {"limit", "cursor"}, "O29": {"limit", "cursor"}, "O32": {"limit", "cursor"}, "O36": {"scenario", "timings_of"},
    "O37": {"scenario", "timings_of"}, "O38": {"limit", "cursor", "scenario", "step", "outcome"}, "O40": {"max_bytes"},
    "O44": {"limit", "cursor", "scenario"},
}
CREATING = {"O8", "O11", "O20", "O23", "O24", "O42", "O45"}


def call_of(method: str, path: str) -> str | None:
    """The contract's id for a call (`O33`), or `None` for a path that is no open call."""
    for call, m, pattern in _CALL_RES:
        if m == method and pattern.match(path):
            return call
    return None


def utc(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def error(status: int, word: str, reason: str | None, sentence: str, next_: Any = None) -> tuple[int, dict]:
    return status, {"schema": "poisson.api.error/1", "error": word, "reason": reason, "sentence": sentence, "next": next_}


NOT_FOUND = error(404, "not_found", None, "There is no record of that name.")


class Seen:
    """One request a page made."""

    def __init__(self, method: str, target: str, headers: dict[str, str], raw: bytes):
        parts = urllib.parse.urlsplit(target)
        self.method = method
        self.target = target
        self.full_path = parts.path
        self.is_api = parts.path == API or parts.path.startswith(API + "/")
        self.path = parts.path[len(API):] if self.is_api else parts.path
        self.query: dict[str, list[str]] = urllib.parse.parse_qs(parts.query, keep_blank_values=True)
        self.headers = headers
        self.raw = raw
        try:
            self.body: Any = json.loads(raw) if raw else None
        except ValueError:
            self.body = None
        self.call = call_of(method, self.path) if self.is_api else None
        self.status: int | None = None
        self.json: Any = None          # what was answered, for an API call
        self.at = time.monotonic()
        self.session = False

    def one(self, name: str) -> str | None:
        values = self.query.get(name)
        return values[0] if values else None

    def __repr__(self) -> str:
        return f"<{self.method} {self.target} {self.call or ''} -> {self.status}>"


class Hold:
    """Requests that wait, so that a page can be seen while it is still loading."""

    def __init__(self, method: str | None, pattern: re.Pattern):
        self.method, self.pattern = method, pattern
        self.event = threading.Event()
        self.waiting = 0

    def release(self) -> None:
        self.event.set()


class Standin:
    """One stand-in server over one scene of the recordings.

    `files` is the folder that holds the dashboard: `index.html`, and beside it every file
    served under `/_dashboard/`.
    """

    def __init__(self, files: Path, scene: str = "base", port: int = 0):
        self.files = Path(files)
        self.scene = scene
        self.port = port
        self.now = dt.datetime(2026, 11, 16, 12, 0, 0, tzinfo=dt.timezone.utc)
        self.started_at = self.now
        self.requests: list[Seen] = []
        self.problems: list[str] = []
        self.sessions: set[str] = set()
        self.codes: dict[str, bool] = {}
        self.one: dict[tuple[str, str], tuple[int, Any]] = {}
        self.lists: dict[str, dict] = {}
        self.where: dict[tuple[str, str | None], tuple[int, Any]] = {}
        self.timings: dict[tuple[str, str], Any] = {}
        self.posts: list[dict] = []
        self.advance_per_poll = 0
        self._answers: list[tuple[str | None, re.Pattern, Any]] = []
        self._alters: list[tuple[str | None, re.Pattern, Callable]] = []
        self._holds: list[Hold] = []
        self._lock = threading.RLock()
        self._inflight = 0
        self._server: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._n = 100
        self._load("base")
        if scene != "base":
            self._load(scene)

    # ------------------------------------------------------------ the recordings

    def _load(self, scene: str) -> None:
        about, exchanges = read_recording(scene)
        self.about = about if scene == "base" else {**self.about, **{k: v for k, v in about.items() if k != "scene"}}
        self.system = self.about["system"]
        self.now = dt.datetime.strptime(self.about["clock"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        self.started_at = self.now
        for e in exchanges:
            method, path, query, body, status, answer = e["method"], e["path"], e["query"], e["body"], e["status"], e["json"]
            if method != "GET":
                self.posts = [p for p in self.posts if not (p["path"] == path and p["body"] == body)] + [e]
                continue
            if isinstance(answer, dict) and answer.get("schema") == "poisson.api.list/1":
                self.lists[path + ("?system" if "system" in query else "")] = answer
            elif "timings_of" in query:
                self.timings[(path, query["timings_of"])] = answer
            elif call_of("GET", path) in ("O36", "O37"):
                self.where[(path, query.get("scenario"))] = (status, answer)
            else:
                if isinstance(answer, dict) and answer.get("schema") == "poisson.api.setup/1":
                    # The server says which file a person accepted, by its digest. A recording
                    # made before it did holds a file accepted as it stood.
                    answer.setdefault("accepted_sha256", answer.get("sha256") if answer.get("accepted_at") else None)
                self.one[("GET", path)] = (status, answer)
        if "/jobs?system" in self.lists:
            self.lists["/jobs"] = self.lists.pop("/jobs?system")

    # ------------------------------------------------------------ serving, stopping, starting

    @property
    def origin(self) -> str:
        return f"http://localhost:{self.port}"

    @property
    def address(self) -> str:
        return self.origin + API

    def start(self) -> "Standin":
        """Serve. After `stop()` it serves again at the same address, as a restarted server
        does: `started_at` is new, and a session's cookie still works."""
        standin = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                pass

            def _do(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                seen = Seen(self.command, self.path, {k.lower(): v for k, v in self.headers.items()}, raw)
                standin._handle(seen, self)

            do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _do

        http.server.ThreadingHTTPServer.daemon_threads = True
        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        self.port = self._server.server_address[1]
        self.started_at = self.now
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        """Stop serving: a connection to the address is refused, as after `poisson down`."""
        if self._server is not None:
            for hold in self._holds:
                hold.release()
            self._server.shutdown()
            self._server.server_close()
            self._thread.join(5)
            self._server = None

    close = stop

    @property
    def serving(self) -> bool:
        return self._server is not None

    def settle(self, quiet: float = 0.15, timeout: float = 10.0) -> None:
        """Wait until no request has been in flight for a moment."""
        deadline = time.monotonic() + timeout
        last = len(self.requests)
        since = time.monotonic()
        while time.monotonic() < deadline:
            if self._inflight or len(self.requests) != last:
                last, since = len(self.requests), time.monotonic()
            elif time.monotonic() - since >= quiet:
                return
            time.sleep(0.02)

    # ------------------------------------------------------------ what a test sets

    def code(self) -> str:
        """A fresh one-time code, as `poisson up` prints in its link."""
        code = secrets.token_urlsafe(16)
        self.codes[code] = False
        return code

    def session(self) -> str:
        """A session opened already; the value of its cookie."""
        value = secrets.token_urlsafe(24)
        self.sessions.add(value)
        return value

    def cookie(self) -> dict:
        """A session's cookie, as a browser context takes it."""
        return {"name": COOKIE, "value": self.session(), "domain": "localhost", "path": "/", "httpOnly": True, "sameSite": "Strict"}

    def end_sessions(self) -> None:
        """Every session ends, as when the token file is new."""
        self.sessions.clear()

    def answer(self, method: str | None, path: str, status: int, body: Any = None) -> None:
        """From now on, answer `method path` (a path under `/api/v1`, or a pattern for one) with
        this. `body` may be a function of the request. The newest rule wins."""
        self._answers.insert(0, (method, _pattern(path), (status, body)))

    def alter(self, method: str | None, path: str, change: Callable[[Any, Seen], Any]) -> None:
        """From now on, pass what would be answered for `method path` through `change`, which
        edits the answer in place or returns another."""
        self._alters.append((method, _pattern(path), change))

    def fail(self, method: str | None, path: str, status: int = 503, reason: str = "tool_failed") -> None:
        """Answer `method path` as a server whose tool failed or whose file could not be read."""
        word = {503: "unavailable", 500: "internal", 404: "not_found", 401: "unauthenticated"}.get(status, "unavailable")
        self.answer(method, path, *error(status, word, reason, "This could not be read."))

    def hold(self, method: str | None = None, path: str = ".*") -> Hold:
        """Hold every matching request until `release()`."""
        hold = Hold(method, _pattern(path))
        self._holds.append(hold)
        return hold

    def calls(self, *ids: str, since: int = 0) -> list[Seen]:
        """The API requests seen, or those of the given call ids."""
        return [r for r in self.requests[since:] if r.is_api and (not ids or r.call in ids)]

    def mark(self) -> int:
        return len(self.requests)

    def item(self, path: str, name: str) -> dict:
        return next(i for i in self.lists[path]["items"] if i.get("name") == name or i.get("id") == name)

    def get(self, path: str) -> Any:
        """What is held for a `GET` of one record, to edit in place."""
        return self.one[("GET", path)][1]

    def put(self, path: str, body: Any, status: int = 200) -> None:
        self.one[("GET", path)] = (status, body)

    # ------------------------------------------------------------ one request

    def _handle(self, seen: Seen, h: http.server.BaseHTTPRequestHandler) -> None:
        with self._lock:
            self.requests.append(seen)
            self._inflight += 1
        try:
            for hold in list(self._holds):
                if (hold.method in (None, seen.method)) and seen.is_api and hold.pattern.fullmatch(seen.path):
                    hold.waiting += 1
                    hold.event.wait(60)
            cookie = _cookie(seen.headers.get("cookie", ""))
            seen.session = cookie in self.sessions
            if seen.is_api:
                with self._lock:
                    try:
                        status, body = self._api(seen)
                    except Exception as failure:     # a test's own `answer` or `alter` failed: say so, and answer
                        self.problems.append(f"{seen.method} {seen.target}: the stand-in failed: {failure!r}")
                        status, body = error(500, "internal", "standin", "The stand-in failed.")
                self._send_json(h, seen, status, body)
            else:
                self._page(seen, h)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with self._lock:
                self._inflight -= 1

    def _send(self, h: Any, seen: Seen, status: int, content_type: str, body: bytes, headers: Iterable[tuple[str, str]] = ()) -> None:
        seen.status = status
        h.send_response(status)
        h.send_header("Content-Type", content_type)
        h.send_header("Content-Length", str(len(body)))
        h.send_header("Cache-Control", "no-store")
        for name, value in headers:
            h.send_header(name, value)
        h.end_headers()
        if seen.method != "HEAD":
            h.wfile.write(body)

    def _send_json(self, h: Any, seen: Seen, status: int, body: Any) -> None:
        text = "" if body is None else json.dumps(body, ensure_ascii=False).replace("{origin}", self.origin)
        seen.json = None if body is None else json.loads(text)
        self._send(h, seen, status, "application/json", text.encode("utf-8"))

    # ------------------------------------------------------------ the dashboard's files and the session

    def _page(self, seen: Seen, h: Any) -> None:
        secure = [("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff")]
        if seen.method not in ("GET", "HEAD"):
            return self._send(h, seen, 405, "text/plain; charset=utf-8", b"", secure)
        if seen.full_path.startswith(FILES):
            file = (self.files / seen.full_path[len(FILES):]).resolve()
            inside = self.files.resolve() in file.parents
            if not inside or not file.is_file() or file.name == "index.html":
                return self._send(h, seen, 404, "text/plain; charset=utf-8", b"no such file", secure)
            kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            if file.suffix == ".js":
                kind = "text/javascript"
            if kind.startswith("text/") or kind.endswith(("javascript", "json")):
                kind += "; charset=utf-8"
            return self._send(h, seen, 200, kind, file.read_bytes(), secure)
        code = seen.one("code")
        if code is not None:
            if self.codes.get(code) is False:
                self.codes[code] = True
                value = self.session()
                rest = {k: v for k, v in seen.query.items() if k != "code"}
                where = seen.full_path + ("?" + urllib.parse.urlencode(rest, doseq=True) if rest else "")
                return self._send(h, seen, 302, "text/html; charset=utf-8", b"", secure + [
                    ("Location", where), ("Set-Cookie", f"{COOKIE}={value}; HttpOnly; SameSite=Strict; Path=/; Max-Age=604800")])
            if not seen.session:
                return self._send(h, seen, 200, "text/html; charset=utf-8", _fixed_page(USED_OR_OLD), secure)
        if not seen.session:
            return self._send(h, seen, 200, "text/html; charset=utf-8", _fixed_page(OPENS_FROM_TERMINAL), secure)
        document = self.files / "index.html"
        if not document.is_file():
            return self._send(h, seen, 500, "text/plain; charset=utf-8", b"the dashboard's index.html is not built", secure)
        self._send(h, seen, 200, "text/html; charset=utf-8", document.read_bytes(), secure)

    # ------------------------------------------------------------ the API

    def _api(self, seen: Seen) -> tuple[int, Any]:
        method, path, headers = seen.method, seen.path, seen.headers
        say = lambda text: self.problems.append(f"{method} {seen.target}: {text}")  # noqa: E731
        if "authorization" in headers:
            say("carries Authorization; the page holds no token")
        if not seen.session and seen.call not in ("O1", "O2"):
            return error(401, "unauthenticated", "no_session", "This call needs a session.")
        client, version = headers.get("x-poisson-client"), headers.get("x-poisson-contract")
        if client != "dashboard" or version != CONTRACT:
            say(f"X-Poisson-Client is {client!r} and X-Poisson-Contract is {version!r}; a page sends 'dashboard' and '{CONTRACT}'")
            return error(400, "bad_request", "header", "X-Poisson-Client and X-Poisson-Contract are needed.")
        if "x-poisson-content" in headers and seen.call != "O40":
            say("carries X-Poisson-Content on a call that is not O40")
        if method != "GET":
            if headers.get("origin") != self.origin:
                say(f"Origin is {headers.get('origin')!r}; a call that changes anything carries the page's own origin")
                return error(403, "not_allowed", "origin", "This call needs the page's own origin.")
            if seen.call in CREATING and not headers.get("idempotency-key"):
                say("a creating POST with no Idempotency-Key")
                return error(400, "bad_request", "idempotency_key", "Idempotency-Key is needed.")
        for rule_method, pattern, (status, body) in self._answers:
            if rule_method in (None, method) and pattern.fullmatch(path):
                return status, copy.deepcopy(body(seen) if callable(body) else body)
        if seen.call is None:
            say("is no open call of contract 1.1")
            return NOT_FOUND
        unknown = set(seen.query) - QUERY.get(seen.call, set())
        if unknown:
            say(f"query field {sorted(unknown)} is not one this call takes")
            return error(400, "bad_request", "unknown_field", f"Unknown field: {sorted(unknown)[0]}.")
        status, body = self._answer(seen)
        body = copy.deepcopy(body)
        for rule_method, pattern, change in self._alters:
            if rule_method in (None, method) and pattern.fullmatch(path):
                changed = change(body, seen)
                body = body if changed is None else changed
        return status, body

    def _answer(self, seen: Seen) -> tuple[int, Any]:
        method, path, call = seen.method, seen.path, seen.call
        if method == "GET":
            if call == "O1":
                return 200, {"schema": "poisson.api.health/1", "ok": True, "started_at": utc(self.started_at)}
            if call == "O26" and ("GET", path) in self.one:
                self._advance(self.one[("GET", path)][1])
            if path in self.lists:
                return self._page_of(seen, self.lists[path])
            if call in ("O36", "O37"):
                return self._where(seen)
            if call == "O40":
                if seen.headers.get("x-poisson-content") != "yes":
                    self.problems.append(f"GET {seen.target}: O40 without X-Poisson-Content: yes")
                    return error(403, "not_allowed", "content_header", "Reading text needs X-Poisson-Content: yes.")
                return self.one.get(("GET", path), NOT_FOUND)
            if call == "O7" and ("GET", path) not in self.one:
                return NOT_FOUND
            return self.one.get(("GET", path), NOT_FOUND)
        if call == "O41":
            body = seen.body or {}
            for e in self.posts:
                if e["path"] == path and e["body"] == {"record": body.get("record"), "part": body.get("part")}:
                    return e["status"], e["json"]
            return NOT_FOUND
        if call == "O19":
            return self._downstream(seen)
        if call == "O20":
            return self._plan(seen, None)
        m = re.match(r"^/plans/([^/]+)/(revise|start)$", path)
        if m:
            held = self.one.get(("GET", "/plans/" + m.group(1)))
            if held is None or held[0] != 200:
                return NOT_FOUND
            return self._plan(seen, held[1]) if m.group(2) == "revise" else self._start(seen, held[1])
        m = re.match(r"^/jobs/([^/]+)/stop$", path)
        if m:
            held = self.one.get(("GET", "/jobs/" + m.group(1)))
            if held is None or held[0] != 200:
                return NOT_FOUND
            job = held[1]
            if job["status"] not in ("running", "queued"):
                return error(409, "refused", "ended", "This job has already ended.")
            job.update(status="stopped", stop_reason="person", ended_at=utc(self.now))
            return 200, job
        m = re.match(r"^/systems/([^/]+)/setup/changes/([^/]+)/(accept|skip)$", path)
        if m:
            return self._setup_change(*m.groups())
        if call == "O45":
            return error(403, "not_allowed", "client", "The dashboard cannot ask for a session code.")
        return error(403, "not_allowed", "client", "The dashboard does not make this call.")

    # ---- lists

    def _page_of(self, seen: Seen, held: dict) -> tuple[int, Any]:
        items = list(held["items"])
        for name in ("system", "scenario", "outcome"):
            value = seen.one(name)
            if value is not None:
                items = [i for i in items if i.get(name) == value]
        step = seen.one("step")
        if step is not None:
            items = [i for i in items if i.get("ended_at") == step]
        try:
            limit = int(seen.one("limit") or 50)
            start = int((seen.one("cursor") or "c0")[1:])
        except ValueError:
            return error(400, "bad_request", "cursor", "That cursor was not given by this server.")
        if not 1 <= limit <= 200:
            return error(400, "bad_request", "limit", "limit is 1 to 200.")
        page = {**held, "items": items[start:start + limit], "limit": limit,
                "next_cursor": f"c{start + limit}" if start + limit < len(items) else None}
        return 200, page

    # ---- Trace's documents

    def _where(self, seen: Seen) -> tuple[int, Any]:
        path, scenario = seen.path, seen.one("scenario")
        held = self.where.get((path, scenario))
        if held is None and scenario is not None:
            # A scenario was recorded only where steps were captured. Where they were not, a
            # server answers the same "not captured" whatever the scenario.
            whole = self.where.get((path, None))
            sides = [whole[1]] if whole and "captured" in whole[1] else [whole[1]["before"], whole[1]["after"]] if whole and whole[0] == 200 else []
            if sides and not any(side.get("captured") for side in sides):
                held = whole
        if held is None:
            return NOT_FOUND
        status, body = held[0], copy.deepcopy(held[1])
        asked = seen.query.get("timings_of", [])
        if status != 200 or not asked:
            return status, body
        for value in asked:
            if not re.fullmatch(r"[0-9a-f]{4,64}:\d+", value):
                return error(400, "bad_request", "timings_of", "timings_of is HASH:REPLICATE.")
        if len(asked) > 20:
            return error(400, "bad_request", "timings_of", "At most 20 values of timings_of.")
        for value in asked:
            got = self.timings.get((path, value))
            if got is None:
                return error(503, "unavailable", "tool_failed", "--timings-of names a conversation that is not one of the run's.")
            for place in _timing_places(body):
                _merge_timings(place(body), place(got))
            body["ran"] = body["ran"] + f" --timings-of {value}"
        return 200, body

    # ---- O19

    def _downstream(self, seen: Seen) -> tuple[int, Any]:
        body = dict(seen.body or {})
        brief = bool(body.pop("brief", False))
        for want in ({**body, "brief": True} if brief else body, body):
            for e in self.posts:
                if e["path"] == seen.path and e["body"] == want:
                    answer = copy.deepcopy(e["json"])
                    if brief and e["status"] == 200:
                        for key in ("map", "walk"):
                            answer["downstream"].pop(key, None)
                    return e["status"], answer
        return error(400, "bad_request", "bad_value", "The stand-in holds no downstream answer for that question.")

    # ---- plans and jobs

    def _name(self, word: str) -> str:
        taken = [int(k[1].rsplit("-", 1)[1]) for k in self.one if k[1].startswith(f"/plans/{self.system}-{word}-")]
        return f"{self.system}-{word}-{max(taken, default=0) + 1}"

    def _plan(self, seen: Seen, old: dict | None) -> tuple[int, Any]:
        body = seen.body or {}
        kind = body.get("kind") or (old or {}).get("kind") or "compare"
        template = self.made_plan(kind)
        if template is None:
            return error(400, "bad_request", "unknown_kind", "The stand-in plans a compare or a baseline.")
        plan = copy.deepcopy(old or template)
        word = {"compare": "compare", "baseline": "base", "smoke": "smoke"}[kind]
        if body.get("preview") is True and old is None:
            # A plan previewed: worked out and answered, and nothing of it filed.
            plan.update(id="pln_standin0000000000preview", name=f"{self.system}-{word}-preview", created_at=utc(self.now), kind=kind,
                        made_by="dashboard", expires_at=None, replaced_by=None, job=None, approve_with=None, preview=True)
            return 200, plan
        name = self._name(word)
        self._n += 1
        plan.update(id=f"pln_standin{self._n:015d}", name=name, created_at=utc(self.now), kind=kind, made_by="dashboard",
                    expires_at=utc(self.now + dt.timedelta(hours=24)), replaced_by=None, job=None,
                    approve_with={"command": f"poisson approve {name}", "url": "{origin}" + f"/{self.system}/runs/{name}"})
        for key in ("arm", "from_node", "where"):
            if key in body:
                plan[key] = body[key]
        if "scenarios" in body:
            every = list(self.one[("GET", f"/systems/{self.system}/setup")][1]["parsed"]["scenarios"]["ids"])
            chosen = body["scenarios"]
            plan["scenarios"] = chosen
            plan["covers"] = list(every if chosen is None else chosen)
            # Pairs of a scenario and its reach; the stand-in works out no reach.
            plan["leaves_out"] = [] if chosen is None else [{"scenario": s, "outcome": None} for s in every if s not in chosen]
        if "cap_usd" in body:
            plan["cap_usd"] = body["cap_usd"]
        if old is not None:
            old["replaced_by"] = name
        self.one[("GET", "/plans/" + name)] = (200, plan)
        self.lists[f"/systems/{self.system}/plans"]["items"].insert(0, plan)
        return 201, plan

    def _start(self, seen: Seen, plan: dict) -> tuple[int, Any]:
        if not plan.get("ready"):
            return error(409, "refused", "not_ready", (plan.get("not_ready") or {}).get("sentence") or "This plan is not ready.")
        if plan.get("job"):
            return 202, self.one[("GET", "/jobs/" + plan["job"])][1]
        if plan["expires_at"] <= utc(self.now):
            return error(409, "refused", "expired", "This plan has expired. Plan it again.")
        template = self.lists["/jobs"]["items"][0]
        running = any(j["status"] == "running" for j in self.lists["/jobs"]["items"])
        self._n += 1
        by = (seen.body or {}).get("by")
        job = copy.deepcopy(template)
        job.update(id=f"job_standin{self._n:015d}", name=plan["name"], created_at=utc(self.now), kind=plan["kind"],
                   status="queued" if running else "running", started_at=None if running else utc(self.now), ended_at=None,
                   started={"by": {"id": "local", "name": by}, "client": "dashboard", "trigger": "manual", "plan": plan["name"], "at": utc(self.now)},
                   progress={"episodes_done": 0, "episodes_total": plan["episodes"], "spent_usd": "0.00", "cap_usd": plan["cap_usd"],
                             "failed_not_agent": 0, "eta_s": None},
                   result=None, stop_reason=None, queued_behind=None, where=plan.get("where") or "this_machine")
        plan["job"] = job["name"]
        self.put_job(job)
        return 202, job

    def made_plan(self, kind: str) -> dict | None:
        """A plan of this kind as the server made one through O20 while recording: one that is
        ready where the recording holds one, since that is the plan a page can start. (On the
        contract fixture the comparison of every scenario is not ready, `baseline_differs`: the
        baseline ran four of its eight scenarios; the comparison of three of them is ready.)"""
        made = [e["json"] for e in self.posts if e["status"] == 201 and e["json"].get("kind") == kind]
        return next((p for p in made if p.get("ready")), made[0] if made else None)

    def put_job(self, job: dict, log: Iterable[str] = ()) -> dict:
        """File a job, newest first, with its log."""
        name = job["name"]
        self.one[("GET", "/jobs/" + name)] = (200, job)
        items = self.lists["/jobs"]["items"]
        items[:] = [job] + [j for j in items if j["name"] != name]
        head = {k: v for k, v in self.lists["/jobs"].items() if k != "items"}
        self.lists[f"/jobs/{name}/log"] = {**head, "kind": "log_line", "items": [
            {"n": n, "at": utc(self.now), "line": line} for n, line in enumerate(log, 1)]}
        return job

    def put_plan(self, plan: dict) -> dict:
        """File a plan, newest first."""
        name = plan["name"]
        self.one[("GET", "/plans/" + name)] = (200, plan)
        items = self.lists[f"/systems/{self.system}/plans"]["items"]
        items[:] = [plan] + [p for p in items if p["name"] != name]
        return plan

    def _advance(self, job: dict) -> None:
        if job.get("status") != "running" or not self.advance_per_poll:
            return
        progress = job["progress"]
        progress["episodes_done"] = min(progress["episodes_total"], progress["episodes_done"] + self.advance_per_poll)

    # ---- setup changes

    def _setup_change(self, system: str, change: str, verb: str) -> tuple[int, Any]:
        held = self.lists.get(f"/systems/{system}/setup/changes")
        found = next((c for c in (held or {}).get("items", []) if c["id"] == change or c["name"] == change), None)
        if found is None:
            return NOT_FOUND
        held["items"].remove(found)
        left = len(held["items"])
        setup = self.one[("GET", f"/systems/{system}/setup")][1]
        setup["behind"] = left
        if verb == "accept":
            old, new = _hunk_sides(found["hunk"])
            if old and old in setup["text"]:
                setup["text"] = setup["text"].replace(old, new, 1)
            setup["sha256"] = setup["accepted_sha256"] = hashlib.sha256(setup["text"].encode("utf-8")).hexdigest()
            setup["accepted_at"] = utc(self.now)
        for record in [self.one[("GET", f"/systems/{system}")][1]] + [s for s in self.lists["/systems"]["items"] if s["name"] == system]:
            record["setup_behind"] = left
        return 200, {**found, "status": "accepted" if verb == "accept" else "skipped"}


# ---------------------------------------------------------------- helpers

def read_recording(scene: str) -> tuple[dict, list[dict]]:
    data = json.loads((RECORDED / f"{scene}.json").read_text(encoding="utf-8"))
    return data["about"], data["exchanges"]


def _pattern(path: str) -> re.Pattern:
    """A path under `/api/v1`, or a regular expression for one. Either must match the whole path."""
    return re.compile(path if any(c in path for c in "[(.*+?\\^$") else re.escape(path), re.S) if not isinstance(path, re.Pattern) else path


def _cookie(header: str) -> str | None:
    for part in header.split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE:
            return value
    return None


def _hunk_sides(hunk: Any) -> tuple[str, str]:
    """The lines a setup change takes out and the lines it puts in. The server gives a hunk as
    one unified diff; an older form was `{old, new}`."""
    if isinstance(hunk, dict):
        return hunk.get("old") or "", hunk.get("new") or ""
    old, new = [], []
    for line in str(hunk).splitlines():
        if line.startswith(("---", "+++", "@@")) or line.startswith("\\"):
            continue
        if line.startswith("-"):
            old.append(line[1:])
        elif line.startswith("+"):
            new.append(line[1:])
        else:
            old.append(line[1:] if line.startswith(" ") else line)
            new.append(line[1:] if line.startswith(" ") else line)
    return "\n".join(old), "\n".join(new)


def _fixed_page(words: str) -> bytes:
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Poisson</title></head>"
            f"<body><main data-page=\"no-session\"><p>{words}</p></main></body></html>").encode("utf-8")


def _timing_places(body: dict) -> list[Callable[[dict], dict]]:
    """Where Trace's `timings` sit in an answer: O36's one document, or O37's two and the
    comparison's two sides."""
    if "where" in body:
        return [lambda b: b["where"].setdefault("timings", {})]
    places = [lambda b: b["before"]["where"].setdefault("timings", {}), lambda b: b["after"]["where"].setdefault("timings", {})]
    if isinstance(body.get("compare"), dict):
        places += [lambda b: b["compare"].setdefault("timings", {}).setdefault("a", {}),
                   lambda b: b["compare"].setdefault("timings", {}).setdefault("b", {})]
    return places


def _merge_timings(into: dict, more: dict) -> None:
    if not into:
        into.update(copy.deepcopy(more))
        return
    for key in ("asked", "not_listed", "items"):
        into[key] = list(into.get(key) or []) + [x for x in (more.get(key) or []) if x not in (into.get(key) or [])]
    into["listed"] = len(into.get("items") or [])
