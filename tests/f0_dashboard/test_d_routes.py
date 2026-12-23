"""D.10 to D.15 and D.63: the routes."""

from __future__ import annotations

import pytest

import d_support as d
from d_support import BASE, ROUTES, S, SHOWS, SWAP, SWAP_RUN, Dash, Standin


# ---------------------------------------------------------------- D.10

def test_d_10_the_root_goes_to_the_one_systems_changes(dash: Dash, standin: Standin) -> None:
    """D.10: with one system, `/` ends on that system's Changes."""
    page = dash.open("/", ready="P1")
    assert d.path_of(page) == f"/{S}/changes"
    page.go_back()
    assert d.path_of(page) != "/", "the root stayed in the history, so Back returns to a redirect"


def test_d_10_the_root_goes_to_systems_with_two(dash: Dash, standin: Standin) -> None:
    """D.10: with more than one system, `/` ends on `/systems`, which lists both."""
    d.second_system(standin)
    page = dash.open("/", ready="P11")
    assert d.path_of(page) == "/systems" and d.state(page) == "systems"
    assert page.locator("[data-row]").evaluate_all("rows => rows.map(r => r.dataset.row)") == [S, "cs-returns"]


def test_d_10_the_root_goes_to_systems_with_none(dash: Dash, standin: Standin) -> None:
    """D.10: with no system, `/` ends on `/systems`, which says nothing is set up."""
    d.no_systems(standin)
    page = dash.open("/", ready="P11")
    assert d.path_of(page) == "/systems" and d.state(page) == "nothing-set-up"
    assert "nothing set up" in d.main_text(page).lower()


def test_d_10_a_systems_own_address_goes_to_its_changes(dash: Dash, standin: Standin) -> None:
    """D.10: `/{system}` ends on `/{system}/changes`."""
    page = dash.open(f"/{S}", ready="P1")
    assert d.path_of(page) == f"/{S}/changes"


# ---------------------------------------------------------------- D.11

@pytest.mark.parametrize("address", [f"/{S}/runs/{SWAP}", f"/{S}/runs/{SWAP_RUN}"], ids=["by-its-plan", "by-its-run"])
def test_d_11_a_done_comparison_runs_address_shows_its_change_with_the_receipt(dash: Dash, standin: Standin, address: str) -> None:
    """D.11: a `done` comparison run's `/runs/{run}` shows P2's content in place, with the
    one-line receipt and a link naming P2's own route. The address is kept. The verdict's badge
    and sentence are inside "How sure", which is opened here before they are read."""
    page = dash.open(address, ready="P2")
    assert d.path_of(page) == address and d.state(page) == "read"
    receipt = d.part(page, "receipt")
    assert receipt.count() == 1 and d.text_of(receipt)
    own = d.change_route(SWAP)
    assert own in [d.route_of(h) for h in receipt.locator("a").evaluate_all("as => as.map(a => a.getAttribute('href'))")]
    held = d.comparison(standin, SWAP)
    d.part(page, "how-sure").click()
    assert d.text_of(d.part(page, "badge", d.part(page, "verdict-line"))) == held["verdict"]
    assert d.text_of(d.part(page, "sentence", d.part(page, "verdict-line"))) == d.words(held["sentence"])


def test_d_11_a_changes_own_route_has_no_receipt(dash: Dash, standin: Standin) -> None:
    """D.11: P2's own route shows the same page without the receipt."""
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert d.part(page, "receipt").count() == 0


def test_d_11_a_done_baseline_runs_address_shows_the_baseline_with_the_receipt(dash: Dash, standin: Standin) -> None:
    """D.11: a `done` baseline run's `/runs/{run}` shows P5 in place, with the receipt and a
    link to P5's own route; P5's own route has no receipt."""
    page = dash.open(f"/{S}/runs/{BASE}", ready="P5")
    assert d.path_of(page) == f"/{S}/runs/{BASE}"
    receipt = d.part(page, "receipt")
    assert receipt.count() == 1
    assert ROUTES["P5"] in [d.route_of(h) for h in receipt.locator("a").evaluate_all("as => as.map(a => a.getAttribute('href'))")]
    page = dash.open(ROUTES["P5"], ready="P5")
    assert d.part(page, "receipt").count() == 0


