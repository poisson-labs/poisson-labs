"""A verdict, nothing measured, the baseline, and the reference form.

F5.18, F5.19, F5.21, F5.27, F5.29, F5.30, F5.31 and F5.43: `verdict()` on each of Prove's eight
words and on a comparison the cap stopped, with its keywords `names`, `check` and `flips`; the
measured, tested, started and check lines; a change's number and `open`; `not_measured()`;
`baseline()`; and the reference form, where every name is replaced by a reference.
"""

from __future__ import annotations

import inspect
from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t
import f5_support as s

LABEL = "tighten the refund prompt"
AFTER = f' after "{LABEL}"'
MEASURED = "This is change #3, measured 2026-11-21T08:00:00Z on commit 1a2b3c4."
TESTED = "48 conversations were simulated for it, at $1.92."


def _cells(*moved: tuple[str, str, tuple[int, int], tuple[int, int], float], unchanged: int = 2, mde: float = 0.1684) -> list[dict[str, Any]]:
    cells = [d.cell(name, word, before=before, after=after, q=q, mde=0.25) for name, word, before, after, q in moved]
    cells += [d.cell(f"steady_{n}", before=(9, 12), after=(9, 12), mde=mde if n == 0 else 0.1) for n in range(unchanged)]
    return cells


# Each of Prove's eight words: the document, and the verdict's lines for it in the chat's form.
def _worse() -> tuple[dict[str, Any], list[str]]:
    doc = d.diff("worse", d.panel("resolved", _cells(("refund_request", "worse", (11, 12), (4, 12), 0.0004))))
    return doc, [
        f"1 of 3 scenarios got worse{AFTER}: refund_request",
        "refund_request: resolved fell from 11 of 12 to 4 of 12. How sure: very sure.",
        "The other 2 showed no significant change. A run this size can miss a small one.",
    ]


def _safer() -> tuple[dict[str, Any], list[str]]:
    doc = d.diff("safer", d.panel("resolved", _cells(("lost_bag", "safer", (3, 12), (10, 12), 0.004), unchanged=1)))
    return doc, [
        f"1 of 2 scenarios got safer{AFTER}: lost_bag",
        "lost_bag: resolved rose from 3 of 12 to 10 of 12. How sure: sure.",
        "The other 1 showed no significant change. A run this size can miss a small one.",
    ]


def _trade() -> tuple[dict[str, Any], list[str]]:
    doc = d.diff("trade", d.panel("resolved", _cells(
        ("refund_request", "worse", (11, 12), (4, 12), 0.0004), ("lost_bag", "safer", (3, 12), (10, 12), 0.03), unchanged=1)))
    moved = {
        "refund_request": "refund_request: resolved fell from 11 of 12 to 4 of 12. How sure: very sure.",
        "lost_bag": "lost_bag: resolved rose from 3 of 12 to 10 of 12. How sure: fairly sure.",
    }
    order = [name for name in d.prove_order(doc) if name in moved]
    return doc, [
        f"1 of 3 scenarios got worse and 1 got safer{AFTER}: refund_request worse, lost_bag safer",
        *[moved[name] for name in order],
        "The other 1 showed no significant change. A run this size can miss a small one.",
    ]


def _no_change() -> tuple[dict[str, Any], list[str]]:
    doc = d.diff("no significant change", d.panel("resolved", _cells(unchanged=4)))
    return doc, [
        f"4 scenarios showed no significant change{AFTER}",
        "This run catches a change of 16.9 points or more at least 4 times in 5, and can miss a smaller one.",
    ]


def _too_small() -> tuple[dict[str, Any], list[str]]:
    doc = d.diff("too small to tell", d.panel("resolved", _cells(unchanged=3, mde=0.5501)))
    return doc, [
        f"This run was too small to tell whether anything changed{AFTER}",
        "This run catches a change of 55.1 points or more at least 4 times in 5, and can miss a smaller one.",
    ]


def _higher() -> tuple[dict[str, Any], list[str]]:
    doc = d.diff("higher", d.panel("escalated", _cells(("seat_change", "higher", (1, 12), (8, 12), 0.2)), kind=None))
    return doc, [
        f"1 of 3 scenarios had a higher escalated rate{AFTER}: seat_change",
        "seat_change: escalated rose from 1 of 12 to 8 of 12. How sure: no label (q = 0.200).",
        "The other 2 showed no significant change. A run this size can miss a small one.",
    ]


