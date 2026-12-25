"""A stand-in for the lab's local server, on the tests' own clock.

The real server tells the time by the machine's clock, runs its jobs through the installed tools and
answers what its files hold. Sending is about what a job's end, its `record` and the send setting
say, second by second, so most tests of it use this one: it holds the jobs a test wrote, serves the
bytes a test gave a record, and keeps every request. It reads and writes the send setting in the
system's own `poisson.toml` and appends the consent line, as the real one does.
`test_f3_send_real.py` holds its answers to the real server's, key by key, and runs the same
commands against the real one.
"""

from __future__ import annotations

import http.server
import json
import re
import secrets
import threading
import tomllib
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

API = "/api/v1"
SEND = re.compile(r"(?m)^send = .*$")
#: The kinds of job whose record is a comparison's.
COMPARED = ("compare", "fix")


def utc(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def an_id(kind: str) -> str:
    return f"{kind}_{secrets.token_hex(16)}"


def refusal(status: int, error: str, reason: str | None, sentence: str, next: str | None = None) -> tuple[int, dict[str, Any]]:
    return status, {"error": error, "reason": reason, "sentence": sentence, "next": next}


NOT_FOUND = refusal(404, "not_found", None, "The lab holds nothing by that name.")


@dataclass
class Seen:
    method: str
    path: str
    query: dict[str, str]
    body: Any
    headers: dict[str, str]


def record_bytes(id: str, name: str, *, system_id: str | None, slug: str, kind: str = "comparison", install: str = "", at: str = "",
                 **more: Any) -> bytes:
    """A result record's bytes, laid out as no writer lays them out by itself: spaces of its own, a
    number that ends in zeros, and letters both written out and escaped. A client that reads it and
    writes it again sends other bytes."""
    held = {
        "schema": "poisson.api.result/1", "id": id, "kind": kind, "name": name, "install": install, "created_at": at,
        "tool_names": "clear", "versions": {"lab": "0.1.3"}, "job": None, "system": {"slug": slug, "id": system_id, "branch": "robin/café"},
        "runs": [], "comparison": None, "setup": None, "receipt": None, "pr": None, "consent": [], **more,
    }
    text = json.dumps(held, ensure_ascii=False, indent=1)
    return (text.replace('"runs": [', '"runs":   [').replace("é", "\\u00e9", 1) + "\n").encode("utf-8")


class LabStand:
    """The stand-in local server of one box. `jobs` by name, in the order they were made; `records`
    by their id; `folders` as registered."""

    def __init__(self, box: Any) -> None:
        self.box = box
        self.token, self.install = secrets.token_hex(16), an_id("ins")
        self.home: Path = box.home / ".poisson" / "lab"
        self.folders: dict[str, Path] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self.records: dict[tuple[str, str], bytes] = {}
        self.plans: dict[str, dict[str, Any]] = {}
        self.seen: list[Seen] = []
        #: What a call answers in place of its own answer, by the call's word: `O16`, `O17`, `O25`,
        #: `O43`. A function is given the request and the usual answer.
        self.instead: dict[str, Any] = {}
        #: Called with a started job, once it is asked for: what the run does while it goes.
        self.while_running: Callable[[dict[str, Any]], None] | None = None
        self.lock = threading.RLock()
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _answer(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                parts = urllib.parse.urlsplit(self.path)
                asked = Seen(self.command, urllib.parse.unquote(parts.path.removeprefix(API)), dict(urllib.parse.parse_qsl(parts.query)),
                             json.loads(raw) if raw else None, dict(self.headers.items()))
                with outer.lock:
                    outer.seen.append(asked)
                    if asked.path != "/health" and self.headers.get("Authorization") != f"Bearer {outer.token}":
                        status, held = refusal(401, "unauthorized", "no_token", "This call needs the lab's token.")
                    else:
                        status, held = outer.answer(asked)
                body = held if isinstance(held, bytes) else json.dumps(held).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PUT = _answer

            def log_message(self, *args: Any) -> None:
                pass

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request: Any, client_address: Any) -> None:
                pass                # a client that went away

        self._http = Server(("127.0.0.1", 0), Handler)
        self.port = self._http.server_address[1]
        threading.Thread(target=self._http.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        (self.home / "systems").mkdir(parents=True, exist_ok=True)
        for name, text in {"service.address": f"http://127.0.0.1:{self.port}{API}", "service.token": self.token, "install": self.install}.items():
            (self.home / name).write_text(text + "\n", encoding="utf-8")

    def close(self) -> None:
        self._http.shutdown()
        self._http.server_close()

    # what it holds

    def register(self, folder: Path, name: str = "cs-agents") -> None:
        """A folder as the system of this name: the pointer in the lab's home."""
        self.folders[name] = folder
        (self.home / "systems" / f"{name}.json").write_text(
            json.dumps({"schema": "poisson.lab.system_pointer/1", "folder": str(folder)}), encoding="utf-8")

    def forget(self, name: str) -> None:
        del self.folders[name]
        (self.home / "systems" / f"{name}.json").unlink()

    def setup(self, name: str) -> dict[str, Any]:
        try:
            return tomllib.loads((self.folders[name] / "poisson.toml").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def send_setting(self, name: str = "cs-agents") -> dict[str, Any]:
        cloud = self.setup(name).get("cloud", {})
        return {"schema": "poisson.api.send/1", "send": cloud.get("send") is True, "tool_names": cloud.get("tool_names", "clear"),
                "key_env": cloud.get("key_env")}

    def set_send(self, on: bool, name: str = "cs-agents") -> None:
        """The setting changed in the file alone, as an editor or a pull changes it."""
        file = self.folders[name] / "poisson.toml"
        text, line = file.read_text(encoding="utf-8"), f"send = {'true' if on else 'false'}"
        if SEND.search(text):
            text = SEND.sub(line, text)
        elif "[cloud]\n" in text:
            text = text.replace("[cloud]\n", f"[cloud]\n{line}\n", 1)
        else:
            text = f"{text.rstrip()}\n\n[cloud]\n{line}\n"
        file.write_text(text, encoding="utf-8")

    def consent(self, name: str = "cs-agents") -> list[dict[str, Any]]:
        file = self.folders[name] / ".poisson" / "lab" / "consent.jsonl"
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()] if file.exists() else []

    def made(self, name: str, *, system: str = "cs-agents", kind: str = "compare", status: str = "done", ended: float | None = 0,
             record: bool | None = None, send: bool | None = None, system_id: Any = ..., raw: bytes | None = None, **more: Any) -> dict[str, Any]:
        """A job that has ended, `ended` seconds from now, with its record as a job of that kind has one:
        the setting and the system's id as the file holds them now, unless a test says otherwise."""
        now = self.box.clock.now()
        at = utc(now + timedelta(seconds=ended or 0))
        file_id = self.setup(system).get("system", {}).get("id")
        held = {
            "schema": "poisson.api.job/1", "id": an_id("job"), "name": name, "tenant": "local", "install": self.install,
            "by": {"id": "local", "name": None}, "created_at": at, "started_at": at, "ended_at": at, "system": system, "kind": kind,
            "status": status, "started": {"by": {"id": "local", "name": None}, "client": "cli", "trigger": "manual", "plan": None, "at": at},
            "progress": {"episodes_done": 4, "episodes_total": 4, "spent_usd": None, "cap_usd": None, "failed_not_agent": 0, "eta_s": 0},
            "result": {"kind": "comparison" if kind in COMPARED else "run", "id": an_id("cmp" if kind in COMPARED else "run"), "name": name},
            "stop_reason": None, "record": None,
        }
        held.update(more)
        if record is None:
            record = status == "done" and kind in (*COMPARED, "baseline", "smoke")
        if record:
            held["record"] = {"id": an_id("res"), "send": self.send_setting(system)["send"] if send is None else send,
                              "system_id": file_id if system_id is ... else system_id}
            self.records[system, held["record"]["id"]] = raw if raw is not None else record_bytes(
                held["record"]["id"], name, system_id=held["record"]["system_id"], slug=system, install=self.install, at=at,
                kind="comparison" if kind in COMPARED else "baseline" if kind == "baseline" else "run")
        self.jobs[name] = held
        return held

    def record(self, name: str) -> bytes:
        """The bytes this server serves for the job's record."""
        job = self.jobs[name]
        return self.records[job["system"], job["record"]["id"]]

    def rewrite(self, name: str, change: Callable[[dict[str, Any]], None]) -> bytes:
        """The job's record served as another document from now on."""
        job = self.jobs[name]
        held = json.loads(self.record(name))
        change(held)
        self.records[job["system"], job["record"]["id"]] = json.dumps(held, ensure_ascii=False).encode("utf-8")
        return self.record(name)

    def plan(self, name: str = "cs-agents-compare-9-plan", *, job: str = "cs-agents-compare-9", ends: str = "done", system: str = "cs-agents") -> str:
        """A plan ready to start. Its job runs until it has been asked for once and then ends so."""
        self.plans[name] = {
            "schema": "poisson.api.plan/1", "name": name, "id": an_id("plan"), "kind": "compare", "system": system, "scenarios": None,
            "episodes": 4, "estimate_usd": "0.10", "cap_usd": "2.00", "ready": True, "not_ready": None, "sweep": {"design_mde": {"mde": 0.17}},
            "made_by": "cli", "made_by_name": None, "job": None, "replaced_by": None, "expires_at": "2999-01-01T00:00:00Z",
            "created_at": utc(self.box.clock.now()), "approve_with": {"command": f"poisson approve {name}", "url": f"http://127.0.0.1/{name}"},
            "ran": "prove sweep", "_job": job, "_ends": ends,
        }
        return name

    # what was asked

    def asked(self, call: str) -> list[Seen]:
        return [one for one in self.seen if word_of(one) == call]

    @property
    def previews(self) -> list[tuple[str, str | None]]:
        """Each record asked for, and the system it was asked with."""
        return [(one.path.split("/")[2], one.query.get("system")) for one in self.asked("O43")]

    # answering

    def answer(self, asked: Seen) -> tuple[int, Any]:
        call = word_of(asked)
        usual = getattr(self, f"_{call}")(asked) if call is not None else NOT_FOUND
        other = self.instead.get(call or "")
        if other is None:
            return usual
        return other(asked, usual) if callable(other) else other

    def _O1(self, asked: Seen) -> tuple[int, Any]:
        # A client takes a server for this home's where it started before its address file was written,
        # which is the machine's own time and not the tests'.
        return 200, {"schema": "poisson.api.health/1", "ok": True, "started_at": "2026-01-01T00:00:00Z"}

    def _named(self, text: str | None) -> str | None:
        return text if text in self.folders else None

    def _O16(self, asked: Seen) -> tuple[int, Any]:
        name = self._named(asked.path.split("/")[2])
        return NOT_FOUND if name is None else (200, self.send_setting(name))

    def _O17(self, asked: Seen) -> tuple[int, Any]:
        name = self._named(asked.path.split("/")[2])
        if name is None:
            return NOT_FOUND
        if "O17" in self.instead:           # refused: nothing of it is written
            return 409, {}
        before = self.send_setting(name)["send"]
        self.set_send(asked.body["send"], name)
        if before is not asked.body["send"]:
            by = asked.body.get("by")
            file = self.folders[name] / ".poisson" / "lab" / "consent.jsonl"
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"schema": "poisson.consent/1", "install": self.install, "system_ids": [name], "switch": "send",
                                      "value": asked.body["send"], "at": utc(self.box.clock.now()), "format": "poisson.api.result/1", "by": by}) + "\n")
        return 200, self.send_setting(name)

    def _O25(self, asked: Seen) -> tuple[int, Any]:
        wanted = asked.query.get("system")
        if wanted is not None and wanted not in self.folders:
            return NOT_FOUND
        items = [{key: value for key, value in job.items() if key != "schema" and not key.startswith("_")}
                 for job in self.jobs.values() if wanted is None or job["system"] == wanted]
        items.sort(key=lambda job: (job["created_at"], job["id"]), reverse=True)
        first, limit = int(asked.query.get("cursor", "0")), int(asked.query.get("limit", "50"))
        if not 1 <= limit <= 200:
            return refusal(400, "bad_request", "limit", "A list's limit is a whole number from 1 to 200.")
        after = first + limit
        return 200, {"schema": "poisson.api.list/1", "kind": "job", "items": items[first:after], "next_cursor": str(after) if after < len(items) else None}

    def _O26(self, asked: Seen) -> tuple[int, Any]:
        key = asked.path.split("/")[2]
        job = next((one for one in self.jobs.values() if key in (one["name"], one["id"])), None)
        if job is None:
            return NOT_FOUND
        if job["status"] == "running":
            job["_asked"] = job.get("_asked", 0) + 1
            if job["_asked"] > 1:
                self.end(job)
        return 200, {key: value for key, value in job.items() if not key.startswith("_")}

    def end(self, job: dict[str, Any]) -> None:
        """The running job ends now, its record as the file stands at this moment."""
        if self.while_running is not None:
            self.while_running(job)
        ended = self.made(job["name"], system=job["system"], kind=job["kind"], status=job["_ends"])
        job.pop("_asked")
        job.update({key: ended[key] for key in ("status", "ended_at", "record", "result")})
        self.jobs[job["name"]] = job

    def run(self, name: str, *, system: str = "cs-agents", kind: str = "compare", ends: str = "done") -> dict[str, Any]:
        """A job that is running, until the second time it is asked for."""
        job = self.made(name, system=system, kind=kind, record=False)
        job.update(status="running", ended_at=None, result=None, record=None, _ends=ends)
        return job

    def _O27(self, asked: Seen) -> tuple[int, Any]:
        return 200, {"schema": "poisson.api.log/1", "items": [{"n": 1, "line": "a made-up log line"}], "next_cursor": None}

    def _O43(self, asked: Seen) -> tuple[int, Any]:
        key, wanted = asked.path.split("/")[2], asked.query.get("system")
        for name in [wanted] if wanted is not None else list(self.folders):
            job = self.jobs.get(key)            # a result is found by its job's name too
            named = job["record"]["id"] if job is not None and job["system"] == name and job["record"] else key
            held = self.records.get((name, named))
            if held is not None:
                return 200, held
        return NOT_FOUND

    def _plan(self, asked: Seen) -> tuple[int, Any]:
        held = self.plans.get(asked.path.split("/")[2])
        return NOT_FOUND if held is None else (200, {key: value for key, value in held.items() if not key.startswith("_")})

    def _start(self, asked: Seen) -> tuple[int, Any]:
        plan = self.plans[asked.path.split("/")[2]]
        job = self.run(plan["_job"], system=plan["system"], ends=plan["_ends"])
        plan["job"] = job["name"]
        return 202, {key: value for key, value in job.items() if not key.startswith("_")}

    def _setup(self, asked: Seen) -> tuple[int, Any]:
        import hashlib

        name = self._named(asked.path.split("/")[2])
        if name is None:
            return NOT_FOUND
        text = (self.folders[name] / "poisson.toml").read_text(encoding="utf-8")
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return 200, {"schema": "poisson.api.setup/1", "text": text, "sha256": digest, "accepted_at": "2026-12-01T00:00:00Z", "accepted_sha256": digest}

    def _changes(self, asked: Seen) -> tuple[int, Any]:
        return 200, {"items": [], "applied": [], "next_cursor": None}

    def _comparisons(self, asked: Seen) -> tuple[int, Any]:
        return 200, {"items": [], "next_cursor": None}


