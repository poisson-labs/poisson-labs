"""The guard that allows no number, the teaching notes, and WORD's text.

F5.20, F5.40, F5.41, F5.42 and F8.27.

Two functions stand side by side: `guard`, which allows the tool's own numbers, and
`guard_no_numbers`, which drops any sentence holding a number and which the chat and the local
server's O41 call. `guard`'s own tests are in `test_f5_guard.py`, and the ban's in
`test_f5_no_numbers.py` (among them each of `guard`'s passing sentences that holds a number, now
dropped). These add the answers of `verdict()`, `where()`, `systems()` and `evidence()`, the
phrases an answer's own lines hold, Trace's two phrases, and words joined by a mark.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t
import f5_planted_sentences as planted
import f5_support as s
import f5_text as text

SCENARIO = "refund_request"


def answers() -> dict[str, Any]:
    """The four answers the planted sentences are false of."""
    lab = t.lab()
    before, after = d.worse_rows()
    held = d.comparison(d.worse_diff(), started=d.started("person", "cli"))
    item = d.item(SCENARIO, 4, 105, kinds=("llm", "tool", "tool"))
    return {
        "verdict": lab.verdict(held),
        "where": lab.where(d.worse_where(timings_of=item), comparison=held, chosen="worse",
                           worth={"row": after[4], "pair": d.pair(before[4], after[4])}, scenario=SCENARIO),
        "systems": lab.systems(d.systems(
            d.system("cs-agents", "measured", verdict="worse", changed_parts=["a", "b"], behind=3), d.system("returns", "set_up"),
            d.system("billing", "baseline", changed_parts=["m"], behind=1), d.system("claims", "measured", verdict=None))),
        "evidence": lab.evidence(d.pairs(before, after), scenario=SCENARIO, comparison=held),
    }


def _dropped(sentences: tuple[str, ...], answer: Any, check: int | None = None) -> None:
    guarded = t.lab().guard_no_numbers(sentences, answer)
    assert guarded.shown is None, f"shown: {sentences!r}"
    if check is not None:
        reason = t.NO_NUMBER if check == 2 else text.REASONS[check]
        assert guarded.reason == reason, f"{sentences!r}: the reason is {guarded.reason!r}, not check {check}'s"


def _shown(sentences: tuple[str, ...], answer: Any) -> None:
    guarded = t.lab().guard_no_numbers(sentences, answer)
    assert guarded.shown == tuple(sentences) and guarded.reason is None, f"dropped ({guarded.reason}): {sentences!r}"


# --- F5.20 ------------------------------------------------------------------------------------------

CASES = [(kind, sentences, check) for kind, held in planted.PLANTED.items() for sentences, check in held]
_NUMBER = re.compile(r"\d|\b(" + "|".join(text.NUMBER_WORDS + text.ORDINALS) + r")\b", re.I)


@pytest.mark.parametrize(("kind", "sentences", "check"), CASES, ids=[f"{kind}: {' / '.join(sentences)[:70]!r}" for kind, sentences, _ in CASES])
def test_f5_20_each_planted_sentence_does_what_the_record_says(kind: str, sentences: tuple[str, ...], check: int | None) -> None:
    """F5.20: each planted sentence is false of its answer. The guard shows it whole, or
    drops it whole for the check the record names."""
    answer = answers()[kind]
    if check is None:
        _shown(sentences, answer)
    else:
        _dropped(sentences, answer, check)


def test_f5_20_at_least_twenty_on_each_of_the_four_answers() -> None:
    """F5.20: at least 20 on each of the `verdict()`, `where()`, `systems()` and `evidence()`
    answers."""
    assert set(planted.PLANTED) == {"verdict", "where", "systems", "evidence"}
    assert all(len(held) >= 20 for held in planted.PLANTED.values())
    assert all(len({sentences for sentences, _ in held}) == len(held) for held in planted.PLANTED.values())


def test_f5_20_every_planted_sentence_with_a_number_is_dropped_with_check_2s_reason() -> None:
    """F5.20: the record holds that every planted sentence with a number is dropped with check
    2's reason. A number here is a digit standing clear of a name, a number word or an ordinal."""
    held = answers()
    with_a_number = 0
    for kind, sentences, check in CASES:
        if any(_NUMBER.search(re.sub(r"[A-Za-z_]\w*\d\w*|#\d+", "", one)) for one in sentences):
            with_a_number += 1
            assert check == 2, sentences
            guarded = t.lab().guard_no_numbers(sentences, held[kind])
            assert guarded.shown is None and guarded.reason == t.NO_NUMBER
        else:
            assert check != 2, sentences
    assert with_a_number == 48


