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
#: Stop only when no job waits or runs, which the server alone can tell. A server that does not
#: know this path answers 404 and stops nothing.
STOP_IF_IDLE_PATH = "/_server/stop-if-idle"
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
        #: The addresses asked for with no session, the newest last, each with when.
        self.asked: list[tuple[str, datetime]] = []
        self._asking = threading.Lock()

    def hosts(self) -> tuple[str, str]:
        return f"127.0.0.1:{self.lab.port}", f"localhost:{self.lab.port}"

    def answer(self, method: str, target: str, headers: Any, raw: bytes) -> Answer:
        try:
            if headers.get("Host") not in self.hosts():
                raise wire.Refuse("bad_request", "host")
            asked = method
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
            return self.page(asked, split.path, split.query, headers)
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
        session cookie. `POST /_server/stop-if-idle` asks the same of a server with no job
        waiting or running; one that has a job answers 409, and goes on."""
        if method != "POST" or path not in (STOP_PATH, STOP_IF_IDLE_PATH):
            raise wire.Refuse("not_in_this_version")
        given = headers.get("Authorization")
        if given is None:
            raise wire.Refuse("no_token")
        word, _, token = given.partition(" ")
        if word != "Bearer" or not hmac.compare_digest(token.strip().encode("utf-8"), self.lab.token.encode("utf-8")):
            raise wire.Refuse("bad_token")
        if headers.get("X-Poisson-Client") != "cli":
            raise wire.Refuse("not_allowed")
        if path == STOP_IF_IDLE_PATH and not self.lab.worker.close_if_idle():
            return _json(409, {"schema": STOP_SCHEMA, "stopped": False, "jobs_stopped": 0})
        stopped = self.lab.worker.close()
        return _json(200, {"schema": STOP_SCHEMA, "stopped": True, "jobs_stopped": stopped})

    def answered(self, status: int, target: str) -> None:
        """An answer has been sent. When it was the stop call's, the server closes now and not
        before: its process ends as soon as it has closed, sent answer or not."""
        if status == 200 and self.on_stop is not None and urllib.parse.urlsplit(target).path in (STOP_PATH, STOP_IF_IDLE_PATH):
            threading.Thread(target=self.on_stop, name="poisson-lab-stop-server", daemon=True).start()

    # ---- the dashboard's addresses

    def remember_page(self, where: str) -> None:
        """A browser with no session asked for this address, which has the form of a page. It is
        told to open from the terminal, and the next one-time link that names no page of its own
        lands on the newest such address that is a page here. Kept in memory only, a few at a
        time, each for ten minutes. It lets nobody in: a session is still made only by a
        one-time code."""
        if 1 < len(where) <= labs.PAGE_LONGEST:
            with self._asking:
                self.asked = [*(one for one in self.asked if one[0] != where), (where, self.lab.clock())][-PAGES_KEPT:]

    def take_page(self) -> str | None:
        """The newest page asked for that is on this machine, once: every address kept is
        forgotten as it is given. This is where the machine is looked at, for a person whose
        one-time link has just been used."""
        with self._asking:
            asked, self.asked = self.asked, []
        now = self.lab.clock()
        return next((where for where, at in reversed(asked)
                     if (now - at).total_seconds() <= labs.PAGE_SECONDS and self.is_a_page(where.partition("?")[0])), None)

    def is_a_page(self, path: str) -> bool:
        """Whether an address of this server is a page a person can open: one of the dashboard's
        own, of a system, by its name or its id, or of a change, a run, a plan or a scenario that
        is on this machine. A look that cannot be made found no page."""
        parts = _page_parts(path)
        if parts is None:
            return False
        if parts in (["systems"], ["cloud"]):
            return True
        try:
            slug, folder = self.lab.system(parts[0])
            if len(parts) < 3:
                return True
            kind, name = parts[1], parts[2]
            if kind == "changes":
                return self.lab.comparison(f"{slug}-compare-{name}" if name.isascii() and name.isdigit() else name)[0] == slug
            if kind == "scenarios":
                return name in self.lab.setup_of(folder).scenarios
            return self.of_a_job(name, slug) or self.lab.run(name, slug)[0] == slug
        except Exception:  # noqa: BLE001 - the link has opened the dashboard by now, whatever is wrong with the page
            return False

    def of_a_job(self, name: str, slug: str) -> bool:
        """Whether a run's name is one a plan or a job of this system gives its run, made or still
        to come: the plan's own name, `-arm-N` for a comparison's `-compare-N`, and the plan's
        name and the side's for a job of two runs."""
        stem, _, last = name.rpartition("-")
        made = [(name, None), *((stem, kind) for kind, sides in labs.TWO_SIDES.items() if last in sides)]
        if stem == f"{slug}-arm":
            made.append((f"{slug}-compare-{last}", "compare"))
        for one, kind in made:
            plan, job = self.lab.plans.get(one), self.lab.jobs.get(one)
            for held in (plan["plan"] if plan is not None else None, job["job"] if job is not None else None):
                if held is not None and held.get("system") == slug and kind in (None, held.get("kind")):
                    return True
        return False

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
        ahead = _made_ahead(headers)
        if ahead and (codes or not has_session) or codes and method == "HEAD":
            # No person has opened this yet, so nothing is used and nothing remembered. A browser
            # that asked ahead drops an answer that is no success, and asks again when the
            # person opens the page.
            return _html(pages.ASKED_AHEAD, 503 if ahead else 200)
        if codes:
            rest = urllib.parse.urlencode([(name, value) for name, value in pairs if name != "code"])
            where = _own_path(path) + ("?" + rest if rest else "")
            if lab.use_code(codes[0]):
                cookie = f"{labs.COOKIE_NAME}={lab.new_cookie()}; Path=/; Max-Age={labs.SESSION_SECONDS}; HttpOnly; SameSite=Strict"
                # A link that names no page of its own (the one `poisson up` prints) lands on the
                # page a browser with no session last asked for, when one did.
                kept = self.take_page() if where == "/" else None
                return _html(b"", 302, {"Location": kept or where, "Set-Cookie": cookie})
            if has_session:
                return _html(b"", 302, {"Location": where})
            return _html(pages.USED_OR_OLD)
        if not has_session:
            # By the address's form alone: nothing on this machine is looked at here, so the
            # answer, and the time it takes, are the same whatever the address names.
            if method == "GET" and _a_person_asked(headers) and _page_parts(path) is not None:
                rest = urllib.parse.urlencode(pairs)
                self.remember_page(_own_path(path) + ("?" + rest if rest else ""))
            return _html(pages.OPENS_FROM_TERMINAL)
        systems = lab.folders()
        if path == "/":
            return _html(b"", 302, {"Location": f"/{urllib.parse.quote(next(iter(systems)))}/changes" if len(systems) == 1 else "/systems"})
        parts = [urllib.parse.unquote(part) for part in path.strip("/").split("/")]
        if len(parts) == 1 and parts[0] in systems:
            return _html(b"", 302, {"Location": f"/{urllib.parse.quote(parts[0])}/changes"})
        return _html(_document(), 200, {"Content-Security-Policy": CSP})


