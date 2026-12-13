"""F5.11 to F5.15: the guard. A model's sentences are shown only when every
number, verdict word, bound and name in them is in the tool's output; otherwise the whole is
dropped, never repaired."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

import f5_sentences as planted
import f5_support as s
import f5_text as text


def _ids(cases: list[tuple[str, tuple[str, ...]]]) -> list[str]:
    return [f"{name}: {' / '.join(sentences)[:70]!r}" for name, sentences in cases]


# --- F5.11 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name,sentences", planted.FAIL[2], ids=_ids(planted.FAIL[2]))
def test_f5_11_a_number_the_tool_did_not_give_is_dropped(name: str, sentences: tuple[str, ...]) -> None:
    """F5.11, check 2: a sentence with a number that is not in `allowed`, or is there in
    another class, or is a sum, a difference, a ratio or a rounding of allowed numbers, is
    dropped, with check 2's reason. (It catches a guard that lets "worse in 2 scenarios" pass
    when the tool said 1.)"""
    s.dropped(sentences, planted.answer(name), 2)


def test_f5_11_points_are_not_percent() -> None:
    """F5.11: 16.9 points against 16.9 percent. A rate difference is points, never percent.
    (It catches a guard that lets "16.9%" pass against a limit of 16.9 points.)"""
    answer = planted.worse()
    for said in ("16.9 points", "16.9 pts", "16.9 percentage points"):
        s.passes((f"A change smaller than {said} would not show.",), answer)
    for said in ("16.9%", "16.9 %", "16.9 percent"):
        s.dropped((f"A change smaller than {said} would not show.",), answer, 2)
    percent = s.made("stats", "stats", ["87.5%"], tool="Prove", numbers=[("87.5", "percent")])
    s.passes(("The rate was 87.5%.",), percent)
    s.passes(("The rate was 87.5 percent.",), percent)
    s.dropped(("The rate was 87.5 points.",), percent, 2)
    s.dropped(("The rate was 87.5.",), percent, 2)


def test_f5_11_money_is_not_a_count() -> None:
    """F5.11: $2 against 2 conversations, both ways."""
    s.passes(("The cap is $2.00.",), planted.plan())
    s.dropped(("The plan simulates 2 conversations.",), planted.plan(), 2)
    s.passes(("2 conversations are done.",), planted.two_conversations())
    s.dropped(("It cost $2.",), planted.two_conversations(), 2)


def test_f5_11_a_count_may_be_a_count_a_seed_or_a_step_and_nothing_else() -> None:
    """F5.11, check 2: a count in a sentence may match a count, a seed or a step. It
    matches no other class."""
    for cls, passes in (("count", True), ("seed", True), ("step", True), ("points", False), ("percent", False), ("money", False), ("q", False)):
        answer = s.made("where", "ended", ["5"], tool="Trace", numbers=[("5", cls)])
        if passes:
            s.passes(("It is 5.",), answer)
        else:
            s.dropped(("It is 5.",), answer, 2)


def test_f5_11_a_number_word_is_a_number() -> None:
    """F5.11: a number word, and an ordinal, is checked as the number it names."""
    answer = planted.downstream()  # it holds 1, 2, 3, 24 and 31
    s.passes(("Three scenarios were checked, and one is reached.",), answer)
    s.passes(("The first scenario is reached and the third is not known.",), answer)
    for word in ("four", "five", "nine", "ten", "eleven", "twenty", "thirty", "ninety", "hundred", "thousand", "dozen"):
        s.dropped((f"It has {word} runs.",), answer, 2)
    for word in ("fourth", "fifth", "tenth"):
        s.dropped((f"The {word} scenario is reached.",), answer, 2)
    thirty = planted.downstream_too_few()  # it holds 30
    s.passes(("refund_request has thirty runs.",), thirty)
    s.dropped(("refund_request has forty runs.",), thirty, 2)


def test_f5_11_a_number_is_the_same_number_with_or_without_separators() -> None:
    """F5.11: digits with optional separators and decimals are one number."""
    answer = s.made("baseline", "baseline", ["cs-agents resolved 1,746 of 4,200 conversations."], tool="Prove", numbers=[("1,746", "count"), ("4,200", "count")], verdict_words=["resolved"])
    s.passes(("cs-agents resolved 1,746 of 4,200 conversations.",), answer)
    s.passes(("cs-agents resolved 1746 of 4200 conversations.",), answer)
    for wrong in ("1,747", "1.746", "746", "4,201"):
        s.dropped((f"cs-agents resolved {wrong} conversations.",), answer, 2)


def test_f5_11_nothing_is_allowed_that_an_answer_does_not_hold() -> None:
    """F5.11: with an empty allowed set, every number is one the tool did not give."""
    empty = s.made("lab", None, ["A line."], tool=None)
    s.passes(("The tool said little.",), empty)
    for sentence in ("It said 1 thing.", "It said one thing.", "It cost $0.", "It is 0%.", "It moved 0 points."):
        s.dropped((sentence,), empty, 2)


def test_f5_11_a_field_section_6_1_does_not_read_is_no_number_of_the_answers() -> None:
    """F5.11: the allowed numbers are those printed, and those in the fields the answer's kind
    reads. The downstream answer does not read F7's `reaching`: a sentence that quotes it is
    dropped."""
    result = s.answered(scenarios=[{"scenario": "refund_request", "outcome": "reached", "reason": None, "runs": 24, "reaching": 19}])
    answer = s.lab().downstream(result, label=planted.LABEL)
    s.passes(("refund_request has 24 runs.",), answer)
    s.dropped(("19 runs of refund_request reached it.",), answer, 2)


def test_f5_11_a_number_behind_and_n_more_is_allowed() -> None:
    """F5.11: a number in a field the downstream answer reads is allowed though its row was not
    printed: the ninth scenario's run count, and the count of names left over."""
    scenarios = [s.scenario(f"scenario_{i}", "reached", 100 + i) for i in range(12)]
    answer = s.lab().downstream(s.answered(scenarios=scenarios, left_out={"scenarios": 3}), label=planted.LABEL)
    assert "scenario_11" not in " ".join(s.said(answer))
    s.passes(("scenario_11 has 111 runs.",), answer)
    s.passes(("7 more scenarios are listed.",), answer)
    s.dropped(("scenario_11 has 112 runs.",), answer, 2)


