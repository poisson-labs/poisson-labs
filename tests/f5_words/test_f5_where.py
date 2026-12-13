"""Where runs die: the lines of `where()`.

F5.21, F5.32 to F5.37, and `where()`'s part of F5.29 and F5.43. Trace's documents are built by
hand from Trace's published shapes (`f5_documents.py`); Trace is never run.

`where(doc, *, comparison=None, chosen=None, worth=None, scenario=None, names=True)`:
`doc` is O36's or O37's answer in the named form; `comparison` O33's document; `chosen` one of
`worse`, `moved`, `none_moved`, `baseline` or `None`; `worth` `{row, pair}`, O38's row of the
conversation worth opening and O44's item for it; `scenario` the scenario read, or `None` for
the whole run.
"""

from __future__ import annotations

import copy
import inspect
from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t
import f5_support as s

SCENARIO = "refund_request"
MOVED = "refund_request: resolved fell from 11 of 12 to 4 of 12. How sure: very sure."
STEP = "5 of 8 conversations that did not resolve in refund_request ended at step 3, the issue_refund tool call."
BESIDE = "Step 3 was reached by 9 conversations in the change and 11 in the baseline, where 0 ended there without resolving."
WORTH = "Seed 105 is worth opening: it ended at step 3 without resolving, and that step took 0.4 s. It ran inside an agent span."


def _comparison() -> dict[str, Any]:
    return d.comparison(d.worse_diff())


def _worth(n: int = 4, *, pair: str = "resolved") -> dict[str, Any]:
    """The conversation worth opening: replicate `n` of the change's side, and its pair."""
    before, after = d.worse_rows()
    if pair == "none":
        held = d.pair(None, after[n])
    elif pair == "resolved":
        held = d.pair(before[n], after[n])
    else:
        held = d.pair({**before[n], "outcome": "wrong_refund", "ended_at": pair}, after[n])
    return {"row": after[n], "pair": held}


def _item(**more: Any) -> dict[str, Any]:
    return d.item(SCENARIO, 4, 105, **{"kinds": ("llm", "tool", "tool"), **more})


def _where(**more: Any) -> Any:
    given = {"comparison": _comparison(), "chosen": "worse", "worth": _worth(), "scenario": SCENARIO, **more}
    doc = given.pop("doc", None) or d.worse_where(timings_of=_item())
    return t.lab().where(doc, **given)


def test_f5_32_the_signature_is_stage_4s_with_the_scenario_read() -> None:
    held = inspect.signature(t.lab().where).parameters
    assert list(held)[0] == "doc"
    assert {k: held[k].default for k in list(held)[1:]} == {"comparison": None, "chosen": None, "worth": None, "scenario": None, "names": True}
    assert all(held[k].kind is inspect.Parameter.KEYWORD_ONLY for k in list(held)[1:])


def test_f5_21_where_gives_section_5s_lines_in_order() -> None:
    """F5.21: the choice, the step, the baseline beside it, the scenario's figure, Trace's
    comparison, what Trace cannot say, the conversation worth opening and its pair."""
    answer = _where()
    assert answer.word == "ended" and answer.kind == "where"
    assert t.said(answer) == [
        "refund_request got worse in change #3, so it is the one shown.",
        STEP,
        BESIDE,
        MOVED,
        t.NOT_ASKED,
        *d.CANNOT_SAY,
        WORTH,
        t.PAIR_RESOLVED,
    ]
    held = t.tools(answer)
    assert held[STEP] == t.TRACE and held[BESIDE] == t.TRACE and held[MOVED] == t.PROVE and held[t.NOT_ASKED] == t.TRACE
    assert all(held[sentence] == t.TRACE for sentence in d.CANNOT_SAY)
    assert [(row.label, row.values) for row in answer.rows] == [("worth opening", ("seed 105",))]
    assert answer.ran == d.RAN_COMPARE


def test_f5_21_cannot_say_is_verbatim_in_traces_order_and_no_other_text_of_traces() -> None:
    """F5.21: each of `cannot_say`'s sentences, verbatim, in Trace's order, each its own line.
    Trace's own `sentence` is not printed: it may hold the run's labels."""
    odd = ("PCT first of Trace's sentences, as it is.", "PCT a second: with a colon; and a  double space.")
    after = d.where([d.step(1, 3, 1), d.step(2, 2, 2)], cannot_say=odd)
    for doc in (d.o36(d.side(after, d.STEP_NAMES)), d.o37(d.side(d.where([d.step(1, 3)]), d.STEP_NAMES), d.side(after, d.STEP_NAMES))):
        for names in (True, False):
            lines = t.said(t.lab().where(doc, scenario=SCENARIO, names=names))
            at = lines.index(odd[0])
            assert lines[at : at + 2] == list(odd)
            assert not any("PCT-TRACE-SENTENCE" in line for line in lines)


