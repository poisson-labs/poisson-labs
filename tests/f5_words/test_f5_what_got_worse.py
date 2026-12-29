"""What a person is told of a change, on documents Prove printed itself.

The first line names what got worse, by Prove's own count. A scenario's figures are of the
conversations both runs have; the ones lost to an error are said beside them; a row that moved and
does not count is said in one line; and what a run can miss is said where nothing moved, and in
the statistics otherwise. Four versions of Prove answer the same.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

import f5_fixed_text as t
import prove_documents as docs

OTHERS = "The other {n} showed no significant change. A run this size can miss a small one."
LIMIT = "This run catches a change of {L} points or more at least 4 times in 5, and can miss a smaller one."
CRASH = "app_error is the agent's own code stopping with an error."

#: Each case: what is said, down to the lines on when and how many; what comes next; and the line
#: a pull request's status shows.
SAID: dict[str, tuple[str, list[str], str | None, str]] = {
    "errors_contradict": ("safer", [
        "1 of 4 scenarios got safer: refund",
        "refund: resolved rose from 69 of 142 to 83 of 142. How sure: very sure.",
        "40 of refund's 182 conversations after the edit ended in an error (none before), and are not counted.",
        OTHERS.format(n=3)], "/where refund",
        "safer: 1 of 4 scenarios (refund 69 → 83 of 142); 40 conversations lost to errors"),
    "one_counted": ("worse", [
        "1 of 9 scenarios got worse: s1_refund",
        "s1_refund: resolved fell from 154 of 194 to 124 of 194. How sure: very sure.",
        OTHERS.format(n=8)], "/where s1_refund",
        "worse: 1 of 9 scenarios (s1_refund 154 → 124 of 194)"),
    "one_counted_three_flagged": ("worse", [
        "1 of 4 scenarios got worse: refund",
        "refund: resolved fell from 109 of 182 to 79 of 182. How sure: very sure.",
        "resolved also fell on cancel, seat_change and baggage, but not clearly enough to count as worse."], "/where refund",
        "worse: 1 of 4 scenarios (refund 109 → 79 of 182)"),
    "worse_elsewhere": ("worse", [
        "1 of 4 scenarios got worse on forbidden_action: on_time_complaint",
        "on_time_complaint: forbidden_action rose from 0 of 31 to 12 of 31. How sure: fairly sure.",
        OTHERS.format(n=3)], "/where on_time_complaint",
        "worse: 1 of 4 scenarios on forbidden_action (on_time_complaint 0 → 12 of 31)"),
    "crash_elsewhere": ("trade", [
        "1 of 4 scenarios got worse on app_error and 1 got safer on unresolved: on_time_complaint",
        f"on_time_complaint: app_error rose from 0 of 31 to 14 of 31. {CRASH} How sure: sure.",
        OTHERS.format(n=3)], "/where on_time_complaint",
        "trade: 1 worse on app_error and 1 safer on unresolved of 4 scenarios"),
    "flags_not_counted": ("no significant change", [
        "4 scenarios showed no significant change",
        "resolved fell on cancel, seat_change, baggage and 1 more, but not clearly enough to count as worse."], "/plan compare",
        "no significant change: 4 scenarios"),
    "lost_conditions": ("no significant change", [
        "3 of 4 scenarios gave no result, because every conversation of cancel, seat_change and baggage after the edit ended in an error",
        "1 scenario showed no significant change",
        LIMIT.format(L="16.2")], "/where cancel",
        "no significant change: 1 of 4 scenarios; 3 gave no result; catches 16.2 pts 4 times in 5"),
    "demo_errors": ("too small to tell", [
        "This run was too small to tell whether anything changed",
        "8 of wrong_item's 31 conversations after the edit ended in an error (none before), and are not counted.",
        LIMIT.format(L="54.5")], "/where wrong_item",
        "too small to tell: 4 scenarios; 8 conversations lost to errors; catches 54.5 pts 4 times in 5"),
    "nothing_moved": ("no significant change", [
        "4 scenarios showed no significant change",
        LIMIT.format(L="18.8")], "/plan compare",
        "no significant change: 4 scenarios; catches 18.8 pts 4 times in 5"),
}
ASKED = [(version, case) for case in docs.IN_EACH for version in docs.VERSIONS]
ASKED += [("0.7.5", "crash_elsewhere"), ("0.7.5", "flags_not_counted"), ("0.7.5", "lost_conditions"), ("0.7.5", "demo_errors"), ("0.7.4", "nothing_moved")]


def found(answer: Any) -> list[str]:
    """An answer's lines down to the one that says when the change was measured."""
    lines = t.said(answer)
    return lines[: next(n for n, line in enumerate(lines) if line.startswith("This is change #"))]