# --- F5.12 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name,sentences", planted.FAIL[3], ids=_ids(planted.FAIL[3]))
def test_f5_12_a_verdict_word_the_answer_does_not_hold_is_dropped(name: str, sentences: tuple[str, ...]) -> None:
    """F5.12, check 3: every verdict word in a sentence is one of the answer's.
    (It catches a guard that lets "safer" pass on a `worse` answer.)"""
    s.dropped(sentences, planted.answer(name), 3)


@pytest.mark.parametrize("word", text.VERDICT_WORDS)
def test_f5_12_each_verdict_word_is_checked(word: str) -> None:
    """F5.12: each of the eighteen verdict words is dropped under an answer that does not
    hold it, and passes under one that does."""
    without = s.made("verdict", None, ["A line."], tool="Prove")
    holding = s.made("verdict", None, ["A line."], tool="Prove", verdict_words=[word])
    s.dropped((f"The word is {word} here.",), without, 3)
    s.passes((f"The word is {word} here.",), holding)


def test_f5_12_a_longer_verdict_word_is_not_its_shorter_one() -> None:
    """F5.12: `not resolved` is not `resolved`, `very sure` is not `sure`, and `no
    significant change` is the verdict phrase whole."""
    pairs = (("not resolved", "resolved"), ("very sure", "sure"), ("fairly sure", "sure"))
    for longer, shorter in pairs:
        only_shorter = s.made("verdict", None, ["A line."], tool="Prove", verdict_words=[shorter])
        only_longer = s.made("verdict", None, ["A line."], tool="Prove", verdict_words=[longer])
        s.dropped((f"It is {longer}.",), only_shorter, 3)
        s.passes((f"It is {longer}.",), only_longer)
        s.dropped((f"It is {shorter}.",), only_longer, 3)


