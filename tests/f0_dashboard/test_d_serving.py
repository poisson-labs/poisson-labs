"""D.1 to D.9: how the dashboard is served, and what it calls."""

from __future__ import annotations

import fnmatch
import json
import re
import tomllib
from typing import Any

import pytest

import d_support as d
from d_support import ROUTES, S, SHOWS, SWAP, SWAP_RUN, Dash, Standin

#: Every address a visit of "every page" opens: the twelve routes, and each tab and view of them.
EVERY_VIEW = [*ROUTES.values(),
              ROUTES["P2"] + "?tab=code", ROUTES["P2"] + "?tab=run", ROUTES["P2"] + "?stats=1", ROUTES["P2"] + f"?scenario={d.SCENARIO}",
              ROUTES["P7"] + "?stats=1", ROUTES["P7"] + "?change=9", ROUTES["P8"] + "?tab=timeline",
              ROUTES["P9"] + "?view=changes", ROUTES["P9"] + f"?part={d.PART}", d.change_route(d.WORSE), d.change_route(d.NOT_READ)]

NOT_GET_ALLOWED = {"O20", "O23", "O24", "O28", "O14", "O15", "O41", "O19"}
NEVER = {"O8", "O11", "O12", "O17", "O42", "O43", "O45"}


def visit_every_view(dash: Dash) -> None:
    for route in EVERY_VIEW:
        dash.open(route)


# ---------------------------------------------------------------- D.1

@pytest.mark.parametrize("page_id", list(ROUTES))
def test_d_1_each_route_answers_200_and_shows_its_page(dash: Dash, standin: Standin, page_id: str) -> None:
    """D.1: each of the twelve routes answers 200 with a session, and shows its own page with
    its title."""
    page = dash.new_page(dash.new_context())
    reply = page.goto(dash.origin + ROUTES[page_id])
    assert reply.status == 200 and reply.headers["content-type"].startswith("text/html")
    dash.ready(SHOWS[page_id], page)
    assert d.page_id(page) == SHOWS[page_id]
    title = d.text_of(d.part(page, "title"))
    assert title, "the page head has no title"
    expected = {"P2": "#12", "P4": "#12", "P5": "base-1", "P7": d.SCENARIO, "P8": d.SCENARIO}.get(page_id, d.TITLES.get(page_id))
    assert expected in title, f"{page_id} is titled {title!r}"
    if page_id == "P8":
        assert str(d.SEED) in title, "a conversation is named by its scenario and its seed"
    assert page.locator("h1").count() == 1 and d.part(page, "title").evaluate("e => e.tagName") == "H1"


def test_d_1_the_twelve_routes_are_the_ones_the_servers_loader_lists() -> None:
    """D.1 (with F0.71): the routes these tests open are the twelve `backend.pages` holds, built
    as the server's loader builds them from the fixture's manifest."""
    source = (d.REPO / "tests" / "contract" / "local_server.py").read_text(encoding="utf-8")
    body = source[source.index("def pages(self)"):source.index("PAGE_IDS")]
    templates = re.findall(r'f?"(/[^"]*)"', body)
    assert len(templates) == 12, templates
    manifest = json.loads((d.REPO / "contract-tests/src/poisson_contract_tests/fixture/fixture.json").read_text(encoding="utf-8"))
    swap = next(c for c in manifest["prove"]["comparisons"] if c["role"] == "model_swap")
    values = {"s": manifest["system"]["name"], "number": swap["name"].rsplit("-", 1)[1], "swap['after']": swap["after"],
              "m['prove']['baseline']['name']": manifest["prove"]["baseline"]["name"], "scenario": manifest["system"]["scenarios"][0]}
    built = [re.sub(r"\{([^}]+)\}", lambda m: values[m.group(1)], t) for t in templates]
    assert built == list(ROUTES.values())


# ---------------------------------------------------------------- D.2

def test_d_2_no_page_asks_any_origin_but_its_own(dash: Dash, standin: Standin) -> None:
    """D.2 (with LT10): loading every route, tab and view asks nothing of any origin but the
    page's own."""
    visit_every_view(dash)
    assert dash.asked, "the browser asked for nothing at all"
    assert dash.foreign == []
    assert all(url.startswith(dash.origin + "/") for url in dash.asked)


@pytest.mark.scene("behind")
def test_d_2_no_page_asks_another_origin_with_setup_changes_pending(dash: Dash, standin: Standin) -> None:
    """D.2: nor in the scene where the setup file is behind."""
    for page_id in ("P1", "P10", "P2"):
        dash.open(ROUTES[page_id])
    assert dash.foreign == []


