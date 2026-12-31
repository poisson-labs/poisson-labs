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
from laid_documents import SCENARIOS, cell, coverage, lay, quiet, say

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


# --- whether a scenario is back ---------------------------------------------------------------------


def broke(resolved: tuple[int, int] = (109, 79), unresolved: tuple[int, int] | None = None) -> dict[str, Any]:
    """The change before, which made `refund` worse."""
    held = quiet("desk-compare-1")
    lay(held, "resolved", "refund", *resolved, "worse", counts=True)
    if unresolved:
        lay(held, "unresolved", "refund", *unresolved, "worse", counts=True)
    return say(held, "worse")


def back(now: dict[str, Any], before: dict[str, Any]) -> str:
    """The one line on `refund`, without its end, which says what it was in the change before."""
    said = lines(t.lab().change(now, earlier=[before]), "again")
    assert len(said) == 1 and said[0].endswith(" in change #1."), said
    return said[0].partition(" It was ")[0]


@pytest.mark.parametrize(("base", "then", "now", "said"), [
    (143, 74, 137, "is not worse here: resolved 137 of 182, against the baseline's 143."),
    (109, 90, 89, "is not clearly back: resolved 89 of 182, against the baseline's 109."),
    (109, 90, 90, "is not clearly back: resolved 90 of 182, against the baseline's 109."),
    (109, 79, 94, "is not clearly back: resolved 94 of 182, against the baseline's 109."),
    (109, 79, 95, "is not worse here: resolved 95 of 182, against the baseline's 109."),
    (109, 79, 109, "is back: resolved 109 of 182, as many as the baseline."),
    (109, 79, 180, "is back: resolved 180 of 182, as many as the baseline.")], ids=lambda one: str(one)[:24])
def test_a_scenario_is_back_where_it_is_nearer_to_the_baseline_than_to_the_change_that_broke_it(base: int, then: int, now: int, said: str) -> None:
    """Halfway, 94 between 109 and 79, is not back."""
    held = quiet()
    lay(held, "resolved", "refund", base, now)
    assert back(held, broke((base, then))) == f"refund {said}"


def step(n: int, now: int, *, base: int = 109, word: str = "no significant change") -> dict[str, Any]:
    """Change `n`, in which `now` of `refund`'s 182 conversations resolved and nothing is marked."""
    held = quiet(f"desk-compare-{n}")
    lay(held, "resolved", "refund", base, now)
    return say(held, word)


BACK_FROM_1 = "refund is back: resolved 109 of 182, as many as the baseline. It was 79 of 182 in change #1."


def test_a_scenario_mended_in_two_steps_is_back_from_the_change_that_broke_it() -> None:
    """79 of 182 in change 1, 85 in change 2, which is not clearly back, and all of them in change 3."""
    assert lines(t.lab().change(step(2, 85), earlier=[broke()]), "again") == [
        "refund is not clearly back: resolved 85 of 182, against the baseline's 109. It was 79 of 182 in change #1."]
    assert lines(t.lab().change(step(3, 109), earlier=[step(2, 85), broke()]), "again") == [BACK_FROM_1]


def test_a_change_too_small_to_tell_does_not_answer_for_a_scenario() -> None:
    small = step(2, 109, word="too small to tell")
    assert lines(t.lab().change(step(3, 109), earlier=[small, broke()]), "again") == [BACK_FROM_1]


def test_a_scenario_still_halfway_is_said_against_the_change_that_broke_it() -> None:
    assert lines(t.lab().change(step(4, 86), earlier=[step(3, 85), step(2, 84), broke()]), "again") == [
        "refund is not clearly back: resolved 86 of 182, against the baseline's 109. It was 79 of 182 in change #1."]


@pytest.mark.parametrize("steps", [[109], [100], [109, 85], [85, 109]], ids=str)
def test_a_scenario_that_was_back_before_is_not_said_to_be_back_again(steps: list[int]) -> None:
    """`steps` are the changes since it broke, newest first. In one of them it was back."""
    since = [step(len(steps) + 1 - n, now) for n, now in enumerate(steps)]
    assert lines(t.lab().change(step(len(steps) + 2, 109), earlier=[*since, broke()]), "again") == []