def test_f5_12_f7s_outcome_words_are_allowed_only_where_the_lines_hold_them() -> None:
    """F5.12: F7's outcome words (`reached`, `not seen`, `not known`) are the answer's
    verdict words when they occur in its fixed lines, and only then."""
    assert s.allowed_of(planted.downstream())["verdict_words"] == {"reached", "not seen", "not known"}
    assert s.allowed_of(planted.off_the_map())["verdict_words"] == set()
    only_known = s.lab().downstream(
        s.answered(headline="What this file reaches is not known: it lies in no repo Poisson has been told about on this machine.", lines=[], changed=[], reaches=[], scenarios=[]),
        label=planted.LABEL,
    )
    assert s.allowed_of(only_known)["verdict_words"] == {"not known"}
    s.passes(("What it reaches is not known.",), only_known)
    s.dropped(("It is reached.",), only_known, 3)
    s.dropped(("It is not seen.",), only_known, 3)


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_12_the_verdict_words_of_every_downstream_answer(catalogue: s.Catalogue, name: str) -> None:
    """F5.12: on each of F7's answers, the verdict words are exactly F7's outcome words
    that occur in its sentences."""
    import re

    result = catalogue.answers[name]
    said = " ".join(s.sentences_of(result)).lower()
    expected = {word for word in ("reached", "not seen", "not known") if re.search(rf"(?<!\w){word}(?!\w)", said)}
    assert s.allowed_of(s.lab().downstream(result, label=planted.LABEL))["verdict_words"] == expected


@pytest.mark.parametrize("name,sentences", planted.FAIL[4], ids=_ids(planted.FAIL[4]))
def test_f5_12_a_bound_the_tool_did_not_give_is_dropped(name: str, sentences: tuple[str, ...]) -> None:
    """F5.12, check 4: a bound whose number is not an allowed bound's value, or whose
    comparison phrase is not one of that bound's directions, is dropped."""
    s.dropped(sentences, planted.answer(name), 4)


@pytest.mark.parametrize("phrase", text.BOUND_PHRASES)
def test_f5_12_a_limit_and_a_cap_each_take_their_own_directions(phrase: str) -> None:
    """F5.12: a limit may be said with `smaller than`, `under`, `below` or `less than`; a
    cap with `at most` or `up to`. Each of the fourteen comparison phrases, before a limit and
    before a cap."""
    limit = s.made("verdict", None, ["A line."], tool="Prove", numbers=[("16.9", "points")], bounds=[("16.9", "limit")])
    cap = s.made("plan", None, ["A line."], tool="Prove", numbers=[("2.00", "money")], bounds=[("2.00", "cap")])
    for answer, kind, said in ((limit, "limit", f"It is {phrase} 16.9 points."), (cap, "cap", f"It is {phrase} $2.00.")):
        if phrase in text.DIRECTIONS[kind]:
            s.passes((said,), answer)
        else:
            s.dropped((said,), answer, 4)


def test_f5_12_a_comparison_phrase_is_a_bound_only_before_a_number() -> None:
    """F5.12: a bound is a comparison phrase directly before a number. The same word
    elsewhere is a word."""
    answer = planted.downstream()
    s.passes(("The change is under review, and 1 scenario is reached.",), answer)
    s.passes(("Over time, 1 scenario is reached.",), answer)
    s.dropped(("Under 3 scenarios are reached.",), answer, 4)
    s.dropped(("Over 1 scenario is reached.",), answer, 4)


def test_f5_12_a_bounds_number_is_still_a_number() -> None:
    """F5.12: a bound's number is checked as a number first: one the tool did not give at all
    is dropped for check 2."""
    s.dropped(("A change smaller than 15.5 points would not show.",), planted.worse(), 2)
    s.dropped(("The plan costs at most $3.00.",), planted.plan(), 2)


