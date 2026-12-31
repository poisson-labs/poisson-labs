"""The outcome an answer reads is the one the setup declares as its success, whatever its name.

Prove's `diff/1` says which outcome that is: the panel whose `kind` is `success`. The lab declares
`app_error` first among the events, so a reader that takes the first event counts crashes in place
of the outcome the system is judged on. Each test runs on three names (`resolved`, `completed` and
a made-up one), on a change that moves the outcome worse, one that moves it better and one that
leaves it, and on the documents of Prove 0.7.1 and of 0.7.2 (`n_unchanged_without_limit`).
"""

from __future__ import annotations

from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t

NAMES = ("resolved", "completed", "order_placed")
WAYS = ("worse", "better", "unchanged")
PROVES = ("0.7.1", "0.7.2")
SCENARIO = "refund_request"
OTHERS = ("seat_change", "lost_bag", "irregular_ops")
AFTER = ' after "tighten the refund prompt"'
NO_SUCCESS = "No success outcome is declared ([outcomes] success: missing), so these counts are of {event}."
NO_SUCCESS_NONE = "No success outcome is declared ([outcomes] success: missing), so there is no outcome to count."
#: The outcome's counts before and after, Prove's word for the cell, and for the comparison.
MOVES = {"worse": ((11, 12), (4, 12), "worse", "worse"), "better": ((4, 12), (11, 12), "safer", "safer"),
         "unchanged": ((9, 12), (9, 12), "unchanged", "no significant change")}


def panel(event: str, word: str, before: tuple[int, int], after: tuple[int, int], *, kind: str | None, mde: float, prove: str) -> dict[str, Any]:
    made = d.panel(event, [d.cell(SCENARIO, word, before=before, after=after, q=0.0004, mde=mde),
                           *(d.cell(name, mde=mde) for name in OTHERS)], kind=kind)
    if prove == "0.7.2":
        made["n_unchanged_without_limit"] = 0
    return made


def document(success: str, way: str, prove: str = "0.7.1", *, verdict: str | None = None, timeout: str = "unchanged") -> dict[str, Any]:
    """Prove's document as the lab's runs give it: `app_error` first, then the other failure,
    then the declared success. Each outcome has a limit of its own, so the one read is seen."""
    before, after, word, whole = MOVES[way]
    late = {"unchanged": ((2, 12), (2, 12)), "worse": ((1, 12), (8, 12)), "safer": ((8, 12), (1, 12))}[timeout]
    return d.diff(verdict or whole,
                  panel("app_error", "unchanged", (0, 12), (0, 12), kind="failure", mde=0.0512, prove=prove),
                  panel("timeout", timeout, *late, kind="failure", mde=0.1023, prove=prove),
                  panel(success, word, before, after, kind="success", mde=0.2501, prove=prove))


def undeclared(*events: tuple[str, str], verdict: str = "worse") -> dict[str, Any]:
    """A document whose outcomes are all failures: no success was declared."""
    moves = {"worse": ((1, 12), (8, 12)), "unchanged": ((2, 12), (2, 12))}
    return d.diff(verdict, *(panel(name, word, *moves[word], kind="failure", mde=0.2501, prove="0.7.1") for name, word in events))


def said(answer: Any) -> list[str]:
    return t.said(answer)


each_name = pytest.mark.parametrize("success", NAMES)
each_way = pytest.mark.parametrize("way", WAYS)
each_prove = pytest.mark.parametrize("prove", PROVES)


@each_prove
@each_way
@each_name
def test_the_event_is_the_declared_success(success: str, way: str, prove: str) -> None:
    held = document(success, way, prove)
    event, figures = t.lab().event_of(held)
    assert event == success and figures == held["by_event"][success]
    assert t.lab().success_of(held) == success


@each_prove
@each_way
@each_name
def test_the_verdict_counts_the_declared_success(success: str, way: str, prove: str) -> None:
    lines = said(t.lab().verdict(d.comparison(document(success, way, prove))))
    assert lines[0] == {"worse": f"1 of 4 scenarios got worse{AFTER}: {SCENARIO}", "better": f"1 of 4 scenarios got safer{AFTER}: {SCENARIO}",
                        "unchanged": f"4 scenarios showed no significant change{AFTER}"}[way]
    moved = {"worse": f"{SCENARIO}: {success} fell from 11 of 12 to 4 of 12. How sure: very sure.",
             "better": f"{SCENARIO}: {success} rose from 4 of 12 to 11 of 12. How sure: very sure."}.get(way)
    assert [line for line in lines if "How sure" in line] == ([] if moved is None else [moved])
    stated = lines if way == "unchanged" else said(t.lab().stats(d.comparison(document(success, way, prove))))
    assert t.LIMIT.format(L="25.1") in stated, "the limit is another outcome's"
    assert not any("No success outcome" in line for line in lines)


