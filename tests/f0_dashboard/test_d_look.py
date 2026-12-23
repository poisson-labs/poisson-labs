"""D.56 to D.61: dark mode, colour, type, widths, motion, keyboard and names."""

from __future__ import annotations

import colorsys
import re
from typing import Any

import pytest

import d_support as d
from d_support import ROUTES, S, SHOWS, SWAP, TOKENS, WORSE, Dash, Standin


#: The colour an element is seen on: its own background, or the nearest ancestor's that has one.
BEHIND = """e => { for (let n = e; n; n = n.parentElement) { const c = getComputedStyle(n).backgroundColor;
                    if (c !== 'rgba(0, 0, 0, 0)' && c !== 'transparent') return c; } return 'rgba(0, 0, 0, 0)'; }"""


def grounds(page: Any) -> dict[str, str]:
    """The ground, a sheet and the ink of a page, as computed."""
    sheet = page.locator('main [data-piece="band"], main [data-piece="verdict-line"], main table, main [data-piece="empty"]').first
    return {"ground": d.colour(page.locator("body"), "background-color"),
            "sheet": page.evaluate(BEHIND, sheet.element_handle()), "ink": d.colour(d.part(page, "title"))}


# ---------------------------------------------------------------- D.56

@pytest.mark.parametrize("page_id", list(ROUTES))
def test_d_56_dark_follows_the_systems_setting(dash: Dash, standin: Standin, page_id: str) -> None:
    """D.56: with the system set to dark, the page's ground, sheet and ink are the dark tokens;
    with it set to light, the light ones."""
    for scheme in ("dark", "light"):
        page = dash.open(ROUTES[page_id], ready=SHOWS[page_id], scheme=scheme)
        got = grounds(page)
        assert got["ground"] == TOKENS[scheme]["ground"], f"{scheme}: the ground is {got['ground']}"
        assert d.hex_of(got["sheet"]) in (TOKENS[scheme]["sheet"], TOKENS[scheme]["well"]), f"{scheme}: a sheet is {got['sheet']}"
        assert got["ink"] == TOKENS[scheme]["ink"], f"{scheme}: the ink is {got['ink']}"
        assert d.hex_of(page.evaluate(BEHIND, d.part(page, "topbar").element_handle())) == TOKENS[scheme]["sheet"], "the top bar is not on the sheet colour"


def test_d_56_switching_the_setting_while_open_changes_the_page(dash: Dash, standin: Standin) -> None:
    """D.56: switching the computer's setting while the page is open changes the page, with no
    reload and no request."""
    page = dash.open(ROUTES["P2"], ready="P2", scheme="light")
    page.evaluate("() => { window.__same_load = true; }")
    assert grounds(page)["ground"] == TOKENS["light"]["ground"]
    mark = standin.mark()
    page.emulate_media(color_scheme="dark")
    page.wait_for_function("(c) => getComputedStyle(document.body).backgroundColor === c", arg="rgb(31, 32, 35)")
    got = grounds(page)
    assert (got["ground"], got["ink"]) == (TOKENS["dark"]["ground"], TOKENS["dark"]["ink"])
    page.emulate_media(color_scheme="light")
    page.wait_for_function("(c) => getComputedStyle(document.body).backgroundColor === c", arg="rgb(247, 248, 250)")
    assert page.evaluate("() => window.__same_load === true") and standin.calls(since=mark) == []


SWITCH = re.compile(r"\b(dark|light)\s*(mode|theme)\b|\btheme\b|\bappearance\b|\bcolou?r scheme\b", re.I)


def test_d_56_no_control_switches_it_and_nothing_remembers_a_choice(dash: Dash, standin: Standin) -> None:
    """D.56: no control on any page switches the scheme."""
    for page_id, route in ROUTES.items():
        page = dash.open(route, ready=SHOWS[page_id])
        named = page.locator("button, a, input, select, [role='switch'], [role='button']").evaluate_all(
            """es => es.map(e => [e.textContent, e.getAttribute('title'), e.getAttribute('aria-label'), e.getAttribute('name'), e.id, e.className]
                               .filter(Boolean).join(' '))""")
        assert not [n for n in named if SWITCH.search(n)], f"{page_id} has a control that names the scheme"
        assert page.evaluate("() => document.documentElement.className + ' ' + (document.documentElement.dataset.theme || '') + ' ' + document.body.className").strip() \
            .lower().find("dark") == -1, "the scheme is set by a class, not by the system's setting"