# --- F5.32: the choice and the step -----------------------------------------------------------------


@pytest.mark.parametrize(("chosen", "line"), [
    ("worse", "refund_request got worse in change #3, so it is the one shown."),
    ("moved", "refund_request moved in change #3, so it is the one shown."),
    (None, None),
])
def test_f5_32_the_choice_line_for_a_scenario_the_caller_chose(chosen: str | None, line: str | None) -> None:
    """F5.32: only when the caller chose the scenario by rule."""
    lines = t.said(_where(chosen=chosen))
    assert lines[0] == (line or STEP)
    assert sum("so it is the one shown" in one for one in lines) == (1 if line else 0)


def test_f5_32_the_choice_line_when_none_moved_and_for_the_baseline_run() -> None:
    lab = t.lab()
    whole = lab.where(d.worse_where(), comparison=_comparison(), chosen="none_moved")
    assert t.said(whole)[0] == "No scenario moved in change #3, so this is the whole run."
    run = lab.where(d.o36(d.side(d.where([d.step(1, 3, 1), d.step(2, 2, 2)]), d.STEP_NAMES)), chosen="baseline")
    assert t.said(run)[0] == t.BASELINE_RUN


def _run(*trace_steps: dict[str, Any], names: tuple[str, ...] = d.STEP_NAMES, **more: Any) -> dict[str, Any]:
    return d.o36(d.side(d.where(list(trace_steps), **more), names))


@pytest.mark.parametrize(("died", "line"), [
    ((1, 2, 5), "5 of 8 conversations that did not resolve in refund_request ended at step 3"),
    ((5, 2, 1), "5 of 8 conversations that did not resolve in refund_request ended at step 1"),
    ((0, 0, 1), "1 of 1 conversation that did not resolve in refund_request ended at step 3"),
    ((2, 7, 7, 1), "7 of 17 conversations that did not resolve in refund_request ended at step 2"),
    ((3, 3, 3), "3 of 9 conversations that did not resolve in refund_request ended at step 1"),
    ((0, 1200, 46), "1,200 of 1,246 conversations that did not resolve in refund_request ended at step 2"),
])
def test_f5_32_the_step_is_the_one_with_the_most_that_ended_there_without_resolving(died: tuple[int, ...], line: str) -> None:
    """F5.32: the step with the largest `ends.died` in Trace's `steps`, the earliest on a tie;
    `died` is its `ends.died`; `n` is the sum of `ends.died` over every step. (It catches the
    last step taken in place of the one with the most.)"""
    doc = _run(*d.steps(*died, ended_last=4), names=())
    assert t.said(t.lab().where(doc, scenario=SCENARIO))[0] == line + "."


def test_f5_32_died_is_not_ended_here() -> None:
    """F5.32: conversations that ended at a step with an outcome, that timed out or that were
    capped there are not counted: only `ends.died`."""
    doc = _run(d.step(1, 20, 1, 9), d.step(2, 10, 2, 0, 3, 1), d.step(3, 4, 0, 4), names=())
    assert t.said(t.lab().where(doc, scenario=SCENARIO))[0] == "2 of 3 conversations that did not resolve in refund_request ended at step 2."


def test_f5_32_the_three_forms_of_the_step_line_by_what_is_known() -> None:
    """F5.32: with the name and the kind; with no name, "a {kind word}"; with neither, the step
    alone. The name is the server's own `steps[]` item for that step: the item whose `step` is
    Trace's step less 1."""
    lab = t.lab()
    head = "5 of 8 conversations that did not resolve in refund_request ended at step 3"
    assert t.said(_where(chosen=None))[0] == head + ", the issue_refund tool call."
    unnamed = d.worse_where(timings_of=_item())
    for side in ("before", "after"):
        unnamed[side]["steps"] = None
    assert t.said(_where(doc=unnamed, chosen=None))[0] == head + ", a tool call."
    assert t.said(_where(doc=unnamed, chosen=None, worth=None))[0] == head + "."
    shifted = d.worse_where(timings_of=_item())
    shifted["after"]["steps"] = [{"step": 3, "name": "PCT-WRONG-INDEX", "reached": 9, "ended_here": 5},
                                 {"step": 2, "name": "by_index_two", "reached": 9, "ended_here": 5}]
    assert t.said(_where(doc=shifted, chosen=None))[0] == head + ", the by_index_two tool call."
    assert lab.where(shifted, scenario=SCENARIO).lines[0].tool == t.TRACE