# ---------------------------------------------------------------- D.12

def selected_tab(page: object) -> str:
    return d.text_of(page.locator('main [role="tab"][aria-selected="true"]').first)


def test_d_12_tab_on_a_change_is_in_the_address_both_ways(dash: Dash, standin: Standin) -> None:
    """D.12: `tab` selects P2's tab; choosing a tab puts it in the address; a reload keeps it."""
    page = dash.open(d.change_route(SWAP) + "?tab=code", ready="P2")
    assert selected_tab(page) == "Code"
    page.get_by_role("tab", name="Run", exact=True).click()
    page.wait_for_function("() => new URLSearchParams(location.search).get('tab') === 'run'")
    assert selected_tab(page) == "Run"
    page.reload()
    dash.ready("P2")
    assert selected_tab(page) == "Run" and d.query_of(page)["tab"] == "run"
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert selected_tab(page) == "Scenarios", "Scenarios is the default tab"


def test_d_12_scenario_on_a_change_opens_that_rows_funnel(dash: Dash, standin: Standin) -> None:
    """D.12: `scenario` opens that row's funnel on P2; opening another row puts it in the address."""
    page = dash.open(d.change_route(SWAP) + "?scenario=refund-partial", ready="P2")
    row = page.locator('[data-row="refund-partial"]')
    assert row.locator("[aria-expanded]").first.get_attribute("aria-expanded") == "true"
    assert page.locator('[data-piece="funnel-sheet"]').count() == 1
    assert page.locator('[data-row="order-status"] [aria-expanded]').first.get_attribute("aria-expanded") == "false"
    page.locator('[data-row="order-status"] [aria-expanded]').first.click()
    page.wait_for_function("() => new URLSearchParams(location.search).get('scenario') === 'order-status'")
    page.reload()
    dash.ready("P2")
    assert page.locator('[data-row="order-status"] [aria-expanded]').first.get_attribute("aria-expanded") == "true"


def test_d_12_tab_on_a_conversation_is_in_the_address_both_ways(dash: Dash, standin: Standin) -> None:
    """D.12: `tab` selects P8's tab, and choosing one puts it in the address."""
    page = dash.open(ROUTES["P8"] + "?tab=timeline", ready="P8")
    assert selected_tab(page) == "Timeline" and d.part(page, "timeline").count() == 1
    page.get_by_role("tab", name="Transcript").click()
    page.wait_for_function("() => new URLSearchParams(location.search).get('tab') === 'transcript'")
    page.get_by_role("tab", name="Timeline").click()
    page.wait_for_function("() => new URLSearchParams(location.search).get('tab') === 'timeline'")
    page.reload()
    dash.ready("P8")
    assert selected_tab(page) == "Timeline"
    page = dash.open(ROUTES["P8"], ready="P8")
    assert selected_tab(page) == "Transcript", "Transcript is the default tab"


def test_d_12_view_and_part_on_the_map_are_in_the_address_both_ways(dash: Dash, standin: Standin) -> None:
    """D.12: `view` selects the map's view and `part` the selected part; choosing either in the
    page puts it in the address."""
    page = dash.open(ROUTES["P9"] + "?view=changes", ready="P9")
    assert selected_tab(page) == "Where it changes"
    page.get_by_role("tab", name="Structure").click()
    page.wait_for_function("() => (new URLSearchParams(location.search).get('view') || 'structure') === 'structure'")
    page = dash.open(ROUTES["P9"] + f"?part={d.PART}", ready="P9")
    sheet = page.locator("[data-sheet]")
    assert sheet.count() == 1 and d.PART_NAME in d.text_of(sheet)
    assert page.locator(f'[data-map] [data-part="{d.PART}"]').get_attribute("data-selected") == "true"
    page = dash.open(ROUTES["P9"], ready="P9")
    assert page.locator("[data-sheet]").count() == 0 and selected_tab(page) == "Structure"
    other = next(n for n in standin.get(f"/systems/{S}/map")["map"]["nodes"] if n["kind"] == "agent")
    page.locator(f'[data-map] [data-part="{other["id"]}"]').click()
    page.wait_for_function("(id) => new URLSearchParams(location.search).get('part') === id", arg=other["id"])
    page.reload()
    dash.ready("P9")
    assert other["name"] in d.text_of(page.locator("[data-sheet]"))


