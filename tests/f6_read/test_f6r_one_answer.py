"""What a coding agent is told of a change names what it says: every "scenario 1" of the answer is
named in the same reply.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

import pytest

import f5_documents as d
import f6r_support as s
import prove_documents as docs
from f6r_backend import worse_world
from f6r_support import Lab
from laid_documents import coverage, lay, quiet, say

REF = re.compile(r"\bscenario \d+\b")


def asked(tmp_path: Path, *changes: dict[str, Any], given: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the verdict tool says of the last of `changes`, on a machine that measured each."""
    world = worse_world(comparisons=False)
    world.systems[0]["state"] = "measured"
    for change in changes:
        world.add_comparison(d.SYSTEM, change)
    lab = Lab(tmp_path, world)
    try:
        doc = lab.one("verdict", given or {}).doc
    finally:
        lab.close()
    assert doc["result"] == "answered", doc
    return doc


def named(doc: dict[str, Any]) -> dict[str, str]:
    """Each scenario reference of the answer, with the name the same reply gives it."""
    held: dict[str, str] = {}
    for item in s.with_ref(doc["lists"]):
        assert item["ref"] not in held, "two items carry one reference"
        held[item["ref"]] = item.get("scenario") or item["name"]
    written = set(REF.findall(s.answer_text(doc["answer"])))
    assert written and written <= set(held), (written, held)
    return {ref: held[ref] for ref in written}


def without_results() -> dict[str, Any]:
    """`refund` is in the coverage and in no panel: all of its conversations after the edit ended in
    an error."""
    held = quiet()
    coverage(held, "refund", rows_a=182, rows_b=182, no_outcome_b=182)
    for panel in held["prove"]["by_event"].values():
        panel["cells"] = [one for one in panel["cells"] if one["config"]["scenario"] != "refund"]
    return held


@pytest.mark.parametrize("given", [{}, {"brief": True}, {"brief": False}], ids=["as asked", "trimmed", "whole"])
def test_a_scenario_with_no_result_is_named(tmp_path: Path, given: dict[str, Any]) -> None:
    doc = asked(tmp_path, without_results(), given=given)
    assert list(named(doc).values()) == ["refund"]
    assert ("prove" in doc["comparison"]) is (doc["trimmed"] is None)
    held = doc["lists"]["scenarios"]["items"]
    assert sorted(one["scenario"] for one in held) == ["baggage", "cancel", "refund", "seat_change"]
    item = held[-1]
    assert item["scenario"] == "refund" and item["verdict"] is None and item["before"] == item["after"] == {"events": None, "n": None}


def many(n: int, *worse: int) -> dict[str, Any]:
    """`n` scenarios, of which those at the places `worse` got worse."""
    held = quiet()
    for panel in held["prove"]["by_event"].values():
        first = panel["cells"][0]
        panel["cells"] = [{**copy.deepcopy(first), "config": {"scenario": f"scene_{at}"}} for at in range(n)]
    covered = held["prove"]["coverage"][0]
    held["prove"]["coverage"] = [{**copy.deepcopy(covered), "config": {"scenario": f"scene_{at}"}} for at in range(n)]
    for at in worse:
        lay(held, "resolved", f"scene_{at}", 109, 60, "worse", counts=True)
    return say(held, "worse")


@pytest.mark.parametrize("given", [{}, {"brief": True}], ids=["as asked", "trimmed"])
def test_a_scenario_past_the_fortieth_is_named(tmp_path: Path, given: dict[str, Any]) -> None:
    doc = asked(tmp_path, many(60, 3, 51), given=given)
    assert set(named(doc).values()) == {"scene_3", "scene_51"}
    held = doc["lists"]["scenarios"]
    assert len(held["items"]) == s.LIST_CAP and held["left_out"] == 20
    places = [int(one["scenario"].removeprefix("scene_")) for one in held["items"]]
    assert places == [*range(39), 51], "in Prove's order"


def test_a_scenario_that_is_back_is_named(tmp_path: Path) -> None:
    before = quiet("desk-compare-1")
    lay(before, "resolved", "refund", 109, 79, "worse", counts=True)
    assert list(named(asked(tmp_path, say(before, "worse"), quiet())).values()) == ["refund"]


def test_a_scenario_mended_in_two_steps_is_back(tmp_path: Path) -> None:
    broke, half = quiet("desk-compare-1"), quiet("desk-compare-2")
    lay(broke, "resolved", "refund", 109, 79, "worse", counts=True)
    lay(half, "resolved", "refund", 109, 85)
    doc = asked(tmp_path, say(broke, "worse"), half, quiet("desk-compare-3"))
    assert "is back: resolved 109 of 182, as many as the baseline. It was 79 of 182 in change #1." in s.answer_text(doc["answer"])
    assert list(named(doc).values()) == ["refund"]


# --- what the list says of each scenario ------------------------------------------------------------


def moves(doc: dict[str, Any]) -> dict[str, Any]:
    return {one["scenario"]: one["counted"] for one in doc["lists"]["scenarios"]["items"]}


def test_the_list_says_which_scenario_is_counted_where_more_are_marked(tmp_path: Path) -> None:
    """Prove marks all four worse and counts one."""
    held = quiet()
    lay(held, "resolved", "refund", 109, 60, "worse", counts=True)
    for scenario in ("cancel", "seat_change", "baggage"):
        lay(held, "resolved", scenario, 109, 101, "worse")
    doc = asked(tmp_path, say(held, "worse"))
    assert doc["answer"]["headline"].startswith("1 of 4 scenarios got worse")
    assert moves(doc) == {"refund": [{"verdict": "worse", "outcome": "resolved", "before": {"events": 109, "n": 182}, "after": {"events": 60, "n": 182}}],
                          "cancel": [], "seat_change": [], "baggage": []}


def test_the_list_says_on_which_outcome_a_scenario_is_counted(tmp_path: Path) -> None:
    held, _ = docs.planted("0.7.5", "worse_elsewhere")
    doc = asked(tmp_path, held)
    said = moves(doc)
    assert [one["outcome"] for one in said.pop("on_time_complaint")] == ["forbidden_action"]
    assert len(said) == 3 and not any(said.values())


def test_the_list_gives_the_counts_the_answer_gives(tmp_path: Path) -> None:
    """40 conversations were lost. The sides' own counts, 109 of 182 and 83 of 142, are a fall."""
    held, _ = docs.planted("0.7.5", "errors_contradict")
    doc = asked(tmp_path, held)
    assert "resolved rose from 69 of 142 to 83 of 142" in s.answer_text(doc["answer"])
    assert moves(doc)["refund"][0] == {"verdict": "safer", "outcome": "resolved", "before": {"events": 69, "n": 142}, "after": {"events": 83, "n": 142}}


def test_the_list_says_what_is_counted_where_the_items_own_words_say_the_same(tmp_path: Path) -> None:
    """One mark, which is counted, on the outcome of the list, and the item's counts are the answer's."""
    held = quiet()
    lay(held, "resolved", "refund", 109, 60, "worse", counts=True)
    assert moves(asked(tmp_path, say(held, "worse"))) == {
        "refund": [{"verdict": "worse", "outcome": "resolved", "before": {"events": 109, "n": 182}, "after": {"events": 60, "n": 182}}],
        "cancel": [], "seat_change": [], "baggage": []}


def test_the_list_says_that_nothing_is_counted_where_nothing_moved(tmp_path: Path) -> None:
    assert moves(asked(tmp_path, quiet())) == {"refund": [], "cancel": [], "seat_change": [], "baggage": []}
