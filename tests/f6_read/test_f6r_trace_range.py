"""`where_runs_die` hands on what decided Trace's comparison, the ratio and its range, where Trace's
document says what decided it. An earlier Trace's document says no such thing, and what is handed on
of it is what it always was: its range did not decide, and is not put beside its verdict.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f5_documents as d
import f6r_support as s
import trace_ranges as r
from f6r_backend import worse_world
from f6r_support import Lab

NEWEST = "cs-agents-compare-3"
FIVE = ("verdict", "direction", "p", "mde_hazard_ratio", "max_mde_hr")
RANGED = ("decided_by", "hazard_ratio", "hazard_ratio_lo", "hazard_ratio_hi")


def _asked(tmp_path: Path, compared: dict[str, Any]) -> dict[str, Any]:
    """The tool's answer, asked at the size the comparison was made for."""
    world = worse_world()
    world.trace[NEWEST] = compared
    lab = Lab(tmp_path, world)
    try:
        return lab.one("where_runs_die", {"max_hazard_ratio": compared["max_mde_hr"]}).doc
    finally:
        lab.close()


CASES = {**r.DIFFERENT, **r.SETTLED}


@pytest.mark.parametrize("case", ["more often", "no failure before", "no significant difference", "too small, a rise", "too small, by the floor",
                                  "too small, no variance"])
def test_what_decided_it_the_ratio_and_its_range_are_handed_on(tmp_path: Path, case: str) -> None:
    compared, line = CASES[case]
    doc = _asked(tmp_path, compared)
    assert doc["lists"]["trace_comparison"] == {key: compared[key] for key in (*FIVE, *RANGED)}
    assert [one for one in s.sentences(doc["answer"]) if one.startswith("Trace")] == [line]


def test_a_comparison_that_does_not_say_what_decided_it_hands_on_its_five(tmp_path: Path) -> None:
    """Its ratio and its range are in the document, and are not handed on beside a verdict they did
    not decide."""
    compared = d.trace_comparison("too small to tell", p=0.78, mde_hazard_ratio=4.1234)
    assert compared["hazard_ratio_lo"] is not None and "decided_by" not in compared
    doc = _asked(tmp_path, compared)
    assert json.dumps(doc["lists"]["trace_comparison"]) == json.dumps({key: compared[key] for key in FIVE})


def test_a_key_the_document_leaves_out_is_not_handed_on_as_null(tmp_path: Path) -> None:
    compared = {key: value for key, value in r.NO_DIFFERENCE.items() if key != "hazard_ratio"}
    assert _asked(tmp_path, compared)["lists"]["trace_comparison"] == {key: compared[key] for key in (*FIVE, *RANGED) if key in compared}
