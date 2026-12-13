"""F4.23 to F4.26: `/downstream`. Which question each typed form asks F7; F7's sentences
printed unchanged; names as data rows; and a folder with no setup file."""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from f4_support import (
    HEADLINE,
    HERE_COMMAND,
    LEARNED,
    NO_SETUP,
    RAN,
    SENTENCES,
    Box,
    after_home,
    answered,
    in_order,
    refused,
    row_values,
    said,
    squeeze,
)
from f4_words import LEARN

TRUE = {"COLORTERM": "truecolor"}
BLANK: dict[str, Any] = {"node": None, "change_kind": None, "files": [], "since": None, "base": None, "head": None, "repo": None}


def ready(box: Box, *entries: object) -> Box:
    box.setup()
    box.file("prompts/refunds.md")
    box.file("agent/tools.py")
    box.file("notes.md")
    box.f7(*(entries or (answered(),)))
    return box


def label_line(text: str) -> str:
    """The label line of the one answer a text holds: `downstream  WHAT WAS ASKED`."""
    lines = [line.strip() for line in text.splitlines() if re.match(r"\s*downstream\s{2,}\S", line)]
    assert len(lines) == 1, f"{len(lines)} label lines:\n{text}"
    return lines[0]


# --- F4.23 ----------------------------------------------------------------------------------------


def forms(box: Box) -> dict[str, tuple[dict[str, Any], str]]:
    """Each typed form of `/downstream`, with the question F7 is asked and what the label line
    reads."""
    project = box.project
    refunds = str(project / "prompts" / "refunds.md")
    outside = str(box.file("elsewhere.md", at=box.outside))
    return {
        "/downstream": ({"ask": "working_tree"}, "the uncommitted changes"),
        "/downstream prompts/refunds.md": ({"ask": "files", "files": [refunds]}, "prompts/refunds.md, as a file"),
        f"/downstream {refunds}": ({"ask": "files", "files": [refunds]}, f"{refunds}, as a file"),
        "/downstream notes.md": ({"ask": "files", "files": [str(project / "notes.md")]}, "notes.md, as a file"),
        "/downstream prompts": ({"ask": "files", "files": [str(project / "prompts")]}, "prompts, as a file"),
        "/downstream booking-service": ({"ask": "node", "node": "booking-service"}, "booking-service, as a part"),
        "/downstream Booking_Service.v2": ({"ask": "node", "node": "Booking_Service.v2"}, "Booking_Service.v2, as a part"),
        "/downstream prompts/missing.md": ({"ask": "node", "node": "prompts/missing.md"}, "prompts/missing.md, as a part"),
        f"/downstream {outside}": ({"ask": "node", "node": outside}, f"{outside}, as a part"),
        "/downstream --file prompts/refunds.md": ({"ask": "files", "files": [refunds]}, "prompts/refunds.md, as a file"),
        "/downstream --file prompts/missing.md": (
            {"ask": "files", "files": [str(project / "prompts" / "missing.md")]},
            "prompts/missing.md, as a file",
        ),
        "/downstream --file prompts/refunds.md agent/tools.py notes.md": (
            {"ask": "files", "files": [refunds, str(project / "agent" / "tools.py"), str(project / "notes.md")]},
            "3 files",
        ),
        "/downstream --part booking-service": ({"ask": "node", "node": "booking-service"}, "booking-service, as a part"),
        "/downstream --part notes.md": ({"ask": "node", "node": "notes.md"}, "notes.md, as a part"),
        "/downstream --part refunds-prompt --kind prompt": (
            {"ask": "node", "node": "refunds-prompt", "change_kind": "prompt"},
            "refunds-prompt, as a part",
        ),
        "/downstream --pr": ({"ask": "pull_request"}, "this pull request"),
        "/downstream --pr main": ({"ask": "pull_request", "base": "main"}, "this pull request, against main"),
        "/downstream --pr origin/release-2": ({"ask": "pull_request", "base": "origin/release-2"}, "this pull request, against origin/release-2"),
    }


FORMS = (
    "/downstream",
    "/downstream prompts/refunds.md",
    "/downstream {an absolute path inside the project}",
    "/downstream notes.md",
    "/downstream prompts",
    "/downstream booking-service",
    "/downstream Booking_Service.v2",
    "/downstream prompts/missing.md",
    "/downstream {an existing file outside the project}",
    "/downstream --file prompts/refunds.md",
    "/downstream --file prompts/missing.md",
    "/downstream --file prompts/refunds.md agent/tools.py notes.md",
    "/downstream --part booking-service",
    "/downstream --part notes.md",
    "/downstream --part refunds-prompt --kind prompt",
    "/downstream --pr",
    "/downstream --pr main",
    "/downstream --pr origin/release-2",
)


