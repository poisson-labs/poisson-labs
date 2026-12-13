"""The read tools' own lines beside F5's, and the baseline's counts on the step list.

- `verdict` says first which change it read: four forms, by whether `change` was given and
  whether the change has a number. A `none_yet` answer and a refusal have no such line.
- `verdict`'s `none_yet` answer ends with the no-reading line; `where_runs_die` and `evidence`
  keep their `next` alone.
- `where_runs_die` says what its step list holds: every step up to the furthest reached, or the
  first K with L left out; the furthest counts the baseline's steps on a comparison.
- `lists.steps[].before` holds the baseline side's own counts, also when Trace was not asked of
  a baseline none of whose conversations failed; a baseline whose steps were not captured gives
  `before: null`, never a 0 standing for not known.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f5_documents as d
import f6r_support as s
from f6r_backend import World, worse_world
from f6r_support import Lab

SCENARIO = "refund_request"
BASE, ARM = "cs-agents-base-1", "cs-agents-arm-3"


def _steps_world(after: list[dict[str, Any]], before: list[dict[str, Any]] | None = None) -> World:
    world = worse_world()
    world.steps[(ARM, SCENARIO)] = after
    if before is not None:
        world.steps[(BASE, SCENARIO)] = before
    return world


def _lines(doc: dict[str, Any], about: str) -> list[dict[str, Any]]:
    return s.own_line(doc["answer"], about)


# --- which_change -----------------------------------------------------------------------------------


def test_which_change_names_the_newest_change_when_none_is_given(tmp_path: Path) -> None:
    lab = Lab(tmp_path, worse_world())
    try:
        doc = lab.one("verdict", {}).doc
        assert doc["result"] == "answered"
        lines = [line for line in doc["answer"]["lines"] if line["about"] != "server_started"]
        assert lines[0] == {"about": "which_change", "sentence": s.WHICH_CHANGE_NEWEST.format(n=3), "next": None}
        assert len(_lines(doc, "which_change")) == 1
    finally:
        lab.close()


@pytest.mark.parametrize("given", ["2", "#2", "cs-agents-compare-2"])
def test_which_change_names_the_change_asked_for(tmp_path: Path, given: str) -> None:
    lab = Lab(tmp_path, worse_world())
    try:
        doc = lab.one("verdict", {"change": given}).doc
        assert _lines(doc, "which_change") == [{"about": "which_change", "sentence": s.WHICH_CHANGE_ASKED.format(n=2), "next": None}]
    finally:
        lab.close()


def test_a_change_with_no_number_is_named_without_one(tmp_path: Path) -> None:
    world = worse_world(comparisons=False)
    world.systems[0]["state"] = "measured"
    world.add_comparison(d.SYSTEM, d.comparison(d.worse_diff(), name="cs-agents-kept-change"))
    lab = Lab(tmp_path, world)
    try:
        newest, asked = lab.ask(("verdict", {}), ("verdict", {"change": "cs-agents-kept-change"}))
        assert [line["sentence"] for line in _lines(newest.doc, "which_change")] == [s.WHICH_CHANGE_NEWEST_UNNUMBERED]
        assert [line["sentence"] for line in _lines(asked.doc, "which_change")] == [s.WHICH_CHANGE_ASKED_UNNUMBERED]
    finally:
        lab.close()


def test_which_change_follows_the_started_line(tmp_path: Path) -> None:
    lab = Lab(tmp_path, worse_world())
    try:
        lab.down()
        lab.stand_in_poisson("starts")
        doc = lab.one("verdict", {}).doc
        assert [line["about"] for line in doc["answer"]["lines"][:2]] == ["server_started", "which_change"]
    finally:
        lab.close()


@pytest.mark.parametrize("baseline", [True, False], ids=["a baseline", "no baseline"])
def test_none_yet_has_no_which_change_line(tmp_path: Path, baseline: bool) -> None:
    lab = Lab(tmp_path, worse_world(comparisons=False, baseline=baseline))
    try:
        doc = lab.one("verdict", {}).doc
        assert doc["result"] == "none_yet" and _lines(doc, "which_change") == []
    finally:
        lab.close()


def test_a_refusal_has_no_which_change_line(tmp_path: Path) -> None:
    lab = Lab(tmp_path, worse_world())
    try:
        doc = lab.one("verdict", {"change": "99"}).doc
        assert doc["result"] != "answered" and (doc["answer"] is None or _lines(doc, "which_change") == [])
    finally:
        lab.close()


def test_other_tools_have_no_which_change_line(tmp_path: Path) -> None:
    lab = Lab(tmp_path, worse_world())
    try:
        for call in lab.ask(("systems", {}), ("where_runs_die", {}), ("evidence", {"scenario": SCENARIO})):
            assert call.doc["answer"] is None or _lines(call.doc, "which_change") == []
    finally:
        lab.close()


# --- no_reading -------------------------------------------------------------------------------------


def test_only_verdict_has_the_no_reading_line(tmp_path: Path) -> None:
    lab = Lab(tmp_path, worse_world(comparisons=False))
    try:
        made = lab.ask(("verdict", {}), ("where_runs_die", {}), ("evidence", {"scenario": SCENARIO}))
        assert made[0].doc["answer"]["lines"][-1]["about"] == "no_reading"
        for call in made[1:]:
            assert call.doc["answer"] is None or _lines(call.doc, "no_reading") == []
        assert "O20" not in lab.backend.asked
    finally:
        lab.close()


def test_the_no_reading_lines_hold_no_verdict_word_name_or_count() -> None:
    for sentence in (s.NO_READING, s.NO_READING_NO_BASELINE):
        assert s.verdict_words_in(sentence) == []
        assert not any(ch.isdigit() for ch in sentence)
        assert "cs-agents" not in sentence and "scenario" not in sentence


# --- steps_shown ------------------------------------------------------------------------------------


def test_steps_shown_with_every_step_held(tmp_path: Path) -> None:
    after = [d.step(1, 12, 1), d.step(2, 11, 2), d.step(3, 9, 5), d.step(4, 4, 0, 4)]
    lab = Lab(tmp_path, _steps_world(after))
    try:
        doc = lab.one("where_runs_die", {"scenario": SCENARIO}).doc
        assert doc["lists"]["steps"]["left_out"] == 0
        assert _lines(doc, "steps_shown") == [{"about": "steps_shown", "sentence": s.STEPS_SHOWN_ALL.format(s=4), "next": None}]
    finally:
        lab.close()


def test_steps_shown_with_steps_left_out(tmp_path: Path) -> None:
    after = [d.step(n, 50 - n, 1) for n in range(1, 46)]
    lab = Lab(tmp_path, _steps_world(after))
    try:
        doc = lab.one("where_runs_die", {"scenario": SCENARIO}).doc
        held = doc["lists"]["steps"]
        assert len(held["items"]) == 40 and held["left_out"] == 5
        assert [line["sentence"] for line in _lines(doc, "steps_shown")] == [s.STEPS_SHOWN_SOME.format(k=40, left_out=5, s=45)]
    finally:
        lab.close()


def test_steps_shown_counts_a_step_only_the_baseline_reached(tmp_path: Path) -> None:
    after = [d.step(1, 9, 1), d.step(2, 8, 8), d.step(3, 0)]
    before = [d.step(1, 9), d.step(2, 9), d.step(3, 9, 2, 7)]
    lab = Lab(tmp_path, _steps_world(after, before))
    try:
        doc = lab.one("where_runs_die", {"scenario": SCENARIO}).doc
        assert [line["sentence"] for line in _lines(doc, "steps_shown")] == [s.STEPS_SHOWN_ALL.format(s=3)]
    finally:
        lab.close()


def test_steps_shown_stands_above_what_trace_cannot_say(tmp_path: Path) -> None:
    world = _steps_world([d.step(1, 12, 1), d.step(2, 11, 2), d.step(3, 9, 5)])
    world.cannot_say = ["Trace saw no step after the last tool call."]
    lab = Lab(tmp_path, world)
    try:
        doc = lab.one("where_runs_die", {"scenario": SCENARIO}).doc
        sentences = [line["sentence"] for line in doc["answer"]["lines"]]
        at = sentences.index("What Trace cannot say")
        assert doc["answer"]["lines"][at - 1]["about"] == "steps_shown"
    finally:
        lab.close()


def test_no_steps_listed_no_steps_shown_line(tmp_path: Path) -> None:
    world = worse_world()
    world.captured[ARM] = False
    lab = Lab(tmp_path, world)
    try:
        doc = lab.one("where_runs_die", {"scenario": SCENARIO}).doc
        assert doc["lists"]["steps"]["items"] == [] and _lines(doc, "steps_shown") == []
    finally:
        lab.close()


# --- the baseline's own counts ----------------------------------------------------------------------


def test_a_baseline_trace_was_not_asked_of_gives_its_own_counts(tmp_path: Path) -> None:
    """Two runs: the baseline had no failed conversation, so the server served it with `where:
    null` beside its own counts; it reached every step the change reached."""
    after = [d.step(1, 12, 1), d.step(2, 11, 2), d.step(3, 9, 5), d.step(4, 4, 0, 4)]
    before = [d.step(1, 12), d.step(2, 12), d.step(3, 12), d.step(4, 12, 0, 12)]
    world = _steps_world(after, before)
    world.untraced = {BASE}
    lab = Lab(tmp_path, world)
    try:
        doc = lab.one("where_runs_die", {"scenario": SCENARIO}).doc
        items = doc["lists"]["steps"]["items"]
        assert [item["before"] for item in items] == [{"reached": one["reached"], "ended_here": one["ended_here"], "died": 0}
                                                      for one in before]
        assert all(item["before"]["reached"] == 12 for item in items), "never a 0 for a step the baseline reached"
    finally:
        lab.close()


def test_a_baseline_whose_steps_were_not_captured_has_no_counts(tmp_path: Path) -> None:
    after = [d.step(1, 12, 1), d.step(2, 11, 2), d.step(3, 9, 5)]
    world = _steps_world(after)
    world.captured[BASE] = False
    lab = Lab(tmp_path, world)
    try:
        doc = lab.one("where_runs_die", {"scenario": SCENARIO}).doc
        items = doc["lists"]["steps"]["items"]
        assert items and all(item["before"] is None for item in items)
    finally:
        lab.close()
