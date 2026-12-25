"""A stand-in for Poisson Cloud, on this machine.

A small HTTP server on loopback that answers the calls contract 1.3 makes at a cloud
address, as the contract writes them: `GET /health`, `GET /contract`, `GET /whoami`, the
published format, signing in and out (C25, C26, C27), the projects (C22.1, C22.3), the four
switches (C20) and the result records (C1, C2). It holds no checkout, so every other call of
the contract answers 404 `not_in_this_version`, and it reads and writes no file.

Two things use it:

- a client's tests, as the address the client signs in at and sends to. The test plays the
  person at the sign-in page (`approve`, `refuse`), scripts what a call answers next
  (`script`), and reads every request that arrived (`requests`);
- this package's own harness, as a backend that serves 1.3's cloud calls, to show that the
  tests of those calls can pass and that each fails on a wrong answer.

    with Cloud() as cloud:
        cloud.approve_next = "member"           # the person says yes at once
        cloud.project("cs-agents", "cs-agents", send=True)
        cloud.script("C1", too_many_tries())    # the next C1 answers 429, the one after as usual
        ... run the client against cloud.address ...
        assert [r.call for r in cloud.requests] == ["O2", "C25", "C26", "C1", "C1"]

Every token and every poll value it gives carries `MARK`, so a test can look for one anywhere
it must not be. It calls nothing, spends nothing and needs no account.

Where the contract leaves an answer open, this server does not settle it: it takes the request
as if nothing had been said and adds a line to `unsaid`.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import re
import secrets
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from . import CONTRACT, calls
from .wire import ID, PROJECT_NAME

#: The text inside every token and every poll value this server gives.
MARK = "standinsecret"
MAX_BYTES = 32 * 1024 * 1024
MAX_IDS = 1000
MAX_PROJECTS = 200
KEY_LIFE = timedelta(hours=24)
CODE_LIFE_S = 300
#: How long a value that gave its tokens is still known, in seconds: polled again in that time, both are ended.
USED_LIFE_S = 300
INTERVAL_S = 5
TOKEN_LIFE = timedelta(days=30)
MACHINE_LIFE = timedelta(days=90)
COOKIE = "poisson_cloud_session"

#: What it serves: these ids, and of C20 the `GET` and the `PUT`.
SERVED = ("O1", "O2", "O3", "O46", "C1", "C2", "C20", "C22.1", "C22.3", "C25", "C26", "C27")
FEATURE_WORDS = ("consent", "results")
TOOL_IDS = ("poisson-prove.diff/1", "poisson-prove.sweep/1", "poisson-prove.runs/1", "poisson-prove.check/1",
            "poisson-trace.where/1", "poisson-trace.compare/1")
#: The calls made with a signed-in member's session and with nothing else.
SESSION_ONLY = ("C20", "C22.1", "C22.3")
#: The calls that need no credential at all.
OPEN_TO_ALL = ("O1", "O2", "O46", "C25", "C26")
QUERY = {"C22.1": ("limit", "cursor"), "C20": ("limit", "cursor")}
KEY = re.compile(r"^[\x20-\x7e]{1,200}$")
SYSTEM_ID = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
RESULT_SCHEMA = "poisson.api.result/1"
STARTERS = ("person", "scheduler", "runner", "action", None)

SENTENCES = {
    "project_unknown": "Not sent: Poisson Cloud has no project for this system yet. An admin adds it in Poisson Cloud, "
                       "using the system id and name the lab prints.",
    "sending_off": "Not sent: sending is off for this project in Poisson Cloud. An admin can turn it on there.",
    "held_differs": "Not sent: Poisson Cloud already holds another copy of this record. The first copy was kept.",
    "record_gone": "Not sent: this copy of the record was deleted in Poisson Cloud and cannot be sent again.",
    "invalid_name": 'Project not created: "{name}" isn\'t a valid project name. Use lowercase letters and numbers joined '
                    "by single hyphens, such as cs-agents.",
    "expired": "That sign-in is over. Start another.",
    "denied": "The sign-in was refused on the page.",
    "replayed": "That sign-in was already used, so both of its tokens were ended.",
    "try_again": "The sign-in could not be finished. Start another.",
    "no_access": "This person is a member of no team here.",
    "team_required": "This person is in more than one team. Name one.",
    "signin_rule": "This team asks for another way of signing in.",
    "proof_needed": "This team asks for a fresh proof of the mailbox first.",
    "address": "The address at the sign-in page is not this member's own.",
    "read_only": "This seat only reads. No terminal is connected for it.",
    "password_not_allowed": "No terminal is connected by a password. Sign in another way.",
}
#: Every reason C26 refuses with.
POLL_REASONS = ("expired", "denied", "replayed", "try_again", "no_access", "team_required", "signin_rule", "proof_needed",
                "address", "read_only", "password_not_allowed")

#: The four switches: what each is per, and the words an admin is shown.
SWITCHES: dict[str, str] = {"send_records": "project", "send_content": "tenant", "pooled_statistics": "tenant", "training": "tenant"}
UNAVAILABLE = ("send_content",)
WORDS = {
    "send_records": ("Take result records of this project.", "Stop taking result records of this project."),
    "pooled_statistics": ("Count this team's numbers in statistics across teams.", "Stop counting this team's numbers."),
    "training": ("Let records received from now on train Poisson Labs' models.", "Stop letting records train models."),
}
FORMAT, TERMS, BASIS = RESULT_SCHEMA, "2026-12", 1


def _hex(kind: str) -> str:
    """An id of the cloud's own: a kind word and 32 hexadecimal characters."""
    return f"{kind}_{secrets.token_hex(16)}"


