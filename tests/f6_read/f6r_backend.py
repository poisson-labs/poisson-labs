"""The stand-in local server the read tools' unit tests run the MCP server and the chat against.

It is the shared contract tests' fake backend (`poisson_contract_tests.fake.FakeBackend`): the
same loopback server, the same token check, the same record of every request. What it answers
is replaced: the shared fake's documents are not the shapes the built local server serves, and
its `diff/1` is not Prove's. Here each of the twelve read calls answers a document in the local
server's own shape (`src/poisson_labs/server/_calls.py`, held by `tests/f0_server/`), with
Prove's and Trace's published documents inside (`tests/f5_words/f5_documents.py`).

Two things it answers are not yet the built server's (both listed as waiting in `README.md`):
O37 carries Trace's `compare/1` only when `max_mde_hr` is asked, and then with that figure in it
(contract 1.2); and O40's answer for text that was not captured names the setting that turns
capture on.

It runs no tool, holds no key and spends nothing.
"""

from __future__ import annotations

import copy
import datetime
import sys
import types
import urllib.parse
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from poisson_contract_tests import fake

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "f5_words"))

import f5_documents as d  # noqa: E402

#: O9 is the setup file as the server reads it: a run on its own names no success outcome, the setup does.
# O49 and O50 read a system's experiments: `verdict` asks for them when no change is measured
# against a baseline, to read the newest finished experiment in place of saying nothing is.
READ_CALLS = ("O1", "O2", "O6", "O9", "O31", "O32", "O33", "O35", "O36", "O37", "O38", "O40", "O44", "O49", "O50")
NOT_FOUND = "There is no record of that name."
NO_BASELINE = "This system has no baseline yet."
TEXT_SETTING = "[capture] text"


class World:
    """What is on the machine: systems, each with its baseline, its comparisons newest first,
    and each run's conversations and Trace documents."""

    def __init__(self) -> None:
        self.systems: list[dict[str, Any]] = []
        self.baselines: dict[str, dict[str, Any]] = {}  # system -> O31
        self.comparisons: dict[str, list[dict[str, Any]]] = {}  # system -> O33s, newest first
        self.checks: dict[str, dict[str, Any]] = {}  # comparison -> O35
        self.rows: dict[str, list[dict[str, Any]]] = {}  # run -> O38's rows
        self.ended: dict[str, int] = {}  # row id -> the index, from 0, of the step it ended at
        self.steps: dict[tuple[str, str | None], list[dict[str, Any]]] = {}  # (run, scenario) -> Trace's steps
        self.names: dict[str, Sequence[str]] = {}  # run -> the server's step names
        self.items: dict[tuple[str, str], dict[str, Any]] = {}  # (run, "hash:replicate") -> a timings item
        self.unlisted: dict[tuple[str, str], str] = {}  # (run, "hash:replicate") -> Trace's why word
        self.captured: dict[str, bool] = {}  # run -> steps captured
        self.trace: dict[str, dict[str, Any]] = {}  # comparison -> compare/1's `comparison`
        self.content: dict[str, list[tuple[int | None, str, str]]] = {}  # row id -> its text
        self.cannot_say: Sequence[str] = d.CANNOT_SAY
        self.underscore = "intact"  # or "changed", "removed"
        #: The server's own counts beside Trace's document, made unlike Trace's: a reader of them
        #: for the step, `died` or `reached` is seen.
        self.skew = False
        #: Runs none of whose conversations failed: the server does not ask Trace of them and serves
        #: `where: null` beside its own per-step counts (counted from 0).
        self.untraced: set[str] = set()
        #: `[outcomes] success` in the system's setup file.
        self.success = "resolved"

    # ---- building

    def add_system(self, item: Mapping[str, Any], *, baseline: Mapping[str, Any] | None = None) -> None:
        self.systems.append(dict(item))
        self.comparisons.setdefault(item["name"], [])
        if baseline is not None:
            self.baselines[item["name"]] = dict(baseline)

    def add_comparison(self, system: str, comparison: Mapping[str, Any], *, check: Mapping[str, Any] | None = None) -> None:
        """Newest first: each comparison added is newer than those before it."""
        self.comparisons[system].insert(0, dict(comparison))
        if check is not None:
            self.checks[comparison["name"]] = dict(check)

    def add_rows(self, run: str, rows: Sequence[Mapping[str, Any]], ended: Mapping[str, int] | None = None) -> None:
        self.rows.setdefault(run, []).extend(dict(r) for r in rows)
        for r in rows:
            name = r["ended_at"]
            if ended is not None and name in ended:
                self.ended[r["id"]] = ended[name]

    def comparison(self, key: str) -> dict[str, Any] | None:
        for held in self.comparisons.values():
            for one in held:
                if key in (one["name"], one["id"]):
                    return one
        return None

    def run(self, key: str) -> str | None:
        for name in self.rows:
            if key in (name, d.make_id("run", name)):
                return name
        for held in self.baselines.values():
            if key in (held["run"]["name"], held["run"]["id"]):
                return held["run"]["name"]
        for held in self.comparisons.values():
            for one in held:
                for side in ("before", "after"):
                    if key in (one["runs"][side]["name"], one["runs"][side]["id"]):
                        return one["runs"][side]["name"]
        return None