def test_d_56_the_styles_follow_prefers_color_scheme_and_no_script_sets_a_scheme() -> None:
    """D.56: the two sets of tokens are told apart by `prefers-color-scheme` alone: a style
    names it, and no script sets or keeps a scheme."""
    files = d.text_files()
    styles = "\n".join(t for served, t in files.items() if served.endswith(".css"))
    assert re.search(r"@media[^{]*prefers-color-scheme\s*:\s*dark", styles)
    for served, text in files.items():
        if served.endswith((".js", ".mjs")):
            assert not re.search(r"classList\.(add|toggle)\(\s*[\"'](dark|light)|dataset\.theme|data-theme|color-scheme\s*=", text), \
                f"{served} sets a scheme itself"


# ---------------------------------------------------------------- D.57

HEX = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b")
FUNCTION = re.compile(r"\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(([^()]*)\)")
NAMED = re.compile(r"(?<![-\w.#\"'/])(red|green|blue|orange|yellow|purple|pink|brown|black|white|gray|grey|silver|navy|teal|lime|maroon|olive|"
                   r"aqua|fuchsia|crimson|tomato|coral|gold|indigo|violet|salmon|khaki|orchid|tan|cyan|magenta)(?![-\w(])", re.I)


def long_hex(value: str) -> str:
    v = value.lower().lstrip("#")
    if len(v) in (3, 4):
        v = "".join(c * 2 for c in v)
    return "#" + v


def test_d_57_no_style_uses_a_colour_outside_the_tokens() -> None:
    """D.57: every colour written in a served style or script is one of the design's colour tokens.
    The one colour beside them is a shadow's: black or the ink at a low alpha."""
    for served, text in d.text_files().items():
        if not served.endswith((".css", ".js", ".mjs", ".html", "/", ".svg")):
            continue
        plain = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
        for found in HEX.findall(plain):
            value = long_hex(found)
            if len(value) == 9:
                assert value[:7] in d.TOKEN_COLOURS and value[7:] != "ff", f"{served}: {found}"
                continue
            assert value in d.TOKEN_COLOURS, f"{served} uses {found}, which is no token"
        for match in FUNCTION.finditer(plain):
            numbers = [float(n) for n in re.findall(r"[\d.]+", match.group(1))]
            is_shadow = len(numbers) == 4 and numbers[3] <= 0.3 and max(numbers[:3]) <= 40
            assert is_shadow, f"{served} writes the colour {match.group(0)}; only a shadow's low alpha is beside the tokens"
        if served.endswith(".css"):
            for declaration in re.findall(r"(?:color|background|border|outline|fill|stroke|shadow)[\w-]*\s*:\s*([^;}]*)", plain):
                named = NAMED.findall(re.sub(r"var\([^)]*\)", "", declaration))
                assert not named, f"{served} names the colour {named[0]!r}"


