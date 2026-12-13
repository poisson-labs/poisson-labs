"""F5.7 to F5.9 and F5.26: the words no line may hold, the glossary, the teaching notes, the
lab's own lines, and Prove's "How sure" table."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import pytest

import f5_support as s
import f5_fixed_text as t
import f5_text as text
from f5_support import answered, refused

LABEL = "prompts/refunds.md, as a file"

# --- F5.7 -------------------------------------------------------------------------------------------


def test_f5_7_the_lint_sees_each_word() -> None:
    """F5.7's harness: the lint finds each of the forbidden words and the "never" phrases as a whole
    word, whatever its case, and leaves the lab's own words alone."""
    for word in sorted(text.FORBIDDEN) + list(text.NEVER_PHRASES):
        assert s.forbidden_in(f"A line with {word} in it.") == [word]
        assert s.forbidden_in(f"{word.upper()} starts it.") == [word]
    assert s.forbidden_in("192 episodes ran, and 3 nodes changed.") == ["episodes", "nodes"]
    for clean in (
        "1 scenario got safer.",  # not "safe"
        "It passes through 2 parts.",  # not "pass"
        "The run was blocked by nothing: unblock, shipping, mustard, merged.",
        "Ask with /where or /downstream.",
        "the model's sentence was left out",
    ):
        assert s.forbidden_in(clean) == [], clean
    assert s.forbidden_in("The question has no node.", key="node") == []


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_7_no_line_of_a_downstream_answer_holds_a_forbidden_word(catalogue: s.Catalogue, name: str) -> None:
    """F5.7: every fixed line of `downstream`, on each of F7's answers, holds none of the forbidden
    words and none of the glossary's "never" words. The word in the word column and the row labels
    are held to the same."""
    answer = s.lab().downstream(catalogue.answers[name], label=LABEL)
    for line in answer.lines:
        assert s.forbidden_in(line.text) == [], line.text
    for piece in (answer.word, *(row.label for row in answer.rows)):
        assert s.forbidden_in(piece) == [], piece


@pytest.mark.parametrize("name", s.refusal_names())
def test_f5_7_no_line_of_a_refusal_holds_a_forbidden_word(catalogue: s.Catalogue, name: str) -> None:
    """F5.7: the same on each of F7's refusals."""
    answer = s.lab().downstream(catalogue.refusals[name], label=LABEL)
    for line in answer.lines:
        assert s.forbidden_in(line.text) == [], line.text
    assert s.forbidden_in(answer.word) == []


def test_f5_7_the_newer_version_answer_holds_no_forbidden_word() -> None:
    """F5.7: and on a document F5 does not read."""
    answer = s.lab().downstream(answered(document=s.envelope("poisson.downstream/2")), label=LABEL)
    for line in answer.lines:
        assert s.forbidden_in(line.text) == [], line.text


def _lab_lines() -> list[str]:
    w = s.lab()
    lines = [
        w.lab_line("no_model", command="/downstream prompts/refunds.md"),
        w.lab_line("downloading", pct="42", size="2.5 GB", command="/help"),
        w.lab_line("no_route", command="/help"),
        w.lab_line("newer_version"),
        w.lab_line("folder", folder="~/path/to/cs-agents", system="cs-agents"),
        w.lab_line("folder", folder="~/path/to/cs-agents"),
        w.lab_line("cost", cost="$0.0004", provider="Anthropic", date="2026-11-01"),
        w.lab_line("cost", tokens_in="1,204", tokens_out="88"),
        w.lab_line("first_run"),
    ]
    for kind in text.WHOSE:
        lines.append(w.lab_line("worded_by", model="qwen3:4b-instruct-2507-q4_K_M", where="on this machine", kind=kind))
    for reason in text.REASONS.values():
        lines.append(w.lab_line("guard_note", reason=reason))
    return lines