#: An address that names a host. XML's namespace names are names, not addresses anything follows.
ABSOLUTE = re.compile(r"""(?:[a-z][a-z0-9+.-]*:)?//[A-Za-z0-9.-]+\.[A-Za-z]{2,}[^\s"'`<>)]*|mailto:[^\s"'`<>)]+""")
NAMESPACE = re.compile(r"^http://www\.w3\.org/(2000/svg|1999/xhtml|1999/xlink|1998/Math/MathML|XML/1998/namespace)$")


def test_d_2_the_only_absolute_addresses_are_the_cloud_link_and_the_mail_link() -> None:
    """D.2: in the document, the scripts and the styles, the only addresses that name a host are
    the Poisson Cloud link and the `mailto:` link."""
    found: dict[str, list[str]] = {}
    for served, text in d.text_files().items():
        if served.lower().endswith(".txt"):
            continue                                  # the fonts' licence, which names its own home
        for address in ABSOLUTE.findall(text):
            if not NAMESPACE.match(address):
                found.setdefault(address, []).append(served)
    mail = [a for a in found if a.startswith("mailto:")]
    web = [a for a in found if not a.startswith("mailto:")]
    assert mail and all(a.split("?")[0] == "mailto:work@poissonlabs.ai" for a in mail), found
    assert len(web) <= 1, f"more than the one Poisson Cloud link: {found}"
    for address in web:
        assert re.match(r"^https://([a-z0-9-]+\.)*poissonlabs\.ai(/|$)", address), f"{address} in {found[address]} is no Poisson Cloud link"


# ---------------------------------------------------------------- D.3

def test_d_3_no_call_carries_a_token_and_no_storage_holds_one(dash: Dash, standin: Standin) -> None:
    """D.3 (with LT12): across every page no call carries `Authorization`, and nothing a script
    can read (the cookie jar it sees, either storage) holds anything."""
    visit_every_view(dash)
    assert standin.calls(), "the pages called nothing"
    assert [r for r in standin.requests if "authorization" in r.headers] == []
    seen = dash.page.evaluate("() => [document.cookie, JSON.stringify(Object.entries(localStorage)), JSON.stringify(Object.entries(sessionStorage))]")
    assert seen == ["", "[]", "[]"], "a script can read the session, or something was stored"


def test_d_3_no_served_file_holds_a_token_or_reads_the_cookie() -> None:
    """D.3: no served file sets `Authorization`, names a bearer token, reads the cookie jar or
    names the token's file."""
    for served, text in d.text_files().items():
        if served.lower().endswith(".txt"):
            continue
        for word in ("Authorization", "Bearer ", "document.cookie", ".poisson/lab/token", "service.address"):
            assert word.lower() not in text.lower(), f"{served} holds {word!r}"


# ---------------------------------------------------------------- D.4

def test_d_4_every_dashboard_file_is_served_with_the_policy_and_no_inline_script_runs(dash: Dash, standin: Standin) -> None:
    """D.4: every dashboard file comes with `default-src 'self'`, and across every page nothing
    the policy refuses is tried: no inline script, no inline style, no handler attribute."""
    policies: dict[str, str | None] = {}
    context = dash.new_context()
    page = dash.new_page(context)
    page.on("response", lambda r: policies.__setitem__(r.url, r.headers.get("content-security-policy"))
            if "/api/v1/" not in r.url else None)
    dash.context, dash.page = context, page
    refused: list[str] = []
    for route in EVERY_VIEW:
        dash.open(route)
        refused += dash.csp_violations()
        handlers = page.evaluate("""() => [...document.querySelectorAll('*')].flatMap(e => [...e.attributes]
            .filter(a => /^on/i.test(a.name) || /^\\s*javascript:/i.test(a.value)).map(a => e.tagName + ' ' + a.name))""")
        assert handlers == [], f"{route}: handler attributes {handlers}"
        assert page.locator("script:not([src])").count() == 0, f"{route}: an inline script is in the page"
        assert page.locator("style").count() == 0, f"{route}: an inline style sheet is in the page"
    assert refused == [], f"the policy refused: {refused[:5]}"
    assert any("/_dashboard/" in url for url in policies), "no dashboard file was loaded"
    for url, policy in policies.items():
        assert policy and "default-src 'self'" in policy, f"{url} came without the policy"
        assert "unsafe-inline" not in policy and "unsafe-eval" not in policy and "http" not in policy


