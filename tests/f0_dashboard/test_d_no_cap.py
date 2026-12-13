"""A plan with no cap says so on its page in the server's own words: not ready, `no_cap`, and the
sentence the plan carries. No figure stands in for the cap, and it never reads "not priced":
the cost may be known, it is the cap that was not given."""

from __future__ import annotations

from typing import Any

import d_support as d
from d_support import Dash, Standin

SENTENCE = "No cap is set: setup asks you for one."


def test_a_plan_with_no_cap_says_no_cap_is_set(dash: Dash, standin: Standin) -> None:
    plan = d.planned(standin, cap_usd=None, ready=False,
                     not_ready={"reason": "no_cap", "sentence": SENTENCE, "next": None, "names": None})
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    shown = d.text_of(d.fact(page, "estimate"))
    assert SENTENCE in shown, shown
    assert "not priced" not in shown.split("·", 1)[-1], f"the cap reads as a cost that is not priced: {shown!r}"
