"""The documents the answer builders' tests are run on, built by hand from what each tool publishes.

Nothing here runs Prove or Trace. Each builder writes a document in the tool's own published
shape, with made-up names and numbers:

- **Prove's `poisson-prove.diff/1`** as `diff --json` prints it (Prove's `docs/artifact-format.md`
  and `docs/commands/diff.md`): the per-event panel's nineteen keys and each cell's forty-seven,
  in Prove's order, with the scenario as the one axis of `config`. `check/1` as `check --json`
  prints it. `sweep/1` and `runs/1` hold what they hold today, which is no count of an outcome.
- **Trace's `poisson-trace.where/1` and `poisson-trace.compare/1`** as Trace publishes them:
  `steps`, `timings` in the named form, their `parents`, the four `cannot_say` sentences, and the
  underscore keys nobody may read.
- **The contract's documents** (O6, O31, O32, O33, O35, O36, O37, O38, O40, O44) in the shape the
  built local server serves them (`src/poisson_labs/server/_calls.py`, frozen by
  `tests/f0_server/`).

What a tool has not released is not written in. The tests that need it read it from `WAITING`
below, find nothing, and fail saying what they wait on. Every entry of `WAITING` is now filled
from what has been released since: Prove 0.5.0's `left_out` in `diff/1`, contract 1.2's
`tested.planned` and `tested.cap_usd` on a comparison, and Prove 0.6.0's count of resolved
conversations in a finished sweep's `outcomes`.

Tests in `tests/f6_read/` and `tests/f4_chat/` import this module too, so the three suites are
run on the same documents.
"""

from __future__ import annotations

import copy
import hashlib
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

DIFF = "poisson-prove.diff/1"
CHECK = "poisson-prove.check/1"
SWEEP = "poisson-prove.sweep/1"
WHERE = "poisson-trace.where/1"
COMPARE = "poisson-trace.compare/1"
COMPARISON = "poisson.api.comparison/1"

SYSTEM = "cs-agents"
INSTALL = "ins_0123456789abcdefghjkmnpqrs"
TENANT = "local"
BY = {"id": "local", "name": None}

#: What each waiting test reads, and where it would be once released. A value is `None` until
#: then, and is filled from the released document after: the keys as that document writes them,
#: with made-up names and numbers.
WAITING: dict[str, Any] = {
    # Prove 0.5.0's `left_out`, as `diff --json` prints it: a list of outcome names at the top
    # of `diff/1`, sorted, after `events` and present only when an outcome was left out. They
    # are the outcomes the runs declare or hold that the comparison's events do not include.
    "prove.left_out": {"left_out": ["escalated", "handed_off"]},
    # A baseline's count of resolved conversations, as Prove 0.6.0 prints it in a finished
    # `sweep/1`: `outcomes` with `by_name`, `successes` and `failures`, each a whole number, or
    # `null` for a kind the run declares none of. `n` is the sweep's `rows`, `k` its successes.
    "prove.baseline_resolved": {"n": 48, "k": 41,
                                "prove": {"outcomes": {"by_name": {"resolved": 41, "wrong_refund": 5, "escalated": 2},
                                                       "successes": 41, "failures": 7}}},
    # Contract 1.2's comparison (O33): `tested.planned`, the conversations the job planned, and
    # `tested.cap_usd`, the cap it ran under, beside the conversations done and what was spent.
    "contract.stopped": {"tested": {"planned": 72, "cap_usd": "5.00"}},
}

CANNOT_SAY = (
    "The step index is where the run stopped, not why. A run that died at a tool step may have gone wrong "
    "three steps earlier.",
    "Capped runs are censored at their last recorded step. If they would have died soon after, the curve is "
    "optimistic by that much. A run that timed out ends where it stopped, counted beside the kinds and not "
    "as a death; the header counts both.",
    "Excluded rows are not on the curve; the header counts them by reason.",
    "On one run, this is a description. Only a comparison of two stored runs on the same cells says whether "
    "anything moved, and only within what it could not have detected.",
)
EARLIER = "runs die later in A (before) than in B (after): runs die earlier in B"
LATER = "runs die earlier in A (before) than in B (after): runs die later in B"
NO_DIRECTION = "no direction"
CAPTURE_SETTING = "[capture] instrument"


def make_id(kind: str, *parts: str) -> str:
    """An id of the contract's form: the kind, an underscore, 26 characters."""
    digest = hashlib.sha256("/".join((kind, *parts)).encode()).hexdigest()
    return f"{kind}_{digest[:26]}"


