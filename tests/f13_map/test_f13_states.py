"""M.41 and M.42: every state of the map, and every rule of the dashboard that holds for
every page, held on P9 (D.2, D.26, D.29, D.36 to D.38, D.56 to D.61).

In a browser engine, against the stand-in API.
"""

from __future__ import annotations

import copy
import re
import urllib.parse

import pytest

import f13_standin as W
from f13_page import NO_COMMITS, NO_SETUP, NO_SUCH_PART, NOT_A_VERDICT, SERVER_STOPPED_TITLE, SETUP_PROPOSES, not_on_map_sentence, words
from f13_standin import unmatched

pytestmark = pytest.mark.page

PRICING = "service:pricing"
ENGINES = ("chromium", "firefox", "webkit")


def rgb(hex_: str) -> str:
    h = hex_.lstrip("#")
    return f"rgb({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)})"


#: The design's colour tokens, as the two sets of colours a style may use.
LIGHT = {rgb(h) for h in ("#f7f8fa", "#ffffff", "#e2e5eb", "#f1f3f7", "#171a21", "#4b5261", "#858c9a", "#2a4dd0", "#2443b8", "#b4470c",
                          "#fdf0e6", "#e9edfc", "#5d6472", "#eff1f5", "#cdd5ec", "#e3e7f2", "#e06a1b")}
DARK = {rgb(h) for h in ("#1f2023", "#27282c", "#393a40", "#2f3035", "#ececef", "#b4b5bd", "#868790", "#4a6cf0", "#5a7af5", "#9db2ff",
                         "#ffab70", "#46301f", "#263058", "#a3a4ad", "#33343a", "#4a5478", "#3a3d4a", "#f08a3c")}
GROUND = {"light": rgb("#f7f8fa"), "dark": rgb("#1f2023")}
SHEET = {"light": rgb("#ffffff"), "dark": rgb("#27282c")}
INK = {"light": rgb("#171a21"), "dark": rgb("#ececef")}

COLOURS = """() => {
  const out = [];
  const base = c => { const m = /rgba?\\(([^)]+)\\)/.exec(c); if (!m) return null; const p = m[1].split(/[ ,\\/]+/).filter(Boolean);
                      if (p.length > 3 && parseFloat(p[3]) === 0) return null; return `rgb(${p[0]}, ${p[1]}, ${p[2]})`; };
  for (const e of document.querySelectorAll('body, body *')) {
    const s = getComputedStyle(e);
    if (s.display === 'none' || s.visibility === 'hidden') continue;
    const r = e.getBoundingClientRect();
    if (!r.width && !r.height) continue;
    const seen = {color: s.color, background: s.backgroundColor};
    for (const pseudo of ['::before', '::after']) {
      const q = getComputedStyle(e, pseudo);
      if (q.content && q.content !== 'none' && q.content !== 'normal') { seen[pseudo + ' color'] = q.color; seen[pseudo + ' background'] = q.backgroundColor;
        if (parseFloat(q.borderTopWidth) > 0 && q.borderTopStyle !== 'none') seen[pseudo + ' border'] = q.borderTopColor; }
    }
    if (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) seen.outline = s.outlineColor;
    if (s.textDecorationLine !== 'none') seen.decoration = s.textDecorationColor;
    // A shadow's colour, but for the sheets' own faint black one (the design's: 0 1px 2px at 4%).
    for (const m of (s.boxShadow === 'none' ? [] : s.boxShadow.match(/rgba?\\([^)]+\\)/g) || [])) {
      const p = m.replace(/rgba?\\(|\\)/g, '').split(/[ ,\\/]+/).filter(Boolean);
      if (!(p[0] === '0' && p[1] === '0' && p[2] === '0' && p.length > 3 && parseFloat(p[3]) <= 0.08)) seen.shadow = m;
    }
    for (const side of ['Top', 'Right', 'Bottom', 'Left'])
      if (parseFloat(s['border' + side + 'Width']) > 0 && s['border' + side + 'Style'] !== 'none') seen['border' + side] = s['border' + side + 'Color'];
    if (e instanceof SVGGeometryElement || e instanceof SVGTextContentElement) {
      if (s.fill !== 'none') seen.fill = s.fill;
      if (s.stroke !== 'none') seen.stroke = s.stroke;
    }
    for (const [what, value] of Object.entries(seen)) { const b = base(value); if (b) out.push([b, what, e.tagName.toLowerCase() + (e.getAttribute('data-part') ? '[' + e.getAttribute('data-part') + ']' : '')]); }
  }
  return out;
}"""


