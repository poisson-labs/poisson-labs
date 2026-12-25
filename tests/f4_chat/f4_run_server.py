"""A stand-in local server for the chat's run screen, its stop and its setup review.

It answers, for one system, the calls the chat makes from `/plan` on: the results probe (O32's
list, empty), the plan (O20, O22), its start (O24), the jobs (O25, O26, O27), the stop (O28), the
setup file (O10, O12) and its changes (O13, O14, O15). Every request is kept with the moment it
came. A job's progress moves one step each time it is read, unless it is held; a held job stays
running until the test lets it go. Nothing here reaches beyond loopback.
"""

from __future__ import annotations

import copy
import http.server
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from f4_support import Box

SYSTEM = "cs-agents"
TOKEN = "a-made-up-token"
API = "/api/v1"
RUN_IT = "Run it? [y/N]"
STOP_ASK = "stop the run? it keeps what finished. [y/N]"
STOPPED = "Stopped. {k} of {n} conversations finished and are kept. There is no verdict."
NOT_THE_SYSTEMS = "{n} that were not the system's (rate limits, network), not counted as outcomes."
EXPIRED = "This plan is more than 24 hours old. Make it again."
NOT_FOUND = "There is no plan of that name on this machine."
#: The command a stand-in plan's run runs, as the plan names it.
RAN = "prove sweep --system cs-agents --episodes 10 --seed 7"
VERDICT_WORDS = ("worse", "safer", "trade", "no significant change", "too small to tell", "better")


def plan_document(name: str = "plan-1", **over: Any) -> dict[str, Any]:
    plan = {
        "schema": "poisson.api.plan/1", "name": name, "id": name, "kind": "baseline", "system": SYSTEM, "scenarios": None,
        "episodes": 10, "estimate_usd": "0.80", "cap_usd": "2.00", "ready": True, "not_ready": None,
        "sweep": {"design_mde": {"mde": 0.17}}, "made_by": "chat", "made_by_name": None, "job": None,
        "replaced_by": None, "expires_at": "2999-01-01T00:00:00Z", "created_at": "2026-12-10T09:00:00Z",
        "approve_with": {"command": f"poisson approve {name}", "url": f"http://127.0.0.1/{SYSTEM}/runs/{name}"},
        "ran": RAN,
    }
    plan.update(over)
    return plan


def change_document(number: int, *, alters: str = "meaning") -> dict[str, Any]:
    return {
        "schema": "poisson.api.setup_change/1", "id": f"change-{number}", "name": f"change-{number}", "alters": alters,
        "hunk": f"@@ -1,1 +1,2 @@\n [scenarios]\n+added_{number} = \"scenarios/added_{number}.md\"", "key": f"scenarios.added_{number}",
        "evidence": [{"cited": [f"scenarios/added_{number}.md:1"], "value": f"added_{number}"}],
        "created_at": f"2026-12-10T09:0{number}:00Z",
    }


@dataclass
class Seen:
    at: float
    method: str
    path: str
    query: str
    body: Any


