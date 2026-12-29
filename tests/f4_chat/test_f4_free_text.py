"""F4's free text about a verdict or where runs die, teaching, Enter, and the look.

F4.55's part about ROUTE, and F4.57, F4.59, F4.60 and F4.61. The chat runs on the real
`poisson_labs.words`, so the guard here is F5's own: the ban on numbers, `guard_no_numbers`,
which the chat calls and not `guard`.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

pytest.register_assert_rewrite("f4_verdict_where")

import f4_verdict_where as f  # noqa: E402
import f5_documents as d  # noqa: E402
from f4_verdict_where import ARM, CHANGE_2, CHANGE_3, SCENARIO, Lab, answer, holds, row  # noqa: E402
from f4_support import COBALT, in_order, squeeze  # noqa: E402

pytest_plugins = ("f4_verdict_where",)

MOVED = "refund_request: resolved fell from 11 of 12 to 4 of 12. How sure: very sure."
OTHERS = "The other 3 showed no significant change. A run this size can miss a small one."
STEP = "5 of 8 conversations that did not resolve in refund_request ended at step 3, the issue_refund tool call."
NOT_ASKED = "Trace was not asked whether they end at different steps; that needs the hazard ratio worth catching."
DIFFERENT = "Trace: where they end is different; runs die earlier in the change than in the baseline (log-rank, p = 0.004)."
ASKED = "did my last change make things worse?"


def routed(lab: Lab, command: str, args: list[str], sentences: Any = None, **more: Any) -> None:
    lab.box.model(route=[{"command": command, "args": args}], word=[{"sentences": sentences, **more}])


def asked(lab: Lab, what: str) -> list[dict[str, Any]]:
    return lab.box.model_asked(what)


# --- F4.57 --------------------------------------------------------------------------------------------


def test_f4_57_free_text_routed_to_verdict_makes_one_word_call_after_the_fixed_lines(lab: Lab) -> None:
    """F4.57: one ROUTE call; the routed command echoed and run as typed; its fixed lines
    printed; then one WORD call; the sentences under the fixed lines, before the rows, with the
    verdict's worded-by line; and the `next` row last."""
    lab.quiet()
    sentence = "refund_request got worse, and Prove is very sure."
    routed(lab, "/verdict", [], [sentence], mark="[F4 WORD IS CALLED]")
    ran = lab.script(ASKED)
    lines = answer(ran)
    assert [one["what"] for one in lab.box.model_asked() if one["what"] in ("route", "word")] == ["route", "word"]
    assert asked(lab, "route")[0]["request"]["question"] == ASKED
    assert lines[0] == "→ /verdict"
    in_order(squeeze(ran.out), ["→ /verdict", 'worse 1 of 4 scenarios got worse after "tighten the refund prompt": refund_request', MOVED, OTHERS,
                                "[F4 WORD IS CALLED]", sentence, f.WORDED_VERDICT, "more /stats", "ran ", "next /where refund_request"])
    assert ran.out.count(sentence) == 1 and ran.out.count("worded by") == 1
    request = asked(lab, "word")[0]["request"]
    assert request["question"] == ASKED
    assert MOVED in request["lines"] and OTHERS in request["lines"], "WORD is given the answer's fixed lines"
    assert lab.paths("O33") == [f"/comparisons/{CHANGE_3}"]


def test_f4_57_the_routed_answer_is_the_typed_answer(lab: Lab) -> None:
    lab.quiet()
    typed = answer(lab.script("/verdict 2"))
    routed(lab, "/verdict", ["2"])
    by_model = answer(lab.script("was change 2 any worse"))
    assert by_model[0] == "→ /verdict 2" and by_model[1:] == typed