# --- F5.13 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name,sentences", planted.FAIL[5], ids=_ids(planted.FAIL[5]))
def test_f5_13_an_approximation_is_dropped(name: str, sentences: tuple[str, ...]) -> None:
    """F5.13, check 5: no approximation, though the number beside it is the tool's."""
    s.dropped(sentences, planted.answer(name), 5)


@pytest.mark.parametrize("word", [word for word in text.APPROXIMATIONS if word not in ("~", "just over", "just under")])
def test_f5_13_each_approximation_is_dropped(word: str) -> None:
    """F5.13: each approximation word, before a number the answer holds."""
    s.dropped((f"refund_request has {word} 24 runs.",), planted.downstream(), 5)
    s.dropped((f"{word.capitalize()} 24 runs are recorded.",), planted.downstream(), 5)


def test_f5_13_just_over_and_just_under() -> None:
    """F5.13: `just under` before a limit said in a limit's direction is an
    approximation. `just over` holds `over`, which no bound may be said with, so it is dropped
    as a bound first."""
    s.passes(("It could not have seen a change under 16.9 points.",), planted.worse())
    s.dropped(("It could not have seen a change just under 16.9 points.",), planted.worse(), 5)
    s.dropped(("It could have seen a change just over 16.9 points.",), planted.worse(), 4)


@pytest.mark.parametrize("name,sentences", planted.FAIL[6], ids=_ids(planted.FAIL[6]))
def test_f5_13_a_quantifier_is_dropped(name: str, sentences: tuple[str, ...]) -> None:
    """F5.13, check 6: no quantifier. (It catches a guard that lets "all 8 scenarios" pass.)"""
    s.dropped(sentences, planted.answer(name), 6)


@pytest.mark.parametrize("word", [word for word in text.QUANTIFIERS if word not in ("no", "half of")])
def test_f5_13_each_quantifier_is_dropped(word: str) -> None:
    """F5.13: each quantifier."""
    s.dropped((f"It reaches {word} scenarios.",), planted.downstream(), 6)
    s.dropped((f"{word.capitalize()} scenarios are reached.",), planted.downstream(), 6)


def test_f5_13_no_inside_no_significant_change_is_not_a_quantifier() -> None:
    """F5.13, check 6: `no` before a noun is a quantifier; `no` inside `no significant
    change` is the verdict phrase."""
    s.passes(("8 scenarios showed no significant change.",), planted.no_change())
    s.passes(("No significant change was seen in 8 scenarios.",), s.made("verdict", None, ["A line."], tool="Prove", numbers=[("8", "count")], verdict_words=["no significant change"]))
    s.dropped(("No scenario moved.",), planted.no_change(), 6)
    s.dropped(("There was no change in 8 scenarios.",), planted.no_change(), 6)


def test_f5_13_most_inside_at_most_is_a_bounds_phrase() -> None:
    """F5.13: `at most` directly before a number is a bound's comparison phrase, not the
    quantifier `most`."""
    s.passes(("The plan costs at most $2.00.",), planted.plan())
    s.dropped(("Most of the $2.00 is spent.",), planted.plan(), 6)
    s.dropped(("The plan simulates at most 192 conversations.",), planted.plan(), 4)


@pytest.mark.parametrize("name,sentences", planted.FAIL[7], ids=_ids(planted.FAIL[7]))
def test_f5_13_a_name_the_tool_did_not_give_is_dropped(name: str, sentences: tuple[str, ...]) -> None:
    """F5.13, check 7: every name equals, case for case, a name in `allowed`. (It catches a
    guard that lets "`lost_baggage`" pass when the source has `lost_bag`.)"""
    s.dropped(sentences, planted.answer(name), 7)


