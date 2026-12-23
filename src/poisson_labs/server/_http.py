"""Serving: the loopback socket, and what is checked on every request, in order.

    1. `Host`: the server's own loopback address and port, or 400 before anything else is read.
    2. The path: one that begins with two slashes or a slash and a backslash is 400, since a
       browser reads such a path in a `Location` as another site's address. A path that is no
       call answers `not_in_this_version`, a live cloud call 402.
    3. The two headers every call carries: without `X-Poisson-Client` or `X-Poisson-Contract`
       the request cannot be read, and answers 400. A call that carries the dashboard's session
       cookie and no client word is the dashboard's. Both forms of `GET /results/format`, the
       published result format, need neither: a browser's address bar sends none.
    4. The token, or the dashboard's session cookie in its place.
    5. The client word and what it may do.
    6. The headers a `POST` that makes something needs.
    7. Only then the query and the body.

Every redirect is to a path of this server, written by `_own_path`. The standard library
serves HTTP. Serving opens no connection to anywhere; of the calls it hands a request to, the
wording call may ask the wording model, and a started job's gateway sends the system's calls
to the hosts its setup file names.
"""

from __future__ import annotations

import email.utils
import hmac
import http.server
import threading
import urllib.parse
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import _calls as calls
from . import _contract as contract
from . import _lab as labs
from . import _pages as pages
from . import _wire as wire

API = "/api/v1"
FILES = "/_dashboard"
STOP_PATH = "/_server/stop"
STOP_SCHEMA = "poisson.lab.stop/1"
MAX_BODY = 8 * 1024 * 1024
CHANGING = ("POST", "PUT", "PATCH", "DELETE")

Answer = tuple[int, dict[str, str], bytes]


def _json(status: int, document: dict[str, Any], more: dict[str, str] | None = None) -> Answer:
    headers = {"Content-Type": "application/json", "X-Poisson-Contract": wire.CONTRACT, "Cache-Control": "no-store"}
    headers.update(more or {})
    return status, headers, wire.dumps(document).encode("utf-8")


def _refused(refused: wire.Refuse) -> Answer:
    return _json(refused.status, refused.document())


def _html(body: bytes, status: int = 200, more: dict[str, str] | None = None) -> Answer:
    headers = {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
               "X-Content-Type-Options": "nosniff"}
    headers.update(more or {})
    return status, headers, body


#: The dashboard's own files: `index.html` is the one document every route answers; every other
#: file of the folder is served under `/_dashboard/` at its own path.
DASHBOARD = Path(__file__).resolve().parent.parent / "dashboard"

#: The policy every dashboard file is served with: its own origin only, no inline script or
#: style, no form and no frame.
CSP = "default-src 'self'; form-action 'none'; frame-ancestors 'none'"

#: The types of the files the dashboard is made of. A file of another suffix is not served.
FILE_TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".woff2": "font/woff2",
              ".txt": "text/plain; charset=utf-8", ".svg": "image/svg+xml"}


def _dashboard_file(rest: str) -> Path | None:
    """The file of the dashboard's folder a path under `/_dashboard/` names, or `None`. Never the
    document, a folder, a hidden file, or anything outside the folder however it is written."""
    name = urllib.parse.unquote(rest)
    if not name or name.endswith("/") or "\\" in name or "\x00" in name:
        return None
    parts = name.split("/")
    if any(part in ("", ".", "..") or part.startswith(".") for part in parts):
        return None
    root = DASHBOARD.resolve()
    file = (root / Path(*parts)).resolve()
    if root not in file.parents or not file.is_file() or file.name == "index.html" or file.suffix not in FILE_TYPES:
        return None
    return file


def _document() -> bytes:
    """The dashboard's one document, read as it stands, or the plain page if it is missing."""
    try:
        return (DASHBOARD / "index.html").read_bytes()
    except OSError:
        return pages.DOCUMENT


#: What a path may hold in a `Location` as written. Every other character goes in its percent
#: form: a backslash, a control character, a byte above ASCII.
_PATH_SAFE = "/%-._~!$&'()*+,;=:@"


def _leaves(path: str) -> bool:
    """Whether a browser would read this path, in a `Location`, as the address of another site:
    `//host` and `/\\host` both name a host."""
    return path[:1] in ("/", "\\") and path[1:2] in ("/", "\\")