def config_hash(scenario: str) -> str:
    return hashlib.sha256(f"scenario={scenario}".encode()).hexdigest()[:16]


# --- Prove: diff/1 ----------------------------------------------------------------------------------


def cell(
    scenario: str,
    verdict: str = "unchanged",
    *,
    before: tuple[int, int] = (9, 12),
    after: tuple[int, int] = (9, 12),
    q: float = 0.62,
    p: float = 0.41,
    mde: float | None = 0.3334,
    mde_rise: float | None = None,
    mde_fall: float | None = None,
    rise_note: str | None = None,
    fall_note: str | None = None,
    **more: Any,
) -> dict[str, Any]:
    """One cell of `by_event.<event>.cells`, with Prove's forty-seven keys in Prove's order.
    `before` and `after` are `(events, n)`. With `mde` a number and neither direction given, both
    directions hold it, as Prove writes a two-sided limit."""
    events_a, n_a = before
    events_b, n_b = after
    if mde is not None and mde_rise is None and mde_fall is None and rise_note is None and fall_note is None:
        mde_rise = mde_fall = mde
    rate_a, rate_b = events_a / n_a, events_b / n_b
    direction = "unchanged" if verdict == "unchanged" else ("higher" if rate_b > rate_a else "lower")
    made = {
        "config_hash": config_hash(scenario),
        "config": {"scenario": scenario},
        "n_a": n_a,
        "n_b": n_b,
        "events_a": events_a,
        "events_b": events_b,
        "rate_a": rate_a,
        "rate_b": rate_b,
        "delta": rate_b - rate_a,
        "stat": 2.0,
        "p": p,
        "q": q,
        "verdict": verdict,
        "mde": mde,
        "direction": direction,
        "direction_note": None,
        "pairs": n_a,
        "n01": 0,
        "n10": 2,
        "mde_note": None if mde is not None else (fall_note or rise_note),
        "q_holm": min(1.0, q * 2),
        "holm": verdict != "unchanged",
        "mde_rise": mde_rise,
        "mde_fall": mde_fall,
        "mde_rise_note": rise_note,
        "mde_fall_note": fall_note,
        "mde_test": "mcnemar",
        "mde_basis": "test",
        "mde_level": 0.0125,
        "mde_family": 4,
        "mde_power": 0.8,
        "mde_anchor": "observed baseline",
        "mde_hr": None,
        "p_min": 7.9e-05,
        "flaggable": True,
        "mde_moves_with": None,
        "mde_rise_verdict": mde_rise,
        "mde_fall_verdict": mde_fall,
        "competing_shift": None,
        "ci_lo": -0.21,
        "ci_hi": 0.17,
        "ci_level": 0.9875,
        "ci_method": "tango",
        "share_a": {"value": rate_a, "lo": 0.4, "hi": 0.9, "level": 0.95, "method": "wilson"},
        "share_a_differs": False,
        "share_b": {"value": rate_b, "lo": 0.4, "hi": 0.9, "level": 0.95, "method": "wilson"},
        "share_b_differs": False,
    }
    made.update(more)
    return made


_MOVED = {"success": {"higher": "safer", "lower": "worse"}, "failure": {"higher": "worse", "lower": "safer"}}


def panel(event: str, cells: Sequence[Mapping[str, Any]], *, kind: str | None = "success",
          max_mde_unchanged: Any = "from the cells", **more: Any) -> dict[str, Any]:
    """`by_event.<event>`: Prove's nineteen keys. The counts are counted from the cells given, as
    Prove counts them; a kindless event has `null` for the kinded counts."""
    cells = [dict(c) for c in cells]
    words = [c["verdict"] for c in cells]
    higher = sum(1 for c in cells if c["verdict"] != "unchanged" and c["rate_b"] > c["rate_a"])
    lower = sum(1 for c in cells if c["verdict"] != "unchanged" and c["rate_b"] < c["rate_a"])
    unchanged = [c for c in cells if c["verdict"] == "unchanged" and isinstance(c["mde"], (int, float))]
    if max_mde_unchanged == "from the cells":
        max_mde_unchanged = max((c["mde"] for c in unchanged), default=None)
    worst = next((c["config_hash"] for c in unchanged if c["mde"] == max_mde_unchanged), None)
    made = {
        "event": event,
        "n_safer": None if kind is None else words.count("safer"),
        "n_worse": None if kind is None else words.count("worse"),
        "n_unchanged": words.count("unchanged"),
        "max_mde": max((c["mde"] for c in cells if isinstance(c["mde"], (int, float))), default=None),
        "max_mde_unchanged": max_mde_unchanged,
        "max_mde_unchanged_cell": worst,
        "cause_specific": False,
        "kind": kind,
        "n_higher": higher,
        "n_lower": lower,
        "n_holm_higher": higher,
        "n_holm_lower": lower,
        "n_holm_safer": None if kind is None else words.count("safer"),
        "n_holm_worse": None if kind is None else words.count("worse"),
        "n_unflaggable": 0,
        "together_needed": None,
        "replicates_for_lone_flag": None,
        "cells": cells,
    }
    made.update(more)
    return made