def worse_world(*, comparisons: bool = True, baseline: bool = True) -> World:
    """One system, `cs-agents`, with a baseline and two measured changes: #2, too small to tell,
    and #3, the newest, in which `refund_request` got worse (`f5_documents`' worse comparison).
    Steps and text are captured. `seat_change`'s run on the change's side captured no steps."""
    world = World()
    state = "measured" if comparisons and baseline else ("baseline" if baseline else "set_up")
    world.add_system(d.system(d.SYSTEM, state, verdict="worse", changed_parts=["prompt:refunds-prompt"], behind=0),
                     baseline=d.baseline() if baseline else None)
    if not (comparisons and baseline):
        if baseline:
            before, _ = d.worse_rows()
            world.add_rows(f"{d.SYSTEM}-base-1", before, {"close": 3, "lookup_order": 1})
            world.steps[(f"{d.SYSTEM}-base-1", None)] = [d.step(1, 12), d.step(2, 12, 1), d.step(3, 11), d.step(4, 11, 0, 11)]
            world.steps[(f"{d.SYSTEM}-base-1", "refund_request")] = world.steps[(f"{d.SYSTEM}-base-1", None)]
            world.names[f"{d.SYSTEM}-base-1"] = d.STEP_NAMES
        return world
    small = d.diff("too small to tell", d.panel("resolved", [d.cell(name, mde=0.5501 if name == "lost_bag" else 0.41) for name in d.SCENARIOS]),
                   sentence="resolved: 0 safer, 0 worse (paired test on shared seeds)")
    world.add_comparison(d.SYSTEM, d.comparison(small, name=f"{d.SYSTEM}-compare-2", label="shorter greeting", at="2026-11-20T09:00:00Z",
                                                started=d.started("person", "chat")),
                         check=d.o35(d.check(True)))
    world.add_comparison(d.SYSTEM, d.comparison(d.worse_diff(), started=d.started("person", "cli", plan=f"{d.SYSTEM}-compare-3")),
                         check=d.o35(d.check(False)))
    before, after = d.worse_rows()
    ended = {"greet": 0, "lookup_order": 1, "issue_refund": 2, "close": 3}
    base, arm = f"{d.SYSTEM}-base-1", f"{d.SYSTEM}-arm-3"
    world.add_rows(base, before, ended)
    world.add_rows(arm, after, ended)
    for n, name in enumerate(("seat_change", "lost_bag", "irregular_ops")):
        for run_name in (base, arm):
            world.add_rows(run_name, [d.row(run_name, name, k, 101 + k, "resolved" if k else "escalated",
                                            ended_at="close" if k else "lookup_order") for k in range(3)], ended)
    world.steps[(arm, "refund_request")] = [d.step(1, 12, 1), d.step(2, 11, 2), d.step(3, 9, 5), d.step(4, 4, 0, 4)]
    world.steps[(base, "refund_request")] = [d.step(1, 12), d.step(2, 12, 1), d.step(3, 11), d.step(4, 11, 0, 11)]
    world.steps[(arm, None)] = [d.step(1, 21, 1), d.step(2, 20, 5), d.step(3, 15, 5), d.step(4, 10, 0, 10)]
    world.steps[(base, None)] = [d.step(1, 21), d.step(2, 21, 4), d.step(3, 17), d.step(4, 17, 0, 17)]
    for name in ("lost_bag", "irregular_ops", "seat_change"):
        world.steps[(arm, name)] = [d.step(1, 3), d.step(2, 3, 1), d.step(3, 2), d.step(4, 2, 0, 2)]
        world.steps[(base, name)] = [d.step(1, 3), d.step(2, 3, 1), d.step(3, 2), d.step(4, 2, 0, 2)]
    world.names[arm] = world.names[base] = d.STEP_NAMES
    # Change #2's side: the baseline's conversations over again, so nothing moved.
    small_arm = f"{d.SYSTEM}-arm-2"
    world.add_rows(small_arm, [{**r, "id": d.make_id("row", small_arm, r["scenario"], str(r["replicate"]))} for r in world.rows[base]], ended)
    for (run_name, scenario), held in list(world.steps.items()):
        if run_name == base:
            world.steps[(small_arm, scenario)] = held
    world.names[small_arm] = d.STEP_NAMES
    for r in world.rows[small_arm]:
        kinds = ("llm", "tool", "tool", "llm")[: ended[r["ended_at"]] + 1]
        world.items[(small_arm, f"{r['config_hash']}:{r['replicate']}")] = d.item(
            r["scenario"], r["replicate"], r["seed"], end="died" if r["outcome"] != "resolved" else "ended", kinds=kinds)
    for r in after:
        kinds = ("llm", "tool", "tool", "llm")[: ended[r["ended_at"]] + 1]
        world.items[(arm, f"{r['config_hash']}:{r['replicate']}")] = d.item(
            "refund_request", r["replicate"], r["seed"], end="died" if r["outcome"] != "resolved" else "ended", kinds=kinds)
        world.content[r["id"]] = [(0, "prompt", f"PCT-TEXT the customer of seed {r['seed']} asks for a refund"),
                                  (len(kinds) - 1, "output", f"PCT-TEXT the system answers seed {r['seed']}")]
    for r in before:
        world.content[r["id"]] = [(0, "output", f"PCT-TEXT the baseline answers seed {r['seed']}")]
    world.trace[f"{d.SYSTEM}-compare-3"] = d.trace_comparison("different", direction=d.EARLIER, p=0.004, mde_hazard_ratio=1.8712)
    world.trace[f"{d.SYSTEM}-compare-2"] = d.trace_comparison("too small to tell", p=0.78, mde_hazard_ratio=4.1234)
    return world


