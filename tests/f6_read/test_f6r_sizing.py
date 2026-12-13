"""Sized for a context window: F6.91 and F6.92.

The size is the larger of the text block's bytes and the structured content's bytes as sent;
the limit is 30,000 bytes. A list holds at most 40 items; conversation text at most 20,000
bytes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f5_documents as d
import f6r_support as s
from f6r_backend import World, worse_world
from f6r_support import Lab

SCENARIO = "refund_request"
BIG = "cs-agents-compare-9"


def big_world() -> World:
    """A machine whose newest change, #9, has 120 scenarios, 200 steps and 150 conversations
    in one scenario: every tool's whole document is well over the limit. 45 systems are on it."""
    world = worse_world()
    cells = [d.cell(f"scenario_{n:03d}", "worse" if n < 50 else "unchanged", before=(11, 12), after=(4, 12) if n < 50 else (11, 12),
                    q=0.0004 if n < 50 else 0.6) for n in range(119)]
    cells.append(d.cell(SCENARIO, "worse", before=(140, 150), after=(20, 150), q=0.0004))
    held = d.comparison(d.diff("worse", d.panel("resolved", cells)), name=BIG, label="a very wide change", at="2026-11-23T08:00:00Z",
                        not_run=[f"not_run_{n:03d}" for n in range(55)])
    world.add_comparison(d.SYSTEM, held, check=d.o35(d.check(False)))
    base, arm = held["runs"]["before"]["name"], held["runs"]["after"]["name"]
    assert base == "cs-agents-base-1" and arm == "cs-agents-arm-9"
    world.rows[base] = []
    before = [d.row(base, SCENARIO, n, 1000 + n, "resolved", ended_at="close") for n in range(150)]
    after = [d.row(arm, SCENARIO, n, 1000 + n, "resolved" if n < 20 else "wrong_refund", ended_at="close" if n < 20 else "step_150")
             for n in range(150)]
    world.add_rows(base, before, {"close": 199})
    world.add_rows(arm, after, {"close": 199, "step_150": 149})
    names = tuple(f"step_{n + 1:03d}" for n in range(200))
    steps_after = [d.step(n + 1, 150, 130 if n == 149 else 0, 20 if n == 199 else 0) for n in range(200)]
    for n in range(150, 200):
        steps_after[n]["reached"] = 20
    steps_before = [d.step(n + 1, 150, 0, 150 if n == 199 else 0) for n in range(200)]
    for key in (SCENARIO, None):
        world.steps[(arm, key)], world.steps[(base, key)] = steps_after, steps_before
    world.names[arm] = world.names[base] = names
    for r in after[20:22]:
        world.items[(arm, f"{r['config_hash']}:{r['replicate']}")] = d.item(SCENARIO, r["replicate"], r["seed"], kinds=("llm",) * 150)
    world.trace[BIG] = d.trace_comparison("different", direction=d.EARLIER, p=0.004)
    for n in range(44):
        world.add_system(d.system(f"system_{n:02d}", "set_up"))
    return world


FORMS = [("verdict", {}), ("where_runs_die", {"scenario": SCENARIO}), ("evidence", {"scenario": SCENARIO})]


def _ask_forms(lab: Lab, tool: str, given: dict[str, Any]) -> tuple[Any, Any, Any]:
    return tuple(lab.ask((tool, given), (tool, {**given, "brief": True}), (tool, {**given, "brief": False}), sent=True))  # type: ignore[return-value]


def _gone(doc: Any, path: str) -> bool:
    held = doc
    parts = path.split(".")
    for key in parts[:-1]:
        held = held.get(key) if isinstance(held, dict) else None
    return not isinstance(held, dict) or parts[-1] not in held


@pytest.mark.parametrize(("tool", "given"), FORMS, ids=[tool for tool, _ in FORMS])
def test_f6_91_a_small_result_is_whole_unless_brief_is_asked(lab: Lab, tool: str, given: dict[str, Any]) -> None:
    """F6.91: with `brief` left out, the whole form when its size is at most 30,000; with `brief:
    true` the trimmed form, always; with `brief: false` the whole form."""
    left_out, brief, whole = _ask_forms(lab, tool, given)
    assert left_out.measured <= s.LIMIT
    assert left_out.doc["trimmed"] is None and whole.doc["trimmed"] is None
    assert left_out.doc == whole.doc
    assert brief.doc["trimmed"] is not None and brief.doc["trimmed"]["form"] == "trimmed"
    _same_but_for_what_is_named(tool, whole, brief)


