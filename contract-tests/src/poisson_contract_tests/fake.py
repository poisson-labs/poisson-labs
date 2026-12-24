"""The fake backend group K runs clients against.

A loopback HTTP server that answers every call of `calls.ALL` with a document in the
contract's shape, built from the fixture, and records every request it receives. It
is not a backend: it pages nothing, checks no scope, runs no job and spends nothing.
It holds no key. What it is for is what a client sends it, and what a client shows
from what it answers.

    home = FakeBackend(fx)                            # the home address
    cloud = FakeBackend(fx, "cloud", serve={"C1"})    # a cloud address that takes results

Modes (keyword arguments):
  serve                reserved cloud calls a `cloud` fake serves all the same (C1, C2, C5)
  send                 what O16 answers for `send` (default True)
  comparisons          False: a baseline alone, no comparison
  unknown_diff_schema  every comparison's `prove` document has a schema id the backend does not read: True
                       for Prove's `diff` at a higher major (`tool_too_new`), or the id itself (an id of no
                       family a backend reads gives `schema`)
  extra_fields         every JSON object answered carries a field the contract does not name
  unknown_job_kind     every job's `kind` is a word no list holds
  not_in_this_version  call ids that answer 404 `not_in_this_version`, as an older backend would
  underscore           `intact`, `changed` or `removed`: Trace's underscore keys
  big_downstream       O19's whole envelope is over 30,000 bytes
"""

from __future__ import annotations

import hashlib
import http.server
import json
import re
import shlex
import threading
import urllib.parse
from dataclasses import dataclass
from typing import Any, Iterable

from . import CONTRACT, calls
from .fixture import Fixture, utc

_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
EXTRA_FIELD = "pct_field_no_contract_names"
UNKNOWN_JOB_KIND = "pct_unknown_kind"
UNKNOWN_DIFF_SCHEMA = "poisson-prove.diff/9"
#: An id of no family a backend reads: another tool's document at a higher number.
OTHER_DIFF_SCHEMA = "acme.diff/2"
#: The one `diff` id a backend reads.
DIFF_READ = "poisson-prove.diff/1"
TOOL_SCHEMAS = ["poisson-prove.diff/1", "poisson-prove.sweep/1", "poisson-prove.runs/1", "poisson-prove.check/1",
                "poisson-trace.where/1", "poisson-trace.compare/1", "poisson.system_map/1", "poisson.downstream/1",
                "poisson.walk_receipt/1"]


def not_read_of(found: Any, reads: str) -> dict:
    """Why a tool's document is not read: `tool_too_new` when its id is the family of
    `reads`, the id this place reads, at a higher major; `schema` for any other id. With the id found."""
    newer = False
    if isinstance(found, str):
        family, _, major = found.rpartition("/")
        own, _, read = reads.rpartition("/")
        newer = family == own and major.isdigit() and int(major) > int(read)
    return {"reason": "tool_too_new" if newer else "schema", "found": found}


#: The Prove the fake's sentence says printed a newer document, and the version it pins back to.
#: No client of these tests has either, so a client that builds a sentence of its own, and does
#: not print the backend's, prints another one.
TOO_NEW_INSTALLED, TOO_NEW_TESTED = "0.9.1", "0.6.2"


def too_new_sentence(found: str, reads: str = DIFF_READ) -> str:
    """The one sentence a backend builds for a Prove document `found` of the family of `reads` at a
    higher major, and carries as `not_read.sentence`: the Prove installed where
    it ran, the id Prove printed, the id it reads, that a newer poisson-labs may read it, and the
    command pinning Prove back to the version it was tested with. The backend alone knows the two
    versions, so a client prints the sentence as given."""
    return (f"poisson-prove {TOO_NEW_INSTALLED} printed {found}, and this poisson-labs reads {reads}; "
            f'a newer poisson-labs may read it. run: pip install "poisson-prove=={TOO_NEW_TESTED}"')


#: What a run measured, on every run of O29 and O30. Each is optional: `null`, or absent, says that it is not known.
MEASURED = ("tree", "setup_sha256", "pinned_date", "repos", "repeats")

#: A run kept before a backend recorded any of it, as every run of the fixture was.
NOT_KNOWN = dict.fromkeys(MEASURED)