def test_f4_57_free_text_routed_to_where_carries_traces_worded_by_line(lab: Lab) -> None:
    lab.quiet()
    sentence = "Most of them ended at issue_refund."
    plain = "The conversations in refund_request ended at issue_refund."
    routed(lab, "/where", [], [plain])
    ran = lab.script("where do my runs die?")
    in_order(squeeze(ran.out), ["→ /where", STEP, NOT_ASKED, "Seed 105 is worth opening", plain, f.WORDED_WHERE, "open ", "ran "])
    assert len(asked(lab, "word")) == 1 and f.WORDED_VERDICT not in ran.out
    routed(lab, "/where", [], [sentence])
    dropped = lab.script("where do my runs die?")
    assert sentence not in dropped.out and "the model's sentence was left out: it said all, none, most or the like." in dropped.out


@pytest.mark.parametrize("sentences", [
    ["11 of 12 resolved before the change."],
    ["refund_request fell from 11 of 12 to 4 of 12."],
    ["13 of 24 now fail."],
    ["refund_request got worse.", "It could not have seen a change smaller than 33.4 points."],
    ["refund_request got worse in four conversations."],
], ids=lambda s: s[-1][:40])
def test_f4_57_a_sentence_with_a_number_is_never_printed_and_the_note_says_why(lab: Lab, sentences: list[str]) -> None:
    """F4.57: a sentence with a number is never printed, even a number the tool's own lines
    give; the whole of what the model wrote is dropped; the guard's note says why. The chat calls
    `guard_no_numbers`, not `guard`. (It catches a model's "13 of 24 now fail" printed.)"""
    lab.quiet()
    routed(lab, "/verdict", [], sentences)
    ran = lab.script(ASKED)
    for sentence in sentences:
        assert sentence not in ran.out and squeeze(sentence) not in squeeze(ran.out)
    assert f.NO_NUMBER_NOTE in ran.out and "worded by" not in ran.out
    assert len(asked(lab, "word")) == 1, "WORD was called again to mend a dropped sentence"
    holds(ran.out, [MOVED, OTHERS, f.NO_NUMBER_NOTE])
    assert row(answer(ran), "next") == "/where refund_request", "the fixed lines and rows stand as they were"


def test_f4_57_the_questions_words_are_added_to_the_allowed_names(lab: Lab) -> None:
    """F4.57 (W2): before calling the guard the chat adds the words of the question to
    `answer.allowed.names`. A name the question holds passes; one neither the question nor the
    answer holds is dropped."""
    lab.quiet()
    question = "did my_new_prompt make refund_request worse?"
    routed(lab, "/verdict", [], ["my_new_prompt made refund_request worse."])
    ran = lab.script(question)
    assert "my_new_prompt made refund_request worse." in ran.out and f.WORDED_VERDICT in ran.out
    routed(lab, "/verdict", [], ["another_prompt made refund_request worse."])
    other = lab.script(question)
    assert "another_prompt" not in other.out and "the model's sentence was left out: it held a name the tool did not give." in other.out


def test_f4_57_a_verdict_word_the_answer_does_not_hold_is_dropped(lab: Lab) -> None:
    lab.quiet()
    routed(lab, "/verdict", [], ["refund_request is too small to tell."])
    ran = lab.script(ASKED)
    assert "is too small to tell" not in ran.out and "the model's sentence was left out: it held a verdict word the tool did not give." in ran.out


def test_f4_57_stats_makes_no_word_call(lab: Lab) -> None:
    """F4.57: `/stats` is not worded: its rows are the held numbers."""
    routed(lab, "/stats", [], ["A sentence nobody asked for."])
    ran = lab.script("show me the statistics")
    assert answer(ran)[0] == "→ /stats"
    assert len(asked(lab, "route")) == 1 and asked(lab, "word") == []
    assert "A sentence nobody asked for." not in ran.out and "worded by" not in ran.out
    assert "could see" in ran.out


def test_f4_57_a_refusal_and_a_not_measured_answer_are_not_worded_with_a_verdict(labs: Any) -> None:
    """A routed command the server refuses prints the contract's sentence; nothing is worded
    under an answer that has no document to word."""
    lab = labs()
    lab.quiet()
    routed(lab, "/verdict", ["99"], ["It got worse."])
    ran = lab.script("did change 99 make it worse")
    assert f.NOT_FOUND in ran.out and "It got worse." not in ran.out and asked(lab, "word") == []