@each_prove
@each_name
def test_the_statistics_are_of_the_declared_success(success: str, prove: str) -> None:
    rows = t.lab().stats(d.comparison(document(success, "worse", prove))).rows
    row = next(one for one in rows if one.label == SCENARIO)
    assert row.values[0].startswith("91.7 → 33.3 points"), row


@each_name
def test_where_gives_the_declared_successes_figure_and_its_pair(success: str) -> None:
    doc = d.worse_where()
    worth = {"row": d.row(f"{d.SYSTEM}-arm-3", SCENARIO, 4, 105, "timeout"),
             "pair": d.pair(d.row(f"{d.SYSTEM}-base-1", SCENARIO, 4, 105, success), d.row(f"{d.SYSTEM}-arm-3", SCENARIO, 4, 105, "timeout"))}
    lines = said(t.lab().where(doc, comparison=d.comparison(document(success, "worse")), chosen="worse", worth=worth,
                               scenario=SCENARIO))
    assert f"{SCENARIO}: {success} fell from 11 of 12 to 4 of 12. How sure: very sure." in lines, lines
    assert not any("did not resolve either" in line for line in lines), lines


@each_name
def test_where_never_says_no_scenario_moved_when_another_outcome_did(success: str) -> None:
    doc = d.worse_where()
    quiet = said(t.lab().where(doc, comparison=d.comparison(document(success, "unchanged")), chosen="none_moved"))
    assert quiet[0] == "No scenario moved in change #3, so this is the whole run."
    held = d.comparison(document(success, "unchanged", verdict="worse", timeout="worse"))
    lines = said(t.lab().where(doc, comparison=held, chosen="none_moved"))
    assert lines[0] == f"No scenario moved on {success} in change #3, so this is the whole run."


# --- the lead never says 0 of a thing Prove's word says happened --------------------------------------


@each_prove
@each_name
@pytest.mark.parametrize("names", [True, False])
@pytest.mark.parametrize(("way", "verdict"), [("better", "trade"), ("unchanged", "worse")])
def test_the_lead_never_says_0_got_worse_when_another_outcome_did(success: str, way: str, verdict: str, prove: str, names: bool) -> None:
    """The success rose or held and `timeout` rose too: Prove's word counts both, and the success
    panel's `n_worse` is 0. `0 of 4 scenarios got worse` is false of the change, so it is not said:
    the first line counts what got worse, and names the outcome it got worse on."""
    held = document(success, way, prove, verdict=verdict, timeout="worse")
    answer = t.lab().verdict(d.comparison(held), names=names)
    assert answer.word == verdict
    on, scenario = ("timeout", SCENARIO) if names else (next(r.ref for r in answer.refs if r.name == "timeout"), "scenario 1")
    after = AFTER if names else ""
    assert said(answer)[0] == f"1 of 4 scenarios got worse on {on}{' and 1 got safer' if way == 'better' else ''}{after}: {scenario}", said(answer)
    assert not any("0 of 4" in line for line in said(answer)), said(answer)


@each_name
def test_the_lead_never_says_0_got_safer(success: str) -> None:
    """Worse on the success, safer on `timeout`: a trade. The lead counts both, names the outcome
    that got safer, and says nothing of 0."""
    held = document(success, "worse", verdict="trade", timeout="safer")
    assert said(t.lab().verdict(d.comparison(held)))[0] == f"1 of 4 scenarios got worse and 1 got safer on timeout{AFTER}: {SCENARIO}"
    only = document(success, "unchanged", verdict="safer", timeout="safer")
    lines = said(t.lab().verdict(d.comparison(only)))
    assert lines[0] == f"1 of 4 scenarios got safer on timeout{AFTER}: {SCENARIO}" and not any("0 of 4" in line for line in lines), lines


# --- no declared success --------------------------------------------------------------------------------