def tabs(mp) -> list[dict]:
    return mp._all("[data-tab]", """{tab: e.getAttribute('data-tab'), text: e.innerText,
        href: e.getAttribute('href') ? new URL(e.getAttribute('href'), location.href).pathname : null,
        count: (e.querySelector('[data-tab-count]') || {}).textContent || null,
        count_color: e.querySelector('[data-tab-count]') ? getComputedStyle(e.querySelector('[data-tab-count]')).color + '|' + getComputedStyle(e.querySelector('[data-tab-count]')).backgroundColor : null,
        dot: !!e.querySelector('[data-running-dot]')}""")


def running_job(standin) -> dict:
    return standin._job("cs-agents-compare-13", "compare", "running")


# ================================================================ M.41: each state of the map


def test_m_41_with_counts(standin, mp):
    mp.open()
    assert len(mp.parts()) == 9 and len(mp.scenarios()) == 2
    assert len(mp.ended_here()) == 2 and any("changed" in words(p["text"]) for p in mp.parts())
    assert not mp.sheet_open() and not mp.console_errors


def test_m_41_a_part_selected(standin, mp):
    mp.open(part=PRICING, wait="[data-sheet]")
    assert mp.sheet_open() and mp.lit()["parts"] == {"service:pricing", "tool:quote_refund"}
    assert set(mp.line_order()) >= {"what", "reaches", "not-seen", "unknown", "not-on-map", "changes-here", "keeps-ten", "changed-since", "how", "ran"}
    assert mp.line_order().index("what") < mp.line_order().index("reaches") < mp.line_order().index("changes-here") \
        < mp.line_order().index("changed-since") < mp.line_order().index("how")
    assert mp.has_control("Plan a run from here") and mp.has_control("Clear")


def test_m_41_a_scenario_selected(standin, mp):
    mp.open(scenario="refund_request", wait="[data-sheet]")
    assert mp.sheet_open() and mp.has_control("Plan a run for this scenario")
    assert mp.sheet.get_by_role("link", name=re.compile(r"^\s*Open the scenario\s*$")).count() == 1


def test_m_41_first_run_no_counts(standin, mp):
    standin.first_run()
    mp.open()
    assert len(mp.parts()) == 9
    assert all("not yet run" in words(s["text"]).lower() for s in mp.scenarios())
    assert mp.ended_here() == {}
    assert not any(re.search(r"\bchanged\b", words(p["text"])) for p in mp.parts())
    drawing = mp.drawing_text()
    assert not re.findall(r"\d+", re.sub(r"gpt-4\.1-mini|claude-sonnet-5-5", "", drawing)), f"a count is drawn before any run: {drawing}"


def test_m_41_no_depends_tables(standin, mp):
    standin.no_depends()
    mp.open()
    assert mp.says(SETUP_PROPOSES)
    assert {p["kind"] for p in mp.parts()} == {"agent", "tool"}
    assert sorted(p["id"] for p in mp.parts()) == sorted(n["id"] for n in W.parts(standin.world))
    assert mp.page.get_by_role("button", name=re.compile(r"^\s*Copy")).count() >= 1, "`poisson setup` has no Copy"


def test_m_41_with_depends_tables_the_setup_line_is_not_shown(standin, mp):
    mp.open()
    assert not mp.says(SETUP_PROPOSES)


