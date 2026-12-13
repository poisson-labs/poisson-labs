"""F5.4 to F5.6: a downstream answer is F7's sentences unchanged, F7's names as data rows, and
F7's refusals verbatim."""

from __future__ import annotations

from typing import Any

import pytest

import f5_support as s
import f5_text as text
from f5_support import answered, refused

LABEL = "prompts/refunds.md, as a file"
LABELS = [
    "the uncommitted changes",
    "prompts/refunds.md, as a file",
    "refunds-prompt, as a part",
    "3 files",
    "this pull request, against main",
    "a/very/long/path/" + "deeper/" * 20 + "refunds.md, as a file",
    "réclamations.md, as a file",
]

# --- F5.4 -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_4_the_lines_are_f7s_headline_and_sentences_in_f7s_order(catalogue: s.Catalogue, name: str) -> None:
    """F5.4: the lines are F7's headline, then each of F7's line sentences, in F7's order, character
    for character, each its own line with the tool `poisson-graph`. Nothing is added, removed,
    merged or reworded."""
    result = catalogue.answers[name]
    answer = s.lab().downstream(result, label=LABEL)
    assert s.lines_of(answer) == [(sentence, text.TOOL) for sentence in s.sentences_of(result)]


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_4_the_word_the_label_and_ran_are_as_given(catalogue: s.Catalogue, name: str) -> None:
    """F5.4: the word is `downstream`, the label is the argument given, `ran` is F7's, and a
    downstream answer has no `open` and no `more`."""
    result = catalogue.answers[name]
    answer = s.lab().downstream(result, label=LABEL)
    assert (answer.kind, answer.word, answer.label) == ("downstream", "downstream", LABEL)
    assert answer.ran == result.ran
    assert answer.open is None and answer.more is None


@pytest.mark.parametrize("label", LABELS)
def test_f5_4_the_label_is_the_argument_and_is_in_no_line(label: str) -> None:
    """F5.4: whatever was asked about stands on the label, whole, and never inside a sentence.
    (It catches a headline that gains the file's name.)"""
    result = answered()
    answer = s.lab().downstream(result, label=label)
    assert answer.label == label
    assert s.lines_of(answer) == [(sentence, text.TOOL) for sentence in s.sentences_of(result)]
    for line in answer.lines:
        assert label not in line.text and label.split(",")[0] not in line.text, "what was asked about is inside a sentence"


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_4_no_name_appears_in_any_line(catalogue: s.Catalogue, name: str) -> None:
    """F5.4: no name from F7's lists, and nothing of the label, is in any line."""
    result = catalogue.answers[name]
    label = "zq-label-7f3a.md, as a file"
    answer = s.lab().downstream(result, label=label)
    for line in answer.lines:
        assert "zq-label-7f3a" not in line.text
        for held in s.names_of(result):
            assert held not in line.text, f"the name {held!r} is inside a sentence"


def test_f5_4_f7s_order_is_kept_when_it_is_not_alphabetical() -> None:
    """F5.4: the lines keep F7's order. (It catches F7's lines being sorted.)"""
    lines = [
        ("unplaced", "Zebra comes first here.", s.HERE_COMMAND),
        ("reached", "Mango is in the middle.", None),
        ("layer_none", "Apple is last.", None),
        ("core", "1 before a letter.", None),
    ]
    answer = s.lab().downstream(answered(headline="Quince is the headline.", lines=lines), label=LABEL)
    assert [line.text for line in answer.lines] == [
        "Quince is the headline.",
        "Zebra comes first here.",
        "Mango is in the middle.",
        "Apple is last.",
        "1 before a letter.",
    ]