@pytest.mark.parametrize("name,sentences", [case for case in planted.FAIL[8] if case not in planted.EARLIER], ids=_ids([case for case in planted.FAIL[8] if case not in planted.EARLIER]))
def test_f5_13_a_word_the_lab_does_not_use_is_dropped(name: str, sentences: tuple[str, ...]) -> None:
    """F5.13, check 8: none of the forbidden words and none of the judgement words. (It
    catches a guard that lets "the change regressed refunds" pass.)"""
    s.dropped(sentences, planted.answer(name), 8)


@pytest.mark.parametrize("word", sorted(text.FORBIDDEN) + list(text.JUDGEMENT_WORDS))
def test_f5_13_each_forbidden_and_each_judgement_word_is_dropped(word: str) -> None:
    """F5.13: each of the 24 forbidden words and the 19 judgement words, in lower
    case, capitalised and in capitals."""
    for said in (word, word.capitalize(), word.upper()):
        s.dropped((f"So it is {said} here.",), planted.worse(), 8)


def test_f5_13_a_word_is_forbidden_whole_and_not_inside_another() -> None:
    """F5.13: `safer` is a verdict word and holds `safe`; a forbidden word is
    matched whole."""
    s.passes(("2 of 8 scenarios got safer.",), planted.safer())
    s.dropped(("2 of 8 scenarios are safe.",), planted.safer(), 8)
    s.passes(("The change passes through 1 agent.",), planted.downstream())
    s.dropped(("1 scenario got a pass.",), planted.downstream(), 8)


def test_f5_13_significant_is_a_judgement_outside_the_verdict_phrase() -> None:
    """F5.13: `significant` is a judgement word outside `no significant change`."""
    s.passes(("The other 7 showed no significant change.",), planted.worse())
    s.dropped(("The other 7 showed a significant change.",), planted.worse(), 8)
    s.dropped(("The fall in irregular_ops is significant.",), planted.worse(), 8)


@pytest.mark.parametrize("name,sentences", planted.FAIL[1], ids=_ids(planted.FAIL[1]))
def test_f5_13_what_is_not_one_or_two_plain_sentences_is_dropped(name: str, sentences: tuple[str, ...]) -> None:
    """F5.13, check 1: more than two sentences, none, a sentence over 240 characters, a
    line break, a control character, Markdown or an escape sequence is dropped with check 1's
    reason, whatever else the sentences hold."""
    s.dropped(sentences, planted.answer(name), 1)


def test_f5_13_240_characters_pass_and_241_do_not() -> None:
    """F5.13, check 1: each sentence is at most 240 characters."""
    assert len(planted.LONGEST) == text.SENTENCE_CAP and len(planted._OVER) == text.SENTENCE_CAP + 1
    s.passes((planted.LONGEST,), planted.downstream())
    s.passes((planted.LONGEST, planted.LONGEST), planted.downstream())
    s.dropped((planted._OVER,), planted.downstream(), 1)


@pytest.mark.parametrize("name,sentences,check", planted.FIRST, ids=[f"{name}: {' / '.join(sentences)[:60]!r}" for name, sentences, _ in planted.FIRST])
def test_f5_13_the_reason_is_the_first_failing_checks(name: str, sentences: tuple[str, ...], check: int) -> None:
    """F5.13: when more than one check fails, the reason is the first failing check's, in the
    checks' order, over all the sentences. (It catches a guard that lets "about 17 points" pass
    because 17 rounds 16.9. It fails check 2, and "about 16.9 points" fails check 5.)"""
    s.dropped(sentences, planted.answer(name), check)


def test_f5_13_the_order_of_the_checks_on_one_sentence() -> None:
    """F5.13: one of check 8's planted sentences holds a number the tool did not give
    too, and is dropped for the number."""
    for (name, sentences), check in planted.EARLIER.items():
        s.dropped(sentences, planted.answer(name), check)