def test_f4_57_a_slash_command_still_makes_no_model_call(lab: Lab) -> None:
    """F4.19 with the three commands: a slash command makes no model call, typed or run by
    Enter."""
    routed(lab, "/verdict", [], ["A sentence nobody asked for."])
    ran = lab.script("/verdict", "", "/stats", "/where --change 2", "/verdict 2")
    assert ran.code == 0 and "› /where refund_request" in ran.out
    assert asked(lab, "route") == [] and asked(lab, "word") == []
    assert "A sentence nobody asked for." not in ran.out and "worded by" not in ran.out


def test_f4_57_a_question_asking_to_run_or_plan_is_answered_by_none_of_the_three(lab: Lab) -> None:
    """ROUTE's `none` gives F5's no-route line, and nothing is read."""
    lab.box.model(route=[{"command": "none", "args": []}], word=[{"sentences": ["A sentence."]}])
    ran = lab.script("run the comparison again")
    assert "I could not match that to a command. Closest command:" in ran.out
    assert lab.asked("O33", "O37", "O36") == [] and asked(lab, "word") == []


def test_f4_57_route_is_offered_the_three_commands(lab: Lab) -> None:
    """ROUTE's "may name" set grows by the three commands.

    F15 lets a model name `/plan fix`, so `/plan` may be offered. `/keys` is listed with the
    setup commands and a model may name its bare form, so it may be offered too. No other later
    command (`/setup`, `/login`, `/history`) is."""
    routed(lab, "/verdict", [])
    lab.script(ASKED)
    offered = [one.get("name") if isinstance(one, dict) else str(one) for one in asked(lab, "route")[0]["request"]["commands"]]
    later = set(f.STILL_LATER) - {"/plan", "/keys"}
    assert set(f.STAGE_4) <= set(offered) and not set(offered) & later


# --- F4.55: ROUTE and the hazard ratio ------------------------------------------------------------------


def test_f4_55_route_gives_a_hazard_ratio_only_when_the_question_holds_the_number(lab: Lab) -> None:
    """F4.55: a number for `--hazard-ratio` is copied only when the question holds
    it. A model that turns "is it different?" into `--hazard-ratio 1.5` has made the number up:
    no request carries it."""
    lab.quiet()
    routed(lab, "/where", ["--hazard-ratio", "1.5"])
    made_up = lab.script("is it different from the baseline?")
    assert not any("max_mde_hr" in seen.query for seen in lab.reads("O36", "O37"))
    assert "Trace:" not in made_up.out and "1.5" not in made_up.out.split("\n", 3)[-1].replace("11.5", "")
    held = lab.script("is it different? a hazard ratio of 1.5 is worth catching")
    assert [seen.query.get("max_mde_hr") for seen in lab.reads("O37")][-1] == "1.5"
    assert squeeze(DIFFERENT) in squeeze(held.out)
    assert answer(held)[0] == "→ /where --hazard-ratio 1.5"


# --- F4.59 --------------------------------------------------------------------------------------------


def items(text: str) -> list[str]:
    return [line for line in text.splitlines() if "not yet" in line or re.search(r"\bdone\b", line)]


def test_f4_59_learn_lists_three_items(lab: Lab) -> None:
    """F4.59: `/learn` lists downstream, the comparison and how to read its verdict, and where
    runs die, each with the command that does it. (It catches "a baseline · not yet".)"""
    listed = items("\n".join(answer(lab.script("/learn"))))
    assert len(listed) == 3, listed
    assert sum("/downstream" in line for line in listed) == 1 and sum("/verdict" in line for line in listed) == 1 and sum("/where" in line for line in listed) == 1
    assert all("not yet" in line for line in listed)
    assert not any("baseline" in line.lower() or "conversation" in line.lower().replace("conversations", "") for line in listed)


