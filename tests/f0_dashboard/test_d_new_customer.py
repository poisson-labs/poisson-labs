"""A scenario the baseline never ran, on the pages: the plan that leaves it out says so, and why,
and how to have it compared too; the change's page and the list of changes name it beside the
verdict, and never as one a person chose to leave out.
"""

from __future__ import annotations

from typing import Any

import pytest

import d_support as d
from d_support import SWAP, Dash, S, Standin

NEW, OTHER = "sc-costly", "sc-flaky-2"
RAN = ["refund-simple", "refund-partial", "order-status", "address-change"]
WAY_IN = ("To compare it too: commit poisson.toml, set your change aside, run a new baseline, bring your change back, then run the "
          "simulation again.")
NOT_COMPARED = f"{NEW} was not compared: the baseline never ran it."


def planned(standin: Standin, *left: tuple[str, str], **fields: Any) -> dict:
    return d.planned(standin, scenarios=None, from_node=None, covers=list(RAN), not_seen=fields.pop("not_seen", None),
                     leaves_out=[{"scenario": name, "outcome": outcome} for name, outcome in left], **fields)


def measured(standin: Standin, *new: str, not_run: tuple[str, ...] = (), **fields: Any) -> None:
    held = d.comparison(standin, SWAP)
    held["tested"].update(not_run=[*new, *not_run], not_in_baseline=list(new))
    held.update(fields)
    left = [*((name, "not_in_baseline") for name in new), *((name, "not_seen") for name in not_run)]
    standin.put_plan({**planned(standin, *left), "name": SWAP, "job": SWAP})


def test_the_plan_says_why_the_new_one_is_left_out_and_how_to_have_it_compared(dash: Dash, standin: Standin) -> None:
    plan = planned(standin, (NEW, "not_in_baseline"))
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    said = d.text_of(d.part(page, "leaves-out"))
    assert said.startswith(f"The baseline never ran it, so it is not compared. {WAY_IN}") and NEW in said, said
    assert "left out" not in said and "as asked" not in said
    # Every scenario at once needs a new baseline first, so it is no step from this plan.
    assert page.locator('a[href*="all=1"]').count() == 0


def test_the_smaller_plan_says_each_ones_own_reason(dash: Dash, standin: Standin) -> None:
    seen = {"scenarios": ["sc-slow"], "conversations": 30, "first_day": "2026-12-10", "last_day": "2026-12-25"}
    plan = planned(standin, (NEW, "not_in_baseline"), ("sc-slow", "not_seen"), not_seen=seen)
    said = d.text_of(d.part(dash.open(d.run_route(plan["name"]), ready="P4"), "leaves-out"))
    assert "The baseline never ran it, so it is not compared." in said
    assert "1 scenario is left out, as asked. It was not seen to reach this change, in 30 conversations recorded" in said, said


def test_the_page_of_a_change_names_it_with_why(dash: Dash, standin: Standin) -> None:
    measured(standin, NEW)
    page = dash.open(d.change_route(SWAP), ready="P2")
    ran = d.text_of(d.part(page, "what-ran"))
    assert ran.count(NOT_COMPARED) == 1 and "was not run" not in ran and "as asked" not in ran, ran
    # Under the title and its verdict, above the edit, which can be longer than a screen.
    line = d.part(page, "not-compared").first
    assert d.text_of(line) == NOT_COMPARED and d.box(line)["y"] < d.box(d.part(page, "edit"))["y"]


def test_beside_one_left_out_for_its_reach_each_has_its_own_line(dash: Dash, standin: Standin) -> None:
    measured(standin, NEW, OTHER, not_run=("sc-slow",))
    ran = d.text_of(d.part(dash.open(d.change_route(SWAP), ready="P2"), "what-ran"))
    assert "sc-slow was not run" in ran and f"{NEW} and {OTHER} were not compared: the baseline never ran them." in ran, ran


def test_a_change_stopped_by_the_cap_names_it_and_does_not_plan_it_with_the_rest(dash: Dash, standin: Standin) -> None:
    measured(standin, NEW, not_run=("sc-slow",), stopped="cap", verdict=None, sentence=None)
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert d.text_of(d.part(page, "not-compared").first) == NOT_COMPARED
    before = standin.mark()
    page.get_by_role("button", name="Plan the rest").first.click()
    page.wait_for_function("() => !location.pathname.includes('/changes/')")
    standin.settle()
    (sent,) = standin.calls("O20", since=before)
    assert sent.body["scenarios"] == ["sc-slow"], sent.body


@pytest.mark.parametrize("word", ["no significant change", "worse"])
def test_in_the_list_of_changes_the_verdict_stands_with_it(dash: Dash, standin: Standin, word: str) -> None:
    measured(standin, NEW)
    d.everywhere(standin, SWAP, lambda one: one.update(verdict=word))
    page = dash.open(f"/{S}", ready="P1")
    row = page.locator(f'[data-row="{SWAP}"]')
    assert word in d.text_of(row) and d.text_of(d.part(page, "not-compared", row)) == NOT_COMPARED, d.text_of(row)
    assert d.part(page, "not-compared").count() == 1


def test_asking_for_every_scenario_from_a_smaller_plan_says_every_one(dash: Dash, standin: Standin) -> None:
    seen = {"scenarios": ["sc-slow"], "conversations": 30, "first_day": "2026-12-10", "last_day": "2026-12-25"}
    plan = planned(standin, ("sc-slow", "not_seen"), not_seen=seen)
    page = dash.open(d.run_route(plan["name"]) + "?all=1", ready="P4")
    before = standin.mark()
    d.part(page, "run-all").get_by_role("button").first.click()
    page.wait_for_function(f"() => !location.pathname.endsWith('/{plan['name']}')")
    standin.settle()
    (sent,) = standin.calls("O20", since=before)
    assert sent.body["all"] is True and sent.body.get("scenarios") is None, sent.body
