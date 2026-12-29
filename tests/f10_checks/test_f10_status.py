"""PR.37 to PR.42, lane U: the status line for a verdict, and the lab's own lines.

`words.status_line(comparison)` is given O33's document, with Prove's `diff/1` inside. What it
must read is worked out by `f10_text.status_line`, the tests' own reading of the status table.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

import f10_backend as b
import f10_text as t

pytestmark = pytest.mark.unit

NAME_40 = "refund-after-a-cancelled-flight-rebooked"       # 40 characters
NAME_41 = NAME_40 + "x"
LONG_EVENT = "handed_to_a_human_supervisor_in_the_queue"  # makes the bracketed line pass 140
assert len(NAME_40) == 40


def words() -> Any:
    import poisson_labs.words as module

    return module


def comparison(word: str | None = "worse", *, not_run: int = 0, label: str | None = "offer compensation sooner", **how: Any) -> dict[str, Any]:
    """O33's document for a finished comparison, as the built server serves it."""
    prove = b.plain(b.diff(word, **how))
    out = b.record("comparison", "cmp", f"{b.SYSTEM}-compare-8")
    covered = [c["config"]["scenario"] for c in next(iter(prove["by_event"].values()))["cells"]]
    out.update(runs={"before": {"name": f"{b.SYSTEM}-base-7"}, "after": {"name": f"{b.SYSTEM}-arm-8"}},
               arm={"kind": "working_tree", "ref": None, "model": None}, started=b.started(plan=out["name"]), label=label, files=[],
               verdict=prove["verdict"], sentence=prove["sentence"], prove=prove,
               tested={"scenarios": len(covered), "conversations": len(covered) * b.REPLICATES, "cost_usd": "0.61",
                       "not_run": [f"left-out-{i}" for i in range(not_run)]},
               setup_behind=0, stopped=None, ran="poisson-prove diff a b --json", not_read=None)
    return out


def line_of(doc: dict[str, Any]) -> str:
    line = words().status_line(doc)
    assert isinstance(line, str) and line, f"status_line gave no line for a verdict: {line!r}"
    return line


def numbers_of(value: Any) -> set[str]:
    """Every number Prove's document holds, as text."""
    found: set[str] = set()
    if isinstance(value, dict):
        for held in value.values():
            found |= numbers_of(held)
    elif isinstance(value, list):
        for held in value:
            found |= numbers_of(held)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        found.add(str(value))
    return found


# ---------------------------------------------------------------- PR.37

@pytest.mark.parametrize("word", t.VERDICT_WORDS)
def test_pr_37_the_line_for_each_of_proves_eight_words(word: str) -> None:
    doc = comparison(word)
    assert line_of(doc) == t.status_line(doc)


@pytest.mark.parametrize("word", t.VERDICT_WORDS)
def test_pr_37_the_word_is_first_lower_case_and_unchanged(word: str) -> None:
    line = line_of(comparison(word))
    assert line.startswith(word + ": "), line
    assert t.verdict_words_in(line.split(": ", 1)[0]) == [word]


@pytest.mark.parametrize("word", t.VERDICT_WORDS)
def test_pr_37_every_count_is_one_of_proves_documents(word: str) -> None:
    doc = comparison(word, scenarios=b.SCENARIOS[:5], not_run=0)
    line = line_of(doc)
    limit = t.points_up(next(iter(doc["prove"]["by_event"].values()))["max_mde_unchanged"])
    # The limit is Prove's, and the 4 in 5 is what it means: the share Prove's design plans for.
    counts = re.findall(r"\d+(?:\.\d+)?", line.replace(f"catches {limit} pts 4 times in 5", ""))
    panel = next(iter(doc["prove"]["by_event"].values()))
    # The scenarios, counted once: a panel of Prove's carries all five counts, `n_safer` and
    # `n_worse` null when the event has no kind.
    n = sum(panel[key] for key in (("n_safer", "n_worse") if panel["kind"] is not None else ("n_higher", "n_lower")) + ("n_unchanged",))
    assert set(counts) <= numbers_of(doc["prove"]) | {str(n)}, f"a number in the line is not Prove's: {line}"


@pytest.mark.parametrize(("fraction", "printed"), [("0.1684", "16.9"), ("0.168", "16.8"), ("0.16801", "16.9"), ("0.07", "7.0"),
                                                   ("0.3001", "30.1"), ("0.0999", "10.0")])
def test_pr_37_the_limit_is_limit_sentences_rounded_up(fraction: str, printed: str) -> None:
    for word in t.SAYS_ITS_LIMIT:
        doc = comparison(word, limit=fraction)
        held = next(iter(doc["prove"]["by_event"].values()))["max_mde_unchanged"]
        sentence = words().limit_sentence(held)
        assert f"catches a change of {printed} points or more" in sentence
        assert f"catches {printed} pts 4 times in 5" in line_of(doc)
    # Where something moved the line has no limit: the summary has it.
    assert "pts" not in line_of(comparison("worse", limit=fraction))


