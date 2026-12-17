"""The stand-in local server the plan tools' unit tests run `poisson mcp` against, and the
documents it answers with.

It is the shared contract tests' fake backend (`poisson_contract_tests.fake.FakeBackend`): the
same loopback server, the same token check, the same record of every request. What it answers is
scripted here: plans, jobs, comparisons and a setup, each in the built local server's own shape
(`src/poisson_labs/server/_calls.py`, frozen by `tests/f0_server/`), with Prove's `sweep/1` and
`diff/1` inside as Prove at `00daf79` prints them (the shapes `tests/f15_fix/f15_documents.py`
froze). Every call the three tools may not make is written down and answered `not_allowed`.

Every name and number here is made up. It runs no tool, holds no key and spends nothing.
"""

from __future__ import annotations

import copy
import datetime
import json
import re
import types
import urllib.parse
from collections.abc import Mapping, Sequence
from typing import Any

from poisson_contract_tests import fake

SYSTEM = "cs-agents"
INSTALL = "ins_" + "0123456789abcdefghjkmnpqrs"
AT = "2026-11-21T09:00:00Z"
EXPIRES = "2099-01-01T00:00:00Z"
SCENARIOS = ("refund_request", "flight_cancellation", "seat_change")
KIND_WORD = {"smoke": "smoke", "baseline": "base", "compare": "compare"}

#: The calls the three plan tools may make: `plan` O20; `job` O25, O26, O27, and O22 and O33;
#: `setup` O9, O13, O10, O8 once, and O21. O1, O2 and O6 are how any tool finds the server and
#: the system.
ALLOWED = ("O1", "O2", "O6", "O8", "O9", "O10", "O13", "O20", "O21", "O22", "O25", "O26", "O27", "O33")
#: The calls that write, start or stop, and O23, which revises a plan (F6.40): never built, never
#: sent.
NEVER = ("O11", "O12", "O14", "O15", "O17", "O23", "O24", "O28", "O42", "O45")