def test_f4_59_each_note_prints_once_before_the_first_answer_of_its_kind(lab: Lab) -> None:
    """F4.59: the comparison note before the first verdict answer's word, the where note before
    the first where answer's; each once; the progress line counts three."""
    notes = f.words().LEARN
    ran = lab.script("/verdict", "/where", "/verdict 2", "/where --change 2", "/learn")
    text = "\n".join(answer(ran))
    in_order(squeeze(text), [squeeze(notes["verdict"]), "worse 1 of 4 scenarios got worse", f.LEARNED_1,
                             squeeze(notes["where"]), "ended refund_request got worse in change #3", f.LEARNED_2])
    assert squeeze(text).count(squeeze(notes["verdict"])) == 1 and squeeze(text).count(squeeze(notes["where"])) == 1
    assert text.count("learned ") == 2 and "learned 1 of 1" not in text and not re.search(r"learned \d of 5", text)
    note = next(line for line in text.splitlines() if notes["verdict"][:40] in line)
    assert re.match(r"learn\s{2,}", note)
    listed = items(text)
    done = [line for line in listed if re.search(r"\bdone\b", line)]
    assert len(listed) == 3 and len(done) == 2 and "/downstream" not in "".join(done)
    later = lab.script("/verdict", "/where")
    assert notes["verdict"][:40] not in later.out and notes["where"][:40] not in later.out and "learned " not in later.out


def test_f4_59_a_routed_answer_teaches_too(lab: Lab) -> None:
    routed(lab, "/where", [])
    ran = lab.script("where do my runs die")
    in_order(squeeze(ran.out), ["→ /where", squeeze(f.words().LEARN["where"]), "ended ", f.LEARNED_1])


def test_f4_59_a_refusal_leaves_the_item_not_yet_done(lab: Lab) -> None:
    """F4.59: a refusal teaches nothing."""
    ran = lab.script("/verdict 99", "/where no_such_scenario", "/learn")
    text = "\n".join(answer(ran))
    assert f.words().LEARN["verdict"][:40] not in text and f.words().LEARN["where"][:40] not in text and "learned " not in text
    assert all("not yet" in line for line in items(text)) and len(items(text)) == 3
    after = lab.script("/verdict")
    assert f.words().LEARN["verdict"][:40] in squeeze(after.out) and f.LEARNED_1 in after.out


def test_f4_59_a_not_measured_answer_leaves_the_item_not_yet_done(labs: Any) -> None:
    """F4.59: a not-measured answer teaches nothing."""
    lab = labs(f.world(comparisons=False))
    ran = lab.script("/verdict", "/learn")
    text = "\n".join(answer(ran))
    assert "No change has been measured against the baseline" in text
    assert f.words().LEARN["verdict"][:40] not in text and "learned " not in text
    assert all("not yet" in line for line in items(text))


def test_f4_59_learn_off_stops_the_stage_4_notes(lab: Lab) -> None:
    lab.quiet()
    ran = lab.script("/verdict", "/where")
    assert f.words().LEARN["verdict"][:40] not in ran.out and f.words().LEARN["where"][:40] not in ran.out and "learned " not in ran.out


# --- F4.60 --------------------------------------------------------------------------------------------


def test_f4_60_after_a_verdict_in_which_a_scenario_moved_enter_runs_where_echoed_first(lab: Lab) -> None:
    """F4.60: after a verdict in which a scenario moved, Enter on an empty prompt runs
    `/where {scenario}`, echoed first."""
    lab.quiet()
    ran = lab.script("/verdict", "")
    lines = answer(ran)
    at = lines.index("› /where refund_request")
    assert re.fullmatch(rf"where\s{{2,}}{SCENARIO}", lines[at + 1]), "it ran as typed: a scenario was named"
    holds("\n".join(lines[at:]), [STEP, NOT_ASKED])
    assert lab.paths("O37")[0] == f"/comparisons/{CHANGE_3}/where"
    assert lines.count("› /where refund_request") == 1