@pytest.mark.parametrize(("kind", "word"), [("tool", "tool call"), ("llm", "model call"), ("agent", "agent step"),
                                             ("retrieval", "step"), ("db", "step"), ("http", "step"), ("other", "step"),
                                             ("unknown", "step")])
def test_f5_32_the_kind_word_is_read_from_the_leaf_at_that_step(kind: str, word: str) -> None:
    """F5.32: `tool call`, `model call` or `agent step` for a leaf of kind `tool`, `llm` or
    `agent`, and `step` for any other, read from the conversation worth opening's leaf at the
    step named, not from its last step or its first."""
    doc = d.worse_where(timings_of=_item(kinds=("llm", "http", kind)))
    assert t.said(_where(doc=doc, chosen=None))[0].endswith(f"ended at step 3, the issue_refund {word}.")
    assert t.said(_where(doc=doc, chosen=None, names=False))[0].endswith(f"ended at step 3, a {word}, name 1.")


def test_f5_32_for_the_whole_run_it_says_in_this_run() -> None:
    lines = t.said(t.lab().where(d.worse_where(), comparison=_comparison(), chosen="none_moved"))
    assert lines[1] == "5 of 8 conversations that did not resolve in this run ended at step 3, the issue_refund step."


def test_f5_32_no_underscore_key_changes_anything() -> None:
    """F5.32, F5.2 (KT13): changing or removing any key that starts with `_`, in Trace's two
    documents and in a conversation's item, changes nothing. (It catches `_last_step` read for
    the step.)"""
    compared = d.trace_comparison("different", direction=d.EARLIER, p=0.004)
    plain = d.worse_where(timings_of=_item(), with_compare=compared)
    answers = []
    for change in ("intact", "changed", "removed"):
        doc = copy.deepcopy(plain)
        for held in (doc["before"]["where"], doc["after"]["where"], doc["compare"]):
            for key in [k for k in held if k.startswith("_")]:
                if change == "removed":
                    del held[key]
                elif change == "changed":
                    held[key] = 1 if not isinstance(held[key], int) else held[key] - 98
            if change == "changed":
                held["_reached"] = [1, 1, 1]
        for names in (True, False):
            answers.append((names, s.view(_where(doc=doc, names=names))))
    for names in (True, False):
        same = [view for held, view in answers if held is names]
        assert same[0] == same[1] == same[2]
    assert "99" not in t.everything(_where(doc=plain)) and "PCT-UNDERSCORE" not in t.everything(_where(doc=plain))


# --- F5.33: the baseline beside it ------------------------------------------------------------------


def test_f5_33_each_figure_is_that_sides_own_steps_value() -> None:
    """F5.33: `reached` at the step on each side and the baseline's `ends.died`
    there, each from that side's own `steps` in Trace's document."""
    before = d.where([d.step(1, 40), d.step(2, 40, 3), d.step(3, 37, 6, 31)])
    after = d.where([d.step(1, 30, 1), d.step(2, 29, 2), d.step(3, 27, 20, 7)])
    doc = d.o37(d.side(before, d.STEP_NAMES), d.side(after, d.STEP_NAMES))
    lines = t.said(t.lab().where(doc, comparison=_comparison(), scenario=SCENARIO))
    assert lines[1] == "Step 3 was reached by 27 conversations in the change and 37 in the baseline, where 6 ended there without resolving."
    # the server's own counts beside Trace's document are not the source
    for side in ("before", "after"):
        for one in doc[side]["steps"]:
            one["reached"], one["ended_here"] = 77, 77
    assert t.said(t.lab().where(doc, comparison=_comparison(), scenario=SCENARIO))[1] == lines[1]


