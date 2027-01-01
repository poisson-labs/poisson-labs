"""What a coding agent is told of a sweep that varies a second axis, such as a locale: one item for
each whole configuration, with its own counts, its own moves and its own seeds."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f5_documents as d
import f6r_support as s
from f6r_backend import worse_world
from f6r_support import Lab
from test_f5_second_axis import change, fell

ORDERS = pytest.mark.parametrize("fr_first", [False, True], ids=["en first", "fr first"])


def same(a: Any, b: Any) -> bool:
    """One value of an axis: `1` and `"1"` are two."""
    return type(a) is type(b) and bool(a == b)


def rows(held: dict[str, Any], side: str, ends: dict[Any, str], first: Any = "en") -> list[dict[str, Any]]:
    """One conversation of `refund` in each locale, each on its own seed: 7 for the `first`."""
    cells = [one for one in held["prove"]["by_event"]["resolved"]["cells"] if one["config"]["scenario"] == "refund"]
    return [{"id": f"row_{side}_{n}", "scenario": "refund", "seed": 7 if same(one["config"]["locale"], first) else 8,
             "outcome": ends[one["config"]["locale"]], "ended_at": None, "config_hash": one["config_hash"], "replicate": 0} for n, one in enumerate(cells)]


def asked(tmp_path: Path, *changes: dict[str, Any], ends: dict[Any, str], first: Any = "en") -> dict[str, Any]:
    world = worse_world(comparisons=False)
    world.systems[0]["state"] = "measured"
    for one in changes:
        world.add_comparison(d.SYSTEM, one)
    newest = changes[-1]
    world.rows[newest["runs"]["before"]["name"]] = rows(newest, "before", dict.fromkeys(ends, "resolved"), first)
    world.rows[newest["runs"]["after"]["name"]] = rows(newest, "after", ends, first)
    lab = Lab(tmp_path, world)
    try:
        doc = lab.one("verdict", {}).doc
    finally:
        lab.close()
    assert doc["result"] == "answered", doc
    return doc


@ORDERS
def test_each_configuration_has_an_item_with_its_own_moves_and_seeds(tmp_path: Path, fr_first: bool) -> None:
    doc = asked(tmp_path, fell(fr_first), ends={"en": "resolved", "fr": "unresolved"})
    held = {one["config"]["locale"]: one for one in doc["lists"]["scenarios"]["items"] if one["scenario"] == "refund"}
    assert set(held) == {"en", "fr"} and len(doc["lists"]["scenarios"]["items"]) == 4
    assert held["en"]["counted"] == [] and held["en"]["did_not_resolve_on_same_seeds"] == []
    assert held["fr"]["did_not_resolve_on_same_seeds"] == [8]
    assert held["fr"]["counted"] == [{"verdict": "worse", "outcome": "resolved", "before": {"events": 145, "n": 182}, "after": {"events": 60, "n": 182}}]
    assert held["fr"]["ref"] == "scenario 1" and "scenario 1: resolved fell from 145 of 182" in s.answer_text(doc["answer"])


def told_by_type(held: dict[str, Any], *, en: Any, fr: Any) -> dict[str, Any]:
    """The same comparison, with these two values of the axis in place of `en` and `fr`."""
    for cells in [*(panel["cells"] for panel in held["prove"]["by_event"].values()), held["prove"]["coverage"]]:
        for one in cells:
            one["config"]["locale"] = {"en": en, "fr": fr}[one["config"]["locale"]]
    return held


#: Values that print alike and are not the same: the first held, the second fell.
ALIKE = pytest.mark.parametrize(("held", "fell_on"), [("1", 1), (1, "1"), ("true", True), (True, "true")], ids=repr)


def item_of(doc: dict[str, Any], value: Any) -> dict[str, Any]:
    """The one item of `refund` with this value, of this type."""
    [item] = [one for one in doc["lists"]["scenarios"]["items"]
              if one["scenario"] == "refund" and type(one["config"]["locale"]) is type(value) and one["config"]["locale"] == value]
    return item


@ALIKE
@ORDERS
def test_two_values_that_print_alike_each_keep_their_type_their_moves_and_their_reference(tmp_path: Path, fr_first: bool, held: Any, fell_on: Any) -> None:
    newest = told_by_type(fell(fr_first), en=held, fr=fell_on)
    doc = asked(tmp_path, newest, ends={held: "resolved", fell_on: "unresolved"}, first=held)
    assert len(doc["lists"]["scenarios"]["items"]) == 4
    same, worse = item_of(doc, held), item_of(doc, fell_on)
    assert same["counted"] == [] and same["ref"] is None and same["did_not_resolve_on_same_seeds"] == []
    assert worse["counted"] == [{"verdict": "worse", "outcome": "resolved", "before": {"events": 145, "n": 182}, "after": {"events": 60, "n": 182}}]
    assert worse["ref"] == "scenario 1" and "scenario 1: resolved fell from 145 of 182" in s.answer_text(doc["answer"])
    assert worse["did_not_resolve_on_same_seeds"] == [8]


@ALIKE
@ORDERS
def test_two_values_that_print_alike_and_both_fell_have_a_reference_each(tmp_path: Path, fr_first: bool, held: Any, fell_on: Any) -> None:
    both = told_by_type(change(1, fr_first, en=90, en_word="worse", fr=60, fr_word="worse"), en=held, fr=fell_on)
    doc = asked(tmp_path, both, ends={held: "resolved", fell_on: "resolved"}, first=held)
    said = s.answer_text(doc["answer"])
    for value, before, after in ((held, 170, 90), (fell_on, 145, 60)):
        item = item_of(doc, value)
        assert f"{item['ref']}: resolved fell from {before} of 182 to {after} of 182" in said
        assert [(one["before"]["events"], one["after"]["events"]) for one in item["counted"]] == [(before, after)]
    assert item_of(doc, held)["ref"] != item_of(doc, fell_on)["ref"]


@ALIKE
@ORDERS
def test_of_two_values_that_print_alike_the_one_with_no_result_is_the_one_referred_to(tmp_path: Path, fr_first: bool, held: Any, fell_on: Any) -> None:
    """Every conversation of `fell_on` ended in an error after the change, so it has no figures."""
    newest = told_by_type(change(1, fr_first, en=170, fr=145), en=held, fr=fell_on)
    for panel in newest["prove"]["by_event"].values():
        panel["cells"][:] = [one for one in panel["cells"] if not same(one["config"]["locale"], fell_on)]
    [lost] = [one for one in newest["prove"]["coverage"] if same(one["config"]["locale"], fell_on)]
    lost.update(rows_a=182, rows_b=182, no_outcome_a=0, no_outcome_b=182)
    doc = asked(tmp_path, newest, ends={held: "resolved", fell_on: "resolved"}, first=held)
    silent = item_of(doc, fell_on)
    assert item_of(doc, held)["ref"] is None and item_of(doc, held)["after"] == {"events": 170, "n": 182}
    assert silent["ref"] == "scenario 1" and silent["after"] == {"events": None, "n": None} and silent["counted"] == []
    assert "scenario 1" in s.answer_text(doc["answer"])


@ORDERS
def test_the_configuration_that_is_not_clearly_back_is_the_one_referred_to(tmp_path: Path, fr_first: bool) -> None:
    doc = asked(tmp_path, fell(fr_first), change(2, fr_first, en=170, fr=80), ends={"en": "resolved", "fr": "resolved"})
    [item] = [one for one in doc["lists"]["scenarios"]["items"] if one["ref"]]
    assert item["config"] == {"scenario": "refund", "locale": "fr"} and item["after"] == {"events": 80, "n": 182}
    assert f"{item['ref']} is not clearly back: resolved 80 of 182" in s.answer_text(doc["answer"])


def test_an_axis_with_one_value_keeps_its_counted_moves(tmp_path: Path) -> None:
    """Every configuration is in English: an item has no `config`, and its moves are still there."""
    held = fell(False)
    for cells in [*(panel["cells"] for panel in held["prove"]["by_event"].values()), held["prove"]["coverage"]]:
        cells[:] = [one for one in cells if one["config"] != {"scenario": "refund", "locale": "en"}]
        for one in cells:
            one["config"]["locale"] = "en"
    doc = asked(tmp_path, held, ends={"en": "unresolved"})
    [item] = [one for one in doc["lists"]["scenarios"]["items"] if one["scenario"] == "refund"]
    assert "config" not in item and [one["verdict"] for one in item["counted"]] == ["worse"]
    assert item["did_not_resolve_on_same_seeds"] == [7]