@pytest.mark.parametrize(("version", "case"), ASKED)
def test_the_answer_is_proves_own_count_whatever_version_printed_it(version: str, case: str) -> None:
    """The word, each line down to the measured one, and the next step."""
    comparison, _ = docs.planted(version, case)
    word, lines, next_, _ = SAID[case]
    answer = t.lab().verdict(comparison)
    assert (answer.word, found(answer), answer.next) == (word, lines, next_)


@pytest.mark.parametrize(("version", "case"), ASKED)
def test_a_pull_requests_status_says_the_same(version: str, case: str) -> None:
    comparison, _ = docs.planted(version, case)
    line = t.lab().status_line(comparison)
    assert line == SAID[case][3] and len(line) <= 140


@pytest.mark.parametrize(("version", "case"), ASKED)
def test_a_coding_agent_is_told_the_same_with_a_reference_for_each_name(version: str, case: str) -> None:
    """The reference form holds no name of the repo's or the run's, and with its references put
    back it is the chat's lines, character for character."""
    comparison, _ = docs.planted(version, case)
    answer = t.lab().verdict(comparison, names=False)
    held = {one.ref: one.name for one in answer.refs}
    plain = " ".join(found(answer))
    assert not any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", plain) for name in held.values()), plain
    back = [re.sub(r"\b(?:scenario|outcome) \d+\b", lambda ref: held.get(ref.group(), ref.group()), line) for line in found(answer)]
    assert back == SAID[case][1]


@pytest.mark.parametrize(("version", "case"), ASKED)
def test_the_first_line_and_the_lines_under_it_never_disagree_on_a_count(version: str, case: str) -> None:
    """Every scenario is in one place: named as moved, as not clear enough to count, as having
    given no result, or in "the other N"."""
    comparison, _ = docs.planted(version, case)
    lines = found(t.lab().verdict(comparison))
    names = [one["config"]["scenario"] for one in comparison["prove"]["coverage"]]
    moved = {name for name in names for line in lines if line.startswith(f"{name}: ")}
    unclear = next((line for line in lines if "not clearly enough" in line), "")
    more = re.search(r" and (\d+) more, but", unclear)
    said = {name for name in names if re.search(rf"\b{name}\b", unclear)}
    others = next((int(found_[1]) for line in lines if (found_ := re.match(r"The other (\d+) ", line))), 0)
    none_moved = next((int(found_[1]) for line in lines if (found_ := re.match(r"(\d+) scenarios? showed", line))), 0)
    gone = next((int(found_[1]) for line in lines if (found_ := re.match(r"(\d+) of \d+ scenarios? gave no result", line))), 0)
    if none_moved:
        assert not moved and not others and none_moved + gone == len(names)
    elif moved:
        assert len(moved) + len(said) + (int(more[1]) if more else 0) + others + gone == len(names)


def test_what_a_run_can_miss_is_in_the_statistics_where_something_moved() -> None:
    """Said once and by one sentence: on the first screen where nothing moved, and otherwise with
    the statistics, which a person asks for."""
    lab = t.lab()
    for name, limit, first in (("compare-1", "11.5", False), ("compare-3", "17.2", False), ("compare-6", "11.5", False), ("compare-2", "17.2", True)):
        comparison = docs.rent_desk(name)["comparison"]
        said = LIMIT.format(L=limit)
        assert (said in t.said(lab.verdict(comparison))) is first, name
        assert (said in t.said(lab.stats(comparison))) is not first, name