def test_m_41_a_changed_file_not_on_the_map(standin, mp):
    standin.world["downstream"] = unmatched(1)
    mp.open(files=["billing/charge.py"])
    assert mp.says(not_on_map_sentence(1)) and mp.has_control("Open Setup")
    assert len(mp.parts()) == 9


def test_m_41_where_it_changes_with_counts(standin, mp):
    mp.open(view="changes")
    assert mp.has_table() and len(mp.table_rows()) == 5 and len(mp.commit_marks()) == 5 and mp.says(NOT_A_VERDICT)


def test_m_41_where_it_changes_no_commits_in_30_days(standin, mp):
    standin.no_commits()
    mp.open(view="changes")
    assert mp.says(NO_COMMITS) and mp.commit_marks() == {} and len(mp.parts()) == 9


def test_m_41_where_it_changes_not_a_git_checkout(standin, mp):
    standin.not_git()
    mp.open(view="changes")
    assert re.search(r"not a git checkout", mp.text(), re.I) and not mp.has_table() and mp.commit_marks() == {}
    # And the part's sheet gives it as the reason.
    mp.click_part("agent:cs-agents")
    line = mp.line("changed-since").lower()
    assert "not known" in line and "not a git checkout" in line


def test_m_41_the_address_names_a_part_that_is_not_on_the_map(standin, mp):
    mp.open(part="tool:gone")
    assert mp.says(NO_SUCH_PART) and len(mp.parts()) == 9 and not mp.sheet_open()


def test_m_41_no_setup_file(standin, mp):
    standin.no_setup()
    mp.open(wait=None)
    assert mp.says(NO_SETUP)
    assert mp.page.locator("[data-map] [data-part]").count() == 0
    main = words(mp.page.get_by_role("main").inner_text())
    assert re.search(r"\bpoisson\b", main)
    assert mp.page.get_by_role("main").get_by_role("button", name=re.compile(r"^\s*Copy")).count() == 1
    assert standin.got("O19") == [] and standin.got("O20") == []


def test_m_41_loading_shows_no_number(standin, mp):
    standin.hold("O18")
    mp.page.goto(mp.address())
    mp.page.wait_for_timeout(700)
    main = mp.page.get_by_role("main")
    assert main.count() == 1, "the page has no main region while it loads"
    text = words(main.inner_text())
    # A figure, not a digit inside a word: the path being read (`/api/v1/...`) is not a number.
    assert not re.findall(r"(?<![\w/.:-])\d+(?![\w/-])", text), f"a number is shown while loading: {text!r}"
    assert mp.page.locator("[data-map] [data-part]").count() == 0
    standin.release("O18")
    mp.page.wait_for_selector("[data-map] [data-part]", state="attached", timeout=10_000)
    assert len(mp.parts()) == 9


def test_m_41_error_names_what_could_not_be_read_and_poisson_doctor(standin, mp):
    standin.failing["O18"] = 500
    mp.open(wait=None)
    said = mp.text()
    assert f"/systems/{standin.fx.system}/map" in said, "the error does not name the call that was tried"
    assert "poisson doctor" in said
    assert mp.page.locator("[data-map] [data-part]").count() == 0
    main = words(mp.page.get_by_role("main").inner_text())
    assert not re.findall(r"\b\d+ (scenarios?|agents?|tools?|services?)\b", main), "an error state shows counts"


def test_m_41_local_server_stopped(standin, mp):
    mp.open(part=PRICING, wait="[data-sheet]")
    standin.stop()
    bar = mp.page.get_by_role("status")
    bar.filter(has_text="Not live").first.wait_for(state="visible", timeout=10_000)
    assert len(mp.parts()) == 9 and mp.sheet_open()


# ================================================================ M.42: the dashboard's "every page" rules, on P9


# ---- D.2


