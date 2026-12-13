"""A plan's sentences when a count is one: the left-out and behind sentences, with the words
layer's rule for a count and its noun, plural unless the count is 1.

Where the count is one, the noun, its verb and the pronoun that
stands for it are singular; nothing else of the sentence moves. With two or more, each sentence
is the one the frozen tests of this folder hold, to the character.

The second count of the named plan's sentence follows the same rule: "1 of those is unknown",
and "0 of those are unknown", "2 of those are unknown".
"""

from __future__ import annotations

from typing import Any

import pytest

import f6p_support as s

ONE_LEFT_OUT_DEFAULT = "1 scenario is left out: the change does not reach it in recorded runs."
ONE_LEFT_OUT = "1 scenario is left out, and {u} of those are unknown, not clear."
ONE_BEHIND = "poisson.toml is 1 change behind this repo. The run goes ahead on the file as it is."


def sentences(*, default_compare: bool, leaves_out: list[dict[str, Any]], behind: int | None = None) -> list[str]:
    import importlib

    mcp_plan = importlib.import_module("poisson_labs.mcp_plan")
    plan = {"kind": "compare", "episodes": 6, "leaves_out": leaves_out, "setup_behind": behind}
    return mcp_plan.plan_sentences(plan, default_compare=default_compare)


def left(*outcomes: str) -> list[dict[str, Any]]:
    return [{"scenario": f"scenario_{index}", "outcome": outcome} for index, outcome in enumerate(outcomes)]


def test_one_scenario_left_out_of_a_default_comparison_is_said_in_the_singular() -> None:
    said = sentences(default_compare=True, leaves_out=left("not_seen"))
    assert ONE_LEFT_OUT_DEFAULT in said, said
    assert not any(line.startswith("1 scenarios") for line in said), said


def test_two_scenarios_left_out_of_a_default_comparison_keep_the_plural() -> None:
    said = sentences(default_compare=True, leaves_out=left("not_seen", "not_seen"))
    assert s.LEFT_OUT_DEFAULT.format(n=2) in said, said


@pytest.mark.parametrize(("outcomes", "expected"), [
    (("unknown",), "1 scenario is left out, and 1 of those is unknown, not clear."),
    (("no",), ONE_LEFT_OUT.format(u=0)),
    (("unknown", "no"), "2 scenarios are left out, and 1 of those is unknown, not clear."),
    (("unknown", "no", "no"), s.LEFT_OUT_ONE_UNKNOWN.format(n=3)),
    (("unknown", "unknown", "no"), s.LEFT_OUT.format(n=3, u=2)),
    (("no", "no"), s.LEFT_OUT.format(n=2, u=0)),
])
def test_the_named_plans_left_out_sentence_follows_the_count_of_scenarios(outcomes: tuple[str, ...], expected: str) -> None:
    said = sentences(default_compare=False, leaves_out=left(*outcomes))
    assert expected in said, said


def test_one_change_behind_is_said_in_the_singular() -> None:
    said = sentences(default_compare=True, leaves_out=[], behind=1)
    assert ONE_BEHIND in said, said
    assert s.BEHIND.format(n=2) in sentences(default_compare=True, leaves_out=[], behind=2)


def test_the_mcp_plan_tool_says_one_left_out_and_one_behind_in_the_singular(lab: Any) -> None:
    """The same through the `plan` tool: its answer's lines are these sentences."""
    lab.backend.plan_spec = {"leaves_out": ("lost_bag",), "setup_behind": 1}
    doc = lab.one("plan", {"kind": "compare"}).doc
    said = s.sentences(doc["answer"])
    assert any(line.startswith("1 scenario is left out") for line in said), said
    assert ONE_BEHIND in said, said
    assert not any("1 scenarios" in line or "1 changes" in line for line in said), said