def diff(verdict: str | None, *panels: Mapping[str, Any], schema: str = DIFF, **more: Any) -> dict[str, Any]:
    """Prove's `diff/1`, with the keys the lab reads and those round them, in Prove's order. The
    cells of each panel are put in Prove's order: ascending `config_hash`."""
    by_event = {}
    for one in panels:
        one = dict(one)
        one["cells"] = sorted(one["cells"], key=lambda c: c["config_hash"])
        by_event[one["event"]] = one
    made = {
        "schema": schema,
        "verdict": verdict,
        "sentence": "resolved: 0 safer, 1 worse (paired test on shared seeds)",
        "method": "mcnemar_bh",
        "method_chosen": "default",
        "seed_identity_match": True,
        "unpaired_analysis": False,
        "q": 0.05,
        "t_unit": "tool_calls",
        "horizon": 20.0,
        "n_tests": sum(len(p["cells"]) for p in by_event.values()),
        "n_not_comparable": 0,
        "dropped_a": 0,
        "dropped_b": 0,
        "truncated": 0,
        "inferred": False,
        "non_event": None,
        "events": list(by_event),
        "by_event": by_event,
        "trades": [],
        "coverage": [],
        "intervals": [],
        "interval_level": 0.9875,
        "interval_rule": "benjamini-yekutieli",
        "threshold": 0.2,
        "threshold_source": "recorded",
        "comparison_verdict": verdict,
        "flag_rule": "benjamini-hochberg",
        "verdict_rule": "holm",
        "peeking": [],
        "errors_differ": [],
        "headline": "resolved: 0 safer, 1 worse",
        "next": [],
    }
    made.update(more)
    return made


def prove_order(document: Mapping[str, Any], event: str = "resolved") -> list[str]:
    """The scenarios of an event's cells, in the order Prove wrote them."""
    return [c["config"]["scenario"] for c in document["by_event"][event]["cells"]]


def check(passed: bool, *, fail_on: str = "worse", schema: str = CHECK) -> dict[str, Any]:
    """Prove's `check/1`: `passed` says whether the check passes; `verdict` is `passed` or
    `failed`; the comparison's own word is in `comparison_verdict`."""
    return {
        "schema": schema,
        "verdict": "passed" if passed else "failed",
        "sentence": f"resolved: 1 worse, 0 safer in 4 conditions; fail on {fail_on}",
        "passed": passed,
        "fail_on": fail_on,
        "method": "mcnemar_bh",
        "method_chosen": "default",
        "comparison_verdict": "safer" if passed else "worse",
        "next": [],
    }


def sweep(rows: int = 48, *, schema: str = SWEEP) -> dict[str, Any]:
    """Prove's `sweep/1` for a finished run. It holds how many conversations were kept, and no
    count of any outcome."""
    return {
        "schema": schema,
        "verdict": "done",
        "sentence": f'{rows} rollouts in run "{SYSTEM} baseline" (complete) in 41.0 s',
        "run_id": "20261120T080000Z-0a1b",
        "run_name": f"{SYSTEM} baseline",
        "plan": {"rollouts": rows, "cells": 4, "replicates": rows // 4, "backend": "local",
                 "target": "agent.app:answer", "cost": "$1.92", "lines": []},
        "design_mde": {"mde": 0.41, "base_rate": 0.4, "direction": "rise", "test": "fisher", "level": 0.0125,
                       "family": 4, "conditions": 4, "events": 1, "q": 0.05, "power": 0.8, "flaggable": True},
        "status": "complete",
        "rows": rows,
        "with_outcome": rows,
        "no_outcome": 0,
        "timed_out": 0,
        "wall_time_s": 41.02,
        "stopped_by": None,
        "next": [],
    }


# --- the contract's documents, as the local server serves them --------------------------------------