def test_m_42_d2_the_map_asks_only_its_own_origin_in_every_state(standin, new_page):
    fresh = copy.deepcopy(standin.world)

    def visit(setup=None, **query):
        page = new_page()
        if setup:
            standin.world.clear()
            standin.world.update(copy.deepcopy(fresh))      # each state alone, not one laid over the last
            setup()
        page.open(wait=None, **query)
        page.page.wait_for_timeout(300)
        return page

    pages = [visit(), visit(part=PRICING), visit(scenario="refund_request"), visit(view="changes"), visit(part="tool:gone")]
    pages[0].click_part("agent:cs-agents")
    pages[0].control("Plan a run from here").click()
    pages[0].page.wait_for_url(re.compile(r"/runs/"))
    for setup in (standin.no_commits, standin.not_git, standin.first_run, standin.no_depends, standin.no_setup):
        pages.append(visit(setup, view="changes"))
    for page in pages:
        refused = [e for e in page.console_errors if "Content Security Policy" in e or "Refused to" in e]
        assert not refused, f"the map tried to reach something its own origin's policy refuses: {refused}"
        assert page.other_origins() == [], f"the map asked another origin: {page.other_origins()}"
        for url in page.asked():
            assert urllib.parse.urlsplit(url).netloc == standin.host


def test_m_42_d2_the_only_addresses_that_leave_the_page_are_the_cloud_link_and_the_email_link(standin, mp):
    mp.open(part=PRICING, wait="[data-sheet]")
    leaving = mp.page.evaluate("""() => [...document.querySelectorAll('[href], [src], [action], [srcset], [data], [poster]')]
        .map(e => [e.getAttribute('href') || e.getAttribute('src') || e.getAttribute('action') || e.getAttribute('srcset') || e.getAttribute('data') || e.getAttribute('poster'), e.textContent, e.tagName])
        .filter(([u]) => u && !u.startsWith('#') && new URL(u, location.href).origin !== location.origin)""")
    for url, text, tag in leaving:
        assert tag == "A", f"a {tag} loads {url} from another origin"
        assert url.startswith("mailto:work@poissonlabs.ai") or "Poisson Cloud" in text, f"a link leaves the page for {url}"


# ---- D.26


def test_m_42_d26_the_five_tabs_are_in_order_and_system_map_is_the_one_shown(standin, mp):
    mp.open()
    got = tabs(mp)
    assert [t["tab"] for t in got] == ["changes", "runs", "scenarios", "map", "setup"]
    s = standin.fx.system
    assert [t["href"] for t in got] == [f"/{s}/changes", f"/{s}/runs", f"/{s}/scenarios", f"/{s}/map", f"/{s}/setup"]
    for t, name in zip(got, ("Changes", "Runs", "Scenarios", "System map", "Setup")):
        assert words(t["text"]).startswith(name), t
    current = mp.page.eval_on_selector_all("[data-tab]", "els => els.filter(e => e.getAttribute('aria-current') === 'page' || e.getAttribute('aria-selected') === 'true').map(e => e.getAttribute('data-tab'))")
    assert current == ["map"]


def test_m_42_d26_setups_count_is_orange_when_behind_and_absent_when_behind_is_null(standin, new_page):
    orange = {rgb("#b4470c"), rgb("#fdf0e6"), rgb("#e06a1b")}
    standin.world["behind"] = 3
    setup = next(t for t in tabs(new_page().open()) if t["tab"] == "setup")
    assert setup["count"] and setup["count"].strip() == "3"
    assert set(setup["count_color"].split("|")) & orange, f"Setup's count is not orange when behind: {setup['count_color']}"
    standin.world["behind"] = None
    setup = next(t for t in tabs(new_page().open()) if t["tab"] == "setup")
    assert setup["count"] is None, "Setup shows a count when `behind` is not known"
    standin.world["behind"] = 0
    setup = next(t for t in tabs(new_page().open()) if t["tab"] == "setup")
    assert not (setup["count_color"] and set(setup["count_color"].split("|")) & orange), "Setup's count is orange when nothing is behind"