def _own_path(path: str) -> str:
    """A path of this server as a `Location` carries it: exactly one leading slash, so it is read
    on this origin whatever the request wrote, and nothing but a path's own characters, so no
    header holds a character a request wrote raw."""
    rest = path.lstrip("/\\")
    try:
        return "/" + urllib.parse.quote(rest, safe=_PATH_SAFE, encoding="latin-1")
    except UnicodeEncodeError:
        return "/" + urllib.parse.quote(rest, safe=_PATH_SAFE)


def _cookie(headers: Any) -> str | None:
    """The session cookie's value as sent, or `None` when the request carries none by that name."""
    for part in (headers.get("Cookie") or "").split(";"):
        name, equals, value = part.strip().partition("=")
        if equals and name == labs.COOKIE_NAME:
            return value
    return None


class App:
    """One lab, answering requests."""

    def __init__(self, lab: labs.Lab) -> None:
        self.lab = lab
        self.on_stop: Callable[[], None] | None = None

    def hosts(self) -> tuple[str, str]:
        return f"127.0.0.1:{self.lab.port}", f"localhost:{self.lab.port}"

    def answer(self, method: str, target: str, headers: Any, raw: bytes) -> Answer:
        try:
            if headers.get("Host") not in self.hosts():
                raise wire.Refuse("bad_request", "host")
            method = "GET" if method == "HEAD" else method     # the same answer, sent without its body
            # The target as the request wrote it, and its path once an address in front of it
            # is taken off: neither may name another host. This is checked here, whatever the
            # HTTP layer under this one does with leading slashes.
            if _leaves(target):
                raise wire.Refuse("bad_request")
            split = urllib.parse.urlsplit(target)
            if _leaves(split.path):
                raise wire.Refuse("bad_request")
            query = urllib.parse.parse_qs(split.query, keep_blank_values=True)
            if split.path == API or split.path.startswith(API + "/"):
                return self.api(method, split.path[len(API):], query, headers, raw)
            if split.path.startswith("/_server"):
                return self.stop(method, split.path, headers)
            return self.page(method, split.path, split.query, headers)
        except wire.Refuse as refused:
            return _refused(refused)
        except wire.CloudFeature as paid:
            return _json(402, wire.cloud_feature(paid.feature))
        except OSError:
            return _refused(wire.Refuse("unavailable", "write_failed"))
        except Exception:  # noqa: BLE001 - one fixed sentence, and nothing of the machine's
            return _refused(wire.Refuse("unavailable"))

    # ---- the API

    def api(self, method: str, rest: str, query: dict[str, list[str]], headers: Any, raw: bytes) -> Answer:
        lab = self.lab
        parts = [urllib.parse.unquote(part) for part in rest.strip("/").split("/")] if rest.strip("/") else []
        found = calls.route(method, parts)
        if found is None:
            feature = contract.live_feature(method, parts)
            if feature is not None:
                raise wire.CloudFeature(feature)
            raise wire.Refuse("not_in_this_version", sentence=calls.not_yet(method, parts))
        id, function, scope, creating, takes, taken = found
        changes = creating or id in calls.changes()

        cookie = _cookie(headers)
        client = headers.get("X-Poisson-Client")
        if id in calls.HEADERLESS:
            # Asked with no client word, it is answered as the command line's.
            client = "cli" if client is None and cookie is None else client
        else:
            if not headers.get("X-Poisson-Contract"):
                raise wire.Refuse("bad_request", "contract")
            if client is None and cookie is None:
                raise wire.Refuse("bad_request", "client")

        session = False
        if scope is not None:
            given = headers.get("Authorization")
            if given is not None:
                word, _, token = given.partition(" ")
                if word != "Bearer" or not hmac.compare_digest(token.strip().encode("utf-8"), lab.token.encode("utf-8")):
                    raise wire.Refuse("bad_token")
            elif cookie is not None:
                if not lab.good_cookie(cookie):
                    raise wire.Refuse("bad_token", "session")
                session = True
            else:
                raise wire.Refuse("no_token")

        word = "dashboard" if client is None else client
        if word not in wire.CLIENT_WORDS:
            raise wire.Refuse("bad_request", "client")
        if session:
            # A session is the dashboard's and no other client's. A call of its that changes
            # anything says so itself, and comes from this server's own pages.
            if word != "dashboard":
                raise wire.Refuse("not_allowed")
            if method in CHANGING and (client != "dashboard" or headers.get("Origin") not in ("http://" + h for h in self.hosts())):
                raise wire.Refuse("not_allowed", "origin")
        if word == "runner" and id not in ("O1", "O2"):
            raise wire.Refuse("not_allowed")
        if scope == "session":
            if word not in ("chat", "cli"):
                raise wire.Refuse("not_allowed")
        elif word == "mcp" and scope is not None and scope not in wire.MCP_SCOPES and id not in wire.MCP_WRITES:
            raise wire.Refuse("not_allowed")
        if id == "O40" and headers.get("X-Poisson-Content") != "yes":
            raise wire.Refuse("not_allowed", "content")

        key = None
        if creating:
            key = headers.get("Idempotency-Key")
            if not key:
                raise wire.Refuse("bad_request", "idempotency_key")
            install = headers.get("X-Poisson-Install")
            if word != "dashboard" and not (install and wire.ID.match(install) and install.startswith("ins_")):
                raise wire.Refuse("bad_request", "install")
        if word == "action" and id == "O24":
            # The pull request check's action starts only a plan the action made. It is refused
            # once the request's own headers are whole (a missing install id is 400 from every
            # client), and before the query and the body are read.
            calls.own_plan_only(lab, taken[0], word)
        if any(name not in takes for name in query):
            raise wire.Refuse("unknown_field")

        request = calls.Request(method, API + rest, parts, query, headers, raw, word, key)
        # One way of writing the call, from the parts it was routed by: a trailing slash, or a
        # character in its percent form, is the same call.
        request.call = API + "".join("/" + urllib.parse.quote(part, safe="") for part in parts)
        more: dict[str, str] = {}
        if not changes:
            # A call that only reads takes no lock, so a slow one never keeps `GET /health`, or
            # a page that polls a job, waiting.
            status, document = function(lab, request, *taken)
        else:
            with lab.lock:
                made = None
                if creating:
                    request.body()
                    made = lab.key_made(key or "")
                if made is not None:
                    # A key is the tenant's across every call. The
                    # same key on another call, or with another body, is `key_reused`; with the
                    # same call and body it answers the record it made, as that stands now. A
                    # key whose call is not known answers no call.
                    if made["digest"] != request.digest or made.get("call") != request.call:
                        raise wire.Refuse("refused", "key_reused")
                    status, document = calls.replay(lab, made)
                    more["Idempotent-Replayed"] = "true"
                else:
                    status, document = function(lab, request, *taken)
                    held = lab.keys.get(key or "")
                    if creating and held is not None:
                        held.setdefault("call", request.call)
        if isinstance(document, calls.Text):
            return status, {"Content-Type": f"{document.type}; charset=utf-8", "X-Poisson-Contract": wire.CONTRACT,
                            "Cache-Control": "no-store"}, document.text.encode("utf-8")
        return _json(status, document, more)

    # ---- the stop route, outside the contract

    def stop(self, method: str, path: str, headers: Any) -> Answer:
        """`POST /_server/stop`: the token, the `cli` client word and nothing else. Never a
        session cookie."""
        if method != "POST" or path != STOP_PATH:
            raise wire.Refuse("not_in_this_version")
        given = headers.get("Authorization")
        if given is None:
            raise wire.Refuse("no_token")
        word, _, token = given.partition(" ")
        if word != "Bearer" or not hmac.compare_digest(token.strip().encode("utf-8"), self.lab.token.encode("utf-8")):
            raise wire.Refuse("bad_token")
        if headers.get("X-Poisson-Client") != "cli":
            raise wire.Refuse("not_allowed")
        stopped = self.lab.worker.close()
        if self.on_stop is not None:
            threading.Thread(target=self.on_stop, name="poisson-lab-stop-server", daemon=True).start()
        return _json(200, {"schema": STOP_SCHEMA, "stopped": True, "jobs_stopped": stopped})

    # ---- the dashboard's addresses

    def is_a_page(self, path: str) -> bool:
        """Whether an address of this server is a page a person can open: one of the dashboard's
        own, of a system, a change, a run, a plan or a scenario that is on this machine. Not an
        icon, a file, a data call, or an address that names nothing here."""
        parts = [urllib.parse.unquote(part) for part in path.strip("/").split("/")]
        if parts in (["systems"], ["cloud"]):
            return True
        slug, rest = parts[0], parts[1:]
        if slug not in self.lab.folders():
            return False
        if not rest or rest in (["changes"], ["runs"], ["scenarios"], ["map"], ["setup"]):
            return True
        try:
            if rest[0] == "changes" and len(rest) == 2:
                name = f"{slug}-compare-{rest[1]}" if rest[1].isascii() and rest[1].isdigit() else rest[1]
                return self.lab.comparison(name)[0] == slug
            if rest[0] == "scenarios" and len(rest) == 2:
                return rest[1] in self.lab.setup_of(self.lab.folders()[slug]).scenarios
            if rest[0] == "runs" and len(rest) == 2 and self.of_system(rest[1], slug):
                return True
            if (rest[0] in ("runs", "baselines") and len(rest) == 2) or (rest[0] == "runs" and len(rest) == 4 and rest[2] == "conversations"):
                return self.lab.run(rest[1])[0] == slug
        except wire.Refuse:
            pass
        return False

    def of_system(self, name: str, slug: str) -> bool:
        """Whether a plan or a job of this system has this name: a run's page is theirs too."""
        plan, job = self.lab.plans.get(name), self.lab.jobs.get(name)
        return (plan is not None and plan["plan"].get("system") == slug) or (job is not None and job["job"].get("system") == slug)

    def page(self, method: str, path: str, query_text: str, headers: Any) -> Answer:
        lab = self.lab
        if method not in ("GET", "HEAD"):
            raise wire.Refuse("not_in_this_version")
        if path == FILES or path.startswith(FILES + "/"):
            # The dashboard's scripts, styles, fonts and their licence: they hold no data, so
            # they are served with or without a session.
            file = _dashboard_file(path[len(FILES) + 1:])
            if file is None:
                raise wire.Refuse("not_found")
            return 200, {"Content-Type": FILE_TYPES[file.suffix], "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                         "Content-Security-Policy": CSP, "Referrer-Policy": "no-referrer"}, file.read_bytes()
        pairs = urllib.parse.parse_qsl(query_text, keep_blank_values=True)
        codes = [value for name, value in pairs if name == "code"]
        has_session = lab.good_cookie(_cookie(headers))
        if codes:
            rest = urllib.parse.urlencode([(name, value) for name, value in pairs if name != "code"])
            where = _own_path(path) + ("?" + rest if rest else "")
            if lab.use_code(codes[0]):
                cookie = f"{labs.COOKIE_NAME}={lab.new_cookie()}; Path=/; Max-Age={labs.SESSION_SECONDS}; HttpOnly; SameSite=Strict"
                # A link that names no page of its own (the one `poisson up` prints) lands on the
                # page a browser with no session last asked for, when one did.
                kept = lab.take_page() if where == "/" else None
                return _html(b"", 302, {"Location": kept or where, "Set-Cookie": cookie})
            if has_session:
                return _html(b"", 302, {"Location": where})
            return _html(pages.USED_OR_OLD)
        if not has_session:
            if method == "GET" and path.strip("/") and _a_person_asked(headers) and self.is_a_page(path):
                rest = urllib.parse.urlencode(pairs)
                lab.remember_page(_own_path(path) + ("?" + rest if rest else ""))
            return _html(pages.OPENS_FROM_TERMINAL)
        systems = lab.folders()
        if path == "/":
            return _html(b"", 302, {"Location": f"/{urllib.parse.quote(next(iter(systems)))}/changes" if len(systems) == 1 else "/systems"})
        parts = [urllib.parse.unquote(part) for part in path.strip("/").split("/")]
        if len(parts) == 1 and parts[0] in systems:
            return _html(b"", 302, {"Location": f"/{urllib.parse.quote(parts[0])}/changes"})
        return _html(_document(), 200, {"Content-Security-Policy": CSP})


def _a_person_asked(headers: Any) -> bool:
    """Whether a request may be a page a person opened. Most browsers say what a request is for,
    and mark one made ahead of time; they are taken at their word."""
    return (headers.get("Sec-Fetch-Dest") or "document") == "document" and "prefetch" not in (headers.get("Sec-Purpose") or "")


class _Handler(http.server.BaseHTTPRequestHandler):
    server_version = "poisson-labs"
    sys_version = ""

    def _serve(self) -> None:
        app: App = self.server.app  # type: ignore[attr-defined]
        raw = b""
        length = self.headers.get("Content-Length")
        if length is not None:
            if not (length.isascii() and length.isdigit()):
                status, headers, body = _refused(wire.Refuse("bad_request"))
                self._send(status, headers, body)
                return
            if int(length) > MAX_BODY:
                status, headers, body = _refused(wire.Refuse("too_large", sentence="The request's body is over this server's limit."))
                self._send(status, headers, body)
                return
            raw = self.rfile.read(int(length))
        status, headers, body = app.answer(self.command, self.path, self.headers, raw)
        self._send(status, headers, body)

    def _head(self, status: int, headers: dict[str, str], length: int) -> None:
        """The status line and the headers, held until `end_headers`. A header that holds a line
        break, or a character a header cannot carry, is a `ValueError` and nothing of it is
        sent."""
        self.send_response(status)
        for name, value in headers.items():
            if any(char in text for text in (name, value) for char in "\r\n\x00"):
                raise ValueError("a header holds a line break")
            self.send_header(name, value)
        self.send_header("Content-Length", str(length))

    def _send(self, status: int, headers: dict[str, str], body: bytes) -> None:
        try:
            try:
                self._head(status, headers, len(body))
            except ValueError:
                # No answer of this server's should reach here. If one does, the request is
                # still answered, with the fixed sentence and none of that answer's headers.
                self._headers_buffer = []
                status, headers, body = _refused(wire.Refuse("unavailable"))
                self._head(status, headers, len(body))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except OSError:
            pass                # the reader went away

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _serve  # noqa: N815

    def date_time_string(self, timestamp: float | None = None) -> str:
        """The `Date` header, from the server's one clock, as every time it stamps is: a client
        that reads the month from it reads the server's month."""
        app = getattr(self.server, "app", None)
        lab = getattr(app, "lab", None)
        if timestamp is None and lab is not None:
            try:
                return email.utils.format_datetime(lab.now().astimezone(UTC), usegmt=True)
            except (TypeError, ValueError, OverflowError):
                pass
        return super().date_time_string(timestamp)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - the server keeps no log of its own
        pass


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def handle_error(self, request: Any, client_address: Any) -> None:
        pass                    # nothing of a request is ever printed


class Running:
    """A server that is serving: its address, and `close()`."""

    def __init__(self, lab: labs.Lab, server: _Server, thread: threading.Thread) -> None:
        self.lab, self._server, self._thread = lab, server, thread
        self.address = f"http://127.0.0.1:{lab.port}{API}"
        self.port = lab.port
        self.stopped = threading.Event()
        self.jobs_stopped = 0
        self._closing = threading.Lock()

    def close(self) -> None:
        """Stop serving, and stop a running job as `poisson down` does: it ends `stopped`, by a
        person, and what finished is kept."""
        with self._closing:
            if self.stopped.is_set():
                return
            self.jobs_stopped = self.lab.worker.close()
            self._server.shutdown()
            self._server.server_close()
            self._thread.join(10)
            self.stopped.set()


def start(home: Path, port: int, clock: Callable[[], datetime]) -> Running:
    """Bind the loopback address, read the home folder, and serve in a thread of this process.
    A port another program holds is an `OSError`, raised before anything is read or written."""
    server = _Server(("127.0.0.1", port), _Handler)
    try:
        lab = labs.Lab(home, server.server_address[1], clock)
        lab.worker = calls.new_worker(lab)
        app = App(lab)
        server.app = app  # type: ignore[attr-defined]
    except BaseException:
        server.server_close()
        raise
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, name="poisson-lab-http", daemon=True)
    running = Running(lab, server, thread)
    app.on_stop = running.close
    thread.start()
    return running
