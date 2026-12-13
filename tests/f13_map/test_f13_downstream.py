"""M.23 to M.31: a click on a part, and on a scenario.

In a browser engine, against the stand-in API. O19's envelope is the real library's, as it
printed it for each part of the downstream sandbox.
"""

from __future__ import annotations

import copy
import re
import urllib.parse

import pytest

import f13_standin as W
from f13_page import KEEPS_TEN, NONE_HERE, words

pytestmark = pytest.mark.page

VERDICT_WORDS = ("safer", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed", "worse")
PRICING = "service:pricing"


def o19_bodies(standin) -> list[dict]:
    return [s.json for s in standin.got("O19")]


def lit_by_the_walk(world: dict, selected: str, env: dict) -> dict[str, set]:
    """What stays lit: the selected part, every part the walk's `downstream` names, every
    scenario the walk says is reached, and the edges between lit things."""
    lit_parts = {selected} | {d["node"] for d in env["walk"]["downstream"]}
    lit_scen = {s["scenario"] for s in env["walk"]["scenarios"] if s["outcome"] == "reached"}
    ids = lit_parts | {f"scenario:{s}" for s in lit_scen}
    own = {(e["dependent"], e["dependency"]) for e in world["map"]["edges"]}
    scen = {(s["id"], part) for s in W.scenarios(world) for part in W.reaches(world, s["name"])}
    return {"parts": lit_parts, "scenarios": lit_scen, "edges": {e for e in own | scen if e[0] in ids and e[1] in ids}}


# ---------------------------------------------------------------- M.23


def test_m_23_a_click_sends_one_o19_with_ask_node_and_the_parts_name_and_puts_part_in_the_address(standin, mp):
    mp.open()
    assert standin.got("O19") == []
    mp.click_part(PRICING)
    bodies = o19_bodies(standin)
    assert len(bodies) == 1, bodies
    assert {k: v for k, v in bodies[0].items() if k != "brief"} == {"ask": "node", "node": "pricing"}
    assert bodies[0].get("brief") in (None, False), "the brief form has no walk to light the map from"
    assert mp.query.get("part") == [PRICING]
    assert mp.path == f"/{standin.fx.system}/map"
    selected = [p["id"] for p in mp.parts() if p["selected"] == "true"]
    assert selected == [PRICING]


def test_m_23_a_reload_shows_the_same_selection(standin, mp, new_page):
    mp.open()
    mp.click_part(PRICING)
    lit, sheet = mp.lit(), mp.sheet_text()
    address = mp.page.url
    standin.forget()
    mp.reload()
    assert [p["id"] for p in mp.parts() if p["selected"] == "true"] == [PRICING]
    assert mp.sheet_open() and mp.lit() == lit and mp.sheet_text() == sheet
    assert len(o19_bodies(standin)) == 1
    # And the address alone is enough, in a browser that never clicked.
    fresh = new_page()
    fresh.page.goto(address)
    fresh.page.wait_for_selector("[data-sheet]", state="visible")
    fresh.settle()
    assert [p["id"] for p in fresh.parts() if p["selected"] == "true"] == [PRICING] and fresh.lit() == lit


def test_m_23_clear_deselects_and_the_address_loses_part(standin, mp):
    mp.open(part=PRICING, wait="[data-sheet]")
    mp.control("Clear").click()
    mp.settle()
    assert "part" not in mp.query
    assert not mp.sheet_open()
    assert all(p["selected"] != "true" and p["lit"] is None for p in mp.parts())
    assert all(e["lit"] is None for e in mp.edges()) and all(s["lit"] is None for s in mp.scenarios())


# ---------------------------------------------------------------- M.24


@pytest.mark.parametrize("name, node_id", [("pricing", "service:pricing"), ("agent-model", "model:agent-model"),
                                           ("faq_lookup_tool", "tool:faq_lookup_tool"), ("issue_compensation", "tool:issue_compensation")])
def test_m_24_the_lit_parts_and_scenarios_are_exactly_those_the_walk_names(standin, mp, name, node_id):
    mp.open()
    assert all(p["lit"] is None for p in mp.parts()), "something is lit or dimmed before anything is selected"
    mp.click_part(node_id)
    want = lit_by_the_walk(standin.world, node_id, W.envelope(name))
    assert mp.lit() == want
    every = {"parts": {p["id"] for p in mp.parts()}, "scenarios": {s["id"] for s in mp.scenarios()},
             "edges": {(e["from"], e["to"]) for e in mp.edges()}}
    assert mp.dimmed() == {k: every[k] - want[k] for k in every}, "what is not lit is not dimmed"


def test_m_24_what_is_dimmed_is_drawn_fainter(standin, mp):
    mp.open()
    mp.click_part(PRICING)
    look = lambda sel: mp.page.eval_on_selector(sel, "e => { const s = getComputedStyle(e); return s.opacity + '|' + s.color + '|' + s.fill + '|' + s.stroke + '|' + s.filter; }")  # noqa: E731
    assert look('[data-part="service:pricing"]') != look('[data-part="service:booking"]'), "a dimmed part looks like a lit one"


# ---------------------------------------------------------------- M.25


def altered(name: str, change) -> object:
    def answer(body: dict) -> dict:
        env = W.envelope(body.get("node") or name)
        change(env)
        return env

    return answer


def test_m_25_the_three_lines_are_separate_with_the_envelopes_own_counts_zero_included(standin, mp):
    mp.open()
    mp.click_part(PRICING)
    counts = W.envelope("pricing")["counts"]
    assert (counts["scenarios"]["not_seen"], counts["scenarios"]["unknown"], counts["not_on_map"]) == (0, 0, 0)
    for line, label in (("not-seen", "Not seen in recorded runs"), ("unknown", "Unknown"), ("not-on-map", "Not on the map")):
        text = mp.line(line)
        assert text is not None, f"the sheet has no {label!r} line"
        assert label in text and re.findall(r"\d+", text)[:1] == ["0"], text
    order = mp.line_order()
    assert order.index("reaches") < order.index("not-seen") < order.index("unknown") < order.index("not-on-map")


def test_m_25_each_line_follows_its_own_count(standin, mp):
    def change(env: dict) -> None:
        env["counts"]["scenarios"].update(not_seen=3, unknown=5)
        env["counts"]["not_on_map"] = 7

    standin.world["downstream"] = altered("pricing", change)
    mp.open()
    mp.click_part(PRICING)
    lines = {name: mp.line(name) for name in ("not-seen", "unknown", "not-on-map")}
    assert "3" in re.findall(r"\d+", lines["not-seen"]) and "Not seen in recorded runs" in lines["not-seen"]
    assert "5" in re.findall(r"\d+", lines["unknown"]) and "Unknown" in lines["unknown"]
    assert "7" in re.findall(r"\d+", lines["not-on-map"]) and "Not on the map" in lines["not-on-map"]
    # Three lines, not one: none holds another's label or another's count.
    assert "Unknown" not in lines["not-seen"] and "Not on the map" not in lines["not-seen"] and "Not on the map" not in lines["unknown"]
    assert "5" not in re.findall(r"\d+", lines["not-seen"]) and "7" not in re.findall(r"\d+", lines["unknown"])
    # And no line holds a sum of two or of all three.
    for text in lines.values():
        assert not {"8", "10", "12", "15"} & set(re.findall(r"\d+", text)), text


def test_m_25_a_line_is_absent_only_when_the_envelope_does_not_carry_its_list(standin, mp):
    def change(env: dict) -> None:
        del env["walk"]["not_on_map"]
        del env["counts"]["not_on_map"]

    standin.world["downstream"] = altered("pricing", change)
    mp.open()
    mp.click_part(PRICING)
    assert mp.line("not-on-map") is None
    assert mp.line("not-seen") is not None and mp.line("unknown") is not None


def test_m_25_unknown_is_never_worded_as_nothing(standin, mp):
    def change(env: dict) -> None:
        env["counts"]["unmatched_no_node"] = 2
        env["counts"]["unmatched_paths"] = 2
        env["counts"]["scenarios"].update(reached=0, unknown=2)
        for s in env["walk"]["scenarios"]:
            s.update(outcome="unknown", reason="unmatched_path", reaching=0)

    standin.world["downstream"] = altered("pricing", change)
    mp.open()
    mp.click_part(PRICING)
    said = mp.everything().lower()
    assert "nothing" not in said and "reaches no " not in said and "no scenarios" not in said
    assert "2" in re.findall(r"\d+", mp.line("unknown"))


def test_m_25_the_reaches_line_is_worded_from_the_envelopes_counts(standin, mp):
    mp.open()
    mp.click_part("model:agent-model")
    line = mp.line("reaches")
    assert line.startswith("Reaches") and "1 agent" in line and "2 tools" in line and "2 of 2 scenarios" in line
    # Each scenario reached is named with its recorded-run count.
    sheet = mp.sheet_text()
    for s in W.envelope("agent-model")["walk"]["scenarios"]:
        assert s["scenario"] in sheet and str(s["runs"]) in re.findall(r"\d+", sheet)
    # What it is, and where it is declared.
    what = mp.line("what")
    assert "agent-model" in what and "model" in what and "python-backend/airline/agents.py:49" in what


def test_m_25_the_counts_are_the_envelopes_not_the_pages(standin, mp):
    # The envelope says more than the walk's own lists would add up to: the page shows what it says.
    def change(env: dict) -> None:
        env["counts"]["reaches"].update(tool=6, agent=3)
        env["counts"]["scenarios"].update(reached=1, total=9)

    standin.world["downstream"] = altered("pricing", change)
    mp.open()
    mp.click_part(PRICING)
    line = mp.line("reaches")
    assert "6 tools" in line and "3 agents" in line and "1 of 9 scenarios" in line


# ---------------------------------------------------------------- M.26


def items(mp) -> list[dict]:
    return mp._all('[data-sheet] [data-line="changes-here"] [data-change]', """{name: e.getAttribute('data-change'), text: e.innerText,
        links: [...e.querySelectorAll('a[href]')].map(a => new URL(a.getAttribute('href'), location.href).pathname)}""")


def test_m_26_changes_here_lists_the_parts_changes_as_chips_with_verdict_and_touched_or_reached(standin, mp):
    mp.open()
    mp.click_part(PRICING)
    line = mp.line("changes-here")
    assert "Changes here, measured on this machine" in line
    want = standin.world["facts"][PRICING]["changes"]
    got = items(mp)
    assert [i["name"] for i in got] == [c["name"] for c in want], "not the part's changes, or not newest first"
    for item, c in zip(got, want):
        n = c["name"].rsplit("-", 1)[1]
        assert item["links"] == [f"/{standin.fx.system}/changes/{n}"], "a change chip does not link to its change's page"
        text = words(item["text"]).lower()
        assert c["verdict"] in text and c["how"] in text, (c, text)
        assert ("touched" in text) != ("reached" in text)
        assert [w for w in VERDICT_WORDS if re.search(rf"\b{re.escape(w)}\b", text)] == [c["verdict"]]
    assert mp.line("keeps-ten") == KEEPS_TEN
    order = mp.line_order()
    assert order.index("changes-here") < order.index("keeps-ten")
    assert NONE_HERE not in mp.sheet_text()


def test_m_26_a_change_that_is_not_read_carries_no_verdict_word(standin, mp):
    mp.open()
    mp.click_part("agent:cs-agents")
    not_read = next(i for i in items(mp) if i["name"] == "cs-agents-compare-10")
    text = words(not_read["text"]).lower()
    assert "touched" in text and not any(re.search(rf"\b{re.escape(w)}\b", text) for w in VERDICT_WORDS)
    assert "better" not in text


def test_m_26_with_an_empty_list_it_says_none_of_the_changes_measured_on_this_machine(standin, mp):
    mp.open()
    mp.click_part("service:booking")
    assert standin.world["facts"]["service:booking"]["changes"] == []
    assert NONE_HERE in mp.line("changes-here")
    assert items(mp) == []
    assert mp.line("keeps-ten") == KEEPS_TEN
    said = mp.sheet_text().lower()
    assert "never changed" not in said and "never been changed" not in said


def test_m_26_the_sheet_follows_the_field(standin, mp):
    standin.world["facts"]["service:booking"]["changes"] = [W.change(8, "safer", "reached")]
    mp.open()
    mp.click_part("service:booking")
    got = items(mp)
    assert [i["name"] for i in got] == ["cs-agents-compare-8"] and "safer" in got[0]["text"].lower() and "reached" in got[0]["text"].lower()


@pytest.mark.parametrize("node_id, value, said", [("agent:cs-agents", True, "changed since the baseline"),
                                                   ("service:pricing", False, "not changed since the baseline"),
                                                   ("service:booking", None, "not known")])
def test_m_26_changed_since_the_baseline_is_said_in_words(standin, mp, node_id, value, said):
    assert standin.world["facts"][node_id]["changed_since_baseline"] is value
    mp.open()
    mp.click_part(node_id)
    line = mp.line("changed-since").lower()
    assert said in line
    if value is True:
        assert "not changed" not in line and "not known" not in line
    if value is None:
        assert "not in this checkout's repo" in line     # booking is declared in another repo (O18's `checkout.here`)


def test_m_26_the_command_it_ran_is_o19s_ran_with_copy(standin, mp):
    mp.open()
    mp.click_part(PRICING)
    ran = W.RAN.format(name="pricing")
    assert ran in mp.line("ran")
    assert mp.sheet.get_by_role("button", name=re.compile(r"^\s*Copy")).count() >= 1
    assert mp.line("how") is not None
    assert mp.line_order()[-2:] == ["how", "ran"] or mp.line_order().index("how") < mp.line_order().index("ran")


# ---------------------------------------------------------------- M.27


def test_m_27_plan_a_run_from_here_sends_o20_with_from_node_and_opens_p4_and_starts_nothing(standin, mp):
    mp.open()
    mp.click_part(PRICING)
    assert standin.got("O20") == [], "a plan was made before the button was pressed"
    assert not mp.has_control("Run a baseline first")
    mp.control("Plan a run from here").click()
    mp.page.wait_for_url(re.compile(r"/runs/"), timeout=10_000)
    mp.settle()
    sent = standin.got("O20")
    assert len(sent) == 1
    body = sent[0].json
    assert body["kind"] == "compare" and body["from_node"] == "pricing"
    plan = "cs-agents-compare-13"
    assert mp.path == f"/{standin.fx.system}/runs/{plan}"
    assert standin.got("O24") == [] and standin.got("O23") == [], "the plan was started, or made twice"
    assert [s.method for s in standin.requests if s.method not in ("GET", "POST")] == []
    assert {s.call.id for s in standin.requests if s.call is not None and s.method == "POST"} <= {"O19", "O20"}


def test_m_27_with_no_baseline_the_button_reads_run_a_baseline_first_and_the_plan_is_a_baseline(standin, mp):
    standin.world["baseline"] = False
    for entry in standin.world["facts"].values():
        entry["changed_since_baseline"] = None
    mp.open()
    mp.click_part(PRICING)
    assert not mp.has_control("Plan a run from here")
    mp.control("Run a baseline first").click()
    mp.page.wait_for_url(re.compile(r"/runs/"), timeout=10_000)
    mp.settle()
    sent = standin.got("O20")
    assert len(sent) == 1 and sent[0].json["kind"] == "baseline"
    assert mp.path == f"/{standin.fx.system}/runs/cs-agents-base-13"
    assert standin.got("O24") == []


def test_m_27_with_no_baseline_the_sheet_says_why_changed_is_not_known(standin, mp):
    standin.world["baseline"] = False
    for entry in standin.world["facts"].values():
        entry["changed_since_baseline"] = None
    mp.open()
    mp.click_part("agent:cs-agents")
    line = mp.line("changed-since").lower()
    assert "not known" in line and "no baseline" in line


def test_m_27_the_plan_button_is_the_sheets_one_primary_action(standin, mp):
    mp.open()
    mp.click_part(PRICING)
    primary = mp.page.locator("[data-primary]")
    assert primary.count() == 1 and words(primary.first.inner_text()) == "Plan a run from here"


# ---------------------------------------------------------------- M.28


@pytest.mark.parametrize("reason", sorted(W.REFUSED))
def test_m_28_a_refused_o19_shows_the_fixed_sentence_in_the_sheet_and_the_map_is_unchanged(standin, mp, reason):
    standin.world["downstream"] = ("refused", reason)
    mp.open()
    parts, edges = mp.parts(), mp.edges()
    mp.part(PRICING).click()
    mp.page.wait_for_selector("[data-sheet]", state="visible")
    mp.settle()
    assert W.REFUSED[reason] in mp.sheet_text()
    strip = lambda things: [{k: v for k, v in t.items() if k not in ("lit", "selected")} for t in things]  # noqa: E731
    assert strip(mp.parts()) == strip(parts) and strip(mp.edges()) == strip(edges), "the map changed"
    assert mp.dimmed() == {"parts": set(), "scenarios": set(), "edges": set()}, "a refusal dimmed the map as if it reached nothing"
    assert mp.line("reaches") is None and mp.line("not-seen") is None
    said = mp.everything().lower()
    assert "reaches nothing" not in said and "reaches 0" not in said and "nothing" not in said
    assert not mp.has_control("Plan a run from here") or mp.control("Plan a run from here").is_disabled()


# ---------------------------------------------------------------- M.29


def test_m_29_with_no_run_recorded_the_sheet_says_how_often_is_unknown_and_scenarios_read_not_yet_run(standin, mp):
    standin.first_run()
    mp.open()
    for s in mp.scenarios():
        assert "not yet run" in words(s["text"]).lower(), s["id"]
    mp.click_part(PRICING)
    sheet = mp.sheet_text().lower()
    assert "how often" in sheet and re.search(r"no run (has been |is |was )?recorded", sheet)
    assert re.search(r"\b(unknown|not known)\b", sheet)
    env = W.envelope("pricing", "no_runs")
    assert env["counts"]["scenarios"]["unknown"] == 2 and "2" in re.findall(r"\d+", mp.line("unknown"))
    assert "nothing" not in mp.everything().lower()
    assert mp.lit()["scenarios"] == set()
    assert mp.ended_here() == {}


def test_m_29_a_scenario_reached_with_no_run_recorded_is_given_no_count(standin, mp):
    standin.first_run()
    mp.open()
    mp.click_part("agent:cs-agents")
    env = W.envelope("cs-agents", "no_runs")
    assert [(s["outcome"], s["runs"]) for s in env["walk"]["scenarios"]] == [("reached", 0), ("reached", 0)]
    sheet = mp.sheet_text().lower()
    assert "0 of 0" not in sheet and not re.search(r"\b0 (recorded )?runs?\b", sheet), "no run recorded is drawn as a count of 0"
    assert "how often" in sheet and re.search(r"no run (has been |is |was )?recorded", sheet)


def test_m_29_with_runs_recorded_no_scenario_reads_not_yet_run(standin, mp):
    mp.open()
    assert "not yet run" not in mp.text().lower()


# ---------------------------------------------------------------- M.30


def test_m_30_a_click_on_a_scenario_shows_its_sheet_with_open_the_scenario_and_its_own_plan(standin, mp):
    mp.open()
    mp.click_scenario("refund_request")
    assert mp.query.get("scenario") == ["refund_request"] and "part" not in mp.query
    assert standin.got("O19") == [], "a scenario is not asked of O19"
    sheet = mp.sheet_text()
    row = next(r for r in standin.world["map"]["scenarios"] if r["scenario"] == "refund_request")
    for node_id in W.reaches(standin.world, "refund_request"):
        assert standin._name(node_id) in sheet, f"the sheet does not name {node_id}"
    assert str(row["runs"]) in re.findall(r"\d+", sheet)
    link = mp.sheet.get_by_role("link", name=re.compile(r"^\s*Open the scenario\s*$"))
    assert urllib.parse.urlsplit(link.get_attribute("href")).path == f"/{standin.fx.system}/scenarios/refund_request"
    mp.control("Plan a run for this scenario").click()
    mp.page.wait_for_url(re.compile(r"/runs/"), timeout=10_000)
    mp.settle()
    sent = standin.got("O20")
    assert len(sent) == 1
    body = sent[0].json
    assert body["scenarios"] == ["refund_request"] and not body.get("from_node")
    assert standin.got("O24") == []


def test_m_30_a_scenario_with_no_recorded_run_reads_not_yet_run(standin, mp):
    standin.first_run()
    mp.open()
    mp.click_scenario("refund_request")
    assert "not yet run" in mp.sheet_text().lower()
    assert standin.got("O19") == []


def test_m_30_the_address_selects_the_scenario(standin, mp):
    mp.open(scenario="flight_cancellation", wait="[data-sheet]")
    assert [s["id"] for s in mp.scenarios() if s["selected"] == "true"] == ["flight_cancellation"]
    assert "flight_cancellation" in mp.sheet_text() and standin.got("O19") == []


# ---------------------------------------------------------------- M.31


def test_m_31_o19_is_sent_only_on_a_click_or_an_address_that_names_a_part(standin, mp, new_page):
    mp.open()
    mp.view("Where it changes")
    mp.view("Structure")
    mp.click_scenario("refund_request")
    mp.control("Clear").click()
    mp.part(PRICING).hover()
    mp.settle()
    assert standin.got("O19") == []
    named = new_page().open(part="tool:quote_refund", wait="[data-sheet]")
    bodies = o19_bodies(standin)
    assert len(bodies) == 1 and bodies[0]["node"] == "quote_refund" and bodies[0]["ask"] == "node"
    assert [p["id"] for p in named.parts() if p["selected"] == "true"] == ["tool:quote_refund"]
    # Switching the view with a part selected asks nothing again.
    named.view("Where it changes")
    named.view("Structure")
    assert len(o19_bodies(standin)) == 1 and named.sheet_open()


def test_m_31_the_page_follows_o19_where_it_disagrees_with_the_maps_edges(standin, mp):
    # The stand-in's walk reaches a part the map joins to nothing, and leaves out the tool the
    # map joins to the selected service. A page that walks `map.edges` lights the tool.
    def change(env: dict) -> None:
        env["walk"]["downstream"] = [{**copy.deepcopy(env["walk"]["downstream"][0]), "node": n}
                                     for n in ("service:pricing", "model:customer-model")]
        env["walk"]["path"] = []
        for s in env["walk"]["scenarios"]:
            if s["scenario"] == "refund_request":
                s.update(outcome="not_seen", reaching=0)
        env["counts"]["scenarios"].update(reached=1, not_seen=1)

    standin.world["downstream"] = altered("pricing", change)
    mp.open()
    mp.click_part(PRICING)
    lit = mp.lit()
    assert lit["parts"] == {"service:pricing", "model:customer-model"}
    assert "tool:quote_refund" in mp.dimmed()["parts"]
    assert lit["scenarios"] == {"flight_cancellation"}
    assert ("tool:quote_refund", "service:pricing") not in lit["edges"]


def test_m_31_an_edge_the_map_gains_lights_nothing_the_walk_does_not_name(standin, mp):
    W.with_edge(standin.world, "service:booking", "service:pricing")
    W.with_edge(standin.world, "agent:cs-agents", "service:pricing")
    mp.open()
    mp.click_part(PRICING)
    assert mp.lit()["parts"] == {"service:pricing", "tool:quote_refund"}
