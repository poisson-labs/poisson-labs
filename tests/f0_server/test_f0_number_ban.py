"""F0 under the ban on numbers in a model's sentence at O41.

Each test here takes the place of a frozen one, which `f0_number_ban.py` lists and takes out of
the run. The planted sentences are F0.55's own, from `test_f0_calls.py`.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from f0_support import Shared, q
from test_f0_calls import PLANTED, wording

pytest_plugins = ("f0_number_ban",)

NO_NUMBER = "it held a number"


def test_f0_stage_4_every_listed_test_is_still_in_the_frozen_files() -> None:
    """The list names tests that are there: a frozen test renamed or removed is seen here."""
    from f0_number_ban import FOUND, LOOKED, SUPERSEDED  # here, so pytest loads it as a plugin first

    if "test_f0_calls.py" in LOOKED:
        assert set(SUPERSEDED) == FOUND
    assert len(SUPERSEDED) == 18


@pytest.mark.parametrize("sentences", PLANTED, ids=[f"planted {i + 1}" for i in range(len(PLANTED))])
def test_f0_55_the_decision_is_f5s_number_ban(labs: Any, sentences: tuple[str, ...]) -> None:
    """F0.55 under the ban: O41 gives a sentence exactly when F5's `guard_no_numbers` passes what
    the model said, with the allowed set F5 builds for that comparison; then it is all of it, and
    never part."""
    from poisson_labs import words

    lab = labs(wording=list(sentences))
    comparison = lab.api.get(f"/comparisons/{q(lab.swap['name'])}").must_be(200).json
    guarded = words.guard_no_numbers(tuple(sentences), words.verdict(comparison))
    body = wording(lab)
    assert len(lab.backend.wording.requests) == 1, "the model was asked more than once (a dropped sentence is never repaired)"
    if guarded.shown is None:
        assert body["sentence"] is None and body["checked"] is False
    else:
        assert body["sentence"] == " ".join(guarded.shown) and body["checked"] is True
        assert body["worded_by"] == {"model": "standin-wording-model", "where": "on this machine"}
    assert body["sentence"] in (None, " ".join(sentences)), "part of what the model said was shown"


WITH_A_NUMBER = [sentences for sentences in PLANTED if any(re.search(r"\d", one) for one in sentences)]


@pytest.mark.parametrize("sentences", WITH_A_NUMBER, ids=[" / ".join(s)[:60] for s in WITH_A_NUMBER])
def test_f0_55_a_sentence_with_a_number_is_never_shown(labs: Any, sentences: tuple[str, ...]) -> None:
    """F5.40 at O41: each of F0.55's planted sentences that holds a number is dropped, the
    tool's own numbers among them ("resolved was higher in 1 of 4 scenarios." is Prove's)."""
    from poisson_labs import words

    lab = labs(wording=list(sentences))
    comparison = lab.api.get(f"/comparisons/{q(lab.swap['name'])}").must_be(200).json
    body = wording(lab)
    assert body["sentence"] is None and body["checked"] is False
    assert words.guard_no_numbers(tuple(sentences), words.verdict(comparison)).shown is None
    assert not any(one in json.dumps(body) for one in sentences)


def test_f0_55_eleven_of_the_sixteen_planted_sentences_hold_a_number() -> None:
    assert len(PLANTED) == 16 and len(WITH_A_NUMBER) == 11


def test_f0_55_a_models_own_words_for_what_a_run_can_miss_are_never_shown(labs: Any) -> None:
    """The limit is the words layer's to state. A model that states one of its own is not shown."""
    said = "The run catches a change of 1 point or more at least 4 times in 5."
    lab = labs(wording=[said])
    body = wording(lab)
    assert body["sentence"] is None and body["checked"] is False and said not in json.dumps(body)


def test_f0_55_a_sentence_with_no_number_that_the_ban_passes_is_shown(labs: Any) -> None:
    """The ban drops numbers and nothing more: a sentence of the answer's own verdict word, with
    no number, is shown whole."""
    lab = labs(wording=["The verdict is higher."])
    body = wording(lab)
    assert body["sentence"] == "The verdict is higher." and body["checked"] is True


def test_f0_55_the_faithful_model_is_never_shown_under_the_ban(labs: Any) -> None:
    """F0.55 under the ban: the faithful stand-in copies the tool's own sentence, which holds
    numbers. The answer is what the ban says of it: `null`, with `checked` false."""
    from poisson_labs import words

    lab = labs("wording_faithful")
    comparison = lab.api.get(f"/comparisons/{q(lab.swap['name'])}").must_be(200).json
    body = wording(lab)
    said = tuple(lab.backend.wording.word(lab.backend.wording.requests[0]).sentences)
    assert any(re.search(r"\d", one) for one in said), "the tool's own sentence holds a number"
    guarded = words.guard_no_numbers(said, words.verdict(comparison))
    assert guarded.shown is None and guarded.reason == NO_NUMBER
    assert body["sentence"] is None and body["checked"] is False


def test_f0_55_holds_ot71(shared: Shared) -> None:
    """OT71 still holds. OT70 holds only as contract 1.2 amends it (see `f0_number_ban.py`)."""
    shared.holds("OT71")