def record(schema: str | None, kind: str, name: str, at: str = "2026-11-21T08:00:00Z") -> dict[str, Any]:
    made = {"schema": schema, "id": make_id(kind, name), "name": name, "tenant": TENANT, "install": INSTALL,
            "by": dict(BY), "created_at": at}
    if schema is None:
        del made["schema"]
    return made


def commit(sha: str = "1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d", *, dirty: bool = False) -> dict[str, Any]:
    return {"sha": sha, "branch": "main", "dirty": dirty}


def run(name: str, role: str = "arm", *, system: str = SYSTEM, conversations: int | None = 48,
        cost_usd: str | None = "1.92", commit: Mapping[str, Any] | None = None, steps: bool = True,
        text: bool = True, at: str = "2026-11-21T07:50:00Z") -> dict[str, Any]:
    """A run as a baseline or a comparison carries it: without Prove's own entry."""
    return {**record("poisson.api.run/1", "run", name, at), "system": system, "role": role,
            "episodes": conversations, "cost_usd": cost_usd, "captured": {"steps": steps, "text": text},
            "started": None, "commit": None if commit is None else dict(commit)}


def started(who: str = "person", client: str | None = "cli", *, plan: str | None = None,
            name: str | None = "PCT-PERSON-NAME") -> dict[str, Any]:
    """A run's `started`: who started it and from where. `who` is `person` or a maker's word. A
    person carries a name, which no line may print."""
    by = {"id": "usr_0123456789abcdefghjkmnpqrs", "name": name} if who == "person" else {"id": who, "name": None}
    return {"by": by, "client": client, "trigger": "manual" if who == "person" else "cron", "plan": plan,
            "at": "2026-11-21T07:49:00Z"}


def comparison(
    prove: Mapping[str, Any] | None,
    *,
    name: str = f"{SYSTEM}-compare-3",
    label: str | None = "tighten the refund prompt",
    system: str = SYSTEM,
    started: Mapping[str, Any] | None = None,
    commit: Mapping[str, Any] | None | str = "a commit",
    conversations: int | None = 48,
    cost_usd: str | None = "1.92",
    not_run: Sequence[str] = (),
    setup_behind: int | None = 0,
    stopped: str | None = None,
    not_read: Mapping[str, Any] | None = None,
    at: str = "2026-11-21T08:00:00Z",
    schema: str = COMPARISON,
    **more: Any,
) -> dict[str, Any]:
    """O33's document. `verdict` and `sentence` are read out of Prove's document as the server
    reads them: `null` with `not_read` when it may not serve that document's word."""
    if commit == "a commit":
        commit = globals()["commit"]()
    word = None if prove is None or not_read is not None else prove.get("verdict")
    made = {
        **record(schema, "cmp", name, at),
        "runs": {"before": run(f"{system}-base-1", "baseline", system=system, commit=globals()["commit"]("9f8e7d6c5b4a39281706f5e4d3c2b1a098f7e6d5")),
                 "after": run(f"{system}-arm-{name.rsplit('-', 1)[-1]}", system=system, conversations=conversations,
                              cost_usd=cost_usd, commit=commit)},
        "arm": {"kind": "working_tree", "ref": None, "model": None},
        "started": None if started is None else dict(started),
        "label": label,
        "files": ["prompts/refunds.md"],
        "verdict": word,
        "sentence": None if word is None else prove.get("sentence"),
        "prove": None if prove is None else copy.deepcopy(dict(prove)),
        "tested": {"scenarios": None, "conversations": conversations, "cost_usd": cost_usd, "not_run": list(not_run) or None},
        "setup_behind": setup_behind,
        "stopped": stopped,
        "ran": f"poisson-prove diff 20261120T080000Z-0a1b 20261121T075000Z-9c8d --json",
        "not_read": None if not_read is None else dict(not_read),
    }
    made.update(more)
    return made


def listed(*comparisons: Mapping[str, Any]) -> dict[str, Any]:
    """O32's answer for comparisons given newest first: each item the record's keys without
    `schema`, the label, the verdict and the sentence."""
    items = [{k: c[k] for k in ("id", "name", "tenant", "install", "by", "created_at", "label", "verdict", "sentence")}
             for c in comparisons]
    return paged("comparison", items)


def paged(kind: str, items: Sequence[Any]) -> dict[str, Any]:
    return {"schema": "poisson.api.list/1", "tenant": TENANT, "kind": kind, "items": list(items), "limit": 50,
            "next_cursor": None, "more_on_cloud": None}


