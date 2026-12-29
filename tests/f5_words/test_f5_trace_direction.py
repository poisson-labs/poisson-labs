"""Which way a *different* comparison goes is read from Trace's counts: the failures of the baseline
against the failures Trace expected of it. Trace promises its keys and not the words of its sentences,
so `direction`, a sentence, is not read of a comparison that says what decided it.
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

import f5_documents as d
import f5_fixed_text as t
import trace_ranges as r
from f5_text import FORBIDDEN
from test_f5_trace_ranges import answer, traces_line

LEVEL = "The 95% range of the per-step failure rate is 1.14 to 1.98 times the baseline's (log-rank, p = 0.002)."


@pytest.mark.parametrize("names", [True, False])
@pytest.mark.parametrize("case", list(r.DIFFERENT))
def test_a_difference_is_said_with_its_way_and_its_range(case: str, names: bool) -> None:
    compared, line = r.DIFFERENT[case]
    assert traces_line(compared, names=names) == line
    assert line.startswith("Trace: different.") and not any(f" {word} " in line.lower() for word in FORBIDDEN)
    assert traces_line(json.loads(json.dumps(compared), parse_float=Decimal), names=names) == line


@pytest.mark.parametrize("said", [d.LATER, "tries still running fail more often in B", d.NO_DIRECTION, "", None])
def test_the_way_is_the_counts_whatever_the_sentence_says(said: str | None) -> None:
    """Fewer failures in the baseline than expected of it is more of them after the change."""
    for case, way in (("more often", "more"), ("less often", "less")):
        compared, line = r.DIFFERENT[case]
        assert f"fail {way} often in the change" in line
        assert traces_line({**compared, "direction": said}) == line


@pytest.mark.parametrize(("observed", "expected"), [(12.0, 12.0), (1, 0.9999999999999999), (0.9999999999999999, 1)])
def test_level_counts_say_that_they_do_not_say_which_way(observed: float, expected: float) -> None:
    """Level but for the last digit of a sum of fractions is level. Trace's sentence is not taken in
    their place."""
    held = {**r.MORE_OFTEN, "observed_a": observed, "expected_a": expected, "direction": d.EARLIER}
    line = traces_line(held)
    assert line == f"Trace: different. The baseline has as many failures as Trace expected, so the counts do not say which way. {LEVEL}"


def test_the_level_of_a_difference_is_the_documents_own() -> None:
    assert "The 99% range of the per-step failure rate is " in traces_line({**r.MORE_OFTEN, "hazard_ratio_level": 0.99})


def test_an_end_beside_no_change_is_not_rounded_onto_it() -> None:
    """The range of a difference leaves out 1, and is read so."""
    assert " is 1.002 to 1.76 times the baseline's (" in traces_line({**r.MORE_OFTEN, "hazard_ratio_lo": 1.0021, "hazard_ratio_hi": 1.7594})


@pytest.mark.parametrize("without", ["observed_a", "expected_a", "p", "hazard_ratio_lo", "hazard_ratio_hi"])
def test_a_difference_without_a_figure_of_its_line_is_not_read(without: str) -> None:
    held = answer({key: value for key, value in r.MORE_OFTEN.items() if key != without})
    assert t.said(held) == [t.NEWER_VERSION] and held.word is None and held.allowed.verdict_words == ()


@pytest.mark.parametrize("decided_by", [None, "range", "floor", "limit"])
def test_a_difference_something_else_decided_is_not_read(decided_by: str | None) -> None:
    assert t.said(answer({**r.MORE_OFTEN, "decided_by": decided_by})) == [t.NEWER_VERSION]


def test_a_difference_needs_no_size_asked() -> None:
    """The test decided it, and no size is in its line."""
    compared, line = r.DIFFERENT["more often"]
    assert traces_line({**compared, "max_mde_hr": None}) == line


def test_a_model_may_say_different_under_it_and_nothing_else() -> None:
    held = answer(r.MORE_OFTEN)
    guard = t.lab().guard
    assert guard(("Trace found that where they end is different.",), held).shown
    assert not guard(("Trace found no significant difference.",), held).shown
