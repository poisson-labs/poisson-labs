"""The Scenarios page says what the rules of `poisson.toml` read. A rule on what the agent did reads
the agent; a rule on `ended` reads how the simulated customer ended the conversation, and the page
says that too where the file has one."""

from __future__ import annotations

from typing import Any

import pytest

import d_support as d

AGENT = {"outcome": "resolved", "when": "tool_called", "value": "refund", "scenarios": None, "line": 40, "cite": None}
ENDING = {"outcome": "resolved", "when": "ended", "value": "goal_met", "scenarios": None, "line": 44, "cite": None}
FIRST = "by the rules in poisson.toml, which read what the agent did"
LAST = "; they do not judge whether its answer was right."


@pytest.mark.parametrize(("rules", "between"), [([AGENT], ""), ([AGENT, ENDING], " and how the customer ended the conversation"), ([], "")],
                         ids=["the agent alone", "the ending too", "no rule known"])
def test_the_scenarios_page_says_what_the_rules_read(dash: Any, standin: Any, rules: list[dict], between: str) -> None:
    standin.get(f"/systems/{d.S}/setup")["parsed"]["outcomes"]["rules"] = rules
    lead = d.text_of(dash.open(d.ROUTES["P6"], ready="P6").locator("[data-lead]"))
    assert FIRST + between + LAST in lead, lead