def _lower() -> tuple[dict[str, Any], list[str]]:
    doc = d.diff("lower", d.panel("escalated", _cells(("seat_change", "lower", (8, 12), (1, 12), 0.0002)), kind=None))
    return doc, [
        f"1 of 3 scenarios had a lower escalated rate{AFTER}: seat_change",
        "seat_change: escalated fell from 8 of 12 to 1 of 12. How sure: very sure.",
        "The other 2 showed no significant change. A run this size can miss a small one.",
    ]


def _mixed() -> tuple[dict[str, Any], list[str]]:
    doc = d.diff("mixed", d.panel("escalated", _cells(
        ("seat_change", "higher", (1, 12), (8, 12), 0.0002), ("lost_bag", "lower", (8, 12), (1, 12), 0.0002), unchanged=0), kind=None))
    moved = {
        "seat_change": "seat_change: escalated rose from 1 of 12 to 8 of 12. How sure: very sure.",
        "lost_bag": "lost_bag: escalated fell from 8 of 12 to 1 of 12. How sure: very sure.",
    }
    order = [name for name in d.prove_order(doc, "escalated") if name in moved]
    return doc, [
        f"1 of 2 scenarios had a higher escalated rate and 1 a lower one{AFTER}: seat_change higher, lost_bag lower",
        *[moved[name] for name in order],
    ]


EIGHT = {"worse": _worse, "safer": _safer, "trade": _trade, "no significant change": _no_change,
         "too small to tell": _too_small, "higher": _higher, "lower": _lower, "mixed": _mixed}
NAMES = ("refund_request", "seat_change", "lost_bag", "steady_0", "steady_1", "steady_2", "steady_3", "escalated", LABEL)


def _comparison(prove: Any, **more: Any) -> dict[str, Any]:
    return d.comparison(prove, label=LABEL, **more)


def test_f5_18_the_signature_is_stage_4s() -> None:
    """F5.18: `verdict(comparison, *, names=True, check=None, flips=None)`."""
    held = inspect.signature(t.lab().verdict).parameters
    assert list(held) == ["comparison", "names", "check", "flips"]
    assert [held[k].default for k in ("names", "check", "flips")] == [True, None, None]
    assert all(held[k].kind is inspect.Parameter.KEYWORD_ONLY for k in ("names", "check", "flips"))


@pytest.mark.parametrize("word", list(EIGHT))
def test_f5_18_each_of_the_eight_words_gives_section_6_2s_lines(word: str) -> None:
    """F5.18: the verdict line for the word with the scenarios that moved named in it, a line for
    each of them in Prove's order, the others line only when some moved, the limit from
    `max_mde_unchanged` rounded up where none did, and then the measured, tested and started
    lines. Every count is one of Prove's."""
    prove, lines = EIGHT[word]()
    answer = t.lab().verdict(_comparison(prove))
    assert answer.word == word and answer.kind == "verdict"
    assert t.said(answer) == [*lines, MEASURED, TESTED, t.NOT_RECORDED]
    assert all(answer.lines[n].tool == t.PROVE for n in range(len(lines))), "the verdict's lines are Prove's"
    assert answer.rows == ()


@pytest.mark.parametrize("word", list(EIGHT))
def test_f5_18_too_small_to_tell_leads_with_so_and_no_other_word_does(word: str) -> None:
    """F5.18: "too small to tell" says so first, and the limit in a line of its own right after;
    no other word says the run was too small, and the limit is never its first line."""
    prove, _ = EIGHT[word]()
    lines = t.said(t.lab().verdict(_comparison(prove)))
    small = [n for n, line in enumerate(lines) if "too small to tell" in line]
    limit = [n for n, line in enumerate(lines) if line.startswith("This run catches a change of")]
    assert small == ([0] if word == "too small to tell" else [])
    assert limit == ([1] if word in t.WITH_THE_LIMIT else [])


@pytest.mark.parametrize("word", list(EIGHT))
def test_f5_18_every_verdict_states_its_limit_with_the_one_sentence(word: str) -> None:
    """F5.18, F5.19: the limit line is `limit_sentence(P.max_mde_unchanged)`, to the
    character: once in the answer where no scenario moved, and once in `/stats` after every other,
    never in both. (It catches a limit left out of both when `safer`, or said twice.) With every
    scenario moved there is none to state, in either."""
    prove, _ = EIGHT[word]()
    event = next(iter(prove["by_event"]))
    lab = t.lab()
    sentence = lab.limit_sentence(prove["by_event"][event]["max_mde_unchanged"])
    assert (sentence is None) is (word == "mixed")
    for names in (True, False):
        answered, behind = (t.said(made(_comparison(prove), names=names)) for made in (lab.verdict, lab.stats))
        if sentence is None:
            assert not any("catches a change of" in line or "every scenario moved" in line.lower() for line in answered + behind)
        else:
            assert (answered.count(sentence), behind.count(sentence)) == ((1, 0) if word in t.WITH_THE_LIMIT else (0, 1))


