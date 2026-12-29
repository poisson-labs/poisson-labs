"""A Trace comparison that says what decided it is read out by that and by its range: the ends of the
range of the per-step failure rate, and the size asked, that Trace's verdict rests on.

The lines are held whole. Trace's documents are in `trace_ranges.py`; Trace is never run.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t
import trace_ranges as r
from f5_text import FORBIDDEN
from test_f5_where import _item, _where


def answer(compared: dict[str, Any], *, names: bool = True) -> Any:
    return _where(doc=d.worse_where(timings_of=_item(), with_compare=compared), names=names)


def traces_line(compared: dict[str, Any], *, names: bool = True) -> str:
    """The one line of Trace's comparison, in its place in the answer."""
    held = answer(compared, names=names)
    lines = t.said(held)
    assert len(lines) > 4 and [one for one in lines if one.startswith("Trace")] == lines[4:5], lines
    assert t.tools(held)[lines[4]] == t.TRACE and t.NOT_ASKED not in lines
    return lines[4]


@pytest.mark.parametrize("names", [True, False])
@pytest.mark.parametrize("case", list(r.SETTLED))
def test_the_range_the_floor_or_no_variance_is_what_the_line_says(case: str, names: bool) -> None:
    compared, line = r.SETTLED[case]
    assert traces_line(compared, names=names) == line


@pytest.mark.parametrize("case", list(r.SETTLED))
def test_the_line_keeps_traces_phrase_and_names_no_limit(case: str) -> None:
    """The chat finds the line by how it begins, and sets in bold the first of Trace's phrases it
    holds. That phrase is the verdict's. The limit, which decided nothing, is not in the line."""
    from poisson_labs.chat._results import TRACE_PHRASES

    compared, _ = r.SETTLED[case]
    line = traces_line(compared)
    assert line.startswith("Trace: ")
    assert next(phrase for phrase in TRACE_PHRASES if phrase in line) == compared["verdict"]
    assert "hazard ratio" not in line and "detected" not in line
    assert not any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", line.lower()) for word in FORBIDDEN)


@pytest.mark.parametrize("case", ["no significant difference", "too small, a rise", "too small, by the floor"])
def test_a_null_limit_changes_nothing(case: str) -> None:
    """Trace gives no limit where there are few failures. Its range decided all the same."""
    compared, line = r.SETTLED[case]
    assert traces_line({**compared, "mde_hazard_ratio": None}) == line


def test_a_figure_that_is_not_in_the_line_is_not_asked_of_the_document() -> None:
    held = {**r.NO_DIFFERENCE, "p": None, "hazard_ratio": None, "guidance": None, "observed_a": None, "direction": None}
    assert traces_line(held) == r.SETTLED["no significant difference"][1]


@pytest.mark.parametrize(("level", "said"), [(0.99, "The 99% range of"), (0.975, "The 97.5% range of"), (0.9299999999999999, "The 93% range of"),
                                             (0.999999, "The 99.9999% range of"), (None, "The range of")])
@pytest.mark.parametrize("case", ["no significant difference", "too small, a rise", "too small, by the floor"])
def test_the_level_is_the_documents_own(case: str, level: float | None, said: str) -> None:
    compared, line = r.SETTLED[case]
    assert traces_line({**compared, "hazard_ratio_level": level}) == line.replace("The 95% range of", said)


def test_a_document_that_does_not_give_the_level_is_not_said_to_be_at_95() -> None:
    compared, line = r.SETTLED["no significant difference"]
    held = {key: value for key, value in compared.items() if key != "hazard_ratio_level"}
    assert traces_line(held) == line.replace("The 95% range of", "The range of")


@pytest.mark.parametrize(("asked", "said"), [(1.5, "1.5-fold"), (2, "2-fold"), (2.0, "2-fold"), (100.0, "100-fold"), (1.45, "1.45-fold"),
                                             (1.6922797936187346, "1.6922797936187346-fold")])
def test_the_size_asked_is_said_as_it_was_given(asked: float, said: str) -> None:
    assert traces_line({**r.NO_DIFFERENCE, "max_mde_hr": asked}).endswith(f" lies inside the {said} change asked for.")


