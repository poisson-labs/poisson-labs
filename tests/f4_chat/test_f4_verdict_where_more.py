"""More tests of `/verdict`, `/where` and `/stats`: the gaps planted mistakes found.

Mistakes were planted in a throwaway chat one at a time, at least one for each invariant, and
five were not caught by `test_f4_verdict_where_stats.py` and `test_f4_free_text.py`. Each test
here closes one of those gaps: F4.54, F4.56, F4.57 and F4.60.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

pytest.register_assert_rewrite("f4_verdict_where")

import f4_verdict_where as f  # noqa: E402
import f5_documents as d  # noqa: E402
from f4_verdict_where import ARM, CHANGE_2, CHANGE_3, SCENARIO, Lab, answer  # noqa: E402

pytest_plugins = ("f4_verdict_where",)


def _no_change() -> Any:
    return d.diff("no significant change", d.panel("resolved", [d.cell(name, mde=0.2201) for name in d.SCENARIOS]),
                  sentence="resolved: 0 safer, 0 worse (paired test on shared seeds)")


def _safer_none_listed() -> Any:
    """A second comparison in which no scenario moved, of two scenarios."""
    return d.diff("no significant change", d.panel("resolved", [d.cell(name, mde=0.31) for name in d.SCENARIOS[:2]]),
                  sentence="resolved: 0 safer, 0 worse (paired test on shared seeds)")


@pytest.mark.parametrize("prove", [_no_change, _safer_none_listed], ids=["no significant change", "two scenarios, none moved"])
def test_f4_60_after_a_no_significant_change_verdict_enter_does_nothing(labs: Any, prove: Any) -> None:
    """F4.60: after a verdict in which none moved there is no `next`, and Enter does nothing.
    (It catches, to the letter, Enter after a `no significant change` verdict running `/where`.)"""
    lab = labs(f.with_newest(prove()))
    lab.quiet()
    without = lab.script("/verdict")
    assert re.match(r"no significant change\s{2,}", answer(without)[0])
    made = len(lab.asked())
    with_empty = lab.script("/verdict", "", "")
    assert answer(with_empty) == answer(without)
    assert len(lab.asked()) == made and "›" not in with_empty.out and lab.asked("O37", "O36") == []


def test_f4_60_a_refusal_after_a_verdict_leaves_enter_nothing_to_run(lab: Lab) -> None:
    """F4.60: Enter runs the last answer's `next`. A refused `/verdict 99` is the last answer
    and has none, so the earlier verdict's `/where {scenario}` is not run."""
    lab.quiet()
    ran = lab.script("/verdict", "/verdict 99", "")
    assert "› /where" not in ran.out and lab.asked("O37", "O36") == []


def test_f4_54_the_conversation_worth_opening_is_the_first_by_seed_that_did_not_resolve(lab: Lab) -> None:
    """F4.54, as F6's read tools choose it: of O38's rows for the scenario and the step, the
    conversation worth opening is the first by seed whose outcome is not `resolved`, whatever
    order the server lists them in. (It catches the newest chosen, not the first by seed.)"""
    rows = lab.world.rows[ARM]
    resolved_there = d.row(ARM, SCENARIO, 12, 100, "resolved", ended_at="issue_refund")
    lab.world.ended[resolved_there["id"]] = 2
    rows.append(resolved_there)
    rows.reverse()
    lab.quiet()
    lines = answer(lab.script("/where"))
    text = "\n".join(lines)
    assert re.search(r"worth opening\s{2,}seed 105", text) and "Seed 105 is worth opening" in text
    assert "seed 100" not in text.lower() and "seed 109" not in text.lower()
    named = [seen.query["timings_of"] for seen in lab.reads("O37") if "timings_of" in seen.query]
    assert named == [f.WORTH]


def test_f4_56_stats_alone_follows_the_last_verdict_answer_not_the_last_stats(lab: Lab) -> None:
    """F4.56: `/stats` with no change reads the change of this session's last *verdict*
    answer, else the newest. A change named to `/stats` is not a verdict answer."""
    lab.quiet()
    lab.script(f"/stats 2", "/stats")
    assert lab.paths("O33") == [f"/comparisons/{CHANGE_2}", f"/comparisons/{CHANGE_3}"]
    lab.script("/verdict 2", "/stats 3", "/stats")
    assert lab.paths("O33")[-1] == f"/comparisons/{CHANGE_2}", "the last verdict answer was change #2's"


@pytest.mark.parametrize(("question", "command", "tool"), [("did my last change make things worse?", "/verdict", "Prove"),
                                                            ("where do my runs die?", "/where", "Trace")])
def test_f4_57_word_is_given_the_name_of_the_tool_whose_answer_it_is(lab: Lab, question: str, command: str, tool: str) -> None:
    """F4.57: WORD is given the question, the tool's name, and the answer's fixed
    lines: Prove for a verdict, Trace for where runs die."""
    lab.quiet()
    lab.box.model(route=[{"command": command, "args": []}], word=[{"sentences": ["refund_request got worse."]}])
    lab.script(question)
    request = lab.box.model_asked("word")[0]["request"]
    assert request["tool"] == tool and request["question"] == question


def test_f4_60_a_wrong_line_after_a_verdict_leaves_enter_nothing_to_run(lab: Lab) -> None:
    """F4.60: Enter runs only what the line right above it offered. A
    wrong line (`/where --bogus`) after a verdict clears the verdict's `next`, so Enter then does
    nothing."""
    lab.quiet()
    ran = lab.script("/verdict", "/where --bogus", "")
    assert "that is not a form of /where. type /help for its forms." in ran.out
    assert "› /where" not in ran.out and lab.asked("O37", "O36") == []