def test_m_42_d26_the_runs_dot_shows_only_while_a_job_is_running_or_queued(standin, new_page):
    assert not next(t for t in tabs(new_page().open()) if t["tab"] == "runs")["dot"]
    standin.world["jobs"] = [running_job(standin)]
    assert next(t for t in tabs(new_page().open()) if t["tab"] == "runs")["dot"]
    standin.world["jobs"] = [{**running_job(standin), "status": "queued", "started_at": None}]
    assert next(t for t in tabs(new_page().open()) if t["tab"] == "runs")["dot"], "no dot for a queued job"
    for ended in ("done", "stopped", "failed"):
        standin.world["jobs"] = [{**standin._job("cs-agents-compare-13", "compare", "done"), "status": ended}]
        assert not next(t for t in tabs(new_page().open()) if t["tab"] == "runs")["dot"], ended


# ---- D.29


def test_m_42_d29_every_chip_of_a_kind_has_that_kinds_icon_and_links_to_its_route(standin, mp):
    mp.open(view="changes")
    mp.click_part("agent:cs-agents")
    s = standin.fx.system
    kinds: dict[str, list[dict]] = {"change": [], "part": [], "scenario": []}
    for link in mp.links("main"):
        path, query = link["href"].split("?")[0], urllib.parse.parse_qs(urllib.parse.urlsplit(link["href"]).query)
        if re.fullmatch(rf"/{s}/changes/\d+", path):
            kinds["change"].append(link)
        elif path == f"/{s}/map" and "part" in query:
            kinds["part"].append(link)
        elif re.fullmatch(rf"/{s}/scenarios/[^/]+", path) and words(link["text"]) != "Open the scenario":
            kinds["scenario"].append(link)
    assert len(kinds["change"]) >= 3 and len(kinds["part"]) >= 5, {k: len(v) for k, v in kinds.items()}
    icons = {}
    for kind, links in kinds.items():
        for link in links:
            assert link["icon"], f"a {kind} chip has no icon: {link['href']}"
        if links:
            assert len({link["icon"] for link in links}) == 1, f"{kind} chips do not share one icon"
            icons[kind] = links[0]["icon"]
    assert len(set(icons.values())) == len(icons), "two kinds of chip share an icon"
    # A part chip names the part's id in the address, and the id is one on the map.
    ids = {n["id"] for n in W.parts(standin.world)}
    for link in kinds["part"]:
        assert urllib.parse.parse_qs(urllib.parse.urlsplit(link["href"]).query)["part"][0] in ids


# ---- D.36 is M.41's loading and error. ---- D.37, D.38


def calls_to_api(mp, since: int = 0) -> list[str]:
    return [r.url for r in mp.requests[since:] if "/api/v1/" in r.url and not r.url.endswith("/api/v1/health")]


def test_m_42_d37_with_the_server_stopped_nothing_is_cleared_and_nothing_can_be_started(standin, mp):
    mp.open(part=PRICING, wait="[data-sheet]")
    parts, sheet, address = mp.parts(), mp.sheet_text(), mp.page.url
    standin.stop()
    bar = mp.page.get_by_role("status").filter(has_text="Not live").first
    bar.wait_for(state="visible", timeout=10_000)
    said = words(bar.inner_text())
    assert "Not live" in said and "poisson up" in said
    assert bar.get_by_role("button", name=re.compile(r"^\s*Copy")).count() == 1
    # Nothing the page showed is cleared.
    strip = lambda things: [{k: v for k, v in t.items() if k != "box"} for t in things]  # noqa: E731
    assert strip(mp.parts()) == strip(parts) and mp.sheet_text() == sheet
    # Every button that is not a Copy button is disabled.
    for button in mp.page.get_by_role("button").all():
        name = words(button.inner_text() or button.get_attribute("aria-label") or "")
        if not name.startswith("Copy"):
            assert button.is_disabled(), f"the button {name!r} is not disabled"
    # A tab, a part, a chip and the plan button do nothing and send nothing.
    since = len(mp.requests)
    for target in ('[data-tab="changes"]', '[data-map] [data-part="service:booking"]', "[data-sheet] a[href]"):
        found = mp.page.locator(target).first
        assert found.count(), target
        found.click(force=True, timeout=3_000)
    mp.page.get_by_role("button", name=re.compile(r"^\s*Plan a run from here\s*$")).first.click(force=True, timeout=3_000)
    mp.page.wait_for_timeout(400)
    assert mp.page.url == address, "a click moved the page while the server is stopped"
    assert calls_to_api(mp, since) == [], "a click sent a call while the server is stopped"
    assert [p["id"] for p in mp.parts() if p["selected"] == "true"] == [PRICING]
    titled = mp.page.eval_on_selector_all("[data-tab], [data-sheet] a[href]", "els => els.map(e => e.getAttribute('title'))")
    assert titled and set(titled) == {SERVER_STOPPED_TITLE}
    # Copy still works.
    assert not bar.get_by_role("button", name=re.compile(r"^\s*Copy")).first.is_disabled()


