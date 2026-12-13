"""F5.1 to F5.3: the documents F5 reads, the keys it never reads, and that every function is pure."""

from __future__ import annotations

import datetime as dt
import json
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

import f5_fixed_text as t
import f5_support as s
import f5_text as text
from f5_support import answered, refused

LABEL = "prompts/refunds.md, as a file"

# --- F5.1 -------------------------------------------------------------------------------------------


def test_f5_1_the_schema_table_reads_dwn1s_document_as_downstream() -> None:
    """F5.1: `SCHEMAS` gives the kind of answer for a schema id, and DWN1's is `downstream`. Every
    kind it names is one of the layer's kinds of answer."""
    schemas = s.lab().SCHEMAS
    assert schemas["poisson.downstream/1"] == "downstream"
    for schema, kind in schemas.items():
        assert isinstance(schema, str) and kind in text.KINDS, f"{schema!r} is read as {kind!r}"


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_1_an_answer_in_dwn1s_schema_is_worded(catalogue: s.Catalogue, name: str) -> None:
    """F5.1: each of F7's answers carries DWN1's document in `poisson.downstream/1`, and is
    worded as a downstream answer."""
    result = catalogue.answers[name]
    assert json.loads(result.envelope)["schema"] == s.SCHEMA
    answer = s.lab().downstream(result, label=LABEL)
    assert (answer.kind, answer.word) == ("downstream", "downstream")
    assert answer.lines[0].text == result.words.headline


def _is_the_newer_version_answer(answer: Any, result: Any) -> None:
    w = s.lab()
    assert isinstance(answer, w.Answer)
    assert answer.word is None, f"a document F5 does not read got the word {answer.word!r}"
    assert s.lines_of(answer) == [(text.NEWER_VERSION, None)], "the answer is not the newer-version line alone"
    assert tuple(answer.rows) == (), "a document F5 does not read gave data rows"
    assert answer.next is None
    # No verdict word anywhere: not in what is shown, and none the guard would accept.
    shown = " ".join(s.said(answer)).lower()
    for word in text.VERDICT_WORDS:
        assert not re.search(rf"(?<!\w){re.escape(word)}(?!\w)", shown), f"the verdict word {word!r} is shown"
    assert tuple(answer.allowed.verdict_words) == ()
    for sentence in s.sentences_of(result):
        assert sentence not in shown, "a sentence of a document F5 does not read was shown"


UNKNOWN_SCHEMAS = [
    "poisson.downstream/2",
    "poisson.downstream/10",
    "poisson.downstream/0",
    "poisson.downstream",
    "poisson.downstream/",
    "poisson.upstream/1",
    "poisson-prove.diff/2",
    "poisson-prove.diff/1",
    "poisson-trace.where/1",
    "downstream",
    "",
]


def _is_the_too_new_answer(answer: Any, result: Any, found: str) -> None:
    """The newer-tool sentence alone, for a tool's document newer than the lab reads: the word
    `None`, no data rows, no verdict word, none of the document's own sentences, and not the line
    that says to upgrade the lab."""
    w = s.lab()
    assert isinstance(answer, w.Answer)
    assert answer.word is None, f"a document F5 does not read got the word {answer.word!r}"
    lines = [text_ for text_, _ in s.lines_of(answer)]
    assert t.is_too_new(lines, found), lines
    assert tuple(answer.rows) == (), "a document F5 does not read gave data rows"
    assert answer.next is None
    shown = " ".join(s.said(answer)).lower()
    for word in text.VERDICT_WORDS:
        assert not re.search(rf"(?<!\w){re.escape(word)}(?!\w)", shown), f"the verdict word {word!r} is shown"
    assert tuple(answer.allowed.verdict_words) == ()
    for sentence in s.sentences_of(result):
        assert sentence not in shown, "a sentence of a document F5 does not read was shown"


@pytest.mark.parametrize("schema", UNKNOWN_SCHEMAS)
def test_f5_1_an_unknown_schema_id_or_major_gives_the_newer_version_line(schema: str) -> None:
    """F5.1: a schema id `downstream` does not read, or a major it does not know, gives the word
    `None` and no verdict word anywhere. Graph's `poisson.downstream` at a higher major than
    `downstream` reads gives the newer-tool sentence; any other id (another family, a Prove
    document, an older major, no major) gives the newer-version line. (It catches an unknown
    `diff/2` document that gives a verdict word.)"""
    result = answered(document=s.envelope(schema))
    answer = s.lab().downstream(result, label=LABEL)
    if t.newer(schema, s.SCHEMA):
        _is_the_too_new_answer(answer, result, schema)
    else:
        _is_the_newer_version_answer(answer, result)