def test_f5_13_matching_is_on_normalised_text() -> None:
    """F5.13: matching is on lowercase, with Unicode normalised (NFKC) and curly quotes
    made straight, so a word or a number in another form is still checked."""
    answer = planted.downstream()
    s.dropped(("１７ scenarios are reached.",), answer, 2)
    s.passes(("３ scenarios were checked.",), answer)
    s.dropped(("Ａｌｌ 3 scenarios are reached.",), answer, 6)
    s.dropped(("Ａｂｏｕｔ 3 scenarios are reached.",), answer, 5)
    s.dropped(("You ｓｈｏｕｌｄ check 1 scenario.",), answer, 8)
    s.dropped(("“seat changes” is not seen.",), answer, 7)
    s.passes(("“refund_request” is reached.",), answer)


# --- F5.14 ------------------------------------------------------------------------------------------

DROPS = [(check, name, sentences) for check, cases in planted.FAIL.items() for name, sentences in cases[:4] if len(sentences) == 1 and (name, sentences) not in planted.EARLIER]


@pytest.mark.parametrize("check,name,sentences", DROPS, ids=[f"check {check}: {sentences[0][:50]!r}" for check, _, sentences in DROPS])
def test_f5_14_when_one_sentence_fails_the_whole_is_dropped(check: int, name: str, sentences: tuple[str, ...]) -> None:
    """F5.14: when any check fails, `shown` is `None`: a sentence that passes alone is dropped
    with the one that fails, whichever comes first. (It catches a guard that keeps the first of
    two sentences when the second fails.)"""
    answer = planted.answer(name)
    good = next(held[0] for held_name, held in planted.PASS if held_name == name and len(held) == 1)
    s.passes((good,), answer)
    for pair in ((good, sentences[0]), (sentences[0], good)):
        guarded = s.lab().guard(pair, answer)
        assert guarded.shown is None, f"part of the model's text was shown: {guarded.shown!r}"
        assert guarded.reason == text.REASONS[check]


def test_f5_14_nothing_of_a_dropped_sentence_survives() -> None:
    """F5.14: what the guard gives back for a dropped sentence holds none of its text: `shown`
    is `None`, and `reason` is one of the eight reasons and nothing more."""
    w = s.lab()
    answer = planted.downstream()
    for check, cases in planted.FAIL.items():
        for name, sentences in cases:
            guarded = w.guard(sentences, planted.answer(name))
            assert isinstance(guarded, w.Guarded)
            assert guarded.shown is None
            assert guarded.reason in text.REASONS.values(), guarded.reason
    guarded = w.guard(("refund_request is reached.", "`zqmarker_7f3a` and 987654 are not the tool's."), answer)
    assert guarded.shown is None
    assert "zqmarker" not in repr(guarded) and "987654" not in repr(guarded) and "refund_request" not in repr(guarded)
    if dataclasses.is_dataclass(guarded):
        assert {field.name for field in dataclasses.fields(guarded)} == {"shown", "reason"}


@pytest.mark.parametrize("name,sentences", planted.PASS, ids=_ids(planted.PASS))
def test_f5_14_when_all_pass_shown_is_the_sentences_exactly_as_given(name: str, sentences: tuple[str, ...]) -> None:
    """F5.14: when every check holds, `shown` is the sentences exactly as given, as a
    tuple, with no reason."""
    w = s.lab()
    for given in (sentences, list(sentences)):
        guarded = w.guard(given, planted.answer(name))
        assert guarded.shown == tuple(sentences) and isinstance(guarded.shown, tuple), guarded
        assert guarded.reason is None


def test_f5_14_a_shown_sentence_is_not_normalised() -> None:
    """F5.14: matching is on normalised text; what is shown is the model's own characters:
    its capitals, its curly quotes, its spaces."""
    answer = planted.downstream()
    given = ("  “refund_request”  IS Reached,  with ２４ runs.  ",)
    guarded = s.lab().guard(given, answer)
    assert guarded.shown == given and guarded.shown[0] is not None
    assert guarded.shown[0] == "  “refund_request”  IS Reached,  with ２４ runs.  "