def comparison_not_read(found: Any, reads: str = DIFF_READ) -> dict:
    """A comparison's `not_read` for a `diff` document that is not `reads`: `not_read_of`'s reason
    and id, and with `tool_too_new` the backend's sentence. `schema` carries no `sentence` key."""
    out = not_read_of(found, reads)
    if out["reason"] == "tool_too_new":
        out["sentence"] = too_new_sentence(found, reads)
    return out


def make_id(kind: str, *parts: str) -> str:
    n = int.from_bytes(hashlib.sha256("/".join((kind,) + parts).encode()).digest()[:17], "big")
    return kind + "_" + "".join(_ALPHABET[(n >> (5 * i)) & 31] for i in range(26))


def feature_sentence(feature: str) -> str:
    """The fixed sentence of a feature word."""
    thing = {"history": "History of changes", "timeline": "The timeline of changes"}.get(
        feature, feature.replace("_", " ").capitalize())
    return f"{thing} is a Poisson Cloud feature."


@dataclass
class Seen:
    """One request the fake received."""

    method: str
    path: str                 #: below `/api/v1`, without the query
    query: dict[str, str]
    headers: dict[str, str]   #: names in lower case
    raw: bytes
    call: calls.Call | None   #: the contract's call it was, or None
    status: int = 0
    error: str | None = None

    @property
    def text(self) -> str:
        """Everything the request carried, as one text: its target, headers and body."""
        target = self.path + "?" + urllib.parse.urlencode(self.query)
        return "\n".join([target, *[f"{k}: {v}" for k, v in self.headers.items()], self.raw.decode("utf-8", "replace")])

    @property
    def json(self) -> Any:
        return json.loads(self.raw) if self.raw else None


def downstream_words(question: dict, folder: Any = None) -> list[str]:
    """The words of `poisson-graph downstream` (0.1.0) that ask one O19 question: a node's name with `--kind`; one
    `--file` for each path and one `--path REPO:PATH` for each file of a declared repo; `--working-tree` with
    `--since`; or `--pr` with `--base`, `--head` and `--in`. A relative file is written under `folder` when one is
    given, else as sent. A name that begins with a dash goes last, after `--`, as the tool reads it."""
    ask = question.get("ask", "node")
    if ask == "node":
        name = str(question.get("node", ""))
        kind = ["--kind", str(question["change_kind"])] if question.get("change_kind") is not None else []
        return [*kind, "--", name] if name.startswith("-") else [name, *kind]
    if ask == "files":
        words: list[str] = []
        for entry in question.get("files", []):
            if isinstance(entry, dict):
                words += ["--path", f"{entry['repo']}:{entry['path']}"]
            else:
                words += ["--file", str(entry) if folder is None else str(folder / entry)]
        return words
    if ask == "working_tree":
        return ["--working-tree"] + (["--since", str(question["since"])] if question.get("since") is not None else [])
    words = ["--pr"]
    for option, key in (("--base", "base"), ("--head", "head"), ("--in", "repo")):
        if question.get(key) is not None:
            words += [option, str(question[key])]
    return words


def _pattern(path: str) -> re.Pattern:
    return re.compile("^" + re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[^/]+)", re.escape(path)) + "$")


_ROUTES = sorted(((c, _pattern(c.path)) for c in calls.ALL), key=lambda r: r[0].path.count("{"))
_STATUS = {"O8": 201, "O11": 202, "O20": 201, "O23": 201, "O24": 202, "O42": 202, "O45": 201, "C1": 201,
           "C21.3": 201, "C21.5": 201, "C21.6": 201, "C22.3": 201, "C22.33": 202}