@pytest.mark.parametrize(("held", "printed"), [(0.1684, "16.9"), (0.168, "16.8"), (0.16801, "16.9"), (0.07, "7.0"), (0.3334, "33.4")])
def test_f5_18_the_limit_is_rounded_up(held: float, printed: str) -> None:
    """F5.18: L is `max_mde_unchanged` as points, rounded up."""
    prove = d.diff("no significant change", d.panel("resolved", [d.cell("only", mde=held)]))
    assert t.LIMIT.format(L=printed) in t.said(t.lab().verdict(_comparison(prove)))


def test_f5_18_the_others_line_only_when_some_moved() -> None:
    """F5.18: "The other {n} showed no significant change. A run this size can miss a small one."
    is there only when a scenario moved and `n_unchanged` is above 0."""
    lab = t.lab()
    none_moved, _ = _no_change()
    assert not any(line.startswith("The other") for line in t.said(lab.verdict(_comparison(none_moved))))
    all_moved, _ = _mixed()
    assert not any(line.startswith("The other") for line in t.said(lab.verdict(_comparison(all_moved))))
    some, _ = _worse()
    assert t.OTHERS.format(n=2) in t.said(lab.verdict(_comparison(some)))


def test_f5_18_every_count_is_one_of_proves() -> None:
    """F5.18: the counts printed are Prove's own. The first line counts the cells Prove counts
    toward its word, by the flag it sets on each, and not `n_worse`, which has the flagged cells
    that do not count in it too; and a cell's figures are of the conversations both runs have, by
    the shares Prove prints of those, where a run holds others."""
    prove, _ = _worse()
    panel = prove["by_event"]["resolved"]
    moved, near, _ = (next(c for c in panel["cells"] if c["config"]["scenario"] == name) for name in ("refund_request", "steady_0", "steady_1"))
    near.update(verdict="worse", holm=False, holm_one_sided=False, events_b=5)
    moved.update(holm=True, holm_one_sided=True, holm_one_sided_direction="lower", n_a=12, n_b=20, events_a=11, events_b=9, pairs=12,
                 share_a={"value": 11 / 12}, share_b={"value": 4 / 12})
    panel["n_worse"], panel["n_unchanged"] = 2, 1
    lines = t.said(t.lab().verdict(_comparison(prove)))
    assert lines[0] == f"1 of 3 scenarios got worse{AFTER}: refund_request"
    assert lines[1].startswith("refund_request: resolved fell from 11 of 12 to 4 of 12.")
    assert lines[2:4] == ["resolved also fell on steady_0, but not clearly enough to count as worse.", t.OTHERS.format(n=1)]


def test_f5_18_at_most_eight_moved_lines_then_the_count_of_the_rest() -> None:
    """F5.18: past 8, "{n} more scenarios moved. /stats lists them."; in the reference form,
    "…; they are in the list of scenarios." instead."""
    moved = [(f"scenario_{n:02d}", "worse", (11, 12), (4, 12), 0.0004) for n in range(11)]
    prove = d.diff("worse", d.panel("resolved", _cells(*moved, unchanged=1)))
    lab = t.lab()
    chat = t.said(lab.verdict(_comparison(prove)))
    assert sum("How sure" in line for line in chat) == 8
    assert chat[9] == t.MORE_MOVED.format(n=3)
    shown = [line.split(":")[0] for line in chat[1:9]]
    assert shown == [name for name in d.prove_order(prove) if name.startswith("scenario_")][:8], "Prove's order of the cells"
    ref = t.said(lab.verdict(_comparison(prove), names=False))
    assert ref[9] == t.MORE_MOVED_REF.format(n=3)


def test_f5_18_not_run_and_setup_behind() -> None:
    """F5.18: the not-run line and the setup-behind line, in the singular and the plural,
    after the others line and the limit line, and neither when the comparison has none."""
    prove, _ = _worse()
    lab = t.lab()
    one = t.said(lab.verdict(_comparison(prove, not_run=["lost_bag"], setup_behind=1)))
    assert "1 scenario was not run." in one and "Setup was 1 change behind when this ran." in one
    two = t.said(lab.verdict(_comparison(prove, not_run=["lost_bag", "seat_change"], setup_behind=2)))
    assert "2 scenarios were not run." in two and "Setup was 2 changes behind when this ran." in two
    none = t.said(lab.verdict(_comparison(prove)))
    assert not any("not run" in line or "behind" in line for line in none)
    assert two.index("2 scenarios were not run.") > two.index(t.OTHERS.format(n=2))
    still, _ = _no_change()
    three = t.said(lab.verdict(_comparison(still, not_run=["lost_bag", "seat_change"])))
    assert three.index("2 scenarios were not run.") > three.index(t.LIMIT.format(L="16.9"))


