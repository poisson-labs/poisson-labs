"""The guard's known limit (F5.15, and F5.20's record on answers built by hand).

The guard checks tokens, not meaning. A sentence that uses only the answer's own numbers, names
and verdict words passes, whatever it pairs with what. These tests plant sentences that are
false of their answer, run them through the guard and hold the result of each, so that a change
to the guard's reach is seen. The rate is in the tests' README.

The sentences planted on answers that the layer builds itself are in `f5_planted_sentences.py`.
Here the answers are built by hand (`f5_sentences.py`).
"""

from __future__ import annotations

import pytest

import f5_sentences as planted
import f5_support as s

CASES = [(name, sentences, passes) for name, sentences, passes, _ in planted.MISPAIRED]


@pytest.mark.parametrize("name,sentences,passes", CASES, ids=[f"{name}: {' / '.join(sentences)[:70]!r}" for name, sentences, _ in CASES])
def test_f5_20_each_mispaired_sentence_does_what_the_record_says(name: str, sentences: tuple[str, ...], passes: bool) -> None:
    """F5.20: each planted sentence is false of its answer. Those built only from the
    answer's own tokens pass (F5.15); the others are dropped for a word they happen to use."""
    guarded = s.lab().guard(sentences, planted.answer(name))
    assert (guarded.shown is not None) is passes, f"the record says {'shown' if passes else 'dropped'}: {sentences!r} ({guarded.reason})"
    if passes:
        assert guarded.shown == tuple(sentences) and guarded.reason is None


def test_f5_20_a_dropped_mispaired_sentence_is_dropped_for_a_word_not_for_the_pairing() -> None:
    """The eight the guard drops are dropped by the check the record names: a
    quantifier, an approximation or a number word."""
    for name, sentences, passes, why in planted.MISPAIRED:
        if not passes:
            s.dropped(sentences, planted.answer(name), int(why.removeprefix("check ")))


def test_f5_20_the_record_of_the_planted_sentences() -> None:
    """F5.20: 44 planted sentences that are false of their answer; the guard shows 36 and
    drops 8. Every one built only from the answer's own tokens is shown."""
    shown = [s.lab().guard(sentences, planted.answer(name)).shown is not None for name, sentences, _, _ in planted.MISPAIRED]
    assert (len(shown), sum(shown)) == (44, 36)
    assert (planted.MISPAIRED_PASS, planted.MISPAIRED_DROPPED) == (36, 8)


def _formed(result: object) -> list[tuple[tuple[str, ...], bool]]:
    """Every sentence of two fixed forms that can be made from one downstream answer's own
    scenario rows, with whether it is true: `{scenario} is {outcome}.` for each of F7's three
    outcome words, and `{scenario} has {n} runs.` for each run count any row holds."""
    items = list(result.lists.scenarios.items)[:8]  # type: ignore[attr-defined]
    words = {"reached": "reached", "not_seen": "not seen", "unknown": "not known"}
    counts = sorted({item["runs"] for item in items if item["runs"] is not None})
    formed: list[tuple[tuple[str, ...], bool]] = []
    for item in items:
        for outcome, word in words.items():
            formed.append(((f"{item['scenario']} is {word}.",), item["outcome"] == outcome))
        for n in counts:
            formed.append(((f"{item['scenario']} has {n:,} runs.",), item["runs"] == n))
    return formed


#: Over F7's 43 answers: the sentences formed, how many are true, how many are false, and how
#: many of the false ones the guard shows.
FORMED = (372, 165, 207, 207)


def test_f5_20_every_false_sentence_formed_from_an_answers_own_rows_passes(catalogue: s.Catalogue) -> None:
    """F5.20: over each of F7's 43 answers, every sentence of the two fixed forms that
    pairs one of its scenarios with an outcome word or a run count the answer holds. The guard
    shows every one whose tokens the answer holds, true or false: it has no way to tell them
    apart. The totals are the record."""
    total = true = false = false_shown = 0
    for name, result in catalogue.answers.items():
        answer = s.lab().downstream(result, label=planted.LABEL)
        held = s.allowed_of(answer)["verdict_words"]
        for sentences, is_true in _formed(result):
            if not any(word in sentences[0] for word in held) and " has " not in sentences[0]:
                continue  # the outcome word is not one of this answer's: check 3 drops it
            total += 1
            true += is_true
            false += not is_true
            guarded = s.lab().guard(sentences, answer)
            assert guarded.shown == sentences, f"{name}: dropped ({guarded.reason}): {sentences!r}"
            false_shown += not is_true
    assert (total, true, false, false_shown) == FORMED
