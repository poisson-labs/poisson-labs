"""The throwaway backend's cloud half, for the planted checks of group F and nothing else.

`proof_backend.ProofBackend` serves the open calls. This adds, in contract shape and no deeper,
the cloud calls the changed group F tests use: the result store (C1, C2), the timeline and the
pull requests (C7, C14, C16's `GET`), consent (C20), the change runner's seven (C21) and the part
of Local Product's surface (C22) those tests reach. Like the core it can be told, by name, to do
one thing wrong (`PCT_PLANT`); `harness/proofs_full.py` lists the plants and what each proves.

    PCT_PLANT=end_any_lease pytest --pyargs poisson_contract_tests.tests -k test_FT31_ --contract-loader=proof_full:full

`PCT_SERVE`, when set, is a comma-separated list of the only cloud call ids it says it serves;
a plant named `not_served_<id>` takes one call away. It reads everything from the fixture folder
it is handed, so the same file runs under an older checkout of the package.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import io
import zipfile
import json
import os
import re
import threading
import time
import tomllib
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from poisson_contract_tests import calls
from poisson_contract_tests.fake import Seen, make_id
from poisson_contract_tests.fixture import parse_utc, utc

from proof_backend import BODY, MONEY, VERDICT_WORDS, ProofBackend, ProofLoader, money, planted

#: The cloud calls this backend has, by id. C16 is its `GET` alone; C9 stays reserved.
IMPLEMENTED = ("C1", "C2", "C7", "C14", "C16", "C20",
               "C21.1", "C21.2", "C21.3", "C21.4", "C21.5", "C21.6", "C21.7",
               "C22.1", "C22.2", "C22.3", "C22.5", "C22.6", "C22.7", "C22.8", "C22.9", "C22.10", "C22.11", "C22.12",
               "C22.13", "C22.14", "C22.15", "C22.16", "C22.17", "C22.19", "C22.20", "C22.21", "C22.22", "C22.23",
               "C22.24", "C22.25", "C22.26", "C22.32", "C22.36")
C1_MAX = 32 * 1024 * 1024  # what the core's `GET /contract` states for C1
BEAT_S = 6.0               # how long after a slot comes the scheduler starts its job
WORD = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
LOOSE_WORD = re.compile(r"^[a-z0-9_-]+$")
SCHEDULER, RUNNER, ACTION = ({"id": w, "name": None} for w in ("scheduler", "runner", "action"))
KINDS = ("manual", "ci", "cron", "change")
SWITCHES = ("results_for_training", "content_for_training")
STARTERS = ("person", "scheduler", "runner", "action")
ENDED = ("whole", "stopped", "lost", "spoiled")

SETTINGS = ["q", "power", "accepted_change", "arm_ceiling_usd", "price_per_episode_usd", "pairs", "quiet_s", "longest_wait_s",
            "interim", "lease_hours", "project", "environment", "enabled", "kinds", "config_nodes", "approximate_within_s",
            "min_runs", "scenarios", "events", "poll_every_s", "poll_timeout_s", "source_wait_s", "sources"]
S_TEXT = {"q", "power", "accepted_change", "environment"}
S_MONEY = {"arm_ceiling_usd", "price_per_episode_usd"}
S_WHOLE = {"pairs", "quiet_s", "longest_wait_s", "lease_hours", "approximate_within_s", "min_runs", "poll_every_s",
           "poll_timeout_s", "source_wait_s"}
S_BOOL = {"interim", "enabled"}
S_LIST = {"kinds", "config_nodes", "scenarios", "events"}
DURATIONS = ("quiet_s", "longest_wait_s", "approximate_within_s", "poll_every_s", "poll_timeout_s", "source_wait_s")
DECIMALS = ("q", "power", "accepted_change")
PROJECT_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")  # a slug: words joined by single hyphens
LOOSE_NAME = re.compile(r"^[a-z0-9_-]+$")  # a looser pattern: underscores, and dashes anywhere
PLAIN_DECIMAL = re.compile(r"^[0-9]+(\.[0-9]+)?$")  # digits with at most one point; no sign, no exponent
TRIGGER_KEYS = ["kind", "by", "started_at", "schedule", "pr", "change_set"]

OUTCOME_KEYS = ["schema", "change_set", "try", "attempt", "interim", "trigger", "receipt", "arms", "attribution", "gate",
                "candidates", "sentence", "counts", "report", "red", "not_checked", "gaps", "stage_refusals"]
REASONS = {  # C21.6's eleven, whether each blocks, its sentence
    "nothing_to_test": (False, "Change set {set} had nothing to test, so nothing ran."),
    "no_before_point": (True, "Change set {set} was not checked: no baseline has been stated for this project."),
    "no_events": (True, "Change set {set} was not checked: the settings name no event with a declared kind."),
    "no_scenarios": (True, "Change set {set} was not checked: there is no scenario to run."),
    "plan_refused": (True, "Change set {set} was not checked: its arms could not be planned ({detail})."),
    "not_plannable": (True, "Change set {set} was not checked: this kind of change cannot be planned yet."),
    "instrument_error": (True, "Change set {set} was not checked: something failed before the gate was read ({detail})."),
    "arm_lost": (True, "Change set {set} was not checked: an arm of its gate did not finish. What it spent counts."),
    "arm_spoiled": (True, "Change set {set} was not checked: the model under an arm of its gate changed during the run."),
    "arm_stopped": (True, "Change set {set} was not checked: an arm of its gate stopped at its ceiling ({detail}). What it spent counts."),
    "statistics_refused": (True, "Change set {set} was not checked: the statistics refused it ({detail})."),
}
OWN_SENTENCES = {
    "no_trigger_cap": "Change set {set} was not run: the change trigger has no cap.",
    "no_estimate": "Change set {set} was not run: there is no price to estimate it from.",
    "trigger_cap": "Change set {set} was not run: its estimate of ${estimate} is more than the ${left} left of this month's change cap.",
    "trigger_cap_lease": "Change set {set} stopped before an arm started: nothing was left of this month's change cap.",
    "cap": "Change set {set} was not run: its estimate of ${estimate} is more than the ${left} left under the workspace's cap.",
}
#: C22's three refusal sentences, fixed text.
NO_TRIGGER_CAP = "Triggers not turned on: there's no spending cap for change runs yet. Set a change cap first, then turn triggers on."
INVALID_NAME = ("Project not created: \"{name}\" isn't a valid project name. Use lowercase letters and numbers joined by single "
                "hyphens, such as cs-agents.")
#: The rule each field's refusal copies from the change runner's own check.
RULES = {**{f: "It must be a whole number of seconds above 0." for f in ("quiet_s", "longest_wait_s", "approximate_within_s",
                                                                        "poll_every_s", "poll_timeout_s", "source_wait_s")},
         "pairs": "It must be a whole number of 1 or more.", "min_runs": "It must be a whole number of 0 or more.",
         "lease_hours": "It must be a whole number of hours of 1 or more.",
         "events": "Each event needs a name and a kind of failure or success.",
         **{f: "It must be plain decimal text, digits with one point between them." for f in ("q", "power", "accepted_change")}}
#: the one `pr` shape, and the three keys a reported check cannot go without.
PR_NEEDS = ("number", "branch", "commit")
#: Local Product's `POST`s that create a record.
C22_CREATING = ("C22.3", "C22.8", "C22.10", "C22.15", "C22.23")
RESULT_TOP = {"schema", "id", "kind", "name", "created_at", "install", "tool_names", "versions", "system", "job", "runs",
              "comparison", "setup", "receipt", "consent"}
RESULT_RUN = {"name", "role", "mode", "model", "pinned_date", "started_by", "hunt", "manifest", "tally", "capture", "rows", "where"}
RESULT_ROW = {"row", "config_hash", "config", "replicate_index", "seed", "outcome", "t", "horizon", "tools_called", "span_kinds",
              "rule", "error_type", "cost_usd", "calls", "tokens", "condition", "failure", "selection"}

# The body fields each cloud call here knows; the core refuses any other. The runner's
# six are checked in their own handlers, after the canonical key is.
BODY.update({
    "C2": {"ids"}, "C20": {"switch", "value", "by", "run", "row", "content"},
    "C22.3": {"name", "repo", "type", "deps", "build"}, "C22.6": {"usd", "by"}, "C22.7": set(SETTINGS) | {"by"},
    "C22.8": {"id", "repo", "watch_from", "log_oldest_at"}, "C22.9": {"enabled", "cron", "label", "by"}, "C22.10": {"at"},
    "C22.12": {"kind", "url_env", "on_triggers", "report_base_url", "by"}, "C22.14": set(),
    "C22.15": {"schema", "trigger", "result_file", "cost_usd"}, "C22.21": {"usd", "by"}, "C22.23": {"row"},
    "C22.26": {"lease", "by"}, "C22.32": {"text", "by", "write_repo", "force", "defer_adapters"},
})


def is_money(value: Any) -> bool:
    return type(value) is str and bool(MONEY.match(value))


def whole(value: Any) -> bool:
    return type(value) is int


class FullBackend(ProofBackend):
    """The throwaway backend as a full one: the open calls, and the cloud calls of `IMPLEMENTED`."""

    kind = "full"

    # ---- set up, the clock, the scheduler

    def started(self) -> None:
        fx = self.fx
        caps = tomllib.loads((self.root / "caps.toml").read_text())
        self.tenant_cap: str | None = caps.get("tenant", {}).get("usd")
        self._setup_cap: str | None = caps.get("setup", {}).get("sweep_cap_usd")
        self._file_caps = {name: {k: dict(v) for k, v in p.get("triggers", {}).items()} for name, p in caps.get("projects", {}).items()}
        prices = tomllib.loads((self.root / "prices.toml").read_text())
        self.prices = {"version": prices.get("version"), "rows": [dict(r) for r in prices.get("rows", [])]}
        self._ps: dict[str, dict] = {}
        self.typed: dict[str, str] = {}
        self.results: dict[str, dict] = {}
        self.consents: list[dict] = []
        self.check_names: list[str] = []
        self.pull_requests: dict[str, dict] = {}
        self.refused_checks: list[dict] = []
        planted_rows = self.root / "audits" / "ci.jsonl"
        if planted_rows.is_file():
            for n, line in enumerate(l for l in planted_rows.read_text().splitlines() if l.strip()):
                row = json.loads(line)
                self.refused_checks.append({"id": make_id("aud", "ci", line), "name": f"{fx.project}-check-refused-{n + 1}",
                                            "created_at": row.get("ts"), **{k: v for k, v in row.items() if k != "ts"}})
        if planted("c22_list_ignores_limit"):
            self.refused_checks += [{"id": make_id("aud", "ci", "made-up", str(n)), "name": f"{fx.project}-check-refused-9{n}",
                                     "created_at": utc(fx.now - timedelta(days=n + 1)), "refused": "trigger_cap",
                                     "sentence": f"Pull request 9{n} was not checked: nothing was left of this month's pull-request cap.",
                                     "estimate_usd": "1.00", "remaining_usd": "0.00", "cap_usd": "1.00"} for n in range(3)]
        # the runner's
        self.tries: dict[tuple, dict] = {}
        self.rkeys: dict[str, tuple] = {}
        self.leases: dict[str, dict] = {}
        self.slot: str | None = None
        self.rruns: dict[str, dict] = {}
        self.gateway: dict[str, str] = {}
        self.refusals: dict[str, dict] = {}
        self.filed: dict[str, dict] = {}
        self.change_rows: dict[tuple, dict] = {}
        self.cron_rows: list[dict] = []
        self.alert_keys: set = set()
        self._content_refusals = 0
        # the scheduler
        self._ticked = self.now()
        self._pending: list[tuple[datetime, float]] = []
        self._closed = threading.Event()
        threading.Thread(target=self._beat, daemon=True).start()

    def _beat(self) -> None:
        while not self._closed.wait(0.2):
            with self._lock:
                try:
                    self._tick()
                except Exception:  # a throwaway scheduler never takes the server down
                    pass

    def close(self) -> None:
        self._closed.set()
        super().close()

    def advance(self, seconds: int) -> None:
        """Move the clock. A slot the move passes was never come to while the server ran: it is
        recorded as missed and never run."""
        with self._lock:
            self._tick()
            before = self.now()
            self._advanced += seconds
            after = self.now()
            for name, ps in self._ps.items():
                for slot in self._slots(ps["schedule"], before, after):
                    self.cron_row(name, utc(slot), "missed")
            self._ticked = after

    def _tick(self) -> None:
        now = self.now()
        name = self.fx.project
        ps = self._ps.get(name)
        if ps is not None:
            for slot in self._slots(ps["schedule"], self._ticked, now):
                self._pending.append((slot, time.monotonic() + BEAT_S))
        self._ticked = now
        for entry in list(self._pending):
            if time.monotonic() >= entry[1]:
                self._pending.remove(entry)
                self._run_slot(name, entry[0])

    @staticmethod
    def _cron(text: Any) -> list[set[int] | None] | None:
        """A five-field cron expression, each field `*`, `*/n`, or numbers joined by commas."""
        parts = text.split() if isinstance(text, str) else []
        if len(parts) != 5:
            return None
        out: list[set[int] | None] = []
        for part, (low, high) in zip(parts, ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))):
            if part == "*":
                out.append(None)
            elif re.fullmatch(r"\*/[0-9]+", part) and int(part[2:]) > 0:
                out.append(set(range(low, high + 1, int(part[2:]))))
            elif re.fullmatch(r"[0-9]+(,[0-9]+)*", part) and all(low <= int(n) <= high for n in part.split(",")):
                out.append({int(n) for n in part.split(",")})
            else:
                return None
        return out

    def _slots(self, schedule: dict, after: datetime, until: datetime) -> list[datetime]:
        """The schedule's slots later than `after` and no later than `until`."""
        fields = self._cron(schedule.get("cron")) if schedule.get("enabled") else None
        if fields is None:
            return []
        out, t = [], after.replace(second=0, microsecond=0) + timedelta(minutes=1)
        while t <= until and len(out) < 5000:
            values = (t.minute, t.hour, t.day, t.month, (t.weekday() + 1) % 7)
            if all(f is None or v in f or (i == 4 and v == 0 and 7 in f) for i, (f, v) in enumerate(zip(fields, values))):
                out.append(t)
            t += timedelta(minutes=1)
        return out

    def _run_slot(self, name: str, slot: datetime) -> None:
        """A slot came while the server ran: start its job, as the scheduler."""
        ps, key = self.ps(name), utc(slot)
        if key in ps["slots"]:
            return
        left = self.trigger_remaining(name, "cron")
        if left is None or left <= 0:
            self.cron_row(name, key, "refused", refused="trigger_cap",
                          sentence="The scheduled run was not started: nothing was left of this month's schedule cap.")
            return
        nobody = Seen("POST", "/scheduler", {}, {}, b"", None)
        _, _, plan = self._O20(nobody, {}, {"kind": "compare", "scenarios": self.fx.scenarios[:1], "cap_usd": money(left)})
        started = self.start_job(nobody, plan, "compare", plan["scenarios"])
        job = self.jobs[started["name"]]
        job["by"] = dict(SCHEDULER)
        job["started"] = {**job["started"], "by": dict(SCHEDULER), "client": None, "trigger": "cron"}
        ps["slots"][key] = "run"
        self.cron_row(name, key, "run", job=job["name"])

    def cron_row(self, name: str, slot: str, status: str, **more: Any) -> None:
        self.cron_rows.append({"id": self.next_id("aud"), "name": None, "created_at": self.stamp(), "project": name,
                               "slot": slot, "status": status, **more})

    # ---- serving: C1's limit is held before the body is read into memory

    def _serve(self) -> None:
        backend = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _any(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                over = backend.over_limit(self.command, self.path, length)
                if over:
                    left = length
                    while left > 0:
                        chunk = self.rfile.read(min(left, 1 << 20))
                        if not chunk:
                            break
                        left -= len(chunk)
                    status, ctype, extra = 413, "application/json", {}
                    body = json.dumps(backend._error(413, "too_large", f"A result is at most {C1_MAX} bytes.")[2]).encode()
                else:
                    raw = self.rfile.read(length)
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

    def over_limit(self, method: str, target: str, length: int) -> bool:
        path = urllib.parse.urlsplit(target).path
        return (method == "POST" and path == "/api/v1/results" and length > C1_MAX
                and self.is_served(calls.one("C1")) and not planted("c1_no_size_limit"))

    def is_served(self, call: calls.Call) -> bool:
        if call.state == "open":
            return super().is_served(call)
        if call.id not in IMPLEMENTED or (call.id == "C16" and call.method == "POST") or planted("not_served_" + call.id):
            return False
        only = {i for i in os.environ.get("PCT_SERVE", "").split(",") if i}
        return call.id in only if only else True

    def ignores_unknown(self, call: calls.Call) -> bool:
        return planted("c22_ignores_unknown") and call.id == "C22.1"

    # ---- projects

    def ps(self, name: str) -> dict:
        """What this backend keeps for one project."""
        if name not in self._ps:
            self._ps[name] = {"caps": {k: dict(v) for k, v in self._file_caps.get(name, {}).items()}, "settings": {}, "sources": {},
                              "clones": [], "alerts": None, "slots": {}, "counts": {}, "reported": Decimal(0),
                              "schedule": {"enabled": False, "cron": None, "label": None, "by": None}}
        return self._ps[name]

    def with_project(self, system: dict) -> dict:
        """A system names the project it belongs to in `project`, `{id, name}` (O6, since 1.1 final)."""
        name = system["name"]
        named: Any = {"id": make_id("prj", name), "name": name}
        if planted("system_project_named_otherwise"):
            named["name"] = name.title()  # the right id, and a name C22.1 does not list it under
        if planted("system_project_is_null"):
            named = None  # as the local server answers, which has no projects
        if planted("system_project_as_id"):
            named = named["id"]
        if planted("system_project_as_name"):
            named = name
        if planted("system_names_another_project"):
            named = {"id": make_id("prj", "cs-archive"), "name": "cs-archive"}
        return dict(system) if planted("system_names_no_project") else {**system, "project": named}


    def project_record(self, system: dict) -> dict:
        name = system["name"]
        ps = self.ps(name)
        kinds = ["baseline", "run", "comparison"] + ([] if planted("no_attribution_result_kind") else ["attribution"])
        record = {"schema": "poisson.api.project/1", "id": make_id("prj", name), "name": name, "tenant": system["tenant"],
                  "install": system["install"], "by": system["by"], "created_at": system["created_at"],
                  "type": self.fx.manifest["project"].get("type", "agent"), "onboarding_flow": "agent", "result_kinds": kinds,
                  "schedule": dict(ps["schedule"]), "triggers": {k: ps["caps"].get(k, {}).get("usd") for k in KINDS},
                  "alerts": self.alerts_doc(name), "hud": {"label": name}}
        if planted("c22_record_lacks_by"):
            del record["by"]
        if planted("c22_bad_id"):
            record["id"] = "project-1"
        if planted("project_shares_system_id"):
            record["id"] = system["id"]  # what FT47 asked before contract 1.1 final: one id for both
        if planted("typed_name_kept") and name in self.typed:
            record["name"] = self.typed[name]  # the name a person typed, answered as the project's name
        return record

    def all_projects(self) -> list[dict]:
        found = self.newest([self.project_record(s) for s in self.all_systems()])
        if planted("c22_oldest_first"):
            older = {**found[-1], "id": make_id("prj", "cs-archive"), "name": "cs-archive",
                     "created_at": utc(parse_utc(found[-1]["created_at"]) - timedelta(days=30))}
            found = (found + [older])[::-1]
        return found

    def project(self, ref: Any) -> dict | None:
        return next((p for p in self.all_projects() if ref in (p["name"], p["id"])), None)

    def named(self, m: dict) -> str | None:
        found = self.project(m.get("project"))
        return found["name"] if found else None

    def keyless(self, s: Seen) -> tuple | None:
        """A C22 `POST` that creates a record carries an `Idempotency-Key`, or makes nothing."""
        if s.call is not None and s.call.id in C22_CREATING and s.method == "POST" and not s.headers.get("idempotency-key"):
            return self.bad("A call that makes a record carries an Idempotency-Key.")
        return None

    def _C22_1(self, s, m, b):
        return self._list("project", self.all_projects())

    def _C22_2(self, s, m, b):
        found = self.project(m["project"])
        if found is None:
            if planted("c22_error_lacks_next"):
                return 404, "application/json", {"schema": "poisson.api.error/1", "error": "not_found", "reason": None,
                                                 "sentence": "No record of that name or id."}
            return self._not_found()
        if planted("project_titled_by_id") and m["project"] == found["id"]:
            found = {**found, "name": found["name"].title()}
        if planted("c22_id_differs") and m["project"] == found["id"]:
            found = {**found, "hud": {"label": found["name"], "fetched_by": "id"}}
        if planted("c22_schema_not_first"):
            found = {"name": found["name"], **found}
        return found

    def _C22_3(self, s, m, b):
        b = b or {}
        if self.keyless(s):
            return self.keyless(s)
        if b.get("type") not in ("agent", "robotics", "rl"):
            return self.bad("A project's type is agent, robotics or rl.", "invalid_type")
        name = b.get("name")
        pattern = LOOSE_NAME if planted("name_pattern_loose") else PROJECT_NAME
        taken = planted("typed_name_kept") or planted("typed_name_slugged")
        if not (isinstance(name, str) and pattern.match(name)) and not taken:
            if planted("invalid_name_registered"):
                self._O8(s, m, {"dir": b.get("repo")})
            if planted("invalid_name_as_unknown_field"):
                return self._error(400, "unknown_field", "This version does not know that name.")
            return self.bad(INVALID_NAME.format(name=name), None if planted("invalid_name_unreasoned") else "invalid_name")
        if planted("every_name_refused"):
            return self.bad("A project's `name` is its slug.", "invalid_name")
        answer = self._O8(s, m, {"dir": b.get("repo")})
        if answer[0] != 201:
            return answer
        if isinstance(name, str):
            self.typed[answer[2]["name"]] = name  # `typed_name_kept` answers it as the project's name; else it is dropped
        return 201, "application/json", {**self.project_record(answer[2]), "job": None}

    # ---- money, from the ledger and the caps as found

    def lines(self) -> list[dict]:
        return [json.loads(l) for l in (self.root / "ledger.jsonl").read_text().splitlines() if l.strip()]

    def in_month(self, line: dict) -> bool:
        if planted("ledger_all_time"):
            return True
        now, at = self.now(), parse_utc(line["ts"])
        return (at.year, at.month) == (now.year, now.month)

    def month_total(self) -> Decimal:
        return sum((Decimal(l["cost_usd"]) for l in self.lines() if self.in_month(l)), Decimal(0))

    def spent(self, name: str, kind: str) -> tuple[Decimal, int]:
        """A trigger's spend in the month, and how many gateway runs it counts."""
        registered = {g for g, rid in self.gateway.items() if self.rruns[rid]["_project"] == name}
        lines = [l for l in self.lines() if l["project"] == name and self.in_month(l) and l["run"]
                 and (l["run"] in registered if kind == "change" else l["trigger"] == kind)]
        return sum((Decimal(l["cost_usd"]) for l in lines), Decimal(0)), len({l["run"] for l in lines})

    def sweep_cap(self) -> Decimal | None:
        value = self._setup_cap
        if planted("sweep_cap_from_setup_file"):
            value = tomllib.loads(self.setup_file().read_text()).get("cap", {}).get("usd")  # 1.1.7: `[cap] usd`, was `[sweep] cap_usd`
        return Decimal(str(value)) if value is not None else None

    def cap_of_all(self) -> Decimal | None:
        """The smaller of the tenant's cap and the setup's."""
        caps = [c for c in (Decimal(self.tenant_cap) if self.tenant_cap is not None else None, self.sweep_cap()) if c is not None]
        return min(caps) if caps else None

    def tenant_left(self) -> Decimal | None:
        cap = self.cap_of_all()
        return max(cap - self.month_total(), Decimal(0)) if cap is not None else None

    def trigger_remaining(self, name: str, kind: str) -> Decimal | None:
        cap = self.ps(name)["caps"].get(kind, {}).get("usd")
        if cap is None:
            return None
        reported = self.ps(name)["reported"] if kind == "ci" else Decimal(0)
        return max(Decimal(cap) - self.spent(name, kind)[0] - reported, Decimal(0))

    def _C22_5(self, s, m, b):
        name = self.named(m)
        if name is None:
            return self._not_found()
        ps, out = self.ps(name), {}
        for kind in KINDS:
            cap = ps["caps"].get(kind, {})
            spent, runs = self.spent(name, kind)
            left = self.trigger_remaining(name, kind)
            refused = len([r for r in self.audit_rows(name, kind) if r.get("refused") or r.get("status") == "refused"])
            out[kind] = {"cap_usd": cap.get("usd"), "since": cap.get("since"), "spent_usd": money(spent),
                         "reported_usd": money(ps["reported"]) if kind == "ci" else None,
                         "remaining_usd": money(left) if left is not None else None, "runs_counted": runs, "refused": refused}
        return {"schema": "poisson.api.triggers/1", "project": name, "triggers": out}

    def _C22_6(self, s, m, b):
        name, kind, b = self.named(m), m["trigger"], b or {}
        if name is None or kind not in KINDS:
            return self._not_found()
        if kind == "manual" and not planted("manual_cap_set"):
            return self.refused("no_cap_on_manual", "The manual trigger takes no cap.")
        if not is_money(b.get("usd")) or Decimal(b["usd"]) <= 0:
            return self.bad("`usd` is a money string above zero.")
        now = self.now()
        since = self.ps(name)["caps"].get(kind, {}).get("since") or utc(now.replace(day=1, hour=0, minute=0, second=0))
        self.ps(name)["caps"][kind] = {"usd": b["usd"], "since": since}
        return {"schema": "poisson.api.trigger_cap/1", "project": name, "trigger": kind, "cap_usd": b["usd"], "since": since,
                "by": {"id": "local", "name": b.get("by")}}

    def _C22_20(self, s, m, b):
        return {"schema": "poisson.api.cap/1", "usd": self.tenant_cap}

    def _C22_21(self, s, m, b):
        usd = (b or {}).get("usd")
        zero_taken = planted("cap_zero_ok") and usd == "0.00"
        if not is_money(usd) or (Decimal(usd) <= 0 and not zero_taken):
            return self.bad("`usd` is a money string above zero.")
        self.tenant_cap = usd
        return self._C22_20(s, m, b)

    def _C22_22(self, s, m, b):
        return {"schema": "poisson.api.prices/1", "version": self.prices["version"], "rows": [dict(r) for r in self.prices["rows"]]}

    def _C22_23(self, s, m, b):
        if self.keyless(s):
            return self.keyless(s)
        row = (b or {}).get("row")
        if not isinstance(row, dict) or set(row) != {"name", "provider", "input_usd", "output_usd"} \
                or not all(isinstance(row[k], str) and row[k] for k in ("name", "provider")) \
                or not all(is_money(row[k]) for k in ("input_usd", "output_usd")):
            return self.bad("A price row is a name, a provider and two money strings.")
        self.prices["rows"].append(dict(row))
        return 201, "application/json", self._C22_22(s, m, b)

    def _C22_24(self, s, m, b):
        held = self.leases.get(self.slot or "")
        return {"schema": "poisson.api.ledger/1", "total_usd": money(self.month_total()),
                "ceiling_usd": held["usd"] if held else None, "lines": len([l for l in self.lines() if self.in_month(l)])}

    # ---- the orchestrator's settings and the clone registry (C22.7, C22.8, C21.7)

    def settings_view(self, name: str) -> dict:
        ps = self.ps(name)
        view = {f: ps["settings"].get(f) for f in SETTINGS}
        view.update(project=name.title() if planted("settings_project_titled") else name,
                    enabled=bool(ps["settings"].get("enabled", False)),
                    lease_hours=ps["settings"].get("lease_hours", 12),
                    sources=[{"name": n, "watch_from": at} for n, at in ps["sources"].items()])
        if planted("settings_default_q") and "q" not in ps["settings"]:
            view["q"] = "0.05"
        return view

    def settings_refusal(self, b: dict, merged: dict) -> tuple[str, str] | None:
        """What the orchestrator's own settings would refuse: the
        field and the sentence, or None. `merged` is the settings as the `PUT` would leave them, since a
        `PUT` keeps what it leaves out."""
        least = 1 if planted("settings_duration_one_refused") else 0

        def said(field: str, value: Any) -> str:
            # "Trigger settings not saved: {field} can't be {value}. {rule}"
            text = value if isinstance(value, str) else json.dumps(value) if isinstance(value, (list, dict)) else str(value)
            return f"Trigger settings not saved: {field} can't be {text}. {RULES[field]}"

        for field in DURATIONS:
            if b.get(field) is not None and not whole(b[field]):
                return field, said(field, b[field])
            if b.get(field) is not None and b[field] <= least and not planted("settings_zero_duration"):
                return field, said(field, b[field])
        quiet, longest = merged.get("quiet_s"), merged.get("longest_wait_s")
        if ("quiet_s" in b or "longest_wait_s" in b) and quiet is not None and longest is not None and longest < quiet \
                and not planted("settings_wait_shorter_than_quiet") \
                and not (planted("settings_wait_judged_in_one_put") and not ("quiet_s" in b and "longest_wait_s" in b)):
            if planted("settings_wait_names_the_field_sent") and "longest_wait_s" not in b:
                return "quiet_s", "`quiet_s` is not longer than `longest_wait_s`."
            return "longest_wait_s", (f"Trigger settings not saved: quiet_s of {quiet} is longer than longest_wait_s of {longest}. "
                                      "Raise the longest wait or shorten the quiet time.")
        if b.get("pairs") is not None and b["pairs"] < 1 and not planted("settings_pairs_zero"):
            return "pairs", said("pairs", b["pairs"])
        if b.get("min_runs") is not None and b["min_runs"] < 0 and not planted("settings_min_runs_negative"):
            return "min_runs", said("min_runs", b["min_runs"])
        if b.get("events") is not None and not planted("settings_any_event_kind") \
                and not all(isinstance(e, dict) and e.get("kind") in ("failure", "success") for e in b["events"]):
            return "events", said("events", b["events"])
        for field in DECIMALS:
            if b.get(field) is None:
                continue
            if planted("settings_any_decimal_text"):
                try:
                    Decimal(b[field])
                    continue
                except ArithmeticError:
                    pass
            if not PLAIN_DECIMAL.match(b[field]):
                return field, said(field, b[field])
        if b.get("lease_hours") is not None and b["lease_hours"] < 1 and not planted("settings_lease_hours_zero"):
            return "lease_hours", said("lease_hours", b["lease_hours"])
        return None

    def _C22_7(self, s, m, b):
        name = self.named(m)
        if name is None:
            return self._not_found()
        if s.method == "PUT":
            b = dict(b or {})
            who = b.pop("by", None)
            ps = self.ps(name)
            if (not isinstance(who, str) or not who) and not planted("settings_by_optional"):
                if planted("settings_by_refused_after_write"):
                    ps["settings"].update({k: v for k, v in b.items() if k not in ("project", "sources")})
                return self.bad("A change of settings names who made it.", "by")
            for field, value in b.items():
                if field in DURATIONS and type(value) in (float, Decimal):
                    if planted("settings_fraction_taken"):
                        b[field] = value = int(value)
                    elif planted("settings_fraction_unreasoned"):
                        return self.bad(f"`{field}` is not of its type.")  # as before 1.1 final: 400, and no reason
                    else:
                        continue  # judged with what the runner could not use, below: `invalid_<field>`
                good = value is None and field not in S_BOOL and field != "sources" \
                    or (field in S_TEXT and isinstance(value, str)) or (field in S_MONEY and is_money(value)) \
                    or (field in S_WHOLE and whole(value)) or (field in S_BOOL and type(value) is bool) \
                    or (field in S_LIST and isinstance(value, list)) or (field == "project" and value == name) \
                    or (field == "sources" and isinstance(value, list)
                        and all(isinstance(x, dict) and WORD.match(str(x.get("name"))) and set(x) <= {"name", "watch_from"} for x in value))
                if not good:
                    return self.bad(f"`{field}` is not of its type.")
            b.pop("project", None)
            fields_ = {k: v for k, v in b.items() if k != "sources"}
            merged = {**ps["settings"], **fields_}
            problem = self.settings_refusal(fields_, merged)
            if problem is not None:
                if planted("settings_refused_but_written"):
                    ps["settings"].update(fields_)
                reason = problem[0] if planted("settings_reason_is_the_field") else "invalid_" + problem[0]
                if planted("settings_sentence_unnamed"):
                    return self.bad("The settings cannot be taken.", reason)
                return self.bad("The settings cannot be taken." if planted("settings_refusal_unnamed") else problem[1],
                                None if planted("settings_refusal_unnamed") else reason)
            capped = ps["caps"].get("change", {}).get("usd") is not None
            turned_on = merged.get("enabled") is True and not planted("enabled_without_cap")
            if not capped and (turned_on or (planted("no_cap_refuses_every_put") and fields_)):
                # 409 `refused`, `no_trigger_cap`, the cap command in `next`, nothing changed
                if planted("enabled_refused_rest_written"):
                    ps["settings"].update({k: v for k, v in fields_.items() if k != "enabled"})
                sentence = NO_TRIGGER_CAP
                if planted("enabled_refused_as_400"):
                    return self.bad(sentence, "no_trigger_cap")
                return self.refused("no_trigger_cap", sentence, None if planted("enabled_refusal_no_next")
                                    else f"poisson trigger cap set {name} --trigger change --usd <amount>")
            if "sources" in b:
                now = self.stamp()
                ps["sources"] = {x["name"]: ps["sources"].get(x["name"], now) for x in b.pop("sources")}
            if planted("settings_torn_put") and len(b) == 2:
                (k1, v1), (k2, v2) = b.items()
                ps["settings"][k1] = v1
                self._lock.release()  # one field is written; the other waits, and a read may come between
                try:
                    time.sleep(0.05)
                finally:
                    self._lock.acquire()
                ps["settings"][k2] = v2
            else:
                ps["settings"].update(b)
        return {"schema": "poisson.api.change_settings/1", "settings": self.settings_view(name)}

    def _C22_8(self, s, m, b):
        name = self.named(m)
        if name is None:
            return self._not_found()
        ps = self.ps(name)
        if s.method == "POST" and self.keyless(s):
            return self.keyless(s)
        if s.method == "POST":
            b = b or {}
            at = b.get("watch_from") or self.stamp()
            if not isinstance(b.get("id"), str) or not isinstance(b.get("repo"), str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", str(at)):
                return self.bad("A clone is an id, a declared repo and a time in UTC.")
            if b.get("log_oldest_at") and at < b["log_oldest_at"]:
                return self.refused("watch_from_before_log", "A clone is not watched from before its log's oldest entry.")
            entry = {"id": b["id"], "repo": b["repo"], "watch_from": at}
            ps["clones"] = [c for c in ps["clones"] if c["id"] != b["id"]] + [entry]
            return 201, "application/json", {"schema": "poisson.api.clone/1", **entry}
        return {"schema": "poisson.api.clones/1", "clones": [dict(c) for c in ps["clones"]]}

    def _C21_7(self, s, m, b):
        found = self.project(s.query.get("project")) if "project" in s.query else None
        if "project" not in s.query:
            return self.bad("The settings read names a project.")
        if found is None:
            return self._not_found()
        name = found["name"]
        settings, clones = self.settings_view(name), [dict(c) for c in self.ps(name)["clones"]]
        version = hashlib.sha256(json.dumps([settings, clones], sort_keys=True).encode()).hexdigest()[:24]
        shown = name.title() if planted("settings_read_project_titled") else name
        answer = {"schema": "poisson.api.runner_settings/1", "project": {"id": found["id"], "name": shown}, "version": version,
                  "settings": settings, "clones": clones}
        if planted("settings_read_leaks_repo_path"):
            answer["repos"] = dict(self.registration()["repos"])
        if planted("settings_read_writes_new_file"):
            (self.root / "repo" / ".poisson" / "lab" / "settings-read.json").write_text(json.dumps(answer))
        return answer

    # ---- the schedule (C22.9, C22.10)

    def _C22_9(self, s, m, b):
        name, b = self.named(m), b or {}
        if name is None:
            return self._not_found()
        if type(b.get("enabled")) is not bool:
            return self.bad("`enabled` is true or false.")
        if b["enabled"] and self.ps(name)["caps"].get("cron", {}).get("usd") is None:
            return self.refused("no_trigger_cap", "The schedule is not turned on: the schedule's trigger has no cap.",
                                f"poisson cap {name} cron <usd>")
        if b.get("cron") is not None and self._cron(b["cron"]) is None:
            return self.bad("That is not a cron expression of five fields.", "invalid_cron_expression")
        self._tick()
        self.ps(name)["schedule"] = {"enabled": b["enabled"], "cron": b.get("cron"), "label": b.get("label"), "by": b.get("by")}
        return {"schema": "poisson.api.schedule/1", "project": name, **self.ps(name)["schedule"]}

    def _C22_10(self, s, m, b):
        name = self.named(m)
        if name is None:
            return self._not_found()
        if self.keyless(s):
            return self.keyless(s)
        ps, at = self.ps(name), (b or {}).get("at") or self.stamp()
        if ps["slots"].get(at):
            return self.refused("slot_taken", "That slot has already been run.")
        left = self.trigger_remaining(name, "cron")
        if left is None:
            return self.refused("no_trigger_cap", "The schedule's trigger has no cap.", f"poisson cap {name} cron <usd>")
        scenarios = self.fx.scenarios[:1]
        estimate = Decimal("0.04") * 3 * len(scenarios)
        if estimate > left:
            sentence = (f"The scheduled run was not planned: its estimate of ${money(estimate)} is more than the "
                        f"${money(left)} left of this month's schedule cap.")
            self.cron_row(name, at, "refused", refused="trigger_cap", sentence=sentence, estimate_usd=money(estimate),
                          remaining_usd=money(left), cap_usd=ps["caps"]["cron"]["usd"])
            return self.refused("trigger_cap", sentence)
        answer = self._O20(s, m, {"kind": "compare", "scenarios": scenarios, "cap_usd": money(left)})
        if answer[0] == 201:
            ps["slots"][at] = "planned"
        return answer

    # ---- alerts (C22.11 to C22.14)

    def alerts_doc(self, name: str) -> dict:
        a = self._ps.get(name, {}).get("alerts") if name in self._ps else None
        if a is None:
            return {"kind": None, "host": None, "url_env": None, "on_triggers": [], "report_base_url": None}
        host = urllib.parse.urlsplit(self.environ.get(a["url_env"] or "", "")).netloc or None
        return {"kind": a["kind"], "host": None if planted("alerts_no_host") else host, "url_env": a["url_env"],
                "on_triggers": list(a["on_triggers"]), "report_base_url": a["report_base_url"]}

    def _C22_11(self, s, m, b):
        name = self.named(m)
        return {"schema": "poisson.api.alerts/1", "project": name, **self.alerts_doc(name)} if name else self._not_found()

    def _C22_12(self, s, m, b):
        name, b = self.named(m), b or {}
        if name is None:
            return self._not_found()
        triggers = b.get("on_triggers", [])
        if not isinstance(triggers, list) or any(t not in KINDS for t in triggers) or not isinstance(b.get("url_env"), str):
            return self.bad("Alerts take the destination variable's name and a list of trigger kinds.")
        self.ps(name)["alerts"] = {"kind": b.get("kind"), "url_env": b["url_env"], "on_triggers": list(triggers),
                                   "report_base_url": b.get("report_base_url"), "by": b.get("by")}
        return self._C22_11(s, m, b)

    def _C22_13(self, s, m, b):
        name = self.named(m)
        if name is None:
            return self._not_found()
        self.ps(name)["alerts"] = None
        return self._C22_11(s, m, b)

    def _C22_14(self, s, m, b):
        name = self.named(m)
        if name is None:
            return self._not_found()
        a = self.ps(name)["alerts"]
        if a is None:
            return self.refused("no_alerts", "This project has no alert destination.")
        self.post_alert(a, {"event": "test", "project": name, "text": f"{name} · a test message"})
        return {"schema": "poisson.api.alert_test/1", "sent": True}

    def alerting(self, name: str, trigger: str) -> bool:
        a = self.ps(name)["alerts"]
        return a is not None and (trigger in a["on_triggers"] or (trigger == "change" and planted("alerts_whatever_on_triggers")))

    def post_alert(self, a: dict, body: dict) -> None:
        url = self.environ.get(a["url_env"] or "")
        if not url:
            return
        request = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json"})
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=5).read()
        except OSError:
            pass

    def alert(self, name: str, trigger: str, event: str, lines: list[str], key: Any = None) -> bool | None:
        """Send one alert of four lines, once for its key. None where the project does not alert on the trigger."""
        if not self.alerting(name, trigger):
            return None
        if key is not None and key in self.alert_keys:
            return True
        self.alert_keys.add(key)
        self.post_alert(self.ps(name)["alerts"], {"event": event, "project": name, "text": "\n".join(lines)})
        return True

    def link(self, name: str, ref: str) -> str:
        a = self.ps(name)["alerts"] or {}
        base = a.get("report_base_url") or f"http://{self.host}/api/v1/projects/{name}/reports"
        return f"{base.rstrip('/')}/{ref}"

    # ---- pull-request checks, audits, reports, comments (C22.15 to C22.19, C7, C14, C16)

    @staticmethod
    def read_result_file(text: Any) -> dict | None:
        """`poisson.result_file/1`, carried as base64 text: its files by path, the manifest at the zip's
        root or in its one top-level folder. None for anything else."""
        try:
            z = zipfile.ZipFile(io.BytesIO(base64.b64decode(text, validate=True)))
            names = z.namelist()
            tops = {n.split("/", 1)[0] for n in names}
            prefix = "" if "manifest.json" in names else (tops.pop() + "/" if len(tops) == 1 else None)
            if prefix is None:
                return None
            found = {n[len(prefix):]: z.read(n) for n in names if n.startswith(prefix) and not n.endswith("/")}
            manifest = json.loads(found["manifest.json"])
            if manifest.get("schema") != "poisson.result_file/1":
                return None
            return {"manifest": manifest, "files": found}
        except (ValueError, KeyError, zipfile.BadZipFile, TypeError):
            return None

    def _C22_15(self, s, m, b):
        name, b = self.named(m), b or {}
        if name is None:
            return self._not_found()
        if self.keyless(s):
            return self.keyless(s)
        trigger, held = b.get("trigger"), self.read_result_file(b.get("result_file"))
        if not isinstance(trigger, dict) or held is None or (b.get("cost_usd") is not None and not is_money(b["cost_usd"])):
            return self.bad("A reported check is a trigger block, a result file and a cost.")
        if trigger.get("kind") == "change":
            return self.refused("no_change_runner", "A change run is not reported here: it comes through the runner's calls.")
        pr = trigger.get("pr")
        if not isinstance(pr, dict) or any(pr.get(k) in (None, "") for k in PR_NEEDS):
            return self.bad("A reported check's `pr` names its number, its branch and its commit.", "missing_ci_metadata")
        # the same bundle sent twice is stored once and answers the first record.
        digest = hashlib.sha256(json.dumps(b, sort_keys=True).encode()).hexdigest()
        ps = self.ps(name)
        sent = ps.setdefault("bundles", {})
        if digest in sent:
            return 200, "application/json", self.made_comparisons[sent[digest]]
        try:
            shown = json.loads(held["files"]["comparison.json"])
            diff = shown["prove"]
        except (KeyError, ValueError, TypeError):
            return self.bad("The result file holds no comparison.")
        if not isinstance(diff, dict):
            return self.bad("The result file holds no `diff/1` document.")
        ps["counts"]["check"] = ps["counts"].get("check", 0) + 1
        check = f"{name}-check-{ps['counts']['check']}"
        read = diff.get("schema") == "poisson-prove.diff/1" and diff.get("verdict") in VERDICT_WORDS
        client = s.headers.get("x-poisson-client")
        by = dict(ACTION) if client == "action" else {"id": "local", "name": None}
        at = self.stamp()
        record = self.record(s, "cmp", "comparison", check, at=at, label=f"pull request {pr['number']}",
                             verdict=diff.get("verdict") if read else None, sentence=diff.get("sentence") if read else None,
                             not_read=None if read else {"reason": "unknown_schema", "found": diff.get("schema")},
                             arm={"kind": "ref", "ref": pr.get("commit"), "model": None},
                             started={"by": by, "client": client, "trigger": trigger.get("kind"), "plan": None, "at": at, "pr": pr},
                             files=[f["path"] for f in held["manifest"].get("files", [])], prove=diff if read else None, setup_behind=0,
                             stopped=None, ran=None,
                             tested={"scenarios": None, "conversations": None, "cost_usd": b.get("cost_usd"), "not_run": []},
                             runs={"before": None, "after": None}, pr=pr, cost_usd=b.get("cost_usd"),
                             report=f"http://{self.host}/api/v1/projects/{name}/reports/{check}")
        record["by"] = by
        self.made_comparisons[check] = record
        self.check_names.append(check)
        sent[digest] = check
        ps["reported"] += Decimal(b.get("cost_usd") or "0")
        number = str(pr["number"])
        first = self.pull_requests.get(number)
        self.pull_requests[number] = {"id": make_id("pr", name, number), "name": f"{name}#{number}", "tenant": "local",
                                      "install": record["install"], "by": by, "created_at": first["created_at"] if first else at,
                                      "number": pr["number"], "branch": pr.get("branch"), "commit": pr.get("commit"),
                                      "check": check, "verdict": record["verdict"]}
        if record["verdict"] == "worse":
            self.alert(name, "ci", "comparison", [f"{name} · {record['label']}", f"worse: {record['sentence']}",
                                                  f"reported check {check}", self.link(name, check)], key=("check", check))
        return 201, "application/json", record

    def audit_rows(self, name: str, kind: str) -> list[dict]:
        if kind == "change":
            return self.newest([r for r in self.change_rows.values() if r["project"] == name])
        if kind == "cron":
            return self.newest([r for r in self.cron_rows if r["project"] == name])
        if name != self.fx.project:
            return []
        made = [c for c in self.made_comparisons.values() if (c["name"] in self.check_names) == (kind == "ci")
                and (kind == "ci" or (c.get("started") or {}).get("trigger") == "manual")]
        rows = [{"id": c["id"], "name": c["name"], "created_at": c["created_at"], "install": c["install"], "by": c["by"],
                 "verdict": c["verdict"], "sentence": c["sentence"], "stopped": c.get("stopped"),
                 **({"pr": c.get("pr"), "cost_usd": c.get("cost_usd")} if kind == "ci" else {})} for c in made]
        return self.newest(rows + ([dict(r) for r in self.refused_checks] if kind == "ci" else []))

    def _C22_16(self, s, m, b):
        name, kind = self.named(m), m["trigger"]
        if name is None or kind not in KINDS:
            return self._not_found()
        rows = self.audit_rows(name, kind)
        if kind == "change" and rows and planted("audit_change_ignores_limit"):
            limit = int(s.query["limit"]) if s.query.get("limit", "").isdigit() else 50
            return 200, "application/json", json.dumps({**self._list("audit", rows), "limit": limit}).encode()
        return self._list("audit", rows)

    def _C22_17(self, s, m, b):
        name, ref = self.named(m), m["report"]
        if name is None:
            return self._not_found()
        filed = next((f for f in self.filed.values() if ref in (f["id"], f["name"])), None)
        if filed is not None:
            outcome = filed["_outcome"] or {}
            return {"schema": "poisson.api.report/1", "kind": filed["kind"], "id": filed["id"], "name": filed["name"],
                    "created_at": filed["created_at"], "sentence": filed["_sentence"], "counts": outcome.get("counts"),
                    "gate": outcome.get("gate"), "candidates": outcome.get("candidates"), "reason": filed.get("reason"),
                    "interim": bool(outcome.get("interim")), "marked": "interim" if outcome.get("interim") else None}
        c = self.a_comparison(ref)
        if c is None:
            return self._not_found()
        own = planted("report_words_only_in_prove")
        report = {"schema": "poisson.api.report/1", "kind": "comparison", "id": c["id"], "name": c["name"], "created_at": c["created_at"],
                  "label": c.get("label"), "verdict": None if own else c.get("verdict"), "sentence": None if own else c.get("sentence"),
                  "not_read": c.get("not_read"), "prove": c.get("prove")}
        if planted("report_stray_verdict"):
            # a verdict word of the backend's own beside Prove's, outside Prove's document (FT59, restated at 1.2.2)
            report["headline"] = {"verdict": "worse" if c.get("verdict") != "worse" else "safer", "sentence": None}
        return report

    def comment(self, name: str, ref: str) -> str | None:
        refused = next((r for r in self.refused_checks if ref in (r["id"], r["name"])), None) if name == self.fx.project else None
        if refused is not None:
            if planted("refused_comment_lacks_figures"):
                return "### Poisson\n\nThis pull request was not checked.\n"
            figures = "".join(f"- {k.removesuffix('_usd')}: ${v}\n" for k, v in refused.items() if k.endswith("_usd") and v is not None)
            return f"### Poisson\n\n{refused['sentence']}\n\n{figures}"
        c = self.a_comparison(ref)
        if c is None:
            return None
        if c.get("verdict") is None:
            return "### Poisson\n\nThis comparison was not read.\n"
        return f"### Poisson\n\n**{c['verdict']}**\n\n{c['sentence']}\n"

    def _C22_19(self, s, m, b):
        name = self.named(m)
        text = self.comment(name, m["report"]) if name else None
        return text if text is not None else self._not_found()

    def _C16(self, s, m, b):
        pr = self.pull_requests.get(m["pr"])
        return self.comment(self.fx.project, pr["check"]) if pr else self._not_found()

    def _C14(self, s, m, b):
        if m["system"] not in (self.fx.system, self.system_record()["id"]):
            return self._not_found()
        found = self.newest(list(self.pull_requests.values()))
        if found and planted("c14_ignores_limit"):
            limit = int(s.query["limit"]) if s.query.get("limit", "").isdigit() else 50
            return 200, "application/json", json.dumps({**self._list("pull_request", found), "limit": limit}).encode()
        return self._list("pull_request", found)

    def _C7(self, s, m, b):
        if m["system"] not in (self.fx.system, self.system_record()["id"]):
            return self._not_found()
        keys = ("id", "name", "tenant", "install", "by", "created_at", "label", "verdict", "sentence")
        items = [{**{k: c.get(k) for k in keys}, "kind": "comparison"} for c in self.made_comparisons.values()]
        items += [{"id": make_id("tml", r["id"]), "name": r["name"], "tenant": "local", "install": r["install"],
                   "by": {"id": "local", "name": None}, "created_at": r["received_at"], "kind": "result", "result": r["id"]}
                  for r in self.results.values()]
        return self._list("timeline", self.newest(items))

    # ---- the result store and consent (C1, C2, C20)

    def _C1(self, s, m, b):
        try:
            record = json.loads(s.raw)
        except ValueError:
            return self.bad()
        if not isinstance(record, dict):
            return self.bad()
        if record.get("schema") != "poisson.api.result/1" and not planted("c1_no_schema_check"):
            return self.bad("That is not a result record of this format.", "schema")
        runs = record.get("runs") if isinstance(record.get("runs"), list) else []
        rows = [row for run in runs if isinstance(run, dict) for row in (run.get("rows") or []) if isinstance(row, dict)]
        for found, known in [(record, RESULT_TOP)] + [(r, RESULT_RUN) for r in runs if isinstance(r, dict)] + [(r, RESULT_ROW) for r in rows]:
            extra = [k for k in found if k not in known]
            if extra:
                return self._error(400, "unknown_field", f"The format does not name the field {extra[0]}.")
        if not isinstance(record.get("id"), str):
            return self.bad("A result record has an id.")
        for run in runs:
            if isinstance(run, dict) and run.get("started_by") is not None and run["started_by"] not in STARTERS:
                return self.bad("`started_by` is the kind of starter, never a name.", "started_by")
        digest = hashlib.sha256(s.raw).hexdigest()
        held = self.results.setdefault(record["id"], {"id": record["id"], "name": record.get("name"), "kind": record.get("kind"),
                                                      "sha256": digest, "received_at": self.stamp(),
                                                      "install": s.headers.get("x-poisson-install") or self.fx.install})
        return {"schema": "poisson.api.result_stored/1", "id": held["id"], "sha256": held["sha256"], "received_at": held["received_at"]}

    def _C2(self, s, m, b):
        ids = (b or {}).get("ids")
        if not isinstance(ids, list):
            return self.bad("`ids` is a list of record ids.")
        return {"schema": "poisson.api.results_have/1", "have": [i for i in ids if i in self.results]}

    def _C20(self, s, m, b):
        b = b or {}
        if s.method == "POST":
            on = next((r["value"] for r in reversed(self.consents) if r["switch"] == "content_for_training"), False)
            if on:
                return {"schema": "poisson.api.content_stored/1", "stored": len(b.get("content") or [])}
            self._content_refusals += 1
            if planted("content_refused_two_ways") and self._content_refusals % 2 == 1:
                return self._error(403, "not_allowed", "This workspace has not turned on sharing content for training.")
            return self.refused("no_consent", "This workspace has not turned on sharing content for training.")
        if s.method == "PUT":
            if b.get("switch") not in SWITCHES or type(b.get("value")) is not bool:
                return self.bad("A consent change names one of the two switches and its value.")
            if not isinstance(b.get("by"), str) or not b["by"]:
                return self.bad("A consent change names who made it.", "by")
            self.consents.append({"schema": "poisson.api.consent/1", "switch": b["switch"], "value": b["value"], "at": self.stamp(),
                                  "by": {"id": "local", "name": b["by"]}, "format": "poisson.api.result/1"})
        # both switches as their newest record says, `false` with none; the records newest first.
        state = {w: next((r["value"] for r in reversed(self.consents) if r["switch"] == w), False) for w in SWITCHES}
        return {"schema": "poisson.api.consent_state/1", **state, "records": [dict(r) for r in reversed(self.consents)]}

    # ---- the onboarding confirm step and the data boundary (C22.32, C22.36)

    def _C22_32(self, s, m, b):
        name, b = self.named(m), b or {}
        if name is None:
            return self._not_found()
        lab = self.root / "repo" / ".poisson" / "lab"
        if not isinstance(b.get("by"), str) or not b["by"]:
            if planted("confirm_writes_then_refuses"):
                (lab / "confirmed.toml").write_text(str(b.get("text", "")))
            return self.bad("The confirm step names who confirmed.", "by")
        (lab / "confirmed.toml").write_text(str(b.get("text", "")))
        (lab / "confirmation.json").write_text(json.dumps({"by": b["by"], "at": self.stamp()}))
        if b.get("write_repo"):
            self.setup_file().write_text(str(b.get("text", "")))
        return {"schema": "poisson.api.onboarding_confirmed/1", "project": name, "by": {"id": "local", "name": b["by"]},
                "at": self.stamp(), "wrote_repo": bool(b.get("write_repo"))}

    def _C22_36(self, s, m, b):
        answer = {"schema": "poisson.api.data_boundary/1", "stays": ["prompts", "outputs", "keys"], "would_leave": ["result records"],
                  "send": dict(self.setting), "consent": list(self.consent) + [dict(r) for r in self.consents],
                  "format_sha256": hashlib.sha256(self._O46(Seen("GET", "/results/format", {}, {}, b"", None), {}, None).encode()).hexdigest(),
                  "alerts": {n: self.alerts_doc(n)["host"] for n in self._ps}, "comments": None}
        if planted("boundary_writes_new_file"):
            (self.root / "repo" / ".poisson" / "lab" / "data-boundary.json").write_text(json.dumps(answer))
        return answer

    # ---- the spending slot (C22.25, C22.26)

    def lapse(self) -> None:
        """A held lease past its term whose gateway run has been quiet for 30 minutes lapses."""
        lease = self.leases.get(self.slot or "")
        now = self.now()
        if lease is None or now <= lease["_expires"]:
            return
        seen = [parse_utc(l["ts"]) for l in self.lines() if lease["_gateway"] and l["run"] == lease["_gateway"] and parse_utc(l["ts"]) <= now]
        if seen and now - max(seen) < timedelta(minutes=30):
            return
        lease["_status"], self.slot = "lapsed", None
        self.complete(lease, "lost", None)
        row = self.row_of(lease["_ctx"])
        row["events"].append({"event": "lease_lapsed", "lease": lease["lease"], "at": self.stamp()})
        c = lease["_ctx"]
        self.alert(c["name"], "change", "lease_lapsed",
                   [self.line_one(c), f"The lease of arm {lease['_arm']} lapsed: its holder never returned. What it spent counts.",
                    "lease lapsed", self.link(c["name"], lease["lease"])], key=("lease", lease["lease"]))

    def complete(self, lease: dict, word: str, run: Any) -> dict | None:
        record = self.rruns.get(lease["_run"] or "")
        if record is not None:
            record.update(status="completed", ended=word, run=run)
        return self.public(record) if record else None

    @staticmethod
    def public(record: dict) -> dict:
        return {k: v for k, v in record.items() if not k.startswith("_")}

    def holder(self) -> dict | None:
        self.lapse()
        lease = self.leases.get(self.slot or "")
        if lease is not None:
            return {"kind": "lease", "name": lease["lease"], "since": lease["_since"], "expires_at": lease["expires_at"]}
        for job in list(self.jobs.values()):
            view = self.job_view(job)
            if view["status"] == "running" and view["kind"] in ("compare", "baseline", "smoke"):
                return {"kind": "job", "name": view["name"], "since": view["started_at"], "expires_at": None}
        return None

    def _C22_25(self, s, m, b):
        return {"schema": "poisson.api.spending_slot/1", "holder": self.holder()}

    def _C22_26(self, s, m, b):
        b = b or {}
        self.lapse()
        lease = self.leases.get(b.get("lease") or "")
        if lease is None or lease["_status"] != "held":
            return self._not_found()
        lease["_status"], self.slot = "released", None
        run = self.complete(lease, "lost", None)
        by = {"id": "local", "name": b.get("by")}
        c = lease["_ctx"]
        self.row_of(c)["events"].append({"event": "released", "lease": lease["lease"], "by": by, "ended": "lost", "at": self.stamp()})
        self.alert(c["name"], "change", "lease_released",
                   [self.line_one(c), f"The lease of arm {lease['_arm']} was released by a person. What it spent counts.",
                    "lease released", self.link(c["name"], lease["lease"])], key=("release", lease["lease"]))
        return {"schema": "poisson.api.slot_release/1", "lease": lease["lease"], "released": True, "by": by, "ended": "lost", "run": run}

    def a_run(self, ref: str) -> dict | None:
        found = super().a_run(ref)
        if found is None:
            self.lapse()
            record = next((r for r in self.rruns.values() if ref in (r["id"], r["name"])), None)
            found = self.public(record) if record else None
        return found

    # ---- the change runner

    def open_runner(self, s: Seen, b: Any, word: str, known: set[str], last: list[Any]) -> Any:
        """What every one of the six `POST` calls holds first: the body's fields, the canonical
        key, the project, and that the try's project form and trigger have not moved. Gives the
        error to answer, or what the call is about."""
        if not isinstance(b, dict):
            return self.bad()
        extra = [k for k in b if k not in known | {"project", "trigger", "try"}]
        if extra and not planted("runner_ignores_unknown_body_field"):
            return self._error(400, "unknown_field", f"This version does not know the field {extra[0]}.")
        form, trigger, try_ = b.get("project"), b.get("trigger"), b.get("try")
        change_set = trigger.get("change_set") if isinstance(trigger, dict) else None
        if not isinstance(form, str) or not isinstance(change_set, dict) or not isinstance(change_set.get("id"), str) \
                or not whole(try_) or try_ < 1:
            return self.bad("A runner call names the project, the change set and the try.")
        key = s.headers.get("idempotency-key")
        if not key:
            return self.bad("A runner call carries its Idempotency-Key.")
        if key != "/".join(["runner", word, form, change_set["id"], str(try_), *[str(p) for p in last]]):
            return self.bad("The key is not the one this body makes.", "idempotency_key_mismatch")
        found = self.project(form)
        if found is None:
            return self._not_found()
        held = self.rkeys.get(key)
        if held is not None and held[3] != b:
            # A held key with another body, its trigger block among it, is the same
            # key with another body: `key_reused`, before the try's trigger is compared.
            return self.refused("key_reused", "That key was used with another body.")
        tkey = (found["id"], change_set["id"], try_)
        st = self.tries.get(tkey)
        if st is not None and st["form"] != form:
            return self.refused("project_differs", "This try named the project in its other form.")
        if planted("trigger_key_order_required") and list(trigger) != TRIGGER_KEYS:
            return self.bad("The trigger block's keys are not in TRG1.36's order.")
        differs = st is not None and st["trigger"] != trigger
        if st is not None and planted("trigger_compared_as_text"):
            differs = json.dumps(st["trigger"]) != json.dumps(trigger)
        if differs:
            return self.refused("trigger_differs", "This try's trigger block differs from the one its first call carried.")
        return {"name": found["name"], "form": form, "set": change_set["id"], "try": try_, "tkey": tkey, "key": key,
                "trigger": trigger, "candidates": len(change_set.get("candidates") or []), "body": b}

    def try_of(self, c: dict) -> dict:
        return self.tries.setdefault(c["tkey"], {"form": c["form"], "trigger": c["trigger"], "permitted": {}, "outcome": None})

    def replayed(self, c: dict) -> tuple | None:
        first = self.rkeys.get(c["key"])
        return (*first[:3], {"Idempotent-Replayed": "true"}) if first else None

    def keep(self, c: dict, status: int, body: dict) -> tuple:
        self.rkeys[c["key"]] = (status, "application/json", body, c["body"])
        return self.rkeys[c["key"]][:3]

    def row_of(self, c: dict) -> dict:
        """The change audit's one row for a set and try."""
        if c["tkey"] not in self.change_rows:
            self.change_rows[c["tkey"]] = {"id": self.next_id("aud"), "name": None, "created_at": self.stamp(), "project": c["name"],
                                           "change_set": c["set"], "try": c["try"], "status": None, "kind": None, "record": None,
                                           "reason": None, "sentence": None, "gate": None, "candidates": [], "attempt": None,
                                           "interim": False, "refusals": [], "events": []}
        return self.change_rows[c["tkey"]]

    def line_one(self, c: dict, interim: bool = False) -> str:
        return f"{c['name']} · change set {c['set'][:8]} · {c['candidates']} candidates" + (" · interim" if interim else "")

    def own_refusal(self, c: dict, reason: str, sentence: str, stage: str | None) -> str:
        """A refusal the control plane makes itself, answering C21.1 or C21.2: recorded, shown, alerted."""
        self.try_of(c)
        refusal = self.next_id("rfs")
        self.refusals[refusal] = {"id": refusal, "reason": reason, "sentence": sentence}
        row = self.row_of(c)
        row["refusals"].append({"refusal": refusal, "reason": reason, "stage": stage, "sentence": sentence})
        if row["kind"] is None:
            row.update(status="refused", reason=reason, sentence=sentence)
        self.alert(c["name"], "change", "refusal", [self.line_one(c), sentence, f"refused: {reason}", self.link(c["name"], refusal)],
                   key=("set", c["tkey"]))
        return refusal

    def _C21_1(self, s, m, b):
        c = self.open_runner(s, b, "permit", {"stage", "arms", "reference", "price_per_episode_usd"}, [(b or {}).get("stage")] if isinstance(b, dict) else [])
        if isinstance(c, tuple):
            return c
        price, arms, reference = b.get("price_per_episode_usd"), b.get("arms"), b.get("reference")
        if (price is not None and not is_money(price)) or b.get("stage") not in ("gate", "candidates") or not isinstance(arms, list) \
                or not arms or not all(isinstance(a, dict) and isinstance(a.get("arm"), str) and whole(a.get("episodes")) for a in arms) \
                or not (reference is None or isinstance(reference, str)):
            return self.bad("A permit names a stage, its arms and a price as a money string, or a reference.")
        again = self.replayed(c)
        if again:
            return again
        name, short = c["name"], c["set"][:8]
        left, tenant = self.trigger_remaining(name, "change"), self.tenant_left()
        figures = {"estimate_usd": None, "trigger_left_usd": money(left) if left is not None else None,
                   "tenant_left_usd": money(tenant) if tenant is not None else None, "checked_against": None}

        def refuse(reason: str, sentence: str, next: str | None = None) -> tuple:
            refusal = self.own_refusal(c, reason, sentence, b["stage"])
            return self.keep(c, 200, {"schema": "poisson.api.runner_permit/1", "answer": "refused", "reason": reason,
                                      "refusal": refusal, "sentence": sentence, "next": next, **figures})

        if left is None:
            return refuse("no_trigger_cap", OWN_SENTENCES["no_trigger_cap"].format(set=short), f"poisson cap {name} change <usd>")
        if price is None:
            run = self.rruns.get(reference or "")
            episodes = run["_episodes"] if run else 0
            if run is None or run.get("ended") != "whole" or not episodes:
                return refuse("no_estimate", OWN_SENTENCES["no_estimate"].format(set=short))
            each = sum((Decimal(l["cost_usd"]) for l in self.lines() if l["run"] == run["gateway_run"] and self.in_month(l)), Decimal(0)) / episodes
        else:
            each = Decimal(price)
        estimate = each * sum(a["episodes"] for a in arms)
        against = "cap" if tenant is not None and tenant < left else "trigger_cap"
        smaller = tenant if against == "cap" else left
        figures.update(estimate_usd=money(estimate), checked_against=against)
        if estimate > smaller:
            return refuse(against, OWN_SENTENCES[against].replace("${estimate}", "$" + money(estimate)).replace("${left}", "$" + money(smaller)).format(set=short))
        st = self.try_of(c)
        st["permitted"].update({a["arm"]: a["episodes"] for a in arms})
        return self.keep(c, 200, {"schema": "poisson.api.runner_permit/1", "answer": "permit", "permit": self.next_id("pmt"), **figures})

    def _C21_2(self, s, m, b):
        c = self.open_runner(s, b, "ceiling", {"arm", "arm_ceiling_usd"}, [(b or {}).get("arm")] if isinstance(b, dict) else [])
        if isinstance(c, tuple):
            return c
        arm, own = b.get("arm"), b.get("arm_ceiling_usd")
        if not isinstance(arm, str) or not is_money(own):
            return self.bad("A lease names an arm and its ceiling as a money string.")
        st = self.tries.get(c["tkey"])
        if st is None or arm not in st["permitted"]:
            return self.refused("no_permit", "No permit of this try names that arm.")
        self.lapse()
        mine = next((l for l in self.leases.values() if l["_key"] == c["key"] and l["_status"] == "held"), None)
        if mine is not None:
            return self.public(mine)
        again = self.replayed(c)
        if again:
            return again
        held = self.holder()
        if held is not None:
            return {"schema": "poisson.api.runner_lease/1", "answer": "busy", "held_by": {"kind": held["kind"], "name": held["name"]}}
        name = c["name"]
        left = self.trigger_remaining(name, "change")
        if left is None or left <= 0:
            sentence = OWN_SENTENCES["trigger_cap_lease"].format(set=c["set"][:8])
            refusal = self.own_refusal(c, "trigger_cap", sentence, None)
            return self.keep(c, 200, {"schema": "poisson.api.runner_lease/1", "answer": "refused", "reason": "trigger_cap",
                                      "refusal": refusal, "sentence": sentence})
        cap, reach = self.cap_of_all(), self.month_total() + min(Decimal(own), left)
        usd = min(cap, reach) if cap is not None else reach
        bound = "cap" if cap is not None and usd == cap else "trigger_cap" if left < Decimal(own) else "arm_ceiling"
        now = self.now()
        hours = self.settings_view(name)["lease_hours"] or 12
        lease = {"schema": "poisson.api.runner_lease/1", "answer": "lease", "lease": self.next_id("lse"), "usd": money(usd),
                 "bound_by": bound, "expires_at": utc(now + timedelta(hours=hours)),
                 "_key": c["key"], "_ctx": c, "_arm": arm, "_status": "held", "_since": utc(now), "_expires": now + timedelta(hours=hours),
                 "_gateway": None, "_run": None}
        self.leases[lease["lease"]] = lease
        self.slot = lease["lease"]
        (self.root / "state" / "spending-slot.json").write_text(json.dumps(self.public(lease)))  # before the answer
        return self.public(lease)

    def held_for(self, c: dict, arm: Any) -> dict | None:
        self.lapse()
        lease = self.leases.get(self.slot or "")
        return lease if lease is not None and lease["_ctx"]["tkey"] == c["tkey"] and lease["_arm"] == arm else None

    def _C21_3(self, s, m, b):
        c = self.open_runner(s, b, "register_run", {"arm", "gateway_run"}, [(b or {}).get("arm")] if isinstance(b, dict) else [])
        if isinstance(c, tuple):
            return c
        arm, gateway = b.get("arm"), b.get("gateway_run")
        if not isinstance(arm, str) or not isinstance(gateway, str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,99}", gateway):
            return self.bad("A registered run names its arm and its gateway run.")
        again = self.replayed(c)
        if again:
            return again
        lease = self.held_for(c, arm)
        if lease is None:
            return self.refused("no_lease", "No lease is held for that arm.")
        known = self.rruns.get(self.gateway.get(gateway, ""))
        if known is not None and (known["_tkey"], known["arm"]) != (c["tkey"], arm):
            return self.refused("run_taken", "That gateway run is registered to another set, try or arm.")
        if known is None:
            known = self.record(s, "run", "runner_run", gateway, gateway_run=gateway, arm=arm, status="registered", ended=None, run=None)
            known.update(by=dict(RUNNER), _tkey=c["tkey"], _project=c["name"], _episodes=self.tries[c["tkey"]]["permitted"].get(arm, 0))
            self.rruns[known["id"]] = known
            self.gateway[gateway] = known["id"]
        lease["_gateway"], lease["_run"] = gateway, known["id"]
        return self.keep(c, 201, self.public(known))

    def _C21_4(self, s, m, b):
        c = self.open_runner(s, b, "ended", {"arm", "run", "ended"}, [(b or {}).get("arm"), m["lease"]] if isinstance(b, dict) else [])
        if isinstance(c, tuple):
            return c
        if planted("end_lease_before_body") and m["lease"] not in self.leases:
            return self._not_found()  # the lease looked up first: 404 for a body that cannot be taken
        if b.get("ended") not in ENDED or not (b.get("run") is None or isinstance(b["run"], str)):
            return self.bad("An arm ends whole, stopped, lost or spoiled.")
        again = self.replayed(c)
        if again:
            return again
        self.lapse()
        lease = self.leases.get(m["lease"])
        if lease is None or ((lease["_ctx"]["tkey"], lease["_arm"]) != (c["tkey"], b.get("arm")) and not planted("end_any_lease")):
            return self._not_found()
        word = "lapsed" if lease["_status"] == "lapsed" else "ended"
        if lease["_status"] == "held":
            lease["_status"], self.slot = "ended", None
        run = self.complete(lease, b["ended"], b.get("run"))
        return self.keep(c, 200, {"schema": "poisson.api.runner_ended/1", "lease": word, "ended": b["ended"], "run": run})

    def filed_record(self, s: Seen, c: dict, prefix: str, kind: str, **more: Any) -> dict:
        counts = self.ps(c["name"])["counts"]
        counts[kind] = counts.get(kind, 0) + 1
        record = self.record(s, prefix, "runner_filed", f"{c['name']}-{kind}-{counts[kind]}", kind=kind, **more)
        record["by"] = dict(RUNNER)
        return record

    def _C21_5(self, s, m, b):
        c = self.open_runner(s, b, "record", {"outcome"}, [])
        if isinstance(c, tuple):
            return c
        o = b.get("outcome")
        if not isinstance(o, dict):
            return self.bad("`outcome` is ORC1's document.")
        if planted("outcome_schema_first_required") and next(iter(o), None) != "schema":
            return self.bad("`schema` is the outcome's first key.")
        extra = [k for k in o if k not in OUTCOME_KEYS]
        if extra:
            if planted("outcome_unknown_key_is_a_reason"):  # as 1.0 and 1.1 said it: `bad_request` with the reason
                return self.bad(f"The outcome's key {extra[0]} is not one of the eighteen.", "unknown_field")
            return self._error(400, "unknown_field", f"The outcome's key {extra[0]} is not one of the eighteen.")
        missing = [k for k in OUTCOME_KEYS if k not in o]
        if missing:
            return self.bad(f"The outcome lacks {missing[0]}.")
        if (o["change_set"] != c["set"] or o["try"] != c["try"]) and not planted("record_ignores_body_try"):
            return self.bad("The outcome's change set and try are not the body's.")
        arms, candidates = o["arms"], o["candidates"]
        if not isinstance(arms, list) or not all(isinstance(a, dict) and a.get("ended") in ENDED for a in arms):
            return self.bad("An arm ends whole, stopped, lost or spoiled.")
        if not isinstance(candidates, list) or not all(
                isinstance(x, dict) and (x.get("not_tested") is None or (isinstance(x["not_tested"], str) and WORD.match(x["not_tested"])))
                for x in candidates):
            return self.bad("`not_tested` is null or a reason word.")
        if o["red"] is not (o["gate"] == "worse" or any(x.get("word") == "worse" for x in candidates)):
            return self.bad("`red` is not what the words say.", "red_mismatch")
        again = self.replayed(c)
        if again:
            return again
        st = self.try_of(c)
        if st["outcome"] == "refusal":
            return self.refused("outcome_differs", "This try was already filed as refused.")
        record = self.filed_record(s, c, "att", "attribution", red=o["red"], alerted=None)
        interim = bool(o["interim"])
        if self.alerting(c["name"], "change"):
            record["alerted"] = False
            if o["red"] or planted("calm_attribution_alerts"):
                second = f"{o['gate']}: {o['sentence']}" + (" Refunds got riskier." if planted("alert_line2_headline") else "")
                record["alerted"] = self.alert(c["name"], "change", "attribution",
                                               [self.line_one(c, interim), second, str(o["counts"]), self.link(c["name"], record["id"])],
                                               key=("set", c["tkey"]))
        st["outcome"] = "attribution"
        self.filed[record["id"]] = {**record, "_outcome": o, "_sentence": o["sentence"]}
        self.row_of(c).update(status="filed", kind="attribution", record=record["id"], record_name=record["name"], gate=o["gate"],
                              candidates=[{"key": x.get("key"), "word": x.get("word"), "not_tested": x.get("not_tested")} for x in candidates],
                              attempt=o["attempt"] if whole(o["attempt"]) and o["attempt"] >= 2 else None, interim=interim,
                              red=o["red"], sentence=o["sentence"], reason=None)
        return self.keep(c, 201, record)

    def _C21_6(self, s, m, b):
        c = self.open_runner(s, b, "refuse", {"reason", "detail"}, [])
        if isinstance(c, tuple):
            return c
        reason, detail = b.get("reason"), b.get("detail")
        if reason not in REASONS:
            return self.bad("That is not one of the reasons a runner refuses by.", "unknown_reason")
        if planted("detail_loose"):
            fine = detail is None or (isinstance(detail, str) and bool(LOOSE_WORD.match(detail))
                                      and (not detail.startswith("rfs_") or detail in self.refusals))
        else:
            fine = detail is None or (isinstance(detail, str) and (bool(WORD.match(detail)) or detail in self.refusals))
        if not fine:
            return self.bad("`detail` is a reason word or a refusal's id.")
        again = self.replayed(c)
        if again:
            return again
        st = self.try_of(c)
        if st["outcome"] == "attribution":
            return self.refused("outcome_differs", "This try was already filed as an attribution.")
        blocks, template = REASONS[reason]
        sentence = template.format(set=c["set"][:8], detail=detail or "")
        record = self.filed_record(s, c, "rfs", "refusal", reason=reason, sentence=sentence, blocks=blocks, alerted=None)
        if self.alerting(c["name"], "change"):
            record["alerted"] = False
            if blocks:
                record["alerted"] = self.alert(c["name"], "change", "refusal",
                                               [self.line_one(c), sentence, f"refused: {reason}", self.link(c["name"], record["id"])],
                                               key=("set", c["tkey"]))
        st["outcome"] = "refusal"
        self.refusals[record["id"]] = {"id": record["id"], "reason": reason, "sentence": sentence}
        self.filed[record["id"]] = {**record, "_outcome": None, "_sentence": sentence}
        self.row_of(c).update(status="refused", kind="refusal", record=record["id"], record_name=record["name"], reason=reason,
                              detail=detail, sentence=sentence, blocks=blocks)
        return self.keep(c, 201, record)


class FullLoader(ProofLoader):
    backend_class = FullBackend


full = FullLoader("full", tenants=1, tokens=1, name="proof-backend-full")


# ---- the client's way in (LOADER.md): the same throwaway backend, loaded from a folder of the client's layout

_KEPT: list[dict] = []  # for one plant only: ledger lines carried from one load into the next


class WayInBackend(FullBackend):
    """The throwaway full backend as the client's way in hands it over: the five, `plant` and `close`."""

    fixture_folder: Any = None

    def plant(self, *, gateway_run: str, cost_usd: str, seconds_ago: float = 0) -> None:
        with self._lock:
            at = self.now() - timedelta(seconds=0 if planted("way_in_plant_at_the_clock") else seconds_ago)
            line = {"ts": utc(at), "project": self.fx.project, "trigger": "change", "run": gateway_run, "cost_usd": cost_usd}
            times = 0 if planted("way_in_plant_writes_nothing") else 2 if planted("way_in_plant_writes_twice") else 1
            with (self.root / "ledger.jsonl").open("a", encoding="utf-8") as fh:
                fh.write((json.dumps(line) + "\n") * times)
            if planted("way_in_plant_into_the_folder"):
                with (self.fixture_folder / "ledger.jsonl").open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"ts": line["ts"], "run": gateway_run, "model": "made-up-small", "cost_usd": cost_usd}) + "\n")
            if planted("way_in_keeps_between_loads"):
                _KEPT.append(line)

    def restart(self) -> None:
        if planted("way_in_restart_moves"):
            self._stop()
            self._port = 0
            self._serve()
            self.host = f"127.0.0.1:{self._port}"
            self.address = f"http://{self.host}/api/v1"
            return
        super().restart()

    def close(self) -> None:
        if planted("way_in_close_keeps_serving"):
            return
        super().close()


