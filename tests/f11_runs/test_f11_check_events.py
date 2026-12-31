"""The events a compare job names to Prove's `check`.

Real Prove (0.5.0) refuses `check` when an `--event` it is given appears in neither run: exit 1,
`event "app_error" does not appear in either run`. The job is then `failed`, `prove_failed`,
after both sweeps were paid for. So the job names the failures the setup declares that a
conversation of at least one of its two runs ended with, one `--event` each, in the setup's
order, and no other. When neither run carries a declared failure there is no such event to
name, and the job names every declared failure as it did before. The stand-in Prove of these
tests takes any event, so each test reads the command the job ran.
"""

from __future__ import annotations

from typing import Any

import pytest

import f11_support as s

SETUP = {"outcomes": {"success": "resolved", "failure": ["wrong_refund", "escalated"], "default": "escalated"}}
DECLARED = ["wrong_refund", "escalated", "app_error"]


def events_of(argv: list[str]) -> list[str]:
    assert "--event" not in argv, "a name on its own is read as an option when it begins with a dash"
    return [word.removeprefix("--event=") for word in argv if word.startswith("--event=")]


@pytest.mark.unit
@pytest.mark.parametrize("carried, named", [
    ({"resolved", "wrong_refund", "escalated", "app_error"}, ["wrong_refund", "escalated", "app_error"]),
    ({"resolved", "escalated", "wrong_refund"}, ["wrong_refund", "escalated"]),
    ({"app_error", "resolved"}, ["app_error"]),
    ({"escalated"}, ["escalated"]),
])
def test_f11_check_events_are_the_declared_failures_a_run_carries(carried: set[str], named: list[str]) -> None:
    """Each declared failure a run carries, once, in the setup's order with `app_error` last; an
    outcome the setup does not declare a failure is never named."""
    jobs = s.lab("poisson_labs.server._jobs")
    assert events_of(jobs.check_events(SETUP, carried)) == named


@pytest.mark.unit
@pytest.mark.parametrize("carried", [None, set(), {"resolved"}, {"resolved", "something_else"}])
def test_f11_check_events_are_every_declared_failure_when_none_is_known_to_be_carried(carried: set[str] | None) -> None:
    """With the runs' rows unread (Prove's package is not beside the lab), or with no declared
    failure among what they carry, every declared failure is named, as before."""
    jobs = s.lab("poisson_labs.server._jobs")
    assert events_of(jobs.check_events(SETUP, carried)) == DECLARED


@pytest.mark.server
def test_f11_a_comparison_whose_every_conversation_resolved_names_every_declared_failure(worlds: Any) -> None:
    """Neither run carries a declared failure: `check` is still run, once, and is asked about
    every declared failure, as it was before the runs were read."""
    one = ["order-status"]
    world = worlds(system_options=dict(SETUP))
    world.baseline(scenarios=one)
    _, job = world.compare(scenarios=one)
    assert job["status"] == "done", world.log(job["name"])
    [check] = world.commands("check")
    assert events_of(check) == DECLARED, check


@pytest.mark.server
@pytest.mark.parametrize("line, carried", [("tool issue_refund", ["wrong_refund"]), ("say hello", ["escalated"]),
                                           ("raise ValueError", ["app_error"])])
def test_f11_a_compare_jobs_check_names_only_what_its_runs_carry(worlds: Any, line: str, carried: list[str]) -> None:
    """A comparison whose conversations all ended one way names that failure alone: the other
    declared failures appear in neither run, and real Prove would refuse them."""
    one = ["order-status"]
    world = worlds(system_options={**SETUP, "scenarios": [{"id": "order-status", "input": line}]})
    world.baseline(scenarios=one)
    _, job = world.compare(scenarios=one)
    assert job["status"] == "done", world.log(job["name"])
    [check] = world.commands("check")
    assert events_of(check) == carried, check
    assert world.spec(job["name"])["declare"]["failures"] == DECLARED
    assert (world.job_folder(job["name"]) / "check.json").is_file()
