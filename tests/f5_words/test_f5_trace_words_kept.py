"""A Trace comparison that does not say what decided it, as every Trace up to 0.7.0 writes it, is
read out in the words it always was: the limit is what decided it, and its line names the limit.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t
from test_f5_where import _item, _where

#: A comparison as Trace 0.6.2 printed it, kept whole by the shared contract tests.
KEPT = (Path(__file__).resolve().parents[2] / "contract-tests" / "src" / "poisson_contract_tests" / "fixture" / "trace" / "compare"
        / "cs-agents-compare-12.json")

BY_THE_LIMIT = [
    ({"verdict": "different", "p": 0.004, "observed_a": 8.0, "expected_a": 13.5, "direction": d.EARLIER},
     "Trace: where they end is different; runs die earlier in the change than in the baseline (log-rank, p = 0.004)."),
    ({"verdict": "different", "p": 2.3e-08, "observed_a": 13.5, "expected_a": 8.0, "direction": d.LATER},
     "Trace: where they end is different; runs die later in the change than in the baseline (log-rank, p = 2.3e-08)."),
    ({"verdict": "no significant difference", "p": 0.78, "mde_hazard_ratio": 1.2501, "max_mde_hr": 1.3},
     "Trace: no significant difference in where they end (p = 0.780); it could not have detected a hazard ratio below 1.26."),
    ({}, "Trace: too small to tell where they end; it could not have detected a hazard ratio below 4.31, and 1.50 was asked for."),
]


@pytest.mark.parametrize(("changed", "line"), BY_THE_LIMIT, ids=["more often", "less often", "no significant difference", "too small to tell"])
@pytest.mark.parametrize("names", [True, False])
def test_a_comparison_that_does_not_say_what_decided_it_keeps_its_words(changed: dict[str, Any], line: str, names: bool) -> None:
    """Trace's own document, and the same with each of its other verdicts. It holds a ratio and a
    range, and neither is read out: that range did not decide."""
    held = json.loads(KEPT.read_text(encoding="utf-8"))["comparison"]
    assert "decided_by" not in held and held["hazard_ratio_lo"] is not None and held["hazard_ratio_hi"] is not None
    lines = t.said(_where(doc=d.worse_where(timings_of=_item(), with_compare={**held, **changed}), names=names))
    assert [one for one in lines if one.startswith("Trace")] == [line]


@pytest.mark.parametrize("said", [d.LATER, "tries still running fail more often in B", d.NO_DIRECTION, None])
def test_which_way_a_difference_goes_is_the_counts_whatever_the_sentence_says(said: str | None) -> None:
    held = {**json.loads(KEPT.read_text(encoding="utf-8"))["comparison"], **BY_THE_LIMIT[0][0], "direction": said}
    assert t.said(_where(doc=d.worse_where(timings_of=_item(), with_compare=held)))[4] == BY_THE_LIMIT[0][1]


def test_level_counts_say_that_they_do_not_say_which_way() -> None:
    held = {**json.loads(KEPT.read_text(encoding="utf-8"))["comparison"], **BY_THE_LIMIT[0][0], "observed_a": 12.0, "expected_a": 12.0}
    assert t.said(_where(doc=d.worse_where(timings_of=_item(), with_compare=held)))[4] == (
        "Trace: where they end is different; the baseline has as many failures as Trace expected, so the counts do not say which way "
        "(log-rank, p = 0.004).")


def test_one_with_no_limit_is_still_not_read() -> None:
    """Without a limit there is nothing in such a document for its line to name."""
    held = {**json.loads(KEPT.read_text(encoding="utf-8"))["comparison"], "mde_hazard_ratio": None}
    answer = _where(doc=d.worse_where(timings_of=_item(), with_compare=held))
    assert t.said(answer) == [t.NEWER_VERSION] and answer.word is None