class Backend(fake.FakeBackend):
    """The shared fake, answering the read tools' calls from a `World`.

    `fail` maps a call id to an error document's `(status, error, reason, sentence, next)`: that
    call answers it, as the local server would. `older` (the shared fake's `not_in_this_version`)
    answers 404 `not_in_this_version` for the call ids it holds."""

    def __init__(self, world: World | None = None, *, fail: Mapping[str, tuple[int, str, str | None, str, str | None]] | None = None,
                 older: Sequence[str] = ()) -> None:
        fx = types.SimpleNamespace(install=d.INSTALL, now=datetime.datetime(2026, 11, 21, 9, 0, tzinfo=datetime.UTC), system=d.SYSTEM)
        super().__init__(fx, "home", not_in_this_version=older)  # type: ignore[arg-type]
        self.world = world if world is not None else worse_world()
        self.fail = dict(fail or {})

    # ---- what was received

    @property
    def asked(self) -> list[str]:
        """The id of each call received, in order; `None` for a path that is no call."""
        return [seen.call.id if seen.call else None for seen in self.requests]  # type: ignore[misc]

    def reads(self, *ids: str) -> list[fake.Seen]:
        return [seen for seen in self.requests if seen.call is not None and seen.call.id in ids]

    # ---- answering

    def _answer(self, seen: fake.Seen, match: Any) -> Any:
        call = seen.call
        if call is not None and call.id in self.fail and (not call.token or seen.headers.get("authorization") == f"Bearer {self.token}"):
            status, error, reason, sentence, next_ = self.fail[call.id]
            return self._error(status, error, sentence, reason, next_)
        if call is not None and call.id not in READ_CALLS and call.id not in self.older:
            # Not a call a read tool may make. It is recorded, and answered as refused.
            return self._error(403, "not_allowed", "This client may not make that call.")
        return super()._answer(seen, match)

    def _not_found(self, reason: str | None = None) -> Any:
        return self._error(404, "not_found", NO_BASELINE if reason == "no_baseline" else NOT_FOUND, reason)

    def _trace(self, doc: Any) -> Any:
        if doc is None or self.world.underscore == "intact":
            return doc
        if self.world.underscore == "removed":
            return {k: v for k, v in doc.items() if not k.startswith("_")}
        return {k: (1 if k.startswith("_") else v) for k, v in doc.items()}

    def _O1(self, s: Any, m: Any, b: Any) -> Any:
        return {"schema": "poisson.api.health/1", "ok": True, "started_at": "2026-11-21T09:00:00Z"}

    def _O2(self, s: Any, m: Any, b: Any) -> Any:
        return {"schema": "poisson.api.contract/1", "contract": "1.1", "backend": {"name": "poisson-labs", "version": "0"},
                "calls": [], "features": [], "tools": [], "limits": {"tenants": 1, "tokens": 1}}

    def _O6(self, s: Any, m: Any, b: Any) -> Any:
        return d.paged("system", copy.deepcopy(self.world.systems))

    def _O9(self, s: Any, m: Any, b: Any) -> Any:
        if self._system(m["system"]) is None:
            return self._not_found()
        return {"schema": "poisson.api.setup/1", "parsed": {"outcomes": {"success": self.world.success}}}

    def _system(self, key: str) -> str | None:  # type: ignore[override]
        return next((one["name"] for one in self.world.systems if key in (one["name"], one["id"])), None)

    def _O31(self, s: Any, m: Any, b: Any) -> Any:
        name = self._system(m["system"])
        if name is None:
            return self._not_found()
        held = self.world.baselines.get(name)
        if held is None:
            return self._not_found("no_baseline")
        return {**copy.deepcopy(held), "comparisons": [c["name"] for c in self.world.comparisons[name]]}

    def _O32(self, s: Any, m: Any, b: Any) -> Any:
        name = self._system(m["system"])
        if name is None:
            return self._not_found()
        return d.listed(*self.world.comparisons[name][:10])

    def _O33(self, s: Any, m: Any, b: Any) -> Any:
        held = self.world.comparison(m["comparison"])
        return copy.deepcopy(held) if held else self._not_found()

    def _O35(self, s: Any, m: Any, b: Any) -> Any:
        held = self.world.comparison(m["comparison"])
        if not held:
            return self._not_found()
        return copy.deepcopy(self.world.checks.get(held["name"]) or d.o35(None, fail_on=None))

    def _side(self, run: str, scenario: str | None, timings_of: str | None, *, own_only: bool) -> Any:
        world = self.world
        if world.captured.get(run) is False:
            return d.side(None, captured=False)
        steps = world.steps.get((run, scenario))
        if steps is None:
            return d.side(None) if own_only else None
        if run in world.untraced:
            return {"captured": True, "setting": None, "where": None,
                    "steps": d.server_steps(*world.names.get(run, ()), counts=steps)}
        timings = None
        if timings_of is not None:
            if (run, timings_of) in world.items:
                timings = d.timings(world.items[(run, timings_of)], conversations=steps[0]["reached"])
            elif (run, timings_of) in world.unlisted or not own_only:
                config, _, replicate = timings_of.rpartition(":")
                why = world.unlisted.get((run, timings_of), "not in the run")
                timings = d.timings(not_listed=[{"config_hash": config, "replicate_index": int(replicate), "why": why}],
                                    conversations=steps[0]["reached"])
        doc = d.where(steps, timings=timings, run_name=run, cannot_say=world.cannot_say)
        made = d.side(self._trace(doc), world.names.get(run, ()))
        if world.skew:
            for n, one in enumerate(made["steps"]):
                one["reached"], one["ended_here"] = 70 + n, 70 - n
        return made

    def _O36(self, s: Any, m: Any, b: Any) -> Any:
        run = self.world.run(m["run"])
        if run is None:
            return self._not_found()
        side = self._side(run, s.query.get("scenario"), s.query.get("timings_of"), own_only=False)
        if side is None:
            return self._not_found()
        return d.o36(side)

    def _O37(self, s: Any, m: Any, b: Any) -> Any:
        held = self.world.comparison(m["comparison"])
        if not held:
            return self._not_found()
        scenario, timings_of = s.query.get("scenario"), s.query.get("timings_of")
        before = self._side(held["runs"]["before"]["name"], scenario, timings_of, own_only=True)
        after = self._side(held["runs"]["after"]["name"], scenario, timings_of, own_only=True)
        if scenario is not None and before["where"] is None and after["where"] is None and before["captured"] and after["captured"]:
            return self._not_found()
        compared = None
        asked = s.query.get("max_mde_hr")
        if asked is not None and before["where"] is not None and after["where"] is not None and held["name"] in self.world.trace:
            said = {**self.world.trace[held["name"]], "max_mde_hr": float(asked)}
            compared = self._trace(d.compare(before["where"]["steps"], after["where"]["steps"], said))
        return d.o37(before, after, compared)

    def _O38(self, s: Any, m: Any, b: Any) -> Any:
        run = self.world.run(m["run"])
        if run is None:
            return self._not_found()
        scenario, step, outcome = s.query.get("scenario"), s.query.get("step"), s.query.get("outcome")
        items = []
        for r in self.world.rows.get(run, []):
            if scenario is not None and r["scenario"] != scenario:
                continue
            if outcome is not None and r["outcome"] != outcome:
                continue
            if step is not None and not (r["ended_at"] == step or (step.isdigit() and self.world.ended.get(r["id"]) == int(step))):
                continue
            items.append(copy.deepcopy(r))
        return d.paged("row", items)

    def _O40(self, s: Any, m: Any, b: Any) -> Any:
        run = self.world.run(m["run"])
        row = next((r for r in self.world.rows.get(run or "", []) if r["id"] == m["row"]), None)
        if row is None:
            return self._not_found()
        if s.headers.get("x-poisson-content") != "yes":
            return self._error(403, "not_allowed", "Content needs X-Poisson-Content: yes on this call.", "content")
        limit = int(s.query.get("max_bytes") or 4000)
        held = self.world.content.get(row["id"])
        if not held:
            return {"schema": "poisson.api.content/1", "items": [], "setting": TEXT_SETTING}
        items = []
        for n, (at, role, text) in enumerate(held):
            data = text.encode("utf-8")
            cut = len(data) > limit
            items.append({"step": at, "span_id": f"s-{n}", "role": role,
                          "content": {"untrusted": True, "text": data[:limit].decode("utf-8", "ignore") if cut else text, "truncated": cut}})
        return {"schema": "poisson.api.content/1", "items": items}

    def _O44(self, s: Any, m: Any, b: Any) -> Any:
        held = self.world.comparison(m["comparison"])
        if not held:
            return self._not_found()
        scenario = s.query.get("scenario")

        def rows(side: str) -> list[dict[str, Any]]:
            return [r for r in self.world.rows.get(held["runs"][side]["name"], []) if scenario is None or r["scenario"] == scenario]

        return d.pairs(rows("before"), rows("after"))


def _unquoted(handler: Any) -> Any:
    def answer(self: Backend, s: Any, m: Mapping[str, str], b: Any) -> Any:
        return handler(self, s, {key: urllib.parse.unquote(value) for key, value in m.items()}, b)

    return answer


# A name in a path arrives percent-encoded; the local server reads it decoded.
for _name in [name for name in vars(Backend) if name.startswith("_O")]:
    setattr(Backend, _name, _unquoted(getattr(Backend, _name)))