def test_f5_20_the_record_of_the_planted_sentences() -> None:
    """F5.20: the guard's known limit, asserted so that a change to the guard's reach
    is seen. 92 planted; 38 shown, none of them holding a number: 11 of 24 on the verdict, 11 of
    24 on where, 7 of 22 on the systems, 9 of 22 on the evidence."""
    held = answers()
    lab = t.lab()
    made = {kind: (len(sentences), sum(lab.guard_no_numbers(one, held[kind]).shown is not None for one, _ in sentences))
            for kind, sentences in planted.PLANTED.items()}
    assert made == planted.RECORD == {"verdict": (24, 11), "where": (24, 11), "systems": (22, 7), "evidence": (22, 9)}
    assert (sum(n for n, _ in made.values()), sum(k for _, k in made.values())) == (92, 38)


# --- F5.40 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["verdict", "where", "systems", "evidence"])
def test_f5_40_a_sentence_with_any_number_is_dropped_tool_given_or_not(kind: str) -> None:
    """F5.40: a worded sentence holding any number, of any class, tool-given or not, is
    dropped with the reason `it held a number`, on each of the four kinds of answer: every number
    the answer's own lines print, and one they do not. (It catches "13 of 24" passed because the
    numbers are the tool's.)"""
    answer = answers()[kind]
    lab = t.lab()
    printed = sorted({found for line in t.said(answer) for found in re.findall(r"(?<![\w#.])\d[\d,]*(?:\.\d+)?(?![\w.]*\d)", line)})
    assert printed, "the answer's own lines print numbers"
    for number in (*printed, "7919"):
        for sentence in (f"It was {number}.", f"The figure is {number} points.", f"It cost ${number}.", f"{number}% of them."):
            guarded = lab.guard_no_numbers((sentence,), answer)
            assert guarded.shown is None and guarded.reason == t.NO_NUMBER, sentence
    for word in ("one", "twelve", "twenty", "hundred", "half", "twice", "dozen", "first", "third"):
        guarded = lab.guard_no_numbers((f"It moved in {word} of them.",), answer)
        assert guarded.shown is None and guarded.reason == t.NO_NUMBER, word


def test_f5_40_a_name_holding_digits_is_not_a_number() -> None:
    """F5.40: `seed03`, `base-7` and `scenario_11` are names; a name the answer holds passes."""
    lab = t.lab()
    prove = d.diff("worse", d.panel("resolved", [
        d.cell("scenario_11", "worse", before=(11, 12), after=(4, 12), q=0.0004), d.cell("base-7"), d.cell("seed03")]))
    answer = lab.verdict(d.comparison(prove))
    _shown(("scenario_11 got worse.",), answer)
    _shown(("base-7 and seed03 showed no significant change.",), answer)
    _dropped(("scenario_12 got worse.",), answer, 7)
    _dropped(("scenario_11 got worse in 11 conversations.",), answer, 2)


def test_f5_40_the_guards_note_for_a_number() -> None:
    """F5.40: F5.9's guard's-note row for check 2 reads "the model's sentence was left out:
    it held a number." under the ban."""
    lab = t.lab()
    guarded = lab.guard_no_numbers(("11 of 12 resolved.",), answers()["verdict"])
    assert lab.lab_line("guard_note", reason=guarded.reason) == "the model's sentence was left out: it held a number."


def test_f5_40_guard_itself_is_as_stage_2_froze_it() -> None:
    """F5.40: `guard` still passes a sentence that uses the tool's own numbers, and drops a
    number the tool did not give with check 2's own reason. The ban is beside it, not in it."""
    lab = t.lab()
    answer = answers()["verdict"]
    assert lab.guard(("refund_request fell from 11 of 12 to 4 of 12.",), answer).shown is not None
    assert lab.guard(("refund_request fell to 5 of 12.",), answer).reason == text.REASONS[2]
    assert lab.guard_no_numbers(("refund_request fell from 11 of 12 to 4 of 12.",), answer).reason == t.NO_NUMBER


