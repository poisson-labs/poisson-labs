"""What got worse is one answer: the same scenarios, outcomes and counts wherever a person reads it.

Prove's documents are the kept ones. Where a case needs counts that none of them holds, `lay` puts
them over one cell, with the words Prove would give it.
"""

from __future__ import annotations

import copy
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


# --- runs that declare no outcomes ------------------------------------------------------------------


def undeclared(*events: str) -> dict[str, Any]:
    """`quiet`, of runs whose setup says of no outcome that it is a success or a failure. Prove
    compares each outcome but the most frequent, and says of each only whether it rose or fell."""
    held = quiet()
    panel = held["prove"]["by_event"]["resolved"]
    held["prove"]["by_event"] = {event: {**copy.deepcopy(panel), "event": event, "kind": None} for event in events}
    held["prove"]["events"] = list(events)
    for event in events:
        for scenario in SCENARIOS:
            lay(held, event, scenario, 20, 20)
    return held


def rose(comparison: dict[str, Any], event: str, scenario: str) -> None:
    lay(comparison, event, scenario, 20, 70, "higher", counts=True)


def fell(comparison: dict[str, Any], event: str, scenario: str) -> None:
    lay(comparison, event, scenario, 70, 20, "lower", counts=True)


OTHERS = "The other {n} showed no significant change. A run this size can miss a small one."


def test_with_no_outcome_declared_a_move_on_the_second_outcome_is_said() -> None:
    held = undeclared("escalated", "handed_over")
    rose(held, "handed_over", "cancel")
    say(held, "higher")
    answer = t.lab().verdict(held)
    assert lines(answer, "verdict", "no_success", "moved", "others") == [
        "1 of 4 scenarios had a higher handed_over rate: cancel",
        "cancel: handed_over rose from 20 of 182 to 70 of 182. How sure: fairly sure.", OTHERS.format(n=3)]
    assert answer.next == "/where cancel"
    assert t.lab().status_line(held) == "higher: handed_over rate in 1 of 4 scenarios (cancel 20 → 70 of 182)"
    said = summary(held)
    assert "| `cancel` | `handed_over` | 20 of 182 | 70 of 182 | fairly sure |" in said and "No scenario moved significantly." not in said


def test_with_no_outcome_declared_each_outcome_that_moved_is_named_with_its_own_scenarios() -> None:
    held = undeclared("escalated", "handed_over")
    rose(held, "escalated", "refund")
    rose(held, "handed_over", "cancel")
    say(held, "higher")
    answer = t.lab().verdict(held)
    assert lines(answer, "verdict", "others") == [
        "1 of 4 scenarios had a higher escalated rate: refund", "1 of 4 scenarios had a higher handed_over rate: cancel", OTHERS.format(n=2)]
    assert sorted(lines(answer, "moved")) == [
        "cancel: handed_over rose from 20 of 182 to 70 of 182. How sure: fairly sure.",
        "refund: escalated rose from 20 of 182 to 70 of 182. How sure: fairly sure."]
    assert t.lab().status_line(held) == "higher: escalated rate in 1 and handed_over rate in 1 of 4 scenarios"
    said = summary(held)
    assert "| `cancel` | `handed_over` | 20 of 182 |" in said and "| `refund` | `escalated` | 20 of 182 |" in said


def test_one_scenario_that_moved_on_two_outcomes_has_a_line_for_each() -> None:
    held = undeclared("escalated", "handed_over")
    rose(held, "escalated", "cancel")
    fell(held, "handed_over", "cancel")
    say(held, "mixed")
    answer = t.lab().verdict(held)
    assert lines(answer, "verdict", "moved", "others") == [
        "1 of 4 scenarios had a higher escalated rate: cancel", "1 of 4 scenarios had a lower handed_over rate: cancel",
        "cancel: escalated rose from 20 of 182 to 70 of 182. How sure: fairly sure.",
        "cancel: handed_over fell from 70 of 182 to 20 of 182. How sure: fairly sure.", OTHERS.format(n=3)]
    assert t.lab().status_line(held) == "mixed: escalated rate higher in 1 and handed_over rate lower in 1 of 4 scenarios"


def test_a_status_of_many_outcomes_with_long_names_fits() -> None:
    events = [f"outcome_{'x' * 40}_{n}" for n in range(6)]
    held = undeclared(*events)
    for event in events:
        rose(held, event, "cancel")
    status = t.lab().status_line(say(held, "higher"))
    assert status is not None and len(status) <= 140 and status.startswith("higher: outcome_") and "of 4 scenarios" in status


def test_the_names_are_references_for_a_coding_agent_there_too() -> None:
    held = undeclared("escalated", "handed_over")
    rose(held, "handed_over", "cancel")
    answer = t.lab().verdict(say(held, "higher"), names=False)
    assert lines(answer, "verdict") == ["1 of 4 scenarios had a higher outcome 1 rate: scenario 1"]
    assert [(one.ref, one.name) for one in answer.refs] == [("outcome 1", "handed_over"), ("scenario 1", "cancel")]