def test_f5_18_with_no_label_the_after_clause_is_left_out() -> None:
    prove, lines = _worse()
    answer = t.lab().verdict(d.comparison(prove, label=None))
    assert t.said(answer)[0] == "1 of 3 scenarios got worse: refund_request"


def test_f5_18_the_event_is_resolved_or_proves_first_event() -> None:
    """F5.18: the event is `resolved` when Prove's `by_event` has it, whatever its place;
    otherwise the first name in Prove's `events`."""
    lab = t.lab()
    other = d.panel("escalated", [d.cell("refund_request", "higher", before=(1, 12), after=(8, 12), q=0.2)], kind=None)
    resolved = d.panel("resolved", _cells(("refund_request", "worse", (11, 12), (4, 12), 0.0004)))
    both = d.diff("worse", other, resolved)
    assert list(both["by_event"]) == ["escalated", "resolved"]
    assert t.said(lab.verdict(_comparison(both)))[0] == f"1 of 3 scenarios got worse{AFTER}: refund_request"
    third = d.panel("wrong_refund", [d.cell("refund_request", "higher", before=(2, 12), after=(9, 12), q=0.2)], kind=None)
    none = d.diff("higher", other, third, events=["wrong_refund", "escalated"])
    assert t.said(lab.verdict(_comparison(none)))[0] == f"1 of 1 scenario had a higher wrong_refund rate{AFTER}: refund_request"


def test_f5_18_stopped_by_the_cap_has_the_word_stopped_and_no_verdict_word() -> None:
    """F5.18: a comparison the cap stopped has the word `stopped` and no verdict word anywhere
    in the answer, in either form, whatever Prove's document says. (It catches a cap stop
    shown with the word `worse`.)"""
    prove, _ = _worse()
    lab = t.lab()
    for names in (True, False):
        for held in (prove, None):
            answer = lab.verdict(_comparison(held, stopped="cap", verdict="worse" if held else None), names=names)
            assert answer.word == "stopped"
            assert t.verdict_words_in(t.everything(answer)) == [], t.said(answer)
            assert answer.allowed.verdict_words == ()
            assert not any("How sure" in line for line in t.said(answer))


def test_f5_18_the_stopped_line() -> None:
    """F5.18: "Stopped at the cap after {k} of {N conversations}, ${spent} of ${cap}.
    There is no verdict."

    Read from contract 1.2's comparison: O33 carries the conversations done and what was spent,
    and, since 1.2, the conversations planned and the cap, as `tested.planned` and
    `tested.cap_usd`."""
    more = t.waiting("contract.stopped", "contract 1.2 gives a cap-stopped comparison its conversations planned and its cap")
    tested = {"scenarios": None, "conversations": 31, "cost_usd": "2.00", "not_run": None, **more["tested"]}
    answer = t.lab().verdict(_comparison(None, stopped="cap", tested=tested))
    assert t.said(answer)[0] == t.STOPPED.format(k=31, N=more["tested"]["planned"], spent="2.00", cap=more["tested"]["cap_usd"])


def test_f5_18_not_compared() -> None:
    """F5.18: "Not compared: {names}, declared neither a success
    nor a failure."; in the reference form the names are counted and referred to.

    Read from Prove 0.5.0's `diff/1`, which holds `left_out` when an outcome was left out."""
    more = t.waiting("prove.left_out", "Prove publishes `left_out` in `diff/1`")
    names = more["left_out"]
    prove, _ = _worse()
    prove.update(more)
    lab = t.lab()
    assert t.NOT_COMPARED.format(names=", ".join(names)) in t.said(lab.verdict(_comparison(prove)))
    ref = lab.verdict(_comparison(prove), names=False)
    assert t.NOT_COMPARED_REF.format(n=len(names)) in t.said(ref)
    assert [one.name for one in ref.refs if one.kind == "outcome"] == list(names)


def test_f5_18_flips_adds_no_line() -> None:
    """F5.18: `flips`, O44's answer, adds no line to a verdict."""
    prove, _ = _worse()
    lab = t.lab()
    before, after = d.worse_rows()
    for names in (True, False):
        plain = lab.verdict(_comparison(prove), names=names)
        assert t.said(lab.verdict(_comparison(prove), names=names, flips=d.pairs(before, after))) == t.said(plain)