_ROUTES = [(method, re.compile(pattern), call) for method, pattern, call in (
    ("GET", r"/health", "O1"), ("GET", r"/systems/[^/]+/send", "O16"), ("PUT", r"/systems/[^/]+/send", "O17"), ("GET", r"/jobs", "O25"),
    ("GET", r"/jobs/[^/]+", "O26"), ("GET", r"/jobs/[^/]+/log", "O27"), ("GET", r"/results/[^/]+/preview", "O43"),
    ("GET", r"/plans/[^/]+", "plan"), ("POST", r"/plans/[^/]+/start", "start"), ("GET", r"/systems/[^/]+/setup", "setup"),
    ("GET", r"/systems/[^/]+/setup/changes", "changes"), ("GET", r"/systems/[^/]+/comparisons", "comparisons"))]


def word_of(asked: Seen) -> str | None:
    """The contract's word for this call, or this file's own for one that has nothing to do with sending."""
    return next((call for method, pattern, call in _ROUTES if method == asked.method and pattern.fullmatch(asked.path)), None)


def client(stand: LabStand) -> Callable[..., tuple[int, Any]]:
    """Calls of the stand-in itself, for the test that holds it to the real server."""
    import http.client

    def call(method: str, path: str, body: Any = None) -> tuple[int, Any]:
        conn = http.client.HTTPConnection("127.0.0.1", stand.port, timeout=30)
        try:
            conn.request(method, API + path, body=None if body is None else json.dumps(body), headers={"Authorization": f"Bearer {stand.token}"})
            reply = conn.getresponse()
            return reply.status, json.loads(reply.read())
        finally:
            conn.close()

    return call
