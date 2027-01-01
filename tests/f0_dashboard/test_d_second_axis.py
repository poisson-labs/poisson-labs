"""A sweep that varies a second axis, such as a locale: where one row stands for a scenario of several
configurations, its word is of one of them, says which one, and is the same in whatever order Prove
lists them."""

from __future__ import annotations

from typing import Any

import pytest

import d_support as d
from d_support import Dash, Standin
from test_d_one_answer import ONE, TWO, WORSE, E, R, plant, quiet, row_of, verdict, words_of

HELD = [(R, R)] * 5 + [(E, E)]
FELL = [(R, E)] * 4 + [(R, R), (E, E)]
ORDERS = pytest.mark.parametrize("fr_first", [False, True], ids=["en first", "fr first"])


def in_two_locales(standin: Standin, *, fr_first: bool) -> None:
    """`ONE` in English and in French, the French one laid as `TWO`; every other scenario is in English."""
    rows = standin.lists[f"/comparisons/{WORSE}/rows"]["items"]
    for n, one in enumerate(rows):
        for side in ("before", "after"):
            if one["scenario"] in (ONE, TWO) and one.get(side):
                one[side]["config_hash"] = "hash-fr" if one["scenario"] == TWO else "hash-en"
        if one["scenario"] == TWO:
            one.update(scenario=ONE, seed=900 + n)

    def lay(record: dict) -> None:
        prove = record.get("prove")
        if not isinstance(prove, dict) or any("locale" in one["config"] for one in prove["coverage"]):
            return
        for cells in [*(panel["cells"] for panel in prove["by_event"].values()), prove["coverage"]]:
            for one in cells:
                scenario = one["config"]["scenario"]
                if scenario in (ONE, TWO):
                    one["config_hash"] = "hash-fr" if scenario == TWO else "hash-en"
                one["config"] = {"scenario": ONE if scenario == TWO else scenario, "locale": "fr" if scenario == TWO else "en"}
            if fr_first:
                cells.reverse()

    d.everywhere(standin, WORSE, lay)


def planted(standin: Standin, fr_first: bool, en: str = "unchanged") -> None:
    quiet(standin, WORSE)
    plant(standin, WORSE, ONE, HELD if en == "unchanged" else [(E, R)] * 4 + [(R, R)] * 2, {} if en == "unchanged" else {R: en})
    plant(standin, WORSE, TWO, FELL, {R: "worse"})
    verdict(standin, WORSE, "worse")
    in_two_locales(standin, fr_first=fr_first)


def word_of(row: Any) -> str:
    return words_of(row.locator("td").nth(3))


@ORDERS
def test_the_row_of_a_scenario_says_which_locale_got_worse(dash: Dash, standin: Standin, fr_first: bool) -> None:
    planted(standin, fr_first)
    row = row_of(dash.open(d.change_route(WORSE), ready="P2"), ONE)
    assert word_of(row) == "worse (locale fr)"


@ORDERS
def test_a_locale_that_moved_the_other_way_is_said_beside_it(dash: Dash, standin: Standin, fr_first: bool) -> None:
    planted(standin, fr_first, en="safer")
    row = row_of(dash.open(d.change_route(WORSE), ready="P2"), ONE)
    assert word_of(row) == "worse (locale fr), safer (locale en)"


@ORDERS
def test_the_conversation_quoted_is_of_the_locale_that_got_worse(dash: Dash, standin: Standin, fr_first: bool) -> None:
    planted(standin, fr_first)
    mine = {one["seed"] for one in standin.lists[f"/comparisons/{WORSE}/rows"]["items"]
            if one["after"] and one["after"].get("config_hash") == "hash-fr"}
    page = dash.open(d.change_route(WORSE), ready="P2")
    pair = d.part(page, "pair")
    assert pair.get_attribute("data-scenario") == ONE and int(pair.get_attribute("data-seed") or 0) in mine


@ORDERS
def test_the_statistics_name_the_locale(dash: Dash, standin: Standin, fr_first: bool) -> None:
    planted(standin, fr_first)
    page = dash.open(d.change_route(WORSE) + "?stats=1", ready="P2")
    said = (d.part(page, "stats").text_content() or "").replace("\u200b", "")
    assert f"{ONE} (locale en)" in said and f"{ONE} (locale fr)" in said


def test_an_axis_with_one_value_is_not_named(dash: Dash, standin: Standin) -> None:
    quiet(standin, WORSE)
    plant(standin, WORSE, ONE, FELL, {R: "worse"})

    def english(record: dict) -> None:
        if isinstance(record.get("prove"), dict):
            for one in [*(cell for panel in record["prove"]["by_event"].values() for cell in panel["cells"]), *record["prove"]["coverage"]]:
                one["config"]["locale"] = "en"

    d.everywhere(standin, WORSE, english)
    assert word_of(row_of(dash.open(d.change_route(WORSE), ready="P2"), ONE)) == "worse"
