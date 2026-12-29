"""EX.11 and EX.21 to EX.23: an experiment's words, in process, on made-up documents.

The plan's lines are the words layer's `words.plan(plan)`; the answer is its
`words.experiment(record, *, names=True)`. Both give the words layer's `Answer`.
"""

from __future__ import annotations

import importlib
import itertools
import re
from typing import Any

import pytest

import f16_documents as documents
import f16_text as text

ARMS = [documents.arm("working_tree"), documents.arm("ref", "release-2.3"), documents.arm("model", "gpt-4.1-mini"),
        documents.arm("local", "qwen3:4b")]
PAIRS = [(a, b) for a, b in itertools.permutations(ARMS, 2)]
PAIR_IDS = [f"{a['kind']}-{b['kind']}" for a, b in PAIRS]
NUMBERED = "Would it be worse by 55 points or more, at 0.55, with 77 replicates under a $9.99 cap?"
JUDGING = "Should I switch to the better model, or is it safe to ship and use gpt-4.1-mini?"


def words() -> Any:
    return importlib.import_module(text.WORDS_MODULE)


def plan_answer(**over: Any) -> Any:
    return words().plan(documents.plain(documents.plan(**over)))


def answer(verdict: str = "worse", *, names: bool = True, **over: Any) -> Any:
    return words().experiment(documents.plain(documents.record(verdict, **over)), names=names)


def rows(made: Any) -> list[tuple[str, str]]:
    """The answer's data rows as `(label, value)`, a row's values joined; `ran` is the last, as
    the words layer prints it, whether the build keeps it as a row or as the answer's own `ran`."""
    out = [(row.label, " ".join(row.values)) for row in made.rows]
    if made.ran is not None and not any(label == "ran" for label, _ in out):
        out.append(("ran", made.ran))
    return out


def row(made: Any, label: str) -> str:
    found = [value for one, value in rows(made) if one == label]
    assert len(found) == 1, f"the answer has {len(found)} rows labelled {label!r}: {rows(made)}"
    return found[0]


def is_asked(shown: str | None, question: str) -> bool:
    if not shown:
        return False
    shown = shown.strip()
    return text.asked_holds(shown, question) or (shown.startswith("asked") and text.asked_holds(shown[5:].strip(), question))


def split(made: Any, question: str | None) -> tuple[str | None, list[str]]:
    """An answer's asked line, when it has one, and its other lines in order. The asked line is
    the answer's label or its first line (the words layer prints the label first)."""
    lines = [line.text for line in made.lines]
    if question is not None and is_asked(made.label, question):
        return made.label, lines
    if question is not None and lines and is_asked(lines[0], question):
        return lines[0], lines[1:]
    return None, ([made.label] if made.label else []) + lines


def numbers_in(line: str) -> list[str]:
    return re.findall(r"(?<![A-Za-z0-9_.-])[0-9][0-9,]*(?:\.[0-9]+)?(?![A-Za-z0-9_-])", line)


# ---------------------------------------------------------------- EX.11

def test_ex_11_the_plan_line_is_section_4_1s() -> None:
    """EX.11: the plan's first line: the plan line, with Prove's count for a side, the estimate
    and the cap."""
    made = plan_answer()
    assert made.word == "plan"
    assert made.lines[0].text == "an experiment on cs-agents, 2 × 96 conversations, ~$1.92, cap $2.50"


def test_ex_11_the_rows_are_section_4_1s_in_its_order() -> None:
    """EX.11: asked, compares, scenarios, can see, calls, where, ran."""
    plan = documents.plain(documents.plan())
    made = words().plan(plan)
    assert [label for label, _ in rows(made)] == ["asked", "compares", "scenarios", "can see", "calls", "where", "ran"]
    assert text.asked_holds(row(made, "asked"), documents.QUESTION)
    assert row(made, "compares") == "your working tree against the model gpt-4.1-mini, side by side"
    assert row(made, "scenarios") == "4 that reach prompts/refunds.md, or whose reach is not known"
    assert row(made, "can see") == "a change of 10 points, as you asked"
    assert row(made, "calls") == "the system's model, gpt-4.1-mini, the simulated customer's model"
    assert row(made, "where") == "this machine"
    ran = row(made, "ran")
    first, second = plan["ran"].split(" · ")
    assert first in ran and second in ran and ran.index(first) < ran.rindex(second)
    assert "--pair-with" in ran