def test_f5_7_none_of_the_labs_own_lines_holds_a_forbidden_word() -> None:
    """F5.7: the lab's own lines, each form of each, and the guard's eight reasons."""
    lines = _lab_lines()
    assert len(lines) == 9 + 4 + 8
    for line in lines:
        assert s.forbidden_in(line) == [], line


def test_f5_7_no_teaching_note_or_glossary_meaning_holds_a_forbidden_word() -> None:
    """F5.7: the teaching notes are printed too, and so held to the same list. The glossary's first
    two columns are the lab's own words for things."""
    w = s.lab()
    for note in w.LEARN.values():
        assert s.forbidden_in(note) == [], note
    for word, names, _never in w.GLOSSARY:
        assert s.forbidden_in(word) == [] and s.forbidden_in(names) == [], (word, names)


def test_f5_7_the_interface_key_is_kept() -> None:
    """F5.7: `node` is forbidden outside the interface key. F7's sentence about a
    question with no `node` names that key and is printed verbatim (F5.6); it holds no other
    forbidden word."""
    sentence = "The question has no node."
    answer = s.lab().downstream(refused(error="bad_request", reason="missing_field", sentence=sentence, next=None, library=None, ran=None), label=LABEL)
    assert [line.text for line in answer.lines] == [sentence]
    assert s.forbidden_in(sentence, key="node") == []


# --- F5.8 -------------------------------------------------------------------------------------------


def test_f5_8_the_glossary_is_section_8_1s_table() -> None:
    """F5.8: `GLOSSARY` is the table, row for row: the word, what it names, and what it
    is never called."""
    glossary = s.lab().GLOSSARY
    assert isinstance(glossary, tuple) and all(isinstance(row, tuple) and len(row) == 3 for row in glossary)
    assert [row[0] for row in glossary] == [row[0] for row in text.GLOSSARY]
    for held, spec in zip(glossary, text.GLOSSARY, strict=True):
        assert held == spec, f"the glossary's row for {spec[0]!r}"
    assert glossary == text.GLOSSARY


def test_f5_8_the_teaching_notes_are_section_8_2s() -> None:
    """F5.8: every note `LEARN` holds is the fixture's note for its item, word for word, under the
    item's key: `downstream`, `verdict`, `where`, `conversation`, `baseline`."""
    learn = s.lab().LEARN
    assert isinstance(learn, Mapping)
    for key, note in learn.items():
        assert key in text.LEARN, f"`LEARN` has an item the fixture does not: {key!r}"
        assert note == text.LEARN[key][1], f"the note for {key!r}"
    assert learn["downstream"] == text.LEARN["downstream"][1]


def test_f5_8_the_notes_listed_are_stage_4s_three_and_the_conversation_note() -> None:
    """F5.8: the notes listed are the three numbered 4 or below (`downstream`, `verdict`,
    `where`) and the `conversation` note, which the first run's plan for one conversation shows.
    The `baseline` note is not listed yet."""
    listed = {key for key, (stage, _) in text.LEARN.items() if stage <= 4}
    assert listed == {"downstream", "verdict", "where"}
    assert set(s.lab().LEARN) == listed | {"conversation"}


_NUMBER = re.compile(r"\d|\b(" + "|".join(text.NUMBER_WORDS + text.ORDINALS) + r")\b", re.I)


def test_f5_8_no_note_holds_a_number() -> None:
    """F5.8: no note holds a number. No note the lab lists holds a digit or a number word, and none
    of the fixture's five holds a digit. (It catches a learn note that says "24 times".)"""
    assert _NUMBER.search("It simulates every scenario 24 times.") and _NUMBER.search("Twice a day.")
    for key, note in s.lab().LEARN.items():
        found = _NUMBER.search(note)
        assert found is None, f"the note for {key!r} holds a number: {found.group(0)!r}"
    for key, (_stage, note) in text.LEARN.items():
        assert not re.search(r"\d", note), f"the fixture's own note for {key!r} holds a digit"


