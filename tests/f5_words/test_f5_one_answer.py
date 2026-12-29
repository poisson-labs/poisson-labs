"""What got worse is one answer: the same scenarios, outcomes and counts wherever a person reads it.

Prove's documents are the kept ones. Where a case needs counts that none of them holds, `lay` puts
them over one cell, with the words Prove would give it.
"""

from __future__ import annotations

import copy
from decimal import Decimal
from typing import Any

import pytest

import f5_documents as d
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


# --- where runs die, with no scenario named ---------------------------------------------------------


@pytest.mark.parametrize(("case", "chosen"), [
    ("one_counted_three_flagged", ("refund", "worse")), ("worse_elsewhere", ("on_time_complaint", "worse")),
    ("crash_elsewhere", ("on_time_complaint", "worse")), ("errors_contradict", ("refund", "moved")), ("flags_not_counted", (None, "none_moved"))])
def test_the_scenario_shown_is_the_one_the_first_line_names(case: str, chosen: tuple[str | None, str]) -> None:
    """The first that got worse, on whichever outcome; with none, the first that moved; and the
    whole run where Prove marks scenarios and counts none of them."""
    from poisson_labs import reads

    comparison, _ = docs.planted("0.7.5", case)
    assert reads.choose_scenario(comparison) == chosen
    first = lines(t.lab().verdict(comparison), "verdict")[0]
    assert chosen[0] is None or chosen[0] in first


def test_a_crash_is_shown_where_no_other_outcome_is_compared() -> None:
    from poisson_labs import reads

    held, _ = docs.planted("0.7.5", "crash_elsewhere")
    held["prove"]["by_event"] = {"app_error": held["prove"]["by_event"]["app_error"]}
    assert reads.choose_scenario(held) == ("on_time_complaint", "worse")
    assert where(held)[:1] == ["on_time_complaint got worse in change #3, so it is the one shown."]
    assert "on_time_complaint: app_error rose from 0 of 31 to 14 of 31. app_error is the agent's own code stopping with an error. How sure: sure." in where(held)


def where(comparison: dict[str, Any]) -> list[str]:
    """What `/where` says of a change, of the scenario it shows with none named."""
    from poisson_labs import reads

    scenario, chosen = reads.choose_scenario(comparison)
    return [line.text for line in t.lab().where(d.worse_where(), comparison=comparison, chosen=chosen, scenario=scenario).lines]


def test_where_gives_the_figure_of_the_outcome_that_got_worse() -> None:
    held, _ = docs.planted("0.7.5", "worse_elsewhere")
    said = where(held)
    assert said[0] == "on_time_complaint got worse in change #3, so it is the one shown."
    assert "on_time_complaint: forbidden_action rose from 0 of 31 to 12 of 31. How sure: fairly sure." in said


def test_where_does_not_say_that_a_scenario_got_worse_that_is_not_counted() -> None:
    """All four are marked and none counts: the whole run is shown, and a scenario asked for by
    name has what Prove could catch in it, and no line that it fell."""
    held, _ = docs.planted("0.7.5", "flags_not_counted")
    assert where(held)[0] == "No scenario moved in change #3, so this is the whole run."
    named = [line.text for line in t.lab().where(d.worse_where(), comparison=held, scenario="cancel").lines if line.about == "figure"]
    assert len(named) == 1 and named[0].startswith("The smallest change Prove could catch here in cancel is ")


def test_where_names_the_outcome_that_moved_where_none_is_declared() -> None:
    held = undeclared("escalated", "handed_over")
    rose(held, "handed_over", "cancel")
    said = where(say(held, "higher"))
    assert said[0] == "cancel moved in change #2, so it is the one shown."
    assert "cancel: handed_over rose from 20 of 182 to 70 of 182. How sure: fairly sure." in said
    assert not any("these counts are of escalated" in line for line in said)


# --- "also fell" ------------------------------------------------------------------------------------


@pytest.mark.parametrize(("counted", "said"), [
    ((109, 150, "safer"), "resolved fell on cancel, but not clearly enough to count as worse."),
    ((109, 79, "worse"), "resolved also fell on cancel, but not clearly enough to count as worse.")])
def test_also_is_said_only_where_a_counted_move_went_the_same_way(counted: tuple[int, int, str], said: str) -> None:
    held = quiet()
    before, after, word = counted
    lay(held, "resolved", "refund", before, after, word, counts=True)
    lay(held, "resolved", "cancel", 109, 95, "worse")
    assert lines(t.lab().verdict(say(held, word)), "unclear") == [said]


def test_also_is_not_said_of_a_move_on_another_outcome() -> None:
    """`refund` ended unresolved more often, which is a rise, and `resolved` fell on `cancel`."""
    held = quiet()
    lay(held, "unresolved", "refund", 73, 110, "worse", counts=True)
    lay(held, "resolved", "cancel", 109, 95, "worse")
    assert lines(t.lab().verdict(say(held, "worse")), "unclear") == ["resolved fell on cancel, but not clearly enough to count as worse."]


# --- a pull request's status ------------------------------------------------------------------------


@pytest.mark.parametrize("limit", ["unknown", "", "0.17", float("nan"), float("inf"), Decimal("NaN"), True, [], {}], ids=repr)
def test_a_status_leaves_out_a_limit_that_is_no_finite_number(limit: Any) -> None:
    """As the answer does, which has no line for it."""
    held = quiet()
    held["prove"]["by_event"]["resolved"]["max_mde_unchanged"] = limit
    assert t.lab().status_line(held) == "no significant change: 4 scenarios"
    assert lines(t.lab().verdict(held), "limit") == []
