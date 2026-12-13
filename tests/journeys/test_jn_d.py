"""Journey D, where do my runs die: JN.42 to JN.49 (D.1 to D.8), on `S3`, a run of four scenarios
with one worse.

D.1 and D.4 wait on the lab reading Trace's `--scenario`, as A.13 does; so do the parts of D.2,
D.5 and D.7 that read the scenario's funnel or its path's "ended here". D.5 clicks a row the funnel
counts as ended at the step it names: on the recording not every failing conversation ends at one
tool. D.8 runs as a replay of one scenario with capture off, at $0.
"""

from __future__ import annotations

import re

import pytest

import jn_checks as c

pytestmark = pytest.mark.journey_d


@pytest.fixture(scope="module")
def d(journeys):
    return journeys.d()


#: On the demo the conversations that did not resolve end with the refunds agent's model call, and
#: Trace names a model call's step by the agent it belongs to: "where do my runs die" names the
#: agent. The tool it called last is found one step further in, in the conversation itself.
DIES_AT_AGENT = "Refunds and Compensation Agent"
DIES_AT_TOOL = "issue_compensation"


def ended_step(d) -> str:
    """The name of the step the scenario's funnel says its conversations ended at: the row with
    the most "N ended here" (`jn_checks.ended_step`)."""
    funnel = d.at("D.4")["sheet"] or {}
    named = c.ended_step(funnel)
    assert named, f"no step of the funnel counts a conversation ended here: {c.funnel_rows(funnel)}"
    return named


# --- D.1 ---------------------------------------------------------------------------------------------------


def test_jn_42_d1_where_and_the_tool_name_the_same_step_and_counts(d):
    seen = d.at("D.1")
    chat, tool = seen["chat"], seen["tool"].get("doc") or {}
    assert (tool.get("not_ready") or {}).get("reason") is None, f"where_runs_die is not ready: {tool.get('not_ready')}"
    said = "\n".join(c.strings_of(tool))
    counts = re.findall(r"(\d+) of (\d+) conversations that did not resolve", said)
    assert counts and all(f"{a} of {b}" in chat for a, b in counts), f"the chat and the tool differ: {counts}"
    assert DIES_AT_AGENT in said and DIES_AT_AGENT in chat, f"neither names the step as {DIES_AT_AGENT!r}"
    assert "cannot say" in said and "cannot say" in chat
    assert seen["link"], "/where gives no link"
    underscored = [v for k, v in tool.items() if k.startswith("_")]
    assert underscored == [] and not re.search(r"\b_\w+\s*[:=]", chat), "an underscore key's value is shown"


# --- D.2 ---------------------------------------------------------------------------------------------------


def test_jn_43_d2_the_scenario_page_names_the_change_it_is_worse_in(d):
    seen = d.at("D.2")
    view = seen["view"]
    assert view["page"] == "P7", view["page"]
    badges = (view.get("pieces") or {}).get("badge") or []
    assert any("worse" in b for b in badges), f"the scenario's badge does not say worse: {badges}"
    change = d.at("D.1")["change"]
    assert any(change.rsplit("-", 1)[-1] in b or "#" in b for b in badges) or change in view["text"] \
        or f"#{change.rsplit('-', 1)[-1]}" in view["text"], f"the change it is worse in is not named: {badges}"
    assert view["facts"], "the scenario's page has no band"


def test_jn_43_d2_the_path_says_ended_here_at_the_part_trace_names(d):
    path = d.at("D.2")["path"] or {}
    assert path.get("state") != "unknown" and "ended here" in (path.get("text") or ""), path


# --- D.3 ---------------------------------------------------------------------------------------------------