def test_the_rent_desks_changes_in_words() -> None:
    """A person's own agent: one scenario worse, several worse, one safer, and none moved."""
    lab = t.lab()
    said = {name: lab.verdict(docs.rent_desk(name)["comparison"]) for name in ("compare-1", "compare-3", "compare-6", "compare-2")}
    assert found(said["compare-1"]) == [
        "1 of 4 scenarios got worse: heating-credit",
        "heating-credit: resolved fell from 144 of 182 to 72 of 182. How sure: very sure.", OTHERS.format(n=3)]
    assert found(said["compare-3"]) == [
        "2 of 4 scenarios got worse: dripping-tap and no-heat-tonight",
        "dripping-tap: resolved fell from 175 of 182 to 75 of 182. How sure: very sure.",
        "no-heat-tonight: resolved fell from 173 of 182 to 89 of 182. How sure: very sure.", OTHERS.format(n=2)]
    assert found(said["compare-6"]) == [
        "1 of 4 scenarios got safer: heating-credit",
        "heating-credit: resolved rose from 144 of 182 to 182 of 182. How sure: very sure.", OTHERS.format(n=3)]
    assert found(said["compare-2"]) == ["4 scenarios showed no significant change", LIMIT.format(L="17.2")]


def test_no_word_of_a_rule_nobody_wrote() -> None:
    """The check's line is said for the list a setup file holds. The one word Prove's own document
    holds, where the file has no `fail_on`, is nobody's rule here."""
    held = docs.rent_desk("compare-1")
    assert isinstance(held["check"]["fail_on"], str), "the rent desk wrote no fail_on, and the document holds Prove's own word"
    lab = t.lab()
    assert not any("fail_on" in line for line in t.said(lab.verdict(held["comparison"], check=held["check"])))
    listed = {**held["check"], "fail_on": ["worse"]}
    assert "Prove's check against this repo's fail_on fails on this change." in t.said(lab.verdict(held["comparison"], check=listed))


def test_the_statistics_round_as_every_other_figure_is_rounded() -> None:
    """A level is a percentage of two decimals at most, and what a run could see of a rise and of
    a fall is said in words."""
    rows = {row.label: row.values[0] for row in t.lab().stats(docs.rent_desk("compare-1")["comparison"]).rows}
    lines = [rows[name] for name in ("dripping-tap", "lease-end", "heating-credit", "no-heat-tonight")]
    for line in lines:
        assert re.search(r"interval \S+ to \S+ \(\d{1,3}(?:\.\d{1,2})?%\)", line), line
        assert re.search(r"  (?:no room for a rise|could not have seen a rise|could see a rise of \d+\.\d), (?:no room for a fall|could not have seen a fall|could see a fall of \d+\.\d)$", line), line
        assert "none detectable" not in line and "no room up" not in line
    assert "no room for a rise, could see a fall of" in rows["lease-end"]


# --- a fix check ----------------------------------------------------------------------------------


def test_a_fix_checks_limit_stands_with_its_statistics_when_trace_found_a_difference() -> None:
    """Trace's limit is part of the answer where Trace found no difference, and a figure to ask for
    where it found one."""
    lab = t.lab()
    fix, comparison = docs.rent_desk_fix("fix-2"), docs.rent_desk("fix-2")["comparison"]
    assert fix["verdict"] == "different"
    assert not any(line.startswith("This check") for line in t.said(lab.fix_check(fix, comparison)))
    said = [line for line in t.said(lab.fix_stats(fix, None)) if line.startswith("This check")]
    assert len(said) == 1 and re.fullmatch(r"This check catches a drop of \d+\.\d points or more at least 4 times in 5, and can miss a smaller one\.", said[0])


def test_a_fix_that_did_not_work_is_followed_by_where_and_not_by_a_pinned_test() -> None:
    """The change still made a scenario worse: what is next is where its conversations end."""
    lab = t.lab()
    assert lab.fix_check(docs.rent_desk_fix("fix-3"), docs.rent_desk("fix-3")["comparison"]).next == "/where heating-credit"
    assert lab.fix_check(docs.rent_desk_fix("fix-2"), docs.rent_desk("fix-2")["comparison"]).next == "/pin rent-desk-fix-2"