@pytest.mark.parametrize("a, b", PAIRS, ids=PAIR_IDS)
def test_ex_11_the_compares_row_names_side_a_first_in_f5s_arm_words(a: dict, b: dict) -> None:
    """EX.11: arm labels are the words layer's arm words, side `a` first."""
    made = plan_answer(a=a, b=b)
    assert row(made, "compares") == f"{text.label(a)} against {text.label(b)}, side by side"


@pytest.mark.parametrize("max_mde, points", [("0.10", "10"), ("0.05", "5"), ("0.2", "20"), ("1", "100")])
def test_ex_11_the_can_see_row_is_the_persons_own_size(max_mde: str, points: str) -> None:
    """EX.11: `can see` prints the plan's `max_mde` in points, as the person asked."""
    assert row(plan_answer(max_mde=max_mde), "can see") == f"a change of {points} points, as you asked"


def test_ex_11_the_scenarios_row_counts_the_plans_scenarios() -> None:
    """EX.11: the `scenarios` row holds the count of the plan's scenarios; with a part, the
    row's fixed words. (The row's words for named scenarios and for every scenario are not
    held.)"""
    assert row(plan_answer(scenarios=("refund-simple", "order-status"), from_node="agent/tools.py"), "scenarios") == \
        "2 that reach agent/tools.py, or whose reach is not known"
    assert row(plan_answer(scenarios=("refund-simple",), from_node="agent/tools.py"), "scenarios") == \
        "1 that reaches agent/tools.py, or whose reach is not known"
    named = row(plan_answer(scenarios=("refund-simple", "order-status", "address-change"), from_node=None), "scenarios")
    assert numbers_in(named)[:1] == ["3"], named


def test_ex_11_the_calls_row_names_no_model_when_no_side_swaps_one() -> None:
    """EX.11: with no model arm, the `calls` row names the system's model and the simulated
    customer's model, and no model of a side."""
    made = plan_answer(a=documents.arm("working_tree"), b=documents.arm("ref", "main"))
    assert row(made, "calls") == "the system's model, the simulated customer's model"


@pytest.mark.parametrize("length", [1, 60, 199, 200])
def test_ex_11_the_asked_row_holds_a_question_whole_up_to_200_characters(length: int) -> None:
    """EX.11: the `asked` row prints the question as a quoted label."""
    question = ("would it be worse? " * 20)[:length]
    assert row(plan_answer(question=question), "asked") == f'"{question}"'


@pytest.mark.parametrize("length", [201, 260, 500])
def test_ex_11_the_asked_row_is_cut_at_200_characters(length: int) -> None:
    """EX.11: cut at 200 characters, with an ellipsis."""
    question = "".join(f"word{n} " for n in range(120))[:length]
    shown = row(plan_answer(question=question), "asked")
    assert text.asked_holds(shown, question), shown
    assert question not in shown and len(shown) <= 203


def test_ex_11_with_no_question_there_is_no_asked_row() -> None:
    """EX.11: the `asked` row appears exactly when there is a question."""
    made = plan_answer(question=None)
    assert [label for label, _ in rows(made)] == ["compares", "scenarios", "can see", "calls", "where", "ran"]
    assert "asked" not in " ".join(line.text for line in made.lines)


def test_ex_11_no_number_in_the_question_is_read() -> None:
    """EX.11: the question is never part of a lab sentence, and no number in it is read:
    every line and row but `asked` is what it is with no question."""
    plain, asked = plan_answer(question=None), plan_answer(question=NUMBERED)
    assert [line.text for line in asked.lines] == [line.text for line in plain.lines]
    assert [r for r in rows(asked) if r[0] != "asked"] == rows(plain)
    for line in asked.lines:
        assert "55" not in line.text and NUMBERED not in line.text


SEVEN = ("order-status", "address-change", "sc-slow", "sc-flaky", "sc-flaky-2", "sc-costly", "refund-simple")


