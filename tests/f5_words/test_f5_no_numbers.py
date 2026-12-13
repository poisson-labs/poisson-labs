"""The ban on numbers in a model's sentence (F5.40).

`guard(sentences, answer)` stays as its own tests hold it: it shows a sentence that uses the tool's
own numbers, and the shared OT70 needs a faithful copy of Prove's sentence, which holds numbers, to
be shown. The ban is a second, stricter function beside it, `guard_no_numbers(sentences, answer)`,
which the chat and the server's O41 call:

- the same eight checks in the same order, but check 2 is "no number": a sentence holding any number
  (the guard's number token: digits, with or without `$`, `%` or `pts`; a number word; an ordinal)
  is dropped whole, whatever its class and whether or not the tool gave it;
- check 2's reason is `it held a number`;
- a name holding digits (`seed03`, `base-7`, `scenario_11`) is still a name, not a number;
- every bound holds a number, so check 4 is reached by no sentence.

A name beside the wrong verdict word still passes: the ban does not answer that, and the last
test here holds the record of it.
"""

from __future__ import annotations

from typing import Any

import pytest

import f5_sentences as planted
import f5_support as s
import f5_text as text

NUMBER = "it held a number"

#: The planted passing sentences that hold no number: these six still pass. The other 29 hold
#: one, and are dropped.
NO_NUMBER = [
    ("downstream", ("lost_bag is not known.",)),
    ("downstream", ("`prompt:refunds-prompt` reaches `tool:lookup_flight` and `tool:quote_refund`.",)),
    ("downstream", ('"prompts/refunds.md, as a file" is what was asked.',)),
    ("downstream", ("'lost_bag' is not known.", "“refund_request” is reached.")),
    ("worse", ("irregular_ops got worse.",)),
    ("safer", ("lost_bag and seat_change got safer.", "Prove is very sure of lost_bag and fairly sure of seat_change.")),
]
WITH_NUMBER = [case for case in planted.PASS if case not in NO_NUMBER]


def strict(sentences: Any, answer: Any) -> Any:
    return s.lab().guard_no_numbers(sentences, answer)


def shown(sentences: tuple[str, ...], answer: Any) -> None:
    guarded = strict(sentences, answer)
    assert guarded.shown == tuple(sentences), f"dropped ({guarded.reason}): {sentences!r}"
    assert guarded.reason is None


def dropped(sentences: tuple[str, ...], answer: Any, reason: str = NUMBER) -> None:
    guarded = strict(sentences, answer)
    assert guarded.shown is None, f"shown: {sentences!r}"
    assert guarded.reason == reason, f"{sentences!r}: the reason is {guarded.reason!r}"


def _ids(cases: list[tuple[str, tuple[str, ...]]]) -> list[str]:
    return [f"{name}: {' / '.join(sentences)[:70]!r}" for name, sentences in cases]


def test_f5_40_the_lists_cover_every_frozen_passing_sentence() -> None:
    """The harness: the 35 planted passing sentences are the 6 with no number and the 29 with
    one."""
    assert all(case in planted.PASS for case in NO_NUMBER)
    assert (len(planted.PASS), len(NO_NUMBER), len(WITH_NUMBER)) == (35, 6, 29)


@pytest.mark.parametrize("name,sentences", WITH_NUMBER, ids=_ids(WITH_NUMBER))
def test_f5_40_a_sentence_with_a_number_the_tool_gave_is_dropped(name: str, sentences: tuple[str, ...]) -> None:
    """F5.40: each planted sentence that passes `guard` with the tool's own numbers is dropped whole
    by `guard_no_numbers`, with the reason `it held a number`. `guard` itself still shows it."""
    answer = planted.answer(name)
    s.passes(sentences, answer)
    dropped(sentences, answer)


@pytest.mark.parametrize("name,sentences", NO_NUMBER, ids=_ids(NO_NUMBER))
def test_f5_40_a_sentence_with_no_number_still_passes(name: str, sentences: tuple[str, ...]) -> None:
    """F5.40: a sentence of names and verdict words alone is shown, exactly as given, as a
    tuple, with no reason."""
    w = s.lab()
    for given in (sentences, list(sentences)):
        guarded = w.guard_no_numbers(given, planted.answer(name))
        assert isinstance(guarded, w.Guarded)
        assert guarded.shown == tuple(sentences) and isinstance(guarded.shown, tuple)
        assert guarded.reason is None