@pytest.mark.parametrize("name", s.answer_names())
@pytest.mark.parametrize("schema", ["poisson.downstream/2", "poisson.downstream.v2/1"])
def test_f5_1_every_fixture_in_a_newer_major_gives_the_newer_version_line(catalogue: s.Catalogue, name: str, schema: str) -> None:
    """F5.1: the same for each of F7's answers, its own document rewritten: with a major this
    version does not know, the newer-tool sentence; with an id of another family, the newer-version
    line."""
    result = catalogue.answers[name]
    document = json.loads(result.envelope)
    document["schema"] = schema
    newer = s.with_document(result, json.dumps(document))
    answer = s.lab().downstream(newer, label=LABEL)
    if t.newer(schema, s.SCHEMA):
        _is_the_too_new_answer(answer, result, schema)
    else:
        _is_the_newer_version_answer(answer, result)


NO_SCHEMA = {
    "no schema key": json.dumps({"id": "made-up"}),
    "a schema that is a number": json.dumps({"schema": 1}),
    "a schema that is null": json.dumps({"schema": None}),
    "a schema that is a list": json.dumps({"schema": [s.SCHEMA]}),
    "a list, not an object": json.dumps([{"schema": s.SCHEMA}]),
    "a number": "3",
    "a string": json.dumps(s.SCHEMA),
    "not JSON": "{this is not json",
    "nothing": "",
    "the schema under another key": json.dumps({"format": s.SCHEMA}),
    "the schema only under an underscore key": json.dumps({"_schema": s.SCHEMA}),
}


@pytest.mark.parametrize("document", NO_SCHEMA.values(), ids=NO_SCHEMA.keys())
def test_f5_1_a_document_with_no_schema_to_check_is_not_read(document: str) -> None:
    """F5.1: F5 reads a document only after checking its `schema`. One with no schema that can be
    checked is a document whose schema it does not read: the newer-version line, never a raise,
    never F7's sentences."""
    result = answered(document=document)
    _is_the_newer_version_answer(s.lab().downstream(result, label=LABEL), result)


def test_f5_1_the_same_answer_in_dwn1s_schema_is_worded() -> None:
    """F5.1: the hand-built answer the cases above rewrite is worded when its schema is DWN1's,
    so what they see is the schema's doing."""
    result = answered()
    answer = s.lab().downstream(result, label=LABEL)
    assert answer.word == "downstream" and s.lines_of(answer)[0] == (s.HEADLINE, text.TOOL)


def _odd_contents() -> dict[str, Any]:
    long = "x" * 5000
    return {
        "an item with no keys": answered(changed=[{}], reaches=[{}], scenarios=[{}], not_on_map=[{}], unmatched=[{}]),
        "values that are null": answered(
            changed=[{"node": None, "status": None}],
            reaches=[{"node": None, "kind": None}],
            scenarios=[{"scenario": None, "outcome": None, "reason": None, "runs": None, "reaching": None}],
            not_on_map=[{"name": None, "reason": None, "nearest": None}],
            unmatched=[{"path": None, "repo_described": None}],
        ),
        "an outcome and a status F7 does not have": answered(
            changed=[s.changed("service:billing", "exploded")], scenarios=[s.scenario("refund_request", "exploded", 3)]
        ),
        "counts that are not counts": answered(
            scenarios=[
                s.scenario("a", "reached", "many"),  # type: ignore[arg-type]
                s.scenario("b", "reached", -1),
                s.scenario("c", "reached", 1.5),  # type: ignore[arg-type]
                s.scenario("d", "reached", True),
                s.scenario("e", "reached", 10**30),
            ]
        ),
        "names that are not text": answered(
            changed=[s.changed(7)],  # type: ignore[arg-type]
            reaches=[s.reach(["tool:x"], {"kind": "tool"})],  # type: ignore[arg-type]
            not_on_map=[{"name": "billng", "reason": "no_match", "nearest": "billing"}],
        ),
        "left out counts that are odd": answered(left_out={"changed": -4, "scenarios": 10**12}),
        "empty and very long text": answered(
            headline="", lines=[("reached", "", None), ("not_seen", long, None)], changed=[s.changed(""), s.changed(long)], ran=""
        ),
        "text that is not ASCII, and control characters": answered(
            headline="Ça dépend — 3 scénarios \x1b[2J\x00",
            lines=[("reached", "‮ ퟿", "\x07")],
            scenarios=[s.scenario("réclamation\x1b]0;x\x07", "reached", 3)],
        ),
        "an about word F7 does not have": answered(lines=[("something_new", "A sentence of a later F7.", "poisson later")]),
        "a document with more in it": answered(document=s.envelope(counts=None, walk=[1, 2], asked="?", layer={"state": 7})),
        "a refusal with odd text": refused(sentence="", next="", library="\x1b[31m", ran=""),
        "a refusal with an error word F7 does not have": refused(error="exploded", reason="exploded"),
    }