def seen(*names: str, conversations: int, days: tuple[str, str] = ("2026-11-04", "2026-11-13")) -> dict[str, Any]:
    return {"scenarios": list(names), "conversations": conversations, "first_day": days[0], "last_day": days[1]}


@pytest.mark.parametrize(("names", "conversations", "days", "expected"), [
    (SEVEN[:2], 64, ("2026-11-04", "2026-11-13"),
     "2 scenarios are left out, as asked. They were not seen to reach agent/tools.py, in 64 conversations recorded 2026-11-04 to 2026-11-13. "
     "Those runs may be of older code."),
    (SEVEN[:1], 32, ("2026-11-13", "2026-11-13"),
     "1 scenario is left out, as asked. It was not seen to reach agent/tools.py, in 32 conversations recorded 2026-11-13. "
     "Those runs may be of older code."),
])
def test_ex_11_an_experiment_on_a_part_says_what_it_left_out_of_how_many_and_when(names: tuple[str, ...], conversations: int,
                                                                                 days: tuple[str, str], expected: str) -> None:
    """EX.11: the row after `scenarios`; with every scenario covered there is none."""
    made = plan_answer(from_node="agent/tools.py", leaves_out=tuple((one, "not_seen") for one in names),
                       not_seen=seen(*names, conversations=conversations, days=days))
    assert row(made, "leaves out") == expected
    labels = [label for label, _ in rows(made)]
    assert labels[labels.index("scenarios") + 1] == "leaves out"
    assert "leaves out" not in [label for label, _ in rows(plan_answer(from_node="agent/tools.py"))]


def test_ex_11_a_part_no_scenario_was_seen_to_reach_is_said_with_the_days() -> None:
    """EX.11: the plan is not ready, and its line holds how many conversations and when."""
    every = (*SEVEN, "refund-partial")
    not_ready = {"reason": "no_scenario_reaches", "sentence": text.SENTENCES["no_scenario_reaches"], "next": None, "names": None}
    made = plan_answer(ready=False, not_ready=not_ready, scenarios=(), from_node="policy-store",
                       leaves_out=tuple((one, "not_seen") for one in every), not_seen=seen(*every, conversations=256))
    assert [line.text for line in made.lines].count(text.SENTENCES["no_scenario_reaches"]) == 1, [line.text for line in made.lines]


@pytest.mark.parametrize("reason", ["no_detectable_change", "size_not_worked_out", "unknown_scenario"])
def test_ex_11_a_plan_that_is_not_ready_says_the_reasons_sentence(reason: str) -> None:
    """EX.11: a plan that is not ready is shown with its reason's sentence."""
    not_ready = {"reason": reason, "sentence": text.SENTENCES[reason], "next": None, "names": ["zz-no-such-scenario"]}
    made = plan_answer(ready=False, not_ready=not_ready, max_mde=None if reason == "no_detectable_change" else "0.10")
    said = [line.text for line in made.lines]
    assert text.SENTENCES[reason] in said, said
    assert all("zz-no-such-scenario" not in line for line in said), "a name from the repo is in a lab sentence"


# ---------------------------------------------------------------- EX.21

def p_of(record: dict) -> dict:
    return record["prove"]["by_event"]["resolved"]


@pytest.mark.parametrize("verdict", ["worse", "safer", "trade", "higher", "lower", "mixed"])
@pytest.mark.parametrize("a, b", [PAIRS[1], PAIRS[4], PAIRS[9]], ids=[PAIR_IDS[1], PAIR_IDS[4], PAIR_IDS[9]])
def test_ex_21_the_lead_is_f5s_with_the_two_arms_labels(verdict: str, a: dict, b: dict) -> None:
    """EX.21: the lead is the words layer's verdict line with `with {side b} than with
    {side a}`, and Prove's verdict word leads."""
    record = documents.plain(documents.record(verdict, a=a, b=b))
    made = words().experiment(record)
    assert made.word == verdict
    _, lines = split(made, documents.QUESTION)
    assert lines[0] == text.lead(verdict, p_of(record), a, b)
    assert made.lines[[line.text for line in made.lines].index(lines[0])].tool == "Prove"


