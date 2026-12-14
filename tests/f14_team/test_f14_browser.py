"""The browser lane: the dashboard behind the gate in real browser engines, through Playwright
on this machine (TC.41, TC.45's pages).

The gate, the relay and F0 run in this process (`f14_support.Team`). Each browser context has its
own cookie jar and trusts the made certificate only by `ignore_https_errors` (close to
a click-through, not the same; the real warning is checked by hand, TC.71). A laptop's pages are
F0's own, opened straight on its loopback with its own session, for the same files.

`playwright` 1.65.2 with its Chromium, Firefox and WebKit must be installed for that Python.
"""

from __future__ import annotations

import re
import time
from typing import Any

import f14_support as s
import pytest

#: Put in every page before its own scripts: a count of the page's calls still waiting on an
#: answer. A page draws `main` from its first calls, and its top bar's counts and some of a
#: table's cells from calls of their own that come back later.
CALLS = """(() => { let waiting = 0; const fetch = window.fetch.bind(window);
                     window.__f14Waiting = () => waiting;
                     window.fetch = (...args) => { waiting += 1; return fetch(...args).finally(() => { waiting -= 1; }); }; })()"""
#: A page is drawn when `main` holds a page that is not loading and no call of the page waits.
READY = """() => { const m = document.querySelector('main[data-page]');
                   return !!m && !!m.dataset.state && m.dataset.state !== 'loading'
                          && typeof window.__f14Waiting === 'function' && window.__f14Waiting() === 0; }"""
#: How long a page may take to be drawn on a loaded machine.
DRAWN_MS = 60_000
#: A drawn page's text must stay the same for this long, read every `STEP_MS`.
STILL_MS, STEP_MS = 1_000, 250


@pytest.fixture
def browsers() -> Any:
    """`browsers(engine)` gives a launched browser. Playwright starts on the first call, inside the
    test, so the fixture itself never fails."""
    held: dict[str, Any] = {}
    play: list[Any] = []

    def get(engine: str = "chromium") -> Any:
        if not play:
            from playwright.sync_api import sync_playwright
            play.append(sync_playwright().start())
        if engine not in held:
            held[engine] = getattr(play[0], engine).launch()
        return held[engine]

    yield get
    for b in held.values():
        b.close()
    if play:
        play[0].stop()


def context_for(browser: Any, team: s.Team, **options: Any) -> Any:
    """A browser context with its own cookie jar whose clock starts at the lab's time and then
    runs: the contract fixture's F0 lives on 2026-11-16, and a page judges a plan's 24 hours by
    its own clock."""
    context = browser.new_context(ignore_https_errors=True, **options)
    context.add_init_script(CALLS)
    context.clock.install(time=team.clock())
    context.clock.resume()
    return context


def sign_in(page: Any, team: s.Team, route: str = f"/{s.SYSTEM}/changes") -> None:
    page.goto(team.origin + route)
    page.wait_for_url(re.compile(r"/_team/login"))
    page.fill("input[name=passphrase]", s.PASSPHRASE)
    page.click("button[type=submit], input[type=submit]")
    page.wait_for_url(re.compile(re.escape(route) + r"$"))


def ready(page: Any, timeout: float = DRAWN_MS) -> None:
    """Wait until the page is drawn (`READY`) and its text has stayed the same for `STILL_MS`
    with no call waiting, so that what a test reads is the page's last word. A page that never
    stops changing within `timeout` (one that polls a running job) is read as it is then."""
    page.wait_for_function(READY, timeout=timeout)
    deadline = time.monotonic() + timeout / 1000
    text, still = page.inner_text("body"), 0
    while still < STILL_MS and time.monotonic() < deadline:
        page.wait_for_timeout(STEP_MS)
        now = page.inner_text("body")
        still = still + STEP_MS if now == text and page.evaluate(READY) else 0
        text = now