def test_d_12_change_on_a_scenario_selects_the_change_it_reads(dash: Dash, standin: Standin) -> None:
    """D.12: `change` on P7 names the change whose funnel is read (the latest by default), and
    choosing a change in the page puts its number in the address."""
    dash.open(ROUTES["P7"], ready="P7")
    asked = {r.path for r in standin.calls("O37")}
    assert asked == {f"/comparisons/{SWAP}/where"}, f"by default the latest change is read: {asked}"
    mark = standin.mark()
    page = dash.open(ROUTES["P7"] + "?change=9", ready="P7")
    assert {r.path for r in standin.calls("O37", since=mark)} == {f"/comparisons/{d.WORSE}/where"}
    assert page.locator(f'[data-row="{d.WORSE}"]').get_attribute("aria-current") == "true"
    page.locator(f'[data-row="{S}-compare-8"]').get_by_role("button").or_(page.locator(f'[data-row="{S}-compare-8"] a[href*="change=8"]')).first.click()
    page.wait_for_function("() => new URLSearchParams(location.search).get('change') === '8'")
    assert d.page_id(page) == "P7"


# ---------------------------------------------------------------- D.13

@pytest.mark.parametrize("address", ["/no/such/place", f"/{S}/nonsense", f"/{S}/changes/12/extra", "/systems/extra"])
def test_d_13_an_unknown_path_says_no_page_at_this_address(dash: Dash, standin: Standin, address: str) -> None:
    """D.13: an unknown path shows "no page at this address" and a link to Changes. It is never
    a blank page."""
    page = dash.open(address, ready="none")
    assert d.path_of(page) == address
    assert "no page at this address" in d.main_text(page).lower()
    links = {d.text_of(a): d.route_of(a.get_attribute("href")) for a in page.locator("main a[href]").all()}
    assert links.get("Changes") == f"/{S}/changes", links


# ---------------------------------------------------------------- D.14

NOTHING_BEHIND = [
    ("a-change-that-left-the-10", d.change_route(d.GONE), "P2",
     "This change is not on this machine. The lab keeps the 10 most recent changes measured here. This one is older, or was measured on another machine.",
     "See the changes that are here", f"/{S}/changes"),
    ("a-change-never-here", f"/{S}/changes/999", "P2",
     "This change is not on this machine. The lab keeps the 10 most recent changes measured here. This one is older, or was measured on another machine.",
     "See the changes that are here", f"/{S}/changes"),
    ("a-plan", f"/{S}/runs/{S}-compare-999", "P4",
     "No plan with this name on this machine. A plan that is never approved expires after 24 hours. A plan made on another machine is not here.",
     "See the runs that are here", f"/{S}/runs"),
    ("a-scenario", f"/{S}/scenarios/no-such-scenario", "P7", "not in the scenario set", "Open Scenarios", f"/{S}/scenarios"),
    ("a-conversation", d.conversation_route(seed=999), "P8", "This run has no conversation with that seed on this machine",
     "Open its run", f"/{S}/runs/{SWAP_RUN}"),
]


@pytest.mark.parametrize("address,shown,sentence,action,leads", [c[1:] for c in NOTHING_BEHIND], ids=[c[0] for c in NOTHING_BEHIND])
def test_d_14_an_address_with_nothing_behind_it_says_so_and_has_its_one_action(
        dash: Dash, standin: Standin, address: str, shown: str, sentence: str, action: str, leads: str) -> None:
    """D.14: an address whose thing is not here shows the page's sentence for its kind
    and its one action, which goes to the list that kind lives in."""
    page = dash.open(address, ready=shown)
    assert d.state(page) == "not-here" and d.path_of(page) == address
    empty = d.part(page, "empty")
    assert sentence in d.text_of(empty)
    one = d.primary(page)
    assert one.count() == 1 and d.text_of(one) == action and d.route_of(one.get_attribute("href")) == leads
    if shown == "P7":
        assert "poisson.toml" in d.text_of(empty), "the file that sets the scenario set is named"
    if shown == "P8":
        others = {d.text_of(a): d.route_of(a.get_attribute("href")) for a in empty.locator("a[href]").all()}
        assert others.get("See the runs that are here") == f"/{S}/runs", others
    assert not d.numbers_in(d.text_of(d.part(page, "band"))) if d.part(page, "band").count() else True