FORMS = {
    "digits": "It has 24 runs.",
    "digits with a separator": "It has 1,746 runs.",
    "a decimal": "It moved 16.9 points.",
    "a decimal with no digit before it": "It is .5 of it.",
    "money": "It cost $1.63.",
    "a percentage": "It is 16.9% of them.",
    "a percentage in a word": "It is 16.9 percent of them.",
    "points": "A change of 16.9 pts shows.",
    "zero": "It has 0 runs.",
    "full-width digits": "It has ２４ runs.",
    "a number after a tilde": "It has ~24 runs.",
    "a bound in a limit's direction": "A change under 16.9 points would not show.",
    "a bound in a cap's direction": "It costs at most $2.00.",
    "a seed": "Seed 03 is worth opening.",
    "a step": "They ended at step 4.",
}


@pytest.mark.parametrize("sentence", FORMS.values(), ids=FORMS.keys())
def test_f5_40_every_form_of_number_is_dropped_given_or_not(sentence: str) -> None:
    """F5.40: digits in each form, of each class, are a number. The sentence is dropped under an
    answer that holds the number in that class, and under one that holds nothing."""
    holding = s.made(
        "verdict",
        None,
        ["A line."],
        tool="Prove",
        numbers=[("24", "count"), ("1,746", "count"), ("16.9", "points"), ("16.9", "percent"), ("0.5", "count"), ("1.63", "money"), ("2.00", "money"), ("0", "count"), ("03", "seed"), ("4", "step")],
        bounds=[("16.9", "limit"), ("2.00", "cap")],
    )
    empty = s.made("lab", None, ["A line."], tool=None)
    dropped((sentence,), holding)
    dropped((sentence,), empty)


@pytest.mark.parametrize("word", text.NUMBER_WORDS + text.ORDINALS)
def test_f5_40_a_number_word_and_an_ordinal_are_numbers(word: str) -> None:
    """F5.40: each number word and each ordinal is a number, in lower case, capitalised and in
    capitals, though the answer holds the number it names."""
    answer = planted.downstream()  # it holds 1, 2, 3, 24 and 31
    for said in (word, word.capitalize(), word.upper()):
        dropped((f"It is {said} here.",), answer)


def test_f5_40_a_name_holding_digits_is_not_a_number() -> None:
    """F5.40: the digits inside a name are the name's. A name the answer holds passes, in
    backticks, in quotes and bare; a name it does not hold is dropped for the name (check 7)."""
    scenarios = [s.scenario(f"scenario_{i}", "reached", 3) for i in range(12)]
    answer = s.with_names(s.lab().downstream(s.answered(scenarios=scenarios), label="base-7, as a part"), "seed03", "base-7", "#3")
    shown(("scenario_11 is reached.",), answer)
    shown(("`scenario_0` is reached.", "seed03 and base-7 are names."), answer)
    shown(('"base-7, as a part" is what was asked.',), answer)
    shown(("#3 is a name too.",), answer)
    dropped(("scenario_12 is reached.",), answer, text.REASONS[7])
    dropped(("seed04 is reached.",), answer, text.REASONS[7])
    dropped(("scenario_11 has 3 runs.",), answer)


def test_f5_40_the_number_is_check_2_in_the_order_of_the_checks() -> None:
    """F5.40: the ban stands where check 2 stands. What is not one or two plain sentences is dropped
    for that first; a number is dropped before a verdict word, a bound, an approximation, a
    quantifier, a name or a word the lab does not use."""
    answer = planted.worse()
    dropped(("**1 scenario** got worse.",), answer, text.REASONS[1])
    dropped(("1 scenario got worse.\nThat is it.",), answer, text.REASONS[1])
    dropped(("One.", "Two.", "Three."), answer, text.REASONS[1])
    dropped(("1 scenario got safer.",), answer)  # check 3 too
    dropped(("A change larger than 16.9 points would show.",), answer)  # check 4 too
    dropped(("About 8 scenarios got worse.",), answer)  # check 5 too
    dropped(("All 8 scenarios got worse.",), answer)  # check 6 too
    dropped(("`no_such_name` got worse in 1 scenario.",), answer)  # check 7 too
    dropped(("You should look at 1 scenario.",), answer)  # check 8 too
    dropped(("Resolved fell by half in lost_bag.",), answer)  # a number word, and a quantifier's