def test_ex_21_the_answer_is_section_7s_line_for_line() -> None:
    """EX.21: the answer: the lead, each scenario that moved with side `a`'s count first, and the
    others, then `more` and `ran`. The limit is in `/stats`, where something moved."""
    record = documents.plain(documents.record("worse"))
    made = words().experiment(record)
    asked, lines = split(made, documents.QUESTION)
    assert asked is not None
    assert lines == [
        "1 of 4 scenarios got worse with the model gpt-4.1-mini than with your working tree: refund-partial",
        "refund-partial: resolved fell from 44 of 48 to 31 of 48. How sure: very sure.",
        "The other 3 showed no significant change. A run this size can miss a small one.",
    ]
    assert made.more == "/stats" and made.ran == record["ran"]
    assert text.limit_line("0.0951") in [line.text for line in words().experiment_stats(record).lines]


@pytest.mark.parametrize("verdict", ["worse", "safer", "trade", "higher", "lower", "mixed"])
def test_ex_21_each_scenario_that_moved_has_its_line_with_side_a_first(verdict: str) -> None:
    """EX.21: the moved lines are the words layer's, from side `a`'s count to side `b`'s, in
    Prove's order."""
    record = documents.plain(documents.record(verdict))
    p = p_of(record)
    _, lines = split(words().experiment(record), documents.QUESTION)
    moved = [text.moved_line(cell) for cell in p["cells"] if cell["verdict"] != "unchanged"]
    assert lines[1:1 + len(moved)] == moved
    assert lines[-1] == text.others_line(p["n_unchanged"])
    assert text.limit_line("0.0951") not in lines


@pytest.mark.parametrize("limit, points", [("0.0951", "9.6"), ("0.1684", "16.9"), ("0.1", "10.0"), ("0.12301", "12.4")])
def test_ex_21_the_limit_is_proves_figure_rounded_up(limit: str, points: str) -> None:
    """EX.21: the limit is Prove's `max_mde_unchanged` as points, rounded up: in the answer where
    nothing moved, and in `/stats` after it where something did."""
    limit_line = f"This experiment catches a change of {points} points or more at least 4 times in 5, and can miss a smaller one."
    for verdict in ("no significant change", "worse"):
        _, lines = split(answer(verdict, limit=limit), documents.QUESTION)
        behind = [line.text for line in words().experiment_stats(documents.plain(documents.record(verdict, limit=limit))).lines]
        assert (lines.count(limit_line), behind.count(limit_line)) == ((0, 1) if verdict == "worse" else (1, 0)), (lines, behind)


@pytest.mark.parametrize("verdict", text.EIGHT)
@pytest.mark.parametrize("a, b", [PAIRS[1], PAIRS[5]], ids=[PAIR_IDS[1], PAIR_IDS[5]])
def test_ex_21_every_number_is_in_proves_document(verdict: str, a: dict, b: dict) -> None:
    """EX.21: every number in the answer is in Prove's document: a count of Prove's, the number
    of its cells, or its limit rounded up. Both arms' labels are in it, and Prove's word leads."""
    record = documents.plain(documents.record(verdict, a=a, b=b, question=NUMBERED))
    p = p_of(record)
    made = words().experiment(record)
    assert made.word == verdict
    _, lines = split(made, NUMBERED)
    allowed = {str(len(p["cells"])), text.points_up("0.0951")}
    for key in ("n_safer", "n_worse", "n_unchanged", "n_higher", "n_lower"):
        if p.get(key) is not None:
            allowed.add(str(p[key]))
    for cell in p["cells"]:
        allowed |= {str(cell[k]) for k in ("events_a", "n_a", "events_b", "n_b")}
    said = " ".join(lines)
    for label in (text.label(a), text.label(b)):
        assert label in said, f"{label!r} is not in the answer"
        said = said.replace(label, " ")
    for scenario in documents.SCENARIOS:
        said = said.replace(scenario, " ")
    # "At least 4 times in 5" is the design's own power, in words: no figure of this document.
    said = said.replace("at least 4 times in 5", " ")
    for number in numbers_in(said):
        assert number in allowed, f"{number} is not one of Prove's: {lines}"
    assert (text.limit_line("0.0951") in lines) is (verdict in text.WITH_THE_LIMIT)