@pytest.mark.parametrize("at", range(len(FORMS)), ids=FORMS)
def test_f4_23_each_typed_form_asks_f7_exactly_its_rows_question(box: Box, at: int) -> None:
    ready(box)
    typed, (question, label) = list(forms(box).items())[at]
    before = datetime.now(UTC)
    ran = box.script(typed)
    assert ran.code == 0, ran.said
    asked = box.f7_asked()
    assert len(asked) == 1, f"F7 was asked {len(asked)} times"
    call = asked[0]
    assert call["args"] == [] and call["keys"] == ["now", "project", "question", "setup"]
    assert call["project"] == str(box.project) and call["setup"] is None
    assert call["question_class"].startswith("poisson_labs.downstream")
    asked_for = dict(call["question"])
    asked_for["files"] = [os.path.normpath(one) for one in asked_for["files"]]
    assert asked_for == {**BLANK, **question}
    assert call["now_offset"] == 0.0, "the clock handed to F7 is not in UTC"
    assert before - timedelta(seconds=5) <= datetime.fromisoformat(call["now"]) <= datetime.now(UTC) + timedelta(seconds=5)
    assert label_line(ran.out) == f"downstream  {label}"
    lines = said(after_home(ran.out))
    assert lines[0] == f"downstream  {label}", "the label line is not the answer's first line"


def test_f4_23_a_word_that_is_both_a_file_and_a_parts_name_is_the_file(box: Box) -> None:
    ready(box)
    box.file("booking-service")
    ran = box.script("/downstream booking-service", "/downstream --part booking-service")
    first, second = (one["question"] for one in box.f7_asked())
    assert first == {**BLANK, "ask": "files", "files": [str(box.project / "booking-service")]}
    assert second == {**BLANK, "ask": "node", "node": "booking-service"}
    in_order(ran.out, ["booking-service, as a file", "booking-service, as a part"])


def test_f4_23_more_files_than_one_are_a_data_row(box: Box) -> None:
    ready(box)
    ran = box.script("/downstream --file prompts/refunds.md agent/tools.py notes.md")
    lines = ran.lines
    at = next(i for i, line in enumerate(lines) if "3 files" in line)
    block = "\n".join(lines[at + 1 :])
    for path in ("prompts/refunds.md", "agent/tools.py", "notes.md"):
        assert len([line for line in block.splitlines() if re.fullmatch(rf"\s*(\S+\s{{2,}})?{re.escape(path)}", line)]) == 1, f"{path} is not a value of a data row"
    assert label_line(ran.out) == "downstream  3 files"


@pytest.mark.parametrize("how", ["--dir from another folder", "a subfolder as the folder acted in"])
def test_f4_23_a_path_is_made_absolute_against_the_folder_acted_in(box: Box, how: str) -> None:
    ready(box)
    if how.startswith("--dir"):
        ran = box.script("/downstream prompts/refunds.md", "/downstream --file agent/tools.py", args=("--dir", str(box.project)), cwd=box.outside)
        top = box.project
        expected = [str(top / "prompts" / "refunds.md"), str(top / "agent" / "tools.py")]
    else:
        top = box.project / "prompts"
        box.file("agent/tools.py", at=top)
        ran = box.script("/downstream refunds.md", "/downstream --file agent/tools.py", cwd=top)
        expected = [str(top / "refunds.md"), str(top / "agent" / "tools.py")]
    assert ran.code == 0, ran.said
    asked = box.f7_asked()
    assert [one["project"] for one in asked] == [str(top)] * 2
    assert [os.path.normpath(one["question"]["files"][0]) for one in asked] == expected


def test_f4_23_on_a_terminal_and_in_plain_lines_the_same_question(box: Box) -> None:
    ready(box, answered(), answered())
    ran = box.plain("/downstream --part refunds-prompt --kind prompt")
    asked = box.f7_asked()[0]["question"]
    assert asked == {**BLANK, "ask": "node", "node": "refunds-prompt", "change_kind": "prompt"}
    assert label_line(ran.out) == "downstream  refunds-prompt, as a part"
    with box.terminal(env=TRUE) as term:
        term.home()
        term.submit("/downstream --part refunds-prompt --kind prompt")
        assert box.f7_asked()[0]["question"] == asked
        assert "downstream  refunds-prompt, as a part" in term.text()
        term.leave()