def test_f5_8_forbidden_is_section_8_3s_lists() -> None:
    """F5.8: `FORBIDDEN` is the three lists: the "never" column's words, the words of a
    command or a judgement, and the words of chance."""
    forbidden = s.lab().FORBIDDEN
    assert isinstance(forbidden, frozenset)
    assert forbidden == text.FORBIDDEN, f"missing {sorted(text.FORBIDDEN - forbidden)}, more {sorted(forbidden - text.FORBIDDEN)}"
    assert len(forbidden) == 24


def test_f5_8_the_guard_and_the_lint_use_the_same_words() -> None:
    """F5.8: the same words are forbidden in a fixed line and in a worded line. Each word
    of `FORBIDDEN` in a model's sentence is dropped by the guard, for check 8's reason."""
    answer = s.made("downstream", "downstream", ["1 scenario is reached."], tool=text.TOOL, numbers=[("1", "count")], verdict_words=["reached"])
    s.passes(("1 scenario is reached.",), answer)
    for word in sorted(s.lab().FORBIDDEN):
        s.dropped((f"The {word} is here.",), answer, 8)


# --- F5.9 -------------------------------------------------------------------------------------------

LAB_LINES = {
    "no model": (
        "no_model",
        {"command": "/downstream prompts/refunds.md"},
        "I have no model to read that with. Closest command: /downstream prompts/refunds.md. Add one with /model.",
    ),
    "no model, another command": ("no_model", {"command": "/help"}, "I have no model to read that with. Closest command: /help. Add one with /model."),
    "still downloading": (
        "downloading",
        {"pct": "42", "size": "2.5 GB", "command": "/downstream"},
        "The model is still downloading (42% of 2.5 GB). Closest command: /downstream.",
    ),
    "no route": ("no_route", {"command": "/help"}, "I could not match that to a command. Closest command: /help."),
    "newer version": ("newer_version", {}, "This result was written in a format this version does not read. Upgrade poisson-labs."),
    "the folder line, with a setup file": (
        "folder",
        {"folder": "~/path/to/cs-agents", "system": "cs-agents"},
        "this folder  ~/path/to/cs-agents · poisson.toml found, system cs-agents",
    ),
    "the folder line, with none": ("folder", {"folder": "~/path/to/scratch"}, "this folder  ~/path/to/scratch · no poisson.toml here"),
    "the folder line, with the system given as None": (
        "folder",
        {"folder": "/path/to/scratch", "system": None},
        "this folder  /path/to/scratch · no poisson.toml here",
    ),
    "worded by, on this machine, downstream": (
        "worded_by",
        {"model": "qwen3:4b-instruct-2507-q4_K_M", "where": "on this machine", "kind": "downstream"},
        "worded by qwen3:4b-instruct-2507-q4_K_M on this machine · the sentences and counts above are poisson-graph's and the lab's",
    ),
    "worded by, through an API, a verdict": (
        "worded_by",
        {"model": "claude-haiku-5-5", "where": "through Anthropic's API", "kind": "verdict"},
        "worded by claude-haiku-5-5 through Anthropic's API · the verdict, counts and limit are Prove's",
    ),
    "worded by, through a host, where runs die": (
        "worded_by",
        {"model": "llama-4", "where": "through llm.example.test", "kind": "where"},
        "worded by llama-4 through llm.example.test · the counts are Trace's",
    ),
    "worded by, a plan": (
        "worded_by",
        {"model": "gpt-6-mini", "where": "through OpenAI's API", "kind": "plan"},
        "worded by gpt-6-mini through OpenAI's API · the figures are Prove's",
    ),
    "the cost line, priced": (
        "cost",
        {"cost": "$0.0004", "provider": "Anthropic", "date": "2026-11-01"},
        "$0.0004 for this question · Anthropic's prices of 2026-11-01",
    ),
    "the cost line, price not known": (
        "cost",
        {"tokens_in": "1,204", "tokens_out": "88"},
        "1,204 in, 88 out tokens · price not known for this model",
    ),
    "the first-run sentence": (
        "first_run",
        {},
        "Poisson tells you whether a change made your system better or worse, and how sure the measurement is.",
    ),
}