def test_m_42_d38_with_the_server_back_the_page_reads_again_with_no_reload(standin, mp):
    mp.open(part=PRICING, wait="[data-sheet]")
    mp.page.evaluate("() => { window.__f13_not_reloaded = true; }")
    standin.stop()
    bar = mp.page.get_by_role("status").filter(has_text="Not live").first
    bar.wait_for(state="visible", timeout=10_000)
    standin.world["facts"]["service:booking"]["changed_since_baseline"] = True      # what the server says has moved on
    standin.forget()
    standin.resume()
    bar.wait_for(state="hidden", timeout=15_000)
    mp.page.wait_for_function("() => [...document.querySelectorAll('[data-part]')].some(e => e.getAttribute('data-part') === 'service:booking' && /\\bchanged\\b/.test(e.textContent))", timeout=10_000)
    assert mp.page.evaluate("() => window.__f13_not_reloaded === true"), "the page was reloaded"
    assert standin.got("O18"), "the page did not read its calls again"
    assert re.search(r"back live", mp.text(), re.I)
    assert len(re.findall(r"back live", mp.text(), re.I)) == 1
    assert not mp.control("Plan a run from here").is_disabled()
    assert mp.page.url.endswith(urllib.parse.quote(PRICING, safe="")) or "part=" in mp.page.url


# ---- D.56, D.57


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_m_42_d56_ground_sheet_and_ink_are_the_schemes_tokens(standin, new_page, scheme):
    mp = new_page(color_scheme=scheme).open(part=PRICING, wait="[data-sheet]")
    look = mp.page.evaluate("""() => ({ground: getComputedStyle(document.body).backgroundColor, ink: getComputedStyle(document.body).color,
        sheet: getComputedStyle(document.querySelector('[data-sheet]')).backgroundColor})""")
    assert look == {"ground": GROUND[scheme], "ink": INK[scheme], "sheet": SHEET[scheme]}


