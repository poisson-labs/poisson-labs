"""The words: FP.18, FP.34 to FP.40.

In process, with no server and no tool: the lab's words module is given records built by hand
around the fixture documents (`f15_documents.py`), and what it words is held to the expected
text. The expected text is worked out here, from templates of its own, and shares no code with
the lab.
"""

from __future__ import annotations

import importlib
import json
import re
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from typing import Any

import pytest

import f15_documents as docs
from f15_documents import CANNOT_SAY, OLD_SHA, OTHER_SHA, SCENARIO_NAMES

pytestmark = pytest.mark.unit

SELECTING = "cs-agents-compare-3"
BASE = "cs-agents-base-7"
FIX = "cs-agents-fix-2"
#: The words layer's banned words, and the four more FP.39 names.
BANNED = ("episode", "episodes", "node", "nodes", "the graph", "passed", "failed", "ship", "block", "safe", "unsafe", "pass",
          "should", "must", "recommend", "revert", "roll back", "merge", "deploy", "chance", "random", "luck", "noise", "fluke",
          "fixed", "regression", "better", "verified")
RESOLVED_ON_NEW = [{"scenario": "irregular_ops", "seed": 3, "side": "new", "outcome": "resolved"},
                   {"scenario": "irregular_ops", "seed": 3, "side": "old", "outcome": "escalated"}]


def words() -> Any:
    return importlib.import_module("poisson_labs.words")


def diff(name: str) -> dict:
    from poisson_contract_tests import fixture

    return json.loads((fixture.SOURCE / "prove" / "comparisons" / name / "diff.json").read_text(encoding="utf-8"))


def comparison(name: str = "cs-agents-compare-3", **over: Any) -> dict:
    return docs.comparison_record(diff(name), **over)


def texts(answer: Any, tool: str | None = "any") -> list[str]:
    return [line.text for line in answer.lines if tool == "any" or line.tool == tool]


def flat(parts: list[str]) -> str:
    """Lines as one text. The lead and the counts line are printed as one line, joined by a
    colon; whether they are one line or two of the answer is not held."""
    return re.sub(r"\s+", " ", " ".join(parts)).replace(": did not resolve", " did not resolve").strip()


def row(answer: Any, label: str) -> str | None:
    found = [r for r in answer.rows if r.label == label]
    assert len(found) <= 1, f"more than one row {label!r}"
    return " ".join(found[0].values) if found else None


# ---- the expected templates, worked out by the tests' own hand

def n_count(value: Any) -> str:
    return f"{int(value):,}"


def up(fraction: Any) -> str:
    """A limit: ×100, one decimal, rounded up, worked out in decimal."""
    return str((Decimal(str(fraction)) * 100).quantize(Decimal("0.1"), rounding=ROUND_CEILING))


def asked(max_mde: str) -> str:
    """The size the person asked for, in points, as they gave it: `0.10` is 10, `0.125` is 12.5."""
    return format((Decimal(max_mde) * 100).normalize(), "f")


