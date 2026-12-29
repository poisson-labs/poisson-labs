"""What the plan tool says of how conversations are scored. No line holds an outcome's name: the
outcomes are in the reason's `names`.
"""

from __future__ import annotations

from poisson_labs import _scored as scored
from poisson_labs import mcp_plan


def test_a_plan_held_back_for_its_outcomes_is_said_with_no_outcomes_name() -> None:
    for what in ("paid_out is new", "bad_refund is new, and wrong_refund is gone"):
        said = mcp_plan.in_arguments("compare", "baseline_differs", scored.OUTCOMES.format(what=what), "/plan baseline")
        assert said == ("The outcomes in poisson.toml are not the ones the baseline was scored with. Measure a new baseline first.", "/plan baseline")
    for sentence in (scored.RULES, scored.JUDGE_AT_COMMIT, "The baseline did not run every scenario this plan covers."):
        assert mcp_plan.in_arguments("compare", "baseline_differs", sentence, None) == (sentence, None)