def _utc(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- answers, and scripting them


@dataclass
class Answer:
    """One answer: a document, or bytes with their own type. `hang_up` closes the connection with no answer."""

    status: int
    body: Any = None
    headers: dict[str, str] = field(default_factory=dict)
    type: str = "application/json"
    hang_up: bool = False

    def raw(self) -> bytes:
        if self.body is None:
            return b""
        return self.body if isinstance(self.body, bytes) else json.dumps(self.body).encode()


class Refuse(Exception):
    """Raised inside a call to answer with an error."""

    def __init__(self, answer: Answer):
        super().__init__(answer.status)
        self.answer = answer


def error(status: int, word: str, reason: str | None = None, sentence: str | None = None, **more: Any) -> Answer:
    """The contract's error document."""
    said = sentence if sentence is not None else SENTENCES.get(reason or "", "The request was not taken.")
    return Answer(status, {"schema": "poisson.api.error/1", "error": word, "reason": reason, "sentence": said, "next": None, **more})


#: What `script` queues: given the request and a function that makes the usual answer, the answer to give.
Scripted = Callable[["Request", Callable[[], Answer]], Answer]


def refusal(reason: str, sentence: str | None = None, **more: Any) -> Scripted:
    """409 `refused` with this reason, and this sentence where given: one with an escape in it, for instance."""
    return lambda request, usual: error(409, "refused", reason, sentence, **more)


def says(status: int, word: str, reason: str | None = None, sentence: str | None = None, **more: Any) -> Scripted:
    """Any error document."""
    return lambda request, usual: error(status, word, reason, sentence, **more)


def too_many_tries() -> Scripted:
    return says(429, "too_many_tries", sentence="Too many tries from this address. Wait and try again.")


def redirect(location: str, status: int = 302) -> Scripted:
    return lambda request, usual: Answer(status, None, {"Location": location})


def broken(status: int = 500) -> Scripted:
    """A server that failed: no document of the contract, a page of its own."""
    return lambda request, usual: Answer(status, b"<html><body>Something went wrong.</body></html>", type="text/html")


def hang_up() -> Scripted:
    """The connection closes with no answer. The call is not carried out."""
    return lambda request, usual: Answer(0, hang_up=True)


def before_the_body(status: int, word: str, reason: str | None = None, sentence: str | None = None, *, hang_up: bool = False) -> Scripted:
    """An answer given at a request's headers, its body unread, and the connection closed: how a large record is
    refused, by the server or by what stands in front of it. The client's write breaks, and the answer is there
    to be read. With `hang_up` there is none. The request is held with an empty `raw`."""
    def answer(request: "Request", usual: Callable[[], Answer]) -> Answer:
        return Answer(0, hang_up=True) if hang_up else error(status, word, reason, sentence)

    answer.unread = True  # type: ignore[attr-defined]
    return answer


def wrong_digest() -> Scripted:
    """C1 is carried out, and its receipt names another digest than that of the bytes sent."""
    def answer(request: "Request", usual: Callable[[], Answer]) -> Answer:
        given = usual()
        if isinstance(given.body, dict) and "sha256" in given.body:
            given = Answer(given.status, {**given.body, "sha256": hashlib.sha256(b"other bytes").hexdigest()}, given.headers)
        return given
    return answer


def changed(**keys: Any) -> Scripted:
    """The usual answer with these keys put in or replaced: a `verification_uri_complete`, a name with an escape."""
    def answer(request: "Request", usual: Callable[[], Answer]) -> Answer:
        given = usual()
        return Answer(given.status, {**given.body, **keys}, given.headers) if isinstance(given.body, dict) else given
    return answer


# ---------------------------------------------------------------- what it holds


@dataclass
class Tenant:
    id: str
    workspace: str
    team: str
    locked: bool = False


@dataclass
class Member:
    id: str
    name: str
    role: str                                   # admin, member or viewer
    tenant: Tenant | None
    teams: tuple[str, ...] = ()                 # the slugs of every team this person is in
    password: bool = False                      # signs in at the page with a password


@dataclass
class Token:
    text: str
    kind: str                                   # cli, mcp or machine
    tenant: Tenant
    member: Member | None
    scopes: tuple[str, ...]
    words: tuple[str, ...]
    expires: datetime
    pair: str | None = None                     # the sign-in it came from
    project: "Project | None" = None
    ended: bool = False


@dataclass
class Project:
    id: str
    name: str
    tenant: Tenant
    system: str                                 # the customer's own system id
    system_id: str                              # this server's id for it
    by: Member
    created_at: str
    held: dict[str, "Held"] = field(default_factory=dict)
    gone: dict[str, set[str]] = field(default_factory=dict)  # an id, and the digests of the copies deleted under it


@dataclass
class Held:
    id: str
    sha256: str
    received_at: str
    raw: bytes
    install: str | None


@dataclass
class SignIn:
    poll: str
    user_code: str
    team: str | None
    until: datetime
    state: str = "pending"                      # pending, approved, refused, used or ended
    member: Member | None = None
    reason: str | None = None


@dataclass
class Caller:
    """Who a request is from: a token's holder, or a member's session."""

    tenant: Tenant
    member: Member | None
    token: Token | None = None

    @property
    def by(self) -> dict | None:
        return None if self.member is None else {"id": self.member.id, "name": self.member.name}


@dataclass
class Request:
    """One request as it arrived. `call` is the contract's id, or None for a path outside it."""

    method: str
    path: str
    call: str | None
    query: dict[str, str]
    headers: dict[str, str]                     # names in lower case
    raw: bytes
    at: datetime
    status: int | None = None

    @property
    def json(self) -> Any:
        return json.loads(self.raw)

    @property
    def token(self) -> str | None:
        given = self.headers.get("authorization")
        return None if given is None else given.removeprefix("Bearer ")

    @property
    def client(self) -> str | None:
        return self.headers.get("x-poisson-client")


_ROUTES = sorted(((c, re.compile("^" + re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[^/]+)", re.escape(c.path)) + "$")) for c in calls.ALL),
                 key=lambda r: r[0].path.count("{"))


def route(method: str, path: str) -> calls.Call | None:
    return next((c for c, pattern in _ROUTES if c.method == method and pattern.match(path)), None)


class Cloud:
    """One running stand-in. `address` is where a client signs in and sends.

    now     the instant its clock starts at; the real one by default. `advance(seconds)` moves it.
    port    the port to listen on; a free one by default.
    tls     serve `https` with a certificate made for this run, which nothing trusts unless it is
            given `certificate`, the certificate's file.
    names   whom that certificate is for, as OpenSSL writes them (`DNS:cloud.example.test`): this
            machine's own address by default.
    serve   False makes the object without a server: `handle` is then the only way in.
    second_token    give a second token with each sign-in, for the MCP server, as `mcp_token`. A sign-in
            gives one token and `mcp_token` is null, so this is for a client's test that looks for the
            second where it must not be.
    """

    def __init__(self, *, now: datetime | None = None, port: int = 0, tls: bool = False, serve: bool = True,
                 names: Iterable[str] = ("IP:127.0.0.1",), second_token: bool = False):
        self.second_token = second_token
        self._start, self._began, self._advanced = now or datetime.now(timezone.utc), time.monotonic(), 0.0
        self._lock = threading.RLock()
        self.requests: list[Request] = []
        #: What a request asked that the contract does not answer yet, a line each.
        self.unsaid: list[str] = []
        #: Connections that ended before a request was read: on `tls`, a client that did not trust the certificate.
        self.refused_connections = 0
        #: Set to a person's word (`approve`) or a reason (`refuse`) to have every new sign-in answered at once.
        self.approve_next: str | None = None
        self.refuse_next: str | None = None
        self.slow_downs = 0                     # how many of the next waiting polls answer `slow_down`
        self._scripts: dict[str, list[Scripted]] = {}
        self._unhealthy: str | None = None
        self._healthy = True
        self.tenants = {"own": Tenant(_hex("ten"), "Fixture Company", "fixture-team"),
                        "other_tenant": Tenant(_hex("ten"), "Other Company", "other-team")}
        own, other = self.tenants["own"], self.tenants["other_tenant"]
        #: The people a test can name, by a word: at the sign-in page, and for a session.
        self.people = {
            "admin": Member(_hex("mem"), "Sam Tester", "admin", own, (own.team,)),
            "member": Member(_hex("mem"), "Robin Tester", "member", own, (own.team,)),
            "viewer": Member(_hex("mem"), "Read-only seat", "viewer", own, (own.team,)),
            "password": Member(_hex("mem"), "Alex Tester", "member", own, (own.team,), password=True),
            "two_teams": Member(_hex("mem"), "Kim Tester", "member", own, (own.team, other.team)),
            "no_team": Member(_hex("mem"), "Lee Tester", "member", None),
            "other_admin": Member(_hex("mem"), "Jo Tester", "admin", other, (other.team,)),
        }
        self.projects: list[Project] = []
        self.consents: dict[str, list[dict]] = {t.id: [] for t in self.tenants.values()}  # oldest first
        self.signins: dict[str, SignIn] = {}
        self.issued: dict[str, Token] = {}
        self.sessions: dict[str, Member] = {}
        self._keys: dict[tuple[str, str], tuple[bytes, str, datetime]] = {}
        self._tls, self._tls_folder, self._names = tls, None, tuple(names)
        self._server: http.server.ThreadingHTTPServer | None = None
        self._port = port
        self.origin = "http://cloud.invalid"
        if serve:
            self._listen()
            self.origin = f"{'https' if tls else 'http'}://127.0.0.1:{self._port}"
        self.address = f"{self.origin}/api/v1"

    # ---- running

    def __enter__(self) -> "Cloud":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def close(self) -> None:
        self._stop()
        if self._tls_folder is not None:
            shutil.rmtree(self._tls_folder, ignore_errors=True)
            self._tls_folder = None

    def restart(self) -> None:
        """Stop listening and listen again at the same address, with everything held as it was."""
        self._stop()
        self._listen()

    def advance(self, seconds: float) -> None:
        self._advanced += seconds

    def now(self) -> datetime:
        return self._start + timedelta(seconds=time.monotonic() - self._began + self._advanced)

    def stamp(self) -> str:
        return _utc(self.now())

    @property
    def port(self) -> int:
        return self._port

    @property
    def certificate(self) -> Path:
        """The file of the certificate served on `tls`, for a client's test to name as one it trusts."""
        assert self._tls_folder is not None, "this stand-in serves no TLS"
        return self._tls_folder / "own-certificate"

    def _context(self) -> ssl.SSLContext:
        """A certificate made for this run and signed by itself, for 127.0.0.1 or for `names`. Its key is
        in a folder of this run's own, removed at `close`."""
        if self._tls_folder is None:
            self._tls_folder = Path(tempfile.mkdtemp(prefix="stand-in-cloud-"))
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=127.0.0.1",
                            "-addext", f"subjectAltName={','.join(self._names)}", "-keyout", str(self._tls_folder / "own-key"),
                            "-out", str(self._tls_folder / "own-certificate")], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self._tls_folder / "own-certificate", self._tls_folder / "own-key")
        return context

    def _listen(self) -> None:
        cloud = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True          # an answer leaves whole before its connection is closed

            def _any(self) -> None:
                unread = cloud.leaves_unread(self.command, self.path)
                raw = b"" if unread else self.rfile.read(int(self.headers.get("Content-Length") or 0))
                answer = cloud.handle(self.command, self.path, dict(self.headers.items()), raw)
                self.close_connection = self.close_connection or unread
                if answer.hang_up:
                    self.close_connection = True
                    return
                body = answer.raw()
                self.send_response(answer.status)
                self.send_header("Content-Type", answer.type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Poisson-Contract", CONTRACT)
                for name, value in answer.headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = _any

            def log_message(self, *a: Any) -> None:
                pass

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request: Any, client_address: Any) -> None:
                cloud.refused_connections += 1

        self._server = Server(("127.0.0.1", self._port), Handler)
        self._port = self._server.server_address[1]
        if self._tls:
            # The handshake is made by the connection's own thread, at its first read.
            self._server.socket = self._context().wrap_socket(self._server.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def _stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    # ---- what a test does to it

    def script(self, call: str, *answers: Scripted) -> None:
        """What the next requests of this call answer, one each, before it answers as usual again."""
        self._scripts.setdefault(call, []).extend(answers)

    def approve(self, user_code: str, member: str = "member") -> None:
        """The person at the sign-in page says yes. `member` is a word of `people`."""
        signin = self._waiting(user_code)
        signin.state, signin.member = "approved", self.people[member]

    def refuse(self, user_code: str, reason: str = "denied") -> None:
        """The sign-in ends with this reason, one of `POLL_REASONS`."""
        assert reason in POLL_REASONS, reason
        signin = self._waiting(user_code)
        signin.state, signin.reason = "refused", reason

    def _waiting(self, user_code: str) -> SignIn:
        found = [s for s in self.signins.values() if s.user_code == user_code and s.state == "pending"]
        assert found, f"no sign-in is waiting on the code {user_code}"
        return found[0]

    def session(self, role: str = "admin") -> tuple[str, str]:
        """A signed-in member's session cookie, as a `Cookie` header carries it, and that member's id."""
        text = secrets.token_hex(24)
        self.sessions[text] = self.people[role]
        return f"{COOKIE}={text}", self.people[role].id

    def project(self, system_id: str, name: str, send: bool, tenant: str = "own") -> Project:
        """The project of this system, made where there is none, with its switch set, as an admin's session would."""
        who = self.tenants[tenant]
        admin = self.people["admin" if tenant == "own" else "other_admin"]
        project = self.project_of(who, system_id) or self.make_project(who, name, system_id, admin)
        if self.value(who, "send_records", project) is not send:
            self.record_consent(who, admin, "send_records", project, send)
        return project

    def sign_in(self, member: str = "member") -> tuple[str, str | None]:
        """The tokens of a finished sign-in as C26 names them: the terminal's, and the MCP server's or None."""
        cli, mcp = self.issue(self.people[member])
        return cli.text, mcp and mcp.text

    def machine_token(self, project: Project) -> str:
        """A machine's token: `send` alone, for one project, under the word `action`."""
        text = f"pc_mch_{MARK}{secrets.token_hex(16)}"
        self.issued[text] = Token(text, "machine", project.tenant, None, ("send",), ("action",), self.now() + MACHINE_LIFE, project=project)
        return text

    def hold(self, record_id: str, system_id: str, raw: bytes = b"another copy", tenant: str = "own") -> None:
        """Hold these bytes under this id already, in the project of this system."""
        project = self.project_of(self.tenants[tenant], system_id)
        assert project is not None, f"no project for the system {system_id}"
        project.held[record_id] = Held(record_id, hashlib.sha256(raw).hexdigest(), self.stamp(), raw, None)

    def delete_record(self, record_id: str) -> None:
        """Delete a held record, as an admin's session would: its id and its digest are kept, its bytes are not."""
        found = [p for p in self.projects if record_id in p.held]
        assert found, f"{record_id} is not held"
        for project in found:
            project.gone.setdefault(record_id, set()).add(project.held.pop(record_id).sha256)

    def unhealthy(self, part: str | None = "database") -> None:
        """From now on a part this server needs does not answer."""
        self._healthy, self._unhealthy = False, part

    def end_token(self, text: str) -> None:
        """The token is ended elsewhere, as when its member is removed."""
        self.issued[text].ended = True

    def received(self, call: str) -> list[Request]:
        """Every request of this call that arrived."""
        return [r for r in self.requests if r.call == call]

    def records(self, tenant: str = "own") -> dict[str, bytes]:
        """Every record held for this tenant, by its id."""
        return {h.id: h.raw for p in self.projects if p.tenant is self.tenants[tenant] for h in p.held.values()}

    # ---- a request

    def leaves_unread(self, method: str, target: str) -> bool:
        """Whether the next answer to this call is one given before its body is read."""
        path = urllib.parse.urlsplit(target).path
        call = route(method, path.removeprefix("/api/v1")) if path.startswith("/api/v1/") else None
        with self._lock:
            queue = self._scripts.get(call.id) if call else None
            return bool(queue) and getattr(queue[0], "unread", False)

    def handle(self, method: str, target: str, headers: Mapping[str, str], raw: bytes) -> Answer:
        """One request, answered. The order of checks is the contract's."""
        parts = urllib.parse.urlsplit(target)
        path = parts.path.removeprefix("/api/v1")
        call = route(method, path) if parts.path.startswith("/api/v1/") else None
        request = Request(method, path, call.id if call else None, dict(urllib.parse.parse_qsl(parts.query, keep_blank_values=True)),
                          {k.lower(): v for k, v in headers.items()}, raw, self.now())
        with self._lock:
            self.requests.append(request)
            queue = self._scripts.get(request.call or "")
            answer = queue.pop(0)(request, lambda: self.answer(call, request)) if queue else self.answer(call, request)
            request.status = answer.status
            return answer

    def is_served(self, call: calls.Call) -> bool:
        return call.id in SERVED and not (call.id == "C20" and call.method == "POST")

    def answer(self, call: calls.Call | None, request: Request) -> Answer:
        try:
            if call is None or not self.is_served(call):
                raise Refuse(error(404, "not_in_this_version", sentence="This version does not serve that call."))
            if call.id != "O46" and not (request.client and request.headers.get("x-poisson-contract")):
                raise Refuse(error(400, "bad_request", sentence="Every call carries X-Poisson-Client and X-Poisson-Contract."))
            caller = self.who(call, request)
            for name in request.query:
                if name not in QUERY.get(call.id, ()) or call.method != "GET":
                    raise Refuse(error(400, "unknown_field", sentence=f"This version does not know the query field {name}."))
            return getattr(self, "_" + call.id.replace(".", "_"))(request, caller)
        except Refuse as refused:
            return refused.answer

    # ---- who is asking

    def who(self, call: calls.Call, request: Request) -> Caller | None:
        if call.id in OPEN_TO_ALL:
            return None
        if call.id in SESSION_ONLY or (call.id == "O3" and "authorization" not in request.headers):
            return self.session_caller(call, request)
        return self.token_caller(call, request)

    def token_caller(self, call: calls.Call, request: Request) -> Caller:
        if request.token is None:
            raise Refuse(error(401, "no_token", sentence="This call needs a token."))
        token = self.issued.get(request.token)
        if token is None or token.ended or token.expires <= self.now():
            raise Refuse(error(401, "bad_token", sentence="That token is not one of this backend's, or it has ended."))
        if request.client not in token.words:
            raise Refuse(error(403, "not_allowed", sentence="That token is for another client."))
        if call.id in ("C1", "C2") and "send" not in token.scopes:
            raise Refuse(error(403, "not_allowed", sentence="That token may not send."))
        return Caller(token.tenant, token.member, token)

    def session_caller(self, call: calls.Call, request: Request) -> Caller:
        """A session-only call's checks, in the contract's order."""
        no = lambda sentence: Refuse(error(403, "not_allowed", sentence=sentence))  # noqa: E731
        h = request.headers
        if call.id == "O3" and "cookie" not in h:
            raise Refuse(error(401, "no_token", sentence="This call needs a token or a session."))
        if "authorization" in h or "x-poisson-install" in h:
            raise no("This call is made by a signed-in person, and carries no token and no install.")
        if request.method != "GET" and (h.get("origin") != self.origin or h.get("sec-fetch-site", "same-origin") != "same-origin"):
            raise no("This call is made from this address's own pages.")
        cookies = dict(part.strip().split("=", 1) for part in h.get("cookie", "").split(";") if "=" in part)
        if COOKIE not in cookies:
            raise Refuse(error(401, "no_token", sentence="This call needs a signed-in session."))
        member = self.sessions.get(cookies[COOKIE])
        if member is None or member.tenant is None:
            raise Refuse(error(401, "bad_token", sentence="That session is over."))
        if request.client != "dashboard":
            raise no("This call is the web app's.")
        reads_open_to_a_viewer = call.id == "O3" or (call.id == "C22.1" and call.method == "GET")
        if member.role == "viewer" and not reads_open_to_a_viewer:
            raise no("This seat only reads.")
        if call.method != "GET" and member.role != "admin":
            raise no("An admin does this.")
        if call.method != "GET":
            by = self.body(request).get("by")
            if not isinstance(by, str) or not by:
                raise Refuse(error(400, "bad_request", "by", "A change names who made it."))
            if by != member.id:
                raise no("A change is made in one's own name.")
        return Caller(member.tenant, member)

    # ---- reading a body

    def body(self, request: Request) -> dict:
        try:
            body = json.loads(request.raw)
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise Refuse(error(400, "bad_request", sentence="The body is one JSON object."))
        return body

    def only(self, body: Mapping[str, Any], known: Iterable[str]) -> None:
        for name in body:
            if name not in known:
                raise Refuse(error(400, "unknown_field", sentence=f"This version does not know the field {name}."))

    def page(self, request: Request, items: list, default: int = 50) -> tuple[list, int, str | None]:
        """One page of a list, its limit and the next page's cursor."""
        try:
            limit = int(request.query.get("limit", default))
        except ValueError:
            limit = 0
        if not 1 <= limit <= 200:
            raise Refuse(error(400, "bad_request", sentence="`limit` is a whole number from 1 to 200."))
        start = 0
        if "cursor" in request.query:
            try:
                last = base64.urlsafe_b64decode(request.query["cursor"].encode()).decode()
                start = [i["id"] for i in items].index(last) + 1
            except ValueError:
                raise Refuse(error(400, "bad_request", sentence="That cursor is not one this backend gave.")) from None
        page = items[start:start + limit]
        more = start + limit < len(items)
        return page, limit, base64.urlsafe_b64encode(page[-1]["id"].encode()).decode() if more else None

    # ---- the service

    def _O1(self, request: Request, caller: None) -> Answer:
        if not self._healthy:
            return error(503, "unavailable", self._unhealthy, "Poisson Cloud is not answering in full. Try again soon.")
        return Answer(200, {"schema": "poisson.api.health/1", "ok": True, "started_at": _utc(self._start)})

    def _O2(self, request: Request, caller: None) -> Answer:
        listed = [{"id": c.id, "method": c.method, "path": c.path, "kind": c.kind, "served": self.is_served(c),
                   "max_bytes": MAX_BYTES if c.id == "C1" else None} for c in calls.ALL]
        listed += [{"id": i, "method": "POST", "path": "/systems/{system}/plans", "kind": "cloud", "served": False, "max_bytes": None}
                   for i in ("C9", "C22.31")]
        listed += [{"id": "C22.37", "method": "GET", "path": "/results/format", "kind": "cloud", "served": True, "max_bytes": None},
                   {"id": "C22.38", "method": "POST", "path": "/session/code", "kind": "cloud", "served": False, "max_bytes": None}]
        return Answer(200, {"schema": "poisson.api.contract/1", "contract": CONTRACT,
                            "backend": {"name": "stand-in-cloud", "version": "0"}, "calls": listed, "features": sorted(FEATURE_WORDS),
                            "tools": list(TOOL_IDS), "tools_waiting": [], "limits": self.limits})

    #: What `GET /contract` says under `limits`: many tenants, many tokens, and no checkout.
    limits: Mapping[str, Any] = {"tenants": None, "tokens": None, "checkout": False}

    def _O3(self, request: Request, caller: Caller) -> Answer:
        body = {"schema": "poisson.api.whoami/1", "tenant": caller.tenant.id, "workspace": caller.tenant.workspace, "signed_in": True,
                "by": caller.by, "scopes": list(caller.token.scopes) if caller.token else [], "features": sorted(FEATURE_WORDS)}
        if caller.token is None and caller.member is not None:
            body.update(role=caller.member.role, team=caller.tenant.team)
        return Answer(200, body)

    def _O46(self, request: Request, caller: None) -> Answer:
        from .tests.test_group_o_2 import RESULT, _field_names

        names = sorted(_field_names(RESULT))
        note = "A pull request's title never leaves the machine."
        if request.path.endswith(".html"):
            rows = "".join(f"<tr><td><code>{n}</code></td><td>A field of the record.</td></tr>" for n in names)
            text = f"<!doctype html><html><body><h1>The published record</h1><p>{note}</p><table>{rows}</table></body></html>"
            return Answer(200, text.encode(), type="text/html")
        text = f"# The published record\n\n{note}\n\n" + "".join(f"- `{n}`: a field of the record.\n" for n in names)
        return Answer(200, text.encode(), type="text/markdown")

    # ---- signing in and out

    def _C25(self, request: Request, caller: None) -> Answer:
        body = self.body(request) if request.raw else {}
        self.only(body, ("team",))
        team = body.get("team")
        if team is not None and not (isinstance(team, str) and PROJECT_NAME.match(team)):
            raise Refuse(error(400, "bad_request", "team", "A team is named by its slug."))
        letters = "BCDFGHJKLMNPQRSTVWXZ"
        code = "-".join("".join(secrets.choice(letters) for _ in range(4)) for _ in range(2))
        signin = SignIn(f"pc_poll_{MARK}{secrets.token_hex(16)}", code, team, self.now() + timedelta(seconds=CODE_LIFE_S))
        self.signins[signin.poll] = signin
        if self.approve_next is not None:
            self.approve(code, self.approve_next)
        elif self.refuse_next is not None:
            self.refuse(code, self.refuse_next)
        return Answer(200, {"schema": "poisson.api.device/1", "poll": signin.poll, "user_code": code,
                            "verification_uri": f"{self.origin}/device", "expires_in": CODE_LIFE_S, "interval": INTERVAL_S})

    def _C26(self, request: Request, caller: None) -> Answer:
        body = self.body(request)
        self.only(body, ("poll",))
        if not isinstance(body.get("poll"), str):
            raise Refuse(error(400, "bad_request", "poll", "A poll carries the value the sign-in was started with."))
        signin = self.signins.get(body["poll"])
        # A used value is remembered for `USED_LIFE_S` from its use, whatever was left of the code's life.
        if signin is None or signin.state == "ended" or signin.until <= self.now():
            return error(409, "refused", "expired")
        if signin.state == "used":
            return self.replayed(signin)
        if signin.state == "pending":
            waiting: dict[str, Any] = {"schema": "poisson.api.device_token/1", "status": "pending"}
            if self.slow_downs > 0:
                self.slow_downs -= 1
                waiting["slow_down"] = True
            return Answer(200, waiting)
        reason, more = (signin.reason, {}) if signin.state == "refused" else self.not_connected(signin)
        if reason is not None:
            signin.state = "ended"
            if reason == "team_required" and not more:
                more = {"teams": ["fixture-team", "other-team"]}
            return error(409, "refused", reason, **more)
        signin.state = "used"
        signin.until = self.now() + timedelta(seconds=USED_LIFE_S)
        assert signin.member is not None
        cli, mcp = self.issue(signin.member, signin.team, signin.poll)
        return Answer(201, {"schema": "poisson.api.device_token/1", "cli_token": cli.text, "mcp_token": mcp and mcp.text,
                            "expires_at": _utc(cli.expires), "team": cli.tenant.team, "by": {"id": signin.member.id, "name": signin.member.name}})

    def replayed(self, signin: SignIn) -> Answer:
        """A used value polled again: what that sign-in gave is ended."""
        for token in self.issued.values():
            if token.pair == signin.poll:
                token.ended = True
        return error(409, "refused", "replayed")

    def not_connected(self, signin: SignIn) -> tuple[str | None, dict]:
        """Why a person who said yes is given no token, or None."""
        who = signin.member
        assert who is not None
        if not who.teams:
            return "no_access", {}
        if (signin.team is None and len(who.teams) > 1) or (signin.team is not None and signin.team not in who.teams):
            return "team_required", {"teams": sorted(who.teams)}
        if who.role == "viewer":
            return "read_only", {}
        if who.password:
            return "password_not_allowed", {}
        return None, {}

    def issue(self, member: Member, team: str | None = None, pair: str | None = None) -> tuple[Token, Token | None]:
        """The terminal's token of one sign-in, and the MCP server's where this server gives a second."""
        tenant = next((t for t in self.tenants.values() if t.team == (team or member.teams[0])), member.tenant)
        assert tenant is not None
        pair, until = pair or secrets.token_hex(8), self.now() + TOKEN_LIFE
        made = []
        for kind, words in (("cli", ("cli", "chat")), ("mcp", ("mcp",)))[:2 if self.second_token else 1]:
            text = f"pc_{kind}_{MARK}{secrets.token_hex(16)}"
            self.issued[text] = Token(text, kind, tenant, member, ("read", "send"), words, until, pair)
            made.append(self.issued[text])
        return made[0], made[1] if self.second_token else None

    def _C27(self, request: Request, caller: Caller) -> Answer:
        if request.raw:
            self.only(self.body(request), ())
        assert caller.token is not None
        for token in self.ended_with(caller.token):
            token.ended = True
        return Answer(200, {"schema": "poisson.api.logout/1", "ended": True})

    def ended_with(self, token: Token) -> list[Token]:
        """What signing out with this token ends: itself, and with the terminal's a second token of the same sign-in."""
        pair = [t for t in self.issued.values() if t.pair == token.pair and t.pair is not None] if token.kind == "cli" else []
        return [token] + [t for t in pair if t is not token]

    # ---- projects

    def of(self, tenant: Tenant) -> list[Project]:
        return sorted((p for p in self.projects if p.tenant is tenant), key=lambda p: p.name)

    def project_of(self, tenant: Tenant, system_id: Any) -> Project | None:
        return next((p for p in self.projects if p.tenant is tenant and p.system == system_id), None)

    def make_project(self, tenant: Tenant, name: str, system_id: str, by: Member) -> Project:
        project = Project(_hex("prj"), name, tenant, system_id, _hex("sys"), by, self.stamp())
        self.projects.append(project)
        return project

    def project_record(self, project: Project) -> dict:
        return {"id": project.id, "name": project.name, "tenant": project.tenant.id, "install": None,
                "by": {"id": project.by.id, "name": project.by.name}, "created_at": project.created_at,
                "system": {"id": project.system_id, "customer_id": project.system}, "team": project.tenant.team,
                "send_records": self.value(project.tenant, "send_records", project)}

    def _C22_1(self, request: Request, caller: Caller) -> Answer:
        items, limit, cursor = self.page(request, [self.project_record(p) for p in self.of(caller.tenant)])
        return Answer(200, {"schema": "poisson.api.list/1", "tenant": caller.tenant.id, "kind": "project", "items": items, "limit": limit,
                            "next_cursor": cursor, "more_on_cloud": None})

    def key_of(self, request: Request) -> str:
        key = request.headers.get("idempotency-key")
        if key is None or not KEY.match(key):
            raise Refuse(error(400, "bad_request", "idempotency_key", "This call carries an Idempotency-Key of 1 to 200 printable characters."))
        return key

    def _C22_3(self, request: Request, caller: Caller) -> Answer:
        key, body = self.key_of(request), self.body(request)
        first = self._keys.get((caller.tenant.id, key))
        if first is not None and first[2] > self.now():
            if first[0] != request.raw:
                return error(409, "refused", "key_reused", "That key was used with another body.")
            made = next(p for p in self.projects if p.id == first[1])
            return Answer(201, {"schema": "poisson.api.project/1", **self.project_record(made)}, {"Idempotent-Replayed": "true"})
        self.only(body, ("name", "system", "by"))
        name, system = body.get("name"), body.get("system")
        if not (isinstance(name, str) and PROJECT_NAME.match(name) and len(name) <= 80):
            return error(400, "bad_request", "invalid_name", SENTENCES["invalid_name"].format(name=name))
        if not (isinstance(system, str) and SYSTEM_ID.match(system)):
            return error(400, "bad_request", "invalid_system", "Project not created: a system id is 1 to 80 letters, digits, dots, dashes or underscores.")
        mine = self.of(caller.tenant)
        if any(p.name == name or p.system == system for p in mine):
            return error(409, "refused", "project_exists", "Project not created: this team already has one of that name or for that system.")
        if len(mine) >= MAX_PROJECTS:
            return error(409, "refused", "project_limit", "Project not created: this team has 200 projects, the most it can have.")
        assert caller.member is not None
        made = self.make_project(caller.tenant, name, system, caller.member)
        self._keys[(caller.tenant.id, key)] = (request.raw, made.id, self.now() + KEY_LIFE)
        return Answer(201, {"schema": "poisson.api.project/1", **self.project_record(made)})

    # ---- the four switches

    def newest(self, tenant: Tenant, switch: str, project: Project | None) -> dict | None:
        """The newest consent record of a switch, for `send_records` that of one project."""
        return next((r for r in reversed(self.consents[tenant.id]) if r["switch"] == switch
                     and (r["project"] or {}).get("id") == (project.id if project else None)), None)

    def value(self, tenant: Tenant, switch: str, project: Project | None = None) -> bool:
        newest = self.newest(tenant, switch, project)
        return newest is not None and newest["value"]

    def record_consent(self, tenant: Tenant, by: Member, switch: str, project: Project | None, value: bool) -> dict:
        words = WORDS[switch][0 if value else 1]
        record = {"schema": "poisson.api.consent/1", "id": _hex("con"), "switch": switch,
                  "project": None if project is None else {"id": project.id, "name": project.name},
                  "value": value, "old_value": self.value(tenant, switch, project), "at": self.stamp(),
                  "by": {"kind": "member", "id": by.id, "name": by.name}, "format": FORMAT, "terms": TERMS,
                  "text": {"id": self.text_id(switch, value), "sha256": hashlib.sha256(words.encode()).hexdigest(), "text": words}}
        self.consents[tenant.id].append(record)
        return record

    @staticmethod
    def text_id(switch: str, value: bool) -> str:
        return f"{switch}.{'on' if value else 'off'}.1"

    def switch_state(self, tenant: Tenant, switch: str, project: Project | None = None) -> dict:
        newest = self.newest(tenant, switch, project)
        on = newest is not None and newest["value"]
        return {"value": on, "in_effect": on, "changed_at": newest and newest["at"], "record": newest and newest["id"]}

    def consent_state(self, request: Request, tenant: Tenant) -> dict:
        switches = []
        for switch, per in SWITCHES.items():
            entry: dict[str, Any] = {"switch": switch, "per": per, "available": switch not in UNAVAILABLE}
            if entry["available"]:
                for key, value in (("text_on", True), ("text_off", False)):
                    entry[key] = {"id": self.text_id(switch, value), "text": WORDS[switch][0 if value else 1]}
            if per == "project":
                entry["projects"] = [{"project": {"id": p.id, "name": p.name}, **self.switch_state(tenant, switch, p)} for p in self.of(tenant)]
            else:
                entry.update(self.switch_state(tenant, switch))
            switches.append(entry)
        records, limit, cursor = self.page(request, list(reversed(self.consents[tenant.id])))
        return {"schema": "poisson.api.consent_state/1", "locked": tenant.locked, "format": FORMAT, "terms": TERMS, "basis": BASIS,
                "switches": switches, "records": records, "limit": limit, "next_cursor": cursor}

    def _C20(self, request: Request, caller: Caller) -> Answer:
        if request.method == "GET":
            return Answer(200, self.consent_state(request, caller.tenant))
        body = self.body(request)
        self.only(body, ("switch", "project", "value", "by", "text", "basis"))
        switch, value = body.get("switch"), body.get("value")
        if switch not in SWITCHES:
            return error(400, "bad_request", "unknown_switch", "There is no switch of that name.")
        if type(value) is not bool:
            return error(400, "bad_request", "value", "A switch is turned on or off.")
        project = None
        if SWITCHES[switch] == "project":
            if body.get("project") is None:
                return error(400, "bad_request", "project_required", "This switch is a project's: name one.")
            project = next((p for p in self.of(caller.tenant) if body["project"] in (p.id, p.name)), None)
            if project is None:
                return error(404, "not_found", sentence="This team has no project of that name or id.")
        elif body.get("project") is not None:
            return error(400, "bad_request", "project_not_expected", "This switch is the whole team's: name no project.")
        if value:
            refused = self.not_turned_on(caller.tenant, switch, body)
            if refused is not None:
                return refused
        changed, record = self.value(caller.tenant, switch, project) is not value, None
        if changed:
            assert caller.member is not None
            record = self.record_consent(caller.tenant, caller.member, switch, project, value)
        return Answer(200, {**self.consent_state(request, caller.tenant), "changed": changed, "record": record})

    def not_turned_on(self, tenant: Tenant, switch: str, body: Mapping[str, Any]) -> Answer | None:
        """Why a switch cannot be turned on now, or None."""
        if switch in UNAVAILABLE:
            return error(409, "refused", "not_available_yet", "This switch cannot be turned on yet.")
        if body.get("text") is None or body.get("basis") is None:
            return error(400, "bad_request", "text", "Turning a switch on names the words that were shown.")
        if body["text"] != self.text_id(switch, True) or body["basis"] != BASIS:
            return error(409, "refused", "stale_text", "Those words are no longer the ones in force. Load the page again.")
        if tenant.locked and switch in ("pooled_statistics", "training"):
            return error(409, "refused", "training_locked", "This switch is locked for this team.")
        return None

    # ---- result records

    def _C1(self, request: Request, caller: Caller) -> Answer:
        if not ID.match(request.headers.get("x-poisson-install", "")):
            return error(400, "bad_request", "install", "A record is sent with the install that sends it.")
        if len(request.raw) > MAX_BYTES:
            return error(413, "too_large", sentence="A result record is at most 32 MB.")
        record = self.readable(request.raw)
        project = self.taken_for(caller, record)
        digest = hashlib.sha256(request.raw).hexdigest()
        key = request.headers.get("idempotency-key")
        if key != digest:
            self.unsaid.append("C1 with no Idempotency-Key" if key is None else "C1 with a key that is not its body's digest")
        return self.keep(project, record["id"], digest, request)

    def readable(self, raw: bytes) -> dict:
        """Checks 2 and 3: a result record, every field of it one the format names."""
        from .tests.test_group_o_2 import RESULT, _unnamed

        try:
            record = json.loads(raw)
        except ValueError:
            record = None
        if not isinstance(record, dict) or record.get("schema") != RESULT_SCHEMA:
            raise Refuse(error(400, "bad_request", "schema", "That is not a result record of this format."))
        unnamed = _unnamed(record, RESULT)
        if unnamed:
            raise Refuse(error(400, "unknown_field", sentence="The record holds a field the format does not name."))
        runs = record.get("runs") or []
        if not isinstance(record.get("id"), str) or not ID.match(record["id"]) or not isinstance(runs, list) \
                or any(not isinstance(r, dict) or r.get("started_by") not in STARTERS for r in runs):
            raise Refuse(error(400, "bad_request", "record", "That record is not one the format allows."))
        return record

    def taken_for(self, caller: Caller, record: Mapping[str, Any]) -> Project:
        """Check 4: the project this record is taken for, with its switch on."""
        system = record.get("system")
        system_id = system.get("id") if isinstance(system, dict) else None
        if caller.token is not None and caller.token.project is not None and caller.token.project.system != system_id:
            raise Refuse(error(403, "not_allowed", sentence="That token sends for one project alone."))
        project = self.project_of(caller.tenant, system_id)
        if project is None:
            raise Refuse(error(409, "refused", "project_unknown"))
        if not self.value(caller.tenant, "send_records", project):
            raise Refuse(error(409, "refused", "sending_off"))
        return project

    def keep(self, project: Project, record_id: str, digest: str, request: Request) -> Answer:
        """Check 5, and the storing."""
        if digest in project.gone.get(record_id, ()):
            return error(409, "refused", "record_gone")
        held = project.held.get(record_id)
        if held is not None and held.sha256 != digest:
            return error(409, "refused", "held_differs", sha256=held.sha256)
        status = 200 if held is not None else 201
        if held is None:
            held = project.held[record_id] = Held(record_id, digest, self.stamp(), request.raw, request.headers.get("x-poisson-install"))
        return Answer(status, {"schema": "poisson.api.result_receipt/1", "id": held.id, "sha256": held.sha256, "received_at": held.received_at})

    def _C2(self, request: Request, caller: Caller) -> Answer:
        body = self.body(request)
        self.only(body, ("ids",))
        ids = body.get("ids")
        if not isinstance(ids, list) or len(ids) > MAX_IDS or not all(isinstance(i, str) for i in ids):
            return error(400, "bad_request", "ids", "`ids` is a list of at most 1,000 record ids.")
        held = self.seen_by(caller)
        return Answer(200, {"schema": "poisson.api.results_have/1", "have": [i for i in dict.fromkeys(ids) if i in held]})

    def seen_by(self, caller: Caller) -> set[str]:
        """The ids of the records this caller may be told of: its tenant's, and a machine's own project's alone."""
        own = caller.token.project if caller.token is not None else None
        return {i for p in self.of(caller.tenant) if own is None or p is own for i in p.held}
