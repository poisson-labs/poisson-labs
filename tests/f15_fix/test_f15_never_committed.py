"""A fix check of an edit that was measured from the folder and never committed: the lab has no copy
of the old code to run beside the fix. The plan says so, and says what does answer the question: a
comparison of the fix against the baseline, or both sides once the bad edit has a commit."""

from __future__ import annotations

from typing import Any

import pytest

NEVER = "That edit was never committed, so the lab has no copy of the old code to run beside your fix. "
BOTH = "To run both sides, commit the version with the bad edit and name that commit with --base."


@pytest.mark.git
def test_the_plan_says_what_to_do_and_its_next_step_starts(worlds: Any) -> None:
    world = worlds(selecting={"dirty": True})
    held = world.planned()["not_ready"]
    assert held["reason"] == "old_commit_unknown"
    assert held["sentence"].startswith(NEVER) and held["sentence"].endswith(BOTH), held["sentence"]
    assert "/plan compare measures your fix against the baseline" in held["sentence"]
    assert held["next"] == "/plan compare"
    compare = world.api.post(f"/systems/{world.fx.system}/plans", {"kind": "compare", "preview": True}).must_be(200).json
    assert (compare["not_ready"] or {}).get("reason") not in ("no_baseline", "old_commit_unknown"), compare["not_ready"]


@pytest.mark.git
def test_a_run_with_no_commit_at_all_is_said_as_before(worlds: Any) -> None:
    held = worlds(selecting={"commit": None}).planned()["not_ready"]
    assert held["sentence"] == "The run that found these conversations did not run on a commit, so the old code is not known. Name it with --base."


@pytest.mark.parametrize(("worse", "back"), [([], " measures your fix against the baseline. "),
                                             (["heating-credit"], " and says whether heating-credit is back. "),
                                             (["a", "b"], " and says whether a and b are back. ")])
def test_it_names_what_the_edit_made_worse(worse: list[str], back: str) -> None:
    from poisson_labs.words import _fix

    said = _fix.never_committed(worse)
    assert said.startswith(NEVER) and said.endswith(BOTH) and back in said, said


@pytest.mark.parametrize("worse", [[], ["heating-credit"]])
def test_a_coding_agent_is_told_it_in_its_own_arguments_and_with_no_name(worse: list[str]) -> None:
    from poisson_labs import mcp_plan
    from poisson_labs.words import _fix

    sentence, _ = mcp_plan.in_arguments("fix", "old_commit_unknown", _fix.never_committed(worse), "/plan compare")
    assert sentence.startswith(NEVER) and sentence.endswith("name that commit with base."), sentence
    assert "--" not in sentence and "/plan" not in sentence and "heating-credit" not in sentence, sentence
    assert ("says whether what that edit made worse is back" in sentence) is bool(worse), sentence