def test_f5_33_a_step_the_baseline_never_reached_reads_0() -> None:
    """F5.33: Trace's 0, printed as 0. (It catches a 0 printed as "not known".)"""
    after = d.where([d.step(1, 9, 1), d.step(2, 8, 2), d.step(3, 6, 6)])
    for before_steps in ([d.step(1, 9), d.step(2, 9, 0, 9)], [d.step(1, 9), d.step(2, 9, 0, 9), {**d.step(3, 0), "labels": []}]):
        doc = d.o37(d.side(d.where(before_steps), d.STEP_NAMES), d.side(after, d.STEP_NAMES))
        for names in (True, False):
            lines = t.said(t.lab().where(doc, comparison=_comparison(), scenario=SCENARIO, names=names))
            assert lines[1] == "Step 3 was reached by 6 conversations in the change and 0 in the baseline, where 0 ended there without resolving."
            assert "not known" not in "\n".join(lines)


def test_f5_33_a_run_alone_has_no_baseline_beside_it() -> None:
    lines = t.said(t.lab().where(_run(*d.steps(1, 2, 5, ended_last=4)), scenario=SCENARIO))
    assert not any(line.startswith("Step ") for line in lines)
    assert not any(line.startswith("Trace") for line in lines), "Trace's comparison is a comparison's line only"


# --- the scenario's figure ---------------------------------------------------------------------


def test_f5_21_the_scenarios_figure_is_its_moved_line_its_catch_line_or_the_no_figure_line() -> None:
    """F5.21: on a comparison the moved line when the scenario's cell moved, else
    `catch_line` for that cell; on a run with no comparison, `catch_line(None, …)`'s line; for the
    whole run, the limit sentence."""
    lab = t.lab()
    held = _comparison()
    cells = {c["config"]["scenario"]: c for c in held["prove"]["by_event"]["resolved"]["cells"]}
    assert MOVED in t.said(_where())
    for name in ("seat_change", "lost_bag", "irregular_ops"):
        lines = t.said(lab.where(d.worse_where(), comparison=held, scenario=name))
        assert lines[2] == lab.catch_line(cells[name], scenario=name, event="resolved").text
        ref = t.said(lab.where(d.worse_where(), comparison=held, scenario=name, names=False))
        assert ref[2] == lab.catch_line(cells[name], scenario=name, event="resolved", names=False).text
    alone = t.said(lab.where(_run(*d.steps(1, 2, 5, ended_last=4)), scenario=SCENARIO))
    assert alone[1] == "No change has been measured, so there is no smallest change to state for refund_request."
    whole = t.said(lab.where(d.worse_where(), comparison=held, chosen="none_moved"))
    assert whole[3] == lab.limit_sentence(held["prove"]["by_event"]["resolved"]["max_mde_unchanged"])
    assert not any(t.THE_PHRASE in line for line in whole)


def test_f5_21_no_figure_is_taken_from_anywhere_but_that_scenarios_cell() -> None:
    """F6.103: a scenario that did not move is never given the run's
    `max_mde_unchanged`."""
    held = _comparison()
    held["prove"]["by_event"]["resolved"]["max_mde_unchanged"] = 0.7777
    lines = t.said(t.lab().where(d.worse_where(), comparison=held, scenario="seat_change"))
    assert "The smallest change Prove could catch here in seat_change is 16.9 points either way." in lines
    assert "77.8" not in "\n".join(lines)


# --- F5.35: Trace's comparison ----------------------------------------------------------------------

COMPARED = [
    (d.trace_comparison("different", direction=d.EARLIER, p=0.004),
     "Trace: where they end is different; runs die earlier in the change than in the baseline (log-rank, p = 0.004)."),
    (d.trace_comparison("different", direction=d.LATER, p=2.3e-08),
     "Trace: where they end is different; runs die later in the change than in the baseline (log-rank, p = 2.3e-08)."),
    (d.trace_comparison("no significant difference", p=0.78, mde_hazard_ratio=1.8712),
     "Trace: no significant difference in where they end (p = 0.780); it could not have detected a hazard ratio below 1.88."),
    (d.trace_comparison("too small to tell", p=0.78, mde_hazard_ratio=4.1234, max_mde_hr=1.5),
     "Trace: too small to tell where they end; it could not have detected a hazard ratio below 4.13, and 1.50 was asked for."),
]