class Stand:
    """The stand-in server. `plans` by name; `jobs` by name; `changes` pending in order."""

    def __init__(self, *, team: str | None = None) -> None:
        self.plans: dict[str, dict[str, Any]] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self.changes: list[dict[str, Any]] = []
        self.setup_text: str | None = None
        self.accepted_at: str | None = "2026-12-10T08:00:00Z"
        #: What an accept of one change is answered with, `(status, document)`, when the server
        #: refuses it; `None` to take it.
        self.accept_refused: tuple[int, dict[str, Any]] | None = None
        self.held: set[str] = set()
        self.step = 1
        self.priced = True
        self.failed_not_agent = 0
        self.seen: list[Seen] = []
        self.lock = threading.Lock()
        self.next_plan: dict[str, Any] | None = None
        #: Seconds the list of comparisons (what `/verdict` reads first) takes to answer, and when
        #: each such answer was sent.
        self.slow_comparisons = 0.0
        self.comparisons_answered: list[float] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _answer(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                body = json.loads(raw) if raw else None
                path, _, query = self.path.partition("?")
                with outer.lock:
                    outer.seen.append(Seen(time.monotonic(), self.command, path, query, body))
                    if path != API + "/health" and self.headers.get("Authorization") != f"Bearer {TOKEN}":
                        status, document = 401, {"error": "unauthorized", "reason": None, "sentence": "No token."}
                    else:
                        status, document = outer.route(self.command, path, query, body)
                data = json.dumps(document).encode("utf-8")
                self.send_response(status)
                if team is not None:
                    self.send_header("X-Poisson-Team", team)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = _answer

            def log_message(self, *args: Any) -> None:
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    # --- what the server holds ---------------------------------------------------------------------

    def plan(self, name: str = "plan-1", **over: Any) -> dict[str, Any]:
        self.plans[name] = plan_document(name, **over)
        return self.plans[name]

    def job(self, name: str = "job-1", *, plan: str = "plan-1", status: str = "running", done: int = 0, total: int = 10,
            held: bool = True) -> dict[str, Any]:
        self.jobs[name] = {
            "schema": "poisson.api.job/1", "name": name, "id": name, "system": SYSTEM, "kind": "baseline", "status": status,
            "started": {"by": {"id": "local", "name": None}, "client": "dashboard", "trigger": "manual", "plan": plan},
            "progress": {"episodes_done": done, "episodes_total": total, "spent_usd": None, "cap_usd": "2.00",
                         "failed_not_agent": 0, "eta_s": 150},
            "result": None, "stop_reason": None, "created_at": f"2026-12-10T09:{len(self.jobs):02d}:00Z",
        }
        if held:
            self.held.add(name)
        return self.jobs[name]

    def let_go(self, name: str = "job-1") -> None:
        with self.lock:
            self.held.discard(name)

    def finish(self, name: str = "job-1") -> None:
        with self.lock:
            self.held.discard(name)
            job = self.jobs[name]
            job["status"] = "done"
            job["progress"]["episodes_done"] = job["progress"]["episodes_total"]

    def _progressed(self, name: str) -> dict[str, Any]:
        job = self.jobs[name]
        progress = job["progress"]
        if job["status"] in ("queued", "running"):
            job["status"] = "running"
            total = progress["episodes_total"]
            progress["episodes_done"] = min(total, progress["episodes_done"] + self.step)
            progress["spent_usd"] = f"{0.08 * progress['episodes_done']:.2f}" if self.priced else None
            progress["failed_not_agent"] = self.failed_not_agent
            progress["eta_s"] = 15 * (total - progress["episodes_done"])
            if progress["episodes_done"] >= total and name not in self.held:
                job["status"] = "done"
                job["result"] = {"kind": "run", "name": f"run-of-{name}"}
            elif progress["episodes_done"] >= total:
                progress["episodes_done"] = total - 1
        return copy.deepcopy(job)

    # --- the routes ----------------------------------------------------------------------------------

    def _setup_document(self) -> dict[str, Any]:
        """The setup read as the server gives it: the file as it stands, and the digest of the
        file a person accepted. Here a file with an accept time is accepted as it stands."""
        import hashlib

        digest = hashlib.sha256((self.setup_text or "").encode("utf-8")).hexdigest()
        return {"schema": "poisson.api.setup/1", "text": self.setup_text, "sha256": digest, "accepted_at": self.accepted_at,
                "accepted_sha256": digest if self.accepted_at is not None else None}

    def route(self, method: str, path: str, query: str, body: Any) -> tuple[int, Any]:
        missing = (404, {"error": "not_found", "reason": None, "sentence": "There is no such thing here.", "next": None})
        if not path.startswith(API):
            return missing
        path = path[len(API):]
        parts = path.strip("/").split("/")
        system = f"/systems/{SYSTEM}"
        if path == "/health" and method == "GET":
            return 200, {"schema": "poisson.api.health/1", "ok": True, "started_at": "2026-01-01T00:00:00Z"}
        if path == f"{system}/comparisons" and method == "GET":
            if self.slow_comparisons:
                time.sleep(self.slow_comparisons)
            self.comparisons_answered.append(time.monotonic())
            return 200, {"items": [], "next_cursor": None}
        if path == f"{system}/plans" and method == "POST":
            plan = self.next_plan or plan_document(f"plan-{len(self.plans) + 1}", kind=(body or {}).get("kind", "baseline"))
            self.plans[plan["name"]] = plan
            self.next_plan = None
            return 201, copy.deepcopy(plan)
        if path == f"{system}/setup" and method == "GET":
            return 200, self._setup_document()
        if path == f"{system}/setup" and method == "PUT":
            self.setup_text = (body or {}).get("text")
            self.accepted_at = "2026-12-10T10:00:00Z"
            return 200, self._setup_document()
        if path == f"{system}/setup/changes" and method == "GET":
            return 200, {"items": copy.deepcopy(self.changes), "applied": [], "next_cursor": None}
        if len(parts) == 6 and parts[:4] == ["systems", SYSTEM, "setup", "changes"] and method == "POST":
            change = next((c for c in self.changes if c["id"] == parts[4]), None)
            if change is None:
                return missing
            if parts[5] == "accept" and self.accept_refused is not None:
                return self.accept_refused
            self.changes.remove(change)
            return 200, {**change, "status": "accepted" if parts[5] == "accept" else "skipped"}
        if len(parts) == 2 and parts[0] == "plans" and method == "GET":
            plan = self.plans.get(parts[1])
            if plan is None:
                return 404, {"error": "not_found", "reason": None, "sentence": NOT_FOUND, "next": "poisson, then /plan"}
            return 200, copy.deepcopy(plan)
        if len(parts) == 3 and parts[0] == "plans" and parts[2] == "start" and method == "POST":
            plan = self.plans.get(parts[1])
            if plan is None:
                return missing
            if plan.get("expires_at", "") < "2026":
                return 409, {"error": "refused", "reason": "expired", "sentence": EXPIRED, "next": None}
            name = f"job-{len(self.jobs) + 1}"
            self.job(name, plan=plan["name"], status="queued", total=plan.get("episodes") or 10, held=True)
            plan["job"] = name
            return 202, copy.deepcopy(self.jobs[name])
        if path == "/jobs" and method == "GET":
            return 200, {"items": [copy.deepcopy(j) for j in reversed(list(self.jobs.values()))], "next_cursor": None}
        if len(parts) == 2 and parts[0] == "jobs" and method == "GET":
            if parts[1] not in self.jobs:
                return missing
            return 200, self._progressed(parts[1])
        if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "log" and method == "GET":
            return 200, {"items": [{"n": 1, "line": "a made-up log line"}], "next_cursor": None}
        if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "stop" and method == "POST":
            job = self.jobs.get(parts[1])
            if job is None:
                return missing
            if job["status"] in ("done", "stopped", "failed"):
                return 409, {"error": "refused", "reason": "ended", "sentence": "This run has already ended.", "next": None}
            job["status"], job["stop_reason"] = "stopped", "person"
            self.held.discard(parts[1])
            return 200, copy.deepcopy(job)
        return missing

    # --- what was asked ------------------------------------------------------------------------------

    def asked(self, method: str, suffix: str) -> list[Seen]:
        with self.lock:
            return [s for s in self.seen if s.method == method and s.path.endswith(suffix)]

    def starts(self) -> list[Seen]:
        with self.lock:
            return [s for s in self.seen if s.method == "POST" and s.path.endswith("/start")]

    def stops(self) -> list[Seen]:
        with self.lock:
            return [s for s in self.seen if s.method == "POST" and s.path.endswith("/stop")]

    def writes(self) -> list[Seen]:
        with self.lock:
            return [s for s in self.seen if s.method in ("POST", "PUT") and "/setup" in s.path]

    def job_reads(self, name: str) -> list[float]:
        with self.lock:
            return [s.at for s in self.seen if s.method == "GET" and s.path == f"{API}/jobs/{name}"]

    def close(self) -> None:
        self.http.shutdown()
        self.http.server_close()


def home_for(box: Box, stand: Stand) -> Path:
    """The lab's home folder, pointing at the stand-in and naming the box's project as the
    system's folder."""
    home = box.root / "lab-home"
    (home / "systems").mkdir(parents=True, exist_ok=True)
    (home / "service.address").write_text(f"http://127.0.0.1:{stand.port}{API}\n", encoding="utf-8")
    (home / "service.token").write_text(TOKEN + "\n", encoding="utf-8")
    (home / "install").write_text("a-made-up-install\n", encoding="utf-8")
    (home / "systems" / f"{SYSTEM}.json").write_text(json.dumps({"folder": str(box.project)}), encoding="utf-8")
    return home


def env_for(box: Box, **more: str | None) -> dict[str, str | None]:
    return {"F4_WORDS": None, "POISSON_LAB_HOME": str(box.root / "lab-home"), "POISSON_TEAM": None, **more}


def squeezed(text: str) -> str:
    return " ".join(text.split())


def windows_while(term: Any, seconds: float, every: float = 0.1) -> list[list[str]]:
    """The terminal's window, read again and again for this long."""
    seen = []
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        term.quiet(idle=every, timeout=every * 2)
        seen.append(list(term.screen.window()))
    return seen


def running_rows(windows: list[list[str]]) -> list[tuple[int, str]]:
    return [(at, row) for window in windows for at, row in enumerate(window) if row.lstrip().startswith("running")]
