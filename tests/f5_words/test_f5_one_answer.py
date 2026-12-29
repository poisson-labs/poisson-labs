"""What got worse is one answer: the same scenarios, outcomes and counts wherever a person reads it.

Prove's documents are the kept ones. Where a case needs counts that none of them holds, `lay` puts
them over one cell, with the words Prove would give it.
"""

from __future__ import annotations

from typing import Any

import pytest

import f5_fixed_text as t
import prove_documents as docs

SCENARIOS = ("refund", "cancel", "seat_change", "baggage")


def cell(comparison: dict[str, Any], event: str, scenario: str) -> dict[str, Any]:
    held: dict[str, Any] = next(one for one in comparison["prove"]["by_event"][event]["cells"] if one["config"]["scenario"] == scenario)
    return held


def lay(comparison: dict[str, Any], event: str, scenario: str, before: int, after: int, word: str = "unchanged", *, counts: bool = False,
        pairs: int = 182, of: tuple[int, int] = (182, 182)) -> None:
    """One cell's counts: `before` and `after` of the pairs, which are also the sides' own where
    `of` is not given. `counts` is whether Prove counts the word."""
    held = cell(comparison, event, scenario)
    held.update(events_a=before, events_b=after, n_a=of[0], n_b=of[1], pairs=pairs, verdict=word, holm=counts, holm_one_sided=counts,
                rate_a=before / of[0], rate_b=after / of[1], direction="higher" if after > before else "lower" if after < before else "unchanged")
    for side, events in (("share_a", before), ("share_b", after)):
        held[side] = {"value": events / pairs} if pairs else None


def say(comparison: dict[str, Any], word: str) -> dict[str, Any]:
    comparison["verdict"] = comparison["prove"]["verdict"] = word
    return comparison


def quiet(name: str = "desk-compare-2") -> dict[str, Any]:
    """Four scenarios of 182 conversations a side, in which nothing moved."""
    held, _ = docs.planted("0.7.5", "flags_not_counted", name=name)
    for event, n in (("resolved", 109), ("unresolved", 73)):
        for scenario in SCENARIOS:
            lay(held, event, scenario, n, n)
    return say(held, "no significant change")


def coverage(comparison: dict[str, Any], scenario: str, **more: int) -> None:
    next(one for one in comparison["prove"]["coverage"] if one["config"]["scenario"] == scenario).update(more)


def lines(answer: Any, *about: str) -> list[str]:
    return [line.text for line in answer.lines if line.about in about]


# --- a scenario whose two sides have no conversation in common --------------------------------------


def apart(name: str = "desk-compare-2") -> dict[str, Any]:
    """`cancel` got safer. On `refund`, ten conversations of each side ended in an error, and they
    are not the same ten: no conversation gave a result on both sides."""
    held = quiet(name)
    lay(held, "resolved", "cancel", 109, 150, "safer", counts=True)
    lay(held, "resolved", "refund", 10, 10, pairs=0, of=(10, 10))
    lay(held, "unresolved", "refund", 0, 0, pairs=0, of=(10, 10))
    coverage(held, "refund", rows_a=20, rows_b=20, no_outcome_a=10, no_outcome_b=10)
    return say(held, "safer")


def test_a_scenario_with_no_conversation_in_common_is_not_said_to_show_no_change() -> None:
    answer = t.lab().verdict(apart())
    assert lines(answer, "verdict", "moved", "lost", "others") == [
        "1 of 4 scenarios got safer: cancel",
        "cancel: resolved rose from 109 of 182 to 150 of 182. How sure: fairly sure.",
        "10 of refund's 20 conversations before the edit and 10 of 20 after it ended in an error, and are not counted.",
        "The other 2 showed no significant change. A run this size can miss a small one."]


def test_a_scenario_with_no_conversation_in_common_is_not_among_the_unchanged_where_nothing_moved() -> None:
    held = apart()
    lay(held, "resolved", "cancel", 109, 109)
    say(held, "no significant change")
    assert lines(t.lab().verdict(held), "verdict") == ["3 scenarios showed no significant change"]
    status = t.lab().status_line(held)
    assert status is not None and status.startswith("no significant change: 3 of 4 scenarios; 20 conversations lost to errors")


def test_a_scenario_with_no_conversation_in_common_is_never_back() -> None:
    """It was worse in the change before. Ten of ten resolved on each side, but not the same ten."""
    before = quiet("desk-compare-1")
    lay(before, "resolved", "refund", 109, 79, "worse", counts=True)
    say(before, "worse")
    assert lines(t.lab().change(quiet(), earlier=[before]), "again") != [], "with its conversations in common, it is back"
    assert lines(t.lab().change(apart(), earlier=[before]), "again") == []
    # A change with nothing in common does not answer for a scenario either: the one before it does.
    assert lines(t.lab().change(quiet("desk-compare-3"), earlier=[apart(), before]), "again") == [
        "refund is back: resolved 109 of 182, as many as the baseline. It was 79 of 182 in change #1."]


def test_the_summary_gives_no_counts_of_a_scenario_with_no_conversation_in_common() -> None:
    said = summary(apart())
    assert "10 of 10" not in said and "| `refund` |" not in said and "| `baggage` | 109 of 182 | 109 of 182 |" in said


@pytest.mark.parametrize("side", ["share_a", "share_b"])
def test_counts_that_the_document_does_not_hold_are_not_made_from_other_conversations(side: str) -> None:
    """Prove tested 142 conversations here. Without a side's share of them, the counts of all the
    182 and 142 say the opposite of what it found, so the scenario is named and no count is said."""
    held, _ = docs.planted("0.7.5", "errors_contradict")
    cell(held, "resolved", "refund")[side] = None
    answer = t.lab().verdict(held)
    assert lines(answer, "verdict", "moved") == ["1 of 4 scenarios got safer: refund"]
    assert lines(answer, "others") == ["The other 3 showed no significant change. A run this size can miss a small one."]
    assert t.lab().status_line(held) == "safer: 1 of 4 scenarios; 40 conversations lost to errors"


def summary(comparison: dict[str, Any]) -> str:
    """What a pull request's run writes under its check."""
    from poisson_labs.words import _summary

    return _summary.summary({"system": "desk", "ending": {}, "posted": True, "kind": "check", "comparison": comparison, "started": {}})