@pytest.mark.parametrize("line", ["/where", f"/where {SCENARIO}", "/stats", f"/where --run {ARM}", "/verdict 99", "/where --bogus"])
def test_f4_60_after_any_other_stage_4_answer_enter_does_nothing(lab: Lab, line: str) -> None:
    """F4.60: after `/where` and `/stats` there is no `next`, and Enter does nothing. After a verdict
    in which none moved Enter does nothing either (`test_f4_verdict_where_more.py`)."""
    lab.quiet()
    without = lab.script(line)
    made = len(lab.asked())
    with_empty = lab.script(line, "", "")
    assert answer(with_empty) == answer(without)
    assert len(lab.asked()) == made and "›" not in with_empty.out


def test_f4_60_after_a_run_too_small_to_tell_enter_runs_its_plan_and_starts_nothing(lab: Lab) -> None:
    """A run that was too small to tell has a `next`: the plan of a larger baseline. Enter runs
    it, echoed first, and never `/where`; a plan is asked for, and nothing is started by it."""
    lab.quiet()
    ran = lab.script("/verdict 2", "")
    assert "› /plan baseline" in ran.out and "› /where" not in ran.out
    assert "O24" not in lab.asked() and "O28" not in lab.asked()


def test_f4_60_after_the_not_measured_answer_enter_runs_its_plan_and_starts_nothing(labs: Any) -> None:
    """The not-measured answer's `next` is the plan that would measure the change. Enter runs it,
    echoed first: a plan is asked for, and nothing is started by it."""
    lab = labs(f.world(comparisons=False))
    lab.quiet()
    with_empty = lab.script("/verdict", "")
    assert "› /plan compare" in with_empty.out
    assert "O24" not in lab.asked() and "O28" not in lab.asked()


def test_f4_60_it_is_the_last_answers_next_and_no_older_one(lab: Lab) -> None:
    lab.quiet()
    ran = lab.script("/verdict", "/stats", "")
    assert "› /where" not in ran.out and lab.asked("O37") == []


def _hint(term: Any) -> str:
    return term.typed()


def test_f4_60_on_a_terminal_the_ghost_hint_offers_where_and_enter_runs_it(lab: Lab) -> None:
    """F4.60: the ghost hint reads `Enter runs /where {scenario}` after a verdict in which a
    scenario moved; after the where answer it offers nothing of the kind."""
    lab.quiet()
    with lab.terminal(rows=50, cols=160) as term:
        term.home()
        assert "Enter runs" not in _hint(term)
        term.submit("/verdict")
        assert _hint(term) == "Enter runs /where refund_request"
        term.key("enter")
        term.quiet()
        text = squeeze(term.text())
        in_order(text, ["› /where refund_request", "5 of 8 conversations that did not resolve in refund_request ended at step 3"])
        assert "Enter runs" not in _hint(term), "a where answer has no next"
        made = len(lab.asked("O37"))
        term.key("enter")
        term.quiet()
        assert len(lab.asked("O37")) == made, "Enter ran something after an answer with no next"
        term.submit("/verdict 2")
        assert _hint(term) == "Enter runs /plan baseline", "a run too small to tell offers the plan of a larger baseline"
        term.submit("/stats")
        assert "Enter runs" not in _hint(term)
        assert term.leave() == 0


# --- F4.61 --------------------------------------------------------------------------------------------


def _cells_of(term: Any, phrase: str, *, starts: bool = False) -> list[list[Any]]:
    """The cells of each place a phrase is drawn: at a row's start, or anywhere in a row."""
    found = []
    for cells in term.screen.cells():
        text = "".join(cell.ch if cell.ch else " " for cell in cells)
        places = [0] if starts and text.startswith(phrase + "  ") else ([m.start() for m in re.finditer(re.escape(phrase), text)] if not starts else [])
        for at in places:
            found.append(cells[at : at + len(phrase)])
    return found