# --- what an earlier change made worse ------------------------------------------------------------


def renamed(comparison: dict[str, Any], old: str, new: str) -> dict[str, Any]:
    """The comparison with one scenario under another's name."""
    for one in [*comparison["prove"]["coverage"], *(cell for panel in comparison["prove"]["by_event"].values() for cell in panel["cells"])]:
        if one["config"]["scenario"] == old:
            one["config"]["scenario"] = new
    return comparison


def again(comparison: dict[str, Any], *earlier: dict[str, Any], **how: Any) -> list[str]:
    return [line.text for line in t.lab().change(comparison, earlier=earlier, **how).lines if line.about == "again"]


#: The change before: refund got worse in it, 79 of 182 against the baseline's 109.
def broke(name: str = "refund") -> dict[str, Any]:
    return renamed(docs.planted("0.7.5", "one_counted_three_flagged", name="desk-compare-1")[0], "refund", name)


def test_a_scenario_marked_worse_and_not_counted_is_not_clearly_back() -> None:
    """The line under it says that the scenario fell, but not clearly enough: the first line does
    not say that it is not worse."""
    now, _ = docs.planted("0.7.5", "flags_not_counted")
    said = found(t.lab().change(now, earlier=[broke()]))
    assert said == [
        "refund is not clearly back: resolved 98 of 182, against the baseline's 109. It was 79 of 182 in change #1.",
        "4 scenarios showed no significant change",
        "resolved fell on cancel, seat_change, baggage and 1 more, but not clearly enough to count as worse."]


def test_in_a_run_too_small_to_tell_nothing_is_said_to_be_back() -> None:
    now, _ = docs.planted("0.7.5", "demo_errors")
    assert now["verdict"] == "too small to tell"
    assert found(t.lab().change(now, earlier=[broke("wrong_item")]))[:2] == [
        "wrong_item is not clearly back: resolved 9 of 23, against the baseline's 9. It was 79 of 182 in change #1.",
        "This run was too small to tell whether anything changed"]


def test_a_mark_on_another_outcome_is_a_mark() -> None:
    """A scenario is worse if it got worse on any outcome, and so it is not clearly back while one
    is marked."""
    now, _ = docs.planted("0.7.4", "nothing_moved")
    held = now["prove"]["by_event"]
    names = [cell["config"]["scenario"] for cell in held["resolved"]["cells"]]
    before = broke(names[0])
    assert [line.split(":")[0] for line in again(now, before)] == [f"{names[0]} is back"]
    other = next(name for name in held if name != "resolved")
    held[other]["cells"][0].update(verdict="worse", holm=False, holm_one_sided=False)
    assert [line.split(":")[0] for line in again(now, before)] == [f"{names[0]} is not clearly back"]


def test_a_coding_agent_reads_the_same_with_references() -> None:
    now, _ = docs.planted("0.7.5", "flags_not_counted")
    answer = t.lab().change(now, earlier=[broke()], names=False)
    held = {one.ref: one.name for one in answer.refs}
    back = [re.sub(r"\b(?:scenario|outcome) \d+\b", lambda ref: held.get(ref.group(), ref.group()), line) for line in found(answer)]
    assert back == found(t.lab().change(now, earlier=[broke()])) and "refund" not in " ".join(found(answer))


def unsure(comparison: dict[str, Any], how: str) -> dict[str, Any]:
    """The fix's own comparison, as Prove prints one that does not show that the scenario is back:
    marked worse and not counted, or of a run too small to tell."""
    if how == "too small":
        comparison["verdict"] = comparison["prove"]["verdict"] = "too small to tell"
        return comparison
    cell = next(one for one in comparison["prove"]["by_event"]["resolved"]["cells"] if one["config"]["scenario"] == "heating-credit")
    cell.update(verdict="worse", holm=False, holm_one_sided=False)
    return comparison