def test_f5_40_the_other_checks_stand_as_they_were() -> None:
    """F5.40: with no number in the sentence, each other check drops what it dropped, with its
    own reason."""
    worse, downstream = planted.worse(), planted.downstream()
    dropped(("irregular_ops got safer.",), worse, text.REASONS[3])
    dropped(("Some scenarios are reached.",), downstream, text.REASONS[5])
    dropped(("Every scenario is reached.",), downstream, text.REASONS[6])
    dropped(("No scenario is reached.",), downstream, text.REASONS[6])
    dropped(("`lost_baggage` is not known.",), downstream, text.REASONS[7])
    dropped(("The change regressed refunds.",), worse, text.REASONS[8])
    dropped(("The fall in irregular_ops is significant.",), worse, text.REASONS[8])
    shown(("The others showed no significant change.",), worse)


ALL_FAILS = [(check, name, sentences) for check, cases in planted.FAIL.items() for name, sentences in cases]


@pytest.mark.parametrize("check,name,sentences", ALL_FAILS, ids=[f"check {check}: {name}: {' / '.join(sentences)[:50]!r}" for check, name, sentences in ALL_FAILS])
def test_f5_40_nothing_guard_drops_is_shown(check: int, name: str, sentences: tuple[str, ...]) -> None:
    """F5.40: every planted sentence `guard` drops is dropped by `guard_no_numbers` too. The
    reason is the same, or it is `it held a number` where the ban comes first. Check 1's reason
    never changes, and no sentence is dropped for a bound (check 4)."""
    answer = planted.answer(name)
    loose = s.lab().guard(sentences, answer)
    guarded = strict(sentences, answer)
    assert loose.shown is None and guarded.shown is None
    assert guarded.reason in (NUMBER, loose.reason)
    if loose.reason == text.REASONS[1]:
        assert guarded.reason == text.REASONS[1]
    if loose.reason in (text.REASONS[2], text.REASONS[4]):
        assert guarded.reason == NUMBER
    assert guarded.reason not in (text.REASONS[2], text.REASONS[4])


def test_f5_40_when_one_sentence_holds_a_number_the_whole_is_dropped() -> None:
    """F5.40: a sentence that passes alone is dropped with one that holds a number, whichever comes
    first, and nothing of either survives."""
    w = s.lab()
    answer = planted.downstream()
    good, numbered = "refund_request is reached.", "seat_change has 31 runs."
    shown((good,), answer)
    for pair in ((good, numbered), (numbered, good)):
        guarded = w.guard_no_numbers(pair, answer)
        assert (guarded.shown, guarded.reason) == (None, NUMBER)
        assert "31" not in repr(guarded) and "refund_request" not in repr(guarded)


def test_f5_40_the_guards_note_for_a_number() -> None:
    """F5.40: the guard's note takes the reason as it is given back: `the model's sentence was left
    out: it held a number.`"""
    w = s.lab()
    guarded = w.guard_no_numbers(("refund_request has 24 runs.",), planted.downstream())
    assert guarded.reason == NUMBER
    assert w.lab_line("guard_note", reason=guarded.reason) == "the model's sentence was left out: it held a number."
    assert s.forbidden_in(w.lab_line("guard_note", reason=guarded.reason)) == []


def test_f5_40_the_ban_reads_no_number_and_no_bound_of_the_answer() -> None:
    """F5.40: `Allowed`'s four fields are kept and filled as before; the ban reads neither `numbers`
    nor `bounds`. The same sentences get the same result with those two fields emptied."""
    import dataclasses

    answer = planted.worse()
    bare = dataclasses.replace(answer, allowed=dataclasses.replace(answer.allowed, numbers=(), bounds=()))
    for sentences in (("irregular_ops got worse.",), ("1 of 8 scenarios got worse.",), ("A change under 16.9 points would not show.",), ("irregular_ops got safer.",)):
        first, second = strict(sentences, answer), strict(sentences, bare)
        assert (first.shown, first.reason) == (second.shown, second.reason)
    assert s.allowed_of(answer)["numbers"] and s.allowed_of(planted.downstream())["numbers"]