def test_d_4_the_document_has_no_inline_script_style_or_handler() -> None:
    """D.4: the HTML document itself holds no script text, no style sheet, no `style` or `on…`
    attribute and no `javascript:` address; no script builds code from text."""
    files = d.text_files()
    html = files["/"]
    for script in re.findall(r"<script\b([^>]*)>(.*?)</script>", html, flags=re.S | re.I):
        assert "src=" in script[0] and not script[1].strip(), "an inline script is in the document"
    assert not re.search(r"<style\b", html, flags=re.I), "an inline style sheet is in the document"
    assert not re.search(r"<[^>]+\s(on[a-z]+|style)\s*=", html, flags=re.I), "a handler or style attribute is in the document"
    assert "javascript:" not in html.lower()
    for served, text in files.items():
        if served.endswith((".js", ".mjs")):
            assert not re.search(r"\beval\s*\(|new\s+Function\s*\(|set(Timeout|Interval)\s*\(\s*[\"'`]", text), f"{served} builds code from text"


# ---------------------------------------------------------------- D.5

HOSTS = re.compile(r"unpkg|jsdelivr|cdnjs|\bcdn\b|cdn\.|googleapis|gstatic|fonts\.google|typekit|fontshare|bunny\.net|npmjs|"
                   r"node_modules|esm\.sh|skypack|bootstrapcdn|cloudflare|jspm|require\s*\(\s*[\"'][^./]", re.I)


def test_d_5_no_served_file_names_a_package_manager_a_cdn_or_a_font_host() -> None:
    """D.5: no served file references a package manager, a CDN or a font host, and the folder
    holds no package file."""
    for served, text in d.text_files().items():
        if served.lower().endswith(".txt"):
            continue
        found = HOSTS.search(text)
        assert not found, f"{served} holds {found.group(0)!r}"
        assert not re.search(r"@import\s+(url\()?[\"']?(https?:)?//", text), f"{served} imports a style from a host"
    names = {p.name for p in d.served_files().values()}
    assert not names & {"package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb"}, names