@pytest.mark.parametrize(("compared", "line"), COMPARED, ids=["earlier", "later", "no significant difference", "too small to tell"])
def test_f5_35_traces_comparison_line_for_each_of_its_three_phrases(compared: dict[str, Any], line: str) -> None:
    """F5.35: with Trace's own `p`, `mde_hazard_ratio` (a limit, rounded up) and `max_mde_hr`.
    (It catches `different` printed when the phrase is `too small to tell`.)"""
    for names in (True, False):
        answer = _where(doc=d.worse_where(timings_of=_item(), with_compare=compared), names=names)
        lines = t.said(answer)
        assert lines[4] == line and t.tools(answer)[line] == t.TRACE
        assert t.NOT_ASKED not in lines
        other = [phrase for phrase in t.TRACE_PHRASES if phrase != compared["verdict"]]
        assert not any(phrase in one for one in lines if one.startswith("Trace:") for phrase in other if phrase != "different" or "different steps" not in one)


def test_f5_35_the_not_asked_line_when_no_compare_document_is_given() -> None:
    """F5.35: on a comparison with no `compare/1`, the not-asked line, and no phrase of Trace's
    verdict."""
    for names in (True, False):
        lines = t.said(_where(names=names))
        assert lines[4] == t.NOT_ASKED
        assert not any(line.startswith("Trace:") for line in lines) and "hazard ratio below" not in "\n".join(lines)


def test_f5_35_another_phrase_gives_the_newer_version_line() -> None:
    """F5.35: a phrase that is none of Trace's three gives the newer-version line and no
    verdict word. Trace's comparison at a higher major than the lab reads gives the too-new
    sentence in its place, and an id of another family the newer-version line, each with no
    verdict word."""
    for phrase in ("worse", "significant", "", None, "Different"):
        answer = _where(doc=d.worse_where(timings_of=_item(), with_compare=d.trace_comparison(phrase)))  # type: ignore[arg-type]
        assert t.said(answer) == [t.NEWER_VERSION] and answer.word is None
        assert answer.allowed.verdict_words == ()
    for schema in ("poisson-trace.compare/2", "poisson-trace.comparison/1", "poisson-prove.diff/1"):
        doc = d.worse_where(timings_of=_item(), with_compare=d.trace_comparison("different", direction=d.EARLIER))
        doc["compare"]["schema"] = schema
        answer = _where(doc=doc)
        if t.newer(schema, d.COMPARE):
            assert t.is_too_new(t.said(answer), schema), t.said(answer)
        else:
            assert t.said(answer) == [t.NEWER_VERSION], schema
        assert answer.word is None and answer.allowed.verdict_words == ()
        assert t.verdict_words_in(t.everything(answer)) == []


# --- F5.36: the conversation worth opening ----------------------------------------------------------


@pytest.mark.parametrize(("end", "line"), [
    ("died", "Seed 105 is worth opening: it ended at step 3 without resolving, and that step took 0.4 s."),
    ("timed out", "Seed 105 is worth opening: it timed out at step 3, and that step took 0.4 s."),
    ("capped", "Seed 105 is worth opening: its record stops at step 3, at the capture cap."),
    ("ended", "Seed 105 is worth opening: it ended at step 3 with no outcome."),
])
def test_f5_36_the_worth_opening_line_for_each_end(end: str, line: str) -> None:
    """F5.36: the worth-opening line for each way a conversation ends at the step."""
    doc = d.worse_where(timings_of=_item(end=end, parent_kind=None))
    for names in (True, False):
        assert line in t.said(_where(doc=doc, names=names))


def test_f5_36_a_step_with_no_recorded_end() -> None:
    doc = d.worse_where(timings_of=_item(duration_ns=None, parent_kind=None))
    assert "Seed 105 is worth opening: it ended at step 3 without resolving, and that step has no recorded end." in t.said(_where(doc=doc))
    timed = d.worse_where(timings_of=_item(end="timed out", duration_ns=None, parent_kind=None))
    assert "Seed 105 is worth opening: it timed out at step 3, and that step has no recorded end." in t.said(_where(doc=timed))


@pytest.mark.parametrize(("nanoseconds", "printed"), [(3_940_000_000, "3.9 s"), (357_000_000, "0.4 s"), (59_940_000_000, "59.9 s"),
                                                       (60_000_000_000, "1 min 0 s"), (100_000_000_000, "1 min 40 s"), (0, "0.0 s")])