# --- F4.24 ----------------------------------------------------------------------------------------

ODD = (
    'It says "not known", which is never \'none\': 3 of 8 (37.5%) were seen; see ¶8.4.',
    "A sentence with  two spaces, a dash – and a semicolon; then it ends.",
    "1,746 runs have been recorded here since 2026-11-01T00:00:00Z; the last was at 2026-11-20T15:04:09Z.",
)
ROW_LABELS = ("changed", "reaches", "scenarios", "not on map", "unmatched", "next", "more", "ran", "files")


def what_is_left(block: str, known: list[str]) -> str:
    """An answer's text with everything F7 and F5 gave taken out, longest first."""
    left = squeeze(block)
    for one in sorted((squeeze(k) for k in known), key=len, reverse=True):
        left = left.replace(one, " ")
    for label in ROW_LABELS:
        left = re.sub(rf"(?<![\w-]){label}(?![\w-])", " ", left)
    return left.replace("·", " ").strip()


def test_f4_24_an_answer_prints_f7s_headline_and_lines_in_f7s_order_character_for_character(box: Box) -> None:
    sentences = (*SENTENCES, *ODD)
    ready(box, answered(lines=[{"sentence": one} for one in sentences]))
    ran = box.script("/learn off", "/downstream prompts/refunds.md")
    assert ran.code == 0, ran.said
    text = after_home(ran.out)
    for sentence in (HEADLINE, *sentences):
        assert text.count(sentence) == 1, f"F7's sentence is not printed once, character for character: {sentence!r}"
    in_order(text, ["downstream  prompts/refunds.md, as a file", HEADLINE, *sentences, RAN])
    ran_lines = [line for line in text.splitlines() if RAN in line]
    assert len(ran_lines) == 1 and re.fullmatch(rf"\s*ran\s{{2,}}{re.escape(RAN)}", ran_lines[0]), "the ran row is not F7's ran"


@pytest.mark.parametrize("how", ["a script", "plain lines", "a terminal at 80 columns", "a terminal at 120 columns"])
def test_f4_24_no_other_sentence_about_reach_is_printed(box: Box, how: str) -> None:
    ready(box)
    line = "/downstream prompts/refunds.md"
    if how == "a script":
        text = after_home(box.script(line).out)
    elif how == "plain lines":
        text = after_home(box.plain(line).out)
    else:
        with box.terminal(env=TRUE, cols=120 if "120" in how else 80, rows=40) as term:
            term.home()
            term.submit(line)
            text = "\n".join(term.screen.logical())
            term.leave()
    start = text.index("downstream  prompts/refunds.md, as a file")
    block = text[start : text.index(RAN) + len(RAN)]
    values = [
        "downstream",
        "prompts/refunds.md, as a file",
        "learn",
        LEARN["downstream"],
        HEADLINE,
        *SENTENCES,
        "refunds-prompt",
        "cs-agents · agent",
        "lookup_flight · tool",
        "refund_request · reached · 24 runs",
        "seat_change · not seen · 31 runs",
        "lost_bag · not known · runs not known",
        RAN,
        "poisson-graph",
    ]
    assert what_is_left(block, values) == "", "the answer says something F7 did not"
    assert LEARNED in text


def test_f4_24_the_headline_never_gains_what_was_asked_about(box: Box) -> None:
    ready(box, answered(), answered(), answered())
    ran = box.script("/downstream prompts/refunds.md", "/downstream --part refunds-prompt", "/downstream --pr main")
    for line in ran.lines:
        if "reaches" in line and "scenarios" in line:
            assert squeeze(line.strip()) == squeeze(HEADLINE), f"a sentence about reach is not F7's: {line!r}"
        if any(sentence in line for sentence in SENTENCES):
            assert "refunds" not in line and "main" not in line, "a name is inside a sentence"
    assert ran.out.count(HEADLINE) == 3