def test_f5_40_the_ban_reads_no_number_and_no_bound_of_the_answer() -> None:
    """F5.40: `Allowed`'s four fields are kept and filled; the ban reads neither `numbers`
    nor `bounds`."""
    import dataclasses

    lab = t.lab()
    answer = answers()["verdict"]
    assert [f.name for f in dataclasses.fields(answer.allowed)] == list(text.ALLOWED_FIELDS)
    assert answer.allowed.numbers and answer.allowed.verdict_words and answer.allowed.names
    emptied = dataclasses.replace(answer, allowed=dataclasses.replace(answer.allowed, numbers=(), bounds=()))
    for sentences, _ in planted.PLANTED["verdict"]:
        assert lab.guard_no_numbers(sentences, emptied) == lab.guard_no_numbers(sentences, answer)


@pytest.mark.parametrize("sentences", [one for one, _ in planted.JOINED], ids=[one[0] for one, _ in planted.JOINED])
def test_f5_40_words_joined_by_a_mark_hide_nothing(sentences: tuple[str, ...]) -> None:
    """F5.40: a sentence such as "It got safer—definitely." is not shown. A word joined to
    another by a dash or another mark is read as its own word: a judgement word, a verdict word
    the answer does not hold, a number, a quantifier or an approximation behind a mark is still
    found, by both guards."""
    lab = t.lab()
    answer = answers()["verdict"]
    assert lab.guard_no_numbers(sentences, answer).shown is None
    if sentences not in (("It fell to four—of twelve.",), ("refund_request fell—11;12.",)):
        assert lab.guard(sentences, answer).shown is None


def test_f5_40_a_joined_number_is_a_number() -> None:
    lab = t.lab()
    answer = answers()["verdict"]
    for sentence in ("It fell to four—of twelve.", "It moved (12).", "It fell—twice."):
        assert lab.guard_no_numbers((sentence,), answer).reason == t.NO_NUMBER, sentence


# --- F5.41 ------------------------------------------------------------------------------------------


def test_f5_41_a_worse_answers_own_others_line_phrase_is_allowed() -> None:
    """F5.41: every verdict word or phrase in an answer's own fixed lines is allowed in its
    model sentences. Under a `worse` answer with an others line, "no significant change" passes
    check 3."""
    lab = t.lab()
    answer = answers()["verdict"]
    assert answer.word == "worse" and "The other 3 showed no significant change." in t.said(answer)
    for guard in (lab.guard, lab.guard_no_numbers):
        for sentence in ("The other scenarios showed no significant change.", "refund_request got worse and Prove is very sure."):
            guarded = guard((sentence,), answer)
            assert guarded.shown == (sentence,), f"{sentence!r}: {guarded.reason}"
    assert "no significant change" in answer.allowed.verdict_words


def test_f5_41_a_phrase_no_line_of_the_answer_holds_is_still_dropped() -> None:
    """F5.41: only what the answer's own lines hold. A `worse` answer in which every scenario
    moved has no others line, and "no significant change" is dropped under it."""
    lab = t.lab()
    prove = d.diff("worse", d.panel("resolved", [d.cell("refund_request", "worse", before=(11, 12), after=(4, 12), q=0.0004)]),
                   sentence="resolved: 1 worse (paired test on shared seeds)")
    answer = lab.verdict(d.comparison(prove))
    assert not any("no significant change" in line for line in t.said(answer))
    _dropped(("The other scenarios showed no significant change.",), answer, 3)
    _dropped(("refund_request is too small to tell.",), answer, 3)
    _dropped(("refund_request made a trade.",), answer, 3)


def _where(compared: Any) -> Any:
    before, after = d.worse_rows()
    item = d.item(SCENARIO, 4, 105, kinds=("llm", "tool", "tool"))
    return t.lab().where(d.worse_where(timings_of=item, with_compare=compared), comparison=d.comparison(d.worse_diff()),
                         worth={"row": after[4], "pair": d.pair(before[4], after[4])}, scenario=SCENARIO)