@pytest.mark.parametrize(("tool", "given"), FORMS, ids=[tool for tool, _ in FORMS])
def test_f6_91_a_result_over_the_limit_is_trimmed_unless_the_whole_is_asked(tmp_path: Path, tool: str, given: dict[str, Any]) -> None:
    """F6.91: with `brief` left out and the whole form over 30,000 bytes, the trimmed form; with
    `brief: false` the whole form, whatever its size. `trimmed` names what is gone from both the
    text block and the structured content, with the whole form's size. (It catches a trimmed
    `verdict` that drops `lists.scenarios`.)"""
    lab = Lab(tmp_path, big_world())
    try:
        left_out, brief, whole = _ask_forms(lab, tool, given)
        assert whole.measured > s.LIMIT and whole.doc["trimmed"] is None
        for trimmed in (left_out, brief):
            held = trimmed.doc["trimmed"]
            assert tuple(held) == ("form", "left_out", "whole_bytes", "ask_again")
            assert held["form"] == "trimmed" and held["ask_again"] == {"brief": False}
            assert held["whole_bytes"] == whole.measured
            assert json.loads(trimmed.sent)["trimmed"] == held, "the same in the text block and the structured content"
            assert trimmed.measured < whole.measured
            _same_but_for_what_is_named(tool, whole, trimmed)
        assert left_out.doc == brief.doc
    finally:
        lab.close()


def _same_but_for_what_is_named(tool: str, whole: Any, trimmed: Any) -> None:
    """In every form `answer`, `lists`, `ran` and the members never trimmed are unchanged, and
    what `trimmed.left_out` names is gone from both the text block and the structured content."""
    full, cut = whole.doc, trimmed.doc
    for key in ("schema", "untrusted", "worded_by", "result", "answer", "lists", "refusal", "ran"):
        assert cut[key] == full[key], key
    name = s.DOCUMENT[tool]
    named = cut["trimmed"]["left_out"]
    for doc in (cut, trimmed.structured, json.loads(trimmed.sent)):
        if tool == "verdict":
            assert named == ["comparison.prove", "comparison.check"]
            assert "prove" not in doc[name] and "check" not in doc[name]
            assert doc[name] == {k: v for k, v in full[name].items() if k not in ("prove", "check")}, "every other member of `comparison`"
            assert list(doc[name]) == [k for k in full[name] if k not in ("prove", "check")]
        elif tool == "where_runs_die":
            assert named == ["where.before.where", "where.after.where", "where.compare"]
            assert all(_gone(doc, path) for path in named)
            for side in ("before", "after"):
                assert doc[name][side]["steps"] == full[name][side]["steps"] and doc[name][side]["captured"] == full[name][side]["captured"]
            assert doc[name]["ran"] == full[name]["ran"] and doc[name]["schema"] == full[name]["schema"]
        else:
            assert doc[name]["items"] == full[name]["items"][: s.LIST_CAP], "`rows`' items past the 40 listed, and nothing else"
            assert {k: v for k, v in doc[name].items() if k != "items"} == {k: v for k, v in full[name].items() if k != "items"}
            assert (len(named) == 1) == (len(full[name]["items"]) > s.LIST_CAP) and len(named) <= 1
            assert all(path.startswith("rows.items") for path in named)


def test_f6_91_a_run_read_alone_trims_its_one_trace_document(lab: Lab) -> None:
    whole, brief = lab.ask(("where_runs_die", {"run": "cs-agents-arm-3", "scenario": SCENARIO, "brief": False}),
                           ("where_runs_die", {"run": "cs-agents-arm-3", "scenario": SCENARIO, "brief": True}))
    assert brief.doc["trimmed"]["left_out"] == ["where.where"]
    assert "where" not in brief.doc["where"] and "where" in whole.doc["where"]
    assert brief.doc["where"]["steps"] == whole.doc["where"]["steps"] and brief.doc["where"]["captured"] is True
    assert brief.doc["answer"] == whole.doc["answer"] and brief.doc["lists"] == whole.doc["lists"]


def test_f6_91_the_size_is_the_larger_of_the_two_as_sent(tmp_path: Path) -> None:
    """F6.91: a whole form whose text block is under the limit and whose structured content as sent
    is over it, or the other way round, is over the limit. Here both are measured, and the form
    follows the larger."""
    lab = Lab(tmp_path, big_world())
    try:
        for tool, given in FORMS:
            left_out, _, whole = _ask_forms(lab, tool, given)
            assert whole.measured == max(whole.size, whole.structured_size)
            assert (left_out.doc["trimmed"] is not None) == (whole.measured > s.LIMIT)
    finally:
        lab.close()


def test_f6_91_systems_is_never_trimmed(tmp_path: Path) -> None:
    """F6.91: `systems` leaves out nothing; `trimmed` is always `null`."""
    lab = Lab(tmp_path, big_world())
    try:
        plain, brief, whole = lab.ask(("systems", {}), ("systems", {"brief": True}), ("systems", {"brief": False}))
        assert plain.doc == brief.doc == whole.doc and plain.doc["trimmed"] is None
        assert len(plain.doc["systems"]["items"]) == 45, "O6's answer, whole"
    finally:
        lab.close()


# --- F6.92 ------------------------------------------------------------------------------------------


def _lists(doc: Any) -> dict[str, Any]:
    return {name: held for name, held in doc["lists"].items() if isinstance(held, dict) and "items" in held}


