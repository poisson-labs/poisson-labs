"""D.26 to D.34: what every page shares."""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

import pytest

import d_support as d
from d_support import BASE, ROUTES, S, SWAP, SWAP_RUN, WORSE, Dash, Standin

TABS = ["changes", "runs", "scenarios", "map", "setup"]
TAB_NAMES = ["Changes", "Runs", "Scenarios", "System map", "Setup"]

PAID = {"P2": "A printable memo for this change.", "P10": "One setup the team shares."}
#: Changes' line for the history across machines, whose call is reserved: on no page of a system.
HISTORY = "Every change from every machine and pull request, over 30 days."
#: Lines for features whose calls the contract reserves: no served file holds them.
RESERVED_WORDS = ["History of this part", "history of changes", "hosted compute", "one pull request for you",
                  "failing step over the last 30 days", "who changed each last", "moved this system before",
                  "a teammate can open", "share link"]


def tabs(page: Any) -> list[dict]:
    return page.locator('[data-piece="tabs"] a[data-tab]').evaluate_all(
        """as => as.map(a => { const c = a.querySelector('[data-tab-count]'); const copy = a.cloneNode(true);
              copy.querySelectorAll('[data-tab-count], [data-running-dot]').forEach(e => e.remove());
              return {tab: a.dataset.tab, name: copy.textContent.replace(/\\s+/g, ' ').trim(), href: a.getAttribute('href'),
                      count: c ? c.textContent.trim() : null, tone: c ? c.dataset.tone || null : null,
                      current: a.getAttribute('aria-current'), dot: !!a.querySelector('[data-running-dot]')}; })""")


# ---------------------------------------------------------------- D.26

def test_d_26_the_five_tabs_are_in_order_with_their_counts(dash: Dash, standin: Standin) -> None:
    """D.26: five tabs in the order Changes, Runs, Scenarios, System map, Setup, each leading
    to its route, with the counts of the lists behind them."""
    page = dash.open(ROUTES["P1"], ready="P1")
    got = tabs(page)
    assert [t["tab"] for t in got] == TABS and [t["name"] for t in got] == TAB_NAMES
    assert [d.route_of(t["href"]) for t in got] == [ROUTES[p] for p in ("P1", "P3", "P6", "P9", "P10")]
    assert [t["current"] for t in got] == ["page", None, None, None, None]
    counts = {t["tab"]: t["count"] for t in got}
    assert counts["changes"] == str(len(standin.lists[f"/systems/{S}/comparisons"]["items"]))
    assert len(page.locator("main [data-row]:not([data-kind='baseline'])").all()) == int(counts["changes"])
    page = dash.open(ROUTES["P3"], ready="P3")
    assert tabs(page)[1]["count"] == str(page.locator("main [data-row]").count()) and tabs(page)[1]["current"] == "page"
    page = dash.open(ROUTES["P6"], ready="P6")
    assert tabs(page)[2]["count"] == str(page.locator("main [data-row]").count())
    assert page.locator("main [data-row]").count() == len(standin.get(f"/systems/{S}/setup")["parsed"]["scenarios"]["ids"])


def test_d_26_setup_has_no_count_when_behind_is_not_known(dash: Dash, standin: Standin) -> None:
    """D.26: with `behind: null`, the Setup tab shows no count."""
    assert standin.get(f"/systems/{S}/setup")["behind"] is None
    page = dash.open(ROUTES["P1"], ready="P1")
    assert tabs(page)[4]["count"] is None


@pytest.mark.scene("behind")
def test_d_26_setups_count_is_orange_when_behind(dash: Dash, standin: Standin) -> None:
    """D.26: with changes pending, the Setup tab's count is `behind`, in the worse colour."""
    page = dash.open(ROUTES["P1"], ready="P1")
    setup = tabs(page)[4]
    assert setup["count"] == str(standin.get(f"/systems/{S}/setup")["behind"]) == "2" and setup["tone"] == "worse"
    count = page.locator('[data-tab="setup"] [data-tab-count]')
    worse = {d.TOKENS["light"]["worse"], d.TOKENS["light"]["worse-tint"]}
    assert {d.colour(count), d.colour(count, "background-color")} & worse, "the count is not in the worse colour"
    other = page.locator('[data-tab="changes"] [data-tab-count]')
    assert other.get_attribute("data-tone") != "worse" and d.colour(other) != d.TOKENS["light"]["worse"]


@pytest.mark.scene("behind")
def test_d_26_setups_count_is_not_orange_when_nothing_is_pending(dash: Dash, standin: Standin) -> None:
    """D.26: with `behind: 0` the count is not orange."""
    standin.lists[f"/systems/{S}/setup/changes"]["items"].clear()
    standin.get(f"/systems/{S}/setup")["behind"] = 0
    d.everywhere(standin, S, lambda record: record.update(setup_behind=0) if "setup_behind" in record else None)
    page = dash.open(ROUTES["P1"], ready="P1")
    assert tabs(page)[4]["tone"] != "worse"