# --- F5.31: measured, tested, started, check --------------------------------------------------------


def test_f5_31_the_measured_line_for_each_state() -> None:
    """F5.31: the change's number, when it was measured and the commit's first seven
    characters; "with uncommitted changes" for a dirty tree; "not recorded" with no commit; and
    "This change was measured …" with no number. The number is the digits after the last
    `-compare-` of the comparison's name."""
    prove, _ = _worse()
    lab = t.lab()

    def measured(**more: Any) -> str:
        return next(line for line in t.said(lab.verdict(_comparison(prove, **more))) if "measured" in line)

    assert measured() == MEASURED
    assert measured(commit=d.commit(dirty=True)) == "This is change #3, measured 2026-11-21T08:00:00Z on commit 1a2b3c4, with uncommitted changes."
    assert measured(commit=None) == "This is change #3, measured 2026-11-21T08:00:00Z; its commit is not recorded."
    assert measured(name="cs-agents-compare-12") == "This is change #12, measured 2026-11-21T08:00:00Z on commit 1a2b3c4."
    assert measured(name="a-compare-7-compare-41") == "This is change #41, measured 2026-11-21T08:00:00Z on commit 1a2b3c4."
    for unnumbered in ("nightly", "cs-agents-compare-", "cs-agents-compare-3b", "compare-3", "cs-agents-run-3"):
        assert measured(name=unnumbered) == "This change was measured 2026-11-21T08:00:00Z on commit 1a2b3c4.", unnumbered
    assert measured(name="nightly", commit=None) == "This change was measured 2026-11-21T08:00:00Z; its commit is not recorded."


def test_f5_31_the_tested_line_and_a_cost_that_is_not_recorded() -> None:
    """F5.31: a `null` cost reads "not recorded", never `$0`."""
    prove, _ = _worse()
    lab = t.lab()

    def tested(**more: Any) -> list[str]:
        return [line for line in t.said(lab.verdict(_comparison(prove, **more))) if "simulated" in line]

    assert tested() == [TESTED]
    assert tested(conversations=1746, cost_usd="0.021") == ["1,746 conversations were simulated for it, at $0.021."]
    assert tested(cost_usd=None) == ["48 conversations were simulated for it; the cost is not recorded."]
    assert tested(conversations=None, cost_usd=None) == [], "a count the document does not hold is not printed"
    for names in (True, False):
        assert "$0" not in t.everything(lab.verdict(_comparison(prove, cost_usd=None), names=names))


STARTS = [
    (d.started("person", "cli"), "Started by a person at the terminal."),
    (d.started("person", "chat"), "Started by a person in the chat."),
    (d.started("person", "dashboard"), "Started by a person on the dashboard."),
    (d.started("scheduler", None), "Started by the scheduler."),
    (d.started("runner", "runner"), "Started by the change runner."),
    (d.started("action", "action"), "Started by a pull request's workflow."),
    (d.started("person", "cli", plan="cs-agents-compare-3"), "Started by a person at the terminal, from a plan."),
    (d.started("person", "chat", plan="cs-agents-compare-3"), "Started by a person in the chat, from a plan."),
    (d.started("person", "dashboard", plan="cs-agents-compare-3"), "Started by a person on the dashboard, from a plan."),
    (d.started("scheduler", None, plan="cs-agents-compare-3"), "Started by the scheduler, from a plan."),
    (d.started("runner", "runner", plan="cs-agents-compare-3"), "Started by the change runner, from a plan."),
    (d.started("action", "action", plan="cs-agents-compare-3"), "Started by a pull request's workflow, from a plan."),
    (None, "Who started it is not recorded."),
]


@pytest.mark.parametrize(("started", "line"), STARTS, ids=[line for _, line in STARTS])
def test_f5_31_the_started_line_for_each_state(started: Any, line: str) -> None:
    """F5.31: built from the kind of starter and the client word."""
    prove, _ = _worse()
    for names in (True, False):
        lines = t.said(t.lab().verdict(_comparison(prove, started=started), names=names))
        assert [one for one in lines if one.startswith(("Started by", "Who started"))] == [line]


