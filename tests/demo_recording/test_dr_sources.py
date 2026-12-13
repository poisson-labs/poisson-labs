"""A recording plan says where each side's price came from.

`estimate_sources` lists the basis of the base side and of the change side, in that order;
`estimate_source` stays one of those lines. A plan that is not priced gives neither.
"""

from __future__ import annotations

from typing import Any

import pytest

from test_dr_priced import BASIS, KINDS, planned, smoked


@pytest.mark.server
@pytest.mark.parametrize("kind", KINDS)
def test_a_measured_recording_plan_lists_each_sides_basis(world: Any, kind: str) -> None:
    job = smoked(world)
    plan = planned(world, kind)
    assert plan["ready"] is True, plan["not_ready"]
    each = plan.get("estimate_sources")
    assert isinstance(each, list) and len(each) == 2 == len(plan["sides"]), each
    assert [BASIS.fullmatch(one or "") is not None for one in each] == [True, True], each
    assert all(BASIS.fullmatch(one)[4] == job["name"] for one in each)
    assert each == [plan["sides"][side]["cost"]["agent_basis"] for side in ("base", "change")]
    assert plan["estimate_source"] in each and len(plan["estimate_source"]) <= 200


@pytest.mark.server
@pytest.mark.parametrize("kind", KINDS)
def test_a_recording_plan_with_no_measured_conversation_lists_what_its_one_line_says(world: Any, kind: str) -> None:
    """Before any smoke the plan has no measured basis: every side's entry is what Prove printed
    back for that side, and where the one line is `null` the list is too."""
    plan = planned(world, kind)
    each = plan.get("estimate_sources", "absent")
    if plan["estimate_source"] is None:
        assert each is None or (plan["estimate_usd"] is not None and all(one is None for one in each)), each
    else:
        assert plan["estimate_source"] in each
    assert each is None or len(each) == 2