def test_f5_4_nothing_is_merged_removed_or_reworded() -> None:
    """F5.4: two lines that say the same stay two lines; spaces, quotes, length and characters
    that are not ASCII are kept as F7 wrote them; a headline of two sentences is one line."""
    odd = [
        ("reached", "1 scenario is reached.", None),
        ("reached", "1 scenario is reached.", None),
        ("core_time_now", "Runs recorded before now are not taken as proof of 'not seen'.", None),
        ("layer_read", "  Two  spaces, and one at each end. ", None),
        ("not_seen", "A sentence that is long. " * 20, None),
        ("unknown_no_runs", "Ça dépend — “quoted” … and 1,234,567 runs.", None),
    ]
    result = answered(lines=odd)
    answer = s.lab().downstream(result, label=LABEL)
    assert s.lines_of(answer) == [(s.HEADLINE, text.TOOL)] + [(sentence, text.TOOL) for _, sentence, _ in odd]
    assert len(answer.lines) == 7


def test_f5_4_an_answer_with_no_lines_is_the_headline_alone() -> None:
    """F5.4: with no line of F7's, the headline is the one line, and there is no `next`."""
    answer = s.lab().downstream(answered(lines=[], changed=[], reaches=[], scenarios=[]), label=LABEL)
    assert s.lines_of(answer) == [(s.HEADLINE, text.TOOL)]
    assert tuple(answer.rows) == () and answer.next is None


def test_f5_4_the_answers_objects_are_section_5s_frozen_and_built_with_keywords() -> None:
    """F5.4: an answer is the layer's `Answer` of `Line`s and `Row`s. The objects are frozen and are
    built with keywords."""
    w = s.lab()
    answer = w.downstream(answered(), label=LABEL)
    assert isinstance(answer, w.Answer)
    for name in text.ANSWER_FIELDS:
        assert hasattr(answer, name), f"an answer has no `{name}`"
    assert isinstance(answer.lines, tuple) and all(isinstance(line, w.Line) for line in answer.lines)
    assert isinstance(answer.rows, tuple) and all(isinstance(row, w.Row) for row in answer.rows)
    assert all(isinstance(row.values, tuple) for row in answer.rows)
    assert isinstance(answer.allowed, w.Allowed)

    line = w.Line(text="A line.", tool=None)
    row = w.Row(label="changed", values=("a",))
    worded = w.Worded(sentences=("A sentence.",), worded_by="worded by a model")
    guarded = w.Guarded(shown=None, reason="a reason")
    assert (line.text, line.tool, row.label, row.values) == ("A line.", None, "changed", ("a",))
    assert (worded.sentences, worded.worded_by, guarded.shown, guarded.reason) == (("A sentence.",), "worded by a model", None, "a reason")
    for held, field in ((answer, "word"), (line, "text"), (row, "label"), (worded, "worded_by"), (guarded, "reason"), (answer.allowed, "names")):
        with pytest.raises((AttributeError, TypeError)):
            setattr(held, field, "changed")
    for build in (
        lambda: w.Line("A line.", None),
        lambda: w.Row("changed", ("a",)),
        lambda: w.Worded(("A sentence.",), "worded by a model"),
        lambda: w.Guarded(None, "a reason"),
        lambda: w.Allowed((), (), (), ()),
    ):
        with pytest.raises(TypeError):
            build()


# --- the downstream answer's next -----------------------------------------------------------------

NOT_ACCEPTED = ("setup_not_accepted", "poisson.toml has not been accepted on this machine.", "poisson mcp install")
SETUP_CHANGED = ("setup_changed", "poisson.toml has changed since it was accepted on this machine.", s.ACCEPT_COMMAND)
UNPLACED = (
    "unplaced",
    "1 file could not be placed in any repo Poisson knows on this machine, so what it reaches is not known.",
    s.HERE_COMMAND,
)
NOT_KNOWN = (
    "not_looked_at_not_known",
    "1 declared repo is not on this machine as far as Poisson has been told, so changes there were not seen.",
    s.REPO_COMMAND,
)
NOT_DESCRIBED = (
    "repo_not_described",
    "What 1 file reaches is not known: it lies in a repo that poisson.toml does not describe.",
    None,
)
INSIDE = (
    "not_looked_at_not_a_checkout",
    "1 repo is a folder inside a larger git repository, which Poisson does not read with git, so changes there "
    "were not seen. Ask about files there by name.",
    None,
)
REACHED = ("reached", "1 scenario is reached.", None)

