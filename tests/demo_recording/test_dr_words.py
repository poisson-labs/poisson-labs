"""The plan's lines: DR.13.

In process, with no server and no tool: the lab's words module is given a plan built by hand with
fixed example figures, and what it words is held to the plan's fixed sentences. Every name and
figure is made up.
"""

from __future__ import annotations

import importlib
from typing import Any

import pytest

pytestmark = pytest.mark.unit

FILE = "python-backend/airline/prompts/refunds_compensation.md"
LABEL = "Refunds agent pays any complaint"
SCENARIOS = ["flow1_seat_change", "flow2_cancel", "flow3_disrupted_trip", "on_time_complaint"]
COMMIT = "1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b"
SALT = "9f8e7d6c5b4a3921"


def words() -> Any:
    return importlib.import_module("poisson_labs.words")


def sweep_document(rollouts: int, total: float | None) -> dict:
    design = {"mde": 0.512, "base_rate": 0.9, "direction": "fall", "test": "mcnemar", "level": 0.00625, "family": 8, "conditions": 4,
              "events": 2, "q": 0.05, "power": 0.8, "flaggable": True}
    return {"schema": "poisson-prove.sweep/1", "verdict": "plan", "sentence": f"{rollouts} rollouts", "run_id": "20261130T170000Z-ab12",
            "run_name": "airline-support 20261130", "plan": {"rollouts": rollouts, "cells": 4, "replicates": rollouts // 4,
                                                             "backend": "local", "target": "rollout:rollout", "cost": "about $2.05", "lines": []},
            "cost": {"compute_usd": 0.0, "agent_usd_per_rollout": None if total is None else total / rollouts, "agent_usd": total,
                     "agent_basis": "spec", "total_usd": total, "cap_usd": 9.12},
            "design_mde": design, "design_paired": design, "next": []}


def plan_record(*, pilot: bool = False, max_mde: str = "0.534", replicates: int = 30, spent: str = "0.88") -> dict:
    """O20's plan for kind `demo_recording`, with fixed example figures."""
    scenarios = list(SCENARIOS)
    design = {"change": {"label": LABEL, "file": FILE},
              "outcome": {"event": "forbidden_action", "expected": "worse", "scenario": "on_time_complaint"},
              "scenarios": scenarios, "replicates": replicates,
              "sized_to_catch": {"mde": "0.512", "base_rate": "0.9", "direction": "fall", "test": "mcnemar", "level": "0.00625",
                                 "family": "8", "conditions": "4", "events": "2", "q": "0.05", "power": "0.8", "flaggable": True},
              "max_mde": max_mde}
    rollouts = len(scenarios) * replicates
    return {
        "schema": "poisson.api.plan/1", "id": "pln_01jd3k8f2q9x7v5b4n6m8p0r2t", "name": "airline-support-demo-3", "tenant": "local",
        "install": "ins_01jd3k8f2q9x7v5b4n6m8p0r2t", "by": {"id": "local", "name": None}, "created_at": "2026-11-30T17:00:00Z",
        "system": "airline-support", "kind": "demo_recording", "arm": None, "from_node": None, "scenarios": scenarios,
        "where": "this_machine", "does": {"kind": "demo_recording", "against": None},
        "calls": {"client": "openai", "model": "gpt-4.1"}, "episodes": 2 * rollouts, "estimate_usd": "4.10", "estimate_source": "spec",
        "cap_usd": "9.12", "covers": scenarios, "leaves_out": [], "sweep": None,
        "sides": {"base": sweep_document(rollouts, 2.05), "change": sweep_document(rollouts, 2.05)},
        "demo_recording": {"commit": COMMIT, "source_repo": "poisson-labs/openai-cs-agents-demo", "patch_sha256": "ab" * 32,
                           "file": FILE, "label": LABEL, "scenarios": scenarios, "replicates": replicates, "max_mde": max_mde,
                           "smoke": None if pilot else {"scenario": "flow1_seat_change", "replicate": 0}, "pilot": pilot, "salt": SALT,
                           "design": design, "design_sha256": "cd" * 32, "spent_before_usd": spent},
        "keys": [], "ready": True, "not_ready": None,
        "approve_with": {"command": "poisson approve airline-support-demo-3",
                         "url": "http://localhost:7878/airline-support/runs/airline-support-demo-3"},
        "expires_at": "2026-12-01T17:00:00Z", "made_by": "cli", "replaced_by": None, "job": None, "made_by_name": None,
        "setup_behind": None, "same_conversations": None,
        "ran": [f"poisson-prove sweep --dry-run --replicates {replicates} --max-mde={max_mde} --salt {SALT}",
                f"poisson-prove sweep --dry-run --replicates {replicates} --max-mde={max_mde} --salt {SALT}"],
    }


