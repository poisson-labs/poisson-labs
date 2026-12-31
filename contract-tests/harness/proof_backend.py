"""A throwaway backend for the planted checks, and nothing else.

It is not a backend and no product code: it serves the open part of the contract from the
fixture folder well enough for the shared tests that were changed in the contract-tests fix to
pass, and it can be told, by name, to do one thing wrong (a *plant*). `harness/proofs.py` lists,
for each changed test, a plant the test as it stood passed and the test as it stands fails.
It is never part of the installed package.

    PCT_PLANT=o45_200 pytest --pyargs poisson_contract_tests.tests -k test_LT12_ --contract-loader=proof_backend:local

It reads the fixture folder it is handed and nothing of the package's own fixture, so the same
file serves the tests of an older checkout of the package (how a proof runs "the old test").
`proof_full.py` adds the cloud calls, the change runner's and Local Product's.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.server
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping

from poisson_contract_tests import CONTRACT, calls
from poisson_contract_tests.fake import NOT_KNOWN, TOOL_SCHEMAS, FakeBackend, Seen, downstream_words, feature_sentence, make_id
from poisson_contract_tests.fixture import Fixture, parse_utc, utc
from proof_new_calls import NewCalls

OTHER_TOKEN = "proof-token-of-another-tenant"
SCOPES = ["read", "plan", "write", "approve", "content", "send", "runner"]
#: The open calls whose `POST` makes a record.
CREATING = ("O8", "O11", "O20", "O23", "O24", "O42", "O51", "O55", "O58")  # and 1.2's three
#: Query fields each call knows, beside a list's `limit` and `cursor`.
QUERY = {"O5": {"system"}, "O43": {"system"}, "O25": {"system"}, "O36": {"scenario", "timings_of"}, "O37": {"scenario", "timings_of", "max_mde_hr"},
         "O38": {"scenario", "step", "outcome"},
         "O40": {"max_bytes"}, "O44": {"scenario"}, "C21.7": {"project"}, "C22.18": {"paper", "to", "with_conversation"}}
QUERY["O62"] = {"against"}  # 1.2: O62's one query field (proof_new_calls.py serves O47 to O67)
#: Body fields each open call knows.
BODY = {"O8": {"dir", "demo"}, "O10": {"system", "text"}, "O11": set(), "O12": {"text", "by"}, "O14": {"by"}, "O15": {"by"},
        "O17": {"send", "tool_names", "key_env", "by"},
        "O19": {"ask", "node", "change_kind", "files", "since", "base", "head", "repo", "brief"},
        "O20": {"kind", "arm", "from_node", "scenarios", "where", "cap_usd", "made_by_name", "all", "record", "recording",
                "failing_from", "max_mde", "base", "arms", "question", "pin_of", "agent_versions", "against"},
        "O23": {"kind", "arm", "from_node", "scenarios", "where", "cap_usd", "made_by_name"},
        "O24": {"by", "month_cap_usd"}, "O28": {"by"}, "O41": {"record", "part", "ask"}, "O42": {"path", "by"}, "O45": set()}
MONEY = re.compile(r"^[0-9]+(\.[0-9]{1,6})?$")
VERDICT_WORDS = ["safer", "worse", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed"]
#: 1.2: the wording check's ban reads a number in digits or in words (O41).
NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
                "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty",
                "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "dozen", "half", "twice",
                "double", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")
#: 1.2: a `timings_of` value, `HASH:REPLICATE`, and the most a call takes.
TIMING = re.compile(r"^[^:\s]+:[0-9]+$")
TIMINGS_MOST = 20
#: 1.2.13, the server's own lines, word for word: a plan with a tool host's cap line,
#: a plain-http host's problem line, and O24's `setup_changed`.
CAP_LINE = "The cap counts model calls; your agent's own tool hosts are not counted."
PLAIN_HTTP_LINE = "[[hosts]] {name}: plain http goes only to this machine; use https."
SETUP_CHANGED_LINE = "poisson.toml changed after this plan was made, so it is not the plan you approved. Plan again."
#: The hosts that are this machine, to which a `[[hosts]]` row may go over plain http.
THIS_MACHINE = re.compile(r"^(localhost|127(\.[0-9]{1,3}){3}|::1)$")
#: The output limit of one WORD call, for the rough cost of one (O41): as many output tokens.
WORDING_OUTPUT_TOKENS = 400


def written_id(span_id: str) -> str:
    """Trace's rule for a span id as written (O39)."""
    if len(span_id) <= 80 and span_id.isprintable():
        return span_id
    return "sha256:" + hashlib.sha256(span_id.encode("utf-8")).hexdigest()[:16]


def no_items_schema(body: dict) -> dict:
    """A list's items carry no `schema`."""
    return {**body, "items": [{k: v for k, v in i.items() if k != "schema"} if isinstance(i, dict) else i for i in body["items"]]}


def plants() -> set[str]:
    """The wrong behaviours asked for, by name (`PCT_PLANT`, comma-separated)."""
    return {p for p in os.environ.get("PCT_PLANT", "").split(",") if p}


def step_counts_of(rows: list[dict]) -> list[dict]:
    """Per step, how many of these rows reached it and how many ended there, from the rows' own steps."""
    lists = [[step["name"] for step in row["steps"]] for row in rows if row.get("steps")]
    out = []
    for index in range(max((len(steps) for steps in lists), default=0)):
        names = [steps[index] for steps in lists if len(steps) > index]
        out.append({"step": index, "name": sorted(set(names), key=lambda n: (-names.count(n), n))[0], "reached": len(names),
                    "ended_here": sum(1 for steps in lists if len(steps) == index + 1)})
    return out


def planted(name: str) -> bool:
    return name in plants()


def money(value: Decimal) -> str:
    whole, _, frac = format(value.normalize(), "f").partition(".")
    return f"{whole}.{frac.ljust(2, '0')}"