def test_jn_44_d3_across_changes_holds_the_baseline_and_each_change_measured_here_on_the_same_seeds(d):
    seen = d.at("D.3")
    sheet = seen["sheet"]
    assert sheet and sheet["rows"], "the scenario's page has no Across changes"
    measured = {x["name"] for x in seen["comparisons"]}
    rows = sheet["rows"]
    assert len(rows) == 1 + len(measured), f"{len(rows)} rows for a baseline and {len(measured)} changes"
    seeds = [sorted(cell["seed"] for cell in r["cells"]) for r in rows]
    assert all(s == seeds[0] for s in seeds), "the rows' cells are not on the same seeds"
    assert any("moved" in r["text"].lower() or "worse" in r["text"] for r in rows[1:]), "no row says which change moved it"


# --- D.4 ---------------------------------------------------------------------------------------------------


def test_jn_45_d4_the_funnel_counts_each_side_and_ends_where_d1_said(d):
    sheet = d.at("D.4")["sheet"]
    assert sheet and sheet["steps"], "no funnel on the scenario's page"
    assert ended_step(d) in d.at("D.1")["chat"], "the funnel and /where name different steps"
    assert "cannot say" in sheet["text"]


def test_jn_45_d4_no_paid_line_under_the_funnel(d):
    view = d.at("D.4")["view"]
    assert not (view.get("pieces") or {}).get("paid-line"), "a paid line on the scenario's page"


# --- D.5 ---------------------------------------------------------------------------------------------------


def test_jn_46_d5_a_row_opens_that_conversation_named_by_its_seed(d):
    seen = d.at("D.5")
    view = seen["view"]
    assert view["page"] == "P8" and re.search(r"seed \d+", view["title"]), (view["page"], view["title"])
    seed = re.search(r"seed (\d+)", view["title"]).group(1)
    assert seed in seen["row"]["text"] or seed in seen["row"]["link"], "the conversation opened is not the row clicked"
    assert "not resolved" in view["text"]


def test_jn_46_d5_the_conversation_ends_at_the_step_the_funnel_named(d):
    view = d.at("D.5")["view"]
    assert ended_step(d) in view["facts"].get("ended-at", ""), view["facts"].get("ended-at")
    assert DIES_AT_TOOL in view["text"], f"the conversation does not show {DIES_AT_TOOL}"


# --- D.6 ---------------------------------------------------------------------------------------------------


def test_jn_47_d6_next_failing_opens_the_next_conversation_that_did_not_resolve_and_its_place(d):
    seen = d.at("D.6")
    view, before = seen["view"], d.at("D.5")["view"]
    assert view["page"] == "P8" and seen["url"] != seen["before"], "Next failing went nowhere"
    assert "not resolved" in (view["pieces"].get("badge") or [""])[0], view["pieces"].get("badge")
    place = (view["pieces"].get("place") or [""])[0]
    was = (before["pieces"].get("place") or [""])[0]
    at, of = re.match(r"(\d+) of (\d+)", place).groups()
    was_at, was_of = re.match(r"(\d+) of (\d+)", was).groups()
    assert of == was_of and int(at) == int(was_at) + 1, f"{was} then {place}"


# --- D.7 ---------------------------------------------------------------------------------------------------


def test_jn_48_d7_the_change_shows_the_same_funnel_and_counts(d):
    funnel = d.at("D.7")["funnel"]
    sheet = d.at("D.4")["sheet"]
    assert funnel and sheet and funnel["steps"] == sheet["steps"], "the change's funnel and the scenario's differ"


def test_jn_48_d7_the_conversations_change_chip_opens_the_change(d):
    view = d.at("D.7")["view"]
    assert view["page"] == "P2", view["page"]


# --- D.8 ---------------------------------------------------------------------------------------------------


def test_jn_49_d8_a_scenario_with_no_captured_steps_reads_unknown_with_the_setting(d):
    seen = d.at("D.8")
    assert seen["put"]["status"] in (200, 201), f"capture could not be turned off: {seen['put']}"
    assert seen["job"] and seen["job"]["status"] == "done", f"the capture-off replay did not run: {seen['job']}"
    path = seen["path"] or {}
    assert path.get("state") == "unknown", path
    assert "Unknown" in path.get("text", "") and "[capture] instrument" in path.get("text", ""), path.get("text")
    assert not re.search(r"\b0\b", path.get("text", "")), "the unknown path shows a zero"