class FakeBackend:
    def __init__(self, fx: Fixture, role: str = "home", *, serve: Iterable[str] = (), send: bool = True,
                 comparisons: bool = True, unknown_diff_schema: bool | str = False, extra_fields: bool = False,
                 unknown_job_kind: bool = False, not_in_this_version: Iterable[str] = (),
                 underscore: str = "intact", big_downstream: bool = False, person: str | None = None):
        assert role in ("home", "cloud") and underscore in ("intact", "changed", "removed")
        self.fx, self.role = fx, role
        self.serve, self.send, self.comparisons = set(serve), send, comparisons
        self.unknown_diff_schema, self.extra_fields, self.unknown_job_kind = unknown_diff_schema, extra_fields, unknown_job_kind
        self.older, self.underscore, self.big_downstream = set(not_in_this_version), underscore, big_downstream
        #: 1.2 (KT16): a name O3 gives as `by.name`, as a token that names a person does; a plan's `made_by_name` is never it.
        self.person = person
        self.token = f"pct-fake-{role}-token"
        self.tenant = "local" if role == "home" else "ten_fake"
        self.requests: list[Seen] = []
        self.previews: dict[str, bytes] = {}   #: every O43 answer given, by record
        self.results: dict[str, bytes] = {}    #: every body C1 stored, by its id
        self.downstream_envelope: Any = None   #: the whole envelope O19 last answered from
        self._plans = 0
        self._lock = threading.Lock()
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _any(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                with fake._lock:
                    status, ctype, body, extra = fake._handle(self.command, self.path, dict(self.headers.items()), raw)
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Poisson-Contract", CONTRACT)
                for k, v in extra.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PUT = do_DELETE = _any

            def log_message(self, *a: Any) -> None:
                pass

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self._server.server_address[1]}"
        self.address = f"http://{self.host}/api/v1"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    # ---- what was received

    def got(self, id: str, method: str | None = None) -> list[Seen]:
        return [s for s in self.requests if s.call is not None and s.call.id == id and (method is None or s.method == method)]

    def is_served(self, call: calls.Call) -> bool:
        if call.id in self.older:
            return False
        if call.state == "open":
            return call.since != "1.2"  # the fake serves the open calls of 1.1 (the new ones are served call by call)
        if call.state in ("reserved", "address"):
            return self.role == "cloud" and call.id in self.serve
        return self.role == "cloud"

    # ---- answering

    def _handle(self, method: str, target: str, headers: dict, raw: bytes) -> tuple[int, str, bytes, dict]:
        parts = urllib.parse.urlsplit(target)
        path = parts.path.removeprefix("/api/v1")
        query = dict(urllib.parse.parse_qsl(parts.query))
        call, match = None, None
        if parts.path.startswith("/api/v1"):
            for c, pattern in _ROUTES:
                m = pattern.match(path)
                if m and c.method == method:
                    call, match = c, m
                    break
        seen = Seen(method, path, query, {k.lower(): v for k, v in headers.items()}, raw, call)
        self.requests.append(seen)
        status, ctype, body = self._answer(seen, match)
        seen.status = status
        if ctype == "application/json" and not isinstance(body, bytes):
            if isinstance(body, dict):
                seen.error = body.get("error")
                if self.extra_fields:
                    body = self._with_extra(body)
            body = json.dumps(body).encode()
        return status, ctype, body, {}

    def _with_extra(self, value: Any) -> Any:
        if isinstance(value, dict) and str(value.get("schema", "")).startswith("poisson.api."):
            value = {**value, EXTRA_FIELD: "pct-extra"}
            if isinstance(value.get("items"), list):
                value["items"] = [{**i, EXTRA_FIELD: "pct-extra"} if isinstance(i, dict) else i for i in value["items"]]
        return value

    def _error(self, status: int, error: str, sentence: str, reason: str | None = None, next: str | None = None):
        return status, "application/json", {"schema": "poisson.api.error/1", "error": error, "reason": reason,
                                            "sentence": sentence, "next": next}

    def _answer(self, seen: Seen, match: re.Match | None):
        call = seen.call
        if call is None:
            return self._error(404, "not_in_this_version", "This backend's version does not serve that path.")
        if call.token:
            given = seen.headers.get("authorization")
            if not given:
                return self._error(401, "no_token", "This call needs a token.")
            if given != f"Bearer {self.token}":
                return self._error(401, "bad_token", "That token maps to no tenant.")
        if call.id in self.older or (call.state in ("reserved", "address") and not self.is_served(call)):
            return self._error(404, "not_in_this_version", "This backend's version does not serve that call.")
        if self.role == "home" and call.state == "live":
            return self._feature(call.feature)
        if self.role == "home" and call.state in ("runner", "product"):
            return self._error(404, "not_in_this_version", "This backend's version does not serve that call.")
        try:
            body = seen.json if seen.raw else None
        except ValueError:
            return self._error(400, "bad_request", "The request cannot be read.")
        handler = getattr(self, "_" + call.id.replace(".", "_"), None)
        answer = handler(seen, match.groupdict(), body) if handler else {"schema": f"poisson.api.{call.id.lower().replace('.', '_')}/1"}
        if isinstance(answer, tuple):
            return answer
        if call.type != "application/json":
            return 200, call.type, answer if isinstance(answer, bytes) else str(answer).encode()
        return _STATUS.get(call.id, 200), "application/json", answer

    def _feature(self, feature: str):
        return 402, "application/json", {"schema": "poisson.api.cloud_feature/1", "cloud_feature": True, "feature": feature,
                                         "sentence": feature_sentence(feature), "next": "https://poissonlabs.ai/platform/"}

    # ---- records

    def _rec(self, prefix: str, name: str | None, at: str, **more: Any) -> dict:
        return {"schema": f"poisson.api.{more.pop('doc')}/1", "id": make_id(prefix, name or "", at), "name": name,
                "tenant": self.tenant, "install": self.fx.install, "by": {"id": "local", "name": None}, "created_at": at, **more}

    def _list(self, kind: str, items: list) -> dict:
        return {"schema": "poisson.api.list/1", "tenant": self.tenant, "kind": kind, "items": items, "limit": 50,
                "next_cursor": None, "more_on_cloud": None}

    def _not_found(self):
        return self._error(404, "not_found", "No record of that name or id.")

    def _system(self) -> dict:
        fx = self.fx
        newest = fx.comparisons_newest_first[0] if self.comparisons else None
        return self._rec("sys", fx.system, utc(fx.now), doc="system", state="measured" if newest else "baseline",
                         baseline=fx.baseline["name"], latest=self._comparison_item(newest) if newest else None,
                         changed_since_baseline=[], behind=0)

    def _unknown_id(self) -> str | None:
        """The id every comparison's `prove` document says in the `unknown_diff_schema` mode, or `None`."""
        if not self.unknown_diff_schema:
            return None
        return self.unknown_diff_schema if isinstance(self.unknown_diff_schema, str) else UNKNOWN_DIFF_SCHEMA

    def _prove(self, c: dict) -> Any:
        doc = self.fx.plain(c["diff"])
        if self._unknown_id() is not None:
            doc["schema"] = self._unknown_id()
        return doc

    def _read(self, c: dict) -> dict:
        if self._unknown_id() is not None:
            return {"verdict": None, "sentence": None, "not_read": comparison_not_read(self._unknown_id())}
        if not c["read"]:
            # The reason is the document's own (a scene may lay another `diff` document over the fixture's).
            schema = self.fx.plain(c["diff"]).get("schema")
            return {"verdict": None, "sentence": None,
                    "not_read": c["not_read"] if schema == DIFF_READ else comparison_not_read(schema)}
        return {"verdict": c["verdict"], "sentence": c["sentence"], "not_read": None}

    def _comparison_item(self, c: dict) -> dict:
        return self._rec("cmp", c["name"], c["created_at"], doc="comparison", label=c["label"], **self._read(c))

    def _comparison(self, name: str) -> dict | None:
        return next((c for c in self.fx.comparisons if c["name"] == name), None) if self.comparisons else None

    def _run(self, r: dict) -> dict:
        return self._rec("run", r["name"], r["created_at"], doc="run", role=r["role"], episodes=r["episodes"],
                         cost_usd=r["cost_usd"], captured_steps=r["captured"], captured_text=r["captured"],
                         started=None, commit=r["commit"], **NOT_KNOWN,
                         prove=self.fx.plain("prove/runs.json")["runs"][self.fx.runs.index(r)])

    def _find_run(self, name: str) -> dict | None:
        return next((r for r in self.fx.runs if r["name"] == name or self._run(r)["id"] == name), None)

    def _job(self, name: str, kind: str, status: str = "done") -> dict:
        at = utc(self.fx.now)
        return self._rec("job", name, at, doc="job", system=self.fx.system,
                         kind=UNKNOWN_JOB_KIND if self.unknown_job_kind else kind, status=status, started=None,
                         started_at=at, ended_at=at if status != "running" else None,
                         progress={"episodes_done": 0, "episodes_total": 4, "spent_usd": "0.00", "cap_usd": "5.00",
                                   "failed_not_agent": 0, "eta_s": None},
                         result=None, stop_reason="person" if status == "stopped" else None, queued_behind=None, where="this_machine")

    def _plan(self, name: str, body: dict | None = None) -> dict:
        body = body or {}
        return self._rec("pln", name, utc(self.fx.now), doc="plan", system=self.fx.system, kind=body.get("kind", "compare"),
                         arm=body.get("arm") or {"kind": "working_tree", "ref": None, "model": None},
                         episodes=4, estimate_usd="0.16", estimate_source="last_run", cap_usd=body.get("cap_usd", "5.00"),
                         sweep=self.fx.plain("prove/sweep.json"), ready=True, replaced_by=None,
                         approve_with={"command": f"poisson approve {name}", "url": f"http://{self.host}/plans/{name}"},
                         expires_at=utc(self.fx.now.replace(day=self.fx.now.day + 1)), made_by="cli",
                         made_by_name=body.get("made_by_name"),
                         where=body.get("where", "this_machine"), ran=f"prove sweep --json {self.fx.system}")

    def _trace(self, doc: Any) -> Any:
        if doc is None or self.underscore == "intact":
            return doc
        if self.underscore == "removed":
            return {k: v for k, v in doc.items() if not k.startswith("_")}
        return {k: ("pct-changed" if k.startswith("_") else v) for k, v in doc.items()}

    def _where(self, run: dict) -> dict:
        fx = self.fx
        if not run["captured"]:
            return {"captured": False, "setting": "[capture] instrument", "where": None, "steps": None}
        return {"captured": True, "where": self._trace(fx.plain(run["where"])), "steps": fx.step_counts(run["name"])}

    def _row(self, run: dict, row: dict, full: bool = False) -> dict:
        item = {"id": make_id("row", run["name"], row["tool_id"]), "scenario": row["scenario"], "replicate": row["replicate"],
                "seed": row["seed"], "outcome": row["outcome"], "ended_at": row["ended_at"], "tools_called": row["tools_called"],
                "rule": row["rule"], "error_type": row["error_type"], "cost_usd": row["cost_usd"]}
        if full:
            item = {"schema": "poisson.api.row/1", **item, "steps": row["steps"], "spans": row["spans"], "pair": None}
        return item

    def _result(self, record: str) -> bytes:
        fx, c, r = self.fx, self._comparison(record), self._find_run(record)
        base = {"schema": "poisson.api.result/1"}
        if c:
            base.update(id=make_id("res", c["name"]), kind="comparison", name=c["name"], install=fx.install,
                        created_at=c["created_at"], tool_names="clear",
                        versions={"lab": "0.1.0a1", "prove": "0.5.0", "trace": None, "runtime": None, "change_library": None},
                        system={"slug": fx.system}, runs=[],
                        comparison={"arm": c["arm"]["kind"], "prove": self._prove(c), **self._read(c), "stopped": None,
                                    "trace_compare": None}, receipt=None, consent=[])
        elif r:
            base.update(id=make_id("res", r["name"]), kind="baseline" if r["role"] == "baseline" else "run", name=r["name"],
                        install=fx.install, created_at=r["created_at"], tool_names="clear", system={"slug": fx.system},
                        runs=[{"name": r["name"], "role": r["role"], "started_by": None,
                               "rows": [{"row": make_id("row", r["name"], w["tool_id"]), "seed": w["seed"], "outcome": w["outcome"],
                                         "tools_called": w["tools_called"], "cost_usd": w["cost_usd"]} for w in fx.rows(r["name"])]}],
                        comparison=None, receipt=None, consent=[])
        else:  # a downstream answer: the receipt alone
            base.update(id=make_id("res", record), kind="downstream", name=None, install=fx.install, created_at=utc(fx.now),
                        receipt=fx.plain(fx.downstream("node")["envelope"])["receipt"])
        return json.dumps(base).encode()

    # ---- the open calls

    def _O1(self, s, m, b):
        return {"schema": "poisson.api.health/1", "ok": True, "started_at": utc(self.fx.now)}

    def _O2(self, s, m, b):
        listed = [{"id": c.id, "method": c.method, "path": c.path, "kind": c.kind, "served": self.is_served(c), "max_bytes": None}
                  for c in calls.ALL]
        listed += [{"id": i, "method": "POST", "path": "/systems/{system}/plans", "kind": "cloud", "served": False, "max_bytes": None}
                   for i in ("C9", "C22.31")]
        listed += [{"id": "C22.37", "method": "GET", "path": "/results/format", "kind": "cloud", "served": True, "max_bytes": None},
                   {"id": "C22.38", "method": "POST", "path": "/session/code", "kind": "cloud", "served": True, "max_bytes": None}]
        return {"schema": "poisson.api.contract/1", "contract": CONTRACT, "backend": {"name": f"fake-{self.role}", "version": "0"},
                "calls": listed, "features": calls.FEATURES, "tools": TOOL_SCHEMAS, "tools_waiting": [], "limits": {"tenants": 1, "tokens": 1, "checkout": True}}

    def _O3(self, s, m, b):
        return {"schema": "poisson.api.whoami/1", "tenant": self.tenant, "workspace": None if self.role == "home" else "fake",
                "signed_in": self.role == "cloud", "by": {"id": "local", "name": self.person},
                "scopes": ["read", "plan", "write", "approve", "content", "send", "runner"],
                "features": calls.FEATURES if self.role == "cloud" else []}

    def _O4(self, s, m, b):
        return {"schema": "poisson.api.doctor/1", "tools": {"prove": {"version": "0.5.0", "ok": True}}, "wording_model": None,
                "backend": {"name": f"fake-{self.role}", "version": "0"}}

    def _O5(self, s, m, b):
        return {"schema": "poisson.api.keys/1", "keys": [{"name": self.fx.environ_names["key"], "found": False, "where": None}]}

    def _O6(self, s, m, b):
        return self._list("system", [self._system()])

    def _O7(self, s, m, b):
        return self._system() if m["system"] == self.fx.system else self._not_found()

    def _O8(self, s, m, b):
        return self._rec("sys", "cs-returns", utc(self.fx.now), doc="system", state="set_up", baseline=None, latest=None,
                         changed_since_baseline=[], behind=0)

    def _O9(self, s, m, b):
        text = self.fx.setup_text
        return {"schema": "poisson.api.setup/1", "text": text, "sha256": hashlib.sha256(text.encode()).hexdigest(), "parsed": {},
                "problems": [], "accepted_at": self.fx.accepted_at, "checked_at": utc(self.fx.now), "behind": 0}

    _O12 = _O9

    def _O10(self, s, m, b):
        return {"schema": "poisson.api.setup_check/1", "problems": []}

    def _O11(self, s, m, b):
        return self._job(f"{self.fx.system}-propose-1", "propose")

    def _O13(self, s, m, b):
        return {**self._list("change", []), "applied": []}

    def _O14(self, s, m, b):
        return self._not_found()

    _O15 = _O14

    def _O16(self, s, m, b):
        return {"schema": "poisson.api.send/1", "send": self.send, "tool_names": "clear", "key_env": None}

    def _O17(self, s, m, b):
        if isinstance(b, dict) and isinstance(b.get("send"), bool):
            self.send = b["send"]
        return self._O16(s, m, b)

    def _O18(self, s, m, b):
        fx = self.fx
        # One entry for every node of the change library's map, by the node's id. Only a part the
        # setup declares in this checkout's repo has files to count commits over.
        commits = {v["node"]: v["commits"] for v in fx.parts.values()}
        doc = fx.plain("upstream/system_map.json")
        return {"schema": "poisson.api.map/1", "map": doc, "declared": fx.plain("upstream/declared.json"),
                "nodes": {n["id"]: {"changed_since_baseline": False if commits.get(n["id"]) else None, "ended_here": None,
                                    "changes": [], "commits": commits.get(n["id"])} for n in doc["nodes"]}}

    def _O19(self, s, m, b):
        fx, b = self.fx, b or {}
        case = next((c for c in fx.manifest["upstream"]["cases"] if c["request"].get("ask") == b.get("ask")), fx.downstream("node"))
        envelope = fx.plain(case["envelope"])
        if self.big_downstream:
            envelope["walk"]["citations"] = [{"file": f"agent/module_{i:04d}.py", "line": i} for i in range(1500)]
        self.downstream_envelope = json.loads(json.dumps(envelope))
        if b.get("brief") is True:
            envelope.pop("map", None)
            envelope.pop("walk", None)
        return {"schema": "poisson.api.downstream/1", "ran": shlex.join(["poisson-graph", "downstream", *downstream_words(b)]),
                "downstream": envelope}

    def _O20(self, s, m, b):
        if (b or {}).get("where") in ("hosted", "cheapest"):
            return self._feature("hosted_compute") if self.role == "home" else self._error(
                404, "not_in_this_version", "This backend's version does not serve that call.")
        self._plans += 1
        return self._plan(f"{self.fx.system}-{(b or {}).get('kind', 'compare')}-{12 + self._plans}", b)

    _O23 = _O20

    def _O21(self, s, m, b):
        return self._list("plan", [self._plan(f"{self.fx.system}-compare-13")])

    def _O22(self, s, m, b):
        return self._plan(m["plan"])

    def _O24(self, s, m, b):
        return self._job(m["plan"], "compare", "running")

    def _O25(self, s, m, b):
        return self._list("job", [self._job(f"{self.fx.system}-compare-12", "compare"), self._job(f"{self.fx.system}-base-1", "baseline")])

    def _O26(self, s, m, b):
        return self._job(m["job"], "compare")

    def _O27(self, s, m, b):
        return self._list("log_line", [{"n": 1, "at": utc(self.fx.now), "line": "started"}, {"n": 2, "at": utc(self.fx.now), "line": "done"}])

    def _O28(self, s, m, b):
        return self._job(m["job"], "compare", "stopped")

    def _O29(self, s, m, b):
        return self._list("run", [self._run(r) for r in sorted(self.fx.runs, key=lambda r: r["created_at"], reverse=True)])

    def _O30(self, s, m, b):
        r = self._find_run(m["run"])
        return self._run(r) if r else self._not_found()

    def _O31(self, s, m, b):
        fx = self.fx
        return {"schema": "poisson.api.baseline/1", "run": self._run(fx.run(fx.baseline["name"])), "commit": fx.baseline["commit"],
                "started": None, "comparisons": fx.baseline["comparisons"] if self.comparisons else [],
                "prove": fx.plain(fx.baseline["document"])}

    def _O32(self, s, m, b):
        items = [self._comparison_item(c) for c in self.fx.comparisons_newest_first[:10]] if self.comparisons else []
        return {**self._list("comparison", items),
                "more_on_cloud": {"cloud_feature": True, "feature": "history", "sentence": feature_sentence("history"),
                                  "next": "https://poissonlabs.ai/platform/"} if items and self.role == "home" else None}

    def _O33(self, s, m, b):
        c, fx = self._comparison(m["comparison"]), self.fx
        if not c:
            return self._not_found()
        return {**self._comparison_item(c), "runs": {"before": self._run(fx.run(c["before"])), "after": self._run(fx.run(c["after"]))},
                "arm": c["arm"], "started": None, "files": c["files"], "prove": self._prove(c),
                "tested": {"scenarios": 4, "conversations": 24, "cost_usd": "0.96", "not_run": []}, "setup_behind": 0,
                "stopped": None, "ran": f"prove diff --json {c['before']} {c['after']}"}

    def _O34(self, s, m, b):
        return {"schema": "poisson.api.diff_text/1", "text": "--- a/agent/tools.py\n+++ b/agent/tools.py\n"} if self._comparison(m["comparison"]) else self._not_found()

    def _O35(self, s, m, b):
        c = self._comparison(m["comparison"])
        return {"schema": "poisson.api.check/1", "check": self.fx.plain(c["check"]), "fail_on": ["worse"]} if c else self._not_found()

    def _O36(self, s, m, b):
        r = self._find_run(m["run"])
        return {"schema": "poisson.api.where/1", **self._where(r)} if r else self._not_found()

    def _O37(self, s, m, b):
        c, fx = self._comparison(m["comparison"]), self.fx
        if not c:
            return self._not_found()
        compare = self._trace(fx.plain(fx.manifest["trace"]["compare"][c["name"]])) if c["name"] in fx.manifest["trace"]["compare"] else None
        return {"schema": "poisson.api.where_pair/1", "before": self._where(fx.run(c["before"])), "after": self._where(fx.run(c["after"])),
                "compare": compare, "compare_not_read": None if compare is not None else {"reason": "not_asked", "found": None}}

    def _O38(self, s, m, b):
        r = self._find_run(m["run"])
        return self._list("row", [self._row(r, w) for w in self.fx.rows(r["name"])]) if r else self._not_found()

    def _find_row(self, m):
        r = self._find_run(m["run"])
        w = next((w for w in self.fx.rows(r["name"]) if make_id("row", r["name"], w["tool_id"]) == m["row"]), None) if r else None
        return r, w

    def _O39(self, s, m, b):
        r, w = self._find_row(m)
        return self._row(r, w, full=True) if w else self._not_found()

    def _O40(self, s, m, b):
        r, w = self._find_row(m)
        if not w:
            return self._not_found()
        if s.headers.get("x-poisson-content") != "yes":
            return self._error(403, "not_allowed", "Content needs X-Poisson-Content: yes on this call.")
        wrap = lambda t: {"untrusted": True, "text": t[:4000], "truncated": len(t) > 4000}
        content = w["content"] or {"prompts": [], "outputs": []}
        return {"schema": "poisson.api.content/1", "prompts": [wrap(t) for t in content["prompts"]],
                "outputs": [wrap(t) for t in content["outputs"]]}

    def _O41(self, s, m, b):
        return {"schema": "poisson.api.wording/1", "sentence": None, "worded_by": None, "checked": False}

    def _O42(self, s, m, b):
        return self._job(f"{self.fx.system}-import-1", "import")

    def _O43(self, s, m, b):
        raw = self.previews.setdefault(m["record"], self._result(m["record"]))
        return 200, "application/json", raw

    def _O44(self, s, m, b):
        c, fx = self._comparison(m["comparison"]), self.fx
        if not c:
            return self._not_found()
        sides = {side: {(w["scenario"], w["seed"]): {"row": make_id("row", c[side], w["tool_id"]), "outcome": w["outcome"],
                                                     "ended_at": w["ended_at"]} for w in fx.rows(c[side])} for side in ("before", "after")}
        keys = sorted(set(sides["before"]) | set(sides["after"]))
        return self._list("comparison_row", [{"scenario": sc, "seed": seed, "before": sides["before"].get((sc, seed)),
                                              "after": sides["after"].get((sc, seed))} for sc, seed in keys])

    def _O45(self, s, m, b):
        if s.headers.get("x-poisson-client") not in ("chat", "cli"):
            return self._error(403, "not_allowed", "Only a terminal client may ask for a code.")
        return {"schema": "poisson.api.session_code/1", "code": "pct-one-time-code", "expires_in_s": 60}

    def _O46(self, s, m, b):
        if s.path.endswith(".html"):
            return b"<!doctype html><title>poisson.api.result/1</title><p>The published format.</p>"
        return b"# poisson.api.result/1\n\nThe published format.\n"

    # ---- the cloud calls a `cloud` fake serves

    def _C1(self, s, m, b):
        digest = hashlib.sha256(s.raw).hexdigest()
        id = b.get("id") if isinstance(b, dict) else None
        self.results.setdefault(id or digest, s.raw)
        return {"schema": "poisson.api.result_receipt/1", "id": id, "sha256": digest, "received_at": utc(self.fx.now)}

    def _C2(self, s, m, b):
        return {"schema": "poisson.api.results_have/1", "have": [i for i in (b or {}).get("ids", []) if i in self.results]}

    def _C5(self, s, m, b):
        return {"schema": "poisson.api.downstream_before/1", "before": []}

    def _C7(self, s, m, b):
        return self._list("change", [self._comparison_item(c) for c in self.fx.comparisons_newest_first])

    def _C14(self, s, m, b):
        return self._list("pull_request", [])

    def _C13(self, s, m, b):
        return b"%PDF-1.4\n" if s.path.endswith(".pdf") else b"<!doctype html><title>memo</title>"

    def _C16(self, s, m, b):
        return b"**Poisson** checked this pull request.\n" if s.method == "GET" else {"schema": "poisson.api.comment/1"}