def read_back(comparison: dict[str, Any], *earlier: dict[str, Any]) -> list[str]:
    """The changes that are asked for, newest first, to say whether a scenario is back."""
    from poisson_labs import reads

    asked: list[str] = []
    held = {one["name"]: one for one in earlier}

    def read(name: str) -> dict[str, Any]:
        asked.append(name)
        return held[name]

    listed = [{"name": one["name"], "verdict": one["verdict"]} for one in (comparison, *earlier)]
    assert list(reads.earlier_changes(comparison, listed, read)) == [held[name] for name in asked]
    return [name.rpartition("-")[2] for name in asked]


def test_the_change_behind_a_halfway_one_is_asked_for_and_none_behind_one_that_says() -> None:
    assert read_back(step(4, 109), step(3, 85), step(2, 84), broke()) == ["3", "2", "1"]
    assert read_back(step(4, 109), step(3, 109), step(2, 84), broke()) == ["3"], "as good as the baseline there"
    assert read_back(step(3, 109), step(2, 85)) == [], "no change made anything worse"


def fell_to(n: int, now: int) -> dict[str, Any]:
    """Change `n`, which left `now` of `refund`'s 182 conversations resolved and is counted worse."""
    held = quiet(f"desk-compare-{n}")
    lay(held, "resolved", "refund", 109, now, "worse", counts=True)
    return say(held, "worse")


def test_a_scenario_that_is_worse_and_was_worse_still_says_what_it_was() -> None:
    """After half a repair the counts against the baseline are a fall."""
    said = lines(t.lab().change(fell_to(2, 60), earlier=[fell_to(1, 0)]), "verdict", "moved", "part_back", "again")
    assert said == ["1 of 4 scenarios got worse: refund", "refund: resolved fell from 109 of 182 to 60 of 182. How sure: fairly sure.",
                    "refund was lower still in change #1: resolved 0 of 182."]


@pytest.mark.parametrize("before", [[fell_to(1, 60)], [fell_to(1, 80)], [step(1, 109)], [step(2, 109), fell_to(1, 0)], []],
                         ids=["the same", "nearer", "not worse", "back between", "none"])
def test_a_scenario_that_was_no_further_from_the_baseline_says_nothing_of_it(before: list[dict[str, Any]]) -> None:
    assert lines(t.lab().change(fell_to(3, 60), earlier=before), "part_back") == []


def test_after_a_worse_change_only_the_newest_that_ran_the_scenario_is_asked_for() -> None:
    assert read_back(fell_to(4, 60), fell_to(3, 0), fell_to(2, 0), broke()) == ["3"]
    elsewhere = fell_to(3, 0)
    for cells in elsewhere["prove"]["by_event"].values():
        cells["cells"] = [cell for cell in cells["cells"] if cell["config"]["scenario"] != "refund"]
    assert read_back(fell_to(4, 60), elsewhere, fell_to(2, 0), broke()) == ["3", "2"], "it did not run there"
    assert read_back(fell_to(2, 60), step(1, 109)) == [], "no change before it made anything worse"


def test_conversations_lost_to_errors_count_against_a_scenario() -> None:
    """83 of 182 resolved and 40 gave no result, against 109 before and 79 in the change that broke
    it. Of the conversations that both sides have, 83 of 142 resolved, more than the baseline's 69."""
    now, _ = docs.planted("0.7.5", "errors_contradict", name="desk-compare-2")
    assert back(now, broke()) == "refund is not clearly back: resolved 83 of 142, against the baseline's 69."


def test_a_scenario_with_ten_conversations_left_of_182_is_not_back() -> None:
    held = quiet()
    lay(held, "resolved", "cancel", 109, 155, "safer", counts=True)
    lay(held, "resolved", "refund", 5, 5, pairs=10, of=(182, 10))
    cell(held, "resolved", "refund").update(events_a=109)
    coverage(held, "refund", rows_a=182, rows_b=182, no_outcome_b=172)
    assert back(say(held, "safer"), broke()) == "refund is not clearly back: resolved 5 of 10, against the baseline's 5."


def test_it_is_back_on_every_outcome_the_change_made_worse_or_it_is_not_back() -> None:
    """`resolved` is where it was. `unresolved` rose from 73 to 103, and is at 95: nearer to 103."""
    held = quiet()
    lay(held, "unresolved", "refund", 73, 95)
    assert back(held, broke((109, 79), (73, 103))) == "refund is not clearly back: unresolved 95 of 182, against the baseline's 73."
    lay(held, "unresolved", "refund", 73, 80)
    assert back(held, broke((109, 79), (73, 103))) == "refund is back: resolved 109 of 182, as many as the baseline."