@pytest.mark.parametrize("word", ("worse", "safer", "higher", "lower"))
def test_pr_37_the_bracket_is_the_first_scenario_that_moved(word: str) -> None:
    doc = comparison(word, scenarios=("order-status", "refund-simple", "sc-slow"))
    cell = next(iter(doc["prove"]["by_event"].values()))["cells"][0]
    assert f"(order-status {cell['events_a']} → {cell['events_b']} of {cell['n_b']})" in line_of(doc)


@pytest.mark.parametrize("k", (1, 5, 12))
def test_pr_37_scenarios_not_run_come_after_the_limit(k: int) -> None:
    for word, before in (("no significant change", "4 times in 5"), ("worse", " of 24)")):
        doc = comparison(word, not_run=k)
        line = line_of(doc)
        assert line.endswith(f"{before}; {k} not run"), line
        assert line == t.status_line(doc, not_run=k)


def test_pr_37_none_not_run_adds_nothing() -> None:
    assert "not run" not in line_of(comparison("worse", not_run=0))


# ---------------------------------------------------------------- PR.38

CASES = [(word, name, n, not_run, event) for word in t.VERDICT_WORDS
         for name, n, not_run, event in (("a", 24, 0, None), (NAME_40, 9999, 99, None), (NAME_41, 24, 5, None), ("x" * 200, 9999, 999, None),
                                         (NAME_40, 9999, 99, LONG_EVENT))]


@pytest.mark.parametrize(("word", "name", "n", "not_run", "event"), CASES)
def test_pr_38_a_verdicts_line_is_at_most_140_characters_one_line_plain(word: str, name: str, n: int, not_run: int, event: str | None) -> None:
    how: dict[str, Any] = {"scenarios": (name, "refund-partial", "order-status"), "n": n}
    if event and word in ("higher", "lower", "mixed"):
        how["event"] = event
    doc = comparison(word, not_run=not_run, **how)
    if len(t.status_lines(doc, not_run=not_run)[1]) > t.LIMIT:
        # The line passes 140 characters even with its bracket dropped, and nothing else in it is
        # ever cut: nothing says what gives. Not held (README).
        how.pop("event")
        doc = comparison(word, not_run=not_run, **how)
    line = line_of(doc)
    assert len(line) <= t.LIMIT, f"{len(line)} characters: {line}"
    assert "\n" not in line and "\r" not in line and line == line.strip()
    assert line.isprintable() and not re.search(r"[`*\[\]<>]", line), f"not plain text: {line}"


@pytest.mark.parametrize("reason", [r for r, (_, line) in t.NOTES.items() if "{" not in line])
def test_pr_38_each_fixed_line_of_4_3_to_the_character_and_within_140(reason: str) -> None:
    line = words().status_note(reason)
    assert line == t.NOTES[reason][1]
    assert len(line) <= t.LIMIT and "\n" not in line and line.isprintable()


def test_pr_38_the_frozen_lines_themselves_fit_with_the_largest_figures() -> None:
    """The fixed lines themselves, with six-figure money and five-figure counts in every slot."""
    big = dict(conversations=99_999, scenarios=9_999, done=99_998, cap="999999.99", spent="999999.99", estimate="999999.99",
               left="999999.99", month_cap="999999.99", variable="A_VARIABLE_NAME_OF_FORTY_CHARACTERS_LONG_")
    for reason in t.NOTES:
        assert len(t.note(reason, **big)) <= t.LIMIT, reason


# ---------------------------------------------------------------- PR.39

@pytest.mark.parametrize("word", ("higher", "lower"))
def test_pr_39_shortening_drops_the_bracket_and_nothing_else(word: str) -> None:
    doc = comparison(word, scenarios=(NAME_40, "refund-partial", "order-status"), event=LONG_EVENT, not_run=12)
    long, short = t.status_lines(doc, not_run=12)
    assert len(long) > t.LIMIT >= len(short), "the case no longer makes the bracketed line too long"
    line = line_of(doc)
    assert line == short
    assert "(" not in line and NAME_40 not in line


@pytest.mark.parametrize("word", ("higher", "lower"))
def test_pr_39_the_word_the_counts_and_not_run_are_in_a_shortened_line(word: str) -> None:
    doc = comparison(word, scenarios=(NAME_40, "refund-partial", "order-status"), event=LONG_EVENT, not_run=12)
    assert line_of(doc) == f"{word}: {LONG_EVENT} rate in 1 of 3 scenarios; 12 not run"


@pytest.mark.parametrize("word", ("worse", "safer", "higher", "lower"))
def test_pr_39_a_name_of_40_characters_is_in_the_bracket_when_it_fits(word: str) -> None:
    doc = comparison(word, scenarios=(NAME_40, "refund-partial", "order-status"))
    assert len(t.status_lines(doc)[0]) <= t.LIMIT
    assert f"({NAME_40} " in line_of(doc)


@pytest.mark.parametrize("word", ("worse", "safer", "higher", "lower"))
def test_pr_39_a_name_over_40_characters_never_enters_the_bracket(word: str) -> None:
    doc = comparison(word, scenarios=(NAME_41, "refund-partial", "order-status"))
    line = line_of(doc)
    assert NAME_41 not in line and "(" not in line, line
    assert line == t.status_lines(doc)[1]
    assert "1 of 3 scenarios" in line