@pytest.mark.parametrize("about,fields,line", LAB_LINES.values(), ids=LAB_LINES.keys())
def test_f5_9_each_of_the_labs_own_lines_is_exact(about: str, fields: dict[str, Any], line: str) -> None:
    """F5.9: each line is the fixture's, slot for slot, to the character, with nothing before or
    after it."""
    assert s.lab().lab_line(about, **fields) == line


def test_f5_9_the_lines_are_the_templates_with_their_slots_filled() -> None:
    """F5.9: the same lines against the templates, with values that would show a slot put in the
    wrong place."""
    w = s.lab()
    v = {name: f"<{name}>" for name in ("command", "pct", "size", "folder", "system", "model", "where", "cost", "provider", "date", "tokens_in", "tokens_out", "reason")}
    assert w.lab_line("no_model", command=v["command"]) == text.NO_MODEL.format(**v)
    assert w.lab_line("downloading", pct=v["pct"], size=v["size"], command=v["command"]) == text.DOWNLOADING.format(**v)
    assert w.lab_line("no_route", command=v["command"]) == text.NO_ROUTE.format(**v)
    assert w.lab_line("newer_version") == text.NEWER_VERSION
    assert w.lab_line("folder", folder=v["folder"], system=v["system"]) == text.FOLDER_FOUND.format(**v)
    assert w.lab_line("folder", folder=v["folder"]) == text.FOLDER_NONE.format(**v)
    for kind, whose in text.WHOSE.items():
        assert w.lab_line("worded_by", model=v["model"], where=v["where"], kind=kind) == text.WORDED_BY.format(whose=whose, **v)
    assert w.lab_line("cost", cost=v["cost"], provider=v["provider"], date=v["date"]) == text.COST_PRICED.format(**v)
    assert w.lab_line("cost", tokens_in=v["tokens_in"], tokens_out=v["tokens_out"]) == text.COST_NOT_KNOWN.format(**v)
    assert w.lab_line("guard_note", reason=v["reason"]) == text.GUARD_NOTE.format(**v)
    assert w.lab_line("first_run") == text.FIRST_RUN


@pytest.mark.parametrize("check", sorted(text.REASONS))
def test_f5_9_the_guards_note_holds_each_reason(check: int) -> None:
    """F5.9: the guard's note is `the model's sentence was left out: {reason}.` with each of
    the guard's eight phrases."""
    reason = text.REASONS[check]
    assert s.lab().lab_line("guard_note", reason=reason) == f"the model's sentence was left out: {reason}."


def test_f5_9_the_note_is_made_from_what_the_guard_gives_back() -> None:
    """F5.9: the guard's `reason` is the phrase the note takes, as it is."""
    w = s.lab()
    answer = w.downstream(answered(), label=LABEL)
    guarded = w.guard(("About 3 scenarios are reached.",), answer)
    assert guarded.shown is None
    assert w.lab_line("guard_note", reason=guarded.reason) == "the model's sentence was left out: it approximated a number."


def test_f5_9_the_newer_version_line_is_the_one_an_unread_document_gets() -> None:
    """F5.9, F5.1: `lab_line("newer_version")` is the line `downstream` gives for a document of no
    family it reads. Its own family at a higher major gets the newer-tool sentence instead, never
    that line."""
    w = s.lab()
    answer = w.downstream(answered(document=s.envelope("poisson.downstream.v2/1")), label=LABEL)
    assert [line.text for line in answer.lines] == [w.lab_line("newer_version")]
    newer = w.downstream(answered(document=s.envelope("poisson.downstream/2")), label=LABEL)
    assert t.is_too_new([line.text for line in newer.lines], "poisson.downstream/2"), [line.text for line in newer.lines]


