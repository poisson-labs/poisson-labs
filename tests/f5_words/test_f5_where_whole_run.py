"""Where with no scenario filter, and the older-contract line.

**Where with no scenario filter.** Trace reads a whole run: it has no way yet to look at one
scenario of a run that holds several, and the local server refuses such a read
(`no_scenario_filter`).
`where_not_ready()` is what `/where` and `where_runs_die` then say: the answer is not ready, in
plain words; the next line offers the reading of the whole run, named as the whole run; and
nothing is passed off as one scenario's result.

**KT11, the older-contract line:** `older_server_line(version)`, what the lab says when the
local server speaks an older contract than the call needs.
"""

from __future__ import annotations

import inspect

import pytest

import f5_fixed_text as t
import f5_support as s

SCENARIO = "refund_request"
RUN = "cs-agents-arm-3"
NOT_READY = "Trace cannot look at one scenario of this run yet, so there is no reading for {scenario} on its own."
WHOLE_RUN = "The whole run can be read instead: that reading covers every scenario in the run together."
NEXT_CHAT = "/where --run cs-agents-arm-3"
NEXT_REF = "where_runs_die with run set to the name in the list read, for the whole run"
OLDER = "This needs a local server that speaks contract 1.1."


def test_f5_where_not_ready_signature() -> None:
    held = inspect.signature(t.lab().where_not_ready).parameters
    assert list(held) == ["scenario", "run", "names"]
    assert all(one.kind is inspect.Parameter.KEYWORD_ONLY for one in held.values())
    assert (held["run"].default, held["names"].default) == (None, True)


def test_f5_where_not_ready_says_so_in_plain_words_and_offers_the_whole_run() -> None:
    """Line by line: not ready, in plain words; then the whole-run reading, offered
    and named as the whole run; `next` is the command that reads it."""
    answer = t.lab().where_not_ready(scenario=SCENARIO, run=RUN)
    assert answer.word == "not ready" and answer.kind == "where"
    assert t.said(answer) == [NOT_READY.format(scenario=SCENARIO), WHOLE_RUN]
    assert "whole run" in t.said(answer)[1], "the offer names itself as the whole run"
    assert (answer.next, answer.more, answer.ran, answer.rows) == (NEXT_CHAT, None, None, ())
    assert answer.open == "/scenarios/refund_request"
    assert [line.about for line in answer.lines] == ["not_ready", "whole_run"]


@pytest.mark.parametrize("names", [True, False])
def test_f5_where_not_ready_passes_nothing_off_as_one_scenarios_result(names: bool) -> None:
    """Nothing was read, so the answer holds no count, no step, no figure, no seed, no verdict
    word and nothing of Trace's or Prove's documents: nothing that could be taken for a result
    of the scenario asked."""
    answer = t.lab().where_not_ready(scenario=SCENARIO, run=RUN, names=names)
    whole = t.everything(answer)
    assert not any(ch.isdigit() for ch in whole.replace(RUN, "").replace("scenario 1", ""))
    assert t.verdict_words_in(whole) == [] and answer.allowed.verdict_words == ()
    if names:
        assert answer.allowed.numbers == (), "the chat's form, which a model's sentence is checked against, allows no number"
    for phrase in ("ended at step", "Seed ", "How sure", "points", t.THE_PHRASE, "conversations", "resolved"):
        assert phrase not in whole, phrase
    assert all(line.tool is None for line in answer.lines), "the lines are the lab's own, not a tool's result"
    assert not s.forbidden_in(whole)


def test_f5_where_not_ready_in_the_reference_form() -> None:
    """No name in a sentence. The scenario is a reference; the run to read is data, so
    `next` says which tool reads it and where its name is."""
    lab = t.lab()
    answer = lab.where_not_ready(scenario=SCENARIO, run=RUN, names=False)
    assert t.said(answer) == [NOT_READY.format(scenario="scenario 1"), WHOLE_RUN]
    assert answer.next == NEXT_REF and answer.open == "/changes"
    assert t.refs(answer) == {"scenario 1": ("scenario", SCENARIO)}
    assert SCENARIO not in t.everything(answer) and RUN not in t.everything(answer)
    chat = lab.where_not_ready(scenario=SCENARIO, run=RUN)
    assert [line.replace(SCENARIO, "scenario 1") for line in t.said(chat)] == t.said(answer) and chat.refs == ()


def test_f5_where_not_ready_with_no_run_to_offer_has_no_next() -> None:
    answer = t.lab().where_not_ready(scenario=SCENARIO)
    assert answer.next is None and t.said(answer) == [NOT_READY.format(scenario=SCENARIO), WHOLE_RUN]


@pytest.mark.parametrize("names", [True, False])
def test_f5_where_not_ready_is_pure(names: bool) -> None:
    lab = t.lab()
    open_ = s.view(lab.where_not_ready(scenario=SCENARIO, run=RUN, names=names))
    with s.closed():
        assert s.view(lab.where_not_ready(scenario=SCENARIO, run=RUN, names=names)) == open_


def test_f5_a_model_may_say_nothing_of_a_result_under_a_not_ready_answer() -> None:
    """The guard reads the answer's allowed set: under a not-ready answer no number and no
    verdict word is allowed, so a sentence that claims a result is dropped."""
    lab = t.lab()
    answer = lab.where_not_ready(scenario=SCENARIO, run=RUN)
    assert lab.guard_no_numbers(("refund_request got worse.",), answer).shown is None
    assert lab.guard_no_numbers(("refund_request ended at step 3.",), answer).shown is None
    assert lab.guard_no_numbers(("Trace cannot read refund_request alone yet.",), answer).shown is not None


# --- KT11 -------------------------------------------------------------------------------------------


def test_f5_kt11_the_older_contract_line() -> None:
    """KT11: against an older backend the missing call answers `not_in_this_version`, and the
    client says the backend is older and names the version it needs. The line's text is the
    lab's fixed older-server line, with the version in place."""
    lab = t.lab()
    assert lab.older_server_line("1.1") == OLDER
    assert lab.older_server_line("1.2") == "This needs a local server that speaks contract 1.2."
    assert not s.forbidden_in(OLDER) and t.verdict_words_in(OLDER) == []
