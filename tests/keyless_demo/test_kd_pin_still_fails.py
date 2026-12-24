"""A plan to pin a conversation that did not resolve is refused when it is asked for, while the
folder still holds the code it ran on: a pinned test is made only from a conversation that
resolved, so the run would end with nothing to pin. Once the code has changed the same plan is
made as it always was: that is how a failure becomes a test after its fix."""

from __future__ import annotations

from typing import Any

import kd_support as s
import pytest

pytestmark = pytest.mark.server


def worse_pair(world: Any) -> tuple[dict, dict]:
    """The demo's edit measured: the comparison, and a pair that resolved before it and not after."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    _, job = world.done("compare")
    comparison = world.comparison(job["result"]["name"])
    pair = next(p for p in world.pairs(comparison["name"]) if p["before"] and p["after"]
                and p["before"]["outcome"] == "resolved" != p["after"]["outcome"])
    return comparison, pair


def planned(world: Any, of: dict) -> None:
    """The plan is made. (This world's Prove runs no single conversation, so it has no estimate.)"""
    plan = world.planned("pin", pin_of=of)
    assert plan["pin_of"] == of and (plan["not_ready"] or {}).get("reason") in (None, "no_estimate"), plan["not_ready"]


@pytest.mark.parametrize("source", ["comparison", "run"])
def test_the_plan_is_refused_with_the_reason_and_nothing_is_made(world: Any, source: str) -> None:
    comparison, pair = worse_pair(world)
    plans, jobs = len(world.api.items(f"/systems/{world.sys}/plans")), len(world.jobs())
    of = {source: comparison["name"] if source == "comparison" else comparison["runs"]["after"]["name"], "scenario": pair["scenario"], "seed": pair["seed"]}
    refused = world.plan("pin", pin_of=of).must_be_error(409, "refused", "not_resolved_here").json
    said = refused["sentence"]
    assert "did not resolve" in said and pair["after"]["outcome"] in said and "Change the code" in said, said
    assert len(world.api.items(f"/systems/{world.sys}/plans")) == plans and len(world.jobs()) == jobs


def test_a_conversation_that_resolved_is_planned(world: Any) -> None:
    """Another try of the same comparison resolved with the edit there: its plan is made."""
    comparison, _ = worse_pair(world)
    resolved = next(p for p in world.pairs(comparison["name"]) if p["after"] and p["after"]["outcome"] == "resolved")
    planned(world, {"comparison": comparison["name"], "scenario": resolved["scenario"], "seed": resolved["seed"]})


def test_once_the_code_has_changed_the_plan_is_made(world: Any) -> None:
    comparison, pair = worse_pair(world)
    world.git("checkout", "--", ".")
    planned(world, {"comparison": comparison["name"], "scenario": pair["scenario"], "seed": pair["seed"]})


def test_asked_to_pin_the_comparison_the_answer_names_no_plan_that_is_refused(world: Any) -> None:
    """`POST /pins` of that comparison has no recording. Its answer names the plan that records
    one only where that plan would be made."""
    comparison, pair = worse_pair(world)
    body = {"from": comparison["name"], "scenario": pair["scenario"], "seed": pair["seed"]}
    refused = world.api.post(f"/systems/{world.sys}/pins", body)
    assert refused.status == 409 and refused.json["reason"] == "not_resolved_here" and not refused.json.get("next"), refused.json
    world.git("checkout", "--", ".")
    again = world.api.post(f"/systems/{world.sys}/pins", body)
    assert again.status == 409 and again.json["reason"] == "no_recording" and "/plan pin" in (again.json.get("next") or ""), again.json