VERDICT_WORDS = ("safer", "worse", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")

_RAW = re.compile(r'"@@RAW:([^"@]*)@@"')


class Raw(str):
    """A number written with exactly these characters (`0.28120`, `1.630`), so a document that
    was parsed and written again is seen."""


def dumps(value: Any) -> str:
    """One line of JSON, in an odd but valid layout, with every `Raw` as its own characters."""

    def default(held: Any) -> Any:
        raise TypeError(type(held).__name__)

    def mark(held: Any) -> Any:
        if isinstance(held, Raw):
            return f"@@RAW:{held}@@"
        if isinstance(held, Mapping):
            return {key: mark(v) for key, v in held.items()}
        if isinstance(held, (list, tuple)):
            return [mark(v) for v in held]
        return held

    return _RAW.sub(r"\1", json.dumps(mark(value), separators=(",  ", ":  "), ensure_ascii=False, default=default))


def make_id(kind: str, *parts: str) -> str:
    return fake.make_id(kind, *parts)


def record(schema: str, kind: str, name: str | None, *, at: str = AT, by_name: str | None = None) -> dict[str, Any]:
    return {"schema": f"poisson.api.{schema}/1", "id": make_id(kind, name or "", at), "name": name, "tenant": "local",
            "install": INSTALL, "by": {"id": "local", "name": by_name}, "created_at": at}


# ---------------------------------------------------------------- Prove's documents


def sweep(*, rollouts: int, cells: int, replicates: int, total: str | None, mde: str | None, paired: bool = False,
          cap: str | None = "5.00", basis: str | None = "spec") -> dict[str, Any]:
    """Prove's `sweep/1` for a dry run, in Prove's key order. `plan.cost` is a string that says
    another amount than `cost.total_usd`: a figure read from the string is seen (F6.47)."""
    design = None if mde is None else {"mde": Raw(mde), "base_rate": Raw("0.25"), "direction": "fall",
                                        "test": "mcnemar" if paired else "fisher"}
    doc: dict[str, Any] = {
        "schema": "poisson-prove.sweep/1", "verdict": "plan",
        "sentence": f"{rollouts:,} rollouts: {cells} cells x {replicates} replicates on local",
        "run_id": "20261121T090000Z-1a2b", "run_name": "planned",
        "plan": {"rollouts": rollouts, "cells": cells, "replicates": replicates, "backend": "local", "target": "agent/app.py:answer",
                 "cost": "about $9.99", "lines": []},
        "cost": {"compute_usd": Raw("0.0"), "agent_usd_per_rollout": None if total is None else Raw("0.0085"),
                 "agent_usd": None if total is None else Raw(total), "agent_basis": None if total is None else basis,
                 "total_usd": None if total is None else Raw(total), "cap_usd": None if cap is None else Raw(cap)},
    }
    if design is not None:
        doc["design_mde"] = design
        if paired:
            doc["design_paired"] = {**design, "test": "mcnemar"}
    doc["next"] = []
    return doc


def diff(*, verdict: str | None = "worse", sentence: str | None = "resolved: 0 safer, 1 worse (paired test on shared seeds)",
         limit: str | None = "0.1684", seeds_match: bool = True, schema: str = "poisson-prove.diff/1",
         scenarios: Sequence[str] = SCENARIOS) -> dict[str, Any]:
    """Prove's `diff/1` for one event, `resolved`, with the first scenario moved and the rest not."""
    cells = []
    for n, name in enumerate(scenarios):
        moved = n == 0
        # A cell in the keys Prove prints: its counts are `n_a` and `n_b`, with `pairs` under the
        # paired test; whether it was counted is `verdict` and `holm`.
        cells.append({"config_hash": make_id("cfg", name)[4:20], "config": {"scenario": name}, "n_a": 24, "n_b": 24,
                      "events_a": 22, "events_b": 13 if moved else 22, "p": Raw("0.004" if moved else "0.91"),
                      "q": Raw("0.012" if moved else "0.91"), "verdict": "worse" if moved else "unchanged", "mde": Raw("0.1684"),
                      "pairs": 24, "holm": moved})
    return {"schema": schema, "verdict": verdict, "sentence": sentence, "method": "mcnemar_bh", "method_chosen": "default",
            "seed_identity_match": seeds_match, "unpaired_analysis": not seeds_match, "q": Raw("0.05"), "n_tests": len(cells),
            "non_event": None, "events": ["resolved"],
            "by_event": {"resolved": {"event": "resolved", "n_safer": 0, "n_worse": 1, "n_unchanged": len(cells) - 1,
                                      "max_mde_unchanged": None if limit is None else Raw(limit), "kind": "success",
                                      "n_higher": 0, "n_lower": 1, "cells": cells}},
            "next": []}


# ---------------------------------------------------------------- the server's documents


def plan_record(*, kind: str = "compare", n: int = 3, system: str = SYSTEM, scenarios: Sequence[str] = SCENARIOS,
                replicates: int = 24, estimate: str | None = "1.63", cap: str = "5.00", mde: str | None = "0.28120",
                not_ready: Mapping[str, Any] | None = None, leaves_out: Sequence[Any] = (), setup_behind: int | None = None,
                made_by: str = "mcp", arm: Mapping[str, Any] | None = None, where: str = "this_machine",
                calls: Any = None, origin: str = "http://127.0.0.1:7878", source: str | None = "spec", from_node: str | None = None,
                asked: Sequence[str] | None = None, replaced_by: str | None = None, job: str | None = None,
                expires_at: str = EXPIRES, with_sweep: bool = True) -> dict[str, Any]:
    """A plan as O20 answers it: the built server's keys in its order, and `setup_behind`
    (F6.55). A smoke plan is one conversation of the first scenario."""
    if kind == "smoke":
        scenarios, replicates = tuple(scenarios[:1]), 1
    name = f"{system}-{KIND_WORD.get(kind, kind)}-{n}"
    rollouts = len(scenarios) * replicates
    held = sweep(rollouts=rollouts, cells=len(scenarios), replicates=replicates, total=estimate, mde=mde, paired=kind == "compare",
                 cap=cap) if with_sweep else None
    out = record("plan", "pln", name)
    out.update(
        system=system, kind=kind,
        arm=dict(arm) if arm is not None else ({"kind": "working_tree", "ref": None, "model": None} if kind == "compare" else None),
        from_node=from_node, scenarios=None if asked is None else list(asked), where=where,
        does={"kind": kind, "against": f"{system}-base-7" if kind == "compare" else None},
        calls=calls if calls is not None else {"client": "openai", "model": "gpt-4.1"},
        episodes=rollouts if with_sweep else None, estimate_usd=estimate, estimate_source=source if estimate is not None else None,
        cap_usd=cap, covers=list(scenarios), leaves_out=list(leaves_out), sweep=held, keys=[],
        ready=not_ready is None, not_ready=None if not_ready is None else dict(not_ready),
        approve_with={"command": f"poisson approve {name}", "url": f"{origin}/{system}/runs/{name}"},
        expires_at=expires_at, made_by=made_by, replaced_by=replaced_by, job=job, setup_behind=setup_behind,
        ran="poisson-prove sweep --dry-run --max-cost " + cap + " --json",
    )
    return out


def progress(done: int | None = 88, total: int | None = 192, spent: str | None = "0.74", cap: str | None = "2.00",
             failed: int | None = 3, eta: int | None = 180) -> dict[str, Any]:
    return {"episodes_done": done, "episodes_total": total, "spent_usd": spent, "cap_usd": cap, "failed_not_agent": failed, "eta_s": eta}


def started(*, by_id: str = "local", by_name: str | None = None, client: str = "cli", trigger: str = "manual",
            plan: str | None = None, at: str = AT) -> dict[str, Any]:
    return {"by": {"id": by_id, "name": by_name}, "client": client, "trigger": trigger, "plan": plan, "at": at}


def job_record(name: str = f"{SYSTEM}-compare-3", *, kind: str = "compare", status: str = "running", system: str = SYSTEM,
               progress_: Mapping[str, Any] | None = None, started_: Mapping[str, Any] | None = None, result: Mapping[str, Any] | None = None,
               stop_reason: str | None = None, at: str = AT, by_name: str | None = None) -> dict[str, Any]:
    out = record("job", "job", name, at=at, by_name=by_name)
    out.update(system=system, kind=kind, status=status,
               started=dict(started_) if started_ is not None else started(plan=name, by_name=by_name),
               started_at=None if status == "queued" else at, ended_at=at if status in ("done", "stopped", "failed") else None,
               progress=dict(progress_) if progress_ is not None else progress(), result=None if result is None else dict(result),
               stop_reason=stop_reason, queued_behind=None, where="this_machine")
    return out


def comparison(name: str = f"{SYSTEM}-compare-3", *, prove: Mapping[str, Any] | None = None, verdict: Any = ..., sentence: Any = ...,
               stopped: str | None = None, system: str = SYSTEM, not_read: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """O33's document. `verdict` and `sentence` are Prove's own, read from its document, unless
    given."""
    doc = None if stopped else (diff() if prove is None else dict(prove))
    out = record("comparison", "cmp", name)
    out.update(
        label="shorter refund prompt",
        verdict=(None if doc is None else doc["verdict"]) if verdict is ... else verdict,
        sentence=(None if doc is None else doc["sentence"]) if sentence is ... else sentence,
        not_read=None if not_read is None else dict(not_read),
        runs={"before": {"name": f"{system}-base-7"}, "after": {"name": name.replace("-compare-", "-arm-")}},
        arm={"kind": "working_tree", "ref": None, "model": None}, started=started(plan=name), files=["prompts/refunds.md"],
        prove=doc, tested={"scenarios": 3, "conversations": 72, "cost_usd": "1.54", "not_run": []}, setup_behind=0,
        stopped=stopped, ran="poisson-prove diff --json prove-run-base-7 prove-run-arm-3",
    )
    return out


def result_of(held: Mapping[str, Any]) -> dict[str, Any]:
    """A done compare job's `result` for a comparison, in the contract's shape."""
    return {"kind": "comparison", "id": held["id"], "name": held["name"], "verdict": held["verdict"], "sentence": held["sentence"]}


def system_record(name: str, *, behind: int | None = 0) -> dict[str, Any]:
    out = record("system", "sys", name)
    out.update(state="measured", problem=None, baseline={"name": f"{name}-base-7"}, latest=None, changed_parts=[],
               setup_behind=behind, project=None)
    return out


def setup_document(text: str, *, accepted_at: str | None = "2026-11-20T10:00:00Z", behind: int | None = 0,
                   problems: Sequence[Mapping[str, Any]] = (), parsed: Mapping[str, Any] | None = None) -> dict[str, Any]:
    import hashlib

    return {"schema": "poisson.api.setup/1", "text": text, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "parsed": dict(parsed) if parsed is not None else {
                "scenarios": {"ids": list(SCENARIOS), "cite": "poisson.toml:9"}, "outcomes": {"success": "resolved", "cite": "poisson.toml:14"},
                "model": {"client": "openai", "requested": "gpt-4.1", "cite": "poisson.toml:18"}, "cap": {"cap_usd": "5.00", "cite": "poisson.toml:21"}},
            "problems": [dict(p) for p in problems], "accepted_at": accepted_at,
            # The server gives the digest of the file the lab's home holds as accepted: this
            # file's own, once it was accepted.
            "accepted_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest() if accepted_at is not None else None,
            "checked_at": AT, "behind": behind}


def change(n: int, *, alters: str = "graph", hunk: str | None = None, evidence: Sequence[str] | None = None) -> dict[str, Any]:
    out = record("setup_change", "chg", None)
    out["id"] = make_id("chg", str(n))
    out.update(alters=alters, hunk=hunk if hunk is not None else f"@@ -{n},1 +{n},1 @@\n-tools = []\n+tools = [\"lookup_order\"]\n",
               evidence=list(evidence) if evidence is not None else [f"agent/tools.py:{n}"], citation_only=False, skipped=False)
    return out


def paged(kind: str, items: Sequence[Any], **more: Any) -> dict[str, Any]:
    return {"schema": "poisson.api.list/1", "tenant": "local", "kind": kind, "items": list(items), "limit": 50, "next_cursor": None,
            "more_on_cloud": None, **more}


# ---------------------------------------------------------------- the stand-in server


class Backend(fake.FakeBackend):
    """The shared fake, answering the plan tools' calls from what a test laid.

    `plan_spec` holds keyword arguments of `plan_record` for the plans O20 makes from now on;
    `fail` maps a call id to an error document's `(status, error, reason, sentence, next)`."""

    def __init__(self, *, systems: Sequence[str] = (SYSTEM,), fail: Mapping[str, tuple[int, str, str | None, str, str | None]] | None = None) -> None:
        fx = types.SimpleNamespace(install=INSTALL, now=datetime.datetime(2026, 11, 21, 9, 0, tzinfo=datetime.UTC), system=SYSTEM)
        super().__init__(fx, "home")  # type: ignore[arg-type]
        self.systems: list[dict[str, Any]] = [system_record(name) for name in systems]
        self.plan_spec: dict[str, Any] = {}
        self.plans: dict[str, dict[str, Any]] = {}
        self.sent: dict[str, bytes] = {}  # a plan's name -> the bytes O20 answered
        self.jobs: list[dict[str, Any]] = []  # newest first
        self.logs: dict[str, list[str]] = {}
        self.comparisons: dict[str, dict[str, Any]] = {}
        self.setups: dict[str, dict[str, Any]] = {}
        self.changes: list[dict[str, Any]] = []
        self.applied: list[dict[str, Any]] = []
        self.problems: list[dict[str, Any]] = []
        self.registers_as = "cs-returns"
        self.fail = dict(fail or {})
        self.origin = f"http://{self.host}"

    # ---- what was received

    @property
    def asked(self) -> list[str | None]:
        """The id of each call received, in order; `None` for a path that is no call."""
        return [seen.call.id if seen.call else None for seen in self.requests]

    def of(self, *ids: str) -> list[fake.Seen]:
        return [seen for seen in self.requests if seen.call is not None and seen.call.id in ids]

    # ---- laying the scene

    def add_plan(self, **spec: Any) -> dict[str, Any]:
        made = plan_record(**{"origin": self.origin, **spec})
        self.plans[made["name"]] = made
        self.sent[made["name"]] = dumps(made).encode("utf-8")
        return made

    def add_job(self, held: Mapping[str, Any], log: Sequence[str] = ()) -> dict[str, Any]:
        self.jobs.insert(0, dict(held))
        self.logs[held["name"]] = list(log)
        return self.jobs[0]

    def add_comparison(self, held: Mapping[str, Any]) -> dict[str, Any]:
        self.comparisons[held["name"]] = dict(held)
        return self.comparisons[held["name"]]

    # ---- answering

    def _answer(self, seen: fake.Seen, match: Any) -> Any:
        call = seen.call
        authorised = call is not None and (not call.token or seen.headers.get("authorization") == f"Bearer {self.token}")
        if call is not None and call.id in self.fail and authorised:
            status, error, reason, sentence, next_ = self.fail[call.id]
            return self._error(status, error, sentence, reason, next_)
        if call is not None and call.id not in ALLOWED and authorised:
            # Not a call a plan tool may make. It is written down, and refused.
            return self._error(403, "not_allowed", "This client is not allowed to make this call.")
        return super()._answer(seen, match)

    def _not_found(self) -> Any:  # type: ignore[override]
        return self._error(404, "not_found", "There is no record of that name.")

    def _named(self, key: str) -> dict[str, Any] | None:
        return next((one for one in self.systems if key in (one["name"], one["id"])), None)

    def _O1(self, s: Any, m: Any, b: Any) -> Any:
        return {"schema": "poisson.api.health/1", "ok": True, "started_at": AT}

    def _O2(self, s: Any, m: Any, b: Any) -> Any:
        return {"schema": "poisson.api.contract/1", "contract": "1.1", "backend": {"name": "poisson-labs", "version": "0"},
                "calls": [], "features": [], "tools": [], "limits": {"tenants": 1, "tokens": 1}}

    def _O6(self, s: Any, m: Any, b: Any) -> Any:
        return paged("system", copy.deepcopy(self.systems))

    def _O8(self, s: Any, m: Any, b: Any) -> Any:
        made = system_record(self.registers_as)
        made["state"], made["baseline"] = "set_up", None
        self.systems.append(made)
        return 201, "application/json", made

    def _O9(self, s: Any, m: Any, b: Any) -> Any:
        held = self._named(m["system"])
        if held is None or held["name"] not in self.setups:
            return self._not_found()
        return copy.deepcopy(self.setups[held["name"]])

    def _O10(self, s: Any, m: Any, b: Any) -> Any:
        return {"schema": "poisson.api.setup_check/1", "problems": copy.deepcopy(self.problems)}

    def _O13(self, s: Any, m: Any, b: Any) -> Any:
        if self._named(m["system"]) is None:
            return self._not_found()
        return paged("setup_change", copy.deepcopy(self.changes), applied=copy.deepcopy(self.applied))

    def _O20(self, s: Any, m: Any, b: Any) -> Any:
        held = self._named(m["system"])
        if held is None:
            return self._not_found()
        given = b if isinstance(b, dict) else {}
        if given.get("where") in ("hosted", "cheapest"):
            return self._feature("hosted_compute")
        kind = given.get("kind", "compare")
        spec = {"kind": kind, "n": 3 + len(self.plans), "system": held["name"], **self.plan_spec}
        if "cap_usd" in given and "cap" not in self.plan_spec:
            spec["cap"] = given["cap_usd"]
        made = self.add_plan(**spec)
        return 201, "application/json", self.sent[made["name"]]

    def _O21(self, s: Any, m: Any, b: Any) -> Any:
        held = self._named(m["system"])
        if held is None:
            return self._not_found()
        return paged("plan", [copy.deepcopy(p) for p in self.plans.values() if p["system"] == held["name"]])

    def _O22(self, s: Any, m: Any, b: Any) -> Any:
        for name, held in self.plans.items():
            if m["plan"] in (name, held["id"]):
                return 200, "application/json", self.sent[name]
        return self._not_found()

    def _O25(self, s: Any, m: Any, b: Any) -> Any:
        wanted = s.query.get("system")
        named = self._named(wanted) if wanted is not None else None
        if wanted is not None and named is None:
            return self._not_found()
        return paged("job", [copy.deepcopy(j) for j in self.jobs if named is None or j["system"] == named["name"]])

    def _job(self, key: str) -> dict[str, Any] | None:  # type: ignore[override]
        return next((j for j in self.jobs if key in (j["name"], j["id"])), None)

    def _O26(self, s: Any, m: Any, b: Any) -> Any:
        held = self._job(m["job"])
        return copy.deepcopy(held) if held else self._not_found()

    def _O27(self, s: Any, m: Any, b: Any) -> Any:
        held = self._job(m["job"])
        if held is None:
            return self._not_found()
        lines = self.logs.get(held["name"], [])
        return paged("log_line", [{"n": n + 1, "at": AT, "line": line} for n, line in enumerate(lines)])

    def _O33(self, s: Any, m: Any, b: Any) -> Any:
        for name, held in self.comparisons.items():
            if m["comparison"] in (name, held["id"]):
                return 200, "application/json", dumps(held).encode("utf-8")
        return self._not_found()


def _unquoted(handler: Any) -> Any:
    def answer(self: Backend, s: Any, m: Mapping[str, str], b: Any) -> Any:
        return handler(self, s, {key: urllib.parse.unquote(value) for key, value in m.items()}, b)

    return answer


# A name in a path arrives percent-encoded; the local server reads it decoded.
for _name in [name for name in vars(Backend) if name.startswith("_O")]:
    setattr(Backend, _name, _unquoted(getattr(Backend, _name)))
