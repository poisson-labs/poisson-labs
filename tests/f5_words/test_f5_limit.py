"""The one limit sentence: `limit_sentence`, and that there is none where no limit is left.

F5.10 holds the rounding the sentence prints; these tests hold the function's own sentence.
The lines `verdict()` prints with it (F5.18) are tested with the verdict.
"""

from __future__ import annotations

import pytest

import f5_sentences as planted
import f5_support as s

LIMIT = "This run catches a change of {L} points or more at least 4 times in 5, and can miss a smaller one."

FRACTIONS = {
    0.1684: "16.9",
    0.168: "16.8",
    0.16801: "16.9",
    0.1231: "12.4",
    0.524: "52.4",
    0.07: "7.0",
    0.5: "50.0",
    0.0001: "0.1",
    1.0: "100.0",
}


@pytest.mark.parametrize("fraction,points", FRACTIONS.items(), ids=[repr(key) for key in FRACTIONS])
def test_f5_19_the_limit_sentence_is_section_6_2s_with_the_limit_rounded_up(fraction: float, points: str) -> None:
    """"This run catches a change of {L} points or more at least 4 times in 5, and can miss a
    smaller one.", L being the limit as points, rounded up."""
    w = s.lab()
    assert w.limit_sentence(fraction) == LIMIT.format(L=points)
    assert w.limit_sentence(fraction) == LIMIT.format(L=w.points_up(fraction))


def test_f5_19_the_limit_sentence_is_the_spec_s_own_example() -> None:
    """The worked example, with the size and how often a change of that size is caught."""
    assert s.lab().limit_sentence(0.1684) == (
        "This run catches a change of 16.9 points or more at least 4 times in 5, and can miss a smaller one.")


def test_f5_19_with_no_scenario_left_there_is_no_limit_to_state() -> None:
    """When the limit is `null` because every scenario moved, there is no limit to state and no
    sentence about one."""
    assert s.lab().limit_sentence(None) is None


def test_f5_19_the_limit_is_worded_one_way() -> None:
    """The dashboard's "would not have shown" and "did not move" are not used, and the
    sentence holds none of the forbidden words."""
    w = s.lab()
    for sentence in (w.limit_sentence(0.1684), w.limit_sentence(None, without=1), w.limit_sentence(0.1684, of="experiment")):
        for other in ("would not have shown", "did not move", "could not have seen", "under", "%", "percent", "about"):
            assert other not in sentence, f"the limit is worded with {other!r}"
        assert s.forbidden_in(sentence) == []
        assert sentence.endswith(".") and "\n" not in sentence


def test_f5_19_the_limit_sentence_is_one_the_guard_passes_under_its_own_answer() -> None:
    """The limit is one of the answer's bounds, said in a limit's direction: the
    sentence itself, quoted by a model, passes."""
    answer = planted.no_change()
    sentence = answer.lines[-1].text
    assert sentence.startswith("This run catches a change of ")
    s.passes((sentence,), answer)


def test_f5_19_the_limit_sentence_is_pure() -> None:
    """F5.3, for the limit sentence."""
    w = s.lab()
    first = (w.limit_sentence(0.1684), w.limit_sentence(None))
    with s.closed():
        second = (w.limit_sentence(0.1684), w.limit_sentence(None))
    assert first == second