@pytest.mark.parametrize(
    "error,word,next_step,ran_line",
    [
        ("refused", "refused", HERE_COMMAND, "poisson-graph downstream --working-tree --setup poisson.toml --environment local"),
        ("refused", "refused", None, None),
        ("not_here", "not here", None, None),
        ("bad_request", "refused", "poisson mcp install --accept", None),
    ],
    ids=["refused, with a next step and a command", "refused, with neither", "not here", "a bad request"],
)
def test_f4_24_a_refusal_prints_f7s_sentence_and_next_exactly(box: Box, error: str, word: str, next_step: str | None, ran_line: str | None) -> None:
    sentence = "Poisson does not know which repo this checkout is; it does not guess from a folder's name (see 'here')."
    ready(box, refused(error=error, sentence=sentence, next=next_step, ran=ran_line))
    ran = box.script("/downstream --pr main")
    assert ran.code == 0, ran.said
    text = after_home(ran.out)
    lines = said(text)
    assert re.fullmatch(rf"{word}\s{{2,}}this pull request, against main", lines[0]), f"the word is not {word!r}: {lines[0]!r}"
    assert text.count(sentence) == 1
    known = [word, "this pull request, against main", sentence, "poisson-graph"]
    if next_step:
        assert [line for line in lines if line.startswith("next")] == [line for line in lines if re.fullmatch(rf"next\s{{2,}}{re.escape(next_step)}", line)] != []
        known.append(next_step)
    else:
        assert not [line for line in lines if line.startswith("next")]
    if ran_line:
        assert len([line for line in lines if re.fullmatch(rf"ran\s{{2,}}{re.escape(ran_line)}", line)]) == 1
        known.append(ran_line)
    else:
        assert not [line for line in lines if line.startswith("ran")]
    assert what_is_left(text, known) == "", "the refusal says something F7 did not"
    assert LEARNED not in text and "RepoError" not in text


# --- F4.25 ----------------------------------------------------------------------------------------


def many() -> dict[str, object]:
    return answered(
        lists={
            "changed": {"items": [{"node": "refunds-prompt", "status": "connected"}, {"node": "old-prompt", "status": "dead_end"}]},
            "reaches": {"items": [{"node": f"part-{n:02d}", "kind": "tool"} for n in range(1, 11)], "left_out": 3},
            "scenarios": {
                "items": [
                    {"scenario": "seen_often", "outcome": "reached", "reason": "observed", "runs": 1746, "reaching": 80},
                    {"scenario": "seen_once", "outcome": "reached", "reason": "observed", "runs": 1, "reaching": 1},
                    {"scenario": "counted_none", "outcome": "not_seen", "reason": "no_runs", "runs": 0, "reaching": 0},
                    {"scenario": "count_not_known", "outcome": "reached", "reason": "core", "runs": None, "reaching": None},
                    *[{"scenario": f"scenario-{n:02d}", "outcome": "unknown", "reason": "too_few_runs", "runs": None, "reaching": None} for n in range(5, 13)],
                ]
            },
            "not_on_map": {"items": [{"name": "lookup_flite", "reason": "no_match", "nearest": ["lookup_flight"]}]},
            "unmatched_paths": {"items": [{"path": "cs-agents:docs/notes.md", "repo_described": True}]},
        }
    )


def test_f4_25_a_list_prints_at_most_8_names_then_and_n_more(box: Box) -> None:
    ready(box, many())
    ran = box.script("/downstream prompts/refunds.md")
    lines = after_home(ran.out).splitlines()
    assert row_values(lines, "changed") == ["refunds-prompt", "old-prompt · dead_end"]
    assert row_values(lines, "reaches") == [*(f"part-{n:02d} · tool" for n in range(1, 9)), "and 5 more"]
    scenarios = row_values(lines, "scenarios")
    assert len(scenarios) == 9 and scenarios[-1] == "and 4 more"
    assert [value.split(" · ")[0] for value in scenarios[:8]] == ["seen_often", "seen_once", "counted_none", "count_not_known", *(f"scenario-{n:02d}" for n in range(5, 9))]
    for gone in ("part-09", "part-10", *(f"scenario-{n:02d}" for n in range(9, 13))):
        assert gone not in ran.out, f"{gone} was printed past the eighth name"
    assert row_values(lines, "not on map") == ["lookup_flite · nearest lookup_flight"]
    assert row_values(lines, "unmatched") == ["cs-agents:docs/notes.md"]