def _plain_colours(term: Any) -> None:
    for cells in term.screen.cells()[4:]:
        for cell in cells:
            assert cell.look.fg is None and cell.look.bg is None, f"a cell of a /verdict, /where or /stats answer is coloured: {cell.ch!r} {cell.look}"


@pytest.mark.parametrize(("line", "word"), [("/verdict", "worse"), ("/verdict 2", "too small to tell")])
def test_f4_61_a_verdict_word_is_bold_and_nothing_in_the_answer_is_coloured(lab: Lab, line: str, word: str) -> None:
    """F4.61 (F4.10's clause): every verdict word of Prove's the chat prints is bold and
    uncoloured. (It catches `too small to tell` printed in red.)"""
    lab.quiet()
    with lab.terminal(rows=50, cols=160) as term:
        term.home()
        term.submit(line)
        drawn = _cells_of(term, word, starts=True)
        assert len(drawn) == 1, f"the word {word!r} does not lead one row:\n" + term.screen.text()
        assert all(cell.look.bold for cell in drawn[0] if cell.ch.strip()), f"{word!r} is not bold"
        assert all(cell.look.fg is None and cell.look.bg is None for cell in drawn[0])
        _plain_colours(term)
        term.leave()
        # No colour is asked for in the whole session but one: the frozen F4.8 draws the
        # banner's bars in cobalt on this same terminal, so that cobalt is left out of the check
        # (F4.10).
        cobalt = "38;2;" + ";".join(str(part) for part in COBALT)
        asked_for = [code for code in term.sgr() if code != cobalt and re.search(r"(^|;)(3[0-7]|9[0-7]|4[0-7]|38|48)(;|$)", code)]
        assert not asked_for, "a colour was asked for"


def test_f4_61_traces_comparison_phrase_is_bold_and_uncoloured(lab: Lab) -> None:
    """F4.61: every comparison phrase of Trace's the chat prints is bold and uncoloured."""
    lab.quiet()
    with lab.terminal(rows=60, cols=200) as term:
        term.home()
        term.submit("/where --hazard-ratio 1.5")
        row_text = next(text for text in term.screen.lines() if "Trace: where they end is" in text)
        assert "different" in row_text
        drawn = [cells for cells in _cells_of(term, "different") if cells]
        on_trace_row = [cells for cells, text in ((c, "".join(x.ch or " " for x in r)) for r in term.screen.cells() for c in [r]) if "Trace: where they end is" in text]
        assert len(on_trace_row) == 1
        text = "".join(cell.ch or " " for cell in on_trace_row[0])
        at = text.index("different")
        phrase = on_trace_row[0][at : at + len("different")]
        assert all(cell.look.bold for cell in phrase), "Trace's phrase is not bold"
        assert all(cell.look.fg is None and cell.look.bg is None for cell in phrase)
        assert drawn
        _plain_colours(term)
        term.leave()


def test_f4_61_no_number_in_a_stage_4_answer_is_coloured(lab: Lab) -> None:
    """F4.61: no number is coloured, bold or not: the counts, the limit, the seed, the step's
    time, the statistics."""
    lab.quiet()
    with lab.terminal(rows=70, cols=200) as term:
        term.home()
        for line in ("/verdict", "/where --hazard-ratio 1.5", "/stats"):
            term.submit(line)
        digits = [cell for cells in term.screen.cells()[4:] for cell in cells if cell.ch.isdigit()]
        assert len(digits) > 100
        assert all(cell.look.fg is None and cell.look.bg is None for cell in digits)
        term.leave()


def test_f4_stage_4_text_uses_the_documents_of_f5(lab: Lab) -> None:
    """The world these tests read is `f5_documents`' worse comparison, served by the stand-in."""
    assert lab.comparison()["prove"] == d.worse_diff() and lab.comparison(CHANGE_2)["verdict"] == "too small to tell"