NEXT = {
    "a whole answer has none": ([REACHED], None),
    "a whole answer has none, though a later line of F7's carries a command": ([REACHED, NOT_ACCEPTED], None),
    "the first not-whole line's": ([UNPLACED, REACHED], s.HERE_COMMAND),
    "the first's, when two not-whole lines carry one": ([UNPLACED, NOT_KNOWN, REACHED], s.HERE_COMMAND),
    "the first's, in F7's order": ([NOT_KNOWN, UNPLACED], s.REPO_COMMAND),
    "the not-whole line's, not a later line's": ([NOT_KNOWN, REACHED, SETUP_CHANGED], s.REPO_COMMAND),
    "a not-whole line with no command gives none": ([NOT_DESCRIBED, REACHED], None),
    "two not-whole lines with no command give none": ([NOT_DESCRIBED, INSIDE], None),
    "a not-whole line with no command gives none, though a later line carries one": ([NOT_DESCRIBED, REACHED, SETUP_CHANGED], None),
    "the same, with the setup file not accepted": ([INSIDE, NOT_ACCEPTED], None),
    "the second not-whole line's, when the first carries none": ([NOT_DESCRIBED, UNPLACED, SETUP_CHANGED], s.HERE_COMMAND),
}


@pytest.mark.parametrize("lines,expected", NEXT.values(), ids=NEXT.keys())
def test_f5_4_next_is_the_next_of_f7s_first_not_whole_line(lines: list[Any], expected: str | None) -> None:
    """`next` is the `next` of F7's first "not whole" line when there is one. A whole answer has
    none."""
    answer = s.lab().downstream(answered(lines=lines), label=LABEL)
    assert answer.next == expected


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_4_next_on_every_answer(catalogue: s.Catalogue, name: str) -> None:
    """On each of F7's answers, `next` is the first command a "not whole" line carries, and `None`
    when the answer is whole."""
    result = catalogue.answers[name]
    carried = [line.next for line in result.words.lines if line.about in text.NOT_WHOLE and line.next]
    answer = s.lab().downstream(result, label=LABEL)
    assert answer.next == (carried[0] if carried else None)
    if result.words.whole:
        assert answer.next is None


# --- F5.5 -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_5_the_rows_are_f7s_lists_in_section_6_1s_order(catalogue: s.Catalogue, name: str) -> None:
    """F5.5: the data rows hold F7's lists: `changed`, `reaches`, `scenarios`, `not on map`,
    `unmatched`, in that order, each only when its list has items, one name to a value with what
    goes with it."""
    result = catalogue.answers[name]
    answer = s.lab().downstream(result, label=LABEL)
    assert s.rows_in(answer) == s.rows_of(result)
    labels = [row.label for row in answer.rows]
    assert labels == [label for label in text.ROW_LABELS if label in labels]


def test_f5_5_each_row_and_its_values() -> None:
    """F5.5: every row at once, with each thing the layer puts beside a name: a status that is not
    `connected`, a kind, an outcome in the lab's words with its run count, the nearest names, a repo
    and path."""
    result = answered(
        changed=[s.changed("prompt:refunds-prompt"), s.changed("service:island", "no_path"), s.changed("shared:authlib", "pending_only"), s.changed("service:feeder", "dead_end")],
        reaches=[s.reach("agent:cs-agents", "agent"), s.reach("tool:lookup_flight", "tool"), s.reach("memory:notes", "memory")],
        scenarios=[
            s.scenario("refund_request", "reached", 24),
            s.scenario("seat_change", "not_seen", 31),
            s.scenario("lost_bag", "unknown", None),
            s.scenario("irregular_ops", "unknown", 0),
            s.scenario("upgrade", "reached", 1),
            s.scenario("group_booking", "reached", 1746),
        ],
        not_on_map=[s.off_map("billng", "billing"), s.off_map("ordrs", "orders", "orders-v2"), s.off_map("nothing_like_it")],
        unmatched=[s.path("platform:docs/notes.md"), s.path("helpdesk:README.md")],
    )
    answer = s.lab().downstream(result, label=LABEL)
    assert s.rows_in(answer) == [
        ("changed", ("prompt:refunds-prompt", "service:island · no_path", "shared:authlib · pending_only", "service:feeder · dead_end")),
        ("reaches", ("agent:cs-agents · agent", "tool:lookup_flight · tool", "memory:notes · memory")),
        (
            "scenarios",
            (
                "refund_request · reached · 24 runs",
                "seat_change · not seen · 31 runs",
                "lost_bag · not known · runs not known",
                "irregular_ops · not known · 0 runs",
                "upgrade · reached · 1 run",
                "group_booking · reached · 1,746 runs",
            ),
        ),
        ("not on map", ("billng · nearest billing", "ordrs · nearest orders, orders-v2", "nothing_like_it")),
        ("unmatched", ("platform:docs/notes.md", "helpdesk:README.md")),
    ]


