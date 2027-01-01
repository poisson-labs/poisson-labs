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


def rows(held: dict[str, Any], side: str, ends: dict[str, str]) -> list[dict[str, Any]]:
    """One conversation of `refund` in each locale, each on its own seed."""
    cells = [one for one in held["prove"]["by_event"]["resolved"]["cells"] if one["config"]["scenario"] == "refund"]
    return [{"id": f"row_{side}_{one['config']['locale']}", "scenario": "refund", "seed": 7 if one["config"]["locale"] == "en" else 8,
             "outcome": ends[one["config"]["locale"]], "ended_at": None, "config_hash": one["config_hash"], "replicate": 0} for one in cells]


def asked(tmp_path: Path, *changes: dict[str, Any], ends: dict[str, str]) -> dict[str, Any]:
    world = worse_world(comparisons=False)
    world.systems[0]["state"] = "measured"
    for one in changes:
        world.add_comparison(d.SYSTEM, one)
    newest = changes[-1]
    world.rows[newest["runs"]["before"]["name"]] = rows(newest, "before", {"en": "resolved", "fr": "resolved"})
    world.rows[newest["runs"]["after"]["name"]] = rows(newest, "after", ends)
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
