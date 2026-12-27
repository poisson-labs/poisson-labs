"""A plan's sentences when a count is one: what was not seen, what is left out and how far the
setup file is behind, with the words layer's rule for a count and its noun, plural unless the
count is 1.

Where the count is one, the noun, its verb and the pronoun that
stands for it are singular; nothing else of the sentence moves. With two or more, each sentence
is the one the frozen tests of this folder hold, to the character.

The second count of the named plan's sentence follows the same rule.
"""

from __future__ import annotations

from typing import Any

import pytest

import f6p_support as s

ONE_BEHIND = "poisson.toml is 1 change behind this repo. The run goes ahead on the file as it is."
DAYS = ("2026-12-10", "2026-12-25")


def sentences(*, leaves_out: list[dict[str, Any]], not_seen: dict[str, Any] | None = None, behind: int | None = None, **more: Any) -> list[str]:
    import importlib

    mcp_plan = importlib.import_module("poisson_labs.mcp_plan")
    plan = {"kind": "compare", "episodes": 6, "scenarios": None, "from_node": None, "covers": ["a", "b", "c"], "leaves_out": leaves_out,
            "not_seen": not_seen, "setup_behind": behind, **more}
    return mcp_plan.plan_sentences(plan)


def left(*outcomes: str) -> list[dict[str, Any]]:
    return [{"scenario": f"scenario_{index}", "outcome": outcome} for index, outcome in enumerate(outcomes)]


def seen(*names: str, conversations: int = 60) -> dict[str, Any]:
    return {"scenarios": list(names), "conversations": conversations, "first_day": DAYS[0], "last_day": DAYS[1]}


def test_one_scenario_left_out_of_the_smaller_comparison_is_said_in_the_singular() -> None:
    said = sentences(leaves_out=left("not_seen"), not_seen=seen("scenario_0", conversations=1))
    assert said.count("1 scenario is left out, as asked. It was not seen to reach this change, in 1 conversation recorded 2026-12-10 to "
                      "2026-12-25. Those runs may be of older code.") == 1, said
    assert not any("1 scenarios" in line or "1 conversations" in line for line in said), said


def test_two_scenarios_left_out_of_the_smaller_comparison_keep_the_plural() -> None:
    said = sentences(leaves_out=left("not_seen", "not_seen"), not_seen=seen("scenario_0", "scenario_1"))
    assert said.count("2 scenarios are left out, as asked. They were not seen to reach this change, in 60 conversations recorded 2026-12-10 "
                      "to 2026-12-25. Those runs may be of older code.") == 1, said


@pytest.mark.parametrize(("names", "expected"), [
    (("a",), "1 scenario was not seen to reach this change, in 60 conversations recorded 2026-12-10 to 2026-12-25. It is in this plan. "
             "To leave it out: /plan compare --reached"),
    (("a", "b"), "2 scenarios were not seen to reach this change, in 60 conversations recorded 2026-12-10 to 2026-12-25. They are in this "
                 "plan. To leave them out: /plan compare --reached"),
])
def test_what_was_not_seen_and_is_in_the_plan_follows_the_count(names: tuple[str, ...], expected: str) -> None:
    said = sentences(leaves_out=[], not_seen=seen(*names))
    assert said.count(expected) == 1, said


@pytest.mark.parametrize(("outcomes", "expected"), [
    (("unknown",), "1 scenario is left out, as asked. Whether the change reaches it is not known."),
    (("reached",), "1 scenario is left out, as asked."),
    (("unknown", "reached"), "2 scenarios are left out, as asked. Whether the change reaches 1 of them is not known."),
    (("unknown", "reached", "reached"), "3 scenarios are left out, as asked. Whether the change reaches 1 of them is not known."),
    (("unknown", "unknown", "reached"), "3 scenarios are left out, as asked. Whether the change reaches 2 of them is not known."),
    (("reached", "reached"), "2 scenarios are left out, as asked."),
])
def test_the_named_plans_left_out_sentence_follows_the_count_of_scenarios(outcomes: tuple[str, ...], expected: str) -> None:
    said = sentences(leaves_out=left(*outcomes), scenarios=["a", "b", "c"])
    assert said.count(expected) == 1, said


def test_one_change_behind_is_said_in_the_singular() -> None:
    said = sentences(leaves_out=[], behind=1)
    assert ONE_BEHIND in said, said
    assert s.BEHIND.format(n=2) in sentences(leaves_out=[], behind=2)


def test_the_mcp_plan_tool_says_one_left_out_and_one_behind_in_the_singular(lab: Any) -> None:
    """The same through the `plan` tool: its answer's lines are these sentences."""
    lab.backend.plan_spec = {"leaves_out": ("lost_bag",), "setup_behind": 1}
    doc = lab.one("plan", {"kind": "compare"}).doc
    said = s.sentences(doc["answer"])
    assert any(line.startswith("1 scenario is left out") for line in said), said
    assert ONE_BEHIND in said, said
    assert not any("1 scenarios" in line or "1 changes" in line for line in said), said