def test_with_no_declared_success_the_answer_says_so_and_names_what_it_counts() -> None:
    held = undeclared(("app_error", "unchanged"), ("timeout", "worse"))
    lab = t.lab()
    assert lab.success_of(held) is None and lab.event_of(held)[0] == "timeout", "app_error stood in for the success"
    lines = said(lab.verdict(d.comparison(held)))
    assert lines[:2] == [f"1 of 4 scenarios got worse{AFTER}: {SCENARIO}", NO_SUCCESS.format(event="timeout")]
    written = said(lab.verdict(d.comparison(held), names=False))
    assert NO_SUCCESS.format(event="outcome 1") in written and not any("timeout" in line for line in written)
    assert NO_SUCCESS.format(event="timeout") in said(lab.stats(d.comparison(held)))


def test_app_error_never_stands_in_for_the_success() -> None:
    """It is not the outcome the comparison is about. Where a scenario moved on it, that is said, on
    `app_error` by name; where none did, there is nothing to count."""
    held = undeclared(("app_error", "worse"))
    lab = t.lab()
    assert lab.event_of(held) == (None, {}) and lab.success_of(held) is None
    answer = lab.verdict(d.comparison(held))
    assert said(answer)[:4] == [f"1 of 4 scenarios got worse on app_error{AFTER}: {SCENARIO}", NO_SUCCESS.format(event="app_error"), ROSE,
                                "The other 3 showed no significant change. A run this size can miss a small one."]
    assert answer.next == f"/where {SCENARIO}"
    still = undeclared(("app_error", "unchanged"), verdict="no significant change")
    lines = said(lab.verdict(d.comparison(still)))
    assert lines[0] == NO_SUCCESS_NONE and not any("app_error" in line for line in lines), lines


ROSE = f"{SCENARIO}: app_error rose from 1 of 12 to 8 of 12. app_error is the agent's own code stopping with an error. How sure: very sure."


def test_where_says_what_the_verdict_says_of_the_agents_own_errors() -> None:
    held = d.comparison(undeclared(("app_error", "worse")))
    lines = said(t.lab().where(d.worse_where(), comparison=held, chosen="worse", scenario=SCENARIO))
    assert ROSE in lines and ROSE in said(t.lab().verdict(held)), lines


@pytest.mark.parametrize("names", [True, False])
def test_a_mark_on_app_error_that_does_not_count_is_said_to_not_count(names: bool) -> None:
    held = undeclared(("app_error", "worse"))
    other = held["by_event"]["app_error"]["cells"][1]
    other.update(d.cell(OTHERS[0], "worse", before=(1, 12), after=(4, 12), q=0.2, mde=0.2501), holm=False, holm_one_sided=False)
    lines = said(t.lab().verdict(d.comparison(held), names=names))
    on, name = ("app_error", OTHERS[0]) if names else ("outcome 1", "scenario 2")
    assert f"{on} also rose on {name}, but not clearly enough to count as worse." in lines, lines
    assert "The other 2 showed no significant change. A run this size can miss a small one." in lines, lines


def test_an_outcome_named_resolved_that_is_declared_a_failure_is_not_the_success() -> None:
    held = d.diff("worse", panel("resolved", "unchanged", (2, 12), (2, 12), kind="failure", mde=0.1023, prove="0.7.1"),
                  panel("completed", "worse", (11, 12), (4, 12), kind="success", mde=0.2501, prove="0.7.1"))
    assert t.lab().event_of(held)[0] == "completed"


# --- one conversation's outcome ------------------------------------------------------------------------


@each_name
def test_the_evidence_counts_the_declared_success_as_resolved(success: str) -> None:
    base, arm = f"{d.SYSTEM}-base-1", f"{d.SYSTEM}-arm-3"
    before = [d.row(base, SCENARIO, k, 101 + k, success) for k in range(4)]
    after = [d.row(arm, SCENARIO, k, 101 + k, "timeout" if k < 3 else success, ended_at=None) for k in range(4)]
    held = d.comparison(document(success, "worse"))
    lab = t.lab()
    assert said(lab.evidence(d.pairs(before, after), scenario=SCENARIO, comparison=held)) == [
        "3 of 4 conversations in refund_request did not resolve in change #3.",
        "On the same seeds, 3 of those 3 resolved in the baseline.", "They are listed by seed."]
    assert said(lab.evidence(d.pairs(before, after), scenario=SCENARIO, outcome="resolved", comparison=held))[0] == (
        "1 of 4 conversations in refund_request resolved in change #3.")
    alone = said(lab.evidence({**d.rows(*after), "success": success}, scenario=SCENARIO))
    assert alone[0] == "3 of 4 conversations in refund_request did not resolve in this run."