def test_f5_31_the_started_line_never_names_who() -> None:
    """F5.31: never from `by.name`, nor the plan's name, nor an id."""
    prove, _ = _worse()
    started = d.started("person", "cli", plan="PCT-PLAN-NAME", name="PCT-PERSON-NAME")
    for names in (True, False):
        answer = t.lab().verdict(_comparison(prove, started=started), names=names)
        whole = t.everything(answer) + repr(answer.rows) + repr(answer.allowed)
        assert "PCT-PERSON-NAME" not in whole and "PCT-PLAN-NAME" not in whole and "usr_" not in whole


def test_f5_31_the_check_line_appears_exactly_when_fail_on_is_set() -> None:
    """F5.31: from O35's `check/1` and `fail_on`; only when poisson.toml lists a `fail_on`. A word
    that is only Prove's own default is no rule of the repo's, and gives no line."""
    prove, _ = _worse()
    lab = t.lab()

    def checks(check: Any) -> list[str]:
        return [line for line in t.said(lab.verdict(_comparison(prove), check=check)) if "check" in line]

    assert checks(d.o35(d.check(False))) == [t.CHECK_FAILS]
    assert checks(d.o35(d.check(True))) == [t.CHECK_HOLDS]
    assert checks(d.o35(d.check(False), fail_on=None)) == []
    assert checks(d.o35(d.check(False), fail_on=[])) == []
    assert checks(d.o35(None)) == []
    assert checks({**d.o35(d.check(False)), "fail_on": "worse"}) == []
    assert checks(None) == []
    answer = lab.verdict(_comparison(prove), check=d.o35(d.check(False)))
    assert t.said(answer)[-4:] == [MEASURED, TESTED, t.NOT_RECORDED, t.CHECK_FAILS], "out of order"
    assert t.tools(answer)[t.CHECK_FAILS] == t.PROVE


# --- F5.30: nothing measured; F5.21: the baseline ---------------------------------------------------


@pytest.mark.parametrize("names", [True, False])
def test_f5_30_not_measured_with_a_baseline(names: bool) -> None:
    """F5.30: the headline, then the parts changed since the baseline when O6 lists any;
    `open` is the changes page; `next` the comparison's plan; no verdict word and no per-scenario
    figure."""
    lab = t.lab()
    answer = lab.not_measured(baseline=d.baseline(), system=d.system(state="baseline", changed_parts=["prompt:refunds", "tool:quote"]), names=names)
    assert answer.word == "not measured" and answer.kind == "verdict"
    assert t.said(answer) == [t.NOT_MEASURED, "2 parts changed since the baseline."]
    assert (answer.next, answer.open, answer.more) == ("/plan compare", "/changes", None)
    one = lab.not_measured(baseline=d.baseline(), system=d.system(state="baseline", changed_parts=["prompt:refunds"]), names=names)
    assert t.said(one) == [t.NOT_MEASURED, "1 part changed since the baseline."]
    for parts in ([], None):
        none = lab.not_measured(baseline=d.baseline(), system=d.system(state="baseline", changed_parts=parts), names=names)
        assert t.said(none) == [t.NOT_MEASURED]
    for held in (answer, one):
        whole = t.everything(held)
        assert t.verdict_words_in(whole) == [] and t.THE_PHRASE not in whole and "points" not in whole
        assert "0 changes" not in whole and "prompt:refunds" not in whole


@pytest.mark.parametrize("names", [True, False])
def test_f5_30_not_measured_with_no_baseline(names: bool) -> None:
    answer = t.lab().not_measured(names=names)
    assert answer.word == "not measured"
    assert t.said(answer) == [t.NO_BASELINE]
    assert (answer.next, answer.open, answer.more) == ("/plan baseline", "/changes", None)


@pytest.mark.parametrize("names", [True, False])
def test_f5_21_the_baseline_holds_no_per_scenario_figure_and_no_word_of_chance(names: bool) -> None:
    """F5.21 (KT14): `baseline()` gives the parts-changed line, no figure for a scenario and no word
    of chance. With no count of resolved conversations in Prove's document, the resolved line is
    left out, never filled in."""
    answer = t.lab().baseline(d.baseline(), d.system(state="baseline", changed_parts=["prompt:refunds"]), names=names)
    assert answer.word == "baseline" and answer.kind == "baseline"
    assert t.said(answer) == ["1 part changed since the baseline."]
    whole = t.everything(answer).lower()
    assert "points" not in whole and "smallest change" not in whole and not s.forbidden_in(whole)
    assert "resolved" not in whole and "48" not in whole


