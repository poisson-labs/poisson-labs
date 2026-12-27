"""The stand-in local server lane N runs `poisson github run` against, and the documents it
answers with.

It is the shared contract tests' fake backend (`poisson_contract_tests.fake.FakeBackend`): the
same loopback server, the same token check, the same record of every request. What it answers is
scripted here, each document in the built local server's own shape
(`src/poisson_labs/server/_calls.py`, held by `tests/f0_server/`), with Prove's `diff/1` and
`check/1` inside as Prove at `00daf79` prints them (the shapes `tests/f15_fix/f15_documents.py`
holds) and, for `check/1`, the `passed` key F10 reads.

A test lays a scene by setting attributes of the `Backend` before the run, and reads `requests`
after it. Every name and number here is made up. It runs no tool, holds no key, spends nothing.
"""

from __future__ import annotations

import copy
import datetime
import json
import re
import tomllib
import types
import urllib.parse
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from poisson_contract_tests import fake

SYSTEM = "cs-agents"
INSTALL = "ins_" + "0123456789abcdefghjkmnpqrs"
NOW = datetime.datetime(2026, 11, 21, 9, 0, tzinfo=datetime.UTC)
AT = "2026-11-21T09:00:00Z"
EXPIRES = "2099-01-01T00:00:00Z"
#: The eight scenarios of the contract fixture's setup file, in its order.
SCENARIOS = ("refund-simple", "refund-partial", "order-status", "address-change", "sc-slow", "sc-flaky", "sc-flaky-2", "sc-costly")
REPLICATES = 24
#: Calls the open run never makes (no model words it, so no O41; nothing of the cloud, so no O16,
#: O17, O43; it opens nothing and accepts nothing). Each is written down and refused.
NEVER = ("O11", "O12", "O14", "O15", "O16", "O17", "O23", "O41", "O42", "O43", "O45")
MARK_PROMPT = "PLANTED-PROMPT-7c1d"
MARK_OUTPUT = "PLANTED-OUTPUT-9e2f"
MARK_ERROR = "PLANTED-ERROR-MESSAGE-4b8a"

_RAW = re.compile(r'"@@RAW:([^"@]*)@@"')


class Raw(str):
    """A number written with exactly these characters (`0.16840`), so a document that was parsed
    and written again is seen."""


def dumps(value: Any, *, indent: int | None = None) -> str:
    def mark(held: Any) -> Any:
        if isinstance(held, Raw):
            return f"@@RAW:{held}@@"
        if isinstance(held, Mapping):
            return {key: mark(v) for key, v in held.items()}
        if isinstance(held, (list, tuple)):
            return [mark(v) for v in held]
        return held

    return _RAW.sub(r"\1", json.dumps(mark(value), indent=indent, separators=None if indent else (",  ", ":  "), ensure_ascii=False))


def plain(value: Any) -> Any:
    return json.loads(dumps(value))


def make_id(kind: str, *parts: str) -> str:
    return fake.make_id(kind, *parts)