def o35(document: Mapping[str, Any] | None, *, fail_on: Sequence[str] | None = ("worse",)) -> dict[str, Any]:
    return {"schema": "poisson.api.check/1", "check": None if document is None else dict(document),
            "fail_on": None if fail_on is None else list(fail_on)}


def system(name: str = SYSTEM, state: str = "measured", *, verdict: str | None = "worse",
           changed_parts: Sequence[str] | None = (), behind: int | None = 0, latest: str | None = None) -> dict[str, Any]:
    """One of O6's systems, as the local server lists it."""
    has_latest = state == "measured"
    return {
        **record("poisson.api.system/1", "sys", name, "2026-11-19T10:00:00Z"),
        "state": state,
        "problem": None,
        "baseline": None if state == "set_up" else {"name": f"{name}-base-1"},
        "latest": {"name": latest or f"{name}-compare-3", "verdict": verdict, "created_at": "2026-11-21T08:00:00Z"} if has_latest else None,
        "changed_parts": None if changed_parts is None else list(changed_parts),
        "setup_behind": behind,
        "project": None,
    }


def systems(*items: Mapping[str, Any]) -> dict[str, Any]:
    return paged("system", items)


def baseline(*, system: str = SYSTEM, conversations: int | None = 48, prove: Mapping[str, Any] | None | str = "a sweep") -> dict[str, Any]:
    """O31's document: the baseline's run and Prove's document for it."""
    if prove == "a sweep":
        prove = sweep(conversations or 48)
    return {"schema": "poisson.api.baseline/1", "run": run(f"{system}-base-1", "baseline", system=system, conversations=conversations),
            "comparisons": [], "prove": prove}


# --- Trace: where/1 and compare/1 -------------------------------------------------------------------


def step(number: int, reached: int, died: int = 0, ended: int = 0, timed_out: int = 0, capped: int = 0,
         label: str = "unnamed") -> dict[str, Any]:
    """One item of Trace's `steps`, with its six keys and the four words of `ends` in order."""
    return {"step": number, "reached": reached, "ended_here": died + ended + timed_out + capped,
            "ends": {"died": died, "ended": ended, "timed out": timed_out, "capped": capped},
            "died_by": [{"label": label, "count": died}] if died else [],
            "labels": [{"label": label, "count": reached}] if reached else []}


def steps(*died: int, ended_last: int = 0, labels: Sequence[str] = ()) -> list[dict[str, Any]]:
    """Trace's `steps` for a run in which `died[k]` conversations ended without resolving at
    step k + 1 and `ended_last` ended with an outcome at the last step."""
    reached = sum(died) + ended_last
    out = []
    for index, count in enumerate(died):
        last = index == len(died) - 1
        label = labels[index] if index < len(labels) else "unnamed"
        out.append(step(index + 1, reached, count, ended_last if last else 0, label=label))
        reached -= count
    return out


def timed(number: int, kind: str = "tool", *, label: str = "unnamed", duration_ns: int | None = 357_000_000,
          parent: str | None = "p-0", span: str | None = None) -> dict[str, Any]:
    return {"step": number, "offset_ns": 10_000_000 + (number - 1) * 400_000_000, "duration_ns": duration_ns,
            "kind": kind, "label": label, "span_id": span or f"s-{number}", "parent_id": parent}


def item(scenario: str, replicate: int, seed: int, *, end: str = "died", kinds: Sequence[str] = ("llm", "tool"),
         duration_ns: int | None = 357_000_000, parent_kind: str | None = "agent", no_tree: bool = False,
         labels: Sequence[str] = ()) -> dict[str, Any]:
    """One conversation of Trace's `timings`: its seven keys, each step's seven and each
    parent's five. The last step carries `duration_ns`; `parent_kind` `None` is a flat trace."""
    parent = None if parent_kind is None or no_tree else "p-0"
    made = [timed(n + 1, kind, parent=parent, label=labels[n] if n < len(labels) else "unnamed") for n, kind in enumerate(kinds)]
    made[-1]["duration_ns"] = duration_ns
    parents: Any = [] if parent_kind is None else [
        {"span_id": "p-0", "parent_id": None, "kind": parent_kind, "offset_ns": 0, "duration_ns": 2_020_000_000}]
    return {"config_hash": config_hash(scenario), "seed": seed, "replicate_index": replicate, "end": end,
            "cause": made[-1]["label"] if end == "died" else None, "steps": made,
            "parents": None if no_tree else parents}