@pytest.mark.parametrize("how", ["marked", "too small"])
@pytest.mark.parametrize("names", [True, False], ids=["names", "references"])
def test_a_fix_that_is_not_clearly_back_is_followed_by_where_and_not_by_a_pinned_test(how: str, names: bool) -> None:
    lab = t.lab()
    fix, before = docs.rent_desk_fix("fix-2"), docs.rent_desk("compare-1")["comparison"]
    clear = lab.fix_check(fix, docs.rent_desk("fix-2")["comparison"], broke=before, names=names)
    assert "is back: resolved 151 of 182" in t.said(clear)[0].replace("outcome 1", "resolved") and "pin" in clear.next
    held = lab.fix_check(fix, unsure(docs.rent_desk("fix-2")["comparison"], how), broke=before, names=names)
    if names:
        assert t.said(held)[0] == "heating-credit is not clearly back: resolved 151 of 182, against the baseline's 144. It was 72 of 182 in change #1."
        assert held.next == "/where heating-credit"
    else:
        assert " is not clearly back: " in t.said(held)[0] and "heating-credit" not in t.said(held)[0]
        assert held.next == lab.fix_check(docs.rent_desk_fix("fix-3"), docs.rent_desk("fix-3")["comparison"], broke=before, names=False).next


def test_what_the_results_do_not_tell_is_under_what_is_known_beside_the_document() -> None:
    """The line that results tell only an answer from no answer is the last of a change's answer and
    of a fix check's, also where the answer starts with what an earlier change broke."""
    lab = t.lab()
    since = ["prompts/desk.md"]
    now, _ = docs.planted("0.7.5", "flags_not_counted")
    now["runs"]["after"]["any_answer"] = True
    change = lab.change(now, earlier=[broke()], since=since)
    assert "is not clearly back" in change.lines[0].text and change.lines[-1].text == lab.ANY_ANSWER
    after = docs.rent_desk("fix-2")["comparison"]
    after["runs"]["after"]["any_answer"] = True
    check = lab.fix_check(docs.rent_desk_fix("fix-2"), after, broke=docs.rent_desk("compare-1")["comparison"], since=since)
    assert "is back" in check.lines[0].text and "has changed since" in check.lines[0].text and check.lines[-1].text == lab.ANY_ANSWER


OWN_PLAN = {"made_by": "cli", "kind": "compare", "estimate_usd": "0", "keys": []}


def test_a_run_the_demo_made_is_not_said_to_be_a_persons() -> None:
    """The demo's command records its run as a terminal's. Its own runs cost nothing and use no key."""
    from poisson_labs import reads

    lab = t.lab()
    comparison = docs.rent_desk("compare-1")["comparison"]

    def by(own: bool) -> list[str]:
        return [line.text for line in lab.change(comparison, own=own).lines if line.text.startswith("Started by")]

    assert by(True) == ["Started by the demo."] and by(False) == ["Started by a person at the terminal, from a plan."]
    assert reads.demo_own(OWN_PLAN) and reads.demo_own({**OWN_PLAN, "kind": "baseline", "estimate_usd": "0.00"})
    for other in ({"made_by": "chat"}, {"kind": "smoke"}, {"estimate_usd": "0.42"}, {"estimate_usd": None}, {"estimate_usd": "none"}, {"keys": ["A_KEY"]}):
        assert reads.demo_own({**OWN_PLAN, **other}) is False, other
    assert reads.demo_own(None) is False


@pytest.mark.parametrize(("of_the_demo", "plan", "own"), [(True, OWN_PLAN, True), (True, {**OWN_PLAN, "made_by": "chat"}, False), (False, OWN_PLAN, False)],
                         ids=["the demo's own", "a person's, in the demo's folder", "another system's"])
def test_whose_run_it_was_is_read_from_the_demos_own_plan(of_the_demo: bool, plan: dict, own: bool) -> None:
    from types import SimpleNamespace

    from poisson_labs import reads

    comparison = docs.rent_desk("compare-1")["comparison"]
    if of_the_demo:
        comparison["demo"] = {"replicates": 182}
    api = SimpleNamespace(plan=lambda name: SimpleNamespace(ok=True, doc=plan), diff=lambda name: None, comparison=lambda name: None)
    assert reads.beside(api, "no-such-system", comparison, [comparison]).own is own