def test_f5_5_a_null_run_count_reads_runs_not_known() -> None:
    """F5.5: where F7 gives `null` for a run count, the row reads `runs not known`, never a number.
    A count of zero is a count. (It catches a `null` run count printed as `0 runs`.)"""
    result = answered(scenarios=[s.scenario("a_null", "reached", None), s.scenario("a_zero", "unknown", 0)])
    (row,) = (row for row in s.lab().downstream(result, label=LABEL).rows if row.label == "scenarios")
    assert row.values == ("a_null · reached · runs not known", "a_zero · not known · 0 runs")
    assert not any(ch.isdigit() for ch in row.values[0].split(" · ", 1)[1])


def _many(n: int, start: int = 0) -> list[dict[str, Any]]:
    return [s.reach(f"tool:tool_{i}", "tool") for i in range(start, start + n)]


CAPS = {
    # items, F7's left_out: the values after the names shown
    "seven, none left out": (7, 0, None),
    "eight, none left out": (8, 0, None),
    "nine": (9, 0, "and 1 more"),
    "ten": (10, 0, "and 2 more"),
    "forty, F7's own cap": (40, 0, "and 32 more"),
    "forty, and F7 left out 3": (40, 3, "and 35 more"),
    "forty, and F7 left out 1,208": (40, 1208, "and 1,240 more"),
    "eight, and F7 left out 2": (8, 2, "and 2 more"),
    "three, and F7 left out 1": (3, 1, "and 1 more"),
    "one, and F7 left out 5,000": (1, 5000, "and 5,000 more"),
}


@pytest.mark.parametrize("items,left_out,more", CAPS.values(), ids=CAPS.keys())
def test_f5_5_a_row_holds_at_most_8_values_then_and_n_more(items: int, left_out: int, more: str | None) -> None:
    """F5.5: at most 8 values a row, in F7's order, then `and {n} more`, n being F7's further items
    plus its `left_out`, a count with thousands separators."""
    result = answered(reaches=_many(items), left_out={"reaches": left_out})
    (row,) = (row for row in s.lab().downstream(result, label=LABEL).rows if row.label == "reaches")
    names = tuple(f"tool:tool_{i} · tool" for i in range(min(items, text.ROW_CAP)))
    assert row.values == names + ((more,) if more else ())


def test_f5_5_every_list_is_capped_the_same_way() -> None:
    """F5.5: the cap and the count hold for each of the five rows."""
    result = answered(
        changed=[s.changed(f"service:svc-{i}") for i in range(12)],
        reaches=_many(9),
        scenarios=[s.scenario(f"scenario_{i}", "unknown", None) for i in range(40)],
        not_on_map=[s.off_map(f"name_{i}") for i in range(10)],
        unmatched=[s.path(f"platform:docs/{i}.md") for i in range(8)],
        left_out={"changed": 1, "scenarios": 60, "unmatched_paths": 4},
    )
    rows = dict(s.rows_in(s.lab().downstream(result, label=LABEL)))
    assert list(rows) == list(text.ROW_LABELS)
    assert [len(values) for values in rows.values()] == [9, 9, 9, 9, 9]
    assert [values[-1] for values in rows.values()] == ["and 5 more", "and 1 more", "and 92 more", "and 2 more", "and 4 more"]
    assert rows["scenarios"][:8] == tuple(f"scenario_{i} · not known · runs not known" for i in range(8))


