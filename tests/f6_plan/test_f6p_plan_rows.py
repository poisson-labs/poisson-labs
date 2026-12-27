"""The plan block a person reads before a `y` (`poisson approve` and the chat's `/plan` print the
same lines): a comparison says what each side holds, what it compares, what it leaves out, what
it calls and where it runs, each on a row of its own; one conversation is "1 conversation"."""

from __future__ import annotations

import re
from typing import Any

import pytest

pytestmark = pytest.mark.unit

RECORDED = "It replays recorded replies: no key is used and no model is called."


def compare(**more: Any) -> dict[str, Any]:
    plan: dict[str, Any] = {
        "name": "shop-compare-2", "kind": "compare", "system": "shop", "scenarios": None, "from_node": None, "episodes": 72,
        "estimate_usd": "0.96", "cap_usd": "5.00", "same_conversations": True, "covers": ["a", "b", "c"],
        "leaves_out": [{"scenario": "d", "outcome": "not_seen"}, {"scenario": "e", "outcome": "not_seen"}],
        "not_seen": {"scenarios": ["d", "e"], "conversations": 48, "first_day": "2026-12-10", "last_day": "2026-12-25"},
        "sweep": {"plan": {"replicates": 24}, "design_mde": {"mde": 0.282}}, "arm": {"kind": "working_tree", "ref": None, "model": None},
        "does": {"kind": "compare", "against": "shop-base-7"}, "calls": {"client": "openai", "model": "gpt-5.2"}, "says": [],
        "where": "this_machine", "made_by": "chat", "ran": "poisson-prove sweep --dry-run"}
    plan.update(more)
    return plan


def rows(plan: dict[str, Any]) -> dict[str, str]:
    from poisson_labs import setup_cli

    out: dict[str, str] = {}
    for line in setup_cli.plan_lines(plan, shown_by="chat")[2:]:
        found = re.match(r"^ {11}(per side|compares|leaves out|not seen|simulates|calls|can see|where|ran|measured|cap|planned by) +(.*)$", line)
        assert found, f"a line of the block is no row: {line!r}"
        out[found.group(1)] = found.group(2)
    return out


def test_a_comparison_has_a_row_for_each_side_what_it_compares_calls_and_where() -> None:
    held = rows(compare())
    assert list(held) == ["per side", "compares", "leaves out", "calls", "can see", "where", "ran"]
    assert held["per side"] == "72 conversations: 3 scenarios, 24 each"
    assert held["compares"] == "your working tree against shop-base-7"
    assert held["leaves out"] == ("2 scenarios are left out, as asked. They were not seen to reach this change, in 48 conversations "
                                  "recorded 2026-12-10 to 2026-12-25. Those runs may be of older code.")
    assert held["calls"] == "the system's model, the simulated customer's model"
    assert held["where"] == "this machine"


def test_the_head_line_does_not_say_all_scenarios_when_some_are_left_out() -> None:
    from poisson_labs import setup_cli

    assert "all scenarios" not in setup_cli.plan_lines(compare())[0]
    assert "all scenarios" in setup_cli.plan_lines(compare(leaves_out=[]))[0]
    assert "leaves out" not in rows(compare(leaves_out=[]))


def test_a_comparison_of_every_scenario_says_what_was_not_seen_on_a_row_of_its_own() -> None:
    held = rows(compare(leaves_out=[], covers=["a", "b", "c", "d", "e"]))
    assert list(held) == ["per side", "compares", "not seen", "calls", "can see", "where", "ran"]
    assert held["not seen"] == ("2 scenarios were not seen to reach this change, in 48 conversations recorded 2026-12-10 to 2026-12-25. "
                                "They are in this plan. To leave them out: /plan compare --reached")
    assert "not seen" not in rows(compare(leaves_out=[], not_seen=None))


def test_a_comparison_from_a_part_or_of_a_ref_says_so() -> None:
    assert rows(compare(from_node="prompt:refunds"))["compares"] == "your working tree against shop-base-7, from prompt:refunds"
    assert rows(compare(arm={"kind": "ref", "ref": "feature-x", "model": None}))["compares"] == "feature-x against shop-base-7"
    assert "leaves out" not in rows(compare(scenarios=["a", "b", "c"]))


def test_recorded_replies_are_what_the_run_calls() -> None:
    assert rows(compare(says=[RECORDED]))["calls"] == "recorded replies: no key is used and no model is called"


def test_one_scenario_left_out_and_one_conversation_are_singular() -> None:
    from poisson_labs import setup_cli

    one = {"scenarios": ["d"], "conversations": 24, "first_day": "2026-12-25", "last_day": "2026-12-25"}
    assert rows(compare(leaves_out=[{"scenario": "d", "outcome": "not_seen"}], not_seen=one))["leaves out"] == \
        ("1 scenario is left out, as asked. It was not seen to reach this change, in 24 conversations recorded 2026-12-25. "
         "Those runs may be of older code.")
    smoke = {"name": "shop-smoke-1", "kind": "smoke", "system": "shop", "scenarios": None, "episodes": 1, "estimate_usd": "0.00",
             "cap_usd": "5.00", "covers": ["a"], "sweep": {"plan": {"replicates": 1}}, "calls": "recorded replies", "says": [RECORDED],
             "where": "this_machine", "made_by": "chat", "ran": "poisson-prove sweep"}
    lines = setup_cli.plan_lines(smoke, shown_by="chat")
    assert "1 conversation ·" in lines[1] and "1 conversations" not in lines[1]
    assert "per side" not in rows(smoke) and "compares" not in rows(smoke)


def test_a_baseline_says_what_it_simulates() -> None:
    base = compare(kind="baseline", leaves_out=[], covers=["a", "b", "c", "d", "e"], arm=None, does={"kind": "baseline", "against": None})
    assert rows(base)["simulates"] == "every scenario, 24 times each"
    assert "per side" not in rows(base)