def test_f6_92_every_list_holds_at_most_forty_items_and_counts_the_rest(tmp_path: Path) -> None:
    """F6.92: in every form each `{items, left_out}` list holds at most 40 items, in its own
    order, with `left_out` the count of the rest. (It catches a 41st conversation listed.)"""
    lab = Lab(tmp_path, big_world())
    try:
        calls = [("verdict", {"brief": False}), ("verdict", {"brief": True}), ("where_runs_die", {"scenario": SCENARIO, "brief": False}),
                 ("evidence", {"scenario": SCENARIO, "brief": False}), ("evidence", {"scenario": SCENARIO}), ("systems", {})]
        verdict, verdict_brief, where, evidence, evidence_trimmed, systems = (call.doc for call in lab.ask(*calls))
        for doc in (verdict, verdict_brief, where, evidence, evidence_trimmed, systems):
            for name, held in _lists(doc).items():
                assert len(held["items"]) <= s.LIST_CAP, name
                assert isinstance(held["left_out"], int) and held["left_out"] >= 0, name
        cells = verdict["comparison"]["prove"]["by_event"]["resolved"]["cells"]
        scenarios = verdict["lists"]["scenarios"]
        assert (len(scenarios["items"]), scenarios["left_out"]) == (40, 80)
        assert [item["scenario"] for item in scenarios["items"]] == [c["config"]["scenario"] for c in cells[:40]], "Prove's order"
        assert verdict_brief["lists"] == verdict["lists"]
        assert (len(verdict["lists"]["not_run"]["items"]), verdict["lists"]["not_run"]["left_out"]) == (40, 15)
        assert (len(verdict["lists"]["recent"]["items"]), verdict["lists"]["recent"]["left_out"]) == (3, 0)
        assert (len(where["lists"]["steps"]["items"]), where["lists"]["steps"]["left_out"]) == (40, 160)
        assert [item["step"] for item in where["lists"]["steps"]["items"]] == list(range(1, 41))
        conversations = evidence["lists"]["conversations"]
        assert (len(conversations["items"]), conversations["left_out"]) == (40, 90)
        assert [item["seed"] for item in conversations["items"]] == list(range(1020, 1060)), "in seed order"
        assert evidence_trimmed["lists"] == evidence["lists"]
        assert (len(systems["lists"]["systems"]["items"]), systems["lists"]["systems"]["left_out"]) == (40, 5)
        assert "130 of 150 conversations" in evidence["answer"]["headline"], "the count is of every conversation, not of those listed"
    finally:
        lab.close()


def _long_text_world(after: str, before: str) -> World:
    world = worse_world()
    _, rows = d.worse_rows()
    row = next(r for r in world.rows["cs-agents-arm-3"] if r["seed"] == 105)
    pair = next(r for r in world.rows["cs-agents-base-1"] if r["seed"] == 105 and r["scenario"] == SCENARIO)
    world.content[row["id"]] = [(0, "prompt", "short"), (2, "output", after)]
    world.content[pair["id"]] = [(0, "output", before)]
    return world


@pytest.mark.parametrize(("after", "before"), [("é" * 12_000, "ü" * 9_000), ("x" * 25_000, "y" * 100), ("日本語" * 3_000, "z" * 5_000)],
                         ids=["both sides long", "the first side takes it all", "three-byte characters"])
def test_f6_92_conversation_text_is_at_most_twenty_thousand_bytes_cut_on_a_character(tmp_path: Path, after: str, before: str) -> None:
    """F6.92: `lists.content`'s texts total at most 20,000 bytes of UTF-8, cut on a character
    boundary, each cut item `truncated: true`, with F5's cut line in `answer`."""
    lab = Lab(tmp_path, _long_text_world(after, before))
    try:
        for brief in (None, True, False):
            given = {"scenario": SCENARIO, "seed": 105, "content": True, **({} if brief is None else {"brief": brief})}
            doc = lab.one("evidence", given).doc
            items = doc["lists"]["content"]["items"]
            texts = [item["text"] for item in items]
            assert sum(len(text.encode("utf-8")) for text in texts) <= s.CONTENT_MAX
            originals = {"after": ["short", after], "before": [before]}
            for item in items:
                assert tuple(item) == ("side", "step", "span_id", "role", "text", "truncated")
                source = next(o for o in originals[item["side"]] if o.startswith(item["text"]))
                assert item["truncated"] is (len(item["text"]) < len(source)), "each cut item says so, and no other"
                assert item["text"] != ""
            assert any(item["truncated"] for item in items)
            assert "The text was cut at 20,000 bytes." in s.sentences(doc["answer"])
            assert "�" not in "".join(texts)
    finally:
        lab.close()


def test_f6_92_text_under_the_cap_is_whole_and_no_cut_line_is_said(lab: Lab) -> None:
    doc = lab.one("evidence", {"scenario": SCENARIO, "seed": 105, "content": True}).doc
    items = doc["lists"]["content"]["items"]
    assert [item["truncated"] for item in items] == [False] * len(items) and len(items) == 3
    assert "The text was cut at 20,000 bytes." not in s.sentences(doc["answer"])