def hue_of(colour: str) -> tuple[float, float]:
    r, g, b = (int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, _, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360, s


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_d_57_no_verdict_badge_is_red_or_green(dash: Dash, standin: Standin, scheme: str) -> None:
    """D.57: in either scheme every badge's text and tint are tokens of that scheme, worse is
    the worse token and safer the safer one, and none is red or green."""
    seen: dict[str, int] = {}
    for address in (ROUTES["P1"], ROUTES["P3"], d.change_route(WORSE), d.change_route(f"{S}-compare-8"), ROUTES["P7"]):
        page = dash.open(address, scheme=scheme) if address == ROUTES["P1"] else dash.open(address)
        for badge in d.part(page, "badge").all():
            tone = badge.get_attribute("data-tone")
            seen[tone] = seen.get(tone, 0) + 1
            ink, tint = d.colour(badge), d.hex_of(d.style(badge, "background-color"))
            allowed = set(TOKENS[scheme].values())
            assert ink in allowed, f"{address}: a badge's text is {ink}"
            assert tint in allowed or len(tint) == 9, f"{address}: a badge's tint is {tint}"
            if tone == "worse":
                assert (ink, tint) == (TOKENS[scheme]["worse"], TOKENS[scheme]["worse-tint"])
            if tone == "safer":
                assert (ink, tint) == (TOKENS[scheme]["safer"], TOKENS[scheme]["safer-tint"])
            for colour in (ink, tint[:7]):
                hue, saturation = hue_of(colour)
                assert not (saturation > 0.3 and (hue < 12 or hue > 345)), f"{address}: a badge is red ({colour})"
                assert not (saturation > 0.25 and 75 < hue < 170), f"{address}: a badge is green ({colour})"
            assert d.text_of(badge), "a badge's word is not text"
    assert {"worse", "safer", "neutral"} <= set(seen), f"a tone was never seen: {seen}"


# ---------------------------------------------------------------- D.58

def test_d_58_body_text_is_geist_and_ids_paths_and_commands_geist_mono(dash: Dash, standin: Standin) -> None:
    """D.58: the computed font of body text is Geist, and of ids, paths and commands Geist Mono,
    each loaded from the page's own origin."""
    page = dash.open(ROUTES["P2"] + "?tab=run&stats=1", ready="P2")       # Prove's sentence is inside "How sure": open
    page.evaluate("() => document.fonts.ready")
    first = lambda locator: d.style(locator, "font-family").split(",")[0].strip().strip("\"'")  # noqa: E731
    for locator in (page.locator("body"), d.part(page, "title"), d.part(page, "sentence")):
        assert first(locator) == "Geist"
    for locator in (d.part(page, "ran").locator("code").first, page.locator("main [data-chip]").first, d.part(page, "footer")):
        assert first(locator) == "Geist Mono"
    faces = page.evaluate("() => [...document.fonts].map(f => [f.family.replace(/[\"']/g, ''), f.status])")
    assert ["Geist", "loaded"] in faces and ["Geist Mono", "loaded"] in faces, faces
    assert page.evaluate("() => document.fonts.check('13.5px Geist') && document.fonts.check('12px \"Geist Mono\"')")
    fonts = [r for r in standin.requests if re.search(r"\.(woff2?|ttf|otf)$", r.full_path)]
    assert len({r.full_path for r in fonts}) >= 2 and all(r.full_path.startswith("/_dashboard/") and r.status == 200 for r in fonts)
    assert not [u for u in dash.asked if re.search(r"\.(woff2?|ttf|otf)(\?|$)", u) and not u.startswith(dash.origin + "/_dashboard/")]


def test_d_58_body_text_is_drawn_in_the_bundled_face_not_a_fallback(dash: Dash, standin: Standin) -> None:
    """D.58: the text is really drawn in the bundled face: measured in Geist it is not as wide
    as in the system's own face. (Geist Mono cannot be told this way: every monospaced face
    advances the same.)"""
    page = dash.open(ROUTES["P1"], ready="P1")
    page.evaluate("() => document.fonts.ready")
    widths = page.evaluate("""() => { const c = document.createElement('canvas').getContext('2d'); const text = 'Poisson reads 0123456789 mmmmWWWW';
        const w = f => { c.font = f; return c.measureText(text).width; };
        return [w('16px Geist'), w('16px sans-serif')]; }""")
    assert abs(widths[0] - widths[1]) > 0.5, "Geist is not loaded"


def test_d_58_no_system_font_is_named_ahead_of_the_bundled_ones() -> None:
    """D.58: every `font-family` in a served style begins with Geist or Geist Mono (or a token
    that does), and each of the two is declared once with a file of the dashboard's own."""
    styles = "\n".join(t for served, t in d.text_files().items() if served.endswith(".css"))
    faces = re.findall(r"@font-face\s*\{([^}]*)\}", styles)
    families = [re.search(r"font-family\s*:\s*[\"']?([^;\"']+)", f).group(1).strip() for f in faces]
    assert sorted(set(families)) == ["Geist", "Geist Mono"], families
    for face in faces:
        sources = re.findall(r"url\(\s*[\"']?([^)\"']+)", face)
        assert sources and all(not re.match(r"^([a-z]+:)?//|^data:", s) for s in sources), sources
    tokens = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;}]+)", styles))
    rest = re.sub(r"@font-face\s*\{[^}]*\}", "", styles)
    for value in re.findall(r"font-family\s*:\s*([^;}]+)", rest) + [v for k, v in tokens.items() if re.search(r"font|sans|mono", k)]:
        value = value.strip()
        token = re.match(r"var\((--[\w-]+)", value)
        if token:
            value = tokens[token.group(1)].strip()
        first = value.split(",")[0].strip().strip("\"'")
        assert first in ("Geist", "Geist Mono", "inherit"), f"a font-family begins with {first!r}"


# ---------------------------------------------------------------- D.59