@pytest.mark.parametrize("status,dot", [("running", True), ("queued", True), ("done", False), ("stopped", False), ("failed", False)])
def test_d_26_the_runs_dot_shows_only_while_a_job_is_running_or_queued(dash: Dash, standin: Standin, status: str, dot: bool) -> None:
    """D.26: the Runs tab's dot shows while O25 lists a `running` or `queued` job of the system,
    and at no other time."""
    page = dash.open(ROUTES["P6"], ready="P6")
    assert tabs(page)[1]["dot"] is False, "the dot shows with no job running"
    d.job_for(standin, d.planned(standin), status)
    page = dash.open(ROUTES["P6"], ready="P6")
    assert tabs(page)[1]["dot"] is dot
    assert any(r.query.get("system") == [S] for r in standin.calls("O25"))


# ---------------------------------------------------------------- D.27

def test_d_27_a_running_job_is_asked_for_every_two_seconds_and_no_faster(dash: Dash, standin: Standin) -> None:
    """D.27: while a job runs, its page asks O26 every 2 seconds, and no more often."""
    job = d.job_for(standin, d.planned(standin), "running")
    page = dash.open(d.run_route(job["name"]), ready="P4")
    assert d.state(page) == "running"
    page.clock.pause_at(standin.now.replace(second=30))
    standin.settle()
    mark = standin.mark()
    dash.tick(20)
    polls = [r for r in standin.calls("O26", since=mark) if r.path == f"/jobs/{job['name']}"]
    assert 8 <= len(polls) <= 10, f"{len(polls)} polls of O26 in 20 seconds"
    health = standin.calls("O1", since=mark)
    assert 3 <= len(health) <= 5, f"{len(health)} liveness checks in 20 seconds"


def test_d_27_with_no_job_running_only_the_liveness_check_is_on_a_timer(dash: Dash, standin: Standin) -> None:
    """D.27: with no job running, a page sends nothing on a timer but `/health`, every 5 seconds."""
    for page_id in ("P1", "P2", "P3", "P7", "P10"):
        page = dash.open(ROUTES[page_id], ready=d.SHOWS[page_id], scheme="light")     # a context, and so a clock, of its own
        page.clock.pause_at(standin.now.replace(second=30))
        standin.settle()
        mark = standin.mark()
        dash.tick(30)
        sent = standin.calls(since=mark)
        assert {r.call for r in sent} == {"O1"}, f"{page_id} sent {sorted({r.call or r.target for r in sent})} on a timer"
        assert 5 <= len(sent) <= 7, f"{page_id}: {len(sent)} liveness checks in 30 seconds"


def test_d_27_polling_ends_when_the_job_ends(dash: Dash, standin: Standin) -> None:
    """D.27: once the job is no longer running or queued, O26 is asked no more."""
    job = d.job_for(standin, d.planned(standin), "running")
    page = dash.open(d.run_route(job["name"]), ready="P4")
    page.clock.pause_at(standin.now.replace(second=30))
    dash.tick(4)
    job.update(status="stopped", stop_reason="person", ended_at="2026-11-16T12:00:40Z")
    dash.tick(6)
    assert d.state(page) == "stopped"
    mark = standin.mark()
    dash.tick(12)
    assert standin.calls("O26", since=mark) == []


# ---------------------------------------------------------------- D.28

def _capped(standin: Standin) -> str:
    def change(body: dict, seen: Any) -> None:
        body.update(verdict=None, sentence=None, stopped="cap", prove=None)

    standin.alter("GET", f"/comparisons/{SWAP}", change)
    return d.change_route(SWAP)


def _planned(standin: Standin) -> str:
    return d.run_route(d.planned(standin)["name"])


def _running(standin: Standin) -> str:
    return d.run_route(d.job_for(standin, d.planned(standin), "running")["name"])


def _no_baseline(standin: Standin) -> str:
    d.no_baseline(standin)
    return ROUTES["P1"]


def _nothing_measured(standin: Standin) -> str:
    d.no_comparisons(standin)
    return ROUTES["P1"]