def test_pr_39_the_limit_is_never_dropped_to_fit() -> None:
    for word in t.VERDICT_WORDS:
        for name in (NAME_40, NAME_41, "y" * 120):
            line = line_of(comparison(word, scenarios=(name, "refund-partial", "order-status"), not_run=88))
            assert ("; catches 16.9 pts 4 times in 5; " in line) is (word in t.SAYS_ITS_LIMIT), line
            assert line.endswith("; 88 not run"), line


# ---------------------------------------------------------------- PR.40

@pytest.mark.parametrize("word", t.VERDICT_WORDS)
def test_pr_40_no_status_line_holds_a_word_of_f5_8_3_or_fixed(word: str) -> None:
    for not_run in (0, 3):
        line = line_of(comparison(word, not_run=not_run))
        assert t.forbidden_in(line) == [], f"{t.forbidden_in(line)} in: {line}"


def test_pr_40_no_fixed_line_holds_a_word_of_f5_8_3_or_fixed() -> None:
    for reason, (_, frozen) in t.NOTES.items():
        if "{" in frozen:
            continue
        line = words().status_note(reason)
        assert t.forbidden_in(line) == [], f"{reason}: {t.forbidden_in(line)}"


def test_pr_40_safer_is_proves_word_and_safe_is_not_a_word_of_any_line() -> None:
    line = line_of(comparison("safer"))
    assert line.startswith("safer: ")
    assert t.forbidden_in(line) == []                       # the lint matches whole words
    assert t.forbidden_in("safe: 1 of 3 scenarios") == ["safe"]
    for word in t.VERDICT_WORDS:
        assert not re.search(r"\bsafe\b", line_of(comparison(word)))
    held = words().FORBIDDEN
    assert "safe" in held and "safer" not in held


def test_pr_40_no_line_says_what_to_do() -> None:
    for word in t.VERDICT_WORDS:
        line = line_of(comparison(word)).lower()
        for said in ("merge", "safe to", "fixed", "pass", "ok to", "approve", "do not", "don't", "please"):
            assert not re.search(rf"\b{re.escape(said)}\b", line), f"{said!r} in: {line}"


# ---------------------------------------------------------------- PR.41

def test_pr_41_a_comparison_with_no_verdict_gives_no_line() -> None:
    doc = comparison(None)
    assert doc["verdict"] is None
    try:
        line = words().status_line(doc)
    except ValueError:
        return
    assert not line, f"a comparison whose verdict is null got a status line: {line!r}"


def test_pr_41_a_comparison_stopped_at_the_cap_gives_no_line() -> None:
    doc = comparison("worse")
    doc.update(verdict=None, sentence=None, prove=None, stopped="cap")
    try:
        line = words().status_line(doc)
    except ValueError:
        return
    assert not line, f"a comparison stopped at the cap got a status line: {line!r}"


def test_pr_41_a_word_that_is_not_one_of_the_eight_gives_no_line() -> None:
    doc = comparison("worse")
    doc["verdict"] = doc["prove"]["verdict"] = "regressed"
    try:
        line = words().status_line(doc)
    except ValueError:
        return
    assert not line or "regressed" not in line


def test_pr_41_no_line_of_4_3_holds_a_verdict_word() -> None:
    for reason, (_, frozen) in t.NOTES.items():
        assert t.verdict_words_in(frozen) == [], reason
        if "{" not in frozen:
            assert t.verdict_words_in(words().status_note(reason)) == [], reason


# ---------------------------------------------------------------- PR.42

def test_pr_42_too_small_to_tell_gives_the_count_and_then_the_limit() -> None:
    doc = comparison("too small to tell", scenarios=b.SCENARIOS[:4], limit="0.2812")
    assert line_of(doc) == "too small to tell: 4 scenarios; catches 28.2 pts 4 times in 5"


def test_pr_42_too_small_to_tell_with_scenarios_not_run() -> None:
    doc = comparison("too small to tell", not_run=5)
    assert line_of(doc) == "too small to tell: 3 scenarios; catches 16.9 pts 4 times in 5; 5 not run"


@pytest.mark.parametrize("word", ("worse", "safer", "higher", "lower"))
def test_pr_42_with_every_scenario_moved_the_line_says_no_limit_at_all(word: str) -> None:
    doc = comparison(word, all_moved=True)
    assert next(iter(doc["prove"]["by_event"].values()))["max_mde_unchanged"] is None
    line = line_of(doc)
    assert "3 of 3 scenarios" in line, line
    assert "pts" not in line and "catches" not in line and "could not have seen" not in line and "limit" not in line, line
    assert line == t.status_line(doc)


def test_pr_42_no_limit_and_scenarios_not_run() -> None:
    line = line_of(comparison("worse", all_moved=True, not_run=2))
    assert line == "worse: 3 of 3 scenarios (refund-simple 23 → 13 of 24); 2 not run", line