@pytest.mark.parametrize("verdict", ["no significant change", "too small to tell"])
def test_ex_21_the_two_words_with_no_written_lead_are_held_by_shape(verdict: str) -> None:
    """EX.21: for the two words with no change, Prove's word leads and the lead names both sides
    with `between`, side `a` first; no scenario has a moved line; the limit is stated after it.
    The lines are held word for word."""
    record = documents.plain(documents.record(verdict))
    made = words().experiment(record)
    _, lines = split(made, documents.QUESTION)
    assert made.word == verdict
    assert not any(": resolved " in line for line in lines)
    a, b = record["arms"]["a"], record["arms"]["b"]
    lead, limit = text.lead(verdict, p_of(record), a, b), text.limit_line("0.0951")
    assert lead is not None and " between your working tree and the model gpt-4.1-mini" in lead
    assert lines == [lead, limit], lines


def test_ex_21_a_record_the_cap_stopped_has_no_verdict_word() -> None:
    """EX.21: stopped by the cap, there is no verdict word anywhere in the answer."""
    made = answer(stopped="cap", question=None)
    assert made.word not in text.EIGHT
    said = " ".join([made.label or "", *[line.text for line in made.lines]])
    for word in text.EIGHT:
        assert not re.search(rf"(?<![a-z]){word}(?![a-z])", said), f"{word!r} is in the answer of a run the cap stopped"


def test_ex_21_a_document_f5_does_not_read_gives_no_verdict_word() -> None:
    """EX.21 with F5.1: Prove's document under a schema the words layer does not read gives no
    verdict word."""
    made = answer(prove=documents.diff("worse", schema="poisson-prove.diff/9"), question=None)
    assert made.word not in text.EIGHT
    assert not any(": resolved " in line.text or "got worse" in line.text for line in made.lines)


#: The one sentence for a tool's document newer than the lab reads: what the tool printed, what
#: this lab reads, that a newer lab may read it, and the one command that pins the tool back.
TOO_NEW = (r'poisson-prove \S+ printed poisson-prove\.diff/2, and this poisson-labs reads poisson-prove\.diff/1; '
           r'a newer poisson-labs may read it\. run: pip install "poisson-prove==\d+(?:\.\d+)+"')


def test_ex_17_a_newer_document_is_said_with_the_pin_back() -> None:
    """EX.17: a diff document newer than the lab reads has the one sentence that names both ids
    and the command pinning Prove back, and not the line that says to upgrade the lab."""
    record = documents.plain(documents.record("worse", prove=documents.diff("worse", schema="poisson-prove.diff/2"), question=None))
    record.update(verdict=None, sentence=None, not_read={"reason": "tool_too_new", "found": "poisson-prove.diff/2"})
    made = words().experiment(record, names=True)
    assert made.word not in text.EIGHT
    said = [line.text for line in made.lines]
    assert any(re.fullmatch(TOO_NEW, line) for line in said), said
    assert not any("Upgrade poisson-labs" in line for line in said), said


def test_ex_21_the_reference_form_holds_no_name_and_the_same_figures() -> None:
    """EX.21: with `names=False` no scenario's name, no model's name and no word
    of the question is in a line, and the verdict word, the counts and the limit are the same
    characters. The limit is held where nothing moved."""
    named, referred = answer("worse"), answer("worse", names=False)
    assert referred.word == named.word == "worse"
    said = " ".join([referred.label or "", *[line.text for line in referred.lines]])
    for name in (*documents.SCENARIOS, "gpt-4.1-mini", documents.QUESTION, "refunds by 10 points"):
        assert name not in said, f"{name!r} is in the reference form"
    assert "44 of 48 to 31 of 48" in said and "How sure: very sure." in said
    still = [[line.text for line in answer("no significant change", names=names).lines] for names in (True, False)]
    assert all(text.limit_line("0.0951") in lines for lines in still)


# ---------------------------------------------------------------- EX.22

