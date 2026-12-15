"""What a result's page says when Trace was not asked, or was asked and gave no answer.

The lab asks Trace about a side of a change only when a conversation of it ended in one of the
setup's failures, and asks it to compare the two sides only at a hazard ratio a person gives. The
page says which of these happened, and why, where the funnel is or would be. It never puts an
answer that was not asked for down to the installed Trace.
"""

from __future__ import annotations

from typing import Any

import pytest

import d_support as d
from d_support import ROUTES, SWAP, Dash, Standin
from test_d_trace import NO_STEP_COUNTS, P2_OPEN, WHERE, alter_trace

ADDRESSES = pytest.mark.parametrize("address", [ROUTES["P7"], P2_OPEN], ids=["on-a-scenario", "in-a-changes-opened-row"])
COMPARE_NOT_ASKED = "Trace was not asked whether the two sides end at different steps; that needs the hazard ratio worth catching."
COMPARE_REFUSED = "Trace could not compare where this scenario's conversations end on the two sides."
CHANGE_NOT_ASKED = ("No conversation of this scenario in this change ended in a failure (wrong_refund, escalated or app_error), "
                    "so Trace was not asked where they end.")
CHANGE_REFUSED = "Trace was asked where this scenario's conversations in this change end, and gave no answer for them."
CHANGE_NOT_RUN = "This change ran no conversation of this scenario, so Trace was not asked where they end."
BASELINE_NOT_ASKED = ("No conversation of this scenario in the baseline ended in a failure (wrong_refund, escalated or app_error), "
                      "so Trace was not asked where they end.")
BASELINE_REFUSED = "Trace was asked where this scenario's conversations in the baseline end, and gave no answer for them."


def no_document(standin: Standin, side: str) -> None:
    """The side's answer as the server gives it when Trace was not asked, or refused."""
    def change(body: dict, seen: Any) -> None:
        body[side]["where"] = None

    standin.alter("GET", WHERE, change)


def outcomes(standin: Standin, side: str, word: str | None) -> None:
    """Every conversation of the scenario on that side ended `word`, or did not run."""
    def change(body: dict, seen: Any) -> None:
        for pair in body.get("items") or []:
            if pair["scenario"] != d.SCENARIO or pair[side] is None:
                continue
            if word is None:
                pair[side] = None
            else:
                pair[side]["outcome"] = word

    standin.alter("GET", rf"/comparisons/{SWAP}/rows", change)


def sheet_of(dash: Dash, address: str) -> Any:
    return d.part(dash.open(address), "funnel-sheet")


@ADDRESSES
def test_under_a_funnel_the_page_says_trace_was_not_asked_to_compare(dash: Dash, standin: Standin, address: str) -> None:
    sheet = sheet_of(dash, address)
    assert sheet.get_attribute("data-state") == "drawn"
    assert d.text_of(d.part(dash.page, "trace-compare", sheet)) == COMPARE_NOT_ASKED
    assert d.part(dash.page, "trace-baseline", sheet).count() == 0, "the baseline's side was read, and nothing is missing of it"


@ADDRESSES
def test_a_comparison_trace_refused_is_said_as_refused(dash: Dash, standin: Standin, address: str) -> None:
    standin.alter("GET", WHERE, lambda body, seen: body.update(compare=None, compare_not_read={"reason": "trace_refused", "found": None}))
    sheet = sheet_of(dash, address)
    assert d.text_of(d.part(dash.page, "trace-compare", sheet)) == COMPARE_REFUSED


@ADDRESSES
def test_with_no_failure_in_the_change_trace_was_not_asked_and_is_not_blamed(dash: Dash, standin: Standin, address: str) -> None:
    no_document(standin, "after")
    outcomes(standin, "after", "gave_up")
    sheet = sheet_of(dash, address)
    assert sheet.get_attribute("data-state") == "not-asked"
    assert CHANGE_NOT_ASKED in d.text_of(sheet) and NO_STEP_COUNTS not in d.text_of(sheet)
    assert d.part(dash.page, "funnel").count() == 0


@ADDRESSES
def test_with_failures_and_no_document_trace_refused_and_the_page_says_so(dash: Dash, standin: Standin, address: str) -> None:
    no_document(standin, "after")
    sheet = sheet_of(dash, address)
    assert sheet.get_attribute("data-state") == "trace-refused"
    assert CHANGE_REFUSED in d.text_of(sheet) and NO_STEP_COUNTS not in d.text_of(sheet)
    assert d.part(dash.page, "funnel").count() == 0


@ADDRESSES
def test_a_scenario_the_change_did_not_run_says_so(dash: Dash, standin: Standin, address: str) -> None:
    def change(body: dict, seen: Any) -> None:
        body["after"].update(where=None, steps=None)

    standin.alter("GET", WHERE, change)
    outcomes(standin, "after", None)
    sheet = sheet_of(dash, address)
    assert sheet.get_attribute("data-state") == "not-asked"
    assert CHANGE_NOT_RUN in d.text_of(sheet) and NO_STEP_COUNTS not in d.text_of(sheet)


@ADDRESSES
@pytest.mark.parametrize("word,said", [("resolved", BASELINE_NOT_ASKED), (None, BASELINE_REFUSED)], ids=["no-failure", "refused"])
def test_the_baselines_side_missing_under_a_drawn_funnel_is_explained(dash: Dash, standin: Standin, address: str, word: str | None,
                                                                       said: str) -> None:
    no_document(standin, "before")
    if word is not None:
        outcomes(standin, "before", word)
    sheet = sheet_of(dash, address)
    assert sheet.get_attribute("data-state") == "drawn"
    line = d.part(dash.page, "trace-baseline", sheet)
    assert d.text_of(line) == said
    # it stands above the funnel, whose every row says that the baseline is not given
    assert d.box(line)["y"] < d.box(d.part(dash.page, "funnel", sheet))["y"]


def test_a_scenario_where_all_resolved_says_trace_was_not_asked(dash: Dash, standin: Standin) -> None:
    outcomes(standin, "after", "resolved")
    sheet = sheet_of(dash, ROUTES["P7"])
    assert sheet.get_attribute("data-state") == "none-failing"
    assert "Trace was not asked" in d.text_of(sheet)


def test_a_trace_that_prints_no_step_counts_is_still_named_as_the_reason(dash: Dash, standin: Standin) -> None:
    alter_trace(standin, lambda doc: doc.pop("steps", None))
    sheet = sheet_of(dash, ROUTES["P7"])
    assert sheet.get_attribute("data-state") == "no-step-counts" and NO_STEP_COUNTS in d.text_of(sheet)