def test_d_14_a_part_that_is_not_on_the_map_shows_the_map_and_one_line(dash: Dash, standin: Standin) -> None:
    """D.14: an address naming a part the map does not have shows the map as it is and one
    line, and offers no action for it."""
    page = dash.open(ROUTES["P9"] + "?part=rebook_flight", ready="P9")
    assert d.state(page) == "map"
    assert "No part of that name is on the map." in d.main_text(page)
    nodes = [n for n in standin.get(f"/systems/{S}/map")["map"]["nodes"] if n["kind"] != "scenario"]
    drawn = page.locator("[data-map] [data-part]").evaluate_all("ps => ps.map(p => [p.dataset.part, p.textContent])")
    assert sorted(i for i, _ in drawn) == sorted(n["id"] for n in nodes), "the map is not shown as it is"
    assert all(next(n["name"] for n in nodes if n["id"] == i) in text for i, text in drawn)
    assert page.locator("[data-sheet]").count() == 0 and d.primary(page).count() == 0
    assert standin.calls("O19") == [], "a part that is not on the map was asked about"


# ---------------------------------------------------------------- D.15

def test_d_15_a_plans_approve_address_shows_that_plan(dash: Dash, standin: Standin) -> None:
    """D.15: `approve_with.url` of a plan, opened with a session, shows that plan on P4."""
    plan = d.planned(standin)
    address = plan["approve_with"]["url"].replace("{origin}", "")
    assert address == d.run_route(plan["name"])
    page = dash.open(address, ready="P4")
    assert d.state(page) == "planned"
    assert plan["name"].removeprefix(S + "-") in d.text_of(d.part(page, "title"))
    assert d.text_of(d.primary(page)) == "Start"
    assert [r.path for r in standin.calls("O22")] and all(r.path == f"/plans/{plan['name']}" for r in standin.calls("O22"))


def test_d_15_a_plan_made_through_o20_opens_at_the_address_it_was_given(dash: Dash, standin: Standin) -> None:
    """D.15: the address the page goes to after planning is the one the call returned."""
    page = dash.open(ROUTES["P1"], ready="P1")
    page.get_by_role("button", name="Run simulation").or_(page.get_by_role("link", name="Run simulation")).first.click()
    dash.ready("P4")
    made = standin.calls("O20")[0].json
    assert page.url == made["approve_with"]["url"]


# ---------------------------------------------------------------- D.63

@pytest.mark.parametrize("page_id", list(ROUTES))
def test_d_63_a_plain_link_with_no_session_shows_the_terminal_page_then_its_own(dash: Dash, standin: Standin, page_id: str) -> None:
    """D.63: a route opened with no session cookie and no code shows the "opens from your
    terminal" page, keeps the address and is given no data. Once a session exists in that
    browser, the same address shows its own page on reload."""
    context = dash.new_context(session=False)
    page = dash.new_page(context)
    route = ROUTES[page_id]
    page.goto(dash.origin + route)
    standin.settle()
    assert d.OPENS_FROM_TERMINAL in d.whole_text(page)
    assert d.path_of(page) == route
    assert [r for r in standin.calls() if r.status == 200 and r.call not in ("O1", "O2")] == [], "data was given without a session"
    assert d.S not in d.whole_text(page).replace(route, "") and page.locator("[data-row], [data-chip]").count() == 0
    other = dash.new_page(context)
    other.goto(f"{dash.origin}/?code={standin.code()}")       # any coded link, opened in the same browser
    dash.ready(None, other)
    assert "code=" not in other.url
    page.reload()
    dash.ready(SHOWS[page_id], page)
    assert d.path_of(page) == route and d.page_id(page) == SHOWS[page_id]
    assert d.OPENS_FROM_TERMINAL not in d.whole_text(page)