@pytest.mark.parametrize("engine", s.playwright_engines())
def test_r5_the_session_cookie_is_kept_and_sent_back_over_the_made_certificate(teams: Any, browsers: Any, engine: str) -> None:
    team = teams()
    context = context_for(browsers(engine), team)
    try:
        page = context.new_page()
        sign_in(page, team)
        held = [c for c in context.cookies() if c["name"] == s.COOKIE]
        assert len(held) == 1, context.cookies()
        assert held[0]["secure"] and held[0]["httpOnly"] and held[0]["sameSite"] == "Strict"
        page.reload()
        ready(page)
        assert "/_team/login" not in page.url, "the cookie was not sent back"
        assert page.locator("main[data-page]").get_attribute("data-page") == "P1"
    finally:
        context.close()


def start_two_jobs(team: s.Team) -> tuple[str, str]:
    """One job started from the dashboard through the gate, one started by `cli` on F0 itself
    (as `poisson approve` in the container would), both run to the end."""
    c = team.signed_in()
    plan = c.post(f"/api/v1/systems/{s.SYSTEM}/plans", json_body={"kind": "smoke", "cap_usd": "1.00"}).json
    by_dashboard = c.post(f"/api/v1/plans/{plan['name']}/start", json_body={}).json["name"]
    other = team.lab.plan(kind="smoke", cap="1.00")
    by_cli = team.lab.api.post(f"/plans/{other['name']}/start", {}).must_be(202).json["name"]
    for name in (by_dashboard, by_cli):
        assert s.poll(lambda n=name: team.lab.api.get(f"/jobs/{n}").json["status"] in ("done", "failed", "stopped"), 60), "waited, and it did not come"
    return by_dashboard, by_cli


def test_tc41_behind_the_gate_started_by_reads_team_and_the_footer_has_sign_out(teams: Any, browsers: Any) -> None:
    team = teams()
    by_dashboard, by_cli = start_two_jobs(team)
    context = context_for(browsers(), team)
    try:
        page = context.new_page()
        sign_in(page, team, f"/{s.SYSTEM}/runs")
        ready(page)
        text = page.inner_text("body")
        assert s.TEAM_START in text, "a dashboard start reads Team · Start (planted mistake 18)"
        assert s.TEAM_TERMINAL in text, "a cli start reads Team · y in a terminal"
        assert "You · " not in text and "You ·" not in text
        assert page.locator("footer").get_by_text(s.SIGN_OUT, exact=True).count() == 1
        mark = page.locator("[data-piece=local]").inner_text()
        assert mark.strip().endswith(f"team · {team.host}"), f"the top bar's mark: {mark!r}"
        assert "local · " not in text and "localhost:7878" not in text
        page.locator("footer").get_by_text(s.SIGN_OUT, exact=True).click()
        page.wait_for_url(re.compile(r"/_team/login"))
    finally:
        context.close()


def test_tc41_the_stopped_bar_reads_the_teams_server_is_not_answering(teams: Any, browsers: Any) -> None:
    team = teams()
    context = context_for(browsers(), team)
    try:
        page = context.new_page()
        sign_in(page, team)
        ready(page)
        team.lab.backend._running.close()
        bar = page.get_by_role("status")
        page.wait_for_function("(t) => document.body.innerText.includes(t)", arg=s.NOT_ANSWERING, timeout=30_000)
        text = page.inner_text("body")
        assert s.NOT_ANSWERING in text and "poisson up" not in text, "no laptop's poisson up behind the gate"
        assert bar.count() >= 1
    finally:
        context.close()


def test_tc41_a_session_ended_by_a_new_passphrase_opens_the_sign_in_page(teams: Any, browsers: Any) -> None:
    team = teams()
    context = context_for(browsers(), team)
    try:
        page = context.new_page()
        sign_in(page, team)
        ready(page)
        team.login_verb("a-brand-new-team-passphrase")
        page.wait_for_url(re.compile(r"/_team/login"), timeout=30_000)
    finally:
        context.close()


LAPTOP_SWAPS = ((s.TEAM_START, "You · Start"), (s.TEAM_TERMINAL, "You · y in the terminal"))