#: (what, how the stand-in is set, the page shown, the primary action's words or None for "none").
PRIMARY = [
    ("changes-measured", lambda s: ROUTES["P1"], "P1", "Run simulation"),
    ("changes-nothing-measured", _nothing_measured, "P1", "Run simulation"),
    ("changes-no-baseline", _no_baseline, "P1", "Run baseline"),
    ("a-change-worse", lambda s: d.change_route(WORSE), "P2", "See where it fails"),
    ("a-change-too-small", lambda s: d.change_route(d.TOO_SMALL), "P2", "Plan a larger run"),
    ("a-change-stopped-by-the-cap", _capped, "P2", "Plan the rest"),
    ("runs", lambda s: ROUTES["P3"], "P3", "Run simulation"),
    ("a-plan", _planned, "P4", "Start"),
    ("a-running-run", _running, "P4", None),
    ("the-baseline", lambda s: ROUTES["P5"], "P5", "Back to changes"),
    ("a-scenario", lambda s: ROUTES["P7"], "P7", "Open a failing conversation"),
    ("a-conversation", lambda s: ROUTES["P8"], "P8", "Next failing conversation"),
    ("the-map-with-a-part", lambda s: ROUTES["P9"] + f"?part={d.PART}", "P9", "Plan a run from here"),
    ("poisson-cloud", lambda s: ROUTES["P12"], "P12", "Open the Poisson Cloud page"),
]


@pytest.mark.parametrize("setup,shown,words", [c[1:] for c in PRIMARY], ids=[c[0] for c in PRIMARY])
def test_d_28_each_page_has_its_one_primary_action(dash: Dash, standin: Standin, setup: Any, shown: str, words: str | None) -> None:
    """D.28: a page in a state has the one primary action named for that state, and no second
    one. A state with none named (a run while it is running) has none."""
    page = dash.open(setup(standin), ready=shown)
    one = d.primary(page)
    if words is None:
        assert one.count() == 0, f"a primary action where the state has none: {one.all_inner_texts()}"
        return
    assert one.count() == 1, f"{one.count()} primary actions: {one.all_inner_texts()}"
    assert d.text_of(one) == words
    assert one.evaluate("e => e.tagName") in ("BUTTON", "A")


@pytest.mark.scene("behind")
def test_d_28_only_the_first_waiting_accept_is_primary(dash: Dash, standin: Standin) -> None:
    """D.28: on Setup, behind, the primary action is Accept on the first waiting change only."""
    changes = [c["id"] for c in standin.lists[f"/systems/{S}/setup/changes"]["items"]]
    page = dash.open(ROUTES["P10"], ready="P10")
    one = d.primary(page)
    assert one.count() == 1 and d.text_of(one) == "Accept"
    assert one.evaluate("e => e.closest('[data-setup-change]').dataset.setupChange") == changes[0]
    assert page.locator(f'[data-setup-change="{changes[1]}"]').get_by_role("button", name="Accept", exact=True).count() == 1


def test_d_28_no_page_has_two_primary_actions(dash: Dash, standin: Standin) -> None:
    """D.28: across the twelve routes and their tabs, no page has more than one primary action."""
    for address in [*ROUTES.values(), ROUTES["P2"] + "?tab=code", ROUTES["P2"] + "?tab=run", ROUTES["P8"] + "?tab=timeline",
                    ROUTES["P9"] + "?view=changes", d.change_route(d.NOT_READ)]:
        page = dash.open(address)
        assert d.primary(page).count() <= 1, f"{address}: {d.primary(page).all_inner_texts()}"


# ---------------------------------------------------------------- D.29

CHIP_ROUTES = {
    "change": re.compile(rf"^/{S}/changes/\d+$"),
    "run": re.compile(rf"^/{S}/(runs|baselines)/[a-z0-9-]+$"),
    "scenario": re.compile(rf"^/{S}/scenarios/[a-z0-9-]+$"),
    "part": re.compile(rf"^/{S}/map\?(.*&)?part=[^&]+"),
    "conversation": re.compile(rf"^/{S}/runs/[a-z0-9-]+/conversations/[a-z0-9-]+(:|%3A)\d+$|^/{S}/runs/[a-z0-9-]+/conversations/row_[a-z0-9]+$"),
}


def test_d_29_every_chip_has_its_kinds_icon_and_leads_to_its_things_route(dash: Dash, standin: Standin) -> None:
    """D.29: every chip of a kind has that kind's icon and a text name, and a chip that is a
    link leads to the route for the thing it names."""
    seen: dict[str, int] = {}
    for address in [*ROUTES.values(), ROUTES["P9"] + f"?part={d.PART}", d.change_route(WORSE)]:
        page = dash.open(address)
        for chip in d.chips(page):
            seen[chip["kind"]] = seen.get(chip["kind"], 0) + 1
            assert chip["kind"] in CHIP_ROUTES, chip
            assert chip["icon"] == chip["kind"], f"{address}: the chip {chip['name']!r} has the icon {chip['icon']!r}"
            assert chip["name"] and chip["title"], f"{address}: a chip with no name or no words for its kind: {chip}"
            if chip["link"]:
                assert not chip["muted"]
                assert CHIP_ROUTES[chip["kind"]].match(d.route_of(chip["href"])), f"{address}: {chip['name']!r} leads to {chip['href']!r}"
            else:
                assert chip["muted"] and chip["tag"] != "A" or chip["href"] is None
    assert set(seen) == set(CHIP_ROUTES), f"a kind of chip was never seen: {seen}"