def gap(seconds: float) -> str:
    """Trace's own form (`poisson_trace/report.py`, `_gap`): whole minutes rounded down."""
    if seconds < 60.0:
        return f"{int(seconds)} s"
    hours, minutes = divmod(int(seconds // 60), 60)
    return f"{hours:,} h {minutes} min" if hours else f"{minutes} min"


def lead(fix: dict) -> str:
    on = f"on the {len(fix['scenarios'])} scenarios that did not resolve in {SELECTING}"
    if fix["verdict"] == "different":
        return {"failed less in new": "resolved more often ", "failed more in new": "resolved less often "}[fix["direction"]] + on
    return on


def counts_line(fix: dict) -> str:
    rows = fix["trace"]["rows"]
    return (f"did not resolve {n_count(rows['old']['failed'])} of {n_count(rows['old']['runs'])} on the old code and "
            f"{n_count(rows['new']['failed'])} of {n_count(rows['new']['runs'])} on your change, re-run side by side "
            f"{gap(fix['trace']['gap_seconds'])} apart.")


def limit_line(fix: dict) -> str:
    drop = fix["trace"]["limits"]["drop"]
    if drop is None:
        return "This check has no limit to give on these counts."
    return f"This check catches a drop of {up(drop)} points or more at least 4 times in 5, and can miss a smaller one."


def guidance_line(fix: dict) -> str:
    repeats = fix["trace"]["guidance"]["repeats"]
    if repeats is None:
        return f"Trace found no number of conversations that reaches {asked(fix['max_mde'])} points."
    return (f"Trace says {n_count(repeats)} conversations per scenario on each side would let it see a drop of "
            f"{asked(fix['max_mde'])} points.")


def first_part(fix: dict) -> list[str]:
    """Trace's part. Beside a difference its limit is under `/stats`."""
    parts = [lead(fix), counts_line(fix)]
    if fix["verdict"] != "different":
        parts.append(limit_line(fix))
    if fix["verdict"] == "too small to tell":
        parts.append(guidance_line(fix))
    return parts


ANSWERS = [name for name, doc in docs.TRACE.items() if doc["schema"] == "poisson-trace.fix-check/2"
           and doc["verdict"] in ("different", "no significant difference", "too small to tell") and name != "left_out.json"]


# ---------------------------------------------------------------- FP.18: the plan's lines

def test_fp_18_the_plan_line_and_its_rows() -> None:
    answer = words().plan(docs.plan_record())
    assert answer.word == "plan"
    assert texts(answer) == ["a fix check of cs-agents on this machine, 96 + 192 conversations, ~$2.31, cap $3.00"]
    assert row(answer, "old code") == "a1b2c3d, the commit cs-agents-compare-3 ran on (exported, read only)"
    assert row(answer, "re-runs") == ("2 scenarios that did not resolve in cs-agents-compare-3, on the old code and on your change, "
                                     "on the baseline's seeds")
    assert row(answer, "and") == "every scenario on your change, against cs-agents-base-7"
    assert row(answer, "can see") == "a drop of 10 points on those 2 scenarios, as you asked"
    assert row(answer, "records") == "the conversations on those 2 scenarios, kept on this machine"
    assert row(answer, "calls") == "the system's model, the simulated customer's model"
    assert row(answer, "where") == "this machine"
    assert row(answer, "note") is None
    assert [r.label for r in answer.rows] == ["old code", "re-runs", "and", "can see", "records", "calls", "where"]
    assert answer.ran is not None and answer.ran.count("poisson-prove sweep") == 2, "ran is not both sweep commands"


@pytest.mark.parametrize("old,new,estimate,cap_line", [((1200, 9.6), (4800, 38.4), "48.00", "1,200 + 4,800 conversations, ~$48.00"),
                                                       ((6, 0.24), (24, 0.96), "1.2", "6 + 24 conversations, ~$1.20")])
def test_fp_18_the_plan_lines_figures(old: tuple, new: tuple, estimate: str, cap_line: str) -> None:
    answer = words().plan(docs.plan_record(old=old, new=new, estimate=estimate))
    assert texts(answer)[0] == f"a fix check of cs-agents on this machine, {cap_line}, cap $3.00"


def test_fp_18_an_estimate_that_is_not_known_is_never_zero() -> None:
    answer = words().plan(docs.plan_record(estimate=None, old=(96, None)))
    line = texts(answer)[0]
    assert "$0" not in line.replace("$3.00", "") and "~" not in line, line
    assert "96 + 192 conversations" in line and "cap $3.00" in line and "not priced" in line


@pytest.mark.parametrize("baseline_sha,note", [(OLD_SHA, False), (OTHER_SHA, True)])
def test_fp_18_the_note_row_exactly_when_the_baselines_commit_differs(baseline_sha: str, note: bool) -> None:
    answer = words().plan(docs.plan_record(baseline_sha=baseline_sha))
    said = row(answer, "note")
    if note:
        assert said == "cs-agents-base-7 ran on 9f8e7d6, not a1b2c3d: what changed between them is counted in the second answer too"
        assert [r.label for r in answer.rows].index("note") == [r.label for r in answer.rows].index("can see") + 1
    else:
        assert said is None, "the note row is printed though the baseline ran on the old commit"


@pytest.mark.parametrize("reason", ["cannot_record", "no_recorder"])
def test_fp_18_the_records_rows_nothing_form(reason: str) -> None:
    answer = words().plan(docs.plan_record(records=False, records_reason=reason))
    said = row(answer, "records")
    assert said is not None and said.startswith("nothing: ") and len(said) > len("nothing: ") + 10, said
    assert "kept on this machine" not in said and reason not in said, "the reason word is printed, not its sentence"
    assert row(words().plan(docs.plan_record()), "records").startswith("the conversations on those")


def test_fp_18_the_re_runs_row_when_the_seeds_are_not_those_conversations() -> None:
    same = row(words().plan(docs.plan_record(same_seeds=True)), "re-runs")
    other = row(words().plan(docs.plan_record(same_seeds=False)), "re-runs")
    assert same.endswith("on the baseline's seeds")
    assert other.endswith("on the baseline's seeds, not the seeds those conversations ran on")


@pytest.mark.parametrize("max_mde,points", [("0.10", "10"), ("0.125", "12.5"), ("0.05", "5"), ("1", "100"), ("0.2", "20")])
def test_fp_18_can_see_prints_the_size_the_person_gave(max_mde: str, points: str) -> None:
    answer = words().plan(docs.plan_record(max_mde=max_mde, scenarios=3))
    assert row(answer, "can see") == f"a drop of {points} points on those 3 scenarios, as you asked"
    said = " ".join(texts(answer) + [" ".join(r.values) for r in answer.rows])
    assert "43.8" not in said and "28.2" not in said, "Prove's design limit is beside it outside /stats"


@pytest.mark.parametrize("reason,sentence,next", [
    ("no_detectable_change", "A fix check needs the size of change it has to be able to see. Give it in points with --detect.",
     "/plan fix --from cs-agents-compare-3 --detect "),
    ("setup_changed", "Your change edits poisson.toml or a scenario file, so the two sides would not simulate the same scenarios.", None),
    ("no_baseline", "There is no baseline yet. A fix check also measures your change against it.", "/plan baseline"),
])
def test_fp_18_a_plan_that_is_not_ready(reason: str, sentence: str, next: str | None) -> None:
    plan = docs.plan_record(not_ready={"reason": reason, "sentence": sentence, "next": next, "names": None},
                            max_mde=None if reason == "no_detectable_change" else "0.10")
    answer = words().plan(plan)
    said = " ".join(texts(answer))
    assert sentence in said, "the reason's sentence is not printed"
    assert answer.next == next
    assert row(answer, "can see") is None and "conversations" not in said


# ---------------------------------------------------------------- FP.34: the lead

@pytest.mark.parametrize("document,word,lead_text", [
    ("different_less.json", "different", "resolved more often on the 2 scenarios that did not resolve in cs-agents-compare-3"),
    ("different_more.json", "different", "resolved less often on the 2 scenarios that did not resolve in cs-agents-compare-3"),
    ("no_difference.json", "no significant difference", "on the 2 scenarios that did not resolve in cs-agents-compare-3"),
    ("no_difference_more.json", "no significant difference", "on the 2 scenarios that did not resolve in cs-agents-compare-3"),
    ("no_difference_no_direction.json", "no significant difference", "on the 2 scenarios that did not resolve in cs-agents-compare-3"),
    ("too_small.json", "too small to tell", "on the 2 scenarios that did not resolve in cs-agents-compare-3"),
    ("too_small_more.json", "too small to tell", "on the 2 scenarios that did not resolve in cs-agents-compare-3"),
    ("too_small_no_direction.json", "too small to tell", "on the 2 scenarios that did not resolve in cs-agents-compare-3"),
])
def test_fp_34_the_lead_row_by_row(document: str, word: str, lead_text: str) -> None:
    fix = docs.fix_record(document)
    answer = words().fix_check(fix, comparison())
    assert answer.word == word, "the word is not Trace's"
    first = texts(answer, "Trace")
    assert first and first[0].startswith(lead_text), first[:1]
    after = first[0][len(lead_text):]
    assert after == "" or after.startswith(":"), f"the lead goes on: {after!r}"
    assert lead(fix) == lead_text
    if word != "different":
        assert "more often" not in " ".join(first) and "less often" not in " ".join(first), "a direction is said where Trace found none to say"


@pytest.mark.parametrize("document", ANSWERS)
def test_fp_34_the_first_part_is_the_lead_then_the_counts_then_the_limit(document: str) -> None:
    fix = docs.fix_record(document)
    answer = words().fix_check(fix, comparison())
    assert flat(texts(answer, "Trace")) == flat(first_part(fix))
    assert all(line.tool in ("Trace", "Prove") for line in answer.lines), "a line is marked with neither tool"
    kinds = [line.tool for line in answer.lines]
    assert kinds == sorted(kinds, key=("Trace", "Prove").index), "Trace's part is not first"


@pytest.mark.parametrize("scenarios", [2, 3, 4])
def test_fp_34_the_lead_counts_the_plans_scenarios(scenarios: int) -> None:
    fix = docs.fix_record(scenarios=scenarios)
    first = texts(words().fix_check(fix, comparison()), "Trace")
    assert first[0].startswith(f"resolved more often on the {scenarios} scenarios that did not resolve in cs-agents-compare-3")


def test_fp_34_a_document_that_was_not_read_has_no_lead() -> None:
    for document, reason in (("other_schema.json", "schema"), ("other_schema.json", "tool_too_new"), ("verdict_word.json", "verdict_word")):
        fix = docs.fix_record(document, not_read={"reason": reason, "found": "poisson-trace.fix-check/3" if reason == "tool_too_new" else "x"})
        answer = words().fix_check(fix, comparison())
        assert answer.word is None
        said = " ".join(texts(answer, "Trace"))
        for word in ("different", "no significant difference", "too small to tell", "more often", "less often", "fixed"):
            assert word not in said


#: The one sentence for a tool's document newer than the lab reads: what the tool printed, what
#: this lab reads, that a newer lab may read it, and the one command that pins the tool back.
TOO_NEW = (r'poisson-trace \S+ printed poisson-trace\.fix-check/3, and this poisson-labs reads poisson-trace\.fix-check/2; '
           r'a newer poisson-labs may read it\. run: pip install "poisson-trace==\d+(?:\.\d+)+"')


def test_fp_31_a_newer_document_is_said_with_the_pin_back() -> None:
    """A fix-check document newer than the lab reads has the one sentence that names both ids
    and the command pinning Trace back, and not the line that says to upgrade the lab."""
    fix = docs.fix_record("other_schema.json", not_read={"reason": "tool_too_new", "found": "poisson-trace.fix-check/3"})
    answer = words().fix_check(fix, comparison())
    assert answer.word is None
    said = texts(answer)
    assert any(re.fullmatch(TOO_NEW, line) for line in said), said
    assert not any("Upgrade poisson-labs" in line for line in said), said


def test_fp_31_an_id_of_another_family_is_not_said_to_be_too_new() -> None:
    fix = docs.fix_record("other_schema.json", not_read={"reason": "schema", "found": "acme.fix-report/1"})
    said = " ".join(texts(words().fix_check(fix, comparison())))
    assert "a newer poisson-labs may read it" not in said and "pip install" not in said, said


# ---------------------------------------------------------------- FP.35: the counts line

@pytest.mark.parametrize("document,line", [
    ("different_less.json", "did not resolve 19 of 48 on the old code and 4 of 48 on your change, re-run side by side 14 min apart."),
    ("different_more.json", "did not resolve 6 of 48 on the old code and 21 of 48 on your change, re-run side by side 14 min apart."),
    ("too_small.json", "did not resolve 5 of 6 on the old code and 3 of 6 on your change, re-run side by side 1 h 36 min apart."),
    ("thousands.json", "did not resolve 1,904 of 4,800 on the old code and 1,250 of 4,800 on your change, re-run side by side 40 h 50 min apart."),
    ("one_each.json", "did not resolve 1 of 2 on the old code and 0 of 2 on your change, re-run side by side 59 s apart."),
    ("no_limit.json", "did not resolve 0 of 48 on the old code and 0 of 48 on your change, re-run side by side 14 min apart."),
])
def test_fp_35_the_counts_line(document: str, line: str) -> None:
    fix = docs.fix_record(document)
    assert counts_line(fix) == line
    said = flat(texts(words().fix_check(fix, comparison()), "Trace"))
    assert line in said, said


@pytest.mark.parametrize("document", ANSWERS)
def test_fp_35_no_share_is_worked_out_by_the_lab(document: str) -> None:
    """Every number of the first part is one the expected lines print: Trace's four counts, the
    gap, the limit, the guidance and the size asked. A percentage or a share is none of them."""
    fix = docs.fix_record(document)
    said = flat(texts(words().fix_check(fix, comparison()), "Trace"))
    assert "%" not in said and "percent" not in said
    allowed = set(re.findall(r"\d[\d,]*(?:\.\d+)?", flat(first_part(fix))))
    for number in re.findall(r"\d[\d,]*(?:\.\d+)?", said):
        assert number in allowed, f"{number} is in the first part and is none of Trace's figures as F5 prints them"


def test_fp_35_the_counts_are_read_from_rows_and_from_no_other_key() -> None:
    doc = docs.trace("different_less.json")
    doc["changes"]["rows"][0].update(failed_a=41, runs_a=43, failed_b=37, runs_b=47)
    doc["runs"]["old"]["tally"]["rows"] = 53
    doc["control"] = {"old_did_not_fail_share": 0.59, "new_did_not_fail_share": 0.61}
    said = flat(texts(words().fix_check(docs.fix_record(doc), comparison()), "Trace"))
    assert "did not resolve 19 of 48 on the old code and 4 of 48 on your change" in said
    for other in ("41", "43", "37", "47", "53", "59", "61"):
        assert other not in said


def test_fp_35_not_the_same_seeds_says_the_baselines_seeds() -> None:
    same = flat(texts(words().fix_check(docs.fix_record(same_seeds=True), comparison()), "Trace"))
    other = flat(texts(words().fix_check(docs.fix_record(same_seeds=False), comparison()), "Trace"))
    assert "baseline's seeds" not in same
    assert "re-run on the baseline's seeds" in other
    assert "did not resolve 19 of 48 on the old code and 4 of 48 on your change" in other


# ---------------------------------------------------------------- FP.36: the limit line

@pytest.mark.parametrize("drop,points", [(0.1238, "12.4"), (0.124, "12.4"), (0.1241, "12.5"), (0.643, "64.3"), (0.6429394082479122, "64.3"),
                                         (0.1502, "15.1"), (0.03001, "3.1"), (0.2, "20.0"), (0.07, "7.0"), (0.29, "29.0"), (1.0, "100.0"),
                                         (0.0001, "0.1"), (0.56999, "57.0"), (0.007, "0.7"), (0.029, "2.9"), (0.056, "5.6"), (0.101, "10.1")])
def test_fp_36_the_limit_is_rounded_up(drop: float, points: str) -> None:
    doc = docs.trace("no_difference.json")
    doc["limits"]["drop"] = drop
    said = texts(words().fix_check(docs.fix_record(doc), comparison()), "Trace")
    assert f"This check catches a drop of {points} points or more at least 4 times in 5, and can miss a smaller one." in said, said
    assert up(drop) == points


def test_fp_36_no_limit() -> None:
    for document in ("no_limit.json", "too_small_no_number.json"):
        said = texts(words().fix_check(docs.fix_record(document), comparison()), "Trace")
        assert "This check has no limit to give on these counts." in said
        assert not any("catches a drop" in line or "could not have seen" in line for line in said)


@pytest.mark.parametrize("document", ["different_less.json", "no_difference.json"])
def test_fp_36_the_limit_is_limits_drop_and_no_other_figure(document: str) -> None:
    """Where Trace found a difference its limit is under `/stats`, and in no first line."""
    doc = docs.trace(document)
    doc["limits"].update(drop=0.1238, rise=0.3333, max_mde=0.4444)
    doc["guidance"] = None
    fix = docs.fix_record(doc)
    first = flat(texts(words().fix_check(fix, comparison()), "Trace"))
    behind = flat(texts(words().fix_stats(fix, docs.plan_record())))
    differs = fix["verdict"] == "different"
    assert (first.count("a drop of 12.4 points or more"), behind.count("a drop of 12.4 points or more")) == ((0, 1) if differs else (1, 0))
    for said in (first, behind):
        assert "33.4" not in said and "44.5" not in said


# ---------------------------------------------------------------- FP.37: the guidance line and next

@pytest.mark.parametrize("document,line,size", [
    ("too_small.json", "Trace says 16 conversations per scenario on each side would let it see a drop of 10 points.", 16),
    ("too_small_more.json", "Trace says 1,240 conversations per scenario on each side would let it see a drop of 10 points.", 1240),
    ("too_small_no_direction.json", "Trace says 40 conversations per scenario on each side would let it see a drop of 10 points.", 40),
])
def test_fp_37_the_guidance_line_and_the_revised_plan(document: str, line: str, size: int) -> None:
    answer = words().fix_check(docs.fix_record(document), comparison())
    assert line in texts(answer, "Trace")
    assert answer.next is not None and answer.next.startswith("/plan fix "), answer.next
    said = answer.next.split()
    assert said[said.index("--old-size") + 1] == str(size), "next is not the plan with Trace's number as the old side's size"
    assert said[said.index("--from") + 1] == SELECTING and said[said.index("--detect") + 1] == "10"


def test_fp_37_trace_found_no_number() -> None:
    answer = words().fix_check(docs.fix_record("too_small_no_number.json"), comparison())
    assert "Trace found no number of conversations that reaches 10 points." in texts(answer, "Trace")
    assert not any(line.startswith("Trace says") for line in texts(answer))
    assert answer.next is None or "--old-size" not in answer.next, "a size is offered that Trace did not give"


@pytest.mark.parametrize("drop,asked_for,limit,said", [
    (0.1505, "0.16", "15.1", False),
    (0.16, "0.16", "16.0", False),
    (0.1599, "0.16", "16.0", False),
    (0.16001, "0.16", "16.1", True),
    (0.21, "0.16", "21.0", True),
    (None, "0.16", None, True),
])
def test_fp_37_no_number_is_said_only_where_the_limit_is_above_the_size_asked(
        drop: float | None, asked_for: str, limit: str | None, said: bool) -> None:
    """Trace gives no number of conversations in two cases: none reaches the size asked, or its
    limit already meets it and its range decided. The line is true of the first alone."""
    document = docs.fix_check("too small to tell", "failed less in new", old=(116, 200), new=(103, 200), drop=drop,
                              max_mde=float(asked_for), guidance={"repeats": None, "inputs": None, "accepts_at": None})
    for names in (True, False):
        answer = words().fix_check(docs.fix_record(document, max_mde=asked_for), comparison(), names=names)
        lines = texts(answer, "Trace")
        assert ("Trace found no number of conversations that reaches 16 points." in lines) is said
        assert any("conversations that reaches" in line or line.startswith("Trace says") for line in lines) is said, \
            "another line stands in its place"
        if limit is None:
            assert "This check has no limit to give on these counts." in lines
        else:
            assert f"This check catches a drop of {limit} points or more at least 4 times in 5, and can miss a smaller one." in lines


def test_fp_37_the_guidance_line_prints_the_size_asked() -> None:
    answer = words().fix_check(docs.fix_record("too_small.json", max_mde="0.125"), comparison())
    assert "Trace says 16 conversations per scenario on each side would let it see a drop of 12.5 points." in texts(answer, "Trace")
    assert "--detect 12.5" in answer.next


@pytest.mark.parametrize("document", [d for d in ANSWERS if not d.startswith("too_small")])
def test_fp_37_under_any_other_verdict_no_guidance_line(document: str) -> None:
    doc = docs.trace(document)
    doc["guidance"] = {"repeats": 77, "inputs": 88, "accepts_at": 0.5}   # never read under these verdicts
    answer = words().fix_check(docs.fix_record(doc), comparison())
    said = " ".join(texts(answer))
    assert "Trace says" not in said and "Trace found no number" not in said and "77" not in said
    assert answer.next is None or "--old-size" not in answer.next


def test_fp_37_next_after_each_answer() -> None:
    w = words()
    more = w.fix_check(docs.fix_record(recorded=RESOLVED_ON_NEW), comparison())
    assert more.next == f"/pin {FIX}"
    where = f"/where {SCENARIO_NAMES[0]} --run {FIX}-new"
    assert w.fix_check(docs.fix_record(), comparison()).next == where, "with no recording next is where the new side's runs end"
    old_only = [r for r in RESOLVED_ON_NEW if r["side"] == "old"]
    assert w.fix_check(docs.fix_record(recorded=old_only), comparison()).next == where
    unresolved = [{**r, "outcome": "escalated"} for r in RESOLVED_ON_NEW]
    assert w.fix_check(docs.fix_record(recorded=unresolved), comparison()).next == where
    for document in ("different_more.json", "no_difference.json"):
        answer = w.fix_check(docs.fix_record(document, recorded=RESOLVED_ON_NEW), comparison())
        assert answer.next.startswith("/where ") and answer.next.split()[1] in SCENARIO_NAMES[:2], answer.next
        assert "/pin" not in answer.next
    assert more.more == "/stats"


def test_fp_37_the_coding_agents_next_names_what_its_tool_takes() -> None:
    """The step holds the `pin` tool's own arguments, a scenario and seed the fix recorded among
    them; with nothing recorded it is the read tool's step, as after any other answer."""
    from poisson_labs import mcp_pin

    w = words()
    more = w.fix_check(docs.fix_record(recorded=RESOLVED_ON_NEW[::-1]), comparison(), names=False)
    tool, *given = more.next.split(", ")
    said, held = dict(one.split(" ", 1) for one in given), {one.ref: one.name for one in more.refs}
    assert tool == "pin" and set(said) == {"from", "scenario", "seed"} <= set(mcp_pin.INPUTS["pin"]), more.next
    assert said["seed"] == "3" and held[said["from"]] == FIX and held[said["scenario"]] == "irregular_ops"
    none = w.fix_check(docs.fix_record(), comparison(), names=False)
    other = w.fix_check(docs.fix_record("no_difference.json"), comparison(), names=False)
    assert none.next.split(" ")[0] == other.next.split(" ")[0] and "pin" not in none.next, none.next


def test_fp_37_left_out_by_choice() -> None:
    answer = words().fix_check(docs.fix_record("left_out.json"), comparison())
    assert "3 more scenarios that did not resolve were left out, as you asked." in texts(answer, "Trace")
    assert not any("left out" in line for line in texts(words().fix_check(docs.fix_record(), comparison())))


# ---------------------------------------------------------------- FP.38: the second part

@pytest.mark.parametrize("name", ["cs-agents-compare-1", "cs-agents-compare-3", "cs-agents-compare-9", "cs-agents-compare-12"])
@pytest.mark.parametrize("document", ["different_less.json", "too_small.json"])
def test_fp_38_the_second_part_is_what_verdict_prints(name: str, document: str) -> None:
    """`/verdict` also prints three lines of the lab's own that carry no tool's mark (when the
    change was measured, what was simulated, who started it). The second part is every line `/verdict` prints, its text byte
    for byte, each marked Prove as its part is; so the lines are compared by their text."""
    w = words()
    held = comparison(name)
    answer = w.fix_check(docs.fix_record(document), held)
    theirs = w.verdict(held)
    assert theirs.lines, "the verdict's own answer has no line"
    assert [line.text for line in answer.lines if line.tool == "Prove"] == [line.text for line in theirs.lines], \
        "the second part is not the lines /verdict prints for the comparison, byte for byte"


@pytest.mark.parametrize("baseline_sha,there", [(OLD_SHA, False), (OTHER_SHA, True)])
def test_fp_38_the_commit_line_exactly_when_the_baselines_commit_differs(baseline_sha: str, there: bool) -> None:
    w = words()
    held = comparison()
    answer = w.fix_check(docs.fix_record(baseline_sha=baseline_sha), held)
    line = "cs-agents-base-7 ran on 9f8e7d6, not a1b2c3d: what changed between them is counted here too."
    said = texts(answer)
    assert (line in said) is there
    if there:
        assert said[-1] == line, "the commit line is not under Prove's lines"
        assert said[:-1][-len(w.verdict(held).lines):] == [x.text for x in w.verdict(held).lines]
    else:
        assert not any("ran on" in x and "counted here too" in x for x in said)


def test_fp_38_stopped_by_the_cap() -> None:
    w = words()
    for held in (None, comparison(stopped="cap")):
        answer = w.fix_check(docs.fix_record(stopped="cap", comparison=None if held is None else FIX), held)
        assert answer.word == "stopped"
        said = " ".join(texts(answer))
        for word in ("different", "no significant difference", "too small to tell", "more often", "less often"):
            assert word not in said, f"a cap stop says {word!r}"
        assert answer.next is not None and answer.next.startswith("/plan fix"), "next is not the plan for what is left"


# ---------------------------------------------------------------- FP.39: the words no line may hold

def every_answer() -> list[tuple[str, Any]]:
    w = words()
    out: list[tuple[str, Any]] = []
    for same in (True, False):
        for sha in (OLD_SHA, OTHER_SHA):
            for records in (True, False):
                out.append(("plan", w.plan(docs.plan_record(same_seeds=same, baseline_sha=sha, records=records))))
    for reason, sentence in (("setup_changed", "Your change edits poisson.toml or a scenario file, so the two sides would not "
                                               "simulate the same scenarios."),):
        out.append(("plan", w.plan(docs.plan_record(not_ready={"reason": reason, "sentence": sentence, "next": None, "names": None}))))
    for document in docs.TRACE:
        not_read = None
        if document == "other_schema.json":
            not_read = {"reason": "tool_too_new", "found": "poisson-trace.fix-check/3"}
        if document == "verdict_word.json":
            not_read = {"reason": "verdict_word", "found": "fixed"}
        for names in (True, False):
            for name in ("cs-agents-compare-3", "cs-agents-compare-9"):
                fix = docs.fix_record(document, not_read=not_read, recorded=RESOLVED_ON_NEW, baseline_sha=OTHER_SHA)
                out.append((document, w.fix_check(fix, comparison(name), names=names)))
            out.append((document, w.fix_stats(docs.fix_record(document, not_read=not_read), docs.plan_record(), names=names)))
    out.append(("cap", w.fix_check(docs.fix_record(stopped="cap", comparison=None), None)))
    return out


def test_fp_39_no_line_holds_a_banned_word() -> None:
    held = every_answer()
    assert len(held) > 80
    for which, answer in held:
        said = [line.text for line in answer.lines if line.text not in CANNOT_SAY]
        said += [" ".join(r.values) for r in answer.rows] + [r.label for r in answer.rows]
        said += [x for x in (answer.next, answer.more, answer.label, answer.word) if isinstance(x, str) and which != "verdict_word.json"]
        for text in said:
            for word in BANNED:
                assert not re.search(rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z])", text, re.I), f"{word!r} is in a line of {which}: {text}"


def test_fp_39_fixed_is_in_no_line_even_when_trace_s_document_says_it() -> None:
    """A document whose internal key says "fixed", and one whose verdict word is "fixed"."""
    w = words()
    for fix in (docs.fix_record("underscores.json"), docs.fix_record("verdict_word.json", not_read={"reason": "verdict_word", "found": "fixed"})):
        answer = w.fix_check(fix, comparison())
        said = " ".join(texts(answer)) + " " + str(answer.word) + " " + str(answer.next)
        assert not re.search(r"\bfixed\b|\bverified\b|\bbetter\b", said, re.I), said
    assert w.fix_check(docs.fix_record("underscores.json"), comparison()).word == "different"
    assert flat(texts(w.fix_check(docs.fix_record("underscores.json"), comparison()), "Trace")) == flat(first_part(docs.fix_record()))


# ---------------------------------------------------------------- FP.40: what Trace cannot say

@pytest.mark.parametrize("document", ["different_less.json", "too_small.json", "no_difference.json"])
def test_fp_40_the_seven_sentences_are_whole_under_stats_and_in_no_first_line(document: str) -> None:
    w = words()
    fix = docs.fix_record(document)
    assert tuple(fix["trace"]["cannot_say"]) == CANNOT_SAY and len(CANNOT_SAY) == 7
    stats = texts(w.fix_stats(fix, docs.plan_record()))
    for sentence in CANNOT_SAY:
        assert sentence in stats, f"Trace's sentence is not whole under /stats: {sentence[:50]}"
    assert [s for s in stats if s in CANNOT_SAY] == list(CANNOT_SAY), "the seven are not in Trace's order"
    first = " ".join(texts(w.fix_check(fix, comparison())))
    for sentence in CANNOT_SAY:
        assert sentence not in first
        assert sentence[:40] not in first and sentence.split(". ")[0][:60] not in first, "a first line paraphrases what Trace cannot say"


def test_fp_40_stats_carries_the_documents_own_sentences() -> None:
    doc = docs.trace("different_less.json")
    doc["cannot_say"] = ["A made-up seventh thing Trace cannot say.", *doc["cannot_say"][:2]]
    stats = texts(words().fix_stats(docs.fix_record(doc), docs.plan_record()))
    assert [s for s in stats if s in doc["cannot_say"]] == doc["cannot_say"]
    assert CANNOT_SAY[5] not in stats, "a sentence is printed that the document does not hold"


def test_fp_40_stats_prints_proves_design_limit_for_each_side() -> None:
    """`can see` prints the size asked and, in `/stats` only, Prove's design limit for each side."""
    said = " ".join(texts(words().fix_stats(docs.fix_record(), docs.plan_record())))
    assert "43.8" in said and "28.2" in said, "each side's design_mde, rounded up, is not under /stats"


# ---------------------------------------------------------------- the reference form

@pytest.mark.parametrize("document", ANSWERS)
def test_the_reference_form_holds_no_name(document: str) -> None:
    w = words()
    fix = docs.fix_record(document, recorded=RESOLVED_ON_NEW, baseline_sha=OTHER_SHA)
    chat = w.fix_check(fix, comparison("cs-agents-compare-9"))
    ref = w.fix_check(fix, comparison("cs-agents-compare-9"), names=False)
    names = [SELECTING, BASE, FIX, "cs-agents", "cs-agents-arm-3", *SCENARIO_NAMES, "refund-simple", "change 9"]
    said = " ".join(texts(ref)) + " " + str(ref.next)
    for name in names:
        assert name not in said, f"the name {name!r} is in the reference form"
    assert ref.word == chat.word
    assert re.findall(r"\d[\d,]*(?:\.\d+)?", flat(texts(ref, "Trace")).replace("run 1", "")) == \
        re.findall(r"\d[\d,]*(?:\.\d+)?", flat(texts(chat, "Trace")).replace(SELECTING, "")), "the numbers differ between the two forms"
    assert any(r.name == SELECTING and r.ref in said for r in ref.refs), "the selecting run is not a reference with its name in refs"
    assert chat.refs == ()


@pytest.mark.parametrize("success", ["resolved", "completed", "order_placed"])
def test_a_recording_that_ended_in_the_declared_success_is_the_one_to_pin(success: str) -> None:
    """The success outcome is the one Prove's document of the job's comparison declares, whatever its
    name; with no comparison, the one the caller read from the setup."""
    recorded = [{**one, "outcome": success if one["outcome"] == "resolved" else one["outcome"]} for one in RESOLVED_ON_NEW]
    held = comparison()
    by_event = held["prove"]["by_event"]
    panel = {**by_event.pop("resolved"), "event": success, "kind": "success"}
    held["prove"].update(events=["app_error", success], by_event={"app_error": {**panel, "event": "app_error", "kind": "failure"}, success: panel})
    assert words().fix_check(docs.fix_record(recorded=recorded), held).next == f"/pin {FIX}"
    assert words().fix_check(docs.fix_record(recorded=recorded), None, success=success).next == f"/pin {FIX}"