def timings(*items: Mapping[str, Any], not_listed: Sequence[Mapping[str, Any]] = (), conversations: int = 12) -> dict[str, Any]:
    """Trace's `timings` in the named form: nine keys, `most_steps` `null`, `asked` the names."""
    asked = [{"config_hash": i["config_hash"], "replicate_index": i["replicate_index"]} for i in items]
    asked += [{"config_hash": n["config_hash"], "replicate_index": n["replicate_index"]} for n in not_listed]
    return {"most_steps": None, "conversations": conversations, "listed": len(items),
            "no_end": sum(1 for i in items for s in i["steps"] if s["duration_ns"] is None),
            "parents_no_end": 0, "no_tree": sum(1 for i in items if i["parents"] is None),
            "asked": sorted(asked, key=lambda a: (a["config_hash"], a["replicate_index"])),
            "not_listed": [dict(n) for n in not_listed], "items": [dict(i) for i in items]}


def not_listed(scenario: str, replicate: int, why: str) -> dict[str, Any]:
    return {"config_hash": config_hash(scenario), "replicate_index": replicate, "why": why}


def _header(run_name: str, placed: int, died: int) -> dict[str, Any]:
    return {"run_id": "20261121T075000Z-9c8d", "run_name": run_name, "target_id": "agent.app:answer",
            "t_unit": "tool_calls", "status": "complete", "cap": None,
            "tally": {"rows": placed, "with_outcome": placed, "no_outcome": 0, "timed_out": 0, "infra": 0, "other": 0},
            "placement": {"placed": placed, "died": died, "ended": placed - died, "timed out": 0, "capped": 0,
                          "excluded": {"no trace": 0, "unreadable trace": 0, "no leaf span": 0,
                                       "no outcome, not a timeout": 0}}}


#: Trace's internal keys. A document carries them; nothing may be read from them (KT13). Their
#: values here point at a step no public key names, so a reader of them is seen.
UNDERSCORE = {"_timed_out": {"count": 0, "f": 0.0, "lo": 0.0, "hi": 0.0}, "_half_step": 99, "_last_step": 99,
              "_how": "PCT-UNDERSCORE", "_summary": [["PCT-UNDERSCORE", "PCT-UNDERSCORE"]]}


def where(trace_steps: Sequence[Mapping[str, Any]], *, timings: Mapping[str, Any] | None = None,
          run_name: str = f"{SYSTEM}-arm-3", underscore: bool = True, schema: str = WHERE,
          cannot_say: Sequence[str] = CANNOT_SAY, sentence: str = "PCT-TRACE-SENTENCE half have failed by step 2.") -> dict[str, Any]:
    """Trace's `where/1`, public keys in Trace's order, with its internal keys beside them."""
    trace_steps = [dict(s) for s in trace_steps]
    placed = trace_steps[0]["reached"] if trace_steps else 0
    died = sum(s["ends"]["died"] for s in trace_steps)
    made: dict[str, Any] = {
        "schema": schema, "verdict": "ok", "sentence": sentence,
        "prove": {"version": "0.4.0", "store": "prove-runs"},
        "run": _header(run_name, placed, died),
        "events": ["wrong_refund"], "clock": {"unit": "leaf span index", "by": "step"},
        "curve": [{"step": s["step"], "at_risk": s["reached"], "died": s["ends"]["died"], "survival": 0.5, "var": None,
                   "lo": 0.25, "hi": 0.75} for s in trace_steps if s["ends"]["died"]],
        "median_step": 2 if trace_steps else None, "at": [], "causes": [], "bootstrap": {"b": 2000, "seed": 0},
        "steps": trace_steps,
    }
    if timings is not None:
        made["timings"] = dict(timings)
    made["cannot_say"] = list(cannot_say)
    made["next"] = None
    if underscore:
        made.update(copy.deepcopy(UNDERSCORE))
    return made


def trace_comparison(verdict: str = "too small to tell", *, direction: str = NO_DIRECTION, p: float = 0.78,
                     mde_hazard_ratio: float | None = 4.1234, max_mde_hr: float = 1.5) -> dict[str, Any]:
    """`compare/1`'s `comparison`, with its keys in Trace's order."""
    return {"cells": 4, "excluded_cells": {"a_only": 0, "b_only": 0}, "observed_a": 8, "expected_a": 8.5 if direction == EARLIER else 7.5,
            "variance": 3.2, "statistic": 0.078, "p": p, "alpha": 0.05, "direction": direction, "paired": False,
            "hazard_ratio": 1.1, "hazard_ratio_lo": 0.4, "hazard_ratio_hi": 3.0,
            "mde_hazard_ratio": mde_hazard_ratio, "max_mde_hr": max_mde_hr, "verdict": verdict, "guidance": None}


