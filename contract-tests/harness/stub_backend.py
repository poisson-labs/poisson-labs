"""A stub backend, for the harness's own tests and nothing else.

It is not a backend: it serves a handful of calls, just enough to prove that the
loader interface, the fixture loading, `advance` and `restart` work, and that the
skips follow `limits`. It is never part of the installed package, and no product
code is here or comes from here.

Served: O1, O2, O3, O6, O7, O20, O22, O24, O25, O26, O28, O32. Everything else
answers 404 `not_in_this_version`.
"""

from __future__ import annotations

import http.server
import json
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

from poisson_contract_tests import CONTRACT, calls

SERVED = {"O1", "O2", "O3", "O6", "O7", "O20", "O22", "O24", "O25", "O26", "O28", "O32"}
ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"


def _utc(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _id(kind: str, n: int) -> str:
    digits = ""
    for _ in range(26):
        digits = ALPHABET[n % 32] + digits
        n //= 32
    return f"{kind}_{digits}"


class StubBackend:
    def __init__(self, fixture: Path, work: Path, environ: Mapping[str, str], limits: Mapping[str, int | None], kind: str):
        self.kind = kind
        self.limits = dict(limits)
        self.environ = dict(environ)
        self.root = Path(work) / "data"
        shutil.copytree(fixture, self.root, symlinks=True)           # the fixture, loaded
        self.manifest = json.loads((self.root / "fixture.json").read_text())
        self._start = datetime.strptime(self.manifest["clock"]["now"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        self._began = time.monotonic()
        self._advanced = 0.0
        self._healthy = True
        self.token = "stub-token-every-scope"
        self.tokens = {"without_approve": "stub-token-no-approve"} if (limits.get("tokens") or 2) > 1 else {}
        self._state = Path(work) / "stub-state.json"
        self._state.write_text(json.dumps({"plans": {}, "jobs": {}, "n": 0}))
        self._server: http.server.ThreadingHTTPServer | None = None
        self._port = 0
        self._serve()
        self.address = f"http://127.0.0.1:{self._port}/api/v1"

    # ---- the contract's five

    def restart(self) -> None:
        self._stop()
        self._serve()

    def advance(self, seconds: int) -> None:
        self._advanced += seconds

    def close(self) -> None:
        self._stop()

    # ---- what every loader gives since 1.3

    def session(self, role: str) -> tuple[str, str]:
        """The stub reads no session: a cookie of the right form, and the one person it has."""
        return f"stub_session={role}", "local"

    def unhealthy(self) -> None:
        self._healthy = False

    # ---- the stub's own

    def now(self) -> datetime:
        return self._start + timedelta(seconds=time.monotonic() - self._began + self._advanced)

    def _serve(self) -> None:
        backend = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def _answer(self, status: int, body: dict, headers: Mapping[str, str] | None = None) -> None:
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("X-Poisson-Contract", CONTRACT)
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)

            def _error(self, status: int, error: str, reason: str | None, sentence: str) -> None:
                self._answer(status, {"schema": "poisson.api.error/1", "error": error, "reason": reason,
                                      "sentence": sentence, "next": None})

            def _handle(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                path = self.path.split("?")[0]
                if not path.startswith("/api/v1"):
                    return self._error(404, "not_in_this_version", None, "This path is not a call of this version.")
                backend.handle(self, self.command, path[len("/api/v1"):], raw)

            do_GET = do_POST = do_PUT = do_DELETE = _handle

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", self._port), Handler)
        self._port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def _stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def _load(self) -> dict:
        return json.loads(self._state.read_text())

    def _save(self, state: dict) -> None:
        self._state.write_text(json.dumps(state))

    def _record(self, kind: str, name: str, n: int) -> dict:
        return {"id": _id(kind, n), "name": name, "tenant": "local", "install": self.manifest["install"],
                "by": {"id": "local", "name": None}, "created_at": _utc(self.now())}

    def handle(self, h: Any, method: str, path: str, raw: bytes) -> None:
        system = self.manifest["system"]["name"]
        if method == "GET" and path == "/health" and not self._healthy:
            return h._error(503, "unavailable", None, "A part this backend needs does not answer.")
        if method == "GET" and path == "/health":
            return h._answer(200, {"schema": "poisson.api.health/1", "ok": True, "started_at": _utc(self._start)})
        if method == "GET" and path == "/contract":
            return h._answer(200, {
                "schema": "poisson.api.contract/1", "contract": CONTRACT,
                "backend": {"name": "harness-stub", "version": "0"},
                "calls": [{"id": c.id, "method": c.method, "path": c.path, "kind": c.kind,
                           "served": c.id in SERVED, "max_bytes": None} for c in calls.ALL],
                "features": calls.FEATURES, "tools": [], "limits": self.limits})
        auth = h.headers.get("Authorization")
        if not auth:
            return h._error(401, "no_token", None, "This call needs a token.")
        token = auth.removeprefix("Bearer ")
        if token not in (self.token, *self.tokens.values()):
            return h._error(401, "bad_token", None, "This token maps to no tenant.")
        approve = token == self.token and h.headers.get("X-Poisson-Client") not in ("mcp", "runner")
        state = self._load()
        parts = path.strip("/").split("/")
        if method == "GET" and path == "/whoami":
            return h._answer(200, {"schema": "poisson.api.whoami/1", "tenant": "local", "signed_in": False,
                                   "by": {"id": "local", "name": None}})
        if method == "GET" and path == "/systems":
            return h._answer(200, self._list("system", [self._system()]))
        if method == "GET" and parts[:1] == ["systems"] and len(parts) == 2:
            if parts[1] != system:
                return h._error(404, "not_found", None, "No system of that name.")
            return h._answer(200, self._system())
        if method == "GET" and parts[:1] == ["systems"] and parts[2:] == ["comparisons"]:
            newest = sorted(self.manifest["prove"]["comparisons"], key=lambda c: c["created_at"], reverse=True)
            items = [{"schema": "poisson.api.comparison/1", **self._record("cmp", c["name"], i), "created_at": c["created_at"],
                      "verdict": c["verdict"] if c["read"] else None} for i, c in enumerate(newest)]
            return h._answer(200, self._list("comparison", items))
        if method == "POST" and parts[:1] == ["systems"] and parts[2:] == ["plans"]:
            state["n"] += 1
            name = f"{system}-compare-{100 + state['n']}"
            plan = {"schema": "poisson.api.plan/1", **self._record("pln", name, state["n"]), "system": system,
                    "expires_at": _utc(self.now() + timedelta(hours=24)),
                    "approve_with": {"command": f"poisson approve {name}", "url": f"http://127.0.0.1:{self._port}/plans/{name}"}}
            state["plans"][name] = plan
            self._save(state)
            return h._answer(201, plan)
        if parts[:1] == ["plans"] and len(parts) >= 2:
            plan = state["plans"].get(parts[1])
            if method == "POST" and parts[2:] == ["start"] and not approve:
                return h._error(403, "not_allowed", None, "This client or token may not start a plan.")
            if plan is None:
                return h._error(404, "not_found", None, "No plan of that name.")
            if method == "GET" and len(parts) == 2:
                return h._answer(200, plan)
            if method == "POST" and parts[2:] == ["start"]:
                if _utc(self.now()) > plan["expires_at"]:
                    return h._error(409, "refused", "expired", "This plan has expired.")
                state["n"] += 1
                job = {"schema": "poisson.api.job/1", **self._record("job", plan["name"], state["n"]), "system": system,
                       "kind": "compare", "status": "queued", "stop_reason": None}
                state["jobs"][job["name"]] = job
                self._save(state)
                return h._answer(202, job)
        if method == "GET" and path == "/jobs":
            return h._answer(200, self._list("job", list(state["jobs"].values())))
        if parts[:1] == ["jobs"] and len(parts) >= 2:
            if method == "POST" and parts[2:] == ["stop"] and not approve:
                return h._error(403, "not_allowed", None, "This client or token may not stop a job.")
            job = state["jobs"].get(parts[1])
            if job is None:
                return h._error(404, "not_found", None, "No job of that name.")
            if method == "POST" and parts[2:] == ["stop"]:
                job.update(status="stopped", stop_reason="person")
                self._save(state)
            return h._answer(200, job)
        return h._error(404, "not_in_this_version", None, "This path is not a call the stub serves.")

    def _system(self) -> dict:
        return {"schema": "poisson.api.system/1", **self._record("sys", self.manifest["system"]["name"], 1),
                "created_at": self.manifest["clock"]["now"], "state": "measured"}

    def _list(self, kind: str, items: list) -> dict:
        return {"schema": "poisson.api.list/1", "tenant": "local", "kind": kind, "items": items,
                "limit": 50, "next_cursor": None, "more_on_cloud": None}


class StubLoader:
    def __init__(self, kind: str = "local", tenants: int | None = 1, tokens: int | None = 1, name: str = "harness-stub"):
        self.name, self.kind = name, kind
        self.limits = {"tenants": tenants, "tokens": tokens, "checkout": True}
        self.started: list[StubBackend] = []

    def start(self, fixture: Path, work: Path, environ: Mapping[str, str]) -> StubBackend:
        backend = StubBackend(fixture, work, environ, self.limits, self.kind)
        self.started.append(backend)
        return backend


local = StubLoader("local")
full = StubLoader("full")
two_tokens = StubLoader("local", tenants=1, tokens=2)
unlimited = StubLoader("local", tenants=None, tokens=None)


class NotALoader:
    name = "broken"
    kind = "sideways"


class DriverWithoutScripts:
    """A client driver as they were before a driver had to state its scripts: refused before any test."""

    name, word = "old-driver", "cli"

    def session(self, world, script):
        raise NotImplementedError(script)