def test_d_29_a_chip_leads_to_the_thing_it_names(dash: Dash, standin: Standin) -> None:
    """D.29: on a change, the run's chip leads to that run, the baseline's to the baseline's
    page, each scenario's to that scenario, each part's to that part on the map."""
    page = dash.open(d.change_route(SWAP), ready="P2")
    held = d.comparison(standin, SWAP)
    got = {(c["kind"], d.route_of(c["href"])) for c in d.chips(page, scope="main") if c["link"]}
    assert ("run", f"/{S}/baselines/{BASE}") in got
    assert ("run", f"/{S}/runs/{held['runs']['after']['name']}") in got or ("run", f"/{S}/runs/{SWAP}") in got
    ran = {i["scenario"] for i in standin.lists[f"/comparisons/{SWAP}/rows"]["items"]}
    assert len(ran) == held["tested"]["scenarios"]
    for scenario in ran:
        assert ("scenario", f"/{S}/scenarios/{scenario}") in got
    parts = {urllib.parse.parse_qs(r.split("?", 1)[1])["part"][0] for k, r in got if k == "part"}
    on_map = standin.get(f"/systems/{S}/map")
    assert parts == {i for i, node in on_map["nodes"].items() if any(c["name"] == SWAP for c in node["changes"])}, \
        f"a part's chip leads to the map with that part's node id: {parts}"


def test_d_29_a_change_that_has_left_the_10_is_a_muted_chip_and_no_link(dash: Dash, standin: Standin) -> None:
    """D.29: a change an older run still points at, and which is no longer among the 10,
    is named as a muted chip that is not a link."""
    page = dash.open(ROUTES["P3"], ready="P3")
    row = page.locator(f'[data-row="{S}-arm-2"], [data-row="{d.GONE}"]').first
    old = [c for c in d.chips(page, "change", "main") if c["name"] in ("#2", "#1")]
    assert {c["name"] for c in old} == {"#1", "#2"}, d.chips(page, "change", "main")
    for chip in old:
        assert chip["muted"] and not chip["link"] and chip["tag"] != "A" and chip["icon"] == "change"
    assert "#2" in d.text_of(row)
    live = [c for c in d.chips(page, "change", "main") if c["name"] == "#12"]
    assert live and all(c["link"] and not c["muted"] for c in live)
    muted = page.locator('main [data-chip="change"][data-muted]').first
    assert d.colour(muted) == d.TOKENS["light"]["muted"]


# ---------------------------------------------------------------- D.30

def names(page: Any, kind: str, scope: str = "main") -> set[str]:
    return {c["name"] for c in d.chips(page, kind, scope)}


def leads(page: Any, kind: str, scope: str = "main") -> set[str]:
    return {d.route_of(c["href"]) for c in d.chips(page, kind, scope) if c["link"]}


def test_d_30_a_change_and_its_run_name_each_other(dash: Dash, standin: Standin) -> None:
    """D.30: a change names its run, and Runs names that run's change; a row of Changes names
    its run."""
    run = d.comparison(standin, SWAP)["runs"]["after"]["name"]
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert leads(page, "run") & {f"/{S}/runs/{run}", f"/{S}/runs/{SWAP}"}
    page = dash.open(ROUTES["P3"], ready="P3")
    row = page.locator(f'[data-row="{run}"], [data-row="{SWAP}"]').first
    assert d.change_route(SWAP) in {d.route_of(a.get_attribute("href")) for a in row.locator('a[data-chip="change"]').all()}
    page = dash.open(ROUTES["P1"], ready="P1")
    row = page.locator(f'[data-row="{SWAP}"]')
    assert {d.route_of(a.get_attribute("href")) for a in row.locator('a[data-chip="run"]').all()} & {f"/{S}/runs/{run}", f"/{S}/runs/{SWAP}"}


def test_d_30_a_change_and_the_baseline_name_each_other(dash: Dash, standin: Standin) -> None:
    """D.30: a change names the baseline run it was measured against, and the baseline's page
    names every change measured against it (O31's `comparisons`)."""
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert ROUTES["P5"] in leads(page, "run")
    page = dash.open(ROUTES["P5"], ready="P5")
    measured = standin.get(f"/systems/{S}/baseline")["comparisons"]
    assert leads(page, "change") == {d.change_route(name) for name in measured} and len(measured) == 10
    page = dash.open(ROUTES["P1"], ready="P1")
    assert page.locator(f'main [data-row="{BASE}"][data-kind="baseline"]').count() == 1
    rows = page.locator("main [data-row]").evaluate_all("rs => rs.map(r => r.dataset.row)")
    assert rows.index(BASE) > rows.index(f"{S}-compare-3"), "the baseline's row sits under the changes measured against it"