def test_f5_36_the_duration_is_that_steps_own_a_change_of_unit_never_a_sum(nanoseconds: int, printed: str) -> None:
    """F5.36: `{duration}` is the step's `duration_ns`, formatted as every duration is. (It
    catches the sum of the conversation's steps.)"""
    held = _item(duration_ns=nanoseconds, parent_kind=None)
    held["steps"][0]["duration_ns"], held["steps"][1]["duration_ns"] = 7_000_000_000, 11_000_000_000
    line = next(one for one in t.said(_where(doc=d.worse_where(timings_of=held))) if one.startswith("Seed"))
    assert line == f"Seed 105 is worth opening: it ended at step 3 without resolving, and that step took {printed}."


@pytest.mark.parametrize(("kind", "tail"), [("agent", " It ran inside an agent span."), ("tool", " It ran inside a tool span."),
                                             ("llm", " It ran inside a llm span."), ("retrieval", " It ran inside a retrieval span."),
                                             ("db", " It ran inside a db span."), ("http", " It ran inside a http span."),
                                             ("other", " It ran inside a other span."), ("unknown", " It ran inside a unknown span."),
                                             (None, "")])
def test_f5_36_the_parent_span_around_that_step(kind: str | None, tail: str) -> None:
    """F5.36: the kind of the parent span that holds the step: "an agent span", or "a
    {kind} span" for any other of Prove's seven, or `unknown`; nothing for a flat trace."""
    line = next(one for one in t.said(_where(doc=d.worse_where(timings_of=_item(parent_kind=kind)))) if one.startswith("Seed"))
    assert line == "Seed 105 is worth opening: it ended at step 3 without resolving, and that step took 0.4 s." + tail


def test_f5_36_a_conversation_whose_links_cannot_be_followed_has_no_parent_clause() -> None:
    line = next(one for one in t.said(_where(doc=d.worse_where(timings_of=_item(no_tree=True)))) if one.startswith("Seed"))
    assert "span" not in line


@pytest.mark.parametrize("why", t.WHY_WORDS)
def test_f5_36_a_conversation_trace_did_not_list(why: str) -> None:
    """F5.36: Trace's `why` word, verbatim."""
    doc = d.worse_where()
    doc["after"]["where"]["timings"] = d.timings(not_listed=[d.not_listed(SCENARIO, 4, why)])
    for names in (True, False):
        lines = t.said(_where(doc=doc, names=names))
        assert f"Seed 105 is worth opening; Trace did not list its step times: {why}." in lines


@pytest.mark.parametrize(("pair", "line"), [
    ("resolved", "In the baseline the same seed resolved."),
    (2, "In the baseline the same seed did not resolve either, and ended at step 2."),
    ("lookup_order", "In the baseline the same seed did not resolve either."),
    ("none", "The baseline did not simulate that seed."),
])
def test_f5_36_each_pair_state(pair: Any, line: str) -> None:
    """F5.36: on a comparison, whether that seed resolved in the baseline. A row holds the
    name of the step it ended at; the step is said only where the row holds its number, and a
    name is never put in the line."""
    for names in (True, False):
        lines = t.said(_where(worth=_worth(pair=pair), names=names))
        assert lines[-1] == line and lines[-2].startswith("Seed 105")
        assert "lookup_order" not in "\n".join(lines)


def test_f5_36_a_run_alone_has_no_pair_line() -> None:
    doc = _run(*d.steps(1, 2, 5, ended_last=4), timings=d.timings(_item()))
    lines = t.said(t.lab().where(doc, worth={"row": _worth()["row"], "pair": None}, scenario=SCENARIO))
    assert lines[-1] == WORTH


def test_f5_36_the_item_read_is_the_one_named_by_hash_and_replicate() -> None:
    """The conversation's item is found by its `config_hash` and `replicate_index`, which are
    the row's `config_hash` and `replicate`; another conversation's item is not read."""
    other = d.item("seat_change", 4, 105, end="capped", kinds=("llm",))
    same_hash = d.item(SCENARIO, 5, 106, end="timed out", kinds=("llm",))
    doc = d.worse_where()
    doc["after"]["where"]["timings"] = d.timings(other, same_hash, _item())
    assert WORTH in t.said(_where(doc=doc))


# --- F5.37: no steps captured; nobody ended without resolving ---------------------------------------