def test_f5_14_the_guard_changes_nothing_it_is_given() -> None:
    """F5.14: the guard is pure: the answer and the sentences are as they were, and the
    same inputs give the same result."""
    w = s.lab()
    answer = planted.worse()
    before = s.view(answer)
    sentences = ["irregular_ops got worse.", "All 8 scenarios got worse."]
    first = w.guard(sentences, answer)
    second = w.guard(sentences, answer)
    assert (first.shown, first.reason) == (second.shown, second.reason) == (None, text.REASONS[6])
    assert sentences == ["irregular_ops got worse.", "All 8 scenarios got worse."]
    assert s.view(answer) == before


# --- F5.15 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name,sentences", planted.PASS, ids=_ids(planted.PASS))
def test_f5_15_sentences_built_only_from_allowed_tokens_pass(name: str, sentences: tuple[str, ...]) -> None:
    """F5.15: sentences built only from the answer's own numbers, verdict words, bounds and
    names pass, for each kind of answer and for one sentence and two."""
    s.passes(sentences, planted.answer(name))


def test_f5_15_the_planted_sentences_cover_each_kind_and_both_lengths() -> None:
    """F5.15: at least 20 sentences that must pass and ten for each check that must fail;
    each kind of answer has a passing answer of one sentence and of two."""
    assert len(planted.PASS) >= 20
    assert all(len(cases) >= 10 for cases in planted.FAIL.values()) and len(planted.FAIL) == 8
    kinds: dict[str, set[int]] = {}
    for name, sentences in planted.PASS:
        kinds.setdefault(planted.answer(name).kind, set()).add(len(sentences))
    for kind in ("downstream", "verdict", "where", "plan", "baseline", "stats"):
        assert kinds[kind] == {1, 2}, f"{kind}: sentences of {sorted(kinds.get(kind, ()))}"


def test_f5_15_words_match_whatever_their_case() -> None:
    """F5.15: matching is case-insensitive for words: a verdict word, a number word, a bound's
    phrase."""
    s.passes(("One scenario is Reached and one is NOT KNOWN.",), planted.downstream())
    s.passes(("REACHED is what refund_request is.",), planted.downstream())
    s.passes(("Irregular_ops is another name.",), s.with_names(planted.worse(), "Irregular_ops"))
    s.passes(("A change Smaller Than 16.9 Points would not show.",), planted.worse())
    s.passes(("WORSE is the verdict, and Prove is Sure.",), planted.worse())
    s.dropped(("SAFER is the verdict.",), planted.worse(), 3)
    s.dropped(("A change LARGER THAN 16.9 points would show.",), planted.worse(), 4)


def test_f5_15_names_match_case_for_case() -> None:
    """F5.15, check 7: matching is exact for names."""
    answer = planted.downstream()
    s.passes(("refund_request is reached.",), answer)
    s.passes(("`tool:lookup_flight` is one of 2 tools.",), answer)
    for wrong in ("Refund_request", "REFUND_REQUEST", "refund_Request", "refund-request_", "refund_request_"):
        s.dropped((f"`{wrong}` is reached.",), answer, 7)
    for wrong in ("Tool:lookup_flight", "tool:Lookup_flight", "tool:lookup_flight2"):
        s.dropped((f"{wrong} is one of 2 tools.",), answer, 7)