def test_d_30_a_change_and_its_parts_name_each_other(dash: Dash, standin: Standin) -> None:
    """D.30: a change names each part it touched or reached (O18's `changes`), and each of those
    parts' sheets names the change."""
    held = standin.get(f"/systems/{S}/map")
    by_id = {n["id"]: n["name"] for n in held["map"]["nodes"]}
    changes = {i: {d.change_route(c["name"]) for c in node["changes"]} for i, node in held["nodes"].items() if not i.startswith("scenario:")}
    touched = {part for part, routes in changes.items() if d.change_route(SWAP) in routes}
    assert touched and touched != set(changes) and any(not routes for routes in changes.values())
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert names(page, "part") == {by_id[i] for i in touched}
    for part, routes in sorted(changes.items()):
        page = dash.open(ROUTES["P9"] + "?part=" + part, ready="P9")
        assert leads(page, "change", '[data-sheet]') == routes, f"{by_id[part]}'s sheet does not name the changes O18 gives it"
        held_here = page.locator("[data-sheet] [data-change]").evaluate_all("cs => cs.map(c => c.dataset.change)")
        assert sorted(held_here) == sorted(c["name"] for c in held["nodes"][part]["changes"])


def test_d_30_a_change_and_its_scenarios_name_each_other(dash: Dash, standin: Standin) -> None:
    """D.30: a change names each scenario, and a scenario's page names every listed change."""
    held = d.comparison(standin, SWAP)
    page = dash.open(d.change_route(SWAP), ready="P2")
    ran = {i["scenario"] for i in standin.lists[f"/comparisons/{SWAP}/rows"]["items"]}
    assert leads(page, "scenario") >= {f"/{S}/scenarios/{s}" for s in ran} and len(ran) == held["tested"]["scenarios"]
    page = dash.open(ROUTES["P7"], ready="P7")
    listed = {d.change_route(c["name"]) for c in standin.lists[f"/systems/{S}/comparisons"]["items"]}
    assert leads(page, "change") == listed


def test_d_30_a_run_names_its_change_or_the_baseline(dash: Dash, standin: Standin) -> None:
    """D.30: every row of Runs names its change or the baseline; a plan's page names the parts
    it will touch."""
    page = dash.open(ROUTES["P3"], ready="P3")
    for run in (f"{S}-arm-9", f"{S}-arm-12"):
        row = page.locator(f'[data-row="{run}"], [data-row="{run.replace("arm", "compare")}"]').first
        assert row.locator('[data-chip="change"]').count() >= 1, f"{run}'s row names no change"
    base = page.locator(f'[data-row="{BASE}"]')
    assert ROUTES["P5"] in {d.route_of(a.get_attribute("href")) for a in base.locator("a[href]").all()}
    plan = d.planned(standin)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    assert names(page, "part"), "a plan's page names no part it will touch"


def test_d_30_a_conversation_names_its_change_run_and_scenario_and_they_lead_to_it(dash: Dash, standin: Standin) -> None:
    """D.30: a conversation names its change, its run and its scenario; the change and the
    scenario each lead to the conversation."""
    page = dash.open(ROUTES["P8"], ready="P8")
    assert d.change_route(SWAP) in leads(page, "change")
    assert leads(page, "run") & {f"/{S}/runs/{SWAP_RUN}", f"/{S}/runs/{SWAP}"}
    assert f"/{S}/scenarios/{d.SCENARIO}" in leads(page, "scenario")
    here = {ROUTES["P8"], ROUTES["P8"].replace(":", "%3A")}
    for address in (d.change_route(SWAP), ROUTES["P7"]):
        page = dash.open(address)
        hrefs = {d.route_of(h).split("?")[0] for h in page.locator("main a[href]").evaluate_all("as => as.map(a => a.getAttribute('href'))")}
        assert hrefs & here, f"{address} does not lead to the conversation"


def test_d_30_a_scenario_names_the_parts_on_its_path(dash: Dash, standin: Standin) -> None:
    """D.30: a scenario's page names the parts on its path, as the map gives them."""
    held = standin.get(f"/systems/{S}/map")["map"]
    by_id = {n["id"]: n["name"] for n in held["nodes"]}
    row = next(s for s in held["scenarios"] if s["scenario"] == d.SCENARIO)
    reaches = {by_id[i] for reach in row["reaches"] for i in reach["nodes"]}
    assert reaches
    page = dash.open(ROUTES["P7"], ready="P7")
    assert names(page, "part") >= reaches