@pytest.mark.parametrize("names", [True, False])
def test_f5_37_no_steps_captured_gives_the_one_line_with_the_setting_as_next(names: bool) -> None:
    """F5.37: the one line, `next` the setting O36 names, and nothing else but line 1. No step
    line, no worth-opening line, no 0 standing for not known."""
    lab = t.lab()
    run = lab.where(d.o36(d.side(None, captured=False)), scenario=SCENARIO, names=names)
    assert t.said(run) == [t.NO_STEPS] and run.next == d.CAPTURE_SETTING and run.rows == () and run.word == "ended"
    pair = d.o37(d.side(d.where(d.steps(1, 2)), d.STEP_NAMES), d.side(None, captured=False))
    chosen = lab.where(pair, comparison=_comparison(), chosen="worse", worth=_worth(), scenario=SCENARIO, names=names)
    who = "refund_request" if names else "scenario 1"
    assert t.said(chosen) == [f"{who} got worse in change #3, so it is the one shown.", t.NO_STEPS]
    for answer in (run, chosen):
        assert "0 of 0" not in t.everything(answer) and "step 0" not in t.everything(answer)
        assert not any(ch.isdigit() for ch in t.NO_STEPS)


@pytest.mark.parametrize("names", [True, False])
def test_f5_37_nobody_ended_without_resolving(names: bool) -> None:
    """F5.37: with `n` 0, "No conversation in {scenario} ended without resolving." and
    none of lines 3 to 7."""
    lab = t.lab()
    after = d.where([d.step(1, 12), d.step(2, 12, 0, 12)])
    doc = d.o37(d.side(d.where([d.step(1, 12, 3), d.step(2, 9, 0, 9)]), d.STEP_NAMES), d.side(after, d.STEP_NAMES))
    who = "refund_request" if names else "scenario 1"
    chosen = lab.where(doc, comparison=_comparison(), chosen="moved", worth=None, scenario=SCENARIO, names=names)
    assert t.said(chosen) == [f"{who} moved in change #3, so it is the one shown.", f"No conversation in {who} ended without resolving."]
    whole = lab.where(d.o36(d.side(after, d.STEP_NAMES)), names=names)
    assert t.said(whole) == ["No conversation in this run ended without resolving."]
    assert chosen.rows == () and whole.rows == ()


# --- F5.29 and F5.43 for a where answer -------------------------------------------------------------


def _named(doc: dict[str, Any], name: str | None) -> dict[str, Any]:
    """The same answer with the server's name for Trace's step 3 set, or its names left out."""
    for side in ("before", "after"):
        if name is None:
            doc[side]["steps"] = None
        else:
            doc[side]["steps"] = [{**one, "name": name} if one["step"] == 2 else one for one in doc[side]["steps"]]
    return doc


HEAD_3 = "5 of 8 conversations that did not resolve in refund_request ended at step 3"


def test_f5_32_a_handoff_between_agents_is_called_a_handoff() -> None:
    """F5.32: a step where one agent hands the conversation to another is a `handoff`, Trace's
    own word for it, not a `tool call`. Trace says so in the leaf's label (`handoff`); a tool
    leaf at a step the server names `handoff` or `handoff to ...` is one too, since Trace labels
    a step by its nearest name when steps are read by position."""
    by_label = _item(kinds=("llm", "tool", "tool"), labels=("greet", "lookup", "handoff"))
    doc = _named(d.worse_where(timings_of=by_label), "Triage Agent")
    assert t.said(_where(doc=doc, chosen=None))[0] == HEAD_3 + ", the Triage Agent handoff."
    assert t.said(_where(doc=doc, chosen=None, names=False))[0].endswith("ended at step 3, a handoff, name 1.")
    assert t.said(_where(doc=_named(d.worse_where(timings_of=by_label), None), chosen=None))[0] == HEAD_3 + ", a handoff."

    by_name = _item(kinds=("llm", "tool", "tool"), labels=("greet", "lookup", "Triage Agent"))
    for name in ("handoff", "handoff to Booking Agent"):
        doc = _named(d.worse_where(timings_of=by_name), name)
        assert t.said(_where(doc=doc, chosen=None, names=False))[0].endswith("ended at step 3, a handoff, name 1.")


@pytest.mark.parametrize(("name", "tail"), [("handoff to Booking Agent", ", the handoff to Booking Agent."), ("handoff", ", the handoff.")])
def test_f5_32_a_handoff_named_as_one_does_not_say_the_word_twice(name: str, tail: str) -> None:
    """F5.32: where the step's own name already opens with the word, the line is the name alone:
    "the handoff to Booking Agent", never "the handoff to Booking Agent handoff"."""
    for labels in (("greet", "lookup", "handoff"), ("greet", "lookup", "Triage Agent")):
        doc = _named(d.worse_where(timings_of=_item(kinds=("llm", "tool", "tool"), labels=labels)), name)
        assert t.said(_where(doc=doc, chosen=None))[0] == HEAD_3 + tail