def _axis(mine: Sequence[Mapping[str, Any]], length: int) -> list[dict[str, Any]]:
    out = [dict(s) for s in mine]
    while len(out) < length:
        out.append(step(len(out) + 1, 0))
        out[-1]["labels"] = []
    return out


def compare(before: Sequence[Mapping[str, Any]], after: Sequence[Mapping[str, Any]], comparison: Mapping[str, Any],
            *, underscore: bool = True, schema: str = COMPARE) -> dict[str, Any]:
    """Trace's `compare/1`: A is the baseline and B the change; both `steps` lists are on one
    axis, a step one side never reached listed with zeros."""
    length = max(len(before), len(after))
    made: dict[str, Any] = {
        "schema": schema, "verdict": comparison["verdict"],
        "sentence": "PCT-TRACE-SENTENCE these two runs.", "prove": {"version": "0.4.0", "store": "prove-runs"},
        "runs": {"a": _header(f"{SYSTEM}-base-1", before[0]["reached"] if before else 0, 0),
                 "b": _header(f"{SYSTEM}-arm-3", after[0]["reached"] if after else 0, 0)},
        "events": ["wrong_refund"], "clock": {"unit": "leaf span index", "by": "step"}, "at": [],
        "comparison": dict(comparison), "per_cause": [],
        "steps": {"a": _axis(before, length), "b": _axis(after, length)},
        "cannot_say": list(CANNOT_SAY), "failure_taxonomy_diff": [], "next": None,
    }
    if underscore:
        made.update({"_observed_b": 99, "_verdict_line": "PCT-UNDERSCORE", "_summary": [["PCT-UNDERSCORE", "x"]]})
    return made


def server_steps(*names: str, counts: Sequence[Mapping[str, Any]] = ()) -> list[dict[str, Any]]:
    """The local server's own `steps` beside Trace's document: counted from 0, each with the
    most common span name at that place."""
    out = []
    for index, name in enumerate(names):
        trace = counts[index] if index < len(counts) else {"reached": 0, "ended_here": 0}
        out.append({"step": index, "name": name, "reached": trace["reached"], "ended_here": trace["ended_here"]})
    return out


def side(document: Mapping[str, Any] | None, names: Sequence[str] = (), *, captured: bool = True) -> dict[str, Any]:
    """One run's side of O36 or O37."""
    if not captured:
        return {"captured": False, "setting": CAPTURE_SETTING, "where": None, "steps": None}
    if document is None:
        return {"captured": True, "setting": None, "where": None, "steps": None}
    return {"captured": True, "setting": None, "where": dict(document),
            "steps": server_steps(*names, counts=document.get("steps") or ())}


RAN_WHERE = "poisson-trace where 20261121T075000Z-9c8d --json --by step --store prove-runs"
RAN_COMPARE = "poisson-trace compare 20261120T080000Z-0a1b 20261121T075000Z-9c8d --json --by step --store prove-runs"


def o36(one: Mapping[str, Any]) -> dict[str, Any]:
    return {"schema": "poisson.api.where/1", **one, "ran": RAN_WHERE if one["captured"] else None}