# ---------------------------------------------------------------- D.31

def set_started(standin: Standin, value: Any, made_by: str | None = "dashboard") -> None:
    """Give the model swap's run, comparison and job this `started`, and its plan this maker."""
    for name in (SWAP, SWAP_RUN):
        d.everywhere(standin, name, lambda record: record.update(started=d.clone(value)) if "started" in record else None)
    d.everywhere(standin, SWAP, lambda record: record.update(made_by=made_by) if "made_by" in record else None)


STARTED = [
    ("the-dashboard", d.started("dashboard"), "dashboard", r"^You · Start$"),
    ("the-chat", d.started("chat"), "chat", r"^You · y in the terminal$"),
    ("the-command", d.started("cli"), "cli", r"^You · y in the terminal$"),
    ("a-coding-agents-plan", d.started("dashboard"), "mcp", r"^(?!You\b).+ · plan, you approved$"),
    ("the-github-action", d.started("action", by_id="action", trigger="ci"), "action", r"^GitHub action · pull request$"),
    ("the-scheduler", d.started(None, by_id="scheduler", trigger="cron"), None, r"^Scheduler$"),
    ("the-change-runner", d.started("runner", by_id="runner", trigger="change"), None, r"^Change runner$"),
    ("a-named-person", d.started("dashboard", name="Dana"), "dashboard", r"^Dana · Start$"),
    ("an-unknown-client", d.started("telepathy"), "telepathy", r"^unknown$"),
    ("an-unknown-trigger", d.started("dashboard", trigger="moonphase"), "dashboard", r"\bunknown\b"),
]


@pytest.mark.parametrize("value,made_by,reads", [c[1:] for c in STARTED], ids=[c[0] for c in STARTED])
def test_d_31_started_by_reads_as_the_table_says(dash: Dash, standin: Standin, value: dict, made_by: str | None, reads: str) -> None:
    """D.31: "Started by" is worded from `started` as the table above says, row by row."""
    set_started(standin, value, made_by)
    page = dash.open(d.change_route(SWAP), ready="P2")
    shown = d.text_of(d.part(page, "value", d.fact(page, "started-by")))
    assert re.search(reads, shown), f"started by reads {shown!r}"
    page = dash.open(ROUTES["P1"], ready="P1")
    assert re.search(reads.strip("^$"), d.text_of(page.locator(f'[data-row="{SWAP}"]')))


@pytest.mark.parametrize("page_id", ["P1", "P2", "P3", "P4", "P5", "P8"])
def test_d_31_a_null_started_reads_not_recorded_with_its_title(dash: Dash, standin: Standin, page_id: str) -> None:
    """D.31: `started: null` reads "not recorded" in muted type with the title saying
    why, on each of the six pages that show it. "You" never appears for it."""
    page = dash.open(ROUTES[page_id], ready=d.SHOWS[page_id])
    if page_id in ("P1", "P3"):
        place = page.locator(f'main [data-row="{SWAP}"], main [data-row="{SWAP_RUN}"]').first
    else:
        place = d.fact(page, "started-by")
    assert place.count() == 1
    assert "not recorded" in d.text_of(place) and "You" not in d.text_of(place)
    said = place.locator(f'[title="{d.NOT_RECORDED_TITLE}"]')
    assert said.count() >= 1, "the words carry no title saying why"
    assert d.text_of(said.first) == "not recorded" and d.colour(said.first) == d.TOKENS["light"]["muted"]
    assert not re.search(r"\bYou\b", d.main_text(page)), "a run nobody recorded the start of reads You somewhere"


def test_d_31_a_plan_a_coding_agent_made_reads_so_before_it_is_approved(dash: Dash, standin: Standin) -> None:
    """D.31: before approval, on Runs and on the plan's own page, a plan made through the MCP
    server reads "<coding agent> · plan"."""
    plan = d.planned(standin, made_by="mcp")
    for address, place in ((d.run_route(plan["name"]), None), (ROUTES["P3"], plan["name"])):
        page = dash.open(address)
        where = d.fact(page, "planned-by") if place is None else page.locator(f'[data-row="{place}"]')
        shown = d.text_of(where)
        assert re.search(r"(?<!You) · plan\b", shown) and "you approved" not in shown, f"{address}: {shown!r}"
        assert not re.search(r"\bYou · plan\b", shown)


# ---------------------------------------------------------------- D.32

@pytest.mark.parametrize("address,page_id", [(ROUTES["P2"], "P2"), (ROUTES["P2"] + "?tab=code", "P2"),
                                             (ROUTES["P2"] + "?tab=run", "P2"), ("up-to-date", "P10")])