ODD = (
    "an item with no keys",
    "values that are null",
    "an outcome and a status F7 does not have",
    "counts that are not counts",
    "names that are not text",
    "left out counts that are odd",
    "empty and very long text",
    "text that is not ASCII, and control characters",
    "an about word F7 does not have",
    "a document with more in it",
    "a refusal with odd text",
    "a refusal with an error word F7 does not have",
)


@pytest.mark.parametrize("what", ODD)
def test_f5_1_no_function_raises_for_a_documents_content(what: str) -> None:
    """F5.1: `downstream` never raises for what a document holds. It returns an answer: F7's own
    lines, or the newer-version line."""
    assert tuple(_odd_contents()) == ODD
    result = _odd_contents()[what]
    answer = s.lab().downstream(result, label=LABEL)
    assert isinstance(answer, s.lab().Answer)
    assert answer.word in ("downstream", "refused", "not here", None)
    if answer.word is None:
        assert s.lines_of(answer) == [(text.NEWER_VERSION, None)]
    for line in answer.lines:
        assert isinstance(line.text, str)
    for row in answer.rows:
        assert isinstance(row.label, str) and all(isinstance(value, str) for value in row.values)
    # And the guard takes what it was given without raising.
    guarded = s.lab().guard(("1 scenario is reached.",), answer)
    assert isinstance(guarded, s.lab().Guarded)


# --- F5.2 -------------------------------------------------------------------------------------------

UNDERSCORE = {
    "_node": "service:planted",
    "_status": "dead_end",
    "_kind": "planted",
    "_scenario": "planted_scenario",
    "_outcome": "reached",
    "_runs": 987,
    "_name": "planted_name",
    "_nearest": ("planted_near",),
    "_path": "planted:path.py",
    "_timed_out": True,
    "_": "planted",
    "__runs__": 654,
}


def _planted(more: dict[str, Any]) -> Any:
    def change(name: str, item: dict[str, Any]) -> dict[str, Any]:
        return {**more, **item, **more}

    return change


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_2_underscore_keys_in_the_lists_change_nothing(catalogue: s.Catalogue, name: str) -> None:
    """F5.2 (KT13): no function reads a key that starts with `_`. Adding such keys to every
    item of F7's lists, and changing them, changes nothing of the answer or of what the guard
    accepts."""
    result = catalogue.answers[name]
    w = s.lab()
    plain = s.view(w.downstream(result, label=LABEL))
    once = s.view(w.downstream(s.with_lists(result, _planted(UNDERSCORE)), label=LABEL))
    other = {key: ("other" if isinstance(value, str) else 321) for key, value in UNDERSCORE.items()}
    twice = s.view(w.downstream(s.with_lists(result, _planted(other)), label=LABEL))
    assert once == plain, "a key that starts with `_` changed the answer"
    assert twice == plain, "changing a key that starts with `_` changed the answer"


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_2_underscore_keys_in_the_document_change_nothing(catalogue: s.Catalogue, name: str) -> None:
    """F5.2: the same for DWN1's document: keys that start with `_`, at the top and inside,
    added, changed and removed."""
    result = catalogue.answers[name]
    w = s.lab()
    plain = s.view(w.downstream(result, label=LABEL))
    document = json.loads(result.envelope)
    for planted in ({"_schema": "poisson.downstream/9", "_note": 1}, {"_schema": None, "_counts": {"changed": 99}}):
        held = {**document, **planted}
        if isinstance(held.get("counts"), dict):
            held["counts"] = {**held["counts"], "_changed": 99, "_scenarios": {"total": 99}}
        assert s.view(w.downstream(s.with_document(result, json.dumps(held)), label=LABEL)) == plain


def test_f5_2_a_value_under_an_underscore_key_is_in_no_row_and_is_not_accepted() -> None:
    """F5.2: what an underscore key holds reaches neither a data row nor the allowed set: a
    sentence that quotes it is dropped."""
    result = s.with_lists(answered(), _planted(UNDERSCORE))
    answer = s.lab().downstream(result, label=LABEL)
    shown = " ".join(s.said(answer))
    for value in ("planted", "987", "654"):
        assert value not in shown, f"{value!r} was read from a key that starts with `_`"
    s.dropped(("refund_request has 987 runs.",), answer, 2)
    s.dropped(("`planted_scenario` is reached.",), answer, 7)
    s.passes(("refund_request has 24 runs.",), answer)


# --- F5.3 -------------------------------------------------------------------------------------------