def test_f5_5_a_list_with_no_items_has_no_row() -> None:
    """F5.5: each row is there only when its F7 list has items."""
    only = s.rows_in(s.lab().downstream(answered(changed=[], reaches=[], scenarios=[], unmatched=[s.path("a:b.md")]), label=LABEL))
    assert only == [("unmatched", ("a:b.md",))]
    none = s.lab().downstream(answered(changed=[], reaches=[], scenarios=[], left_out={"changed": 3, "scenarios": 9}), label=LABEL)
    assert tuple(none.rows) == (), "a list with no items got a row"


def test_f5_5_f7s_other_lists_are_not_rows() -> None:
    """F5.5: the downstream answer has five rows. F7's `not_looked_at`, `unplaced` and `declared`
    lists are not among them, and nothing of them is in a row."""
    result = answered(
        not_looked_at=[{"repo": "zq-other-repo", "reason": "not_known"}],
        unplaced=[{"position": 4321}],
        declared=[{"node": "prompt:refunds-prompt", "cited": ("zq-cited:agent/prompts.py:1",)}],
        left_out={"not_looked_at": 77, "unplaced": 78, "declared": 79},
    )
    answer = s.lab().downstream(result, label=LABEL)
    assert [row.label for row in answer.rows] == ["changed", "reaches", "scenarios"]
    shown = " ".join(s.said(answer))
    for planted in ("zq-other-repo", "4321", "zq-cited", "77", "78", "79"):
        assert planted not in shown


def test_f5_5_a_field_section_6_1_does_not_read_is_in_no_row() -> None:
    """F5.5: a scenario's row holds its outcome and its run count. F7's `reason` and `reaching`
    are not printed."""
    result = answered(scenarios=[{"scenario": "refund_request", "outcome": "unknown", "reason": "too_few_runs", "runs": 5, "reaching": 4}])
    (row,) = (row for row in s.lab().downstream(result, label=LABEL).rows if row.label == "scenarios")
    assert row.values == ("refund_request · not known · 5 runs",)


CONTROL = {
    "a control character": ("refund\x07request", "refund�request"),
    "DEL": ("refund\x7frequest", "refund�request"),
    "a line break": ("refund\nrequest", "refund�request"),
    "a whole escape sequence": ("refund\x1b[2Jrequest", "refund�request"),
    "a colour sequence": ("\x1b[31mrefund_request\x1b[0m", "�refund_request�"),
}


@pytest.mark.parametrize("name,clean", CONTROL.values(), ids=CONTROL.keys())
def test_f5_5_a_name_is_placed_with_control_characters_replaced(name: str, clean: str) -> None:
    """For F5.5: a name's control characters, DEL and escape sequences are replaced by U+FFFD before
    it is placed in a row; the text round them stays."""
    result = answered(
        changed=[s.changed(name)],
        reaches=[s.reach(name, "tool")],
        scenarios=[s.scenario(name, "reached", 3)],
        not_on_map=[s.off_map(name, name)],
        unmatched=[s.path(name)],
    )
    rows = dict(s.rows_in(s.lab().downstream(result, label=LABEL)))
    assert rows == {
        "changed": (clean,),
        "reaches": (f"{clean} · tool",),
        "scenarios": (f"{clean} · reached · 3 runs",),
        "not on map": (f"{clean} · nearest {clean}",),
        "unmatched": (clean,),
    }


def test_f5_5_a_title_sequence_in_a_name_reaches_no_row() -> None:
    """An escape sequence that would set the terminal's title leaves no control character in a
    row."""
    result = answered(scenarios=[s.scenario("refund\x1b]0;owned\x07request", "reached", 3)])
    (row,) = (row for row in s.lab().downstream(result, label=LABEL).rows if row.label == "scenarios")
    (value,) = row.values
    assert value.startswith("refund") and value.endswith("request · reached · 3 runs") and "�" in value
    assert not any(ord(ch) < 32 or 127 <= ord(ch) < 160 for ch in value)