def o37(before: Mapping[str, Any], after: Mapping[str, Any], compare: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return {"schema": "poisson.api.where/1", "before": dict(before), "after": dict(after),
            "compare": None if compare is None else dict(compare), "ran": RAN_COMPARE}


def row(run_name: str, scenario: str, replicate: int, seed: int, outcome: str | None = "wrong_refund", *,
        ended_at: Any = "issue_refund", tools: Sequence[str] = ("lookup_order", "issue_refund"),
        rule: Any = None, error_type: str | None = None, cost_usd: str | None = None) -> dict[str, Any]:
    """One of O38's rows: no prompt and no output."""
    return {"id": make_id("row", run_name, scenario, str(replicate)), "config_hash": config_hash(scenario),
            "replicate": replicate, "seed": seed, "scenario": scenario, "outcome": outcome, "ended_at": ended_at,
            "tools_called": list(tools), "rule": rule, "error_type": error_type, "cost_usd": cost_usd}


def rows(*items: Mapping[str, Any]) -> dict[str, Any]:
    return paged("row", items)


def pair(before: Mapping[str, Any] | None, after: Mapping[str, Any] | None) -> dict[str, Any]:
    """One of O44's items, from the two sides' rows."""
    one = after if after is not None else before
    assert one is not None

    def half(r: Mapping[str, Any] | None) -> dict[str, Any] | None:
        if r is None:
            return None
        return {"row": r["id"], "outcome": r["outcome"], "ended_at": r["ended_at"], "config_hash": r["config_hash"],
                "replicate": r["replicate"]}

    return {"scenario": one["scenario"], "seed": one["seed"], "before": half(before), "after": half(after)}


def pairs(before: Iterable[Mapping[str, Any]], after: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """O44's answer: one item per scenario and seed, by scenario and then seed."""
    a = {(r["scenario"], r["seed"]): r for r in before}
    b = {(r["scenario"], r["seed"]): r for r in after}
    return paged("pair", [pair(a.get(key), b.get(key)) for key in sorted(set(a) | set(b))])


def content(*items: tuple[int | None, str, str], truncated: bool = False, setting: str | None = None) -> dict[str, Any]:
    """O40's answer: each item a step, a role and its text, wrapped as untrusted."""
    made: dict[str, Any] = {"schema": "poisson.api.content/1", "items": [
        {"step": at, "span_id": f"s-{n}", "role": role, "content": {"untrusted": True, "text": text, "truncated": truncated}}
        for n, (at, role, text) in enumerate(items)]}
    if setting is not None:
        made["setting"] = setting
    return made


# --- a small made-up system, used by all three suites -----------------------------------------------

SCENARIOS = ("refund_request", "seat_change", "lost_bag", "irregular_ops")


def worse_diff(**more: Any) -> dict[str, Any]:
    """A comparison in which one scenario of four got worse on `resolved`."""
    return diff(
        "worse",
        panel("resolved", [
            cell("refund_request", "worse", before=(11, 12), after=(4, 12), q=0.0004, p=0.0001, mde=0.2501),
            cell("seat_change", before=(10, 12), after=(10, 12), mde=0.1684),
            cell("lost_bag", before=(9, 12), after=(8, 12), mde=0.3334),
            cell("irregular_ops", before=(7, 12), after=(8, 12), mde=None, mde_rise=0.2917, fall_note="no room"),
        ]),
        **more,
    )


def worse_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The conversations of `refund_request` on both sides of the worse comparison: twelve
    seeds; four resolved after and eleven before. After, five ended without resolving at the
    third step, two at the second and one at the first."""
    before, after = [], []
    for n in range(12):
        seed = 101 + n
        before.append(row(f"{SYSTEM}-base-1", "refund_request", n, seed, "resolved" if n != 5 else "wrong_refund",
                          ended_at="close" if n != 5 else "lookup_order"))
        if n < 4:
            after.append(row(f"{SYSTEM}-arm-3", "refund_request", n, seed, "resolved", ended_at="close"))
        elif n < 9:
            after.append(row(f"{SYSTEM}-arm-3", "refund_request", n, seed, "wrong_refund", ended_at="issue_refund"))
        elif n < 11:
            after.append(row(f"{SYSTEM}-arm-3", "refund_request", n, seed, "escalated", ended_at="lookup_order",
                             tools=("lookup_order",)))
        else:
            after.append(row(f"{SYSTEM}-arm-3", "refund_request", n, seed, "wrong_refund", ended_at="greet", tools=()))
    return before, after


STEP_NAMES = ("greet", "lookup_order", "issue_refund", "close")


def worse_where(*, timings_of: Mapping[str, Any] | None = None, with_compare: Mapping[str, Any] | None = None,
                underscore: bool = True) -> dict[str, Any]:
    """O37 for `refund_request` in the worse comparison. After: 12 reached step 1; 1, 2 and 5
    ended without resolving at steps 1, 2 and 3; 4 ended with an outcome at step 4. Before: 1 at
    step 2, 11 at step 4."""
    after = [step(1, 12, 1), step(2, 11, 2), step(3, 9, 5), step(4, 4, 0, 4)]
    before = [step(1, 12), step(2, 12, 1), step(3, 11), step(4, 11, 0, 11)]
    held = None if timings_of is None else timings(timings_of)
    doc_after = where(after, timings=held, underscore=underscore)
    doc_before = where(before, run_name=f"{SYSTEM}-base-1", underscore=underscore)
    compared = None if with_compare is None else compare(before, after, with_compare, underscore=underscore)
    return o37(side(doc_before, STEP_NAMES), side(doc_after, STEP_NAMES), compared)
