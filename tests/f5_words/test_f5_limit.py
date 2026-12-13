"""The one limit sentence: `limit_sentence` and its two sentences.

F5.10 holds the rounding the sentence prints; these tests hold the function's own two sentences.
The lines `verdict()` prints with it (F5.18) are tested with the verdict.
"""

from __future__ import annotations

import pytest

import f5_sentences as planted
import f5_support as s

LIMIT = "This run could not have seen a change smaller than {L} points."
NO_LIMIT = "Every scenario moved significantly, so there is no scenario left to state a limit from."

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
    """"This run could not have seen a change smaller than {L} points.", L being the limit as
    points, rounded up."""
    w = s.lab()
    assert w.limit_sentence(fraction) == LIMIT.format(L=points)
    assert w.limit_sentence(fraction) == LIMIT.format(L=w.points_up(fraction))


def test_f5_19_the_limit_sentence_is_the_spec_s_own_example() -> None:
    """The worked example: "This run could not have seen a change smaller than 16.9 points."."""
    assert s.lab().limit_sentence(0.1684) == "This run could not have seen a change smaller than 16.9 points."


def test_f5_19_with_no_scenario_left_there_is_no_limit_to_state() -> None:
    """When the limit is `null` because every scenario moved, the sentence says
    so, and states no number."""
    sentence = s.lab().limit_sentence(None)
    assert sentence == NO_LIMIT
    assert not any(ch.isdigit() for ch in sentence)


def test_f5_19_the_limit_is_worded_one_way() -> None:
    """The dashboard's "would not have shown" and "did not move" are not used, and the
    sentence holds none of the forbidden words."""
    w = s.lab()
    for sentence in (w.limit_sentence(0.1684), w.limit_sentence(None)):
        for other in ("would not have shown", "did not move", "under", "%", "percent", "about"):
            assert other not in sentence, f"the limit is worded with {other!r}"
        assert s.forbidden_in(sentence) == []
        assert sentence.endswith(".") and "\n" not in sentence


def test_f5_19_the_limit_sentence_is_one_the_guard_passes_under_its_own_answer() -> None:
    """The limit is one of the answer's bounds, said in a limit's direction: the
    sentence itself, quoted by a model, passes."""
    w = s.lab()
    sentence = w.limit_sentence(0.1684)
    assert sentence in [line.text for line in planted.worse().lines]
    s.passes((sentence,), planted.worse())


def test_f5_19_the_limit_sentence_is_pure() -> None:
    """F5.3, for the limit sentence."""
    w = s.lab()
    first = (w.limit_sentence(0.1684), w.limit_sentence(None))
    with s.closed():
        second = (w.limit_sentence(0.1684), w.limit_sentence(None))
    assert first == second