def test_f5_40_guard_is_as_it_was() -> None:
    """The ban is built beside the guard, not into it: `guard` still shows a sentence with the
    tool's own number, and still drops a number the tool did not give under check 2."""
    answer = planted.downstream()
    s.passes(("refund_request is reached with 24 runs.",), answer)
    s.dropped(("refund_request has 25 runs.",), answer, 2)
    dropped(("refund_request is reached with 24 runs.",), answer)
    dropped(("refund_request has 25 runs.",), answer)


def test_f5_40_the_ban_is_pure_and_changes_nothing_it_is_given() -> None:
    """F5.3, for `guard_no_numbers`: no clock, no file, no network; the same inputs give the
    same result; the answer and the sentences are as they were."""
    answer = planted.worse()
    before = s.view(answer)
    sentences = ["irregular_ops got worse.", "1 of 8 scenarios got worse."]

    def call() -> tuple[Any, Any]:
        guarded = strict(sentences, answer)
        return guarded.shown, guarded.reason

    first = call()
    with s.closed():
        second = call()
        third = call()
    assert first == second == third == (None, NUMBER)
    assert sentences == ["irregular_ops got worse.", "1 of 8 scenarios got worse."] and s.view(answer) == before


#: The ten mispaired sentences that hold no number: the ban does not stop them. Each is false
#: of its answer.
STILL_SHOWN = [
    ("downstream", ("seat_change is reached.",)),
    ("downstream", ("refund_request is not seen.",)),
    ("downstream", ("refund_request is not known.", "lost_bag is reached.")),
    ("worse", ("lost_bag got worse.",)),
    ("worse", ("irregular_ops is unchanged.",)),
    ("worse", ("Prove is sure of seat_change.",)),
    ("safer", ("Prove is very sure of seat_change and fairly sure of lost_bag.",)),
    ("safer", ("irregular_ops got safer.",)),
    ("downstream", ("refund_request is not reached.",)),
    ("worse", ("irregular_ops did not get worse.",)),
]


def test_f5_40_the_record_of_the_mispaired_sentences_under_the_ban() -> None:
    """The guard's known limit under the ban: of the 44 planted sentences that are false of their
    answer, `guard` shows 36 and `guard_no_numbers` shows 10: it drops the 26 that hold a number,
    each with `it held a number`, and the 8 `guard` drops stay dropped. The 10 it shows pair a name
    with another name's verdict or outcome word, or deny what the tool said."""
    still, stopped, already = [], [], []
    for name, sentences, passes, _why in planted.MISPAIRED:
        guarded = strict(sentences, planted.answer(name))
        if guarded.shown is not None:
            assert passes and guarded.shown == tuple(sentences)
            still.append((name, sentences))
        elif passes:
            assert guarded.reason == NUMBER, (sentences, guarded.reason)
            stopped.append((name, sentences))
        else:
            already.append((name, sentences))
    assert (len(still), len(stopped), len(already)) == (10, 26, 8)
    assert sorted(still) == sorted(STILL_SHOWN)


def test_f5_40_sentences_formed_from_an_answers_own_rows(catalogue: s.Catalogue) -> None:
    """The guard's known limit under the ban, over F7's 43 answers: every `{scenario} has {n} runs.`
    formed from an answer's own rows is dropped for its number, true or false; every `{scenario} is
    {outcome}.` gets what `guard` gives it, so a false one whose outcome word the answer holds is
    still shown."""
    w = s.lab()
    words = {"reached": "reached", "not_seen": "not seen", "unknown": "not known"}
    runs = outcomes = false_shown = 0
    for result in catalogue.answers.values():
        answer = w.downstream(result, label=planted.LABEL)
        items = list(result.lists.scenarios.items)[:8]
        counts = sorted({item["runs"] for item in items if item["runs"] is not None})
        for item in items:
            for n in counts:
                dropped((f"{item['scenario']} has {n:,} runs.",), answer)
                runs += 1
            for outcome, word in words.items():
                sentence = (f"{item['scenario']} is {word}.",)
                loose, guarded = w.guard(sentence, answer), strict(sentence, answer)
                assert (guarded.shown, guarded.reason) == (loose.shown, loose.reason)
                outcomes += 1
                false_shown += guarded.shown is not None and item["outcome"] != outcome
    assert runs > 0 and outcomes > 0
    # The record: 186 false outcome sentences pass the guard, and the ban stops none.
    assert false_shown == 186