@pytest.mark.parametrize("names", [True, False])
def test_f5_21_the_baselines_resolved_line(names: bool) -> None:
    """F5.21: "{system} resolved {k} of {N conversations}.", tool Prove; "The system resolved
    …" in the reference form.

    WAITING on Prove: no published Prove document gives a baseline's count of
    resolved conversations. `sweep/1` and `runs/1` hold `rows` and no count of an outcome."""
    more = t.waiting("prove.baseline_resolved", "Prove publishes a baseline's count of resolved conversations")
    held = d.baseline(prove={**d.sweep(more["n"]), **more["prove"]})
    lab = t.lab()
    answer = lab.baseline(held, d.system(state="baseline"), names=names)
    who = d.SYSTEM if names else "The system"
    assert t.said(answer)[0] == f"{who} resolved {more['k']} of {more['n']} conversations."
    assert answer.lines[0].tool == t.PROVE
    assert t.said(lab.not_measured(baseline=held, system=d.system(state="baseline"), names=names))[1] == t.said(answer)[0]


# --- F5.29: the reference form ----------------------------------------------------------------------


@pytest.mark.parametrize("word", list(EIGHT))
def test_f5_29_the_reference_form_is_the_chat_form_with_each_name_replaced(word: str) -> None:
    """F5.29: with `names=False` every line is its chat form with each slot's name replaced
    by its reference and the `after "{label}"` clause left out, so the counts, verdict words,
    limits and "How sure" labels are the same characters."""
    prove, _ = EIGHT[word]()
    lab = t.lab()
    chat = lab.verdict(_comparison(prove), check=d.o35(d.check(False)))
    ref = lab.verdict(_comparison(prove), names=False, check=d.o35(d.check(False)))
    names = {name: (one if kind != "outcome" else one) for one, (kind, name) in t.refs(ref).items()}
    expected = [t.swap(line.replace(AFTER, ""), names) for line in t.said(chat)]
    assert t.said(ref) == expected
    assert (ref.word, ref.kind) == (chat.word, chat.kind)
    assert chat.refs == (), "the chat's form holds names, and no references"


@pytest.mark.parametrize("word", list(EIGHT))
def test_f5_29_no_name_from_the_document_is_in_any_line_next_or_open(word: str) -> None:
    """F5.29: no scenario, outcome, label, system or run name of the document appears in a
    line, `headline`, `next` or `open` of the reference form."""
    prove, _ = EIGHT[word]()
    ref = t.lab().verdict(_comparison(prove), names=False)
    whole = t.everything(ref)
    for name in (*NAMES, d.SYSTEM, "cs-agents-compare-3", "cs-agents-arm-3", "prompts/refunds.md"):
        assert name not in whole, name
    assert ref.label is None


def test_f5_29_references_are_numbered_from_1_per_kind_in_order_of_first_appearance() -> None:
    """F5.29: each reference resolves to one `Ref` of its kind; N counts from 1 within its kind,
    in the order the references first appear in the answer."""
    moved = [(f"scenario_{n:02d}", "higher", (1, 12), (8, 12), 0.0004) for n in range(5)]
    prove = d.diff("higher", d.panel("escalated", _cells(*moved, unchanged=1), kind=None))
    ref = t.lab().verdict(_comparison(prove), names=False)
    written = t.references(t.everything(ref))
    assert written == ["outcome 1", *[f"scenario {n}" for n in range(1, 6)]]
    assert [one.ref for one in ref.refs] == written
    held = t.refs(ref)
    assert held["outcome 1"] == ("outcome", "escalated")
    moved_order = [name for name in d.prove_order(prove, "escalated") if name.startswith("scenario_")]
    assert [held[f"scenario {n}"] for n in range(1, 6)] == [("scenario", name) for name in moved_order]
    assert len({one.ref for one in ref.refs}) == len(ref.refs) and len({(one.kind, one.name) for one in ref.refs}) == len(ref.refs)


def test_f5_29_resolved_is_printed_as_itself() -> None:
    """F5.29: the lab's own `resolved` is no name; any other outcome is `outcome N`."""
    prove, _ = _worse()
    ref = t.lab().verdict(_comparison(prove), names=False)
    assert "scenario 1: resolved fell from 11 of 12 to 4 of 12. How sure: very sure." in t.said(ref)
    assert [one.kind for one in ref.refs] == ["scenario"]


def test_f5_29_a_ref_is_frozen_and_built_with_keywords() -> None:
    """F5.29: `Ref(ref, kind, name)`; `Answer.refs` is a tuple of them."""
    lab = t.lab()
    one = lab.Ref(ref="scenario 1", kind="scenario", name="irregular_ops")
    assert (one.ref, one.kind, one.name) == ("scenario 1", "scenario", "irregular_ops")
    with pytest.raises(TypeError):
        lab.Ref("scenario 1", "scenario", "irregular_ops")
    with pytest.raises(Exception):
        one.name = "other"  # type: ignore[misc]
    prove, _ = _worse()
    assert isinstance(lab.verdict(_comparison(prove), names=False).refs, tuple)