@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_d_59_no_page_scrolls_sideways_and_no_script_fails(dash: Dash, standin: Standin, width: int, scheme: str) -> None:
    """D.59: at 1440 and at 390 wide, in light and in dark, in each engine, no page scrolls
    sideways as a whole and no script error is logged."""
    first = True
    for page_id, route in list(ROUTES.items()) + [("P2", ROUTES["P2"] + f"?scenario={d.SCENARIO}"), ("P8", ROUTES["P8"] + "?tab=timeline"),
                                                  ("P9", ROUTES["P9"] + f"?part={d.PART}"), ("P2", ROUTES["P2"] + "?tab=code")]:
        page = dash.open(route, ready=SHOWS[page_id], width=width, height=900, scheme=scheme) if first else dash.open(route, ready=SHOWS[page_id])
        first = False
        assert page.viewport_size["width"] == width
        assert not d.scrolls_sideways(page), f"{route} scrolls sideways at {width} in {scheme}"
        out = page.evaluate("""() => { const w = document.documentElement.clientWidth;
            return [...document.querySelectorAll('[data-piece="topbar"], [data-piece="tabs"], main, footer')]
                .filter(e => e.getBoundingClientRect().right > w + 1).map(e => (e.hasAttribute('data-running-dot') ? 'running-dot' : e.dataset.piece || e.tagName)); }""")
        assert out == [], f"{route}: {out} sticks out past the window at {width}"
        assert d.text_of(d.part(page, "title"))
    assert dash.errors == []


@pytest.mark.scene("behind")
def test_d_59_the_stopped_and_behind_states_do_not_scroll_sideways_on_a_phone(dash: Dash, standin: Standin) -> None:
    """D.59: nor Setup behind, nor a page with the stopped bar, at 390 wide."""
    page = dash.open(ROUTES["P10"], ready="P10", width=390, height=800)
    assert not d.scrolls_sideways(page)
    page.clock.pause_at(standin.now.replace(second=20))
    standin.stop()
    dash.tick(10)
    d.part(page, "stopped-bar").wait_for(timeout=3000)
    assert not d.scrolls_sideways(page)
    bar = d.box(d.part(page, "stopped-bar"))
    assert bar["r"] <= 391 and bar["w"] > 300


# ---------------------------------------------------------------- D.60

MOVING = """() => [...document.querySelectorAll('*')].flatMap(e => {
    const out = [];
    for (const pseudo of [null, '::before', '::after']) {
        const s = getComputedStyle(e, pseudo);
        const seconds = v => Math.max(...v.split(',').map(t => parseFloat(t) * (t.trim().endsWith('ms') ? 0.001 : 1)));
        if (s.animationName !== 'none' && seconds(s.animationDuration) > 0.001 && s.animationPlayState !== 'paused') out.push('animation ' + s.animationName);
        if (seconds(s.transitionDuration) > 0.001) out.push('transition ' + s.transitionProperty);
    }
    return out.length ? [((e.hasAttribute('data-running-dot') ? 'running-dot' : e.dataset.piece || e.tagName)) + ': ' + out.join(', ')] : []; })"""


def test_d_60_with_reduced_motion_nothing_animates(dash: Dash, standin: Standin) -> None:
    """D.60: with reduced motion set, nothing animates: not the pulsing dot of a running job,
    not the placeholder rows of a loading page, and no transition."""
    job = d.job_for(standin, d.planned(standin), "running")
    page = dash.open(d.run_route(job["name"]), ready="P4", reduced_motion=True)
    assert page.locator("[data-running-dot]").count() == 1
    assert page.evaluate(MOVING) == []
    assert page.evaluate("() => document.getAnimations().filter(a => a.playState === 'running').length") == 0
    hold = standin.hold("GET")
    page = dash.open(ROUTES["P1"], ready=False)
    page.wait_for_selector('main[data-state="loading"]')
    assert page.evaluate(MOVING) == []
    hold.release()
    dash.ready("P1")
    for route in (ROUTES["P2"], ROUTES["P9"], ROUTES["P8"] + "?tab=timeline"):
        assert dash.open(route).evaluate(MOVING) == [], route


def test_d_60_without_it_the_dot_and_the_placeholders_do_animate(dash: Dash, standin: Standin) -> None:
    """D.60: with no such setting the dot pulses and the placeholder rows pulse, so the test
    above holds something."""
    job = d.job_for(standin, d.planned(standin), "running")
    page = dash.open(d.run_route(job["name"]), ready="P4")
    assert any("running-dot" in line and "animation" in line for line in page.evaluate(MOVING)), "the Runs dot does not pulse"
    standin.hold("GET")
    page = dash.open(ROUTES["P1"], ready=False)
    page.wait_for_selector('main[data-state="loading"]')
    assert any("animation" in line for line in page.evaluate(MOVING)), "the placeholder rows do not pulse"