def test_d_32_the_paid_line_is_on_a_change_and_setup_once(dash: Dash, standin: Standin, address: str, page_id: str) -> None:
    """D.32: P2 (under whichever tab is open) and P10 each have exactly one paid line, with its
    own phrase and one link to Poisson Cloud. Changes has none: its line would be
    the history across machines, a feature whose call is reserved, and a reserved call is on no
    page (`test_d_32_changes_has_no_paid_line_in_any_state`)."""
    if address == "up-to-date":
        standin.get(f"/systems/{S}/setup").update(behind=0, checked_at="2026-11-16T11:56:00Z")
        d.everywhere(standin, S, lambda record: record.update(setup_behind=0) if "setup_behind" in record else None)
        address = ROUTES["P10"]
    page = dash.open(address, ready=page_id)
    line = d.part(page, "paid-line")
    assert line.count() == 1
    text = d.text_of(line)
    assert "poisson cloud" in text.lower() and PAID[page_id] in text
    assert [d.route_of(a.get_attribute("href")).split("?")[0] for a in line.locator("a[href]").all()] == ["/cloud"]


@pytest.mark.scene("behind")
def test_d_32_setup_has_its_paid_line_when_behind_too(dash: Dash, standin: Standin) -> None:
    """D.32: Setup has the one paid line behind as well as up to date."""
    page = dash.open(ROUTES["P10"], ready="P10")
    assert d.state(page) == "behind" and d.part(page, "paid-line").count() == 1
    assert PAID["P10"] in d.text_of(d.part(page, "paid-line"))


@pytest.mark.parametrize("state", ["measured", "nothing-measured", "no-baseline"])
def test_d_32_changes_has_no_paid_line_in_any_state(dash: Dash, standin: Standin, state: str) -> None:
    """D.32: Changes shows no paid line with changes measured, with a
    baseline and nothing measured, or with no baseline, and names Poisson Cloud nowhere in the
    page: the history across machines is a call the contract reserves."""
    if state == "nothing-measured":
        d.no_comparisons(standin)
    elif state == "no-baseline":
        d.no_baseline(standin)
    page = dash.open(ROUTES["P1"], ready="P1")
    assert d.state(page) == state
    assert d.part(page, "paid-line").count() == 0
    text = d.main_text(page)
    assert HISTORY not in text and "over 30 days" not in text and "poisson cloud" not in text.lower()


def test_d_32_no_other_page_has_a_paid_line(dash: Dash, standin: Standin) -> None:
    """D.32: P1, P3 to P9, P11 and P12 have no paid line, nor does a change whose run was stopped
    by the cap; and no page has two."""
    plan = d.planned(standin)
    for address in [ROUTES[p] for p in ("P1", "P3", "P5", "P6", "P7", "P8", "P9", "P11", "P12")] + [
            d.run_route(plan["name"]), ROUTES["P9"] + f"?part={d.PART}", ROUTES["P8"] + "?tab=timeline"]:
        page = dash.open(address)
        assert d.part(page, "paid-line").count() == 0, f"{address} has a paid line"
        assert "poisson cloud" not in d.main_text(page).lower() or address == ROUTES["P12"]
    page = dash.open(_capped(standin), ready="P2")
    assert d.state(page) == "capped" and d.part(page, "paid-line").count() == 0


def test_d_32_no_served_file_holds_a_reserved_features_line() -> None:
    """D.32: no served file holds the words of a line for a feature whose call the
    contract reserves."""
    for served, text in d.text_files().items():
        flat = d.words(text).lower().replace("’", "'")
        for words in RESERVED_WORDS:
            assert words.lower() not in flat, f"{served} holds {words!r}"


# ---------------------------------------------------------------- D.33

@pytest.mark.parametrize("page_id", ["P1", "P2", "P8", "P11", "P12"])
def test_d_33_the_footer_says_what_the_page_reads_with_o4s_versions(dash: Dash, standin: Standin, page_id: str) -> None:
    """D.33: the footer says "this page reads local files and makes no calls to Poisson", with
    the address and the versions O4 gives, and a link to Poisson Cloud's page."""
    def change(body: dict, seen: Any) -> None:
        body["backend"]["version"] = "9.8.7"
        for tool in body["tools"]:
            if tool["name"] == "graph":
                tool["version"] = "6.5.4"

    standin.alter("GET", "/doctor", change)
    page = dash.open(ROUTES[page_id], ready=d.SHOWS[page_id])
    footer = d.text_of(d.part(page, "footer"))
    assert d.FOOTER_SENTENCE in footer
    assert f"localhost:{standin.port}" in footer
    assert "9.8.7" in footer and "6.5.4" in footer, "the versions are not O4's"
    assert "/cloud" in [d.route_of(a.get_attribute("href")) for a in d.part(page, "footer").locator("a[href]").all()]