class ProofBackend(NewCalls, FakeBackend):
    """One running throwaway backend. It borrows the fake's read-only answers and adds what the
    fake does not do: state, paging, refusals, jobs that take time, and the files a server writes."""

    kind = "local"

    def _read(self, c: dict) -> dict:
        """The fake's reading of a comparison's document, with the two wrong reasons a backend may give
        planted: Prove's `diff/2` read as `schema`, and an id of no family read as `tool_too_new` (OT37).
        Two more for the sentence `tool_too_new` carries: none, and one that names no pin."""
        out = FakeBackend._read(self, c)
        held = out.get("not_read")
        if held and held.get("reason") == "tool_too_new" and planted("newer_read_as_schema"):
            out = {**out, "not_read": {**held, "reason": "schema"}}
        elif held and held.get("reason") == "schema" and planted("other_read_as_too_new"):
            out = {**out, "not_read": {**held, "reason": "tool_too_new"}}
        elif held and held.get("reason") == "tool_too_new" and planted("too_new_without_sentence"):
            out = {**out, "not_read": {k: v for k, v in held.items() if k != "sentence"}}
        elif held and held.get("reason") == "tool_too_new" and planted("too_new_sentence_names_no_pin"):
            out = {**out, "not_read": {**held, "sentence": "This result was written in a format this version does not read. Upgrade poisson-labs."}}
        return out

    def __init__(self, fixture: Path, work: Path, environ: Mapping[str, str], limits: Mapping[str, int | None]):
        self.work, self.environ = Path(work), dict(environ)
        self.root = self.work / "root"
        shutil.copytree(fixture, self.root, symlinks=True)
        fx = Fixture(self.root)
        # the fake's own state, without starting its server
        self.fx, self.role = fx, "home"
        self.serve, self.send, self.comparisons = set(), False, True
        self.unknown_diff_schema = self.extra_fields = self.unknown_job_kind = self.big_downstream = False
        self.older, self.underscore = set(), "intact"
        self.requests, self.previews, self.results, self.downstream_envelope = [], {}, {}, None
        self._plans, self._lock = 0, threading.RLock()
        self.token, self.tenant = "proof-token-every-scope", "local"
        # this backend's own
        self.limits = dict(limits)
        self.tokens = {"other_tenant": OTHER_TOKEN} if (limits.get("tenants") or 1) > 1 else {}
        self._tenants = {self.token: "local", **({OTHER_TOKEN: "ten_other"} if self.tokens else {})}
        self._began, self._advanced = time.monotonic(), 0.0
        self.plans: dict[str, dict] = {}
        self.jobs: dict[str, dict] = {}
        self.made_runs: dict[str, dict] = {}
        self.made_comparisons: dict[str, dict] = {}
        self.systems: dict[str, dict] = {}
        self.skipped: set[str] = set()
        self.accepted: set[str] = set()
        self.setting = {"send": False, "tool_names": "clear", "key_env": None}
        self.consent: list[dict] = []
        self.codes: dict[str, dict] = {}
        self.sessions: set[str] = set()
        self._fails_after: int | None = None
        self._file_send = self.setup_now().get("cloud", {}).get("send")
        self.keys: dict[str, tuple[bytes, tuple]] = {}
        self.downstream_ids: dict[str, dict] = {}
        self.imported: dict[str, dict] = {}       # 1.2: records read from a result file
        self.imported_runs: dict[str, dict] = {}
        self._commands: list[list[str]] = []
        self._worded: list[dict] = []               # 1.2.13: every call of the wording model (`wording_calls()`)
        self._kept_wording: dict[tuple[str, str], str | None] = {}
        self._plan_setup: dict[str, str] = {}       # 1.2.13: a plan's setup file digest when it was made
        self._outbound: list[str] = []
        self._touched: set[Path] = set()
        self._n = 12
        self.written = {"token": ["service.token"], "install": ["install-id"], "plans": ["state/plans/*.json"],
                        "jobs": ["state/jobs/*.json", "state/jobs/*.log"],
                        "registration": ["repo/.poisson/lab/registration.json", "second/.poisson/lab/registration.json"],
                        "run_layer": ["repo/.poisson/upstream/*"], "pins": ["state/pins/*"],
                        "production": ["state/production/*"], "imports": ["state/imports/*"], "tags": ["state/tags/*.json"]}
        if planted("wide_globs"):
            self.written["jobs"] = ["*"]
        (self.root / "state" / "plans").mkdir(parents=True)
        (self.root / "state" / "jobs").mkdir(parents=True)
        (self.root / "service.token").write_text(hashlib.sha256(self.token.encode()).hexdigest())
        (self.root / "install-id").write_text(fx.install)
        dash = self.root / "dash"
        dash.mkdir()
        link = '<p><a href="https://app.poisson.example/changes">Open Poisson Cloud</a></p>' if planted("dash_links_cloud") else ""
        (dash / "index.html").write_text('<!doctype html><html><head><link rel="stylesheet" href="/dash/app.css">'
                                         f'<script src="/dash/app.js"></script></head><body><h1>Changes</h1>{link}</body></html>')
        font = '@import "https://fonts.example.net/css2?family=Geist";\n' if planted("dash_font_host") else ""
        (dash / "app.css").write_text(font + "body { font-family: system-ui; }\n")
        cloud = {"dash_script_cloud_page": "https://poissonlabs.ai/platform/",
                 "dash_script_cloud_other_path": "https://poissonlabs.ai/platform/login",
                 "dash_script_cloud_http": "http://poissonlabs.ai/platform/"}
        page = next((address for name, address in cloud.items() if planted(name)), None)
        (dash / "app.js").write_text("document.title = 'Changes';\n" + (f'const CLOUD_PAGE = "{page}";\n' if page else ""))
        self._server: http.server.ThreadingHTTPServer | None = None
        self._port = 0
        self._serve()
        self.host = f"127.0.0.1:{self._port}"
        self.address = f"http://{self.host}/api/v1"
        self.pages = [f"http://{self.host}/dash/"]
        self.started()

    def started(self) -> None:
        """For a subclass: what it sets up once the server is up."""

    # ---- the contract's five, and what the loader interface adds

    def restart(self) -> None:
        self._stop()
        self._serve()

    def advance(self, seconds: int) -> None:
        self._advanced += seconds

    def close(self) -> None:
        self._stop()

    def outbound(self) -> list[str]:
        return [] if planted("outbound_unrecorded") else list(self._outbound)

    def reach(self, host: str, port: int) -> None:
        try:
            with socket.create_connection((host, port), timeout=2):
                pass
        except OSError:
            pass
        self._outbound.append(host)

    def files_touched(self) -> list[Path]:
        return sorted({p for p in self.root.rglob("*") if p.is_file()} | self._touched)

    def tool_commands(self) -> list[list[str]]:
        return [list(c) for c in self._commands]

    def wording_calls(self) -> list[dict]:
        """1.2.13: every call this backend made of its wording model since start (OT125)."""
        return [dict(c) for c in self._worded]

    # ---- the clock

    def now(self) -> datetime:
        return self.fx.now + timedelta(seconds=time.monotonic() - self._began + self._advanced)

    def stamp(self) -> str:
        return utc(self.now())

    # ---- serving

    def _serve(self) -> None:
        backend = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _any(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                with backend._lock:
                    status, ctype, body, extra = backend._handle(self.command, self.path, dict(self.headers.items()), raw)
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Poisson-Contract", backend.version())
                for k, v in extra.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PUT = do_DELETE = _any

            def log_message(self, *a: Any) -> None:
                pass

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", self._port), Handler)
        self._server.daemon_threads = True
        self._port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def _stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def version(self) -> str:
        return "1.4" if planted("contract_1_4") else CONTRACT

    def is_served(self, call: calls.Call) -> bool:
        """Every open call of 1.1; of the open calls 1.2 adds, those `new_served()` names."""
        return call.state == "open" and (call.since != "1.2" or call.id in self.new_served())

    def served_ids(self) -> set[str]:
        return {c.id for c in calls.ALL if self.is_served(c)}

    def _handle(self, method: str, target: str, headers: dict, raw: bytes) -> tuple[int, str, bytes, dict]:
        parts = urllib.parse.urlsplit(target)
        lower = {k.lower(): v for k, v in headers.items()}
        if not parts.path.startswith("/api/v1"):
            return self._site(parts, lower)
        path = parts.path.removeprefix("/api/v1")
        query = dict(urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
        call = match = None
        for c, pattern in ROUTES:
            m = pattern.match(path)
            if m and c.method == method:
                call, match = c, m
                break
        seen = Seen(method, path, query, lower, raw, call)
        seen.multi = urllib.parse.parse_qs(parts.query, keep_blank_values=True)
        self.requests.append(seen)
        answer = self._answer(seen, match)
        extra: dict = {}
        if len(answer) == 4:
            status, ctype, body, extra = answer
        else:
            status, ctype, body = answer
        seen.status = status
        if not isinstance(body, bytes):
            if isinstance(body, dict):
                seen.error = body.get("error")
                if call is not None and call.lists and body.get("schema") == "poisson.api.list/1":
                    paged = self._page(seen, body)
                    if isinstance(paged, tuple):
                        status, ctype, body = paged
                    else:
                        body = no_items_schema(paged)
                if planted("shuffle_keys"):
                    body = self._shuffled(body)
            body = json.dumps(body).encode()
        return status, ctype, body, extra

    def _shuffled(self, value: Any) -> Any:
        """Every object's keys in another order, `schema` kept first: an order the contract does not fix.
        A tool's own document is left as it stands."""
        if isinstance(value, dict):
            if str(value.get("schema", "")).startswith(("poisson-", "poisson.system_map", "poisson.downstream", "poisson.walk")):
                return value
            rest = [k for k in value if k != "schema"][::-1]
            return {**({"schema": value["schema"]} if "schema" in value else {}), **{k: self._shuffled(value[k]) for k in rest}}
        if isinstance(value, list):
            return [self._shuffled(v) for v in value]
        return value

    @staticmethod
    def delete_planted(call: calls.Call, what: str) -> bool:
        """A plant of the call that deletes a task set (`set_delete_…`), or of the one that deletes a run (`run_delete_…`)."""
        word = {"C39": "set", "C40": "run"}.get(call.id)
        return word is not None and call.method == "DELETE" and planted(f"{word}_delete_{what}")

    def _error(self, status: int, error: str, sentence: str, reason: str | None = None, next: str | None = None):
        return status, "application/json", {"schema": "poisson.api.error/1", "error": error, "reason": reason,
                                            "sentence": sentence, "next": next}

    def bad(self, sentence: str = "The request cannot be read.", reason: str | None = None):
        return self._error(400, "bad_request", sentence, reason)

    def refused(self, reason: str, sentence: str, next: str | None = None):
        return self._error(409, "refused", sentence, reason, next)

    def _feature(self, feature: str):
        return 402, "application/json", self.feature_doc(feature)

    def feature_doc(self, feature: str) -> dict:
        return {"schema": "poisson.api.cloud_feature/1", "cloud_feature": True, "feature": feature,
                "sentence": feature_sentence(feature), "next": "https://poissonlabs.ai/platform/"}

    def _answer(self, seen: Seen, match: re.Match | None):
        call, h = seen.call, seen.headers
        if call is None:
            return self._error(404, "not_in_this_version", "This backend's version does not serve that path.")
        # 1.2, the order of checks: the path, a call not served among it; the two headers; the token;
        # the client word and the scopes; the body.
        if call.state == "address" and not self.is_served(call) and planted("address_call_402"):
            return self._feature("consent" if call.id == "C20" else "projects")
        if call.id == "C39" and planted("task_sets_answered_at_home"):
            return 200, "application/json", self._list("task_set", [])
        if self.delete_planted(call, "answered_at_home"):
            return 202, "application/json", {"schema": "poisson.api.deletion/1", "state": "asked"}
        if not self.is_served(call) and call.state not in ("live",):
            return self._error(404, "not_in_this_version", "This backend's version does not serve that call.")
        client = h.get("x-poisson-client")
        dashboard = self.dashboard_cookie(h)
        if not client and dashboard:
            client = "dashboard"  # a call with the dashboard's session cookie and no client word is the dashboard's
            seen.headers = h = {**h, "x-poisson-client": "dashboard", "x-poisson-contract": h.get("x-poisson-contract") or CONTRACT}
        headerless = planted("headers_optional") or (planted("health_headers_optional") and not call.token) \
            or call.id == "O46"  # both forms of O46 answer with neither client header
        if not headerless and (not client or not h.get("x-poisson-contract")):
            return self.bad("Every call carries X-Poisson-Client and X-Poisson-Contract.")
        seen.tenant = "local"
        needs_token = call.token and call.id != "C22.39" and not (dashboard and client == "dashboard")
        if needs_token:
            given = h.get("authorization")
            if not given:
                return self._error(401, "no_token", "This call needs a token.")
            if given.removeprefix("Bearer ") not in self._tenants:
                return self._error(401, "bad_token", "That token maps to no tenant.")
            seen.tenant = self._tenants[given.removeprefix("Bearer ")]
        if not self.is_served(call):
            if call.state == "live":
                return self._feature(call.feature)
            return self._error(404, "not_in_this_version", "This backend's version does not serve that call.")
        if client == "runner" and call.state != "runner" and call.id not in ("O1", "O2"):
            return self._error(403, "not_allowed", "The runner reaches nothing outside /runner/.")
        if call.state == "runner" and client != "runner":
            return self._error(403, "not_allowed", "Only the runner makes this call.")
        if client == "mcp" and (call.id in calls.MCP_REFUSED or (call.scope in ("approve", "write") and call.method != "GET")):
            if planted("mcp_writes_setup") and call.id == "O12":
                try:
                    self.setup_file().write_text(json.loads(seen.raw)["text"])
                except (ValueError, KeyError, TypeError, AttributeError):
                    pass
            return self._error(403, "not_allowed", "The MCP server's token holds neither approve nor write.")
        known = ({"limit", "cursor"} if call.lists else set()) | QUERY.get(call.id, set())
        unknown = [k for k in seen.query if k not in known]
        if unknown and not self.ignores_unknown(call):
            return self._error(400, "unknown_field", f"This version does not know the query field {unknown[0]}.")
        try:
            body = seen.json if seen.raw else None
        except ValueError:
            return self.bad()
        if call.id in BODY:
            if body is not None and not isinstance(body, dict):
                return self.bad()
            extra = [k for k in (body or {}) if k not in BODY[call.id]]
            if extra:
                return self._error(400, "unknown_field", f"This version does not know the field {extra[0]}.")
        if call.id in CREATING and client != "dashboard" and not h.get("x-poisson-install"):
            if call.id == "O20" or not planted("install_only_o20"):
                return self.bad("A call that makes a record carries X-Poisson-Install.")
        if call.id in CREATING or call.id == "O45":
            key = h.get("idempotency-key")
            if not key and not planted("key_optional") and not (planted("key_needed_by_o20_alone") and call.id != "O20"):
                return self.bad("A call that makes or starts something carries an Idempotency-Key.")
            if key and key in self.keys:
                first_raw, first = self.keys[key][:2]
                where = self.keys[key][2] if len(self.keys[key]) > 2 else (seen.method, seen.path)
                if first_raw != seen.raw or where != (seen.method, seen.path):
                    return self.refused("key_reused", "That key was used with another call or another body.")
                return self.replay(self.as_it_stands(call, first)[:3], lambda: getattr(self, "_" + call.id)(seen, match.groupdict(), body))
        if seen.tenant != "local" and not planted("tenant_leak"):
            return self.other_tenant(seen, match)
        handler = getattr(self, "_" + call.id.replace(".", "_"), None)
        if handler is None:
            return self._error(404, "not_in_this_version", "This backend's version does not serve that call.")
        answer = handler(seen, match.groupdict(), body)
        if isinstance(answer, bytes):
            answer = (200, call.type, answer)
        elif isinstance(answer, str):
            answer = (200, call.type, answer.encode())
        elif not isinstance(answer, tuple):
            answer = (STATUS.get(call.id, 200), "application/json", answer)
        if (call.id in CREATING or call.id == "O45") and h.get("idempotency-key") and answer[0] < 400:
            self.keys[h["idempotency-key"]] = (seen.raw, answer, (seen.method, seen.path))
        return answer

    def replay(self, answer: tuple, again: Any) -> tuple:
        """A replay's whole answer. `again` makes the call's record once more, which a replay never does."""
        status, ctype, body = answer
        if planted("replay_makes_a_second"):
            again()
        if planted("replay_answers_409"):
            status, ctype, body = self.refused("already_made", "That call was already made.")[:3]
        status = 200 if planted("replay_answers_200") else 203 if planted("replay_answers_another_status") else status
        return status, ctype, body, {} if planted("replay_unmarked") else {"Idempotent-Replayed": "true"}

    def as_it_stands(self, call: calls.Call, first: tuple) -> tuple:
        """A replay answers the record the first call made as it stands now."""
        status, ctype, body = first[:3]
        if not isinstance(body, dict):
            return first
        if body.get("schema") == "poisson.api.job/1" and body.get("name") in self.jobs:
            return status, ctype, self.job_view(self.jobs[body["name"]])
        if body.get("schema") == "poisson.api.plan/1" and body.get("name") in self.plans:
            return status, ctype, self.plans[body["name"]]
        return first

    def dashboard_cookie(self, headers: dict) -> bool:
        """The call carries a session cookie the dashboard was given."""
        cookie = headers.get("cookie") or ""
        return any(part.strip().startswith("poisson_session=") and part.strip().split("=", 1)[1] in self.sessions
                   for part in cookie.split(";"))

    def ignores_unknown(self, call: calls.Call) -> bool:
        return False

    def other_tenant(self, seen: Seen, match: re.Match):
        """A second tenant holds nothing here: its lists are empty and no record is found."""
        call = seen.call
        if call.id == "O3":
            return 200, "application/json", {**self._O3(seen, {}, None), "tenant": seen.tenant}
        if call.lists:
            return 200, "application/json", {**self._list(call.id.lower(), []), "tenant": seen.tenant}
        if call.id in ("O1", "O2", "O4", "O5", "O46"):
            return 200, call.type, self._plain(getattr(self, "_" + call.id)(seen, match.groupdict(), None))
        return self._error(404, "not_found", "No record of that name or id.")

    @staticmethod
    def _plain(answer: Any) -> Any:
        return answer.encode() if isinstance(answer, str) else answer

    # ---- paging: a keyset cursor, so a record made during a walk is never shown twice

    def _page(self, seen: Seen, body: dict):
        items, query = body["items"], seen.query
        try:
            limit = int(query.get("limit", 50))
        except ValueError:
            return self.bad("`limit` is a whole number.")
        if limit < 1 or (limit > 200 and not self.planted_for(seen, "list_takes_201")):
            return self.bad("`limit` is at most 200.")
        start = 0
        if "cursor" in query:
            try:
                index, last = json.loads(base64.urlsafe_b64decode(query["cursor"].encode()))
                assert isinstance(index, int) and 0 <= index <= len(items) + 5
            except Exception:
                if self.planted_for(seen, "list_takes_any_cursor"):
                    index, last = 0, None
                else:
                    return self.bad("That cursor is not one this backend gave.")
            start = index
            ids = [i.get("id") if isinstance(i, dict) else None for i in items]
            if last is not None and last in ids and not planted("offset_cursor"):
                start = ids.index(last) + 1
        size = limit
        if self.planted_for(seen, "list_ignores_limit"):
            size = max(limit, len(items))
        if planted("short_pages") and limit == 2:
            size = 1
        page = items[start:start + size]
        end = start + len(page)
        last = page[-1].get("id") if page and isinstance(page[-1], dict) else None
        cursor = None if end >= len(items) else base64.urlsafe_b64encode(json.dumps([end, last]).encode()).decode()
        return {**body, "items": page, "limit": limit, "next_cursor": cursor}

    def planted_for(self, seen: Seen, name: str) -> bool:
        """A plant that holds for the C22 lists alone (`c22_<name>`), or for every list."""
        return planted(name) or (planted("c22_" + name) and seen.call.id.startswith("C22."))

    # ---- records

    def record(self, seen: Seen | None, prefix: str, doc: str, name: str | None, at: str | None = None,
               by_name: str | None = None, key: str | None = None, **more: Any) -> dict:
        at = at or self.stamp()
        h = seen.headers if seen is not None else {}
        install = h.get("x-poisson-install") if h.get("x-poisson-client") != "dashboard" else None
        if self.kind == "local":
            install = None  # the local server's records carry this machine's own
        return {"schema": f"poisson.api.{doc}/1", "id": make_id(prefix, key) if key else self.next_id(prefix),
                "name": name, "tenant": "local", "install": install or self.fx.install,
                "by": {"id": "local", "name": by_name}, "created_at": at, **more}

    def next_id(self, prefix: str) -> str:
        """An id for a record this backend makes: later ones sort after earlier ones."""
        self._ids = getattr(self, "_ids", 0) + 1
        n, digits = 10 ** 15 + self._ids, ""
        for _ in range(26):
            digits = "0123456789abcdefghjkmnpqrstvwxyz"[n % 32] + digits
            n //= 32
        return f"{prefix}_{digits}"

    def _rec(self, prefix: str, name: str | None, at: str, **more: Any) -> dict:  # the fake's records, with this backend's ids
        return {"schema": f"poisson.api.{more.pop('doc')}/1", "id": make_id(prefix, name or ""), "name": name,
                "tenant": "local", "install": self.fx.install, "by": {"id": "local", "name": None}, "created_at": at, **more}

    @staticmethod
    def newest(items: list[dict]) -> list[dict]:
        return sorted(items, key=lambda i: (i["created_at"], i["id"]), reverse=True)

    def _list(self, kind: str, items: list) -> dict:
        return {"schema": "poisson.api.list/1", "tenant": "local", "kind": kind, "items": items, "limit": 50,
                "next_cursor": None, "more_on_cloud": None}

    def find(self, table: dict[str, dict], ref: str) -> dict | None:
        return table.get(ref) or next((r for r in table.values() if r.get("id") == ref), None)

    def save(self, folder: str, record: dict) -> None:
        (self.root / "state" / folder / f"{record['name']}.json").write_text(json.dumps(record, default=str))

    # ---- the service, systems, setup

    def _O2(self, s, m, b):
        served = self.served_ids()
        limited = {"C1": 32 * 1024 * 1024, "C22.15": 8 * 1024 * 1024}
        listed = [{"id": c.id, "method": c.method, "path": c.path, "kind": c.kind, "served": c.id in served,
                   "max_bytes": limited.get(c.id) if c.id in served else None} for c in calls.ALL]
        listed += [{"id": i, "method": "POST", "path": "/systems/{system}/plans", "kind": "cloud", "served": i in served, "max_bytes": None}
                   for i in ("C9", "C22.31")]
        listed += [{"id": "C22.37", "method": "GET", "path": "/results/format", "kind": "cloud", "served": True, "max_bytes": None},
                   {"id": "C22.38", "method": "POST", "path": "/session/code", "kind": "cloud", "served": True, "max_bytes": None}]
        if planted("address_calls_unlisted"):  # 1.3: the calls it adds are left out, as in 1.2's document
            listed = [c for c in listed if c["id"] not in {f"C{n}" for n in range(25, 42)}]
        if planted("two_runs_beside_unlisted"):  # one call of C40's four
            listed = [c for c in listed if not c["path"].endswith("/beside/{other}")]
        unlisted = {c.key for c in calls.ALL if self.delete_planted(c, "unlisted")}  # a set's `DELETE`, or a run's
        listed = [c for c in listed if (c["id"], c["method"], c["path"]) not in unlisted]
        if planted("task_sets_said_served"):
            for entry in listed:
                entry["served"] = entry["served"] or entry["id"] == "C39"
        if planted("address_calls_said_served"):
            for entry in listed:
                entry["served"] = entry["served"] or entry["id"] == "C25"
        if planted("max_bytes_everywhere"):
            for entry in listed:
                entry["max_bytes"] = entry["max_bytes"] or 1_000_000
        tools = list(TOOL_SCHEMAS)
        # 1.2: the ids served from a pre-release. `no_trace_tools`: Trace's two are not stable yet.
        waiting = [t for t in tools if planted("no_trace_tools") and t.startswith("poisson-trace.")]
        document = {"schema": "poisson.api.contract/1", "contract": self.version(), "backend": {"name": "proof-backend", "version": "0"},
                    "calls": listed, "features": calls.FEATURES, "tools": tools, "tools_waiting": waiting, "limits": self.limits}
        return document

    def _O3(self, s, m, b):
        return {"schema": "poisson.api.whoami/1", "tenant": "local", "workspace": None, "signed_in": False,
                "by": {"id": "local", "name": None}, "scopes": SCOPES, "features": calls.FEATURES}

    def _O1(self, s, m, b):
        if self._home_gone and not planted("health_not_checked"):
            if planted("health_says_not_ok"):
                return {"schema": "poisson.api.health/1", "ok": False, "started_at": utc(self.fx.now)}
            return self._error(503, "unavailable", "The local server cannot read its own folder.")
        return super()._O1(s, m, b)

    def _O5(self, s, m, b):
        """The key each registered system needs; with `system`, for that one, its folder's `.env` read too (1.3)."""
        name, asked, where = self.fx.environ_names["key"], s.query.get("system"), None
        if asked is not None:
            system = next((x for x in self.all_systems() if asked in (x["name"], x["id"])), None)
            if system is None:
                return self._not_found()
            folder = self.systems[system["name"]]["_folder"] if system["name"] in self.systems else self.root / "repo"
            env = folder / ".env"
            if not planted("keys_ignore_system") and env.is_file() and any(l.split("=")[0].strip() == name for l in env.read_text().splitlines()):
                where = "env_file"
        if name in self.environ:
            where = "shell"
        return {"schema": "poisson.api.keys/1", "keys": [{"name": name, "found": where is not None, "where": where}]}

    # ---- what a loader gives since 1.3

    _home_gone = False

    def unhealthy(self) -> None:
        self._home_gone = True

    def session(self, role: str) -> tuple[str, str]:
        """This backend has one person and no roles: the dashboard's session, whatever the role."""
        text = "s" + secrets.token_hex(16)
        self.sessions.add(text)
        return f"poisson_session={text}", "local"

    def system_record(self, name: str = "") -> dict:
        fx = self.fx
        newest = fx.comparisons_newest_first[0]
        base = self._rec("sys", fx.system, utc(fx.now), doc="system", state="measured", problem=None,
                         baseline={"name": fx.baseline["name"]},
                         latest={"name": newest["name"], "verdict": newest["verdict"] if newest["read"] else None},
                         changed_since_baseline=[], changed_parts=[], behind=len(self.pending()), setup_behind=len(self.pending()),
                         branch=self.branch_of(self.root / "repo"))
        if planted("live_age"):
            base["latest"]["age_ms"] = int(time.monotonic() * 1000)
        return base

    def with_project(self, system: dict) -> dict:
        """A system's `project` (O6, since 1.1 final): `null` on the local server, which has no projects."""
        if planted("local_system_lacks_project"):
            return dict(system)
        if planted("local_system_names_project"):
            return {**system, "project": {"id": make_id("prj", system["name"]), "name": system["name"]}}
        return {**system, "project": None}

    def branch_of(self, folder: Path) -> str | None:
        """The git branch of a folder, read at the call; `null` where it is no git checkout (O6)."""
        if not (folder / ".git").exists():
            return None
        done = subprocess.run(["git", "-C", str(folder), "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True)
        return done.stdout.strip() or None if done.returncode == 0 else None

    def served_system(self, record: dict) -> dict:
        """A registered system as it stands: its branch read now, and `folder_missing` once its folder is gone."""
        out = {k: v for k, v in record.items() if not k.startswith("_")}
        folder = record.get("_folder")
        if folder is not None:
            out["branch"] = self.branch_of(folder)
            if not folder.is_dir():
                out.update(state=None, problem="folder_missing")
        return out

    def all_systems(self) -> list[dict]:
        return [self.with_project(s) for s in self.newest([self.system_record()] + [self.served_system(r) for r in self.systems.values()])]

    def _O6(self, s, m, b):
        return self._list("system", self.all_systems())

    def _O7(self, s, m, b):
        found = next((x for x in self.all_systems() if m["system"] in (x["name"], x["id"])), None)
        if found is not None and planted("o7_lacks_project"):
            found = {k: v for k, v in found.items() if k != "project"}
        return found or self._not_found()

    def _O8(self, s, m, b):
        import tomllib

        folder = Path((b or {}).get("dir") or "")
        if not folder.is_dir():
            return self.bad("That is not a folder.")
        if folder.resolve() == (self.root / "repo").resolve():
            return 200, "application/json", self.with_project(self.system_record())  # a folder already registered (O8)
        setup = folder / "poisson.toml"
        if setup.is_file():
            name = tomllib.loads(setup.read_text()).get("system", {}).get("name") or folder.name
        else:  # 1.2: registered under its name made a slug
            name = re.sub(r"[^a-z0-9]+", "-", folder.name.lower()).strip("-")
        known = next((r for r in self.systems.values() if r.get("_folder") == folder), None)
        if known is not None:
            return 200, "application/json", self.with_project(self.served_system(known))
        self.systems[name] = self.record(s, "sys", "system", name, state="set_up", problem=None, baseline=None, latest=None,
                                         changed_since_baseline=[], changed_parts=None,
                                         behind=None, setup_behind=None, branch=None, _folder=folder, _setup=setup.is_file())
        lab = folder / ".poisson" / "lab"
        lab.mkdir(parents=True, exist_ok=True)
        (lab / "registration.json").write_text(json.dumps({"schema": "poisson.lab.registration/1", "here": None, "repos": {},
                                                           "setup_sha256": None, "accepted_at": None, "written_by": "proof-backend"}))
        return 201, "application/json", self.with_project(self.served_system(self.systems[name]))

    def setup_file(self) -> Path:
        return self.root / "repo" / "poisson.toml"

    def registration(self) -> dict:
        return json.loads((self.root / "repo" / ".poisson" / "lab" / "registration.json").read_text())

    def write_registration(self, **changes: Any) -> None:
        path = self.root / "repo" / ".poisson" / "lab" / "registration.json"
        path.write_text(json.dumps({**self.registration(), **changes}, indent=2) + "\n")

    def _O9(self, s, m, b):
        other = self.find(self.systems, m["system"])
        if other is not None and not other.get("_setup"):
            return self._error(404, "not_found", "That system's folder holds no poisson.toml.", "no_setup")
        if m["system"] not in (self.fx.system, self.system_record()["id"]):
            return self._not_found()
        raw = self.setup_file().read_bytes()
        return {"schema": "poisson.api.setup/1", "text": raw.decode(), "sha256": hashlib.sha256(raw).hexdigest(), "parsed": {},
                "problems": [], "accepted_at": self.registration()["accepted_at"], "checked_at": self.stamp(),
                "behind": len(self.pending())}

    def problems(self, text: str) -> list[dict]:
        found = [{"line": n + 1, "key": None, "sentence": "This line opens a table and does not close it."}
                 for n, line in enumerate(text.splitlines()) if line.startswith("[") and "]" not in line]
        if planted("plain_http_taken"):
            return found
        for row in self.host_rows(text):  # 1.2.13: plain http goes only to this machine
            parts = urllib.parse.urlsplit(str(row.get("url", "")))
            if parts.scheme == "http" and not THIS_MACHINE.match(parts.hostname or ""):
                found.append({"line": None, "key": "hosts", "sentence": PLAIN_HTTP_LINE.format(name=row.get("name"))})
        return found

    @staticmethod
    def host_rows(text: str) -> list[dict]:
        import tomllib

        try:
            return [r for r in tomllib.loads(text).get("hosts", []) if isinstance(r, dict)]
        except tomllib.TOMLDecodeError:
            return []

    def hosts(self) -> list[dict]:
        """1.2.13: every host a live run calls, in the setup file's order: the address with no credential and no query;
        `model` for the row of the provider the setup's model client talks to, `tool` for the agent's own."""
        import tomllib

        text = self.setup_file().read_text()
        try:
            client = tomllib.loads(text).get("model", {}).get("client")
        except tomllib.TOMLDecodeError:
            client = None
        out = []
        for row in self.host_rows(text):
            url = str(row.get("url", ""))
            if not planted("hosts_url_as_written"):
                parts = urllib.parse.urlsplit(url)
                where = parts.hostname or ""
                where = f"[{where}]" if ":" in where else where
                url = urllib.parse.urlunsplit((parts.scheme, where + (f":{parts.port}" if parts.port else ""), parts.path, "", ""))
            out.append({"name": row.get("name"), "url": url, "for": "model" if row.get("name") == client else "tool"})
        return out

    def _O10(self, s, m, b):
        if planted("check_writes_new_file"):
            (self.root / "repo" / ".poisson" / "lab" / "last-check.toml").write_text(b.get("text", ""))
        return {"schema": "poisson.api.setup_check/1", "problems": self.problems(b.get("text", ""))}

    def _O11(self, s, m, b):
        return 202, "application/json", self.start_job(s, None, "propose", [])

    def _O12(self, s, m, b):
        text = (b or {}).get("text")
        if not isinstance(text, str) or self.problems(text):
            return self.bad("The setup text cannot be read.")
        self.setup_file().write_text(text)
        self.write_registration(accepted_at=self.stamp(), setup_sha256=hashlib.sha256(text.encode()).hexdigest())
        return self._O9(s, {"system": self.fx.system}, None)

    def pending(self) -> list[dict]:
        """The setup changes waiting, in the `setup_pending` scene: two that alter the graph."""
        if not self.fx.flags.get("pending"):
            return []
        at = utc(self.fx.now)
        out = []
        for n, (file, line, tool) in enumerate((("agent/tools.py", 19, "escalate"), ("agent/app.py", 17, "escalate_call"))):
            name = f"{self.fx.system}-change-{n + 1}"
            if name in self.skipped or name in self.accepted:
                continue
            # A table in the change library's own form, added at the end of the file, so the file the
            # accept writes is still one the library takes (`harness/test_real_setup.py`).
            if not hasattr(self, "_setup_lines"):  # as the file stood at the first look, so a change's hunk never moves
                self._setup_lines = len(self.setup_file().read_text().splitlines())
            at_line = self._setup_lines
            hunk = (f"@@ -{at_line},0 +{at_line + 1},7 @@\n+[depends.{tool.replace('_', '-')}]\n+kind = \"service\"\n"
                    f"+repo = \"{self.fx.registration['here']}\"\n+paths = [\"{file}\"]\n+tools = [\"{tool}\"]\n+version_from = \"git\"\n"
                    f"+cited = [\"{self.fx.registration['here']}:{file}:{line}\"]\n")
            out.append({"id": make_id("chg", name), "name": name, "created_at": at, "alters": "graph", "hunk": hunk,
                        "evidence": [{"file": file, "line": line, "text": f"def {tool}(order):"}]})
        return out

    def _O13(self, s, m, b):
        moved = self.fx.flags.get("moved")
        applied = [{"file": moved["file"], "from": moved["from"], "to": moved["to"]}] if moved else []
        if moved and planted("o13_applies_citation"):
            # The one write a `GET` makes: a citation-only change is applied to the setup file,
            # and the registration's digest follows. The accept time stays.
            old, new = f"{moved['file']}:{moved['from']}", f"{moved['file']}:{moved['to']}"
            text = self.setup_file().read_text()
            if old in text:
                self.setup_file().write_text(text.replace(old, new))
                self.write_registration(setup_sha256=hashlib.sha256(self.setup_file().read_bytes()).hexdigest())
        return {**self._list("setup_change", self.pending()), "applied": applied}

    def change(self, m) -> dict | None:
        return next((c for c in self.pending() if m["change"] in (c["name"], c["id"])), None)

    def _O14(self, s, m, b):
        change = self.change(m)
        if change is None:
            return self._not_found()
        added = [l[1:] for l in change["hunk"].splitlines() if l.startswith("+")]
        if planted("accept_writes_half"):
            added = added[:1]
        text = self.setup_file().read_text()
        self.setup_file().write_text(text + "\n".join(added) + "\n")
        self.accepted.add(change["name"])
        self.write_registration(accepted_at=self.stamp(), setup_sha256=hashlib.sha256(self.setup_file().read_bytes()).hexdigest())
        answer = self.record(s, "chg", "setup_change", change["name"], by_name=(b or {}).get("by"), key=change["name"], status="accepted")
        if planted("o14_stray_file"):
            (self.root / "repo" / "accept-notes.txt").write_text("accepted\n")
        if planted("o14_other_tenant"):
            answer.update(tenant="ten_someone_else", by={"id": "usr_someone", "name": None})
        if planted("o14_other_install"):
            answer["install"] = "ins_0a1b2c3d4e5f6g7h8j9kmnpqrs"
        if planted("o14_connects_poisson"):
            self._outbound.append("api.poisson.example")
        if planted("o14_writes_cloud_address"):
            (self.root / "state" / "cloud.json").write_text('{"cloud": "https://api.poisson.example/api/v1"}')
        if planted("o14_number_money"):
            answer["cost_usd"] = 0.5
        return answer

    def _O15(self, s, m, b):
        change = self.change(m)
        if change is None:
            return self._not_found()
        self.skipped.add(change["name"])
        return self.record(s, "chg", "setup_change", change["name"], by_name=(b or {}).get("by"), key=change["name"], status="skipped")

    def _O16(self, s, m, b):
        self.read_setting()
        return {"schema": "poisson.api.send/1", **self.setting}

    def setup_now(self) -> dict:
        """The setup file as it is now; empty when it cannot be read."""
        import tomllib

        try:
            return tomllib.loads(self.setup_file().read_text())
        except (OSError, tomllib.TOMLDecodeError):
            return {}

    def read_setting(self) -> None:
        """A `[cloud] send` a person has edited since the file was last read is the setting."""
        send = self.setup_now().get("cloud", {}).get("send")
        if send is not None and send != self._file_send:
            self._file_send = send
            self.setting = {**self.setting, "send": send}

    def end_jobs(self) -> None:
        """A job that has ended is written as ended before the setting changes: this backend's one lock."""
        for job in self.jobs.values():
            self.job_view(job)

    def consent_lines(self) -> list[dict]:
        """The send switch's lines: those kept in its file that are the format's, and the ones written since."""
        file = self.root / "repo" / ".poisson" / "lab" / "consent.jsonl"
        held = [json.loads(one) for one in file.read_text(encoding="utf-8").splitlines()] if file.is_file() else []

        def named(line: dict) -> bool:
            texts = [line.get(k) for k in ("schema", "install", "switch", "at", "format", "by")] + list(line.get("system_ids") or [None])
            return set(line) == {"schema", "install", "system_ids", "switch", "value", "at", "format", "by"} \
                and isinstance(line["value"], bool) and isinstance(line["system_ids"], list) \
                and all(isinstance(one, str) and len(one) <= 200 for one in texts)

        return [*self.consent, *(one for one in held if named(one) or planted("consent_lines_whole"))]

    def _O17(self, s, m, b):
        b = b or {}
        copied = self.copy_of(m["system"])
        if copied is not None:
            copied["_setting"] = {"send": b.get("send"), "tool_names": b.get("tool_names", "clear"), "key_env": b.get("key_env")}
            return {"schema": "poisson.api.send/1", **copied["_setting"]}
        self.end_jobs()
        self.read_setting()
        if b.get("send") is not self.setting["send"]:
            self.consent.append({"schema": "poisson.consent/1", "install": self.fx.install, "system_ids": [self.fx.system],
                                 "switch": "send", "value": b.get("send"), "at": self.stamp(),
                                 "format": "poisson.api.result/1", "by": b.get("by")})
        self.setting = {"send": b.get("send"), "tool_names": b.get("tool_names", "clear"), "key_env": b.get("key_env")}
        return self._O16(s, m, b)

    def _O18(self, s, m, b):
        fx = self.fx
        listed = fx.comparisons_newest_first[:10]
        changes = [{"name": c["name"], "verdict": c["verdict"] if c["read"] else None, "how": "touched"} for c in listed]
        doc = fx.plain("upstream/system_map.json")
        parts = {v["node"]: v for v in fx.parts.values()}      # the declared parts, by their node's id
        none = {"files": [], "commits": None}
        if planted("map_declared_parts_only"):
            # The shape before 1.1.4: an entry for each part the setup declares, by its name, and no other node.
            return {"schema": "poisson.api.map/1", "map": doc, "declared": fx.plain("upstream/declared.json"),
                    "nodes": {p: {"changed_since_baseline": False, "ended_here": None,
                                  "changes": [c for c, full in zip(changes, listed) if set(full["files"]) & set(v["files"])],
                                  "commits": v["commits"]} for p, v in fx.parts.items()}}
        if planted("map_no_repo_counted"):
            none = {"files": [], "commits": {"count": 0, "window_days": 30, "last_at": None}}
        repo = self.root / "repo"
        checkout = {"git": (repo / ".git").is_dir(), "shallow": (repo / ".git" / "shallow").exists(), "here": self.registration().get("here")}
        return {"schema": "poisson.api.map/1", "map": doc, "declared": fx.plain("upstream/declared.json"), "checkout": checkout,
                "nodes": {n["id"]: {"changed_since_baseline": False, "ended_here": None,
                                    "changes": [c for c, full in zip(changes, listed)
                                                if set(full["files"]) & set(parts.get(n["id"], none)["files"])],
                                    "commits": parts.get(n["id"], none)["commits"]} for n in doc["nodes"]}}

    def core_changed_at(self) -> str | None:
        done = subprocess.run(["git", "-C", str(self.root / "repo"), "log", "-1", "--format=%ct", "--", "agent/app.py"],
                              capture_output=True, text=True)
        return utc(datetime.fromtimestamp(int(done.stdout.strip()), timezone.utc)) if done.stdout.strip() else None

    def local_form(self, b: dict, registration: dict) -> list[str]:
        """The downstream command as the local server's loader records it (`tests/contract/standins/change_library.py`,
        LOADER.md): the tool's word, `downstream`, the ask's class and fields, then one `name=value` for each input of
        `poisson_graph.downstream.downstream`. A tuple is written as Python writes a list; a mapping as JSON."""
        canned = planted("downstream_canned")
        files = [f for f in b.get("files", []) if not isinstance(f, dict)]
        asks = {"node": ("AskNode", {"change_kind": b.get("change_kind"), "name": b.get("node")}),
                "files": ("AskFiles", {"paths": [f if canned else str(self.root / "repo" / f) for f in files],
                                       "repo_paths": [(f["repo"], f["path"]) for f in b.get("files", []) if isinstance(f, dict)]}),
                "pull_request": ("AskPullRequest", {"base": b.get("base"), "head": b.get("head"), "repo": b.get("repo")}),
                "working_tree": ("AskWorkingTree", {"since": b.get("since")})}
        name, asked = asks.get(b["ask"], (str(b["ask"]), {}))
        word = lambda v: "null" if v is None else str(v)
        folder = self.root / "repo"
        inputs = {"setup": folder / "poisson.toml", "map_file": None, "environment": None,
                  "repos": json.dumps({} if canned else {k: str(v) for k, v in sorted(registration["repos"].items())}),
                  "home": None if canned else registration["here"], "layer": folder / ".poisson" / "upstream",
                  "core_changed_at": None if canned else self.core_changed_at(), "min_runs": 5,
                  "as_of": None if canned else registration["accepted_at"]}
        return (["poisson-graph", "downstream", f"ask={name}"] + [f"ask.{k}={word(v)}" for k, v in sorted(asked.items())]
                + [f"{k}={word(v)}" for k, v in inputs.items()])

    def _O19(self, s, m, b):
        fx, b = self.fx, dict(b or {})
        brief = b.pop("brief", False)
        case = next((c for c in fx.manifest["upstream"]["cases"] if c["request"] == b), None)
        if case is None:
            return self.bad("That question holds a key of another ask, or none this backend can answer.")
        registration = self.registration()
        # poisson-graph's own command line (0.1.0): the ask's words, then the accept time as `--as-of`, which
        # declared repo the checkout is as `--here`, each declared repo's folder, and when a core part last changed.
        canned = planted("downstream_canned")
        command = ["poisson-graph", "downstream", *downstream_words(b, None if canned else self.root / "repo")]
        if not canned:
            command += ["--as-of", str(registration["accepted_at"]), "--here", str(registration["here"])]
            for name, folder in sorted(registration["repos"].items()):
                command += ["--repo", f"{name}={folder}"]
            changed = self.core_changed_at()
            if changed is not None:
                command += ["--core-changed-at", changed]
        if planted("downstream_local_form"):
            command = self.local_form(b, registration)
        self._commands.append(command)
        envelope = json.loads(fx.bytes(case["envelope"]))
        if planted("downstream_as_of_now"):
            envelope["asked"]["as_of"] = self.stamp()
        if brief:
            envelope.pop("map", None)
            envelope.pop("walk", None)
        at = self.stamp()
        id = make_id("dwn", json.dumps(b, sort_keys=True))
        self.downstream_ids[id] = envelope
        return {"schema": "poisson.api.downstream/1", "id": id, "name": None, "tenant": "local", "install": fx.install,
                "by": {"id": "local", "name": None}, "created_at": at, "ran": " ".join(command), "downstream": envelope}

    # ---- plans and jobs

    def next_name(self, kind: str) -> str:
        self._n += 1
        short = {"baseline": "base"}.get(kind, kind)
        return f"{self.fx.system}-{short}-{self._n}"

    def _O20(self, s, m, b):
        b = b or {}
        where, kind = b.get("where", "this_machine"), b.get("kind", "compare")
        if where in ("hosted", "cheapest"):
            if self.kind == "local" or planted("full_hosted_402"):
                return self._feature("hosted_compute")
            return self._error(404, "not_in_this_version", "Hosted compute is reserved in this version.")
        if kind == "onboard" and self.kind == "local":
            return self._error(404, "not_in_this_version", "This backend's version does not serve that call.")
        # The cap as sent, else the setup file's. A cap that is sent is a money string; with none sent and
        # none in the file the plan has no cap, `cap_usd` null, and is not ready (the file is unaccepted).
        cap = self.setup_cap()
        if "cap_usd" in b:
            cap = b["cap_usd"]
            if not isinstance(cap, str) or not MONEY.match(cap):
                return self.bad("`cap_usd` is a money string.")
        arm = b.get("arm")
        if arm is not None and arm.get("kind") not in ("working_tree", "ref", "model", "local", "replay"):
            return self.bad("That kind of arm is not known.", "unknown_arm")
        arm = {"kind": "working_tree", "ref": None, "model": None, **(arm or {})}
        made_by_name = b.get("made_by_name")
        if made_by_name is not None and (not isinstance(made_by_name, str) or not 1 <= len(made_by_name) <= 100):
            return self.bad("`made_by_name` is 1 to 100 characters.")
        unknown = [x for x in (b.get("scenarios") or []) if x not in self.fx.scenarios]
        # One answer for every kind (1.2.7). Until then an experiment's plan was made, and not ready.
        if unknown and (kind == "compare" or (kind == "experiment" and not planted("ot119_two_answers"))):
            return self.bad(f"The setup declares no scenario {unknown[0]}.", "unknown_scenario")
        scenarios = b.get("scenarios") or self.fx.scenarios[:4]
        episodes = 3 * len(scenarios)
        name = self.next_name(kind)
        sweep = json.loads(self.fx.bytes("prove/sweep.json"))
        if planted("prove_store_in_root"):
            self.prove_writes("sweep")
        key_found = self.fx.environ_names["key"] in self.environ
        setup_state = self.setup_state()
        not_ready = None
        if setup_state is not None:
            not_ready = {"reason": setup_state, "sentence": "This setup file is not one a person accepted as it stands."
                         if setup_state == "setup_unaccepted" else "This setup file has problems.",
                         "next": f"poisson approve {name}" if setup_state == "setup_unaccepted" else None}
        elif cap is None:
            not_ready = {"reason": "setup_unaccepted", "sentence": "This setup file is not one a person accepted as it stands.",
                         "next": f"poisson approve {name}"}
        elif unknown:
            not_ready = {"reason": "unknown_scenario", "sentence": f"The setup declares no scenario {unknown[0]}.", "next": None}
        elif b.get("scenarios") and self.fx.flags.get("scenario_filter", True) is False and planted("ot99_plan_no_scenario_filter"):
            # Until 1.2.1 (OT99's first half as it stood): a Prove with no scenario filter made a plan naming
            # scenarios not ready. Since F11.49 the job's own run spec scopes them, so the plan is
            # ready and its job runs exactly those scenarios (1.2.2: this backend answers the restated test).
            not_ready = {"reason": "no_scenario_filter", "sentence": "Prove cannot run chosen scenarios yet.", "next": None}
        elif not key_found:
            not_ready = {"reason": "key_missing", "sentence": f"{self.fx.environ_names['key']} is not set.", "next": None}
        figures = not_ready is None or not_ready["reason"] != "no_scenario_filter"
        plan = self.record(s, "pln", "plan", name, system=self.fx.system, kind=kind, arm=arm, scenarios=scenarios,
                           episodes=episodes if figures else None, estimate_usd=self.estimate(sweep, episodes) if figures else None,
                           estimate_source="last_run" if figures else None,
                           cap_usd=cap, covers=scenarios, leaves_out=[], sweep=sweep if figures else None,
                           keys=[{"name": self.fx.environ_names["key"], "found": key_found}],
                           ready=not_ready is None, not_ready=not_ready, replaced_by=None,
                           approve_with={"command": f"poisson approve {name}", "url": f"http://{self.host}/dash/plans/{name}"},
                           expires_at=utc(self.now() + timedelta(hours=24)), made_by=s.headers.get("x-poisson-client"),
                           made_by_name=made_by_name, setup_behind=len(self.pending()),
                           where=where, ran=f"prove sweep --json {self.fx.system}" if figures else None)
        plan["expires_at"] = utc(parse_utc(plan["created_at"]) + timedelta(hours=24))
        # 1.2.13: the hosts a live run calls, `[]` for a replay, and the cap line.
        plan["hosts"] = [] if arm["kind"] == "replay" else self.hosts()
        plan["says"] = [CAP_LINE] if any(h["for"] == "tool" for h in plan["hosts"]) else []
        self._plan_setup[name] = hashlib.sha256(self.setup_file().read_bytes()).hexdigest()
        self.plans[name] = plan
        self.save("plans", plan)
        if planted("plan_writes_outside_root"):
            (self.work / "outside.txt").write_text("a plan was made\n")
        if planted("connects_poisson_as_address"):
            self._outbound.append("203.0.113.7")
        if planted("plan_stray_file"):
            (self.root / "stray.txt").write_text("a plan was made\n")
        return 201, "application/json", plan

    def setup_cap(self) -> str | None:
        """The setup file's cap as a money string: `[cap] usd` as typed, else `[sweep] cap_usd`; `None` when the
        file holds neither."""
        table = None
        for line in self.setup_file().read_text().splitlines():
            header = re.match(r"^\s*\[\s*([A-Za-z0-9_.-]+)\s*\]\s*(#.*)?$", line)
            if header:
                table = header.group(1)
                continue
            held = re.match(r'^\s*(usd|cap_usd)\s*=\s*"?([0-9]+(?:\.[0-9]{1,6})?)"?\s*(#.*)?$', line)
            if held and (table, held.group(1)) in (("cap", "usd"), ("sweep", "cap_usd")) and Decimal(held.group(2)) > 0:
                return held.group(2)
        return None

    def setup_state(self) -> str | None:
        """`setup_invalid` for a file with problems, `setup_unaccepted` for one changed since it was
        accepted (its digest is not the registration's) or never accepted."""
        text = self.setup_file().read_text()
        if self.problems(text):
            return "setup_invalid"
        registration = self.registration()
        if registration.get("accepted_at") is None or registration.get("setup_sha256") != hashlib.sha256(text.encode()).hexdigest():
            return "setup_unaccepted"
        return None

    def _O21(self, s, m, b):
        return self._list("plan", self.newest(list(self.plans.values())))

    def _O22(self, s, m, b):
        return self.find(self.plans, m["plan"]) or self._not_found()

    def _O23(self, s, m, b):
        old = self.find(self.plans, m["plan"])
        if old is None:
            return self._not_found()
        # A plan that had no cap is made again under the setup file's cap, once it holds one.
        body = {"kind": old["kind"], "arm": old["arm"], "scenarios": old["scenarios"], "where": old["where"],
                **({"cap_usd": old["cap_usd"]} if old.get("cap_usd") is not None else {}),
                **({"made_by_name": old["made_by_name"]} if old.get("made_by_name") else {}), **(b or {})}
        status, ctype, new = self._O20(s, m, body)
        if status == 201:
            old["replaced_by"] = new["name"]
            self.save("plans", old)
        return status, ctype, new

    def _O24(self, s, m, b):
        plan = self.find(self.plans, m["plan"])
        if plan is None:
            return self._not_found()
        if s.headers.get("x-poisson-client") == "action" and plan.get("made_by") != "action":
            return self._error(403, "not_allowed", "The action starts only a plan it made.")
        if self.now() > parse_utc(plan["expires_at"]):
            return self.refused("expired", "This plan has expired.")
        # 1.2.13: the setup file is read again at the start.
        made_from = self._plan_setup.get(plan["name"])
        if made_from is not None and made_from != hashlib.sha256(self.setup_file().read_bytes()).hexdigest() \
                and not planted("setup_change_unchecked"):
            return self.refused("setup_changed", SETUP_CHANGED_LINE)
        if s.headers.get("x-poisson-client") == "action":
            held = self.action_refusal(plan, (b or {}).get("month_cap_usd"))
            if held is not None:
                return held
        if plan.get("not_ready") is not None and plan["not_ready"]["reason"] != "key_missing":
            return self.refused("not_ready", plan["not_ready"]["sentence"], plan["not_ready"]["next"])
        if plan["cap_usd"] is not None and Decimal(plan["estimate_usd"]) > Decimal(plan["cap_usd"]):
            return self.refused("over_cap", "This plan's estimate is over its cap.")
        if not plan["ready"]:
            variable = self.fx.environ_names["key"]
            sentence = f"This plan is not ready: {variable} is not set."
            if planted("not_ready_echoes_env"):
                sentence += " Found in .env: " + (self.root / "repo" / ".env").read_text().replace("\n", " ")
            return self.refused("not_ready", sentence, f"export {variable}=...")
        return 202, "application/json", self.start_job(s, plan, plan["kind"], plan["scenarios"], (b or {}).get("by"))

    def action_refusal(self, plan: dict, month_cap: Any):
        """1.2.13: O24 from `action` holds the month's cap, summing this month's
        `action` jobs (an ended one at its `spent_usd`, a queued or running one at its cap), and starts no second sweep
        of the same system and commit. The server's one lock is this backend's."""
        with self._lock:
            views = [self.job_view(j) for j in self.jobs.values() if j["started"]["client"] == "action"]
            month = self.now().strftime("%Y-%m")
            if month_cap is not None and not planted("month_cap_unheld"):
                if not isinstance(month_cap, str) or not MONEY.match(month_cap):
                    return self.bad("`month_cap_usd` is a money string.")
                used = sum((Decimal(v["progress"]["spent_usd"]) if v["status"] not in ("queued", "running")
                            else Decimal(v["progress"]["cap_usd"] or "0") for v in views if v["created_at"].startswith(month)),
                           Decimal(0))
                left = Decimal(month_cap) - used
                if left <= 0 or (plan["cap_usd"] is not None and Decimal(plan["cap_usd"]) > left):
                    return self.refused("over_month_cap", "This check's cap is over what is left of this month's cap.")
            if any(v["status"] in ("queued", "running") and v["system"] == plan["system"] for v in views) \
                    and not planted("second_sweep_starts"):
                return self.refused("running", "A check of this system and commit is running.")
        return None

    def script(self, scenario: str) -> dict:
        script = self.fx.plain("script/upstream.json")
        return {**script["default"], **script["scenarios"].get(scenario, {})}

    def estimate(self, sweep: dict, episodes: int) -> str | None:
        """A plan's `estimate_usd`: the `cost.total_usd` of Prove's sweep document. An older
        fixture's sweep has no `cost`: the backend then counts the conversations itself, as it
        always did, or, with `estimate_needs_cost`, says `null`."""
        cost = sweep.get("cost") or {}
        if planted("estimate_compute_only") and cost.get("compute_usd") is not None:
            return money(Decimal(str(cost["compute_usd"])))
        if cost.get("total_usd") is not None:
            return money(Decimal(str(cost["total_usd"])))
        return None if planted("estimate_needs_cost") else money(Decimal("0.04") * episodes)

    def prove_writes(self, word: str) -> None:
        """`prove_store_in_root`: Prove's store kept inside the system's folder, so Prove's own writes land under the
        backend's root (LOADER.md says the store sits outside it)."""
        store = self.root / "repo" / "prove-store"
        store.mkdir(parents=True, exist_ok=True)
        (store / f"{word}-{len(list(store.iterdir()))}.json").write_text('{"schema": "poisson-prove.runs/1", "runs": []}\n')

    def start_job(self, s: Seen, plan: dict | None, kind: str, scenarios: list[str], by: str | None = None) -> dict:
        name = plan["name"] if plan else self.next_name(kind)
        at = self.stamp()
        started = {"by": {"id": "local", "name": by}, "client": s.headers.get("x-poisson-client"), "trigger": "manual",
                   "plan": plan["name"] if plan else None, "at": at}
        talks, failures = [], 0
        if planted("ot99_job_runs_every_scenario"):
            scenarios = list(self.fx.scenarios)   # the job guesses: every scenario of the setup, not the plan's
        for scenario in scenarios:
            spec = self.script(scenario)
            for replicate in range(3):
                failure = None
                if spec.get("failure") and (len([t for t in talks if t["flaky"]]) + 1) % spec["failure"]["every"] == 0:
                    failure = spec["failure"]["kinds"][failures % len(spec["failure"]["kinds"])]
                    failures += 1
                talks.append({"scenario": scenario, "replicate": replicate, "seed": 101 + replicate, "delay": spec["delay_ms"] / 1000,
                              "cost": Decimal(spec["cost_usd"]), "failure": failure, "flaky": bool(spec.get("failure")),
                              "outcome": spec["outcome"]})
        job = self.record(s, "job", "job", name, at=at, by_name=by, system=self.fx.system, kind=kind, status="running",
                          started=started, started_at=at, ended_at=None, progress=None, result=None, stop_reason=None,
                          queued_behind=None, where="this_machine")
        job["_"] = {"t0": time.monotonic(), "talks": talks, "stopped": None, "cap": Decimal(plan["cap_usd"]) if plan and plan.get("cap_usd") is not None else None,
                    "plan": plan, "ended": None, "fails_after": self._fails_after if kind in ("compare", "baseline", "smoke") else None,
                    "began": self.sent_under()}
        self.jobs[name] = job
        self.save("jobs", self.job_view(job))
        return self.job_view(job)

    def job_view(self, job: dict) -> dict:
        """The job as it stands now: how many conversations have ended, and whether it has."""
        state = job["_"]
        elapsed = (state["stopped"] or time.monotonic()) - state["t0"]
        done, spent, clock, failed, capped = 0, Decimal(0), 0.0, 0, False
        for talk in state["talks"]:
            clock += talk["delay"]
            if clock > elapsed:
                break
            if state["cap"] is not None and spent + talk["cost"] > state["cap"]:
                capped = True
                break
            done += 1
            spent += talk["cost"]
            failed += 1 if talk["failure"] else 0
        total = len(state["talks"])
        if planted("one_failure_counted"):
            failed = min(failed, 1)
        view = {k: v for k, v in job.items() if k != "_"}
        view["record"] = None
        failed_part = state.get("fails_after")
        if failed_part is not None and done > failed_part:
            done, spent = failed_part, sum((t["cost"] for t in state["talks"][:failed_part]), Decimal(0))
        view["progress"] = {"episodes_done": done, "episodes_total": total, "spent_usd": money(spent),
                            "cap_usd": money(state["cap"]) if state["cap"] is not None else None, "failed_not_agent": failed, "eta_s": None}
        if state["stopped"] is not None:
            view.update(status="stopped", stop_reason="person")
        elif capped:
            view.update(status="stopped", stop_reason="cap")
        elif failed_part is not None and done == failed_part:
            view["status"] = "failed"
        elif done == total:
            view["status"] = "done"
        if view["status"] != "running":
            if state["ended"] is None:
                state["ended"] = self.stamp()
                state["setup"] = self.sent_under()
                self.finish(job, view, done)
                state["record"] = self.record_of_job(job, view)
            view["ended_at"] = state["ended"]
            view["result"] = state.get("result") if view["status"] == "done" else None
            view["record"] = state["record"]
            if view["record"] is not None and planted("job_record_read_now"):
                view["record"] = {**view["record"], **self.sent_under()}
            if planted("job_record_left_out"):
                del view["record"]
        state["done"] = done
        return view

    def sent_under(self) -> dict:
        """The send setting and the system id's text, as the setup file holds them now."""
        self.read_setting()
        return {"send": self.setting["send"], "system_id": self.setup_now().get("system", {}).get("id")}

    def record_of_job(self, job: dict, view: dict) -> dict | None:
        """An ended job's `record` (1.3): of the comparison or the run it made, or `null`."""
        compared = job["kind"] == "compare" and (view["status"] == "done" or view["stop_reason"] == "cap")
        ran = job["kind"] in ("baseline", "smoke") and view["status"] == "done"
        if planted("job_record_of_a_failed_run"):
            ran = job["kind"] in ("baseline", "smoke")
        if not (compared or ran):
            return None
        made = job["name"] if compared else job["name"].replace("-compare-", "-arm-")
        record = {"id": make_id("res", made), **(job["_"]["began"] if planted("job_record_as_it_started") else job["_"]["setup"])}
        if planted("job_record_with_kind"):
            record["kind"] = "comparison" if compared else "run"
        return record

    def fail_after(self, conversations: int | None) -> None:
        self._fails_after = conversations

    def measured(self, commit: dict | None, talks: list[dict]) -> dict:
        """What a run made here measured (O29, O30): the fixture's checkout at its commit, unedited, and the setup file
        in it. Every scenario has one cell here, so its repeats are its conversations."""
        repeats: dict[str, int] = {}
        for talk in talks:
            repeats[talk["scenario"]] = repeats.get(talk["scenario"], 0) + 1
        return {"tree": hashlib.sha256(b"").hexdigest() if commit is not None else None,
                "setup_sha256": hashlib.sha256(self.setup_file().read_bytes()).hexdigest(),
                "pinned_date": self.stamp()[:10], "repos": None, "repeats": repeats}

    def finish(self, job: dict, view: dict, done: int) -> None:
        """A job has ended: file its run, its comparison and the run layer."""
        state, name = job["_"], job["name"]
        if job["kind"] == "propose" and view["status"] == "done":
            # a propose job's `result` carries the proposal whole
            state["result"] = {"kind": "proposal", "name": name, "proposal": {
                "schema": "poisson.lab.proposal/1", "system": self.fx.system, "text": self.setup_file().read_text(),
                "blocks": [], "recordable": True, "keys": [{"name": self.fx.environ_names["key"], "found": self.fx.environ_names["key"] in self.environ}],
                "read": ["poisson.toml"]}}
        if job["kind"] not in ("compare", "baseline", "smoke"):
            return
        run_name = name.replace("-compare-", "-arm-")
        rows = []
        for n, talk in enumerate(state["talks"][:done]):
            outcome = None if talk["failure"] else talk["outcome"]
            if planted("one_failure_counted") and talk["failure"] and n > 2:
                outcome = talk["outcome"]
            rows.append({"id": make_id("row", run_name, str(n)), "config_hash": hashlib.sha256(talk["scenario"].encode()).hexdigest()[:16],
                         "replicate": talk["replicate"], "scenario": talk["scenario"],
                         "seed": talk["seed"], "outcome": outcome, "ended_at": None, "steps": None, "ended_at_step": None,
                         "tools_called": [], "rule": None, "error_type": None, "cost_usd": money(talk["cost"])})
        commit = self.fx.baseline["commit"] if (self.root / "repo" / ".git").is_dir() else None
        entry = {"run_id": "prove-run-" + run_name, "rows": done}
        if planted("made_run_prove_cost"):
            # Prove's own `runs` entry, as Prove 0.6.0 prints a priced run: `cost.total_usd` a number (a right behaviour, OT75).
            entry["cost"] = {"total_usd": float(sum((t["cost"] for t in state["talks"][:done]), Decimal(0)))}
        spent = view["progress"]["spent_usd"]
        if planted("made_run_cost_number") and spent is not None:
            spent = float(Decimal(spent))          # the backend's own `cost_usd` written as a number (a wrong behaviour, OT75)
        run = self.record(None, "run", "run", run_name, at=job["created_at"], role="arm" if job["kind"] == "compare" else job["kind"],
                          episodes=done, cost_usd=spent, captured_steps=False, captured_text=False,
                          started=job["started"], commit=commit, **self.measured(commit, state["talks"][:done]), prove=entry)
        run["by"] = job["by"]
        run["_rows"] = rows
        self.made_runs[run_name] = run
        if job["kind"] == "compare" and view["status"] != "failed" and view["stop_reason"] != "person":
            like = self.fx.comparisons[0]
            ended_cap = view["stop_reason"] == "cap"
            comparison = self.record(None, "cmp", "comparison", name, at=job["created_at"], label="working tree",
                                     verdict=None if ended_cap else like["verdict"], sentence=None if ended_cap else like["sentence"],
                                     not_read=None, arm=state["plan"]["arm"], started=job["started"], files=[],
                                     prove=json.loads(self.fx.bytes(like["diff"])), setup_behind=len(self.pending()),
                                     stopped="cap" if ended_cap else None, ran="prove diff --json",
                                     tested={"scenarios": len({t["scenario"] for t in state["talks"]}), "conversations": done,
                                             "cost_usd": view["progress"]["spent_usd"], "not_run": [], "planned": len(state["talks"]),
                                             "cap_usd": state["plan"]["cap_usd"]},
                                     runs={"before": self.fixture_run(self.fx.run(self.fx.baseline["name"])),
                                           "after": self.run_public(run)})
            comparison["by"] = job["by"]
            self.made_comparisons[name] = comparison
            if view["status"] == "done":
                state["result"] = {"kind": "comparison", "id": comparison["id"], "name": name, "verdict": comparison["verdict"],
                                   "sentence": comparison["sentence"]}
        elif view["status"] == "done":
            state["result"] = {"kind": "run", "id": run["id"], "name": run_name}
        if planted("prove_store_in_root"):
            self.prove_writes("run")
        if planted("layer_needs_system_name") and not self.system_named():
            self.save("jobs", view)  # the run-layer writer refuses a setup whose [system] has no name, and writes nothing
            return
        layer = self.root / "repo" / ".poisson" / "upstream"
        layer.mkdir(parents=True, exist_ok=True)
        (layer / f"{run_name}.json").write_text(json.dumps({"scenarios": sorted({t["scenario"] for t in state["talks"]}),
                                                            "created_at": job["created_at"]}))
        self.save("jobs", view)

    def system_named(self) -> bool:
        """The setup file's `[system]` table has a `name`, as poisson-graph's run-layer writer asks."""
        import tomllib

        try:
            return bool(tomllib.loads(self.setup_file().read_text()).get("system", {}).get("name"))
        except tomllib.TOMLDecodeError:
            return False

    def job_list(self) -> list[dict]:
        return self.newest([self.job_view(j) for j in self.jobs.values()])

    def _O25(self, s, m, b):
        return self._list("job", self.job_list())

    def _O26(self, s, m, b):
        job = self.find(self.jobs, m["job"])
        return self.job_view(job) if job else self._not_found()

    def _O27(self, s, m, b):
        job = self.find(self.jobs, m["job"])
        if job is None:
            return self._not_found()
        view = self.job_view(job)
        begun = parse_utc(job["created_at"])
        lines = [{"n": 0, "at": job["created_at"], "line": f"started {job['name']}"}]
        clock = 0.0
        for n, talk in enumerate(job["_"]["talks"][:job["_"]["done"]]):
            clock += talk["delay"]
            lines.append({"n": n + 1, "at": utc(begun + timedelta(seconds=clock)), "line": f"conversation {n + 1} ended"})
        if view["status"] != "running":
            lines.append({"n": len(lines), "at": max(view["ended_at"], lines[-1]["at"]), "line": f"ended {view['status']}"})
        (self.root / "state" / "jobs" / f"{job['name']}.log").write_text("\n".join(l["line"] for l in lines) + "\n")
        return self._list("log_line", lines[::-1] if planted("log_newest_first") else lines)

    def _O28(self, s, m, b):
        job = self.find(self.jobs, m["job"])
        if job is None:
            return self._not_found()
        if self.job_view(job)["status"] == "running":
            job["_"]["stopped"] = time.monotonic()
        return self.job_view(job)

    # ---- runs, the baseline, comparisons

    def fixture_run(self, r: dict) -> dict:
        return {**self._rec("run", r["name"], r["created_at"], doc="run", role=r["role"], episodes=r["episodes"],
                            cost_usd=r["cost_usd"], captured_steps=r["captured"], captured_text=r["captured"],
                            started=None, commit=r["commit"], **NOT_KNOWN),
                "prove": json.loads(self.fx.bytes("prove/runs.json"))["runs"][self.fx.runs.index(r)]}

    def run_public(self, run: dict) -> dict:
        return {k: v for k, v in run.items() if not k.startswith("_")}

    def foreign_runs(self) -> list[dict]:
        """Runs Prove's store holds that no plan of the lab made: named from Prove's number, `role: null`, and the cost
        Prove gives, else `null` (O29)."""
        known = {r["tool_id"] for r in self.fx.runs}
        out = []
        for n, entry in enumerate(json.loads(self.fx.bytes("prove/runs.json"))["runs"]):
            if entry["run_id"] in known:
                continue
            cost = (entry.get("cost") or {}).get("total_usd")
            out.append({**self._rec("run", f"{self.fx.system}-run-{n + 1}", entry["created_at"], doc="run", role=None,
                                    episodes=entry.get("rows"), cost_usd=money(Decimal(str(cost))) if cost is not None else None,
                                    captured_steps=False, captured_text=False, started=None, commit=None, **NOT_KNOWN), "prove": entry})
        return out

    def all_runs(self) -> list[dict]:
        return self.newest([self.fixture_run(r) for r in self.fx.runs] + [self.run_public(r) for r in self.made_runs.values()]
                           + self.foreign_runs())

    def a_run(self, ref: str) -> dict | None:
        return next((r for r in self.all_runs() if ref in (r["name"], r["id"])), None)

    def _O29(self, s, m, b):
        copied = self.copy_of(m["system"])
        if copied is not None:
            return self._list("run", [{**r, "name": name, "role": None, "started": None} for name, r in self.runs_of_copy(copied).items()])
        return self._list("run", self.all_runs())

    def _O30(self, s, m, b):
        imported = self.find(self.imported_runs, m["run"])
        if imported is not None:
            return self.run_public(imported)
        return self.a_run(m["run"]) or self._not_found()

    def _O31(self, s, m, b):
        fx = self.fx
        if m["system"] not in (fx.system, self.system_record()["id"]):
            return self._not_found()  # no baseline
        return {"schema": "poisson.api.baseline/1", "ran": f"prove runs --json {fx.baseline['name']}", "run": self.fixture_run(fx.run(fx.baseline["name"])), "commit": fx.baseline["commit"],
                "started": None, "comparisons": [c["name"] for c in self.listed_comparisons()],
                "prove": json.loads(fx.bytes(fx.baseline["document"]))}

    def comparison_item(self, c: dict) -> dict:
        return self._rec("cmp", c["name"], c["created_at"], doc="comparison", label=c["label"], **self._read(c))

    def listed_comparisons(self) -> list[dict]:
        made = [{k: v for k, v in c.items() if k in ("schema", "id", "name", "tenant", "install", "by", "created_at", "label", "verdict", "sentence")}
                for c in self.made_comparisons.values()]
        every = self.newest([self.comparison_item(c) for c in self.fx.comparisons] + made)
        return every[:10] if self.kind == "local" else every

    def _O32(self, s, m, b):
        more = self.feature_doc("history") if self.kind == "local" else None
        return {**self._list("comparison", self.listed_comparisons()), "more_on_cloud": more}

    def a_comparison(self, ref: str) -> dict | None:
        fx = self.fx
        made = self.find(self.made_comparisons, ref)
        if made:
            return made
        c = next((c for c in fx.comparisons if ref in (c["name"], make_id("cmp", c["name"]))), None)
        if c is None:
            return None
        return {**self.comparison_item(c), "runs": {"before": self.fixture_run(fx.run(c["before"])), "after": self.fixture_run(fx.run(c["after"]))},
                "arm": c["arm"], "started": None, "files": c["files"], "prove": json.loads(fx.bytes(c["diff"])),
                "tested": {"scenarios": 4, "conversations": 24, "cost_usd": "0.96", "not_run": [], "planned": 24, "cap_usd": None},
                "setup_behind": 0,
                "stopped": None, "ran": f"prove diff --json {c['before']} {c['after']}"}

    def fixture_comparison(self, ref: str) -> dict | None:
        return next((c for c in self.fx.comparisons if ref in (c["name"], make_id("cmp", c["name"]))), None)

    def _O33(self, s, m, b):
        imported = self.find(self.imported, m["comparison"])
        if imported is not None:
            return imported
        c = self.fixture_comparison(m["comparison"])
        if c is not None and self.kind == "local" and c["name"] not in [x["name"] for x in self.fx.comparisons_newest_first[:10]]:
            return self._not_found()  # beyond the ten on this machine (O32)
        return self.a_comparison(m["comparison"]) or self._not_found()

    def _O34(self, s, m, b):
        return {"schema": "poisson.api.diff_text/1", "text": "--- a/agent/tools.py\n+++ b/agent/tools.py\n"} if self.a_comparison(m["comparison"]) else self._not_found()

    def _O35(self, s, m, b):
        c = self.fixture_comparison(m["comparison"])
        return {"schema": "poisson.api.check/1", "check": json.loads(self.fx.bytes(c["check"])), "fail_on": ["worse"]} if c else self._not_found()

    def where_of(self, run: dict, scenario: str | None = None, timings: list[str] = ()) -> dict | tuple:
        """One side of "where runs die". A run asked for one scenario is answered whole when
        it holds that scenario alone. When it holds others it is read through Trace's own filter (`--scenario`, since
        1.2.10): the fixture keeps no document per scenario, so this backend serves the run's document with Trace's
        `scenario` key added where Trace puts it, and its own counts of that scenario's rows."""
        fx = self.fx
        if not run["captured"] or planted("no_trace_tools"):  # Trace's ids not stable yet: no Trace document is served
            return {"captured": False, "setting": "[capture] instrument", "where": None, "steps": None}
        if scenario is not None:
            rows = fx.rows(run["name"])
            held = {r["scenario"] for r in rows}
            if scenario not in held:
                return self._not_found()
            if held != {scenario} and planted("ot99_where_refused"):
                # Until 1.2.10 (OT99's second half as it stood): Trace had no scenario filter, and the read was refused.
                return self.refused("no_scenario_filter", "Trace cannot read one scenario of a run that holds several yet.")
            if held != {scenario} and not planted("ot99_where_whole_run"):
                mine = [r for r in rows if r["scenario"] == scenario]
                command = ["poisson-trace", "where", run["tool_id"], "--json", "--by", "step", "--scenario", scenario]
                for value in timings:
                    command += ["--timings-of", value]
                self._commands.append(command)
                doc = {}
                for key, value in json.loads(fx.bytes(run["where"])).items():
                    doc[key] = value
                    if key == "run":
                        doc["scenario"] = {"name": scenario, "rows": len(mine), "run_rows": len(rows)}
                return {"captured": True, "setting": None, "where": doc, "steps": step_counts_of(mine)}
        command = ["poisson-trace", "where", run["tool_id"], "--json", "--by", "step"]
        for value in timings:
            command += ["--timings-of", value]
        self._commands.append(command)
        return {"captured": True, "setting": None, "where": json.loads(fx.bytes(run["where"])), "steps": fx.step_counts(run["name"])}

    def timings(self, s: Seen) -> list[str] | tuple:
        values = list(getattr(s, "multi", {}).get("timings_of", []))
        if any(not TIMING.match(v) for v in values):
            return self.bad("A `timings_of` value is HASH:REPLICATE.", "timings_of")
        if len(values) > TIMINGS_MOST:
            return self.bad(f"At most {TIMINGS_MOST} `timings_of` values a call.")
        return values

    def a_fixture_run(self, ref: str) -> dict | None:
        return next((r for r in self.fx.runs if ref in (r["name"], make_id("run", r["name"]))), None)

    def _O36(self, s, m, b):
        r = self.a_fixture_run(m["run"])
        if not r:
            return self._not_found()
        timings = self.timings(s)
        if isinstance(timings, tuple):
            return timings
        side = self.where_of(r, s.query.get("scenario"), timings)
        if isinstance(side, tuple):
            return side
        return {"schema": "poisson.api.where/1", **side, "ran": "poisson-trace where --json" if side["captured"] else None}

    def _O37(self, s, m, b):
        c, fx = self.fixture_comparison(m["comparison"]), self.fx
        if not c:
            return self._not_found()
        timings = self.timings(s)
        if isinstance(timings, tuple):
            return timings
        sides = {}
        for side in ("before", "after"):
            sides[side] = self.where_of(fx.run(c[side]), s.query.get("scenario"), timings)
            if isinstance(sides[side], tuple):
                return sides[side]
        compare, ratio = fx.manifest["trace"]["compare"].get(c["name"]), s.query.get("max_mde_hr")
        doc = None
        if ratio is not None and compare and not planted("no_trace_tools"):  # Trace's compare only when asked
            self._commands.append(["poisson-trace", "compare", c["before"], c["after"], "--json", "--max-mde-hr", "1.5" if planted("ratio_always_1_5") else ratio])
            doc = json.loads(fx.bytes(compare))
        # 1.2.14: why `compare` is null, beside it; null beside Trace's document.
        not_read = None if doc is not None else {"reason": "not_asked" if ratio is None else "trace_refused", "found": None}
        if planted("compare_not_read_wrong") and not_read is not None:
            not_read = {"reason": "trace_refused", "found": None}
        if planted("compare_not_read_missing"):
            return {"schema": "poisson.api.where_pair/1", **sides, "compare": doc}
        return {"schema": "poisson.api.where_pair/1", **sides, "compare": doc, "compare_not_read": not_read}

    def row_item(self, run: str, row: dict) -> dict:
        steps = [s["name"] for s in row["steps"]] if row.get("steps") is not None else None
        return {"id": make_id("row", run, row["tool_id"]), "config_hash": hashlib.sha256(row["scenario"].encode()).hexdigest()[:16],
                "replicate": row["replicate"], "seed": row["seed"], "scenario": row["scenario"], "outcome": row["outcome"],
                "ended_at": row["ended_at"], "steps": len(steps) if steps is not None else None,
                "ended_at_step": steps.index(row["ended_at"]) + 1 if steps is not None and row["ended_at"] in steps else None,
                "tools_called": row["tools_called"], "rule": row["rule"], "error_type": row["error_type"], "cost_usd": row["cost_usd"]}

    def rows_of(self, ref: str) -> list[dict] | None:
        made = self.find(self.made_runs, ref)
        if made:
            return made["_rows"]
        r = self.a_fixture_run(ref)
        return [self.row_item(r["name"], w) for w in self.fx.rows(r["name"])] if r else None

    def _O38(self, s, m, b):
        rows = self.rows_of(m["run"])
        if rows is None:
            return self._not_found()
        return {**self._list("row", [r for r in rows if s.query.get("scenario") in (None, r["scenario"])]),
                "ran": f"prove rows --json {m['run']}"}

    def a_row(self, m) -> tuple[dict | None, dict | None]:
        r = self.a_fixture_run(m["run"])
        w = next((w for w in self.fx.rows(r["name"]) if make_id("row", r["name"], w["tool_id"]) == m["row"]), None) if r else None
        return r, w

    def _O39(self, s, m, b):
        r, w = self.a_row(m)
        if not w:
            return self._not_found()
        spans = None if w["spans"] is None else [{**x, "id": written_id(x["id"]), "parent": written_id(x["parent"]) if x["parent"] is not None else None}
                                                  for x in w["spans"]]
        return {"schema": "poisson.api.row/1", **self.row_item(r["name"], w), "steps": w["steps"], "spans": spans, "pair": None}

    def _O40(self, s, m, b):
        imported = self.find(self.imported_runs, m["run"])
        if imported is not None:
            if s.headers.get("x-poisson-content") != "yes":
                return self._error(403, "not_allowed", "Content needs X-Poisson-Content: yes on this call.")
            if m["row"] not in imported["_text"]:
                return self._error(404, "not_found", "The result file holds no text for that row.", "content_not_in_file")
            return {"schema": "poisson.api.content/1", "captured": True, "items": [], "setting": None}
        r, w = self.a_row(m)
        if not w:
            return self._not_found()
        if s.headers.get("x-poisson-content") != "yes":
            return self._error(403, "not_allowed", "Content needs X-Poisson-Content: yes on this call.")
        try:
            limit = int(s.query.get("max_bytes", 4000))
        except ValueError:
            return self.bad("`max_bytes` is a whole number.")
        if not 1 <= limit <= 20000:
            return self.bad("`max_bytes` is at most 20,000.")

        def wrap(text: str) -> dict:
            cut = text.encode()[:limit].decode("utf-8", "ignore")
            return {"untrusted": True, "text": cut, "truncated": True if planted("always_truncated") else cut != text}

        if not w.get("content"):  # O40: text not captured is said, 200
            return {"schema": "poisson.api.content/1", "captured": False, "items": [], "setting": "[capture] text"}
        content, spans = w["content"], w["spans"] or [{"id": "root"}]
        said = [("prompt", x) for x in content["prompts"]] + [("output", x) for x in content["outputs"]]
        items = [{"step": n + 1, "span_id": written_id(spans[n % len(spans)]["id"]), "role": role, "content": wrap(x)}
                 for n, (role, x) in enumerate(said)]
        return {"schema": "poisson.api.content/1", "captured": True, "items": items, "setting": None}

    def _O41(self, s, m, b):
        if (b or {}).get("part") != "verdict":  # O41: one part in 1.2
            return self.bad("O41 takes the part `verdict` alone.", "unknown_part")
        c = self.fixture_comparison((b or {}).get("record", ""))
        if c is None:
            return self._not_found()
        mode = self.fx.flags.get("wording")
        lines = [f"verdict: {c['verdict']}", c["sentence"]] if c["read"] else None  # the fixed lines, with no model
        none = {"schema": "poisson.api.wording/1", "sentence": None, "worded_by": None, "checked": False, "lines": lines,
                "offer": None, "kept": False}
        if not mode or planted("never_words"):
            return none
        api_model = self.fx.flags.get("wording_model")
        if api_model:
            # 1.2.13: an API model words only when asked, once a record and part;
            # the `mcp` client gets the tool's lines alone.
            if s.headers.get("x-poisson-client") == "mcp" and not planted("o41_mcp_words"):
                return none
            key = (c["name"], b["part"])
            asked = (b or {}).get("ask") is True or planted("o41_words_unasked")
            if key in self._kept_wording:
                said = self._kept_wording[key]
                return {**none, "sentence": said, "checked": said is not None, "kept": True,
                        "worded_by": {"model": api_model["model"], "where": api_model["provider"]} if said is not None else None}
            if not asked:
                return {**none, "offer": {"model": api_model["model"], "provider": api_model["provider"],
                                          "about_usd": self.about_usd(api_model["model"], c)}}
            self._worded.append({"record": c["name"], "part": b["part"], "model": api_model["model"]})
            worded = self._word(c, mode, lines, none)
            self._kept_wording[key] = worded["sentence"]
            return {**worded, "worded_by": {"model": api_model["model"], "where": api_model["provider"]}, "kept": False}
        return self._word(c, mode, lines, none)

    def about_usd(self, model: str, c: dict) -> str | None:
        """The rough cost of one WORD call: the prompt's bytes as input tokens and the call's output limit as output
        tokens, at the price table's rates; `None` with no row for the model."""
        import tomllib

        rows = tomllib.loads(self.fx.text("prices.toml")).get("rows", [])
        row = next((r for r in rows if r.get("name") == model), None)
        if row is None:
            return None
        prompt = len(self.fx.bytes(c["diff"]))
        cost = (Decimal(prompt) * Decimal(row["input_usd"]) + WORDING_OUTPUT_TOKENS * Decimal(row["output_usd"])) / Decimal(1_000_000)
        return money(cost.quantize(Decimal("0.000001")))

    def _word(self, c: dict, mode: str, lines: list | None, none: dict) -> dict:
        document = self.fx.text(c["diff"])
        said = c["sentence"]
        script = self.fx.plain("script/wording.json")
        if isinstance(script.get(mode), dict):
            said += script[mode]["appends"]
        elif isinstance(script.get(mode), list):  # a list is said as given
            said = " ".join(script[mode])
        # a sentence with any number in it is dropped whole; and no verdict word absent from the document
        number_ok = not (re.search(r"[0-9]", said) or any(re.search(rf"\b{w}\b", said, re.I) for w in NUMBER_WORDS)) \
            or planted("checks_words_only")
        words = lambda t: {w for w in VERDICT_WORDS if re.search(rf"\b{re.escape(w)}\b", t)}
        word_ok = words(said) <= words(document) or planted("checks_numbers_only")
        if not (number_ok and word_ok):
            return {**none, "worded_by": {"model": "stand-in", "where": "this_machine"}}
        return {"schema": "poisson.api.wording/1", "sentence": said, "worded_by": {"model": "stand-in", "where": "this_machine"},
                "checked": True, "lines": lines, "offer": None, "kept": False}

    def _O42(self, s, m, b):
        job = self.start_job(s, None, "import", [], (b or {}).get("by"))
        found = self.read_result_file(Path((b or {}).get("path") or ""))
        if found is not None:  # the records a result file holds stand apart
            self.jobs[job["name"]]["_"]["result"] = {"kind": "comparison", "id": found["id"], "name": found["name"],
                                                     "verdict": found["verdict"], "sentence": found["sentence"]}
        return 202, "application/json", job

    def read_result_file(self, path: Path) -> dict | None:
        """A `poisson.result_file/1`: a zip whose root, or one top-level folder, holds `manifest.json`."""
        import zipfile

        try:
            z = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile):
            return None
        manifests = [n for n in z.namelist() if n.endswith("manifest.json") and n.count("/") <= 1]
        if not manifests:
            return None
        top = manifests[0][: -len("manifest.json")]
        manifest = json.loads(z.read(manifests[0]))
        if manifest.get("schema") != "poisson.result_file/1":
            return None
        compared = json.loads(z.read(top + "comparison.json"))
        prove = compared.get("prove") or {}
        imported = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "at": self.stamp(), "pr": manifest.get("pr"),
                    "started_by": manifest.get("started_by")}
        text = {n[len(top) + len("content/"):-len(".json")] for n in z.namelist() if n.startswith(top + "content/")}
        sides = {}
        for side in ("before", "after"):
            run = json.loads(z.read(top + f"runs/{side}.json"))
            rows = [json.loads(line) for line in z.read(top + f"rows/{side}.jsonl").decode().splitlines() if line.strip()]
            name = run.get("name")
            record = self.record(None, "run", "run", name, role=side if side == "after" else "baseline", episodes=len(rows),
                                 cost_usd=None, captured_steps=False, captured_text=bool(text), started=None, commit=None, **NOT_KNOWN,
                                 imported=imported, prove=None)
            record["_rows"] = rows
            record["_text"] = {r: json.loads(z.read(top + f"content/{r}.json")) for r in text}
            self.imported_runs[name] = record
            sides[side] = name
        comparison = self.record(None, "cmp", "comparison", manifest["comparison"], label=None, verdict=prove.get("verdict"),
                                 sentence=prove.get("sentence"), not_read=None, arm=None, started=None, files=[], prove=prove,
                                 imported=imported, runs=sides, stopped=None, ran=None, setup_behind=None,
                                 tested={"scenarios": None, "conversations": None, "cost_usd": None, "not_run": [], "planned": None, "cap_usd": None})
        self.imported[comparison["name"]] = comparison
        return comparison

    # ---- the result record

    def keyed(self, name: str) -> str:
        if self.setting["tool_names"] != "keyed" or name not in self.fx.tools:
            return name
        key = self.environ.get(self.setting["key_env"] or "", "")
        return hmac.new(key.encode(), name.encode(), hashlib.sha256).hexdigest()

    def result_run(self, r: dict) -> dict:
        fx = self.fx
        where = json.loads(fx.bytes(r["where"])) if r["where"] else None
        if self.setting["tool_names"] == "keyed" and where is not None:
            if planted("keyed_sends_where"):  # Trace's document sent all the same, with the step's name taken out
                where = {**where, "at": {**where["at"], "name": "step"}}
            else:
                where = None
        entry = fx.plain("prove/runs.json")["runs"][fx.runs.index(r)]
        # Prove's entry counts the run's rows; the mode, the model and its date are the rows' own, not Prove's to list.
        tally = {"rows": entry["rows"], "with_outcome": entry["rows"] - entry["no_outcome"], "no_outcome": entry["no_outcome"],
                 "timed_out": 0, "infra": 0, "other": 0}
        return {"name": r["name"], "role": r["role"], "mode": "live", "model": "gpt-4.1", "pinned_date": "2026-10-01",
                "started_by": self.unstarted_word(r), "hunt": {"stage": None},
                "manifest": {"t_unit": "tool_calls", "status": "complete", "poisson_prove_version": "0.5.0", "axis_types": {},
                             "declared": {"outcomes": sorted(fx.outcomes.values()), "steps": [self.keyed(x) for x in fx.steps], "gates": []}},
                "tally": tally, "capture": {"active": r["captured"], "reason": None, "instrument": "openai", "instrumented": r["captured"]},
                "rows": [{"row": make_id("row", r["name"], w["tool_id"]), "config_hash": hashlib.sha256(w["scenario"].encode()).hexdigest()[:16],
                          "config": {"scenario": w["scenario"]}, "replicate_index": w["replicate"], "seed": w["seed"], "outcome": w["outcome"],
                          "t": len(w["tools_called"]), "horizon": 12, "tools_called": [self.keyed(t) for t in w["tools_called"]],
                          "span_kinds": {}, "rule": w["rule"], "error_type": w["error_type"], "cost_usd": w["cost_usd"], "calls": None,
                          "tokens": None, "condition": None, "failure": None, "selection": None} for w in fx.rows(r["name"])],
                "where": where, **self.where_not_read(r, where)}

    def where_not_read(self, r: dict, where: Any) -> dict:
        """`runs[].where_not_read`, an optional field this backend writes only under a plant (OT67, 1.2.11)."""
        if planted("where_not_read_said"):
            reason = "keyed" if self.setting["tool_names"] == "keyed" else "not_captured" if not r["captured"] else None
            return {"where_not_read": None if where is not None else {"reason": reason or "trace_refused", "found": None}}
        if planted("where_not_read_no_failures"):  # a run with failures and no captured steps said as if it had none
            return {"where_not_read": None if where is not None else {"reason": "no_failures", "found": None}}
        if planted("where_not_read_other_word"):
            return {"where_not_read": None if where is not None else {"reason": "no_steps", "found": None}}
        if planted("where_not_read_beside_where"):
            return {"where_not_read": {"reason": "no_failures", "found": None}}
        return {}

    def unstarted_word(self, r: dict) -> str | None:
        """`started_by` of a fixture run: nobody started it, so `null` (OT91)."""
        if r["role"] == "baseline" and planted("preview_baseline_says_person"):
            return "person"
        if r["role"] == "baseline" and planted("preview_baseline_says_scheduler"):
            return "scheduler"
        return None

    def result_made_run(self, run: dict) -> dict:
        """The result record's entry for a run a job of this backend made: a person started it."""
        like = self.result_run(self.fx.run(self.fx.baseline["name"]))
        out = {**like, "name": run["name"], "role": run["role"], "started_by": None if planted("preview_job_run_null") else "person",
               "capture": {"active": False, "reason": None, "instrument": "openai", "instrumented": False}, "where": None,
               "rows": [{**like["rows"][0], "row": w["id"], "config_hash": hashlib.sha256(w["scenario"].encode()).hexdigest()[:16],
                         "config": {"scenario": w["scenario"]}, "replicate_index": w["replicate"], "seed": w["seed"],
                         "outcome": w["outcome"], "t": 0, "tools_called": [], "rule": None, "error_type": None,
                         "cost_usd": w["cost_usd"]} for w in run["_rows"]] if like["rows"] else []}
        if planted("preview_names_client"):
            out["client"] = run["started"]["client"]
        return out

    def result(self, record: str) -> dict | None:
        fx = self.fx
        base = {"schema": "poisson.api.result/1"}
        common = dict(install=fx.install, tool_names=self.setting["tool_names"],
                      versions={"lab": "0.1.0a1", "prove": "0.5.0", "trace": "0.1.0", "runtime": None, "change_library": None},
                      system={"slug": fx.system, "framework": None, "commit": fx.baseline["commit"]["sha"], "branch": "main", "dirty": False,
                              "id": fx.system, "version": "2026.11", "parent": None, "version_source": "declared"}, job=None)
        setup = {"schema": "poisson.setup/1", "entry": {"kind": "function", "input_kind": "message", "result_kind": "reply"},
                 "model": {"requested": "gpt-4.1"} if planted("preview_setup_no_client") else {"client": "openai", "requested": "gpt-4.1"},
                 "capture": {"instrument": "openai"},
                 "outcomes": fx.outcomes, "rules": [], "axes": {}, "sweep": {"t_unit": "tool_calls", "horizon": 12, "replicates": 3},
                 "scenario_ids": fx.scenarios}
        if record in self.downstream_ids:
            return {**base, "id": make_id("res", record), "kind": "downstream", "name": None, "install": fx.install,
                    "created_at": utc(fx.now), "receipt": self.downstream_ids[record]["receipt"]}
        made_c, made_r = self.find(self.made_comparisons, record), self.find(self.made_runs, record)
        if made_c:
            like = self.result(self.fx.comparisons[0]["name"])
            return {**like, "id": make_id("res", made_c["name"]), "name": made_c["name"], "created_at": made_c["created_at"],
                    "runs": [self.result_run(self.fx.run(made_c["runs"]["before"]["name"])), self.result_made_run(self.made_runs[made_c["runs"]["after"]["name"]])],
                    "comparison": {**like["comparison"], "arm": made_c["arm"]["kind"], "verdict": made_c["verdict"],
                                   "sentence": made_c["sentence"], "not_read": None, "stopped": made_c["stopped"], "trace_compare": None,
                                   "arm_detail": {**like["comparison"]["arm_detail"], "model": made_c["arm"].get("model"), "ref": made_c["arm"].get("ref")}}}
        if made_r:
            return {**base, "id": make_id("res", made_r["name"]), "kind": "baseline" if made_r["role"] == "baseline" else "run",
                    "name": made_r["name"], "created_at": made_r["created_at"], **common, "runs": [self.result_made_run(made_r)],
                    "comparison": None, "setup": setup, "receipt": None, "consent": self.consent_lines()}
        c, r = self.fixture_comparison(record), self.a_fixture_run(record)
        if c:
            read = self._read(c)
            compare = fx.manifest["trace"]["compare"].get(c["name"])
            return {**base, "id": make_id("res", c["name"]), "kind": "comparison", "name": c["name"], "created_at": c["created_at"], **common,
                    "runs": [self.result_run(fx.run(c["before"])), self.result_run(fx.run(c["after"]))],
                    "comparison": {"arm": c["arm"]["kind"], "x": None, "method": "mcnemar_bh", "prove_version": "0.5.0",
                                   "events": ["wrong_refund", "escalated"],
                                   "arm_detail": {"mode": "live", "digest": None, "ollama": None, "commit": None, "env_rebuilt": False,
                                                  "recording": None, "model": c["arm"]["model"], "ref": c["arm"]["ref"], "model_map": {}},
                                   "prove": json.loads(fx.bytes(c["diff"])), **read, "stopped": None,
                                   "trace_compare": json.loads(fx.bytes(compare)) if compare and self.setting["tool_names"] != "keyed" else None},
                    "setup": setup, "receipt": None, "consent": self.consent_lines()}
        if r:
            return {**base, "id": make_id("res", r["name"]), "kind": "baseline" if r["role"] == "baseline" else "run", "name": r["name"],
                    "created_at": r["created_at"], **common, "runs": [self.result_run(r)], "comparison": None, "setup": setup,
                    "receipt": None, "consent": self.consent_lines()}
        return None

    def pr_of(self, name: str | None) -> dict | None:
        """The result record's `pr` (1.3): six keys of the pull request whose check made the record, else `null`."""
        held = self.fx.flags.get("started_by_pull_request")
        if held is None or held["comparison"] != name:
            return {} if planted("pr_never_null") else None
        keys = ["number", "branch", "commit", "base_branch", "base_commit", "url"]
        keys += ["title"] if planted("pr_with_title") else ["merge_base"] if planted("pr_with_merge_base") else []
        return {k: held["pr"][k] for k in keys}

    def copy_of(self, system: str) -> dict | None:
        """A registered system whose folder is a copy of the fixture's: it holds the same Prove runs under its own names."""
        found = self.find(self.systems, system)
        return found if found is not None and (found["_folder"] / ".git").is_dir() else None

    def runs_of_copy(self, copied: dict) -> dict[str, dict]:
        return {f"{copied['name']}-run-{n}": r for n, r in enumerate(self.all_runs(), 1)}

    def named(self, record: str) -> str | None:
        """The name of the comparison or run whose result record has this id, or the name or id as asked."""
        names = [c["name"] for c in self.fx.comparisons] + [r["name"] for r in self.fx.runs] + list(self.made_comparisons) + list(self.made_runs)
        return next((n for n in names if make_id("res", n) == record), record)

    def result_asked(self, record: str, system: str | None) -> dict | None:
        """O43's record. With `system` (1.3), that one system's own and no other's."""
        if system is None or planted("preview_ignores_system"):
            return self.result(self.named(record) if system is not None else record)
        if record in self.downstream_ids:
            return None
        copied = self.copy_of(system)
        if copied is not None:
            import tomllib

            text = tomllib.loads((copied["_folder"] / "poisson.toml").read_text())
            own = next((r for name, r in self.runs_of_copy(copied).items() if record in (name, r["id"], make_id("res", r["name"]))), None)
            like = self.result(own["name"]) if own is not None else None
            if like is None:
                return None
            return {**like, "name": own["name"], "tool_names": copied.get("_setting", self.setting)["tool_names"],
                    "system": {**like["system"], "slug": copied["name"], "id": text["system"]["id"]}}
        if system not in (self.fx.system, self.system_record()["id"]):
            return None
        return self.result(self.named(record))

    def _O43(self, s, m, b):
        result = self.result_asked(m["record"], s.query.get("system"))
        if result is None:
            return self._not_found()
        if result["kind"] != "downstream" and not planted("pr_left_out"):
            result["pr"] = self.pr_of(result["name"])
        raw = json.dumps(result).encode()
        self.previews[m["record"]] = raw
        return 200, "application/json", raw

    def _O44(self, s, m, b):
        c, fx = self.fixture_comparison(m["comparison"]), self.fx
        if not c:
            return self._not_found()
        sides = {side: {(w["scenario"], w["seed"]): {"row": make_id("row", c[side], w["tool_id"]), "outcome": w["outcome"],
                                                     "ended_at": w["ended_at"], "config_hash": self.row_item(c[side], w)["config_hash"],
                                                     "replicate": w["replicate"]} for w in fx.rows(c[side])} for side in ("before", "after")}
        keys = sorted(set(sides["before"]) | set(sides["after"]))
        return {**self._list("comparison_row", [{"scenario": sc, "seed": seed, "before": sides["before"].get((sc, seed)),
                                                 "after": sides["after"].get((sc, seed))} for sc, seed in keys
                                                if s.query.get("scenario") in (None, sc)]),
                "ran": f"prove diff --json {c['before']} {c['after']}"}

    def _O45(self, s, m, b):
        if s.headers.get("x-poisson-client") not in ("chat", "cli"):
            return self._error(403, "not_allowed", "Only a terminal client may ask for a code.")
        code = "code" + hashlib.sha256(f"{len(self.codes)}{time.monotonic()}".encode()).hexdigest()[:24]
        self.codes[code] = {"at": self.now(), "used": False}
        return (200 if planted("o45_200") else 201), "application/json", {
            "schema": "poisson.api.session_code/1", "code": code, "url": f"http://{self.host}/dash/?code={code}", "expires_in_s": 60}

    def format_fields(self) -> list[str]:
        from poisson_contract_tests.tests import test_group_f_product, test_group_o_2

        names = set(test_group_o_2._field_names(test_group_o_2.RESULT)) | set(test_group_f_product.RESULT_FIELDS)
        names |= {"declared", "outcomes", "steps", "gates", "hunt", "stage", "signals", "changes", "found", "reason"}
        if planted("format_omits_short"):
            names -= {"t", "x", "id"}
        if planted("format_omits_pr"):
            names -= {"pr", "base_branch", "base_commit"}
        return sorted(names)

    def _O46(self, s, m, b):
        fields = self.format_fields()
        if s.path.endswith(".html"):
            rows = "".join(f"<tr><td><code>{f}</code></td><td>A field of the record.</td></tr>" for f in fields)
            return f"<!doctype html><html><body><h1>The published record</h1><table>{rows}</table></body></html>"
        return "# The published record\n\n" + "".join(f"- `{f}`: a field of the record.\n" for f in fields)

    # ---- the dashboard's own pages, on the server's own origin

    def _site(self, parts: urllib.parse.SplitResult, headers: dict):
        path = parts.path
        files = {"/dash/": ("index.html", "text/html"), "/dash/app.css": ("app.css", "text/css"), "/dash/app.js": ("app.js", "text/javascript")}
        if path not in files:
            return 404, "application/json", json.dumps(self._error(404, "not_in_this_version", "No such page.")[2]).encode(), {}
        name, ctype = files[path]
        extra = {}
        code = dict(urllib.parse.parse_qsl(parts.query)).get("code")
        if code:
            held = self.codes.get(code)
            if held and not held["used"] and self.now() - held["at"] <= timedelta(seconds=60):
                held["used"] = True
                session = "s" + hashlib.sha256(code.encode()).hexdigest()[:32]
                self.sessions.add(session)
                extra["Set-Cookie"] = f"poisson_session={session}; HttpOnly; SameSite=Strict; Path=/"
        return 200, ctype, (self.root / "dash" / name).read_bytes(), extra


ROUTES = sorted(((c, re.compile("^" + re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[^/]+)", re.escape(c.path)) + "$")) for c in calls.ALL),
                key=lambda r: r[0].path.count("{"))
STATUS = {"O8": 201, "O11": 202, "O20": 201, "O23": 201, "O24": 202, "O42": 202, "O45": 201, "C1": 201,
          "C21.3": 201, "C21.5": 201, "C21.6": 201, "C22.3": 201, "C22.33": 202}


class ProofLoader:
    """The throwaway backend's loader. `kind` picks the groups, as any loader's does."""

    backend_class = ProofBackend

    def __init__(self, kind: str = "local", tenants: int | None = 1, tokens: int | None = 1, name: str = "proof-backend"):
        self.name, self.kind = name, kind
        self.limits = {"tenants": tenants, "tokens": tokens, "checkout": True}

    def start(self, fixture: Path, work: Path, environ: Mapping[str, str]) -> ProofBackend:
        backend = self.backend_class(fixture, work, environ, self.limits)
        backend.kind = self.kind
        return backend


local = ProofLoader("local")
two_tenants = ProofLoader("local", tenants=2, tokens=2)