class _WithoutPlant:
    """For one plant only: the backend as `start` hands it over, with no `plant`."""

    def __init__(self, backend: WayInBackend):
        self._backend = backend
        self.address, self.token, self.limits = backend.address, backend.token, backend.limits
        self.restart, self.advance, self.close = backend.restart, backend.advance, backend.close


def client_way_in(fixture: Any, scratch: Any) -> Any:
    """The client's way in for the throwaway backend: a function of a fixture folder of the client's
    layout and a scratch folder. It builds, under the scratch folder, a folder of this package's own
    layout that says what the client's folder says, and starts the full backend over it.

        pytest --pyargs poisson_contract_tests.loader_checks --contract-client-loader=proof_full:client_way_in
    """
    from pathlib import Path

    from poisson_contract_tests import fixture as fixture_module
    from poisson_contract_tests.loader import CLIENT_CLOCK

    folder, scratch = Path(fixture), Path(scratch)
    home = scratch / f"proof-backend-{len(list(scratch.glob('proof-backend-*')))}"
    built = fixture_module.build("base", home / "fixture")
    name = tomllib.loads((folder / "repo" / "poisson.toml").read_text("utf-8"))["system"]["name"]
    if planted("way_in_ignores_the_project_name"):
        name = "cs-agents"
    caps = tomllib.loads((folder / "caps.toml").read_text("utf-8"))
    change = caps.get("triggers", {}).get("change", {})
    manifest = json.loads((built / "fixture.json").read_text("utf-8"))
    manifest["clock"]["now"] = utc(datetime.now().astimezone()) if planted("way_in_clock_is_today") else CLIENT_CLOCK
    manifest["install"] = (folder / "install").read_text("utf-8").strip()
    manifest["system"]["name"] = manifest["project"]["name"] = name
    (built / "fixture.json").write_text(json.dumps(manifest, indent=2) + "\n", "utf-8")
    if not planted("way_in_ignores_caps"):
        text = ""
        if caps.get("tenant", {}).get("cap_usd") is not None:
            text += f'[tenant]\nusd = "{caps["tenant"]["cap_usd"]}"\n\n'
        if caps.get("setup", {}).get("sweep_cap_usd") is not None:
            text += f'[setup]\nsweep_cap_usd = "{caps["setup"]["sweep_cap_usd"]}"\n\n'
        if change.get("cap_usd") is not None:
            text += f'[projects.{name}.triggers.change]\nusd = "{change["cap_usd"]}"\nsince = "2026-11-01T00:00:00Z"\n'
        (built / "caps.toml").write_text(text, "utf-8")
    lines = [] if planted("way_in_ignores_the_ledger") else [
        {"ts": l["ts"], "project": name, "trigger": "manual", "run": l["run"], "cost_usd": l["cost_usd"]}
        for l in (json.loads(x) for x in (folder / "ledger.jsonl").read_text("utf-8").splitlines() if x.strip())]
    if planted("way_in_keeps_between_loads"):
        lines += _KEPT
    (built / "ledger.jsonl").write_text("".join(json.dumps(l) + "\n" for l in lines), "utf-8")
    backend = WayInBackend(built, home / "work", {}, {"tenants": 1, "tokens": 1})
    backend.kind, backend.fixture_folder = "full", folder
    ps = backend.ps(name)
    settings = json.loads((folder / "change" / "settings.json").read_text("utf-8"))
    if not planted("way_in_ignores_the_settings"):
        ps["settings"] = {k: v for k, v in settings.items() if k not in ("project", "sources")}
        ps["sources"] = {s["name"]: s["watch_from"] for s in settings.get("sources") or []}
    if "lease_hours" in change and not planted("way_in_ignores_caps"):
        ps["settings"]["lease_hours"] = change["lease_hours"]
    if not planted("way_in_ignores_the_clones"):
        ps["clones"] = [dict(c) for c in json.loads((folder / "change" / "clones.json").read_text("utf-8"))]
    on = tomllib.loads((folder / "alerts.toml").read_text("utf-8")).get("on_triggers", [])
    ps["alerts"] = {"kind": "webhook", "url_env": "POISSON_ALERTS_URL", "on_triggers": list(on), "report_base_url": None, "by": None} if on else None
    return _WithoutPlant(backend) if planted("way_in_no_plant") else backend
