"""Why Prove's check fails, where it is for more than a change.

From 0.7.5 Prove's `check/1` holds `failed_for`: `change`, where a change counted the way the rule
names; `no_outcome`, where a scenario gave no result; `no_pairs`, where a scenario had nothing to
compare; and from 0.7.7 `no_answers`, where no conversation of a side ended in an outcome its run
declares, and from 0.8.0 also where none of those it could compare with the other side did. Every document read here is one Prove printed, but for one word put in by hand.
"""

from __future__ import annotations

import copy
import re
from typing import Any

import pytest

import f5_fixed_text as t
import prove_documents as docs

ALL = ("0.7.5", "0.7.6", "0.7.7")
NO_ANSWERS = ("Prove's check fails because no conversation {side} ended in an outcome poisson.toml declares. "
              "{run} holds how each one ended.")
OF_ONE = ("Prove's check fails because no conversation of {names} {side} ended in an outcome poisson.toml declares. "
          "{run} holds how each one ended.")


def read(version: str, case: str, listed: bool = False, **more: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    comparison, check = docs.planted(version, case, **more)
    return comparison, {**check, "fail_on": ["worse"] if listed else check["fail_on"]}


def checked(comparison: dict[str, Any], check: dict[str, Any], **how: Any) -> list[str]:
    answer = t.lab().verdict(comparison, check=check, **how)
    return [line.text for line in answer.lines if line.about == "check"]


def state(comparison: dict[str, Any], check: dict[str, Any]) -> str:
    return t.lab()._status.check_state(comparison, check)


def line(comparison: dict[str, Any], check: dict[str, Any]) -> str:
    said = t.lab().status_line(comparison, check)
    assert said is not None and len(said) <= 140 and "\n" not in said, said
    return said


# --- one question ---------------------------------------------------------------------------------


@pytest.mark.parametrize("version", ALL)
def test_worse_is_red_and_no_significant_change_is_green(version: str) -> None:
    spread, one = read(version, "success_falls_failures_split"), read(version, "one_failure_not_counted")
    assert state(*spread) == "failure" and line(*spread) == "worse: 1 of 4 scenarios (refund 140 → 119 of 200)"
    assert state(*one) == "success" and line(*one).startswith("no significant change: 4 scenarios; ")


# --- a scenario that gave no result ---------------------------------------------------------------


@pytest.mark.parametrize("listed", [True, False], ids=["a fail_on listed", "none listed"])
@pytest.mark.parametrize("version", ALL)
def test_the_check_line_names_the_scenarios_that_gave_no_result_and_not_the_rule(version: str, listed: bool) -> None:
    [said] = checked(*read(version, "three_lost", listed))
    assert said == "Prove's check fails because cancel, seat_change and baggage gave no result."
    assert "fail_on" not in said


@pytest.mark.parametrize("version", ALL)
def test_a_run_too_small_to_tell_is_red_where_a_scenario_gave_no_result(version: str) -> None:
    comparison, check = read(version, "lost_and_too_small")
    assert comparison["verdict"] == "too small to tell"
    assert state(comparison, check) == "failure"
    assert line(comparison, check).startswith("too small to tell: 3 of 4 scenarios; 1 gave no result")
    assert checked(comparison, check) == ["Prove's check fails because baggage gave no result."]


def test_where_a_scenario_got_worse_and_another_gave_no_result_both_are_said() -> None:
    comparison, check = read("0.7.7", "worse_and_lost", True)
    assert checked(comparison, check) == [t.CHECK_FAILS + " It also fails because baggage gave no result."]
    assert checked(*read("0.7.7", "worse_and_lost")) == ["Prove's check fails because baggage gave no result."]
    assert state(comparison, check) == "failure"


def test_with_references_no_scenario_is_named() -> None:
    [said] = checked(*read("0.7.7", "three_lost"), names=False)
    assert re.fullmatch(r"Prove's check fails because scenario \d, scenario \d and scenario \d gave no result\.", said), said
    assert not any(name in said for name in ("cancel", "seat_change", "baggage"))


# --- a side with no answers -----------------------------------------------------------------------


def test_a_side_with_no_answers_is_not_said_to_fail_the_rule() -> None:
    """Every call after the change was refused, so every scenario reads as worse."""
    comparison, check = read("0.7.7", "no_answers", True)
    assert checked(comparison, check) == [NO_ANSWERS.format(side="after the edit", run="Run desk-arm-3")]
    assert state(comparison, check) == "failure"
    assert line(comparison, check) == "trade: no conversation after the change ended in an outcome poisson.toml declares; 4 scenarios"


def test_the_side_before_is_said_where_it_is_that_side() -> None:
    comparison, check = read("0.7.7", "no_answers_before", True)
    assert checked(comparison, check) == [NO_ANSWERS.format(side="before the edit", run="Run desk-base-1")]
    assert line(comparison, check) == "trade: no conversation before the change ended in an outcome poisson.toml declares; 4 scenarios"


def test_one_scenario_with_no_answers_is_named() -> None:
    comparison, check = read("0.7.7", "no_answers_in_one", True)
    assert checked(comparison, check) == [OF_ONE.format(names="refund", side="after the edit", run="Run desk-arm-3")]
    assert line(comparison, check) == "trade: 1 worse and 1 safer on unresolved of 4 scenarios; 1 had no declared outcome"
    [said] = checked(comparison, check, names=False)
    assert "refund" not in said and "desk-arm-3" not in said and said.endswith("That run holds how each one ended.")


def test_a_run_too_small_to_tell_is_red_where_a_side_has_no_answers() -> None:
    comparison, check = read("0.7.7", "no_answers_and_too_small")
    assert comparison["verdict"] == "too small to tell" and state(comparison, check) == "failure"
    assert line(comparison, check).startswith("too small to tell: 4 scenarios; 1 had no declared outcome")


def test_a_side_whose_answers_are_in_no_pair_is_not_said_to_have_none() -> None:
    """A few conversations of refund did end in resolved on each side. Each of them gave no outcome on
    the other side, so Prove compared only the rest, and none of those ended in a declared outcome."""
    comparison, check = read("0.8.0", "no_answers_in_pairs", True)
    cells = comparison["prove"]["by_event"]["resolved"]["cells"]
    [refund] = [one for one in cells if one["config"] == {"scenario": "refund"}]
    assert refund["events_a"] > 0 and refund["events_b"] > 0
    of = "no conversation of refund {side} that could be compared ended in an outcome poisson.toml declares"
    assert checked(comparison, check) == [
        f"Prove's check fails because {of.format(side='before the edit')} and because {of.format(side='after the edit')}. "
        "Run desk-base-1 holds how each one ended. Run desk-arm-3 holds how each one ended."]
    assert line(comparison, check).startswith("no significant change: 3 scenarios; 1 had no declared outcome to compare; ")
    assert state(comparison, check) == "failure"


def test_no_side_is_said_to_have_no_answers_where_no_scenario_has_one_in_a_pair() -> None:
    comparison, check = read("0.8.0", "no_answers_in_any_pair", True)
    [said] = checked(comparison, check)
    assert said.startswith("Prove's check fails because no conversation before the edit that could be compared ended in an outcome "
                           "poisson.toml declares and because no conversation after the edit that could be compared ended in ")
    assert line(comparison, check).startswith("no significant change: 3 scenarios; 3 had no declared outcome to compare; ")


@pytest.mark.parametrize("version", ["0.7.5", "0.7.6"])
def test_a_prove_that_does_not_say_it_reads_as_its_word_does(version: str) -> None:
    comparison, check = read(version, "no_answers", True)
    assert checked(comparison, check) == [t.CHECK_FAILS]
    assert line(comparison, check) == t.lab().status_line(comparison) == "trade: 4 worse and 4 safer on unresolved of 4 scenarios"


# --- scenarios that were not run ------------------------------------------------------------------


def test_scenarios_left_out_of_the_run_make_no_check_fail() -> None:
    comparison, check = read("0.7.7", "not_run", True)
    comparison["tested"]["not_run"] = ["cancel", "seat_change"]
    assert check["check"]["passed"] is False and check["check"]["failed_for"] == ["no_outcome"]
    assert state(comparison, check) == "success"
    assert line(comparison, check).startswith("no significant change: 2 scenarios; ") and line(comparison, check).endswith("; 2 not run")
    assert checked(comparison, check) == ["Prove's check against this repo's fail_on does not fail on the scenarios that were run."]
    assert checked(*read("0.7.7", "not_run")) == []
    assert state({**comparison, "verdict": "too small to tell"}, check) == "pending"


def test_a_scenario_that_was_run_and_gave_no_result_still_fails_beside_one_left_out() -> None:
    comparison, check = read("0.7.7", "not_run", True)
    check = copy.deepcopy(check)
    lost = next(one for one in check["check"]["coverage"] if one["config"]["scenario"] == "cancel")
    lost.update(rows_b=31, no_outcome_b=31, cause="no_outcome_b")
    assert state(comparison, check) == "failure"
    assert checked(comparison, check) == ["Prove's check fails because cancel gave no result."]


# --- the other reasons ----------------------------------------------------------------------------


def test_a_scenario_with_nothing_to_compare_is_named_and_too_small_stays_pending() -> None:
    comparison, check = read("0.7.7", "no_pairs")
    assert checked(comparison, check) == ["Prove's check fails because refund had nothing to compare."]
    assert state(comparison, check) == "pending"


def test_a_reason_this_version_does_not_know_is_said_as_prove_words_it() -> None:
    comparison, check = read("0.7.7", "one_failure_not_counted")
    check = copy.deepcopy(check)
    check["check"].update(passed=False, failed_for=["no_budget"])
    assert checked(comparison, check) == ["Prove's check fails for a reason this version of the lab does not know: no_budget."]
    assert state(comparison, check) == "failure"
    assert line(comparison, check).endswith("; Prove's check fails: no_budget")


@pytest.mark.parametrize("passed", [True, False])
def test_a_check_that_gives_no_reason_reads_as_before(passed: bool) -> None:
    comparison, check = read("0.7.7", "three_lost")
    check = copy.deepcopy(check)
    del check["check"]["failed_for"]
    check["check"]["passed"] = passed
    assert checked(comparison, check) == []
    assert checked(comparison, {**check, "fail_on": ["worse"]}) == [t.CHECK_HOLDS if passed else t.CHECK_FAILS]
    assert line(comparison, check) == t.lab().status_line(comparison)
    assert state(comparison, check) == ("success" if passed else "failure")
    assert state({**comparison, "verdict": "too small to tell"}, check) == "pending"


@pytest.mark.parametrize("case", ["three_lost", "lost_and_too_small", "no_answers", "no_answers_in_one", "no_answers_before",
                                  "no_answers_and_too_small", "no_pairs", "worse_and_lost", "not_run", "no_answers_in_pairs",
                                  "no_answers_in_any_pair"])
@pytest.mark.parametrize("names", [True, False])
def test_no_line_holds_a_word_the_lab_does_not_say(case: str, names: bool) -> None:
    comparison, check = read("0.8.0" if case.startswith("no_answers_in_") and case != "no_answers_in_one" else "0.7.7", case, True)
    for said in [*checked(comparison, check, names=names), line(comparison, check)]:
        assert not re.search(r"\b(episodes?|nodes?|the graph|passed|failed|ship|block|safe|unsafe|pass|should|must|recommend|"
                             r"revert|merge|deploy|chance|random|luck|noise|fluke)\b", said), said


# --- a side in which the agent always stopped with an error ---------------------------------------


def all_stopped(*runs: str, listed: bool = True) -> tuple[dict[str, Any], dict[str, Any]]:
    """The document of a side with no answers, as the lab's own runs give it: a call the provider
    refused stops the agent, and the conversation ends in `app_error`, which is a failure."""
    comparison, check = read("0.7.7", "no_answers", listed)
    comparison, check = copy.deepcopy(comparison), copy.deepcopy(check)
    check["check"]["failed_for"] = ["change"]
    del check["check"]["no_answers"]
    for cell in comparison["prove"]["by_event"]["app_error"]["cells"]:
        for run in runs:
            cell[f"events_{run}"] = cell[f"n_{run}"]
    return comparison, check


@pytest.mark.parametrize("listed", [True, False])
def test_a_side_that_always_stopped_with_an_error_is_not_said_to_fail_the_rule(listed: bool) -> None:
    comparison, check = all_stopped("b", listed=listed)
    assert checked(comparison, check) == ["Prove's check fails because every conversation after the edit ended in app_error, which is the agent "
                                          "stopping with an error. Run desk-arm-3 holds how each one ended."]
    assert line(comparison, check) == "trade: every conversation after the change ended in app_error; 4 scenarios"
    assert state(comparison, check) == "failure"
    [said] = checked(comparison, check, names=False)
    assert "app_error" not in said and "desk-arm-3" not in said


def test_one_conversation_that_answered_is_enough_to_read_the_change() -> None:
    comparison, check = all_stopped("b")
    comparison["prove"]["by_event"]["app_error"]["cells"][0]["events_b"] -= 1
    assert checked(comparison, check) == [t.CHECK_FAILS]
    assert line(comparison, check) == t.lab().status_line(comparison)


@pytest.mark.parametrize("listed", [True, False])
def test_a_run_too_small_for_the_check_to_fail_says_that_every_conversation_stopped(listed: bool) -> None:
    """Four conversations a scenario, and every one after the change ended in `app_error`. Prove's
    check passes, so the colour stays as Prove's word gives it; the lines say what happened."""
    comparison, check = read("0.7.7", "all_stopped_and_too_small", listed)
    assert comparison["verdict"] == "too small to tell" and check["check"]["passed"] is True
    assert state(comparison, check) == "pending"
    assert line(comparison, check) == "too small to tell: every conversation after the change ended in app_error; 4 scenarios"
    said = ("Every conversation after the edit ended in app_error, which is the agent stopping with an error. "
            "Run desk-arm-3 holds how each one ended.")
    assert checked(comparison, check) == [f"{said} {t.CHECK_HOLDS}" if listed else said]
    [coded] = checked(comparison, check, names=False)
    assert "app_error" not in coded and "desk-arm-3" not in coded


def test_a_small_run_with_one_conversation_that_answered_reads_as_it_did() -> None:
    comparison, check = read("0.7.7", "all_stopped_and_too_small")
    comparison["prove"]["by_event"]["app_error"]["cells"][0]["events_b"] -= 1
    assert checked(comparison, check) == [] and line(comparison, check) == t.lab().status_line(comparison)


# --- a side that always stopped, beside a scenario left out of the run ----------------------------

STOPPED = ("Every conversation after the edit ended in app_error, which is the agent stopping with an error. "
           "Run desk-arm-3 holds how each one ended.")


def one_left_out(listed: bool = True) -> tuple[dict[str, Any], dict[str, Any]]:
    """Two conversations of `refund` in each of two locales, all four ended in `app_error`; the baseline ran `cancel` too."""
    comparison, check = read("0.7.7", "all_stopped_beside_one_left_out", listed)
    comparison, check = copy.deepcopy(comparison), copy.deepcopy(check)
    comparison["tested"]["not_run"] = ["cancel"]
    return comparison, check


@pytest.mark.parametrize("listed", [True, False], ids=["a fail_on listed", "none listed"])
def test_a_scenario_left_out_does_not_hide_that_every_conversation_stopped(listed: bool) -> None:
    comparison, check = one_left_out(listed)
    assert check["check"]["passed"] is False and check["check"]["failed_for"] == ["no_outcome"]
    assert state(comparison, check) == "pending"
    assert line(comparison, check) == "too small to tell: every conversation after the change ended in app_error; 2 scenarios; 1 not run"
    holds = "Prove's check against this repo's fail_on does not fail on the scenarios that were run."
    assert checked(comparison, check) == [f"{STOPPED} {holds}" if listed else STOPPED]
    assert [one.text for one in t.lab().verdict(comparison, check=check).lines if one.about == "not_run"] == ["1 scenario was not run."]


def test_a_coding_agent_is_told_it_too_with_no_name_in_it() -> None:
    comparison, check = one_left_out()
    answer = t.lab().verdict(comparison, check=check, names=False)
    [said] = checked(comparison, check, names=False)
    assert said.startswith("Every conversation after the edit ended in outcome ") and "That run holds how each one ended." in said
    assert "app_error" not in said and "desk-arm-3" not in said
    assert "1 scenario was not run." in [one.text for one in answer.lines]


def test_one_conversation_that_answered_beside_a_scenario_left_out_reads_as_it_did() -> None:
    comparison, check = one_left_out(False)
    comparison["prove"]["by_event"]["app_error"]["cells"][0]["events_b"] -= 1
    assert checked(comparison, check) == [] and state(comparison, check) == "pending"
    assert "app_error" not in line(comparison, check) and line(comparison, check).endswith("; 1 not run")


def test_the_side_before_is_not_said_where_the_baseline_ran_a_scenario_the_change_did_not() -> None:
    """Prove's panels hold nothing of how the baseline's conversations of `cancel` ended, so what is
    said of every conversation is said of the side after alone."""
    comparison, check = one_left_out(False)
    for cell in comparison["prove"]["by_event"]["app_error"]["cells"]:
        cell["events_a"] = cell["n_a"]
    assert checked(comparison, check) == [STOPPED]
    assert line(comparison, check) == "too small to tell: every conversation after the change ended in app_error; 2 scenarios; 1 not run"
    for cell in comparison["prove"]["by_event"]["app_error"]["cells"]:
        cell["events_b"] = 0
    assert checked(comparison, check) == [] and "app_error" not in line(comparison, check)