def test_f5_15_every_name_of_a_downstream_answer_is_allowed() -> None:
    """F5.15: the answer's names are every name in its rows and every name in the fields the
    downstream answer reads, shown or not: a part, a scenario, a name not on the map and its
    nearest names, a repo and path, and the ninth name of a list."""
    result = s.answered(
        scenarios=[s.scenario(f"scenario_{i}", "reached", 3) for i in range(12)],
        not_on_map=[s.off_map("billng", "billing_v2", "billing_v3")],
        unmatched=[s.path("platform:docs/notes.md")],
    )
    answer = s.lab().downstream(result, label=planted.LABEL)
    names = s.allowed_of(answer)["names"]
    assert set(s.names_of(result)) <= names
    for name in ("prompt:refunds-prompt", "agent:cs-agents", "tool:lookup_flight", "scenario_0", "scenario_11", "billng", "billing_v2", "billing_v3", "platform:docs/notes.md"):
        s.passes((f"`{name}` is in the answer.",), answer)
    s.passes(("scenario_11 is reached.", "platform:docs/notes.md matches 1 name."), answer)
    for name in ("scenario_12", "billing_v4", "platform:docs/other.md", "no_runs", "connected_part"):
        s.dropped((f"`{name}` is in the answer.",), answer, 7)


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_15_every_name_of_every_downstream_answer_is_allowed(catalogue: s.Catalogue, name: str) -> None:
    """F5.15: on each of F7's answers, every name in F7's lists is allowed, and a name
    that is not there is not."""
    result = catalogue.answers[name]
    answer = s.lab().downstream(result, label=planted.LABEL)
    assert set(s.names_of(result)) <= s.allowed_of(answer)["names"]
    for held in s.names_of(result):
        s.passes((f"`{held}` is in the answer.",), answer)
    s.dropped(("`zq_no_such_name` is in the answer.",), answer, 7)


def test_f5_15_the_label_is_an_allowed_name() -> None:
    """F5.15: the answer's label is an allowed name."""
    for label in ("prompts/refunds.md", "refunds-prompt", "prompts/refunds.md, as a file"):
        answer = s.lab().downstream(s.answered(), label=label)
        assert label in s.allowed_of(answer)["names"]
        s.passes((f"`{label}` is what was asked.",), answer)
    answer = s.lab().downstream(s.answered(), label="prompts/refunds.md")
    s.passes(("prompts/refunds.md reaches 1 agent and 2 tools.",), answer)
    s.dropped(("prompts/refund.md reaches 1 agent and 2 tools.",), answer, 7)


def test_f5_15_a_word_of_the_question_passes_once_the_caller_adds_it() -> None:
    """F5.15: every word of the question the developer typed is an allowed name. `guard` is
    not given the question: the caller adds its words to `answer.allowed.names`, and the guard
    reads them there."""
    answer = planted.downstream()
    said = ("refunds.md reaches 1 agent and 2 tools.",)
    s.dropped(said, answer, 7)
    asked = s.with_names(answer, *"what does refunds.md reach?".split())
    s.passes(said, asked)
    assert s.view(asked)["lines"] == s.view(answer)["lines"]
    s.dropped(("refund.md reaches 1 agent and 2 tools.",), asked, 7)


def test_f5_15_allowed_has_the_four_fields() -> None:
    """F5.15: `Allowed` holds `numbers` (each the number as printed, without `$` or a unit,
    and its class), `verdict_words`, `bounds` (each the number as printed and `limit` or `cap`)
    and `names`. The guard reads the answer's allowed set and nothing else
    of the answer."""
    w = s.lab()
    allowed = w.Allowed(numbers=(("16.9", "points"),), verdict_words=("worse",), bounds=(("16.9", "limit"),), names=("irregular_ops",))
    for field in text.ALLOWED_FIELDS:
        assert hasattr(allowed, field)
    of_downstream = planted.downstream().allowed
    assert isinstance(of_downstream, w.Allowed)
    for number, cls in of_downstream.numbers:
        assert isinstance(number, str) and cls in text.CLASSES
    assert tuple(of_downstream.bounds) == ()
    # The same allowed set under another kind, word and lines: the guard decides the same.
    said = ("irregular_ops got worse.", "A change under 16.9 points would not show.")
    for kind, word, lines in (("verdict", "worse", ["A line."]), ("lab", None, []), ("downstream", "downstream", ["Another line with 99 in it, and safer."])):
        answer: Any = w.Answer(kind=kind, word=word, label=None, lines=tuple(w.Line(text=line, tool=None) for line in lines), rows=(), next=None, open=None, more=None, ran=None, allowed=allowed)
        s.passes(said, answer)
        s.dropped(("irregular_ops got safer.",), answer, 3)
        s.dropped(("It has 99.",), answer, 2)