def test_f5_5_a_long_name_is_whole_in_a_row() -> None:
    """A name is whole in a data row, however long: it is cut only in a fixed line."""
    long = "prompts/" + "deeper/" * 30 + "refunds.md"
    result = answered(changed=[s.changed(long)], unmatched=[s.path(f"helpdesk:{long}")], scenarios=[s.scenario("s" * 200, "reached", 3)])
    rows = dict(s.rows_in(s.lab().downstream(result, label=LABEL)))
    assert rows["changed"] == (long,) and rows["unmatched"] == (f"helpdesk:{long}",)
    assert rows["scenarios"] == ("s" * 200 + " · reached · 3 runs",)


# --- F5.6 -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", s.refusal_names())
def test_f5_6_a_refusal_is_f7s_sentence_and_next_verbatim(catalogue: s.Catalogue, name: str) -> None:
    """F5.6: a refusal's answer is F7's sentence as its one line, F7's `next`, F7's `ran` when it
    has one, and the word `refused`."""
    result = catalogue.refusals[name]
    answer = s.lab().downstream(result, label=LABEL)
    assert s.lines_of(answer) == [(result.sentence, text.TOOL)]
    assert answer.word == ("not here" if result.error == "not_here" else "refused")
    assert (answer.next, answer.ran, answer.label) == (result.next, result.ran, LABEL)
    assert answer.kind == "refusal" and tuple(answer.rows) == ()
    assert answer.open is None and answer.more is None


LAB_REFUSALS = {
    "no setup file: not here": dict(
        error="not_here",
        reason="no_setup",
        sentence="There is no poisson.toml in this project, so there is no map to answer from.",
        next=None,
        library=None,
        ran=None,
    ),
    "a question with a field missing": dict(error="bad_request", reason="missing_field", sentence="The question has no files.", next=None, library=None, ran=None),
    "a question with a field that does not belong": dict(
        error="bad_request", reason="wrong_field", sentence="since does not belong to this kind of question.", next=None, library=None, ran=None
    ),
    "a question with a value that cannot be used": dict(
        error="bad_request", reason="bad_value", sentence="The value given for change_kind cannot be used.", next=None, library=None, ran=None
    ),
    "the record of this checkout is damaged": dict(
        error="refused",
        reason="record_damaged",
        sentence="The record of this checkout in .poisson/lab/ could not be read, so it was not used and was left as it is.",
        next=s.ACCEPT_COMMAND,
        library=None,
        ran=None,
    ),
    "two repos share a folder": dict(
        error="refused",
        reason="folders_overlap",
        sentence="Each repo needs a folder of its own on this machine: two names were given one folder, one name was given two, or one folder is inside another.",
        next=s.REPO_COMMAND,
        library=None,
        ran=None,
    ),
    "DWN1's refusal, with its own line and its command": dict(),
    "a sentence F5 has never seen": dict(sentence="  A later F7's sentence, with 2  spaces — and “quotes”. ", next="poisson later --flag 'a b'", ran="poisson-graph downstream --later"),
}


@pytest.mark.parametrize("fields", LAB_REFUSALS.values(), ids=LAB_REFUSALS.keys())
def test_f5_6_the_word_is_refused_or_not_here(fields: dict[str, Any]) -> None:
    """F5.6: the word is `refused`, or `not here` for F7's `not_here`; `next` and `ran` are F7's,
    and stay `None` when F7 gives none. F7's `library` line is data and is no line of the answer."""
    result = refused(**fields)
    answer = s.lab().downstream(result, label=LABEL)
    assert answer.word == ("not here" if result.error == "not_here" else "refused")
    assert s.lines_of(answer) == [(result.sentence, text.TOOL)]
    assert answer.next == result.next and answer.ran == result.ran
    assert (answer.kind, answer.label, tuple(answer.rows)) == ("refusal", LABEL, ())
    if result.library:
        assert all(result.library not in piece for piece in s.said(answer))


def test_f5_6_a_refusal_is_never_worded_as_an_answer() -> None:
    """F5.6: a refusal has no data row, no verdict word of its own, and its word is never
    `downstream`."""
    answer = s.lab().downstream(refused(), label=LABEL)
    assert answer.word != "downstream" and tuple(answer.rows) == ()
    assert tuple(answer.allowed.verdict_words) == ()