def record(schema: str, kind: str, name: str | None, *, at: str = AT, by: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return {"schema": f"poisson.api.{schema}/1", "id": make_id(kind, name or "", at), "name": name, "tenant": "local",
            "install": INSTALL, "by": dict(by) if by else {"id": "local", "name": None}, "created_at": at}


# ---------------------------------------------------------------- Prove's documents

def cell(scenario: str, verdict: str = "unchanged", *, a: int = 23, b: int = 23, n: int = REPLICATES, event: str = "resolved",
         q: str = "0.91") -> dict[str, Any]:
    """One condition's cell, in the keys Prove prints for it: its counts are `n_a` and `n_b`,
    with `pairs` under the paired test; whether it was counted is `verdict` and `holm`."""
    return {"config_hash": make_id("cfg", scenario)[4:20], "config": {"scenario": scenario}, "n_a": n, "n_b": n,
            "events_a": a, "events_b": b, "p": Raw(q), "q": Raw(q), "verdict": verdict, "mde": Raw("0.1684"),
            "pairs": n, "holm": verdict != "unchanged"}


#: For each of Prove's eight words: the panel's counts and which scenarios moved, and how.
SHAPES: dict[str, dict[str, Any]] = {
    "worse": {"kinded": True, "moved": [("worse", 23, 13)]},
    "safer": {"kinded": True, "moved": [("safer", 13, 23)]},
    "trade": {"kinded": True, "moved": [("worse", 23, 13), ("safer", 12, 22)]},
    "no significant change": {"kinded": True, "moved": []},
    "too small to tell": {"kinded": True, "moved": []},
    "higher": {"kinded": False, "moved": [("higher", 4, 14)]},
    "lower": {"kinded": False, "moved": [("lower", 14, 4)]},
    "mixed": {"kinded": False, "moved": [("higher", 4, 14), ("lower", 15, 5)]},
}


def diff(verdict: str | None = "worse", *, scenarios: Sequence[str] = SCENARIOS[:3], limit: str | None = "0.1684",
         seeds_match: Any = True, event: str | None = None, schema: str = "poisson-prove.diff/1", n: int = REPLICATES,
         all_moved: bool = False, left_out: Sequence[str] = ()) -> dict[str, Any]:
    """Prove's `diff/1` for one event, in one of the eight words. A kinded word is about
    `resolved`; a kindless one about an event that is neither a success nor a failure."""
    shape = SHAPES[verdict or "no significant change"]
    kinded = shape["kinded"]
    event = event or ("resolved" if kinded else "handoff")
    moved = list(shape["moved"])
    cells = []
    for i, name in enumerate(scenarios):
        how = moved[i] if i < len(moved) else (moved[0] if all_moved and moved else None)
        cells.append(cell(name, event=event, n=n) if how is None else cell(name, how[0], a=how[1], b=how[2], event=event, q="0.0004", n=n))
    count = {w: sum(c["verdict"] == w for c in cells) for w in ("safer", "worse", "higher", "lower", "unchanged")}
    # Prove prints all five counts on every panel: `n_safer` and `n_worse` are null for an event
    # that is neither a failure nor a success, and `kind` says which it is.
    panel: dict[str, Any] = {"event": event, "n_safer": count["safer"] if kinded else None, "n_worse": count["worse"] if kinded else None,
                             "n_unchanged": count["unchanged"],
                             "max_mde_unchanged": None if limit is None or not count["unchanged"] else Raw(limit),
                             "kind": "success" if kinded else None, "n_higher": count["higher"], "n_lower": count["lower"], "cells": cells}
    sentence = f"{event}: {verdict} (paired test on shared seeds)" if verdict else None
    doc = {"schema": schema, "verdict": verdict, "sentence": sentence, "method": "mcnemar_bh", "method_chosen": "default",
           "seed_identity_match": seeds_match, "unpaired_analysis": seeds_match is not True, "q": Raw("0.05"), "n_tests": len(cells),
           "non_event": None, "events": [event], "by_event": {event: panel}}
    if left_out:
        doc["left_out"] = list(left_out)
    doc["next"] = []
    if seeds_match is None:
        del doc["seed_identity_match"]
    return doc


def check(passed: bool | None = False, *, verdict: str = "worse", fail_on: str = "worse", events: Sequence[str] = ("did_not_resolve",)) -> dict[str, Any] | None:
    """Prove's `check/1` as F10 reads it: `passed`, and `fail_on` as the one word Prove prints.
    Its own `verdict` is `passed` or `failed`; `verdict` here is the comparison's word, which
    Prove's sentence carries. `events` are the events the gate was asked about, and `runs` the
    two runs by id, as Prove 0.6.0 prints them. `None` is a check Prove refused, which gave no
    document."""
    if passed is None:
        return None
    return {"schema": "poisson-prove.check/1", "verdict": "passed" if passed else "failed", "sentence": f"check: {verdict}; fail on {fail_on}",
            "passed": passed, "fail_on": fail_on, "events": list(events), "runs": {"a": "prove-run-base-7", "b": "prove-run-arm-3"}}


def sweep(*, rollouts: int, cells: int, replicates: int, total: str | None, cap: str | None) -> dict[str, Any]:
    return {"schema": "poisson-prove.sweep/1", "verdict": "plan", "sentence": f"{rollouts:,} rollouts: {cells} cells x {replicates} replicates on local",
            "run_id": "20261121T090000Z-1a2b", "run_name": "planned",
            "plan": {"rollouts": rollouts, "cells": cells, "replicates": replicates, "backend": "local", "target": "agent/app.py:answer",
                     "cost": "about $9.99", "lines": []},
            "cost": {"compute_usd": Raw("0.0"), "agent_usd_per_rollout": None if total is None else Raw("0.0085"),
                     "agent_usd": None if total is None else Raw(total), "agent_basis": None if total is None else "spec",
                     "total_usd": None if total is None else Raw(total), "cap_usd": None if cap is None else Raw(cap)},
            "design_mde": {"mde": Raw("0.16840"), "base_rate": Raw("0.25"), "direction": "fall", "test": "mcnemar"}, "next": []}


# ---------------------------------------------------------------- the server's documents

def started(*, client: str = "action", trigger: str = "ci", by_id: str = "action", by_name: str | None = None,
            plan: str | None = None, at: str = AT) -> dict[str, Any]:
    return {"by": {"id": by_id, "name": by_name}, "client": client, "trigger": trigger, "plan": plan, "at": at}


def progress(done: int | None = 72, total: int | None = 72, spent: str | None = "0.61", cap: str | None = "2.00",
             failed: int | None = 0, eta: int | None = None) -> dict[str, Any]:
    return {"episodes_done": done, "episodes_total": total, "spent_usd": spent, "cap_usd": cap, "failed_not_agent": failed, "eta_s": eta}


def job_record(name: str, *, kind: str = "compare", status: str = "done", system: str = SYSTEM, progress_: Mapping[str, Any] | None = None,
               started_: Mapping[str, Any] | None = None, result: Mapping[str, Any] | None = None, stop_reason: str | None = None,
               at: str = AT) -> dict[str, Any]:
    """A job as O25 and O26 answer it."""
    held = dict(started_) if started_ is not None else started(plan=name, at=at)
    out = record("job", "job", name, at=at, by=held["by"])
    out.update(system=system, kind=kind, status=status, started=held, started_at=None if status == "queued" else at,
               ended_at=at if status in ("done", "stopped", "failed") else None,
               progress=dict(progress_) if progress_ is not None else progress(), result=None if result is None else dict(result),
               stop_reason=stop_reason, queued_behind=None, where="this_machine")
    return out


def run_record(name: str, *, role: str, sha: str | None, dirty: bool | None = False, episodes: int = 192, cost: str | None = "1.54",
               system: str = SYSTEM, started_: Mapping[str, Any] | None = None, text: bool = False) -> dict[str, Any]:
    out = record("run", "run", name)
    out.update(system=system, role=role, episodes=episodes, cost_usd=cost, captured={"steps": True, "text": text},
               started=None if started_ is None else dict(started_),
               commit=None if sha is None else {"sha": sha, "branch": "main", "dirty": dirty},
               # Prove 0.5.0's eleven keys of a `runs/1` entry.
               prove={"number": 1, "run_id": "prove-" + name, "run_name": name, "status": "complete", "backend": "local",
                      "target_id": "agent", "t_unit": "turns", "rows": episodes, "no_outcome": 0, "created_at": AT,
                      "poisson_prove_version": "0.5.0"})
    return out


def row(run: str, scenario: str, replicate: int, outcome: str = "resolved") -> dict[str, Any]:
    return {"id": make_id("row", run, scenario, str(replicate)), "scenario": scenario, "replicate": replicate, "seed": 101 + replicate,
            "outcome": outcome, "ended_at": "confirm" if outcome == "resolved" else "refund", "tools_called": ["lookup_order", "check_policy"],
            "rule": "reply.closed" if outcome == "resolved" else None, "error_type": None if outcome == "resolved" else "TimeoutError",
            "cost_usd": "0.0085", "config_hash": make_id("cfg", scenario)[4:20]}


def paged(kind: str, items: Sequence[Any], **more: Any) -> dict[str, Any]:
    return {"schema": "poisson.api.list/1", "tenant": "local", "kind": kind, "items": list(items), "limit": 200, "next_cursor": None,
            "more_on_cloud": None, **more}


def envelope(source: Path, scenarios: Mapping[str, str], *, whole: bool = True, base: str | None = None, head: str | None = None,
             runs: Mapping[str, int | None] | None = None, changes: bool = True,
             days: Mapping[str, tuple[str, str]] | None = None) -> dict[str, Any]:
    """DWN1's answer to the `pull_request` question: the contract fixture's own
    (`upstream/downstream/pull_request.json`), with each scenario's outcome (`reached`,
    `not_seen`, `unknown`) as given, and made the whole answer or not (the fixture's
    other declared repo was not looked at, which is the `not_looked_at_other_repo` line).

    A scenario's runs, 39 unless `runs` says, were recorded from 2026-11-03 to 2026-11-15 where it
    was not seen, and from 2026-11-01 to 2026-11-20 where it is reached, unless `days` says."""
    doc = json.loads(Path(source).read_text(encoding="utf-8"))
    rows, held = [], []
    for name, outcome in scenarios.items():
        seen = (runs or {}).get(name, None if outcome == "unknown" else 39)
        first, last = (days or {}).get(name, ("2026-11-01", "2026-11-20") if outcome == "reached" else ("2026-11-03", "2026-11-15"))
        if seen:
            held.append({"scenario": name, "runs": seen, "since": f"{first}T12:00:00Z", "last_at": f"{last}T11:00:00Z",
                         "reaches": [{"nodes": [], "runs": seen}]})
        rows.append({"scenario": name, "outcome": outcome, "reason": "no_runs" if outcome == "unknown" else None, "runs": seen,
                     "reaching": None if seen is None else (27 if outcome == "reached" else 0),
                     "last_at": None if seen is None else f"{last}T11:00:00Z", "stale": False, "per_change": []})
    doc["walk"]["scenarios"], doc["map"]["scenarios"] = rows, sorted(held, key=lambda row: row["scenario"])
    counts = doc["counts"]["scenarios"]
    counts.update(total=len(rows), reached=sum(o == "reached" for o in scenarios.values()),
                  not_seen=sum(o == "not_seen" for o in scenarios.values()), unknown=sum(o == "unknown" for o in scenarios.values()),
                  with_runs=sum(1 for r in rows if r["runs"] is not None))
    counts["unknown_by_reason"] = {**{key: 0 for key in counts["unknown_by_reason"]}, "no_runs": counts["unknown"]}
    for repo in doc["asked"]["repos"]:
        if whole:
            repo.update(looked_at=True, reason=None)
    if whole:
        doc["counts"]["repos"]["looked_at"] = len(doc["asked"]["repos"])
        doc["counts"]["unmatched_paths"] = doc["counts"]["unmatched_no_node"] = 0
        doc["walk"]["input"]["unmatched_paths"] = []
    if not changes:   # F7's H4: the pull request changes no file the map holds
        doc["counts"].update(changed=0, connected=False)
        doc["counts"]["reaches"] = {key: 0 for key in doc["counts"]["reaches"]}
        doc["walk"].update(changed=[], downstream=[], connected=False)
    if base:
        doc["asked"].update(base=base, merge_bases=[base])
    if head:
        doc["asked"]["head"] = head
    return doc


# ---------------------------------------------------------------- the stand-in server

class Backend(fake.FakeBackend):
    """The shared fake, answering the run's calls from what a test laid.

    systems        folder -> slug, filled by O8 from the folder's own `poisson.toml`
    keys           O5's list
    envelope       DWN1's answer O19 gives (a mapping), or `refuse_downstream`, an error document's
                   `(status, error, reason, sentence, next)`
    baseline       `None` (O31 answers `not_found`, `no_baseline`), or `{name, sha, dirty, replicates}`
    estimate       the plan's `estimate_usd`; `not_ready` its `not_ready` or `None`
    statuses       what the job reads at O24 and at each O26 after it, the last one for good
    ending         the job's end: `{stop_reason, progress, log, result}`
    prove, checks  the comparison's `diff/1`, and `check/1` or `None`
    jobs_before    jobs already in the server's records, for the month's count
    """

    def __init__(self) -> None:
        fx = types.SimpleNamespace(install=INSTALL, now=NOW, system=SYSTEM)
        super().__init__(fx, "home")  # type: ignore[arg-type]
        self.origin = f"http://{self.host}"
        #: The server's clock. Every time the stand-in stamps (a plan's and a job's `created_at`,
        #: `started.at`, the `Date` header of each answer) is read from it, and a test may move it.
        self.now: datetime.datetime = NOW
        backend = self
        self._server.RequestHandlerClass.date_time_string = lambda handler, timestamp=None: backend.now.strftime("%a, %d %b %Y %H:%M:%S GMT")
        self.systems: dict[str, str] = {}
        self.scenarios: list[str] = list(SCENARIOS)   # the setup's scenarios, in its order
        self.keys: list[dict[str, Any]] = [{"name": "CS_AGENTS_MODEL_KEY", "needed_for": "model", "found": True, "where": "shell"}]
        self.envelope: Mapping[str, Any] | None = None
        self.refuse_downstream: tuple[int, str, str | None, str, str | None] | None = None
        self.baseline: dict[str, Any] | None = None
        self.estimate: str | None = "0.61"
        self.not_ready: dict[str, Any] | None = None
        self.statuses: list[str] = ["done"]
        self.ending: dict[str, Any] = {}
        self.prove: dict[str, Any] = diff("worse")
        self.check: dict[str, Any] | None = check(False)
        self.label: str | None = "offer compensation sooner"
        self.setup_behind: int | None = 0
        self.fail_on: list[str] | None = ["worse"]
        self.text = False                        # whether the runs captured text (O40 has content)
        self.jobs_before: list[dict[str, Any]] = []
        self.plans: dict[str, dict[str, Any]] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self.polls: dict[str, int] = {}
        self.keys_seen: dict[str, str] = {}      # Idempotency-Key of O24 -> job
        self.plan_keys: dict[str, str] = {}      # Idempotency-Key of O20 -> plan
        self.stopped: list[str] = []
        self.fail: dict[str, tuple[int, str, str | None, str, str | None]] = {}

    # ---- what was received

    @property
    def asked(self) -> list[str | None]:
        return [seen.call.id if seen.call else None for seen in self.requests]

    def of(self, *ids: str) -> list[fake.Seen]:
        return [seen for seen in self.requests if seen.call is not None and seen.call.id in ids]

    def bodies(self, id: str) -> list[dict[str, Any]]:
        return [seen.json for seen in self.of(id)]

    def clients(self) -> set[str | None]:
        return {seen.headers.get("x-poisson-client") for seen in self.requests if seen.call is not None and seen.call.id not in ("O1", "O2")}

    # ---- answering

    def _answer(self, seen: fake.Seen, match: Any) -> Any:
        call = seen.call
        authorised = call is not None and (not call.token or seen.headers.get("authorization") == f"Bearer {self.token}")
        if call is not None and authorised and call.id in self.fail:
            status, error, reason, sentence, next_ = self.fail[call.id]
            return self._error(status, error, sentence, reason, next_)
        if call is not None and authorised and call.id in NEVER:
            return self._error(403, "not_allowed", "This client is not allowed to make this call.")
        return super()._answer(seen, match)

    def stamp(self) -> str:
        return self.now.strftime("%Y-%m-%dT%H:%M:%SZ")

    def _not_found(self, reason: str | None = None, sentence: str = "There is no record of that name.") -> Any:  # type: ignore[override]
        return self._error(404, "not_found", sentence, reason)

    def _O1(self, s: Any, m: Any, b: Any) -> Any:
        return {"schema": "poisson.api.health/1", "ok": True, "started_at": AT}

    def _O2(self, s: Any, m: Any, b: Any) -> Any:
        return {"schema": "poisson.api.contract/1", "contract": "1.1", "backend": {"name": "poisson-labs", "version": "0"},
                "calls": [], "features": [], "tools": [], "limits": {"tenants": 1, "tokens": 1}}

    def _O5(self, s: Any, m: Any, b: Any) -> Any:
        return {"schema": "poisson.api.keys/1", "keys": copy.deepcopy(self.keys)}

    def _system(self, slug: str) -> dict[str, Any]:  # type: ignore[override]
        out = record("system", "sys", slug)
        out.update(state="measured" if self.baseline else "set_up", problem=None,
                   baseline=None if not self.baseline else {"name": self.baseline["name"]}, latest=None, changed_parts=[],
                   setup_behind=self.setup_behind, project=None)
        return out

    def _O6(self, s: Any, m: Any, b: Any) -> Any:
        return paged("system", [self._system(slug) for slug in dict.fromkeys(self.systems.values())])

    def _O7(self, s: Any, m: Any, b: Any) -> Any:
        return self._system(m["system"]) if m["system"] in self.systems.values() else self._not_found()

    def _O8(self, s: Any, m: Any, b: Any) -> Any:
        where = (b or {}).get("dir")
        setup = Path(str(where)) / "poisson.toml"
        if not isinstance(where, str) or not setup.is_file():
            return self._error(409, "refused", "That folder holds no poisson.toml.", "no_setup")
        slug = tomllib.loads(setup.read_text(encoding="utf-8"))["system"]["name"]
        known = where in self.systems
        self.systems[where] = slug
        return (200 if known else 201), "application/json", self._system(slug)

    def _O19(self, s: Any, m: Any, b: Any) -> Any:
        if self.refuse_downstream is not None:
            status, error, reason, sentence, next_ = self.refuse_downstream
            return self._error(status, error, sentence, reason, next_)
        doc = plain(self.envelope)
        self.downstream_envelope = doc
        if (b or {}).get("brief"):
            doc = {key: held for key, held in doc.items() if key not in ("map", "walk")}
        out = record("downstream", "dwn", None)
        folder = next((where for where, slug in self.systems.items() if slug == m["system"]), "/srv/runner/work")
        # F7's `ran` line holds folder paths of this machine.
        return {**out, "ran": f"poisson-graph downstream --pr --base {(b or {}).get('base')} --head {(b or {}).get('head')} "
                              f"--setup {folder}/poisson.toml --environment local --as-of 2026-11-14T12:00:00Z --here cs-agents "
                              f"--layer {folder}/.poisson/upstream/layer.json --min-runs 30", "downstream": doc}

    def _O20(self, s: Any, m: Any, b: Any) -> Any:
        given = b if isinstance(b, dict) else {}
        key = s.headers.get("idempotency-key")
        if key and key in self.plan_keys:      # the same request again: the first answer again
            return 201, "application/json", dumps(self.plans[self.plan_keys[key]]).encode("utf-8")
        kind = given.get("kind", "compare")
        word = {"baseline": "base"}.get(kind, kind)
        name = f"{m['system']}-{word}-{8 + len(self.plans)}"
        scenarios = given.get("scenarios")
        covers = list(scenarios) if scenarios is not None else list(self.scenarios)
        replicates = (self.baseline or {}).get("replicates", REPLICATES)
        cap = given.get("cap_usd", "60.00")
        out = record("plan", "pln", name, at=self.stamp())
        out.update(
            system=m["system"], kind=kind, arm=given.get("arm") if kind == "compare" else None, from_node=None, scenarios=scenarios,
            where=given.get("where", "this_machine"),
            does={"kind": kind, "against": self.baseline["name"] if kind == "compare" and self.baseline else None},
            calls={"client": "openai", "model": "gpt-4.1"}, episodes=len(covers) * replicates, estimate_usd=self.estimate,
            estimate_source=None if self.estimate is None else "spec", cap_usd=cap, covers=covers,
            leaves_out=[one for one in self.scenarios if one not in covers],
            sweep=sweep(rollouts=len(covers) * replicates, cells=len(covers), replicates=replicates, total=self.estimate, cap=cap),
            keys=copy.deepcopy(self.keys), ready=self.not_ready is None, not_ready=copy.deepcopy(self.not_ready),
            approve_with={"command": f"poisson approve {name}", "url": f"{self.origin}/{m['system']}/runs/{name}"},
            expires_at=EXPIRES, made_by=s.headers.get("x-poisson-client"), replaced_by=None, job=None,
            ran="poisson-prove sweep --dry-run --max-cost " + str(cap) + " --json")
        self.plans[name] = out
        if key:
            self.plan_keys[key] = name
        return 201, "application/json", dumps(out).encode("utf-8")

    def _O21(self, s: Any, m: Any, b: Any) -> Any:
        return paged("plan", [plain(p) for p in self.plans.values() if p["system"] == m["system"]])

    def _O22(self, s: Any, m: Any, b: Any) -> Any:
        held = self.plans.get(m["plan"])
        return self._not_found() if held is None else (200, "application/json", dumps(held).encode("utf-8"))

    def _state(self, name: str) -> dict[str, Any]:
        """The job as it reads now: its scripted status for this poll, and its end when it ends."""
        job = self.jobs[name]
        if name in self.stopped:
            status = "stopped"
        else:
            status = self.statuses[min(self.polls[name], len(self.statuses) - 1)]
        plan = self.plans[name]
        total = plan["episodes"]
        out = {**job, "status": status, "started_at": None if status == "queued" else AT}
        ended = status in ("done", "stopped", "failed")
        done = total if status == "done" else (0 if status == "queued" else max(1, total // 3))
        out["progress"] = progress(done, total, "0.61" if ended else None, plan["cap_usd"])
        if ended:
            out["ended_at"] = AT
            out["stop_reason"] = "person" if name in self.stopped else self.ending.get("stop_reason")
            out["progress"].update(self.ending.get("progress") or {})
            if status == "done":
                out["result"] = self.ending.get("result", self._result(name, plan))
        return out

    def _result(self, name: str, plan: Mapping[str, Any]) -> dict[str, Any]:  # type: ignore[override]
        if plan["kind"] == "baseline":
            return {"kind": "baseline", "id": make_id("run", name), "name": name}
        return {"kind": "comparison", "id": make_id("cmp", name), "name": name, "verdict": self.prove.get("verdict"),
                "sentence": self.prove.get("sentence")}

    def _O24(self, s: Any, m: Any, b: Any) -> Any:
        plan = self.plans.get(m["plan"])
        client = s.headers.get("x-poisson-client")
        if plan is None:
            return self._not_found()
        key = s.headers.get("idempotency-key")
        if key and key in self.keys_seen:
            return 202, "application/json", plain(self._state(self.keys_seen[key]))
        if plan["made_by"] != client:
            return self._error(403, "not_allowed", "This client is not allowed to make this call.")
        if plan["job"] is not None:
            return self._error(409, "refused", "This plan has already been started.", "started")
        if not plan["ready"]:
            return self._error(409, "refused", (plan["not_ready"] or {}).get("sentence", "This plan is not ready to start."), "not_ready")
        name = plan["name"]
        plan["job"] = name
        now = self.stamp()
        self.jobs[name] = job_record(name, kind=plan["kind"], status="queued", system=plan["system"], at=now,
                                     started_=started(client=client or "", plan=name, at=now))
        self.polls[name] = 0
        if key:
            self.keys_seen[key] = name
        return 202, "application/json", plain(self._state(name))

    def _O25(self, s: Any, m: Any, b: Any) -> Any:
        return paged("job", [plain(self._state(name)) for name in self.jobs] + [copy.deepcopy(j) for j in self.jobs_before])

    def _O26(self, s: Any, m: Any, b: Any) -> Any:
        name = m["job"]
        if name not in self.jobs:
            held = next((j for j in self.jobs_before if name in (j["name"], j["id"])), None)
            return copy.deepcopy(held) if held else self._not_found()
        self.polls[name] += 1
        return plain(self._state(name))

    def _O27(self, s: Any, m: Any, b: Any) -> Any:
        lines = self.ending.get("log") or ["Queued.", "Prove's sweep started."]
        return paged("log_line", [{"n": n + 1, "at": AT, "line": line} for n, line in enumerate(lines)])

    def _O28(self, s: Any, m: Any, b: Any) -> Any:
        name = m["job"]
        if name not in self.jobs:
            return self._not_found()
        self.stopped.append(name)
        self.ending.setdefault("progress", {"episodes_done": 30, "spent_usd": "0.26"})
        return plain(self._state(name))

    # ---- what a finished check reads

    def _names(self, comparison: str) -> tuple[str, str]:
        return (self.baseline or {"name": f"{SYSTEM}-base-7"})["name"], comparison.replace("-compare-", "-arm-")

    def _runs(self, comparison: str) -> dict[str, dict[str, Any]]:
        before, after = self._names(comparison)
        base = self.baseline or {}
        plan = self.plans.get(comparison) or {}
        return {before: run_record(before, role="baseline", sha=base.get("sha"), dirty=base.get("dirty", False),
                                   episodes=len(self.scenarios) * base.get("replicates", REPLICATES), text=self.text),
                after: run_record(after, role="arm", sha=self.ending.get("commit_sha", "0" * 40), episodes=plan.get("episodes", 72),
                                  cost="0.61", started_=started(plan=comparison), text=self.text)}

    def _O29(self, s: Any, m: Any, b: Any) -> Any:
        return paged("run", [plain(r) for name in self.jobs for r in self._runs(name).values()])

    def _run_of(self, key: str) -> tuple[str, dict[str, Any]] | None:
        for comparison in list(self.jobs) or [f"{SYSTEM}-compare-8"]:
            for name, held in self._runs(comparison).items():
                if key in (name, held["id"]):
                    return comparison, held
        return None

    def _O30(self, s: Any, m: Any, b: Any) -> Any:
        found = self._run_of(m["run"])
        return self._not_found() if found is None else (200, "application/json", dumps(found[1]).encode("utf-8"))

    def _O31(self, s: Any, m: Any, b: Any) -> Any:
        if self.baseline is None:
            return self._not_found("no_baseline", "This system has no baseline yet.")
        base = self.baseline
        run = run_record(base["name"], role="baseline", sha=base.get("sha"), dirty=base.get("dirty", False),
                         episodes=len(self.scenarios) * base.get("replicates", REPLICATES))
        del run["prove"]
        doc = plain(sweep(rollouts=run["episodes"], cells=len(self.scenarios), replicates=base.get("replicates", REPLICATES), total="1.54", cap="2.00"))
        doc.update(verdict="done", status="complete", rows=run["episodes"], with_outcome=run["episodes"], no_outcome=0)
        # A baseline's count of resolved conversations, as Prove 0.6.0 prints it. 0.5.0 prints none.
        good = base.get("resolved", run["episodes"] - 12)
        rest = run["episodes"] - good
        doc["outcomes"] = {"by_name": {"resolved": good, "unresolved": rest}, "successes": good, "failures": rest}
        return {"schema": "poisson.api.baseline/1", "run": plain(run), "comparisons": [], "prove": doc}

    def comparison(self, name: str) -> dict[str, Any]:
        """O33's document for the job's comparison."""
        plan = self.plans[name]
        before, after = self._names(name)
        runs = self._runs(name)
        capped = self.ending.get("stop_reason") == "cap"
        doc = None if capped else self.prove
        out = record("comparison", "cmp", name, by={"id": "action", "name": None})
        out.update(
            runs={"before": {k: v for k, v in runs[before].items() if k != "prove"}, "after": {k: v for k, v in runs[after].items() if k != "prove"}},
            arm=plan["arm"], started=started(plan=name), label=self.label, files=["agent/tools.py"],
            verdict=None if doc is None else doc.get("verdict"), sentence=None if doc is None else doc.get("sentence"), prove=doc,
            tested={"scenarios": len(plan["covers"]), "conversations": plan["episodes"], "cost_usd": "0.61", "not_run": plan["leaves_out"]},
            setup_behind=self.setup_behind, stopped="cap" if capped else None,
            ran="poisson-prove diff prove-run-base-7 prove-run-arm-8 --json", not_read=None)
        return out

    def _O33(self, s: Any, m: Any, b: Any) -> Any:
        if m["comparison"] not in self.jobs:
            return self._not_found()
        return 200, "application/json", dumps(self.comparison(m["comparison"])).encode("utf-8")

    def _O32(self, s: Any, m: Any, b: Any) -> Any:
        return paged("comparison", [])

    def _O35(self, s: Any, m: Any, b: Any) -> Any:
        if m["comparison"] not in self.jobs:
            return self._not_found()
        return 200, "application/json", dumps({"schema": "poisson.api.check/1", "check": self.check, "fail_on": self.fail_on}).encode("utf-8")

    def _rows(self, comparison: str, run: str) -> list[dict[str, Any]]:
        covers = self.plans[comparison]["covers"] if comparison in self.plans else list(self.scenarios[:3])
        before, _ = self._names(comparison)
        moved = {c["config"]["scenario"] for p in self.prove["by_event"].values() for c in p["cells"] if c["verdict"] != "unchanged"}
        out = []
        for scenario in covers:
            for replicate in range(3):
                broke = run != before and scenario in moved and replicate == 0
                out.append(row(run, scenario, replicate, "escalated" if broke else "resolved"))
        return out

    def _O38(self, s: Any, m: Any, b: Any) -> Any:
        found = self._run_of(m["run"])
        return self._not_found() if found is None else paged("row", self._rows(found[0], found[1]["name"]))

    def _O39(self, s: Any, m: Any, b: Any) -> Any:
        found = self._run_of(m["run"])
        held = None if found is None else next((r for r in self._rows(found[0], found[1]["name"]) if r["id"] == m["row"]), None)
        if held is None:
            return self._not_found()
        spans = [{"id": "s0", "parent": None, "kind": "agent", "name": "answer", "start_ms": 0, "duration_ms": 900, "status": "ok", "error_type": None},
                 {"id": "s1", "parent": "s0", "kind": "tool", "name": "lookup_order", "start_ms": 10, "duration_ms": 290, "status": "ok", "error_type": None}]
        return {"schema": "poisson.api.row/1", **held, "steps": [{"name": "greet", "kind": "llm"}, {"name": "refund", "kind": "tool"}],
                "spans": spans, "pair": None}

    def _O40(self, s: Any, m: Any, b: Any) -> Any:
        if not self.text:
            return self._error(403, "not_allowed", "Captured text is given only to a call that asks for it by name.", "content")
        return {"schema": "poisson.api.content/1", "items": [
            {"step": 0, "span_id": "s0", "role": "prompt", "content": {"untrusted": True, "text": MARK_PROMPT, "truncated": False}},
            {"step": 0, "span_id": "s0", "role": "output", "content": {"untrusted": True, "text": MARK_OUTPUT, "truncated": False}},
            {"step": 1, "span_id": "s1", "role": "error", "content": {"untrusted": True, "text": MARK_ERROR, "truncated": False}}]}

    def _O36(self, s: Any, m: Any, b: Any) -> Any:
        return {"schema": "poisson.api.where/1", "captured": False, "setting": "[capture] instrument", "where": None, "steps": None, "ran": None}

    def _O37(self, s: Any, m: Any, b: Any) -> Any:
        if m["comparison"] not in self.jobs:
            return self._not_found()
        side = {"captured": True, "setting": None, "where": {"schema": "poisson-trace.where/1", "verdict": "ok", "sentence": "where runs stop",
                                                             "by": "step", "steps": [{"name": "refund", "stopped": 10}]},
                "steps": [{"name": "greet", "rows": 72}, {"name": "refund", "rows": 62}]}
        return 200, "application/json", dumps({"schema": "poisson.api.where/1", "before": side, "after": side,
                                               "compare": {"schema": "poisson-trace.compare/1", "verdict": "ok", "sentence": "one step moved"},
                                               "ran": "poisson-trace compare prove-run-base-7 prove-run-arm-8 --json --by step"}).encode("utf-8")

    def _O44(self, s: Any, m: Any, b: Any) -> Any:
        if m["comparison"] not in self.jobs:
            return self._not_found()
        before, after = self._names(m["comparison"])
        left = {(r["scenario"], r["seed"]): r for r in self._rows(m["comparison"], before)}
        right = {(r["scenario"], r["seed"]): r for r in self._rows(m["comparison"], after)}

        def side(r: dict[str, Any] | None) -> dict[str, Any] | None:
            return None if r is None else {"row": r["id"], "outcome": r["outcome"], "ended_at": r["ended_at"], "config_hash": r["config_hash"],
                                           "replicate": r["replicate"]}

        return paged("pair", [{"scenario": k[0], "seed": k[1], "before": side(left.get(k)), "after": side(right.get(k))} for k in left])


def _unquoted(handler: Any) -> Any:
    def answer(self: Backend, s: Any, m: Mapping[str, str], b: Any) -> Any:
        return handler(self, s, {key: urllib.parse.unquote(value) for key, value in m.items()}, b)

    return answer


for _name in [name for name in vars(Backend) if re.fullmatch(r"_O\d+", name)]:
    setattr(Backend, _name, _unquoted(getattr(Backend, _name)))