def normal(text: str, team: s.Team, lab: s.Lab) -> str:
    for mine, theirs in LAPTOP_SWAPS:
        text = text.replace(mine, theirs)
    text = text.replace(f"team · {team.host}", "MARK").replace(f"local · 127.0.0.1:{lab.port}", "MARK")
    text = text.replace(f"local · localhost:{lab.port}", "MARK")
    # The footer names the address the page was opened at: a fact of where it is, the same on
    # both.
    text = text.replace(team.host, "HOST").replace(f"127.0.0.1:{lab.port}", "HOST")
    text = re.sub(r"(?m)^\s*Sign out\s*$", "", text)
    text = re.sub(r"\b\d+ (second|minute)s? ago\b", "AGO", text)
    return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


def test_tc41_every_other_word_and_figure_on_the_twelve_pages_equals_a_laptops(teams: Any, browsers: Any) -> None:
    team = teams()
    start_two_jobs(team)
    lab = team.lab
    laptop_cookie = lab.dashboard_cookie()
    name, _, value = laptop_cookie.partition("=")
    browser = browsers()
    gated, laptop = context_for(browser, team), context_for(browser, team)
    try:
        laptop.add_cookies([{"name": name, "value": value, "url": f"http://127.0.0.1:{lab.port}/"}])
        g, l = gated.new_page(), laptop.new_page()
        sign_in(g, team)
        differ = []
        for address in lab.backend.pages:
            route = address.removeprefix(lab.backend.origin)
            l.goto(f"http://127.0.0.1:{lab.port}{route}")
            g.goto(team.origin + route)
            ready(l)
            ready(g)
            mine, theirs = normal(g.inner_text("body"), team, lab), normal(l.inner_text("body"), team, lab)
            if mine != theirs:
                import difflib
                differ.append(route + "\n" + "\n".join(difflib.unified_diff(theirs.splitlines(), mine.splitlines(), lineterm="", n=0)))
        assert differ == [], "behind the gate a page says more or other than a laptop's:\n" + "\n\n".join(differ)
    finally:
        gated.close()
        laptop.close()


def test_tc45_two_browsers_see_one_run_and_each_shows_team_start(teams: Any, browsers: Any) -> None:
    team = teams(lab_options={"script": {"default": {"outcome": "resolved", "cost_usd": "0.04", "delay_ms": 300, "failure": None}}})
    browser = browsers()
    a_context, b_context = context_for(browser, team), context_for(browser, team)
    try:
        a, b = a_context.new_page(), b_context.new_page()
        sign_in(a, team)
        sign_in(b, team)
        plan = a.evaluate("""async () => { const r = await fetch('/api/v1/systems/cs-agents/plans', {method: 'POST',
              headers: {'Content-Type': 'application/json', 'X-Poisson-Client': 'dashboard', 'X-Poisson-Contract': '1.1',
                        'Idempotency-Key': 'f14-browser-a-' + Date.now()},
              body: JSON.stringify({kind: 'smoke', cap_usd: '5.00'})}); return await r.json(); }""")
        assert plan.get("name"), f"the plan was not made through the gate: {plan}"
        route = f"/{s.SYSTEM}/runs/{plan['name']}"
        b.goto(team.origin + route)
        ready(b)
        start = b.get_by_role("button", name="Start", exact=True)
        assert start.count() == 1, f"P4 shows no Start button:\n{b.inner_text('body')[:1500]}"
        start.click()
        # A page polls only while a job it has read runs: browser A
        # opens the run's page once B has pressed Start, and from then polls it every 2 seconds.
        a.goto(team.origin + route)
        ready(a)
        for page in (a, b):
            page.wait_for_function("(t) => document.body.innerText.includes(t)", arg=s.TEAM_START, timeout=60_000)
        jobs = [j for j in team.lab.api.items("/jobs") if (j.get("started") or {}).get("plan") == plan["name"]]
        assert len(jobs) == 1, "it runs once"
        assert s.poll(lambda: team.lab.api.get(f"/jobs/{jobs[0]['name']}").json["status"] == "done", 60), "waited, and it did not come"
        for page in (a, b):
            page.wait_for_timeout(4500)
            assert s.TEAM_START in page.inner_text("body")
    finally:
        a_context.close()
        b_context.close()