def test_f5_9_the_words_for_about_are_the_nine() -> None:
    """F5.9: `lab_line` takes nine words for `about`, one for each of the lab's own lines. Each is a
    word the chat's stand-in for F5 takes for the same line. Any other word is a `ValueError`."""
    w = s.lab()
    assert set(text.LAB_LINES) == {"no_model", "downloading", "no_route", "newer_version", "folder", "worded_by", "cost", "guard_note", "first_run"}
    for about in ("", "nonsense", "no-such-line", "the weather"):
        with pytest.raises(ValueError):
            w.lab_line(about, command="/help")


SLOT_PLANTS = {
    "a control character": ("cs\x07agents", "cs�agents"),
    "DEL": ("cs\x7fagents", "cs�agents"),
    "a line break": ("cs\nagents", "cs�agents"),
    "a whole escape sequence": ("cs\x1b[2Jagents", "cs�agents"),
}


@pytest.mark.parametrize("name,clean", SLOT_PLANTS.values(), ids=SLOT_PLANTS.keys())
def test_f5_9_a_system_name_is_placed_with_control_characters_replaced(name: str, clean: str) -> None:
    """For F5.9: the folder line's `{system}` is a name from the setup file. Its control characters,
    DEL and escape sequences are replaced by U+FFFD before it is placed."""
    line = s.lab().lab_line("folder", folder="~/path/to/cs-agents", system=name)
    assert line == f"this folder  ~/path/to/cs-agents · poisson.toml found, system {clean}"


def test_f5_9_a_system_name_past_80_characters_is_cut_in_the_middle() -> None:
    """A name in a fixed line is cut in the middle with `…` past 80 characters. One of 80 is
    whole."""
    w = s.lab()
    start = "this folder  ~/path/to/cs-agents · poisson.toml found, system "
    eighty = "a" * 40 + "b" * 40
    assert w.lab_line("folder", folder="~/path/to/cs-agents", system=eighty) == start + eighty
    for long in ("first-" + "x" * 100 + "-last", "a" * 41 + "b" * 40, "start" + "y" * 500 + "end"):
        line = w.lab_line("folder", folder="~/path/to/cs-agents", system=long)
        assert line.startswith(start)
        shown = line[len(start) :]
        assert len(shown) <= 80 and shown.count("…") == 1, shown
        head, tail = shown.split("…")
        assert len(head) >= 20 and len(tail) >= 20, "the cut is not in the middle"
        assert long.startswith(head) and long.endswith(tail)


# --- F5.26 ------------------------------------------------------------------------------------------


def test_f5_26_how_sure_is_section_6_2_1s_table() -> None:
    """F5.26: `HOW_SURE` is Prove's rule: below 0.001 `very sure`, below 0.01 `sure`, below 0.05
    `fairly sure`, in that order."""
    how_sure = s.lab().HOW_SURE
    assert how_sure == ((0.001, "very sure"), (0.01, "sure"), (0.05, "fairly sure"))
    assert isinstance(how_sure, tuple) and all(isinstance(row, tuple) for row in how_sure)
    assert how_sure == text.HOW_SURE


def test_f5_26_each_label_is_a_verdict_word_the_guard_knows() -> None:
    """F5.26: the three labels are among the guard's verdict words: one the answer does
    not hold is dropped, and one it holds passes."""
    for _bound, label in s.lab().HOW_SURE:
        assert label in text.VERDICT_WORDS
        without = s.made("verdict", "worse", ["How sure: no label."], tool="Prove")
        holding = s.made("verdict", "worse", [f"How sure: {label}."], tool="Prove", verdict_words=[label])
        s.dropped((f"Prove is {label} of it.",), without, 3)
        s.passes((f"Prove is {label} of it.",), holding)