@pytest.mark.parametrize(("low", "high", "asked", "said"), [
    # An end that two decimals would put on the other side of the size asked has as many as it needs.
    (0.8381, 1.5004, 1.5, "0.84 to 1.5004 times the baseline's, still reaches a 1.5-fold rise."),
    (0.665, 1.31, 1.5, "0.665 to 1.31 times the baseline's, still reaches a 1.5-fold fall."),
    # One that small is not a range that starts at 0.
    (0.0004, 1.31, 1.5, "0.0004 to 1.31 times the baseline's, still reaches a 1.5-fold fall."),
    # The range holds 1 where Trace found no difference, and is read so.
    (0.9973, 1.7, 1.5, "0.997 to 1.70 times the baseline's, still reaches a 1.5-fold rise."),
    # An end on the size asked is the last number the range leaves out, and does not reach it.
    (0.5, 1.5, 1.5, "0.50 to 1.50 times the baseline's, still reaches a 1.5-fold fall."),
    (0.5, 2.5, 2, "0.50 to 2.50 times the baseline's, still reaches a 2-fold rise."),
    # An end that differs from the size asked in its last digit reaches it: Trace's own comparison.
    (1 / 1.6922797936187348, 1.3, 1.6922797936187346, "0.59 to 1.30 times the baseline's, still reaches a 1.6922797936187346-fold fall."),
])
def test_which_way_the_range_still_reaches_is_traces_own_comparison(low: float, high: float, asked: float, said: str) -> None:
    held = r.ranged("too small to tell", "range", low, high, asked=asked)
    assert traces_line(held) == f"Trace: too small to tell. The 95% range of the per-step failure rate, {said}"


def test_a_range_that_ends_on_the_size_asked_lies_inside() -> None:
    held = r.ranged("no significant difference", "range", 0.75, 1.5, asked=1.5)
    assert traces_line(held).startswith("Trace: no significant difference. The 95% range of the per-step failure rate, 0.75 to 1.50 times the baseline's, ")


@pytest.mark.parametrize("case", list(r.SETTLED))
def test_numbers_kept_as_they_were_written_give_the_same_line(case: str) -> None:
    """A client that keeps a document's numbers as they were written hands on decimals."""
    compared, line = r.SETTLED[case]
    assert traces_line(json.loads(json.dumps(compared), parse_float=Decimal)) == line


UNREAD = {
    "a rule it does not know": {"decided_by": "limit"},
    "a rule that is no word": {"decided_by": 3},
    "a verdict it does not know": {"verdict": "worse"},
    "no difference, and nothing decided it": {"decided_by": None},
    "no difference, by the floor": {"decided_by": "floor"},
    "too small, by the test": {"verdict": "too small to tell", "decided_by": "test"},
    "too small, and the range reaches nothing asked": {"verdict": "too small to tell"},
    "no lower end given": {"hazard_ratio_lo": None},
    "a lower end that is no number": {"hazard_ratio_lo": "0.84"},
    "an upper end that is no number": {"hazard_ratio_hi": "1.42"},
    "no size asked": {"max_mde_hr": None},
}


@pytest.mark.parametrize("case", list(UNREAD))
def test_a_document_whose_parts_do_not_go_together_is_not_read(case: str) -> None:
    """Nothing is guessed: the newer-version line alone, and no verdict word."""
    held = answer({**r.NO_DIFFERENCE, **UNREAD[case]})
    assert t.said(held) == [t.NEWER_VERSION] and held.word is None and held.allowed.verdict_words == ()


def test_a_document_without_its_upper_end_is_not_taken_for_one_with_none() -> None:
    held = {key: value for key, value in r.REACHES_A_RISE.items() if key != "hazard_ratio_hi"}
    assert t.said(answer(held)) == [t.NEWER_VERSION]


def test_a_models_sentence_may_repeat_the_range_and_the_size_and_no_other() -> None:
    held = answer(r.REACHES_A_RISE)
    guard = t.lab().guard
    for sentence in ("Trace says it is too small to tell, as the 95% range still reaches a 1.3-fold rise.", "The range is 0.84 to 1.42 times the baseline's."):
        assert guard((sentence,), held).shown, guard((sentence,), held)
    for sentence in ("The range still reaches a 1.5-fold rise.", "The range is 0.84 to 1.53 times the baseline's.", "Trace found no significant difference."):
        assert not guard((sentence,), held).shown, sentence


