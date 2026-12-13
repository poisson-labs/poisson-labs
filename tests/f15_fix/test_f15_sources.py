"""A fix plan says where each side's price came from: `estimate_sources` lists the old side's
basis and the new side's, in that order, and `estimate_source` stays one of those lines."""

from __future__ import annotations

from typing import Any

import pytest

from test_f15_priced import no_conversation_on_record

pytestmark = pytest.mark.server


def test_a_priced_fix_plan_lists_each_sides_basis(world: Any) -> None:
    plan = world.planned()
    assert plan["estimate_usd"] is not None, plan["not_ready"]
    each = plan.get("estimate_sources")
    assert isinstance(each, list) and each == [plan["sides"][side]["cost"]["agent_basis"] for side in ("old", "new")], each
    assert all(isinstance(one, str) and one for one in each)
    assert plan["estimate_source"] in each


def test_a_fix_plan_that_is_not_priced_lists_no_basis(world: Any) -> None:
    no_conversation_on_record(world)
    plan = world.planned()
    assert plan["estimate_usd"] is None and plan["estimate_source"] is None
    assert plan.get("estimate_sources", "absent") is None