def test_d_5_the_wheel_holds_every_file_a_page_loads(dash: Dash, standin: Standin) -> None:
    """D.5: every file a page loads is a plain file inside the package's `dashboard` folder,
    which the wheel takes whole: nothing in the build's configuration leaves one out."""
    visit_every_view(dash)
    loaded = sorted({r.full_path for r in standin.requests if r.full_path.startswith("/_dashboard/")})
    assert loaded, "no page loaded a file from /_dashboard/"
    files = d.served_files()
    assert [r for r in standin.requests if r.full_path.startswith("/_dashboard/") and r.status != 200] == []
    folder = d.dashboard_folder()
    project = tomllib.loads((d.REPO / "pyproject.toml").read_text(encoding="utf-8"))
    wheel = project["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert wheel.get("packages") == ["src/poisson_labs"] and not wheel.get("exclude") and not wheel.get("only-include")
    assert not project["tool"]["hatch"]["build"].get("exclude")
    ignored = [line.strip() for line in (d.REPO / ".gitignore").read_text(encoding="utf-8").splitlines()
               if line.strip() and not line.startswith("#")]
    for served in loaded:
        file = files[served]
        assert file.is_file() and not file.is_symlink() and folder.resolve() in file.resolve().parents
        relative = ("src/poisson_labs/dashboard/" + file.relative_to(folder).as_posix())
        for pattern in ignored:
            hit = any(fnmatch.fnmatch(part, pattern.strip("/")) for part in relative.split("/")) or fnmatch.fnmatch(relative, pattern.lstrip("/"))
            assert not hit, f"{relative} is ignored by .gitignore's {pattern!r}, so the wheel would leave it out"
    fonts = [p for p in files.values() if p.suffix in (".woff2", ".woff", ".ttf", ".otf")]
    licences = [p for p in files.values() if p.name.upper().startswith(("OFL", "LICENSE", "LICENCE"))]
    assert len(fonts) >= 2 and licences, "the two fonts and their licence file are in the folder"


# ---------------------------------------------------------------- D.6

def test_d_6_the_page_stores_nothing(dash: Dash, standin: Standin) -> None:
    """D.6: after every page has been opened, local storage, session storage, IndexedDB, the
    cache store and the service workers are all empty."""
    visit_every_view(dash)
    kept = dash.page.evaluate("""async () => ({
        local: Object.keys(localStorage), session: Object.keys(sessionStorage),
        databases: (self.indexedDB && indexedDB.databases) ? (await indexedDB.databases()).map(d => d.name) : [],
        caches: self.caches ? await caches.keys() : [],
        workers: navigator.serviceWorker ? (await navigator.serviceWorker.getRegistrations()).length : 0 })""")
    assert kept == {"local": [], "session": [], "databases": [], "caches": [], "workers": 0}
    assert [r for r in standin.requests if r.headers.get("service-worker")] == []


def test_d_6_no_served_script_names_a_store() -> None:
    """D.6: no served script names local storage, session storage, IndexedDB, a cache store or a
    service worker."""
    for served, text in d.text_files().items():
        if served.endswith((".js", ".mjs", ".html", "/")):
            for word in ("localStorage", "sessionStorage", "indexedDB", "serviceWorker", "caches.open", "document.cookie"):
                assert word not in text, f"{served} names {word}"


# ---------------------------------------------------------------- D.7

def not_get(standin: Standin, since: int = 0) -> list[str]:
    return [r.call or r.target for r in standin.calls(since=since) if r.method != "GET"]


def test_d_7_visiting_every_page_changes_nothing(dash: Dash, standin: Standin) -> None:
    """D.7: across a session that opens every page and presses nothing, the only calls that are
    not `GET` are O41 and O19; nothing is planned, started, stopped, accepted or skipped."""
    plan = d.planned(standin)
    visit_every_view(dash)
    dash.open(d.run_route(plan["name"]))
    sent = set(not_get(standin))
    assert sent <= {"O41", "O19"}, f"a page sent {sorted(sent)} on its own"
    assert "O41" in sent, "the change's page never asked O41 for its lines"


def test_d_7_start_is_sent_only_after_a_click_on_start(dash: Dash, standin: Standin) -> None:
    """D.7: a plan's page sends O24 only when Start is clicked, once, and does not ask
    again first."""
    plan = d.planned(standin)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    assert d.state(page) == "planned"
    dash.tick(6)
    assert standin.calls("O24") == []
    page.get_by_role("button", name="Start", exact=True).click()
    page.wait_for_function("() => document.querySelector('main').dataset.state !== 'planned'")
    standin.settle()
    started = standin.calls("O24")
    assert [r.path for r in started] == [f"/plans/{plan['name']}/start"]
    assert started[0].headers.get("idempotency-key")
    assert page.locator('[role="alertdialog"]').count() == 0 and dash.dialogs == []


def test_d_7_stop_asks_once_and_is_sent_only_after_it(dash: Dash, standin: Standin) -> None:
    """D.7: Stop asks once in the page. Cancelling sends nothing; confirming sends one O28."""
    job = d.job_for(standin, d.planned(standin), "running")
    page = dash.open(d.run_route(job["name"]), ready="P4")
    assert d.state(page) == "running"
    page.get_by_role("button", name="Stop", exact=True).click()
    asks = page.locator('[role="alertdialog"]')
    asks.wait_for()
    asks.locator("[data-cancel]").click()
    standin.settle()
    assert standin.calls("O28") == [] and asks.count() == 0
    page.get_by_role("button", name="Stop", exact=True).click()
    asks.locator("[data-confirm]").click()
    page.wait_for_function("() => document.querySelector('main').dataset.state === 'stopped'")
    assert [r.path for r in standin.calls("O28")] == [f"/jobs/{job['name']}/stop"]
    assert dash.dialogs == [], "the browser's own confirm was used"


@pytest.mark.scene("behind")
def test_d_7_accept_and_skip_are_sent_only_after_their_clicks(dash: Dash, standin: Standin) -> None:
    """D.7: Setup sends O14 only on Accept, with no second question, and O15 only on Skip,
    after asking once."""
    changes = [c["id"] for c in standin.lists[f"/systems/{S}/setup/changes"]["items"]]
    page = dash.open(ROUTES["P10"], ready="P10")
    assert d.state(page) == "behind" and standin.calls("O14", "O15") == []
    first = page.locator(f'[data-setup-change="{changes[0]}"]')
    first.get_by_role("button", name="Accept", exact=True).click()
    page.wait_for_function("(id) => !document.querySelector(`[data-setup-change=\"${id}\"] button:not([disabled])`)", arg=changes[0])
    standin.settle()
    assert [r.path for r in standin.calls("O14")] == [f"/systems/{S}/setup/changes/{changes[0]}/accept"]
    assert standin.calls("O15") == [] and dash.dialogs == []
    second = page.locator(f'[data-setup-change="{changes[1]}"]')
    second.get_by_role("button", name="Skip", exact=True).click()
    asks = page.locator('[role="alertdialog"]')
    asks.wait_for()
    assert standin.calls("O15") == []
    asks.locator("[data-confirm]").click()
    standin.settle()
    assert [r.path for r in standin.calls("O15")] == [f"/systems/{S}/setup/changes/{changes[1]}/skip"]
    assert len(standin.calls("O14")) == 1


def test_d_7_run_simulation_plans_and_starts_nothing(dash: Dash, standin: Standin) -> None:
    """D.7: "Run simulation" on Changes calls O20, opens the plan on P4, and starts nothing."""
    page = dash.open(ROUTES["P1"], ready="P1")
    before = {p["name"] for p in standin.lists[f"/systems/{S}/plans"]["items"]}
    page.get_by_role("button", name="Run simulation").or_(page.get_by_role("link", name="Run simulation")).first.click()
    dash.ready("P4")
    made = [p for p in standin.lists[f"/systems/{S}/plans"]["items"] if p["name"] not in before]
    assert len(made) == 1 and len(standin.calls("O20")) == 1
    assert d.path_of(page) == d.run_route(made[0]["name"]) and d.state(page) == "planned"
    assert standin.calls("O24") == [] and set(not_get(standin)) <= {"O20", "O41", "O19"}


# ---------------------------------------------------------------- D.8

def press_everything(dash: Dash, standin: Standin) -> None:
    """A session that opens every page and uses each of the four things that change something."""
    visit_every_view(dash)
    plan = d.planned(standin)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    page.get_by_role("button", name="Start", exact=True).click()
    page.wait_for_function("() => document.querySelector('main').dataset.state === 'running'")
    page.get_by_role("button", name="Stop", exact=True).click()
    page.locator('[role="alertdialog"] [data-confirm]').click()
    page.wait_for_function("() => document.querySelector('main').dataset.state === 'stopped'")
    standin.settle()


def test_d_8_no_page_makes_a_call_it_must_not(dash: Dash, standin: Standin) -> None:
    """D.8: across a session that opens every page and starts and stops a run, no call is O8,
    O11, O12, O17, O42, O43 or O45, and none is anything but an open call of the contract."""
    press_everything(dash, standin)
    calls = standin.calls()
    assert [r for r in calls if r.call in NEVER] == []
    assert [r.target for r in calls if r.call is None] == [], "a call that is no open call: a cloud call, or a path of its own"
    assert {r.call for r in calls if r.method != "GET"} <= NOT_GET_ALLOWED


def test_d_8_no_served_file_names_a_call_it_must_not_make() -> None:
    """D.8: no served file holds the path of O8's, O10's, O11's, O17's, O42's, O43's or O45's
    call, or of a cloud call."""
    for served, text in d.text_files().items():
        if served.lower().endswith(".txt"):
            continue
        for path in ("/session/code", "/imports", "/results/", "/setup/proposals", "/setup/check", "/whoami", "/send", "/api/v1/cloud"):
            assert not re.search(re.escape(path) + r"(?![A-Za-z-])", text), f"{served} holds {path}"


# ---------------------------------------------------------------- D.9

def test_d_9_text_is_asked_only_after_the_transcript_tab_is_opened(dash: Dash, standin: Standin) -> None:
    """D.9: with the Timeline open, O40 is not called. Opening the Transcript tab calls it, with
    the content header, once for the conversation and once for the other side of its pair, which
    is shown beside it; and no other call carries that header."""
    page = dash.open(ROUTES["P8"] + "?tab=timeline", ready="P8")
    dash.tick(3)
    assert standin.calls("O40") == [], "the text was read before the Transcript tab was opened"
    page.get_by_role("tab", name="Transcript").click()
    page.wait_for_function("() => (document.querySelector('[data-piece=\"transcript\"]') || {dataset: {}}).dataset.state === 'text'")
    standin.settle()
    asked = standin.calls("O40")
    assert sorted(r.path for r in asked) == sorted(d.text_paths(standin))
    assert all(r.headers.get("x-poisson-content") == "yes" for r in asked)
    assert [r.target for r in standin.requests if "x-poisson-content" in r.headers and r.call != "O40"] == []


def test_d_9_no_other_page_asks_for_text(dash: Dash, standin: Standin) -> None:
    """D.9: no page but a conversation's asks O40, and a conversation's own call carries the
    header."""
    for route in [r for r in EVERY_VIEW if "/conversations/" not in r]:
        dash.open(route)
    assert standin.calls("O40") == []
    dash.open(ROUTES["P8"], ready="P8")
    assert all(r.headers.get("x-poisson-content") == "yes" for r in standin.calls("O40"))
    assert [r.target for r in standin.requests if "x-poisson-content" in r.headers and r.call != "O40"] == []
