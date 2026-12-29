"""A fix check's new side is compared with the baseline, so its plan is not ready where the rules in
`poisson.toml` are not the ones the baseline was scored with. A baseline that says nothing of its
rules is compared.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from f15_support import BASELINE

pytestmark = pytest.mark.server


def test_a_fix_check_is_not_ready_when_its_baseline_was_scored_by_other_rules(world: Any) -> None:
    kept = world.home / "jobs" / BASELINE / "job.json"

    def planned(rules: str | None) -> dict[str, Any]:
        held = json.loads(kept.read_text(encoding="utf-8"))
        held["runs"][0]["rules"] = rules
        kept.write_text(json.dumps(held), encoding="utf-8")
        world.backend.restart()
        plan: dict[str, Any] = world.planned()
        return plan

    plan = planned("0" * 64)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "baseline_differs" and plan["not_ready"]["next"] == "/plan baseline"
    assert plan["not_ready"]["sentence"] == ("The rules in poisson.toml are not the ones the baseline was scored with, so a difference could "
                                             "come from the rules and not from your agent. Measure a new baseline first.")
    from poisson_labs.server import _scoring as scoring

    for rules in (None, scoring.digest(world.folder)):
        plan = planned(rules)
        assert plan["ready"] is True, plan["not_ready"]