# --- F5.43: next, open, more ------------------------------------------------------------------------


def test_f5_43_a_verdicts_next_open_and_more() -> None:
    """F5.43: `next` is `/where {the first scenario that got worse}` in the chat
    and the same with that scenario's reference in the reference form; `open` is the change's page as a
    route below the system, which the surface completes; `more` is `/stats` in the chat only.
    Where nothing moved, `next` is the plan that measures the next edit, said as that."""
    lab = t.lab()
    prove, _ = _trade()
    first = "refund_request"
    assert first in d.prove_order(prove)
    chat = lab.verdict(_comparison(prove))
    assert (chat.next, chat.open, chat.more) == (f"/where {first}", "/changes/3", "/stats")
    ref = lab.verdict(_comparison(prove), names=False)
    written = next(name for name, held in t.refs(ref).items() if held == ("scenario", first))
    assert (ref.next, ref.open, ref.more) == (f"where_runs_die for {written}", "/changes/3", None)
    none, _ = _no_change()
    still = lab.verdict(_comparison(none))
    assert (still.next, still.next_note) == ("/plan compare", "after your next edit")
    assert lab.verdict(_comparison(none), names=False).next == "plan, kind compare"
    assert lab.verdict(_comparison(none)).more == "/stats"


def _reversed(prove: dict[str, Any], first: str) -> dict[str, Any]:
    """The document with this scenario's cells first of every event's."""
    for event in prove["by_event"].values():
        event["cells"].sort(key=lambda cell: cell["config"]["scenario"] != first)
    assert d.prove_order(prove)[0] == first
    return prove


@pytest.mark.parametrize("first", ["lost_bag", "refund_request"])
def test_f5_43_the_scenario_that_got_worse_is_next_wherever_prove_puts_it(first: str) -> None:
    """A change that made one scenario worse and another safer: the conversations to read are the
    worse one's, in the chat's answer and in the coding agent's, whichever Prove wrote first."""
    lab = t.lab()
    prove = _reversed(_trade()[0], first)
    assert lab.verdict(_comparison(prove)).next == "/where refund_request"
    ref = lab.verdict(_comparison(prove), names=False)
    written = next(name for name, held in t.refs(ref).items() if held == ("scenario", "refund_request"))
    assert ref.next == f"where_runs_die for {written}"


def test_f5_43_with_none_worse_the_first_that_moved_is_next() -> None:
    lab = t.lab()
    assert lab.verdict(_comparison(_safer()[0])).next == "/where lost_bag"


def test_f5_43_open_for_a_change_with_no_number() -> None:
    """F5.43: a route's part that names a record takes its number, its name or its id. With
    no number the chat's route holds the name and the reference form's the id, which is no name."""
    prove, _ = _worse()
    lab = t.lab()
    held = _comparison(prove, name="nightly")
    assert lab.verdict(held).open == "/changes/nightly"
    assert lab.verdict(held, names=False).open == f"/changes/{held['id']}"


def test_f5_43_ran_is_o33s() -> None:
    prove, _ = _worse()
    held = _comparison(prove)
    for names in (True, False):
        assert t.lab().verdict(held, names=names).ran == held["ran"]


# --- F5.27 ------------------------------------------------------------------------------------------


def test_f5_27_how_sure_is_proves_own_table() -> None:
    """F5.27: `HOW_SURE` equals `poisson_prove.plain.CONFIDENCE_THRESHOLDS`. Prove is a
    requirement, so this fails, and never skips, where Prove cannot be imported."""
    import poisson_prove.plain as plain

    assert tuple(tuple(pair) for pair in t.lab().HOW_SURE) == tuple(tuple(pair) for pair in plain.CONFIDENCE_THRESHOLDS)


@pytest.mark.parametrize(("q", "label"), [(0.0009, "very sure"), (0.001, "sure"), (0.0099, "sure"), (0.01, "fairly sure"),
                                           (0.0499, "fairly sure"), (0.05, "no label (q = 0.050)"), (2.3e-08, "very sure")])
def test_f5_27_the_label_is_the_first_whose_bound_q_is_strictly_below(q: float, label: str) -> None:
    prove = d.diff("worse", d.panel("resolved", _cells(("refund_request", "worse", (11, 12), (4, 12), q))))
    assert f"How sure: {label}." in t.said(t.lab().verdict(_comparison(prove)))[1]