@pytest.mark.scene("worded")
def test_d_33_the_footer_names_o4s_wording_model(dash: Dash, standin: Standin) -> None:
    """D.33: the footer names the wording model O4 gives."""
    model = standin.get("/doctor")["wording"]["model"]
    page = dash.open(ROUTES["P1"], ready="P1")
    assert model in d.text_of(d.part(page, "footer"))


def test_d_33_with_no_wording_model_the_footer_names_none(dash: Dash, standin: Standin) -> None:
    """D.33: with `wording: null` the footer names no model."""
    assert standin.get("/doctor")["wording"] is None
    page = dash.open(ROUTES["P1"], ready="P1")
    assert "standin-wording-model" not in d.text_of(d.part(page, "footer")) and "null" not in d.text_of(d.part(page, "footer"))


# ---------------------------------------------------------------- D.34

def test_d_34_poisson_cloud_makes_no_call_of_its_own(dash: Dash, standin: Standin) -> None:
    """D.34: P12 makes no call of its own: nothing but what the top bar and the footer read on
    every page (O6, O4, O25, the contract and the liveness check), and nothing that is not `GET`."""
    page = dash.open(ROUTES["P12"], ready="P12")
    dash.tick(6)
    assert d.state(page) == "signed-out"
    made = {r.call for r in standin.calls()}
    assert made <= {"O1", "O2", "O4", "O6", "O7", "O25"}, f"Poisson Cloud called {sorted(made)}"
    assert all(r.method == "GET" for r in standin.calls())


def test_d_34_poisson_cloud_shows_only_what_works_there_today(dash: Dash, standin: Standin) -> None:
    """D.34: P12 has rows only for live features, says signing in sends nothing from this
    machine, and names nothing whose call is reserved."""
    page = dash.open(ROUTES["P12"] + f"?system={S}", ready="P12")
    text = d.main_text(page)
    assert "Signing in sends nothing from this machine" in text
    assert "this page makes no call to Poisson" in text
    assert "poisson login" not in text and "in the terminal" not in text, "P12 names a command 0.1.0 does not have"
    flat = text.lower().replace("’", "'")
    for words in RESERVED_WORDS + ["part history", "moved before", "over the last 30 days", "opened for you"]:
        assert words.lower() not in flat, f"Poisson Cloud names {words!r}"
    for live in ("over 30 days", "printable memo", "One setup the team shares", "hosted report", "drift"):
        assert live.lower() in flat, f"the live feature {live!r} has no row"
    rows = {d.route_of(a.get_attribute("href")) for a in page.locator("main a[href]").all()}
    assert {ROUTES["P1"], ROUTES["P10"]} <= rows, "with `system`, the rows link back to that system's pages"


def test_d_34_poisson_clouds_two_actions(dash: Dash, standin: Standin) -> None:
    """D.34: P12's two actions are the link "Open the Poisson Cloud page" to
    https://poissonlabs.ai/platform/, and the email link to work@poissonlabs.ai with the subject
    "Poisson Cloud access". There is no Copy `poisson login`: 0.1.0 has no such command."""
    page = dash.open(ROUTES["P12"], ready="P12")
    one = d.primary(page)
    assert one.count() == 1 and one.evaluate("e => e.tagName") == "A" and one.get_attribute("data-copy") is None
    assert d.text_of(one) == "Open the Poisson Cloud page" and one.get_attribute("href") == d.CLOUD_PAGE
    assert "poisson login" not in d.whole_text(page)
    mail = page.locator('main a[href^="mailto:"]')
    assert mail.count() == 1 and d.text_of(mail) == "Ask for access"
    parts = urllib.parse.urlsplit(mail.get_attribute("href"))
    assert parts.path == "work@poissonlabs.ai" and urllib.parse.parse_qs(parts.query) == {"subject": ["Poisson Cloud access"]}
    actions = page.locator("main button, main a[href]").evaluate_all("es => es.filter(e => !e.closest('table, [data-row]')).map(e => e.textContent.trim())")
    assert len(actions) == 2, f"Poisson Cloud offers more than its two actions: {actions}"


def test_d_34_with_nothing_set_up_the_rows_are_not_linked(dash: Dash, standin: Standin) -> None:
    """D.34: with nothing set up, P12's rows are not links."""
    d.no_systems(standin)
    page = dash.open(ROUTES["P12"], ready="P12")
    assert d.state(page) == "nothing-set-up"
    assert page.locator("main table a[href], main [data-row] a[href]").count() == 0
