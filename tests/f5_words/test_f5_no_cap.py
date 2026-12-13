"""A plan with no cap, under the guard.

For a plan whose `cap_usd` is `null` the plan line shows no cap clause, and the `cap` row
reads "No cap is set: setup asks you for one.". No figure stands in for the cap.

The row itself is held where a person sees a plan, on the plan block of `poisson approve` and the
chat's `/plan` (`tests/f6_plan/test_f6p_no_cap.py`). Here is its twin for the guard: the planted
plan of `f5_sentences.plan()` with its cap taken away. Its allowed set holds no cap and no bound, so
a sentence that gives the plan a cap, in any figure, is dropped. F5.22's whole plan line (`plan()`
for a run's plan) is not held by these tests.
"""

from __future__ import annotations

from typing import Any

import pytest

import f5_sentences as planted
import f5_support as s

NO_CAP = "No cap is set: setup asks you for one."


def plan_with_no_cap() -> Any:
    """The planted plan with `cap_usd` `null`: the plan line with no cap clause, the `cap` row
    with its sentence, and an allowed set that holds the estimate and no cap."""
    return s.made(
        "plan",
        "plan",
        ["192 conversations of cs-agents on this machine, ~$1.63 of your agent's own calls"],
        tool="Prove",
        rows=[("simulates", ["every scenario 24 times"]), ("where", ["this machine"]), ("cap", [NO_CAP])],
        numbers=[("192", "count"), ("1.63", "money"), ("24", "count")],
        bounds=[],
    )


def test_f5_no_cap_the_planted_plan_differs_from_the_capped_one_only_by_its_cap() -> None:
    """The twin is the capped plan less its cap: the same line up to the cap clause, the same rows
    and one more, and the same allowed numbers less the cap's."""
    capped, bare = planted.plan(), plan_with_no_cap()
    assert capped.lines[0].text == bare.lines[0].text + ", cap $2.00"
    assert [(row.label, row.values) for row in bare.rows] == [*[(row.label, row.values) for row in capped.rows], ("cap", (NO_CAP,))]
    assert set(capped.allowed.numbers) - set(bare.allowed.numbers) == {("2.00", "money")}
    assert tuple(capped.allowed.bounds) == (("2.00", "cap"),) and tuple(bare.allowed.bounds) == ()
    assert "$2.00" not in bare.lines[0].text and "cap" not in bare.lines[0].text


@pytest.mark.parametrize("sentences", [
    ("The plan simulates 192 conversations for $1.63.",),
    ("The plan simulates 192 conversations.", "Its estimate is $1.63."),
    ("The plan has not been given a cap.",),
])
def test_f5_no_cap_what_is_true_of_a_plan_with_no_cap_is_shown(sentences: tuple[str, ...]) -> None:
    """The estimate and the counts pass the guard as they are, and so does saying, with no
    figure, that the plan has no cap. (The row's own sentence is the lab's fixed line, which the
    guard never reads; said again by a model it is dropped, for its "No" and its "one".)"""
    s.passes(sentences, plan_with_no_cap())


@pytest.mark.parametrize("sentences", [
    ("The cap is $2.00.",),
    ("It stops at the cap, at most $2.00.",),
    ("The plan simulates 192 conversations.", "They cost up to $2.00."),
    ("The plan is capped at $0.",),
    ("The plan is capped at $0.00.",),
    ("The cap is $5.00.",),
])
def test_f5_no_cap_a_cap_figure_said_of_a_plan_with_no_cap_is_dropped(sentences: tuple[str, ...]) -> None:
    """No figure stands in for the cap: a sentence that gives the plan a cap, the capped plan's
    own $2.00, a "$0" or any other amount, is dropped whole as a number the tool did not give
    (check 2). The first three pass under the capped plan, so it is the cap's absence that
    drops them."""
    s.dropped(sentences, plan_with_no_cap(), 2)


@pytest.mark.parametrize("sentences", [("The cap is $2.00.",), ("It stops at the cap, at most $2.00.",),
                                       ("The plan simulates 192 conversations.", "They cost up to $2.00.")])
def test_f5_no_cap_the_same_sentences_pass_under_the_capped_plan(sentences: tuple[str, ...]) -> None:
    s.passes(sentences, planted.plan())


@pytest.mark.parametrize("sentences", [("The plan costs at most $1.63.",), ("The plan costs up to $1.63.",)])
def test_f5_no_cap_the_estimate_is_not_said_as_a_cap(sentences: tuple[str, ...]) -> None:
    """With no cap in the allowed set, the estimate cannot be worded as one: a cap's comparison
    phrase before it is a bound the answer does not hold (check 4)."""
    s.dropped(sentences, plan_with_no_cap(), 4)