CONTRADICTORY = {
    "no difference, and a rise past the size asked": (r.NO_DIFFERENCE, {"hazard_ratio_hi": 2.5}),
    "no difference, and a fall past the size asked": (r.NO_DIFFERENCE, {"hazard_ratio_lo": 0.4}),
    "no difference, and no upper end": (r.NO_DIFFERENCE, {"hazard_ratio_hi": None}),
    "no difference, and a range from 0": (r.NO_DIFFERENCE, {"hazard_ratio_lo": 0}),
    "a size asked that is no change": (r.NO_DIFFERENCE, {"max_mde_hr": 1, "hazard_ratio_lo": 1, "hazard_ratio_hi": 1}),
    "a size asked that is under 1": (r.REACHES_EITHER, {"max_mde_hr": 0.5}),
    "the ends the wrong way round": (r.NO_DIFFERENCE, {"hazard_ratio_lo": 1.4, "hazard_ratio_hi": 0.8}),
    "the ends of a difference the wrong way round": (r.MORE_OFTEN, {"hazard_ratio_lo": 1.98, "hazard_ratio_hi": 1.14}),
    "a lower end under 0": (r.REACHES_A_FALL, {"hazard_ratio_lo": -0.5}),
    "both ends under 0": (r.REACHES_A_FALL, {"hazard_ratio_lo": -2.0, "hazard_ratio_hi": -1.0}),
    "a difference, its counts one way and its range the other": (r.MORE_OFTEN, {"hazard_ratio_lo": 0.14, "hazard_ratio_hi": 0.5}),
    "fewer failures by the counts, and more by the range": (r.LESS_OFTEN, {"hazard_ratio_lo": 1.14, "hazard_ratio_hi": 1.98}),
    "a count under 0": (r.MORE_OFTEN, {"observed_a": -5.0}),
    "a p over 1": (r.MORE_OFTEN, {"p": 1.4}),
    "a p under 0": (r.MORE_OFTEN, {"p": -0.1}),
    "a p that is no number": (r.NO_DIFFERENCE, {"p": "0.5"}),
    "a level of 95": (r.NO_DIFFERENCE, {"hazard_ratio_level": 95}),
    "a level of 0": (r.MORE_OFTEN, {"hazard_ratio_level": 0}),
    "a level that is no number": (r.REACHES_A_RISE, {"hazard_ratio_level": "95%"}),
    "no variance, and a range": (r.NO_VARIANCE, {"hazard_ratio_lo": 1.5, "hazard_ratio_hi": 2.5}),
    "no variance, and a p over 1": (r.NO_VARIANCE, {"p": 3}),
}


@pytest.mark.parametrize("case", list(CONTRADICTORY))
def test_a_document_that_contradicts_itself_is_not_read(case: str) -> None:
    """Its word, its range, its counts and the size asked do not go together: no part is said."""
    held, changed = CONTRADICTORY[case]
    said = answer({**held, **changed})
    assert t.said(said) == [t.NEWER_VERSION] and said.word is None and said.allowed.verdict_words == ()


@pytest.mark.parametrize("changed", [{"verdict": "different", "direction": d.EARLIER, "p": 1.4}, {"verdict": "no significant difference", "p": -0.2},
                                     {"mde_hazard_ratio": 1.2, "max_mde_hr": 1.5}, {"mde_hazard_ratio": 1.5, "max_mde_hr": 1.5}])
def test_nor_is_one_that_does_not_say_what_decided_it(changed: dict[str, Any]) -> None:
    """A p that is none; and a run too small for a size that it could have detected."""
    assert t.said(answer({**d.trace_comparison(), **changed})) == [t.NEWER_VERSION]


@pytest.mark.parametrize(("low", "high", "asked", "said"), [
    (0.66666666, 1.2, 1.5, "0.66666666 to 1.20 times the baseline's, still reaches a 1.5-fold fall."),
    (0.8, 1.5000000001, 1.5, "0.80 to 1.5000000001 times the baseline's, still reaches a 1.5-fold rise."),
    (1e-9, 1.2, 1.5, "0.000000001 to 1.20 times the baseline's, still reaches a 1.5-fold fall."),
    (0.8, 1.5000000000000002, 1.5, "0.80 to 1.5000000000000002 times the baseline's, still reaches a 1.5-fold rise."),
    (1e-30, 1.2, 1.5, f"0.{'0' * 29}1 to 1.20 times the baseline's, still reaches a 1.5-fold fall."),
])
def test_an_end_is_never_written_on_the_other_side_of_the_size_asked(low: float, high: float, asked: float, said: str) -> None:
    """However near to it: the end has the digits that Trace's own number has."""
    line = traces_line(r.ranged("too small to tell", "range", low, high, asked=asked))
    assert line == f"Trace: too small to tell. The 95% range of the per-step failure rate, {said}"
