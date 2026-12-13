"""An experiment's plan says where each side's price came from: `estimate_sources` lists side
`a`'s basis and side `b`'s, in that order, and `estimate_source` stays one of those lines."""

from __future__ import annotations

from typing import Any


def test_a_priced_experiment_plan_lists_each_sides_basis(lab: Any) -> None:
    plan = lab.plan()
    assert plan["estimate_usd"] is not None, plan["not_ready"]
    each = plan.get("estimate_sources")
    assert isinstance(each, list) and each == [plan["sides"][side]["cost"]["agent_basis"] for side in "ab"], each
    assert all(isinstance(one, str) and one for one in each)
    assert plan["estimate_source"] in each


def test_an_experiment_plan_with_a_side_unpriced_lists_no_basis(lab: Any) -> None:
    lab.prove(dry=[{"total_usd": None}, {"total_usd": "0.20"}])
    plan = lab.plan()
    assert plan["estimate_usd"] is None and plan["estimate_source"] is None
    assert plan.get("estimate_sources", "absent") is None