def test_a_conversation_with_no_result_counts_against_an_outcome_that_is_bad_when_it_rises() -> None:
    """73 of the 162 that gave a result ended unresolved, and 20 gave none: up to 93 of 182, nearer
    to the 103 of the change that broke it than to the baseline's 73."""
    held = quiet()
    lay(held, "resolved", "refund", 97, 97, pairs=162, of=(182, 162))
    cell(held, "resolved", "refund").update(events_a=109)
    lay(held, "unresolved", "refund", 65, 65, pairs=162, of=(182, 162))
    cell(held, "unresolved", "refund").update(events_a=73, events_b=73)
    coverage(held, "refund", rows_a=182, rows_b=182, no_outcome_b=20)
    before = quiet("desk-compare-1")
    lay(before, "unresolved", "refund", 73, 103, "worse", counts=True)
    assert back(held, say(before, "worse")).startswith("refund is not clearly back: unresolved ")


def after(fix: dict[str, Any], before: dict[str, Any]) -> list[str]:
    """What a fix check says first: each scenario that the change made worse, by the fix's own run."""
    from poisson_labs.words import _again, _refs

    return [line.text for line in _again.lines(_again.after_fix(fix, before), _refs.Names(True))]


def test_after_a_fix_still_worse_is_said_on_the_outcome_that_is_still_worse() -> None:
    """`resolved` is above the baseline and `forbidden_action` is worse: not "still worse: resolved"."""
    fix, _ = docs.planted("0.7.5", "worse_elsewhere", name="desk-fix-2")
    before, _ = docs.planted("0.7.5", "worse_elsewhere", name="desk-compare-1")
    lay(before, "resolved", "on_time_complaint", 17, 3, "worse", counts=True, pairs=31, of=(31, 31))
    lay(before, "forbidden_action", "on_time_complaint", 0, 2, pairs=31, of=(31, 31))
    assert after(fix, before) == ["on_time_complaint is still worse: forbidden_action 12 of 31, against the baseline's 0. It was 2 of 31 in change #1."]


def test_after_a_fix_the_outcome_still_worse_is_one_the_change_broke_where_there_is_one() -> None:
    fix = quiet("desk-fix-2")
    lay(fix, "unresolved", "refund", 73, 101, "worse", counts=True)
    assert after(say(fix, "worse"), broke((109, 79), (73, 103))) == [
        "refund is still worse: unresolved 101 of 182, against the baseline's 73. It was 103 of 182 in change #1."]


def test_after_a_fix_a_scenario_nearer_to_the_change_that_broke_it_is_not_clearly_back() -> None:
    fix = quiet("desk-fix-2")
    lay(fix, "resolved", "refund", 109, 89)
    assert after(fix, broke((109, 90))) == ["refund is not clearly back: resolved 89 of 182, against the baseline's 109. It was 90 of 182 in change #1."]


# --- the statistics, and the demo's last step -------------------------------------------------------


def test_the_statistics_give_the_shares_of_the_pairs_the_test_is_of() -> None:
    """40 of `refund`'s conversations were lost. Of the 142 pairs, resolved rose from 69 to 83; of
    each side's own conversations it is 109 of 182 and 83 of 142, which is a fall."""
    held, _ = docs.planted("0.7.5", "errors_contradict")
    row = next(one for one in t.lab().stats(held).rows if one.label == "refund")
    assert row.values[0].startswith("48.6 → 58.5 points  q "), row.values
    assert "interval 4.7 to 18.4" in row.values[0]


def test_the_statistics_have_no_row_where_nothing_was_compared() -> None:
    assert "refund" not in [one.label for one in t.lab().stats(apart()).rows]


def last_step(comparison: dict[str, Any], rows: list[dict[str, Any]]) -> tuple[str, list[str]]:
    """What the demo's last step prints, on one line, and which conversations' text it asks for."""
    from types import SimpleNamespace

    from poisson_labs import demo_story

    asked: list[str] = []

    def get(path: str, headers: Any = None) -> Any:
        if "/rows?" in path or path.endswith("/rows"):
            return SimpleNamespace(ok=True, body={"items": rows, "next_cursor": None})
        asked.append(path)
        return SimpleNamespace(ok=False, body=None)

    story = demo_story.Story.__new__(demo_story.Story)
    story.__dict__.update(screen=demo_story.Screen(False, 400), lab=SimpleNamespace(get=get), success="resolved", throwaway=True, how_sure="",
                          setup={}, setup_text="", scenarios=[])
    comparison["runs"] = {"before": {"name": "one"}, "after": {"name": "two"}}
    story.step_6(comparison)
    return " ".join(" ".join(story.screen.lines).split()), asked