def test_f5_41_traces_two_phrases_are_verdict_words_allowed_only_where_the_lines_hold_them() -> None:
    """F5.41: `different` and `no significant difference` are verdict words. Each is
    allowed under a where answer whose Trace line holds it, and dropped under one that does not.
    `no` inside `no significant difference` is the phrase, not a quantifier, and `significant`
    inside it is not a judgement word."""
    different = _where(d.trace_comparison("different", direction=d.EARLIER, p=0.004))
    none = _where(d.trace_comparison("no significant difference", p=0.78, mde_hazard_ratio=1.87))
    small = _where(d.trace_comparison("too small to tell", p=0.78))
    _shown(("Trace found that where they end is different.",), different)
    _dropped(("Trace found no significant difference in where they end.",), different, 3)
    _shown(("Trace found no significant difference in where they end.",), none)
    _dropped(("Trace found that where they end is different.",), none, 3)
    _shown(("Trace says the runs are too small to tell where they end.",), small)
    _dropped(("Trace found no significant difference in where they end.",), small, 3)
    _dropped(("Trace found that where they end is different.",), small, 3)
    verdict = answers()["verdict"]
    _dropped(("The runs are different.",), verdict, 3)
    _dropped(("There was no significant difference.",), verdict, 3)
    _dropped(("The difference is significant.",), none, 8)


# --- F5.42 ------------------------------------------------------------------------------------------


def test_f5_42_learn_holds_stage_4s_three_notes_and_the_conversation_note() -> None:
    """F5.42: `LEARN` holds `downstream`, `verdict` and `where`, with their three fixed notes,
    and after them the `conversation` note, which the first run shows before its plan for one
    conversation. The `baseline` note is not listed. (It catches the conversation note left out,
    or the baseline note listed with it.)"""
    learn = t.lab().LEARN
    assert list(learn) == ["downstream", "verdict", "where", "conversation"]
    assert {key: learn[key] for key in ("downstream", "verdict", "where")} == t.LEARN
    assert {key: note for key, (stage, note) in text.LEARN.items() if stage <= 4} == t.LEARN, "the fixed notes"
    assert learn["conversation"] == text.LEARN["conversation"][1]
    assert "baseline" not in learn


def test_f5_42_no_note_holds_a_number() -> None:
    for key, note in t.lab().LEARN.items():
        assert _NUMBER.search(note) is None, key


def test_f5_42_the_worded_by_line_for_a_verdict_and_for_where() -> None:
    """F5.42: the worded-by line's `kind` takes `verdict` and `where`."""
    lab = t.lab()
    assert lab.lab_line("worded_by", model="qwen3:4b", where="on this machine", kind="verdict") == (
        "worded by qwen3:4b on this machine · the verdict, counts and limit are Prove's")
    assert lab.lab_line("worded_by", model="qwen3:4b", where="on this machine", kind="where") == (
        "worded by qwen3:4b on this machine · the counts are Trace's")


# --- F8.27 ------------------------------------------------------------------------------------------

GLOSSARY = (
    ("system", "the whole thing under test: what one poisson.toml describes", '"the agent" for the whole'),
    ("part", "one thing on the system map", '"node"'),
    ("scenario", "one kind of customer request, from the scenario files", ""),
)


def test_f8_27_words_system_text_is_stage_4s_exactly() -> None:
    """F8.27: WORD's four rule lines, exactly; everything else of WORD's system text is as
    F8.20 holds it. This replaces F8.20's frozen test for WORD."""
    import poisson_labs.model as model

    made = model.word_system_text(GLOSSARY)
    assert made == (
        "You write one or two short sentences that answer the person's question, using a tool's result. "
        "The tool's lines are shown to the person above your sentences; do not repeat them.\n\nRules:\n"
        + t.WORD_RULES
        + "\n\nThe words this system uses:\n"
        'system: the whole thing under test: what one poisson.toml describes (never: "the agent" for the whole)\n'
        'part: one thing on the system map (never: "node")\n'
        "scenario: one kind of customer request, from the scenario files\n\nReply with JSON only, matching the schema."
    )
    assert "Never compute, round or estimate a number" not in made and "Use only numbers" not in made


def test_f8_27_routes_system_text_is_unchanged() -> None:
    """F8.27: ROUTE's text is unchanged. Its digest for two commands and F5's glossary is the one
    recorded before WORD's rule lines changed."""
    import poisson_labs.model as model

    commands = tuple(model.Command(name=name, forms=tuple(forms), line=line) for name, forms, line in [
        ("/downstream", ("/downstream", "/downstream PATH"), "what a change can reach"),
        ("/verdict", ("/verdict", "/verdict CHANGE"), "did a change make it worse")])
    made = model.route_system_text(commands, t.lab().GLOSSARY)
    assert hashlib.sha256(made.encode()).hexdigest() == "3b03383755cb86570722153c7757e4dfa77ace1ffe34cb633f33996579bb2194"
    assert "Use no numbers" not in made