def test_m_42_d56_switching_the_computers_setting_changes_the_open_page_and_no_control_switches_it(standin, new_page):
    mp = new_page(color_scheme="light").open()
    ground = lambda: mp.page.evaluate("() => getComputedStyle(document.body).backgroundColor")  # noqa: E731
    assert ground() == GROUND["light"]
    mp.page.emulate_media(color_scheme="dark")
    assert ground() == GROUND["dark"]
    mp.page.emulate_media(color_scheme="light")
    assert ground() == GROUND["light"]
    names = mp.page.evaluate("""() => [...document.querySelectorAll('button, [role=button], [role=switch], input, select, a')]
        .map(e => (e.innerText || '') + ' ' + (e.getAttribute('aria-label') || '') + ' ' + (e.getAttribute('title') || ''))""")
    for name in names:
        assert not re.search(r"\b(dark|light) (mode|theme)\b|\btheme\b|\bappearance\b", name, re.I), f"a control switches the scheme: {name!r}"
    assert mp.page.evaluate("() => Object.keys(localStorage).length + Object.keys(sessionStorage).length") == 0


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("view", ["structure", "changes"])
def test_m_42_d57_no_style_uses_a_colour_outside_the_tokens(standin, new_page, scheme, view):
    # One change of every verdict on the part, so every badge there is, is drawn.
    eight = ("safer", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed", "worse")
    standin.world["facts"]["agent:cs-agents"]["changes"] = [W.change(12 - i, v, "touched" if i % 2 else "reached") for i, v in enumerate(eight)] + [W.change(3, None, "reached")]
    mp = new_page(color_scheme=scheme).open(view=view)
    mp.click_part("agent:cs-agents")
    # Reach a part by the keyboard, so the ring a keyboard user sees is drawn and read.
    for _ in range(60):
        mp.tab()
        if mp.page.evaluate("() => !!(document.activeElement && document.activeElement.closest('[data-part]'))"):
            break
    else:
        raise AssertionError("the keyboard reached no part")
    allowed = LIGHT if scheme == "light" else DARK
    stray = sorted({(colour, what, where) for colour, what, where in mp.page.evaluate(COLOURS) if colour not in allowed})
    assert not stray, f"colours outside the design's {scheme} tokens: {stray[:12]}"


# ---- D.58


def test_m_42_d58_body_text_is_geist_and_commands_are_geist_mono_from_the_pages_own_origin(standin, mp):
    mp.open(part=PRICING, wait="[data-sheet]")
    mp.page.evaluate("() => document.fonts.ready")
    first = lambda sel: mp.page.eval_on_selector(sel, "e => getComputedStyle(e).fontFamily.split(',')[0].trim().replace(/[\"']/g, '')")  # noqa: E731
    assert first("body") == "Geist"
    assert first("[data-lead]") == "Geist"
    assert first('[data-sheet] [data-line="ran"] code') == "Geist Mono"
    loaded = mp.page.evaluate("() => [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/[\"']/g, ''))")
    assert {"Geist", "Geist Mono"} <= set(loaded), f"the two families are not loaded: {loaded}"
    fonts = [r.url for r in mp.requests if r.resource_type == "font"]
    assert len(fonts) >= 2 and all(u.startswith(standin.origin + "/_dashboard/") for u in fonts), fonts


# ---- D.59


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_m_42_d59_no_sideways_scroll_and_no_script_error(standin, new_page, engine, width, scheme):
    mp = new_page(engine=engine, color_scheme=scheme, viewport={"width": width, "height": 900})
    mp.open()
    mp.click_part(PRICING)
    mp.view("Where it changes")
    over = mp.page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert over <= 1, f"the page scrolls sideways as a whole by {over}px at {width} wide in {engine}"
    assert mp.console_errors == []
    assert len(mp.parts()) == 9


def test_m_42_d59_under_820_the_map_scrolls_sideways_inside_its_sheet(standin, new_page):
    mp = new_page(viewport={"width": 390, "height": 900}).open()
    inside = mp.page.evaluate("""() => { let e = document.querySelector('[data-map]');
        while (e && e !== document.body) { const s = getComputedStyle(e); if (/(auto|scroll)/.test(s.overflowX) && e.scrollWidth > e.clientWidth + 1) return true; e = e.parentElement; }
        return false; }""")
    assert inside, "at 390 wide the map does not scroll sideways inside its sheet"
    ids = {p["id"] for p in mp.parts()}
    assert len(ids) == 9, "a part is left off the drawing at 390 wide"


# ---- D.60


def test_m_42_d60_with_reduced_motion_nothing_animates(standin, new_page):
    standin.world["jobs"] = [running_job(standin)]
    mp = new_page(reduced_motion="reduce")
    standin.hold("O18")
    mp.page.goto(mp.address())
    mp.page.wait_for_timeout(600)
    running = "() => document.getAnimations().filter(a => a.playState === 'running').length"
    assert mp.page.evaluate(running) == 0, "a placeholder animates with reduced motion set"
    standin.release("O18")
    mp.page.wait_for_selector("[data-map] [data-part]", state="attached")
    mp.part(PRICING).click()
    assert mp.page.evaluate(running) == 0, "selecting a part animates with reduced motion set"
    mp.page.wait_for_selector("[data-sheet]", state="visible")
    mp.settle()
    assert mp.page.locator("[data-running-dot]").count() == 1
    assert mp.page.evaluate(running) == 0, "something animates with reduced motion set"
    moving = mp.page.evaluate("""() => [...document.querySelectorAll('body, body *')].filter(e => { const s = getComputedStyle(e);
        return s.animationName !== 'none' || s.transitionDuration.split(',').some(d => parseFloat(d) > 0); }).map(e => e.tagName + '.' + e.className).slice(0, 5)""")
    assert moving == [], f"with reduced motion set these still have an animation or a transition: {moving}"


# ---- D.61


def test_m_42_d61_every_button_link_part_and_scenario_has_a_text_name_and_takes_the_keyboard(standin, mp):
    mp.open(view="changes")
    mp.click_part(PRICING)
    things = mp.page.evaluate("""() => [...document.querySelectorAll('button, a[href], [role=button], [role=tab], [data-part], [data-scenario], [data-commit-bar], [data-ended-here]')]
        .filter(e => { const r = e.getBoundingClientRect(); return r.width || r.height; })
        .map(e => ({what: e.tagName.toLowerCase() + (e.getAttribute('data-part') ? '[' + e.getAttribute('data-part') + ']' : ''),
                    name: (e.getAttribute('aria-label') || e.textContent || e.getAttribute('title') || (e.querySelector('title') || {}).textContent || '').trim(),
                    acts: e.matches('button, a[href], [role=button], [role=tab], [data-part], [data-scenario]'), tab: e.tabIndex, disabled: !!e.disabled}))""")
    assert len(things) > 20
    for t in things:
        assert t["name"], f"{t['what']} has no text name"
        if t["acts"] and not t["disabled"]:
            assert t["tab"] >= 0, f"{t['what']} ({t['name'][:30]!r}) cannot be reached by keyboard"
    for badge in mp.page.locator("[data-sheet] [data-change]").all():
        assert not badge.locator("img").count() or words(badge.inner_text()), "a verdict is an image, not a word"


def test_m_42_d61_the_keyboard_reaches_the_parts_in_reading_order_and_enter_selects(standin, mp):
    mp.open()
    order = []
    for _ in range(80):
        mp.tab()
        got = mp.page.evaluate("""() => { const e = document.activeElement; if (!e || e === document.body) return null;
            const all = [...document.querySelectorAll('*')]; return [all.indexOf(e), e.getAttribute('data-part') || e.getAttribute('data-scenario') || ''] }""")
        if got is None or (order and got[0] == order[0][0]):
            break
        order.append(got)
    reached = {name for _, name in order if name}
    assert {p["id"] for p in mp.parts()} | {s["id"] for s in mp.scenarios()} <= reached, "the keyboard does not reach every part and scenario"
    places = [i for i, _ in order]
    assert places == sorted(places), "the keyboard does not move in reading order"
    mp.part(PRICING).focus()
    mp.page.keyboard.press("Enter")
    mp.page.wait_for_selector("[data-sheet]", state="visible")
    mp.settle()
    assert mp.query.get("part") == [PRICING] and len(standin.got("O19")) == 1


def test_m_42_d61_a_rows_count_is_text_a_reader_is_given(standin, mp):
    # "Commits as a bar and the number": the bar may be drawing only, the number may not.
    mp.open(view="changes")
    facts = standin.world["facts"]
    rows = mp.page.eval_on_selector_all("[data-changes-table] [data-row]", """els => els.map(e => { const c = e.cloneNode(true);
        c.querySelectorAll('[aria-hidden="true"], [hidden]').forEach(x => x.remove()); const w = document.createTreeWalker(c, NodeFilter.SHOW_TEXT), parts = []; while (w.nextNode()) parts.push(w.currentNode.nodeValue);
        return [e.getAttribute('data-row'), parts.join(' ')]; })""")
    assert len(rows) == 5
    for node_id, read in rows:
        assert str(facts[node_id]["commits"]["count"]) in re.findall(r"\d+", read), f"{node_id}'s count is hidden from a screen reader"
        assert standin._name(node_id) in read