def test_f5_3_the_watch_sees_a_clock_a_file_a_socket_and_a_program(tmp_path: Path) -> None:
    """F5.3's harness: with the watch closed, the clock, the filesystem, the network and other
    programs each raise."""
    tries = {
        "time.time": lambda: time.time(),
        "time.monotonic": lambda: time.monotonic(),
        "datetime.now": lambda: dt.datetime.now(dt.UTC),
        "date.today": lambda: dt.date.today(),
        "open": lambda: open(tmp_path / "x", "w"),  # noqa: SIM115
        "Path.read_text": lambda: (tmp_path / "x").read_text(),
        "listdir": lambda: list(tmp_path.iterdir()),
        "socket": lambda: socket.create_connection(("127.0.0.1", 9), timeout=0.1),
        "a program": lambda: subprocess.run([sys.executable, "-c", "pass"], check=False),
    }
    for what, attempt in tries.items():
        with s.closed(), pytest.raises(s.Closed):
            attempt()
            pytest.fail(f"the watch did not see {what}")
    # And open again afterwards.
    assert time.time() > 0 and dt.datetime.now(dt.UTC).year > 2000
    (tmp_path / "x").write_text("x")


def _three_times(call: Any) -> None:
    """Once in the open, so anything the module loads late is loaded; then twice closed."""
    first = call()
    with s.closed():
        second = call()
        third = call()
    assert second == first, "the answer differs with the clock, the files and the network closed"
    assert third == second, "the same inputs gave two answers"


@pytest.mark.parametrize("name", s.answer_names())
def test_f5_3_downstream_is_pure_on_every_answer(catalogue: s.Catalogue, name: str) -> None:
    """F5.3: with the clock, the filesystem and sockets patched to raise, each of F7's answers
    is worded the same, twice."""
    result = catalogue.answers[name]
    _three_times(lambda: s.view(s.lab().downstream(result, label=LABEL)))


@pytest.mark.parametrize("name", s.refusal_names())
def test_f5_3_downstream_is_pure_on_every_refusal(catalogue: s.Catalogue, name: str) -> None:
    """F5.3: the same for each of F7's refusals."""
    result = catalogue.refusals[name]
    _three_times(lambda: s.view(s.lab().downstream(result, label=LABEL)))


def test_f5_3_downstream_is_pure_on_a_document_it_does_not_read() -> None:
    """F5.3: and for a document in a schema it does not read."""
    result = answered(document=s.envelope("poisson.downstream/2"))
    _three_times(lambda: s.view(s.lab().downstream(result, label=LABEL)))


GUARDED = [
    ("1 scenario is reached.",),
    ("refund_request is reached with 24 runs.", "seat_change is not seen in 31 runs."),
    ("About 3 scenarios are reached.",),
    ("All 3 scenarios should be safe.",),
    ("`no_such_name` is reached.",),
    ("", "x\ny"),
]


@pytest.mark.parametrize("sentences", GUARDED)
def test_f5_3_the_guard_is_pure(sentences: tuple[str, ...]) -> None:
    """F5.3: the guard reads no file, no clock and no network, and gives the same answer for the
    same inputs."""
    answer = s.lab().downstream(answered(), label=LABEL)

    def call() -> tuple[Any, Any]:
        guarded = s.lab().guard(sentences, answer)
        return guarded.shown, guarded.reason

    _three_times(call)


def test_f5_3_the_labs_own_lines_and_the_formatter_are_pure() -> None:
    """F5.3: `lab_line`, `fmt` and `points_up` too."""
    w = s.lab()
    when = dt.datetime(2026, 11, 21, 8, 0, tzinfo=dt.UTC)

    def call() -> list[str]:
        return [
            w.lab_line("no_model", command="/downstream prompts/refunds.md"),
            w.lab_line("folder", folder="~/path/to/cs-agents", system="cs-agents"),
            w.lab_line("worded_by", model="qwen3:4b-instruct-2507-q4_K_M", where="on this machine", kind="downstream"),
            w.lab_line("guard_note", reason=text.REASONS[2]),
            w.lab_line("first_run"),
            w.points_up(0.1684),
            *(w.fmt(kind, value) for kind, value in (("count", 4200), ("points", 0.168), ("limit", 0.1684), ("money", 1.63), ("q", 0.004), ("duration", 100), ("time", when))),
        ]

    _three_times(call)


def test_f5_3_the_module_loads_nothing_but_the_standard_library() -> None:
    """F5.3: the words layer depends on the standard library only. Imported alone, in a Python of
    its own, it loads no tool, no MCP SDK, no model package and nothing else of the lab's that
    would."""
    code = (
        "import sys\n"
        "before = set(sys.modules)\n"
        "import poisson_labs.words\n"
        "print('\\n'.join(sorted(set(sys.modules) - before)))\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    loaded = [name for name in done.stdout.split() if name]
    assert "poisson_labs.words" in loaded
    for name in loaded:
        top = name.split(".")[0]
        assert top in sys.stdlib_module_names or top == "poisson_labs", f"importing the words layer loaded {name}"
        if top == "poisson_labs":
            assert name == "poisson_labs" or name == "poisson_labs.words" or name.startswith("poisson_labs.words."), (
                f"importing the words layer loaded {name}"
            )