# ---------------------------------------------------------------- D.61

NAMELESS = """() => [...document.querySelectorAll('a[href], button, [role="tab"], [data-chip], [data-cell], [data-piece="bar"]')]
    .filter(e => e.getClientRects().length)
    .filter(e => !((e.innerText || '').trim() || e.getAttribute('aria-label') || e.getAttribute('title')
                   || [...e.querySelectorAll('title')].map(t => t.textContent).join('').trim()
                   || (e.getAttribute('aria-labelledby') && document.getElementById(e.getAttribute('aria-labelledby')))))
    .map(e => e.outerHTML.slice(0, 120))"""

UNREACHABLE = """() => [...document.querySelectorAll('a[href], button, [role="tab"], [aria-expanded], [data-primary], [data-copy]')]
    .filter(e => e.getClientRects().length && !e.disabled)
    .filter(e => e.tabIndex < 0 || !['A', 'BUTTON', 'INPUT', 'SELECT', 'SUMMARY'].includes(e.tagName) && !e.hasAttribute('tabindex'))
    .map(e => e.outerHTML.slice(0, 120))"""

#: Something that answers a click, and that neither is nor holds anything the keyboard can reach.
CLICK_ONLY = """() => [...document.querySelectorAll('main *')].filter(e => !e.closest('a[href], button, input, select, summary, [tabindex]'))
    .filter(e => getComputedStyle(e).cursor === 'pointer' && getComputedStyle(e.parentElement).cursor !== 'pointer')
    .filter(e => !e.querySelector('a[href], button')).map(e => e.outerHTML.slice(0, 100)).slice(0, 5)"""

VIEWS = [*ROUTES.values(), ROUTES["P2"] + f"?scenario={d.SCENARIO}", ROUTES["P8"] + "?tab=timeline", ROUTES["P9"] + f"?part={d.PART}",
         ROUTES["P2"] + "?tab=code"]


def test_d_61_every_button_link_chip_cell_and_bar_has_a_text_name(dash: Dash, standin: Standin) -> None:
    """D.61: every button, link, chip, cell and bar has a text name; a verdict badge's word is
    text, not an image."""
    for route in VIEWS:
        page = dash.open(route)
        assert page.evaluate(NAMELESS) == [], route
        assert page.locator('[data-piece="badge"] img, [data-piece="badge"] svg:only-child').count() == 0
        assert all(d.words(t) for t in d.part(page, "badge").all_inner_texts())
        assert page.locator("img:not([alt])").count() == 0


def test_d_61_every_action_can_be_reached_by_keyboard(dash: Dash, standin: Standin) -> None:
    """D.61: every action is a link or a button that takes the keyboard's focus; nothing that is
    only clickable does an action's work; no tab order is forced."""
    for route in VIEWS:
        page = dash.open(route)
        assert page.evaluate(UNREACHABLE) == [], route
        assert page.evaluate(CLICK_ONLY) == [], f"{route}: something answers a click that the keyboard cannot reach"
        assert page.locator("[tabindex]").evaluate_all("es => es.filter(e => e.tabIndex > 0).length") == 0, f"{route} forces a tab order"


def test_d_61_the_keyboard_walks_the_page_in_reading_order(dash: Dash, standin: Standin) -> None:
    """D.61: pressing Tab moves through a page's actions in the order they are read, and Enter
    on the primary action does what a click does."""
    plan = d.planned(standin)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    wanted = page.evaluate("""() => [...document.querySelectorAll('a[href], button')].filter(e => e.getClientRects().length && !e.disabled && e.tabIndex >= 0)
                                  .map((e, i) => { e.dataset.walk = String(i); return i; })""")
    key = "Alt+Tab" if dash.engine == "webkit" else "Tab"
    page.locator("body").click(position={"x": 2, "y": 2})
    walked: list[int] = []
    for _ in range(len(wanted) + 12):
        page.keyboard.press(key)
        at = page.evaluate("() => document.activeElement && document.activeElement.dataset.walk")
        if at is None:
            continue                                   # the browser's own chrome, or the page's body
        if int(at) in walked:
            break
        walked.append(int(at))
    assert walked == wanted, "Tab does not reach every action in reading order"
    start = page.get_by_role("button", name="Start", exact=True)
    start.focus()
    page.keyboard.press("Enter")
    page.wait_for_function("() => document.querySelector('main').dataset.state === 'running'")
    assert len(standin.calls("O24")) == 1