def test_f4_25_a_null_run_count_reads_runs_not_known_and_never_0(box: Box) -> None:
    ready(box, many())
    ran = box.script("/downstream prompts/refunds.md")
    scenarios = {value.split(" · ")[0]: value for value in row_values(after_home(ran.out).splitlines(), "scenarios")}
    assert scenarios["count_not_known"] == "count_not_known · reached · runs not known"
    assert scenarios["scenario-05"] == "scenario-05 · not known · runs not known"
    assert scenarios["counted_none"] == "counted_none · not seen · 0 runs"
    assert scenarios["seen_often"] == "seen_often · reached · 1,746 runs" and scenarios["seen_once"] == "seen_once · reached · 1 run"
    for line in ran.lines:
        if "count_not_known" in line or re.search(r"scenario-\d\d", line):
            assert not re.search(r"\b0\b", line), f"a count that is not known was printed as 0: {line!r}"


def test_f4_25_names_appear_only_as_data_rows(box: Box) -> None:
    ready(box, many())
    ran = box.script("/learn off", "/downstream prompts/refunds.md")
    text = after_home(ran.out)
    names = ["refunds-prompt", "old-prompt", *(f"part-{n:02d}" for n in range(1, 9)), "seen_often", "count_not_known", "lookup_flite", "cs-agents:docs/notes.md"]
    for name in names:
        held = [line for line in text.splitlines() if name in line]
        assert len(held) == 1, f"{name} is printed {len(held)} times"
        assert re.fullmatch(rf"\s*((changed|reaches|scenarios|not on map|unmatched)\s{{2,}})?{re.escape(name)}( · .*)?", held[0]), f"{name} is not alone in a data row: {held[0]!r}"
    for sentence in (HEADLINE, *SENTENCES):
        assert sentence in text


def test_f4_25_a_list_with_no_items_is_not_printed(box: Box) -> None:
    ready(box, answered(lists={"changed": {"items": [{"node": "refunds-prompt", "status": "connected"}]}}))
    ran = box.script("/downstream prompts/refunds.md")
    lines = [line.strip() for line in after_home(ran.out).splitlines()]
    assert len([line for line in lines if re.fullmatch(r"changed\s{2,}refunds-prompt", line)]) == 1
    for label in ("reaches", "scenarios", "not on map", "unmatched"):
        assert not [line for line in lines if re.match(rf"{label}\s{{2,}}", line) or line == label], f"an empty {label} row was printed"


def test_f4_25_on_a_terminal_too(box: Box) -> None:
    ready(box, many())
    with box.terminal(env=TRUE, rows=50) as term:
        term.home()
        term.submit("/downstream prompts/refunds.md")
        lines = term.screen.logical()
        term.leave()
    assert row_values(lines, "reaches") == [*(f"part-{n:02d} · tool" for n in range(1, 9)), "and 5 more"]
    assert "scenario-09" not in "\n".join(lines) and "runs not known" in "\n".join(lines)


# --- F4.26 ----------------------------------------------------------------------------------------

NO_SETUP_FORMS = (
    "/downstream",
    "/downstream prompts/refunds.md",
    "/downstream booking-service",
    "/downstream --file prompts/refunds.md agent/tools.py",
    "/downstream --part booking-service",
    "/downstream --pr",
    "/downstream --pr main",
)


@pytest.mark.parametrize("typed", NO_SETUP_FORMS)
def test_f4_26_with_no_setup_file_it_prints_f7s_sentence_and_dwn1_is_asked_nothing(box: Box, typed: str) -> None:
    """With the real F7."""
    box.file("prompts/refunds.md")
    box.file("agent/tools.py")
    before = box.picture()
    ran = box.script(typed, "/help")
    assert ran.code == 0, ran.said
    text = after_home(ran.out)
    assert text.count(NO_SETUP) == 1, "F7's no_setup sentence is not printed"
    assert re.match(r"not here\s{2,}\S", said(text)[0]), f"the word is not 'not here': {said(text)[0]!r}"
    assert len(box.f7_asked()) == 1
    assert box.dwn1_asked() == [], "DWN1 was asked something"
    assert box.programs() == [] and box.git_runs() == []
    assert box.picture() == before
    assert "the commands and the keys" in ran.out


def test_f4_26_the_harness_sees_dwn1_asked(box: Box) -> None:
    """The check above can fail: with a setup file, the same question reaches DWN1."""
    box.setup()
    box.file("prompts/refunds.md")
    ran = box.script("/downstream prompts/refunds.md")
    assert ran.code == 0, ran.said
    assert len(box.dwn1_asked()) >= 1 and NO_SETUP not in ran.out