def pair(scenario: str, seed: int, before: str | None, after: str | None) -> dict[str, Any]:
    return {"scenario": scenario, "seed": seed, "before": {"row": f"{scenario}-{seed}-before", "outcome": before},
            "after": {"row": f"{scenario}-{seed}-after", "outcome": after}}


def test_the_demo_counts_what_prove_counts() -> None:
    """Prove marks three scenarios worse and counts one."""
    held = quiet()
    for scenario in ("cancel", "seat_change"):
        lay(held, "resolved", scenario, 109, 101, "worse")
    lay(held, "resolved", "refund", 109, 60, "worse", counts=True)
    rows = [pair("cancel", 1, "resolved", "unresolved"), pair("refund", 7, "resolved", "unresolved")]
    said, asked = last_step(say(held, "worse"), rows)
    assert "made 1 of the 4 requests worse." in said and "refund resolved 109 of 182 before the edit, 60 of 182 after" in said
    assert "cancel" not in said and {one.rsplit("/", 1)[-1].split("-")[0] for one in asked if "content" not in one} == {"refund"}


def test_the_demo_names_what_is_marked_where_the_word_is_worse_and_nothing_is_counted() -> None:
    """Prove's word is worse only where it counts one. A document that says worse and counts none
    still has the scenario it marks, and never "changed none" beside the word WORSE."""
    held = quiet()
    lay(held, "resolved", "refund", 10, 0, "worse", pairs=10, of=(10, 10))
    rows = [pair("refund", 7, "resolved", "unresolved")]
    said, asked = last_step(say(held, "worse"), rows)
    assert "made 1 of the 4 requests worse." in said and "refund resolved 10 of 10 before the edit, 0 of 10 after" in said
    assert any("refund-7-after" in one for one in asked)
    said, _ = last_step(say(copy.deepcopy(held), "no significant change"), rows)
    assert "changed none of the 4 requests" in said


def test_the_demo_says_the_outcome_that_got_worse_and_quotes_a_conversation_that_ended_in_it() -> None:
    held, _ = docs.planted("0.7.5", "worse_elsewhere")
    rows = [pair("on_time_complaint", 1, "resolved", "unresolved"), pair("on_time_complaint", 2, "resolved", None),
            pair("on_time_complaint", 3, "resolved", "forbidden_action")]
    said, asked = last_step(held, rows)
    assert "made 1 of the 4 requests worse." in said
    assert "on_time_complaint forbidden_action 0 of 31 before the edit, 12 of 31 after" in said
    assert any("on_time_complaint-3-after" in one for one in asked) and not any("on_time_complaint-1-" in one for one in asked)


def test_the_demo_gives_the_counts_of_the_pairs() -> None:
    held, _ = docs.planted("0.7.5", "errors_contradict")
    said, _ = last_step(held, [])
    assert "made 1 of the 4 requests better." in said and "refund resolved 69 of 142 before the edit, 83 of 142 after" in said


# --- a run that was too small, on a pull request ----------------------------------------------------

LARGER = "A larger baseline is the next step: more conversations for each scenario."


def test_a_pull_request_points_at_the_errors_that_made_a_run_too_small() -> None:
    """One conversation of 728 ended in an error. A larger run would lose its own: the next step is
    the one the chat gives, the conversations of the scenario that lost it."""
    held = quiet()
    lay(held, "resolved", "refund", 109, 109, pairs=181, of=(182, 181))
    coverage(held, "refund", rows_a=182, rows_b=182, no_outcome_b=1)
    say(held, "too small to tell")
    assert t.lab().verdict(held).next == "/where refund"
    said = summary(held)
    assert "next  poisson, then `/where refund`" in said.splitlines() and LARGER not in said


def test_a_pull_request_points_at_a_larger_baseline_where_no_conversation_was_lost() -> None:
    held = say(quiet(), "too small to tell")
    assert t.lab().verdict(held).next == "/plan baseline"
    said = summary(held)
    assert LARGER in said.splitlines() and "/where" not in said