@pytest.mark.parametrize("verdict", text.EIGHT)
def test_ex_22_the_asked_line_is_first_when_there_is_a_question(verdict: str) -> None:
    """EX.22: the `asked` line is first when there is a question."""
    made = answer(verdict)
    asked, lines = split(made, documents.QUESTION)
    assert asked is not None, f"the first line is not the question: {made.label!r}, {[line.text for line in made.lines][:1]}"
    assert lines, "the answer holds nothing but the question"


@pytest.mark.parametrize("verdict", text.EIGHT)
def test_ex_22_with_no_question_there_is_no_asked_line(verdict: str) -> None:
    """EX.22: and exactly then: with no question, no line is an asked line."""
    made = answer(verdict, question=None)
    every = [made.label or "", *[line.text for line in made.lines], *[" ".join(r) for r in rows(made)]]
    assert not any(one.strip().startswith("asked") for one in every), every
    with_question = split(answer(verdict), documents.QUESTION)[1]
    assert split(made, None)[1] == with_question, "a question changed the answer's own lines"


@pytest.mark.parametrize("question", [documents.QUESTION, NUMBERED, JUDGING, "worse", "x" * 500])
def test_ex_22_the_questions_text_is_in_no_other_line(question: str) -> None:
    """EX.22 (a planted mistake): the question's text appears in no other line, and nothing in it
    is read: the other lines are what they are with no question."""
    made = answer("worse", question=question)
    asked, lines = split(made, question)
    assert asked is not None
    plain = split(answer("worse", question=None), None)[1]
    assert lines == plain, "the question changed a line that is not its own"
    assert [r for r in rows(made)] == rows(answer("worse", question=None))
    for place in (made.next, made.open, made.more, made.ran):
        assert place is None or question not in place


def test_ex_22_a_long_question_is_cut_in_the_asked_line_too() -> None:
    """EX.22 with EX.11: the asked label is cut at 200 characters, in the answer as on the plan."""
    question = "".join(f"word{n} " for n in range(120))[:480]
    made = answer("worse", question=question)
    asked, _ = split(made, question)
    assert asked is not None and question not in asked and question[:150] in asked


# ---------------------------------------------------------------- EX.23

def lab_lines(made: Any, question: str | None) -> list[str]:
    """Every line of the lab's own in an answer: not the question, which is the person's, and
    not `ran`, which is a command."""
    _, lines = split(made, question)
    return lines + [f"{label} {value}" for label, value in rows(made) if label not in ("asked", "ran")]


@pytest.mark.parametrize("verdict", text.EIGHT)
@pytest.mark.parametrize("a, b", PAIRS, ids=PAIR_IDS)
def test_ex_23_no_line_of_the_answer_holds_a_banned_word(verdict: str, a: dict, b: dict) -> None:
    """EX.23: no line of this module, on any fixture, holds a word the words layer bans, nor `use`,
    `switch`, `choose` or `prefer` about a side: the lab never says which side to take."""
    for question in (None, JUDGING):
        made = words().experiment(documents.plain(documents.record(verdict, a=a, b=b, question=question)))
        for line in lab_lines(made, question):
            assert text.banned_in(line) == [], line


@pytest.mark.parametrize("a, b", PAIRS, ids=PAIR_IDS)
def test_ex_23_no_line_of_the_plan_holds_a_banned_word(a: dict, b: dict) -> None:
    """EX.23: nor any line of the plan."""
    for question in (None, JUDGING):
        made = plan_answer(a=a, b=b, question=question)
        for line in [one.text for one in made.lines] + [f"{label} {value}" for label, value in rows(made) if label not in ("asked", "ran")]:
            assert text.banned_in(line) == [], line


def test_ex_23_nor_the_answers_with_no_verdict_and_the_reasons_sentences() -> None:
    """EX.23: nor the answer of a run the cap stopped or of a document that is not read, nor
    the six reason sentences."""
    for made in (answer(stopped="cap"), answer(prove=documents.diff("worse", schema="poisson-prove.diff/9"))):
        for line in lab_lines(made, documents.QUESTION):
            assert text.banned_in(line) == [], line
    for sentence in text.SENTENCES.values():
        assert text.banned_in(sentence) == [], sentence
