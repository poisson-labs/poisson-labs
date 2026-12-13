"""The events a fix job names to Trace's `fix-check`.

Real Trace (0.2.0) refuses `fix-check` when an `--event` it is given appears in neither the old
run nor the new one: exit 1, `unknown event app_error; the runs carry the outcomes: …`. The job
is then `failed`, `trace_refused`, after both sides were paid for, whenever one outcome the
setup declares simply did not happen. So the job names the outcomes that mean "did not resolve"
that a conversation of at least one of the two runs ended with, one `--event` each, in the
setup's order, and no other. When neither run carries one of them there is no such event to
name, and the job names every one as it did before. The stand-in Trace of these tests takes any
event, so each test reads the command the job ran.
"""

from __future__ import annotations

import importlib
from typing import Any

import pytest

from f15_support import DID_NOT_RESOLVE, q, value_of

DECLARED = ["wrong_refund", "escalated"]


@pytest.mark.parametrize("carried, named", [
    ({"resolved", "wrong_refund", "escalated"}, ["wrong_refund", "escalated"]),
    ({"resolved", "escalated"}, ["escalated"]),
    ({"wrong_refund", "app_error"}, ["wrong_refund"]),
    ({"resolved"}, ["wrong_refund", "escalated"]),
    (set(), ["wrong_refund", "escalated"]),
    (None, ["wrong_refund", "escalated"]),
])
def test_the_events_are_the_declared_ones_a_run_carries(carried: set[str] | None, named: list[str]) -> None:
    """Each declared outcome a run carries, once, in the setup's order; an outcome the setup does
    not declare is never named; with none carried, or the runs unread, every declared one."""
    plans = importlib.import_module("poisson_labs.fix._plan")
    assert plans.occurred(DECLARED, carried) == named


@pytest.mark.parametrize("old, new, named", [
    ("escalated", "resolved", ["escalated"]),
    ("resolved", "wrong_refund", ["wrong_refund"]),
    ("escalated", "wrong_refund", ["wrong_refund", "escalated"]),
])
def test_a_fix_job_names_only_what_one_of_its_two_runs_ended_with(worlds: Any, old: str, new: str, named: list[str]) -> None:
    """An outcome the setup declares and neither side's conversations ended with is left off
    `fix-check`'s command; the one a side did end with is named, whichever side it was."""
    world = worlds(control={"outcomes": {"old": {"default": old}, "new": {"default": new}}})
    _plan, job = world.run()
    assert job["status"] == "done", world.log(job["name"])
    [check] = world.fix_checks()
    assert value_of(check["argv"], "--event") == named


def test_with_no_declared_outcome_on_either_side_every_one_is_named(world: Any) -> None:
    """Both sides resolved every conversation: there is no event the runs carry, and the command
    names each declared one, as before."""
    _plan, job = world.run()
    [check] = world.fix_checks()
    assert sorted(value_of(check["argv"], "--event")) == sorted(DID_NOT_RESOLVE)


#: Trace's refusal of an event neither run carries, as it prints one: nothing on standard output.
UNKNOWN_EVENT = "unknown event wrong_refund; the runs carry the outcomes: resolved"
REFUSED = {"document": None, "exit": 1, "stderr": f"error: {UNKNOWN_EVENT}\n  next: poisson-trace fix-check --help\n"}
WHY_NO_WHERE = ("no_failures", "trace_refused")


def test_with_no_declared_outcome_on_either_side_the_comparisons_record_says_why_it_has_no_where(worlds: Any) -> None:
    """Both sides resolved every conversation and Trace refuses the events it is given: the job
    fails with Trace's sentence, the comparison is still made, and its result record says beside
    each run's missing `where` why it is missing: the run carries no failure, or Trace refused.
    At least one run's `where` is missing; a run whose `where` holds Trace's document (the
    baseline here carries failures and the stand-in Trace gives its document) says no reason."""
    world = worlds(trace=REFUSED)
    _plan, job = world.run()
    [check] = world.fix_checks()
    assert sorted(value_of(check["argv"], "--event")) == sorted(DID_NOT_RESOLVE)
    assert job["status"] == "failed", (job["status"], world.log(job["name"]))
    assert UNKNOWN_EVENT in world.log(job["name"])[-1], "Trace's sentence is not the job's last log line"
    made = [c["name"] for c in world.comparisons()
            if (world.api.get(f"/comparisons/{q(c['name'])}").must_be(200).json["started"] or {}).get("plan") == job["name"]]
    assert len(made) == 1, f"the job made {len(made)} comparisons"
    record = world.api.get(f"/results/{q(made[0])}/preview").must_be(200).json
    assert record["kind"] == "comparison" and len(record["runs"]) == 2, record["kind"]
    assert any(run["where"] is None for run in record["runs"]), "every run carries a `where`, so no reason is said"
    for run in record["runs"]:
        why = run["where_not_read"]
        if run["where"] is not None:
            assert why is None, (run["name"], why)
            continue
        assert why is not None and set(why) == {"reason", "found"}, (run["name"], why)
        assert why["reason"] in WHY_NO_WHERE and why["found"] is None, (run["name"], why)