def _a_person_asked(headers: Any) -> bool:
    """Whether a request may be a page a person opened, from the address bar, another program or
    this server's own pages. Most browsers say what a request is for and where it came from;
    they are taken at their word. A page another web site asks for is not the person's."""
    return ((headers.get("Sec-Fetch-Dest") or "document") == "document"
            and (headers.get("Sec-Fetch-Site") or "none") in ("none", "same-origin"))


def _made_ahead(headers: Any) -> bool:
    """Whether a browser marks a request as made ahead of time, before the person opens the page."""
    said = " ".join(headers.get(name) or "" for name in ("Sec-Purpose", "Purpose", "X-Purpose", "X-Moz")).lower()
    return any(word in said for word in ("prefetch", "prerender", "preview"))


#: How many addresses asked for with no session are kept: an address that names nothing here is
#: passed over for the one asked for before it.
PAGES_KEPT = 8
#: The dashboard's pages under a system: those with no name after them, and those with one.
SYSTEM_PAGES = ("changes", "runs", "scenarios", "map", "setup")
NAMED_PAGES = ("changes", "runs", "baselines", "scenarios")


def _page_parts(path: str) -> list[str] | None:
    """An address's parts when it has the form of one of the dashboard's pages, else `None`. It
    is the form alone: nothing on this machine is looked at. An icon, a file and a data call
    have another form."""
    parts = [urllib.parse.unquote(part) for part in path.strip("/").split("/")]
    if parts in (["systems"], ["cloud"]):
        return parts
    system, rest = parts[0], parts[1:]
    if system in ("systems", "cloud", "api") or not (wire.SLUG.fullmatch(system) or system.startswith("sys_") and wire.ID.fullmatch(system)):
        return None
    if (not rest or len(rest) == 1 and rest[0] in SYSTEM_PAGES or len(rest) == 2 and rest[0] in NAMED_PAGES and rest[1]
            or len(rest) == 4 and rest[0] == "runs" and rest[1] and rest[2] == "conversations" and rest[3]):
        return parts
    return None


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
        try:
            self._send(status, headers, body)
        finally:
            app.answered(status, self.path)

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