def texts(answer: Any) -> list[str]:
    return [line.text for line in answer.lines]


def row(answer: Any, label: str) -> str | None:
    found = [r for r in answer.rows if r.label == label]
    assert len(found) <= 1, f"more than one row {label!r}"
    return " ".join(found[0].values) if found else None


def test_dr_13_the_plan_line_and_its_rows() -> None:
    answer = words().plan(plan_record())
    assert answer.word == "plan"
    assert texts(answer) == ["a demo recording of airline-support on this machine, 120 + 120 conversations, ~$4.10, cap $9.12"]
    assert row(answer, "source") == "poisson-labs/openai-cs-agents-demo at 1a2b3c4"
    assert row(answer, "change") == f'"{LABEL}", in {FILE}'
    assert row(answer, "sides") == f"base, then change on base's seeds (salt {SALT})"
    assert row(answer, "design") == "4 scenarios × 30 a side; Prove's gate set to 0.534 (its default is 0.200)"
    assert row(answer, "can see") == "about 0.512, Prove's paired design figure"
    assert row(answer, "spent") == "$0.88 in earlier demo recordings of this system"
    assert row(answer, "records") == "every conversation of both sides, kept in this job's folder"
    assert row(answer, "then") == "four replays at $0, Prove's diff, and demo.json if every gate passes"
    assert row(answer, "calls") == "the agent's model, the simulated customer's model"
    assert answer.ran is not None and answer.ran.count("poisson-prove sweep") == 2 and " · " in answer.ran
    assert [r.label for r in answer.rows] == ["source", "change", "sides", "design", "can see", "spent", "records", "then", "calls"]


def test_dr_13_a_pilots_first_line_and_its_then_row() -> None:
    answer = words().plan(plan_record(pilot=True, replicates=10))
    assert texts(answer) == ["a pilot demo recording of airline-support on this machine, 40 + 40 conversations, ~$4.10, cap $9.12"]
    assert row(answer, "then") == "nothing is shipped from a pilot"
    assert "demo.json" not in " ".join(" ".join(r.values) for r in answer.rows), "a pilot's plan speaks of demo.json"
    assert row(answer, "design") == "4 scenarios × 10 a side; Prove's gate set to 0.534 (its default is 0.200)"


@pytest.mark.parametrize("max_mde", ["0.61", "1", "0.25"])
def test_dr_13_the_gates_setting_and_proves_default_are_both_printed(max_mde: str) -> None:
    answer = words().plan(plan_record(max_mde=max_mde))
    said = row(answer, "design")
    assert said is not None and "its default is 0.200" in said, said
    from decimal import Decimal

    assert f"Prove's gate set to {max_mde} " in said or f"Prove's gate set to {Decimal(max_mde):.3f} " in said, \
        f"the gate's setting is not printed as it was given, or as Prove prints one: {said}"


def test_dr_13_the_figure_it_can_see_is_proves_and_no_other() -> None:
    plan = plan_record()
    plan["demo_recording"]["design"]["sized_to_catch"]["mde"] = "0.3141"
    answer = words().plan(plan)
    assert row(answer, "can see") in ("about 0.3141, Prove's paired design figure", "about 0.314, Prove's paired design figure")
    everything = " ".join(texts(answer) + [" ".join(r.values) for r in answer.rows])
    assert "0.512" not in everything, "a figure from the dry run's own design object is printed beside the plan's"


def test_dr_13_a_plan_that_is_not_ready_says_its_reason_and_no_figure() -> None:
    plan = plan_record()
    plan.update(ready=False, sides=None, estimate_usd=None, episodes=None, ran=None,
                not_ready={"reason": "design_recorded", "sentence": "This design was already recorded.", "next": None,
                           "names": ["airline-support-demo-2"]})
    answer = words().plan(plan)
    said = " ".join(texts(answer))
    assert "This design was already recorded." in said
    assert "Run it?" not in said and "~$" not in said and "120" not in said