@pytest.mark.parametrize(("kind", "label", "name", "word"), [
    ("tool", "unnamed", "handoff_request", "tool call"),      # a tool whose name only starts with the word
    ("tool", "unnamed", "handoff to", "tool call"),           # nobody is named after "to"
    ("tool", "unnamed", "Handoff to Booking Agent", "tool call"),  # Trace's rule is exact about case
    ("tool", "Handoff", "issue_refund", "tool call"),
    ("llm", "unnamed", "handoff to Booking Agent", "model call"),  # only a tool leaf is a handoff by its name
    ("agent", "unnamed", "handoff", "agent step"),
])
def test_f5_32_a_step_that_only_resembles_a_handoff_keeps_its_kind_word(kind: str, label: str, name: str, word: str) -> None:
    """F5.32: the word is `handoff` only by Trace's label, or for a tool leaf whose step is
    named `handoff` or `handoff to` and a name. Anything else keeps its kind's word."""
    doc = _named(d.worse_where(timings_of=_item(kinds=("llm", "tool", kind), labels=("greet", "lookup", label))), name)
    assert t.said(_where(doc=doc, chosen=None))[0] == HEAD_3 + f", the {name} {word}."


def test_f5_32_the_handoff_word_is_read_at_the_step_named_not_another() -> None:
    """F5.32: a handoff earlier or later in the conversation does not make the step named one."""
    doc = d.worse_where(timings_of=_item(kinds=("tool", "tool", "tool", "tool"), labels=("handoff", "handoff", "lookup", "handoff")))
    assert t.said(_where(doc=doc, chosen=None))[0] == HEAD_3 + ", the issue_refund tool call."


@pytest.mark.parametrize("compared", [None, COMPARED[0][0], COMPARED[3][0]], ids=["not asked", "different", "too small"])
def test_f5_29_the_reference_form_of_a_where_answer(compared: Any) -> None:
    """F5.29: every line is the chat's with each name replaced by its reference, and the
    step line rewritten: "…, a {kind word}, {name ref}." for "…, the {name} {kind word}."."""
    doc = d.worse_where(timings_of=_item(), with_compare=compared)
    chat, ref = _where(doc=doc), _where(doc=doc, names=False)
    assert t.refs(ref) == {"scenario 1": ("scenario", "refund_request"), "name 1": ("name", "issue_refund")}
    expected = [line.replace("refund_request", "scenario 1") for line in t.said(chat)]
    expected[1] = "5 of 8 conversations that did not resolve in scenario 1 ended at step 3, a tool call, name 1."
    assert t.said(ref) == expected
    whole = t.everything(ref)
    for name in ("refund_request", *d.STEP_NAMES, d.SYSTEM, "tighten"):
        assert name not in whole, name
    assert ref.rows == (), "the reference form has no rows: the MCP server does not print rows as sentences"


def test_f5_43_a_where_answers_next_open_and_more() -> None:
    """F5.43. Chat: no `next`; `open` the scenario's page, or the change's when the whole run is
    read; `more` `/stats` on a comparison. Reference form: `next` is `evidence for scenario 1,
    seed {seed}`; `open` is the change's page, or the changes page for a run, and never the
    scenario's page, whose route holds the scenario's name; no `more`."""
    lab = t.lab()
    chat, ref = _where(), _where(names=False)
    assert (chat.next, chat.open, chat.more) == (None, "/scenarios/refund_request", "/stats")
    assert (ref.next, ref.open, ref.more) == ("evidence for scenario 1, seed 105", "/changes/3", None)
    whole = lab.where(d.worse_where(), comparison=_comparison(), chosen="none_moved")
    assert (whole.next, whole.open, whole.more) == (None, "/changes/3", "/stats")
    run_doc = _run(*d.steps(1, 2, 5, ended_last=4), timings=d.timings(_item()))
    given = {"worth": {"row": _worth()["row"], "pair": None}, "scenario": SCENARIO}
    run, run_ref = lab.where(run_doc, **given), lab.where(run_doc, names=False, **given)
    assert (run.next, run.open, run.more) == (None, "/scenarios/refund_request", None)
    assert (run_ref.next, run_ref.open, run_ref.more) == ("evidence for scenario 1, seed 105", "/changes", None)
    assert run.ran == d.RAN_WHERE
