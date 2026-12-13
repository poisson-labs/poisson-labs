"""M.17 to M.22: the map's structure.

In a browser engine, against the stand-in API, on the change library's own map document.
"""

from __future__ import annotations

import re

import pytest

import f13_standin as W
from f13_page import ENDED_TITLE, column_of, words

pytestmark = pytest.mark.page

VERDICT_WORDS = ("safer", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed", "worse")
ORANGE = {"rgb(180, 71, 12)", "rgb(224, 106, 27)", "rgb(255, 171, 112)", "rgb(240, 138, 60)"}   # the design's orange: worse, a cell not resolved


def expected_edges(world: dict) -> set[tuple[str, str]]:
    """Every edge the document holds: its own, and one from each scenario to each part it reached."""
    own = {(e["dependent"], e["dependency"]) for e in world["map"]["edges"]}
    scen = {(s["id"], part) for s in W.scenarios(world) for part in W.reaches(world, s["name"])}
    return own | scen


def centre(box: dict) -> float:
    return box["x"] + box["w"] / 2


# ---------------------------------------------------------------- M.17


def test_m_17_one_element_per_node_edge_and_scenario_each_named(standin, mp):
    mp.open()
    world = standin.world
    parts = mp.parts()
    assert sorted(p["id"] for p in parts) == sorted(n["id"] for n in W.parts(world)), "a part is missing, doubled or made up"
    names = {n["id"]: n["name"] for n in world["map"]["nodes"]}
    for p in parts:
        assert names[p["id"]] in p["text"], f"{p['id']} is not labelled with its name"
        assert p["kind"] == next(n["kind"] for n in world["map"]["nodes"] if n["id"] == p["id"])
    scen = mp.scenarios()
    assert sorted(s["id"] for s in scen) == sorted(n["name"] for n in W.scenarios(world))
    for s in scen:
        assert s["id"] in s["text"]
    edges = mp.edges()
    assert len(edges) == len({(e["from"], e["to"]) for e in edges}), "an edge is drawn twice"
    assert {(e["from"], e["to"]) for e in edges} == expected_edges(world)
    for e in edges:
        a, b = names.get(e["from"], e["from"]), names.get(e["to"], e["to"])
        assert a in e["name"] and b in e["name"], f"the edge {e['from']} to {e['to']} has no name saying its two ends"
    assert not mp.console_errors


def test_m_17_removing_a_node_removes_exactly_that_element(standin, mp, new_page):
    mp.open()
    before_parts = {p["id"] for p in mp.parts()}
    before_edges = {(e["from"], e["to"]) for e in mp.edges()}
    gone = "tool:faq_lookup_tool"
    W.without_node(standin.world, gone)
    other = new_page().open()
    assert before_parts - {p["id"] for p in other.parts()} == {gone}
    assert {p["id"] for p in other.parts()} - before_parts == set()
    lost = before_edges - {(e["from"], e["to"]) for e in other.edges()}
    assert lost and all(gone in edge for edge in lost), lost
    assert {s["id"] for s in other.scenarios()} == {s["id"] for s in mp.scenarios()}


def test_m_17_a_node_added_to_the_map_is_drawn_and_nothing_else_is(standin, mp):
    W.with_node(standin.world, "service:ledger", "service", "ledger")
    W.with_edge(standin.world, "agent:cs-agents", "service:ledger")
    mp.open()
    assert "service:ledger" in {p["id"] for p in mp.parts()}
    assert ("agent:cs-agents", "service:ledger") in {(e["from"], e["to"]) for e in mp.edges()}
    assert {(e["from"], e["to"]) for e in mp.edges()} == expected_edges(standin.world)


# ---------------------------------------------------------------- M.18


def test_m_18_columns_are_scenarios_agents_tools_services_in_that_order(standin, mp):
    mp.open()
    kinds = {n["id"]: n["kind"] for n in standin.world["map"]["nodes"]}
    parts = mp.parts()
    for p in parts:
        assert p["column"] == column_of(kinds[p["id"]]), p["id"]
    assert {s["column"] for s in mp.scenarios()} == {"scenarios"}
    xs = {"scenarios": [centre(s["box"]) for s in mp.scenarios()],
          "agents": [centre(p["box"]) for p in parts if kinds[p["id"]] == "agent"],
          "tools": [centre(p["box"]) for p in parts if p["column"] == "tools"],
          "services": [centre(p["box"]) for p in parts if p["column"] == "services"]}
    order = ["scenarios", "agents", "tools", "services"]
    for left, right in zip(order, order[1:]):
        assert max(xs[left]) < min(xs[right]), f"{left} is not left of {right}"
    for p in parts:
        assert p["box"]["w"] > 0 and p["box"]["h"] > 0, f"{p['id']} is not drawn"


def test_m_18_a_model_and_a_prompt_are_drawn_inside_or_directly_under_their_agent(standin, mp):
    W.with_node(standin.world, "prompt:refunds", "prompt", "refunds")
    W.with_edge(standin.world, "agent:cs-agents", "prompt:refunds", "uses")
    mp.open()
    by_id = {p["id"]: p for p in mp.parts()}
    agent = by_id["agent:cs-agents"]["box"]
    for own in ("model:agent-model", "prompt:refunds"):
        part = by_id[own]
        assert part["column"] == "agents" and part["under"] == "agent:cs-agents", own
        box = part["box"]
        assert box["x"] < agent["x"] + agent["w"] and box["x"] + box["w"] > agent["x"], f"{own} is not in its agent's column"
        assert box["y"] >= agent["y"], f"{own} is drawn above its agent"
        tools_left = min(p["box"]["x"] for p in by_id.values() if p["column"] == "tools")
        assert box["x"] + box["w"] <= tools_left, f"{own} reaches into the tools column"


def test_m_18_a_part_of_another_kind_is_in_other_under_its_kinds_name_and_is_not_left_out(standin, mp):
    for node_id, kind, name in (("job:nightly", "job", "nightly"), ("memory:notes", "memory", "notes"), ("channel:alerts", "channel", "alerts")):
        W.with_node(standin.world, node_id, kind, name)
    W.with_edge(standin.world, "agent:cs-agents", "memory:notes", "reads")
    mp.open()
    by_id = {p["id"]: p for p in mp.parts()}
    services_right = max(p["box"]["x"] + p["box"]["w"] / 2 for p in by_id.values() if p["column"] == "services")
    drawing = mp.drawing_text()
    for node_id, kind in (("job:nightly", "job"), ("memory:notes", "memory"), ("channel:alerts", "channel")):
        assert node_id in by_id, f"{node_id} is left off the drawing"
        assert by_id[node_id]["column"] == "other"
        assert centre(by_id[node_id]["box"]) > services_right, f"{node_id} is not right of the services"
        assert re.search(rf"\b{kind}s?\b", drawing, re.I), f"the other column does not name the kind {kind}"
    assert "other" in drawing.lower()


# ---------------------------------------------------------------- M.19


def test_m_19_with_no_such_edge_in_the_map_nothing_is_dashed_or_dotted_and_the_legend_names_neither(standin, mp):
    mp.open()
    assert {e["style"] for e in mp.edges() if not e["from"].startswith("scenario:")} == {"solid"}
    assert {e["style"] for e in mp.edges()} <= {"solid", "dashed", "dotted"}
    legend = mp.legend().lower()
    assert "only seen in runs" not in legend and "stale" not in legend


def test_m_19_dashed_and_dotted_are_drawn_only_for_edges_whose_kind_says_so(standin, mp):
    W.with_edge(standin.world, "agent:cs-agents", "service:booking", origin="trace")           # only seen in runs
    W.with_edge(standin.world, "agent:cs-agents", "service:pricing", stale=True)               # stale
    mp.open()
    style = {(e["from"], e["to"]): e["style"] for e in mp.edges()}
    want = {(e["dependent"], e["dependency"]): W.edge_style(e) for e in standin.world["map"]["edges"]}
    for edge, how in want.items():
        assert style[edge] == how, edge
    assert style[("agent:cs-agents", "service:booking")] == "dashed"
    assert style[("agent:cs-agents", "service:pricing")] == "dotted"
    assert sum(1 for edge, s in style.items() if s != "solid" and not edge[0].startswith("scenario:")) == 2
    legend = mp.legend().lower()
    assert "only seen in runs" in legend and "stale" in legend


def test_m_19_an_edge_declared_and_also_seen_in_runs_is_solid(standin, mp):
    edge = W.with_edge(standin.world, "agent:cs-agents", "service:booking")
    seen = {**edge["origins"][0], "origin": "trace", "source": "runs", "cited": [], "cited_count": 0}
    edge["origins"].append(seen)
    mp.open()
    style = {(e["from"], e["to"]): e["style"] for e in mp.edges()}
    assert style[("agent:cs-agents", "service:booking")] == "solid"
    assert "only seen in runs" not in mp.legend().lower()


def test_m_19_the_legend_lists_only_the_kinds_present(standin, mp, new_page):
    W.with_edge(standin.world, "agent:cs-agents", "service:booking", origin="trace")
    mp.open()
    legend = mp.legend().lower()
    assert "only seen in runs" in legend and "stale" not in legend
    standin.world["map"]["edges"].pop()
    W.with_edge(standin.world, "agent:cs-agents", "service:pricing", stale=True)
    other = new_page().open()
    legend = other.legend().lower()
    assert "stale" in legend and "only seen in runs" not in legend


def test_m_19_a_scenario_with_no_recorded_run_has_no_edge(standin, mp):
    standin.first_run()
    mp.open()
    assert standin.world["map"]["scenarios"] == []
    assert not [e for e in mp.edges() if e["from"].startswith("scenario:")]
    assert {(e["from"], e["to"]) for e in mp.edges()} == expected_edges(standin.world)


# ---------------------------------------------------------------- M.20


def marked_changed(mp) -> set[str]:
    return {p["id"] for p in mp.parts() if re.search(r"\bchanged\b", words(p["text"]))}


def test_m_20_changed_is_on_exactly_the_parts_whose_changed_since_baseline_is_true(standin, mp, new_page):
    mp.open()
    facts = standin.world["facts"]
    assert marked_changed(mp) == {i for i, f in facts.items() if f["changed_since_baseline"] is True}
    assert marked_changed(mp) == {"agent:cs-agents", "tool:issue_compensation"}
    # The page follows the field: flip it in the stand-in.
    facts["agent:cs-agents"]["changed_since_baseline"] = False
    facts["service:booking"]["changed_since_baseline"] = True
    facts["tool:issue_compensation"]["changed_since_baseline"] = None
    assert marked_changed(new_page().open()) == {"service:booking"}


def test_m_20_an_orange_count_is_on_exactly_the_parts_whose_ended_here_is_above_zero(standin, mp, new_page):
    mp.open()
    facts = standin.world["facts"]
    marks = mp.ended_here()
    assert set(marks) == {i for i, f in facts.items() if (f["ended_here"] or 0) > 0} == {"tool:quote_refund", "tool:get_trip_details"}
    for node_id, mark in marks.items():
        n = facts[node_id]["ended_here"]
        assert mark["text"] == str(n)
        assert words(mark["title"]) == ENDED_TITLE.format(n=n)
        assert {mark["color"], mark["fill"], mark["background"]} & ORANGE, f"the count on {node_id} is not orange: {mark}"
    facts["tool:quote_refund"]["ended_here"] = 0
    facts["tool:get_trip_details"]["ended_here"] = None
    facts["service:pricing"]["ended_here"] = 11
    marks = new_page().open().ended_here()
    assert set(marks) == {"service:pricing"} and marks["service:pricing"]["text"] == "11"


def test_m_20_no_part_carries_a_verdict(standin, mp):
    # A part carries the verdicts of changes, each named, in its sheet. The map says no part "is worse".
    mp.open()
    for p in mp.parts():
        text = words(p["text"]).lower()
        assert not any(re.search(rf"\b{re.escape(w)}\b", text) for w in VERDICT_WORDS), f"{p['id']} carries a verdict word: {text!r}"
        assert "better" not in text and "regress" not in text
    assert "worse" not in mp.lead().lower()


# ---------------------------------------------------------------- M.21


KIND_WORDS = {"scenario": "scenario", "scenarios": "scenario", "agent": "agent", "agents": "agent", "tool": "tool", "tools": "tool",
              "service": "service", "services": "service", "model": "model", "models": "model", "prompt": "prompt", "prompts": "prompt",
              "job": "job", "jobs": "job", "channel": "channel", "channels": "channel", "memory": "memory", "memories": "memory",
              "index": "index", "indexes": "index"}


def lead_counts(lead: str) -> dict[str, int]:
    """Every count of a kind of node the lead gives, by the kind."""
    return {KIND_WORDS[word]: int(n) for n, word in re.findall(r"(\d+) ([a-z]+)", lead.lower()) if word in KIND_WORDS}


def test_m_21_the_leads_counts_equal_the_number_of_nodes_of_each_kind(standin, mp, new_page):
    mp.open()
    nodes = standin.world["map"]["nodes"]
    count = lambda kind: sum(1 for n in nodes if n["kind"] == kind)  # noqa: E731
    got = lead_counts(mp.lead())
    assert (got["scenario"], got["agent"], got["tool"], got["service"]) == (2, 1, 4, 2)
    for word, n in got.items():
        assert n == count(word), f"the lead says {n} {word}, the map has {count(word)}"
    W.with_node(standin.world, "service:ledger", "service", "ledger")
    W.with_node(standin.world, "agent:triage", "agent", "triage")
    W.without_node(standin.world, "tool:faq_lookup_tool")
    got = lead_counts(new_page().open().lead())
    assert (got["scenario"], got["agent"], got["tool"], got["service"]) == (2, 2, 3, 3)
    # Scenarios are counted from the map's nodes, so before any run there are still two.
    standin.first_run()
    assert lead_counts(new_page().open().lead())["scenario"] == 2


# ---------------------------------------------------------------- M.22


def positions(mp) -> dict:
    spots = {p["id"]: p["box"] for p in mp.parts()}
    spots.update({"scenario " + s["id"]: s["box"] for s in mp.scenarios()})
    return {k: tuple(round(v[c], 1) for c in "xywh") for k, v in spots.items()}


def test_m_22_the_same_map_gives_the_same_positions_on_two_loads(standin, mp, new_page):
    mp.open()
    first = positions(mp)
    mp.reload()
    assert positions(mp) == first
    assert positions(new_page().open()) == first
    assert len(set(first.values())) == len(first), "two things are drawn in the same place"


def test_m_22_parts_in_a_column_are_in_the_maps_own_order(standin, mp):
    # The sandbox's parts happen to be in name order; turn them round, so the map's order is no other order.
    nodes = standin.world["map"]["nodes"]
    standin.world["map"]["nodes"] = [n for n in nodes if n["kind"] not in ("tool", "service")] + \
        [n for n in reversed(nodes) if n["kind"] in ("tool", "service")]
    mp.open()
    by_id = {p["id"]: p for p in mp.parts()}
    for column, kind in (("tools", "tool"), ("services", "service")):
        order = [n["id"] for n in standin.world["map"]["nodes"] if n["kind"] == kind]
        ys = [by_id[i]["box"]["y"] for i in order]
        assert ys == sorted(ys) and len(set(ys)) == len(ys), f"the {column} column is not in the map's order"
