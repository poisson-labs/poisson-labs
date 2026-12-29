"""What the dashboard's test modules share: where the dashboard's files are, the browser driver,
what a test reads off a page, and the states a stand-in is put in.

It shares no code with any build. The names a test finds things by (`data-page`, `data-piece`,
`data-chip` and the rest) are listed in this folder's README, "What the tests find things by".
"""

from __future__ import annotations

import copy
import datetime as dt
import importlib
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Iterable

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE / "standin"))

import api  # noqa: E402
from api import Standin  # noqa: E402,F401

ENGINES = ("chromium", "firefox", "webkit")
S = "cs-agents"                              # the fixture's system
BASE = f"{S}-base-1"                         # its baseline run
SWAP = f"{S}-compare-12"                     # the model swap: both sides captured, verdict "higher"
SWAP_RUN = f"{S}-arm-12"
WORSE = f"{S}-compare-9"                     # ends "worse"
NO_CHANGE = f"{S}-compare-3"
TOO_SMALL = f"{S}-compare-4"
NOT_READ = f"{S}-compare-10"                 # a `diff/2` document
GONE = f"{S}-compare-2"                      # measured, and no longer among the 10
PART = "service:orders-api"                  # the map's node id of the part `orders-api`
PART_NAME = "orders-api"
SCENARIO = "refund-simple"
SEED = 101

LIMIT_SENTENCE = re.compile(r"This run catches a change of \d+(\.\d)? points or more at least 4 times in 5, and can miss a smaller one\.")
OPENS_FROM_TERMINAL = "This page opens from your terminal. Run poisson up and it opens here."
STOPPED_TITLE = "The local server is stopped. Run poisson up."
NOT_RECORDED_TITLE = "This run was not started through the lab, so the lab has no record of who started it."
FOOTER_SENTENCE = "this page reads local files and makes no calls to Poisson"
CLOUD_MAIL = "mailto:work@poissonlabs.ai?subject=Poisson%20Cloud%20access"
CLOUD_PAGE = "https://poissonlabs.ai/platform/"         # P12's Poisson Cloud page (the 402's `next`)

#: The dashboard's twelve routes for the fixture, by page id.
ROUTES = {
    "P1": f"/{S}/changes", "P2": f"/{S}/changes/12", "P3": f"/{S}/runs", "P4": f"/{S}/runs/{SWAP_RUN}",
    "P5": f"/{S}/baselines/{BASE}", "P6": f"/{S}/scenarios", "P7": f"/{S}/scenarios/{SCENARIO}",
    "P8": f"/{S}/runs/{SWAP_RUN}/conversations/{SCENARIO}:{SEED}", "P9": f"/{S}/map", "P10": f"/{S}/setup",
    "P11": "/systems", "P12": "/cloud",
}
#: The page each of those addresses shows. A finished comparison run's address shows its change.
SHOWS = {**{k: k for k in ROUTES}, "P4": "P2"}
TITLES = {"P1": "Changes", "P3": "Runs", "P6": "Scenarios", "P9": "System map", "P10": "Setup",
          "P11": "Systems on this machine", "P12": "Poisson Cloud"}

#: The design's colour tokens: every colour a style may hold, light and dark.
TOKENS = {
    "light": {"ground": "#f7f8fa", "sheet": "#ffffff", "line": "#e2e5eb", "well": "#f1f3f7", "ink": "#171a21", "soft": "#4b5261",
              "muted": "#858c9a", "primary": "#2a4dd0", "primary-hover": "#2443b8", "worse": "#b4470c", "worse-tint": "#fdf0e6",
              "safer": "#2a4dd0", "safer-tint": "#e9edfc", "neutral": "#5d6472", "neutral-tint": "#eff1f5", "cell": "#cdd5ec",
              "cell-baseline": "#e3e7f2", "cell-fail": "#e06a1b", "diff-in": "#e9edfc", "diff-out": "#fdf0e6"},
    "dark": {"ground": "#1f2023", "sheet": "#27282c", "line": "#393a40", "well": "#2f3035", "ink": "#ececef", "soft": "#b4b5bd",
             "muted": "#868790", "primary": "#4a6cf0", "primary-hover": "#5a7af5", "link": "#9db2ff", "worse": "#ffab70",
             "worse-tint": "#46301f", "safer": "#9db2ff", "safer-tint": "#263058", "neutral": "#a3a4ad", "neutral-tint": "#33343a",
             "cell": "#4a5478", "cell-baseline": "#3a3d4a", "cell-fail": "#f08a3c", "diff-in": "#263058", "diff-out": "#46301f"},
}
TOKEN_COLOURS = {v for scheme in TOKENS.values() for v in scheme.values()}


# ---------------------------------------------------------------- the dashboard's files

def dashboard_folder() -> Path:
    """Where the dashboard's files are: the folder `dashboard` of the installed or checked-out
    package `poisson_labs`. `index.html` is the one document; every other file there is served
    under `/_dashboard/` at its own relative path."""
    package = importlib.import_module("poisson_labs")
    return Path(package.__file__).resolve().parent / "dashboard"


def built() -> bool:
    try:
        return (dashboard_folder() / "index.html").is_file()
    except ImportError:
        return False


def must_be_built() -> None:
    """Without the dashboard's files, each test fails here, for the one reason."""
    folder = dashboard_folder()
    assert (folder / "index.html").is_file(), f"the dashboard is not built: there is no {folder / 'index.html'}"


def served_files() -> dict[str, Path]:
    """Every file the dashboard is made of, by the path it is served at."""
    folder = dashboard_folder()
    out = {"/": folder / "index.html"}
    for p in sorted(folder.rglob("*")):
        if p.is_file() and p.name != "index.html" and "__pycache__" not in p.parts and p.suffix != ".py":
            out[api.FILES + p.relative_to(folder).as_posix()] = p
    return out


def text_files() -> dict[str, str]:
    """The served files that are text (the document, scripts, styles, the licence), read."""
    out = {}
    for served, p in served_files().items():
        if p.suffix.lower() in (".html", ".js", ".mjs", ".css", ".txt", ".svg", ".json", ".md", ""):
            out[served] = p.read_text(encoding="utf-8")
    return out


# ---------------------------------------------------------------- words and numbers

def words(text: str | None) -> str:
    """Text as plain words: backticks out, every run of white space one space."""
    return re.sub(r"\s+", " ", (text or "").replace("`", "").replace(" ", " ")).strip()


NUMBER = re.compile(r"(?<![\w.])[-−+]?\$?\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> list[str]:
    """Each number written in a text, as written, without a sign, a currency mark or a comma."""
    return [m.group(0).lstrip("-−+$").replace(",", "") for m in NUMBER.finditer(text)]


def every_number(value: Any, out: set[float] | None = None) -> set[float]:
    """Every number in an answer: each numeric value, each number written inside a string, and
    the length of each list (a count of records)."""
    out = set() if out is None else out
    if isinstance(value, bool) or value is None:
        return out
    if isinstance(value, (int, float)):
        out.add(float(value))
    elif isinstance(value, str):
        for n in numbers_in(value):
            out.add(float(n))
    elif isinstance(value, dict):
        for k, v in value.items():
            every_number(k, out)
            every_number(v, out)
    elif isinstance(value, (list, tuple)):
        out.add(float(len(value)))
        for v in value:
            every_number(v, out)
    return out


# ---------------------------------------------------------------- the driver

INIT_SCRIPT = r"""
(() => {
  window.__copied = [];
  window.__csp = [];
  try {
    const clip = navigator.clipboard;
    if (clip && clip.writeText) {
      const real = clip.writeText.bind(clip);
      clip.writeText = (text) => { window.__copied.push(String(text)); return real(text).catch(() => undefined); };
    }
  } catch (e) {}
  document.addEventListener('copy', (e) => {
    const given = e.clipboardData && e.clipboardData.getData('text/plain');
    window.__copied.push(given || String(document.getSelection()));
  }, true);
  document.addEventListener('securitypolicyviolation', (e) => {
    window.__csp.push(e.violatedDirective + ' ' + (e.blockedURI || '') + ' ' + (e.sourceFile || ''));
  });
})();
"""


#: Lines a browser writes of its own accord when a fetch fails (a 404, a refused connection, a
#: fetch cut off by leaving the page). They are the browser's, not a failure of the page's script.
NOT_THE_PAGES = re.compile(r"Failed to load resource|NetworkError|net::ERR_|due to access control checks|Load failed|"
                           r"Could not connect to (the server|localhost)|the server responded with a status")


class Dash:
    """One browser engine driving the dashboard against one stand-in.

    `open(route)` loads a route in a context that has a session, the fixture's clock and nothing
    else. Everything the browser asks for is seen: `foreign` holds every request to an origin
    that is not the stand-in's (each is refused), `errors` every script error and error line.
    """

    def __init__(self, standin: Standin, browser: Any, engine: str):
        self.standin = standin
        self.browser = browser
        self.engine = engine
        self.contexts: list[Any] = []
        self.context: Any = None
        self.page: Any = None
        self.errors: list[str] = []
        self.foreign: list[str] = []
        self.asked: list[str] = []
        self.dialogs: list[str] = []
        self.not_the_pages: list[str] = []
        self.allow_errors: Callable[[str], bool] = lambda text: False
        # Every request goes through the route guard below, a Python handler that runs only while
        # the test is inside a Playwright call. The stand-in's own `settle` sleeps in plain Python,
        # so a request the page starts just after a click would be held until after the test had
        # looked. Settling waits through Playwright instead, which lets the guard pass each
        # request on.
        self._settle_plainly = standin.settle
        standin.settle = self.settle

    @property
    def origin(self) -> str:
        return self.standin.origin

    def new_context(self, *, session: bool = True, scheme: str = "light", width: int = 1440, height: int = 900,
                    reduced_motion: bool = False, clock: bool = True) -> Any:
        context = self.browser.new_context(viewport={"width": width, "height": height}, color_scheme=scheme,
                                           reduced_motion="reduce" if reduced_motion else "no-preference",
                                           locale="en-US", timezone_id="UTC", service_workers="allow")
        context.set_default_timeout(10_000)
        if session:
            context.add_cookies([self.standin.cookie()])
        if clock:
            context.clock.install(time=self.standin.now)
        context.add_init_script(INIT_SCRIPT)

        def guard(route: Any) -> None:
            url = route.request.url
            self.asked.append(url)
            if url.startswith(self.origin + "/") or url == self.origin:
                route.continue_()
            else:
                self.foreign.append(url)
                route.abort()

        context.route("**/*", guard)
        self.contexts.append(context)
        return context

    def new_page(self, context: Any = None) -> Any:
        page = (context or self.context).new_page()
        page.on("pageerror", self._script_error)
        page.on("console", lambda m: self._console(m))
        page.on("dialog", lambda d: (self.dialogs.append(d.message), d.dismiss()))
        return page

    def _script_error(self, error: Any) -> None:
        """An error thrown in the page fails the test, with one exception.

        The driver checks where a click will land by calling `elementsFromPoint` from a
        listener of its own inside the page. In WebKit, on a loaded machine, that call was seen
        to throw "The provided value is non-finite" (three times in some 3,000 page tests), and
        the browser reports it as the page's. It is left out only when it has WebKit's own
        words and its stack names no file of the page: the same error from a page's own
        script has that script in its stack, and fails the test."""
        text = f"{getattr(error, 'name', '') or 'Error'}: {getattr(error, 'message', '') or error}"
        stack = getattr(error, "stack", "") or ""
        if NOT_THE_PAGES.search(text):
            return
        if "The provided value is non-finite" in text and self.origin not in stack and "/_dashboard/" not in stack:
            self.not_the_pages.append(f"{text}\n{stack}")
            return
        self.errors.append(f"script error: {text}\n{stack}".rstrip())

    def _console(self, message: Any) -> None:
        if message.type != "error":
            return
        text = message.text
        # A browser writes a line of its own for a failed fetch (a 404, a refused connection).
        # That is the browser's, not the page's; a script error is caught as `pageerror`.
        if NOT_THE_PAGES.search(text):
            return
        if not self.allow_errors(text):
            self.errors.append(f"console error: {text}")

    def settle(self, quiet: float = 0.15, timeout: float = 10.0) -> None:
        """Wait until no request has been in flight for a moment, as the stand-in's `settle`
        does, but waiting through Playwright so that the route guard can pass requests on."""
        page = self.page
        if page is None or page.is_closed():
            return self._settle_plainly(quiet=quiet, timeout=timeout)
        standin = self.standin
        deadline = time.monotonic() + timeout
        last = len(standin.requests)
        since = time.monotonic()
        while time.monotonic() < deadline:
            if standin._inflight or len(standin.requests) != last:
                last, since = len(standin.requests), time.monotonic()
            elif time.monotonic() - since >= quiet:
                return
            page.wait_for_timeout(20)

    def open(self, route: str, *, ready: bool | str | None = True, **context: Any) -> Any:
        """Open a route in a fresh page. With `ready` the call returns once the page has left
        its loading state (a page id waits for that page)."""
        if self.context is None or context:
            self.context = self.new_context(**context)
            self.page = None
        if self.page is None:
            self.page = self.new_page()
        self.page.goto(self.origin + route, wait_until="load")
        if ready:
            self.ready(None if ready is True else ready)
        return self.page

    def ready(self, page_id: str | None = None, page: Any = None, timeout: float = 10_000) -> Any:
        """Wait until the page shows a page that is not loading, and the stand-in is quiet."""
        page = page or self.page
        page.wait_for_function(
            """(id) => { const m = document.querySelector('main[data-page]');
                         return !!m && (!id || m.dataset.page === id) && !!m.dataset.state && m.dataset.state !== 'loading'; }""",
            arg=page_id, timeout=timeout)
        self.standin.settle()
        page.wait_for_function("() => { const m = document.querySelector('main[data-page]'); return !!m && m.dataset.state !== 'loading'; }",
                               timeout=timeout)
        return page

    def tick(self, seconds: float, step: float = 0.5, page: Any = None) -> None:
        """Let `seconds` of the page's own time pass, a step at a time, letting each step's
        requests finish."""
        page = page or self.page
        done = 0.0
        while done < seconds - 1e-9:
            now = min(step, seconds - done)
            page.clock.run_for(int(now * 1000))
            done += now
            self.standin.settle(quiet=0.06)

    def close(self) -> None:
        for context in self.contexts:
            try:
                context.close()
            except Exception:
                pass
        self.contexts.clear()

    # ---- what a page left behind

    def copied(self, page: Any = None) -> list[str]:
        return (page or self.page).evaluate("() => window.__copied")

    def csp_violations(self, page: Any = None) -> list[str]:
        return (page or self.page).evaluate("() => window.__csp")


# ---------------------------------------------------------------- reading a page

def main(page: Any) -> Any:
    return page.locator("main[data-page]")


def page_id(page: Any) -> str:
    return main(page).get_attribute("data-page")


def state(page: Any) -> str:
    return main(page).get_attribute("data-state")


def part(page: Any, name: str, scope: Any = None) -> Any:
    return (scope or page).locator(f'[data-piece="{name}"]')


def text_of(locator: Any) -> str:
    return words(locator.inner_text())


def main_text(page: Any) -> str:
    return text_of(main(page))


def whole_text(page: Any) -> str:
    return words(page.locator("body").inner_text())


def fact(page: Any, key: str) -> Any:
    return page.locator(f'[data-piece="band"] [data-fact="{key}"]')


def primary(page: Any) -> Any:
    return page.locator("[data-primary]")


def chips(page: Any, kind: str | None = None, scope: str = "body") -> list[dict]:
    """Every chip under `scope`: its kind, name, where it leads, and whether it is muted."""
    got = page.evaluate(
        """([scope, kind]) => [...document.querySelectorAll(scope + ' [data-chip]')].filter(e => !kind || e.dataset.chip === kind).map(e => ({
            kind: e.dataset.chip, name: e.textContent.replace(/\\s+/g, ' ').trim(), link: e.tagName === 'A' && e.hasAttribute('href'),
            href: e.getAttribute('href'), title: e.getAttribute('title') || e.getAttribute('aria-label') || '',
            icon: (e.querySelector('svg[data-icon]') || {dataset: {}}).dataset.icon || null,
            muted: e.hasAttribute('data-muted'), tag: e.tagName }))""", [scope, kind])
    return got


def route_of(href: str | None) -> str:
    """A link's address as a route: its path and query, whatever origin it names."""
    if not href:
        return ""
    parts = urllib.parse.urlsplit(href)
    return parts.path + ("?" + parts.query if parts.query else "")


def path_of(page: Any) -> str:
    return route_of(page.url)


def query_of(page: Any) -> dict[str, str]:
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(page.url).query))


def hex_of(colour: str) -> str:
    """A computed colour as `#rrggbb` (or `#rrggbbaa` when it is not opaque)."""
    m = re.match(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)", colour)
    assert m, f"not a colour the tests can read: {colour!r}"
    r, g, b = (int(m.group(i)) for i in (1, 2, 3))
    out = f"#{r:02x}{g:02x}{b:02x}"
    alpha = m.group(4)
    if alpha is not None:
        a = float(alpha[:-1]) / 100 if alpha.endswith("%") else float(alpha)
        if a < 1:
            out += f"{round(a * 255):02x}"
    return out


def style(locator: Any, prop: str) -> str:
    return locator.evaluate("(e, p) => getComputedStyle(e).getPropertyValue(p)", prop)


def colour(locator: Any, prop: str = "color") -> str:
    return hex_of(style(locator, prop))


def box(locator: Any) -> dict:
    return locator.evaluate("e => { const r = e.getBoundingClientRect(); return {x: r.left, y: r.top, w: r.width, h: r.height, r: r.right}; }")


def opacity(locator: Any) -> float:
    """The opacity an element is seen at: its own times every ancestor's."""
    return locator.evaluate("e => { let o = 1; for (let n = e; n && n.nodeType === 1; n = n.parentElement) o *= parseFloat(getComputedStyle(n).opacity); return o; }")


def scrolls_sideways(page: Any) -> bool:
    return page.evaluate("() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1")


# ---------------------------------------------------------------- the stand-in's states

def clone(value: Any) -> Any:
    return copy.deepcopy(value)


def comparison(standin: Standin, name: str = SWAP) -> dict:
    return standin.get(f"/comparisons/{name}")


def number_of(name: str) -> str:
    """A change's number on the dashboard: its comparison's `n`, the last part of its name."""
    return name.rsplit("-", 1)[1]


def change_route(name: str) -> str:
    return f"/{S}/changes/{number_of(name)}"


def run_route(name: str) -> str:
    return f"/{S}/runs/{name}"


def rows_of(standin: Standin, run: str) -> list[dict]:
    return standin.lists[f"/runs/{run}/rows"]["items"]


def row_of(standin: Standin, run: str = SWAP_RUN, scenario: str = SCENARIO, seed: int = SEED) -> dict:
    return next(r for r in rows_of(standin, run) if r["scenario"] == scenario and r["seed"] == seed)


def row_doc(standin: Standin, run: str, row: dict) -> dict:
    return standin.get(f"/runs/{run}/rows/{row['id']}")


def text_paths(standin: Standin, run: str = SWAP_RUN, row: dict | None = None) -> list[str]:
    """The O40 paths a conversation's Transcript reads: its own row's text and, when the row is
    one side of a pair, the other side's, which is shown beside it."""
    doc = row_doc(standin, run, row or row_of(standin, run))
    paths = [f"/runs/{run}/rows/{doc['id']}/content"]
    if doc.get("pair"):
        paths.append(f"/runs/{doc['pair']['run']}/rows/{doc['pair']['row']}/content")
    return paths


def conversation_route(run: str = SWAP_RUN, scenario: str = SCENARIO, seed: int = SEED, **query: str) -> str:
    return f"/{S}/runs/{run}/conversations/{scenario}:{seed}" + ("?" + urllib.parse.urlencode(query) if query else "")


def wording(standin: Standin, name: str = SWAP) -> dict:
    record = comparison(standin, name)["id"]
    return next(e["json"] for e in standin.posts if e["path"] == "/wording" and e["body"]["record"] == record)


def set_wording(standin: Standin, name: str, **fields: Any) -> None:
    """Answer O41 for this comparison with the recorded answer, these fields changed."""
    record = comparison(standin, name)["id"]
    held = clone(wording(standin, name))
    held.update(fields)
    standin.answer("POST", "/wording", 200, lambda seen: held if (seen.body or {}).get("record") == record else wording_any(standin, seen))


def wording_any(standin: Standin, seen: Any) -> dict:
    body = seen.body or {}
    return next((e["json"] for e in standin.posts if e["path"] == "/wording" and e["body"].get("record") == body.get("record")),
                {"schema": "poisson.api.wording/1", "sentence": None, "worded_by": None, "checked": None, "lines": None})


def started(client: str = "dashboard", *, by_id: str = "local", name: str | None = None, trigger: str = "manual",
            plan: str | None = SWAP, at: str = "2026-11-15T11:00:00Z") -> dict:
    return {"by": {"id": by_id, "name": name}, "client": client, "trigger": trigger, "plan": plan, "at": at}


def everywhere(standin: Standin, name: str, change: Callable[[dict], None]) -> None:
    """Change one record wherever the stand-in holds it: on its own address and in every list
    and record that carries it. A record is known by its `name` and `id`, `schema` or not, since
    a list's items carry no `schema` (contract 1.2)."""
    def visit(value: Any) -> None:
        if isinstance(value, dict):
            if value.get("name") == name and "id" in value and "tenant" in value:
                change(value)
            for v in value.values():
                visit(v)
        elif isinstance(value, list):
            for v in value:
                visit(v)

    for _, answer in standin.one.values():
        visit(answer)
    for held in standin.lists.values():
        visit(held)


def planned(standin: Standin, kind: str = "compare", **fields: Any) -> dict:
    """A plan nobody has started, filed as the stand-in files one made through O20: built from
    the recorded plan of that kind a page can start (`Standin.made_plan`)."""
    template = standin.made_plan(kind)
    assert template is not None, f"the recording holds no {kind} plan"
    plan = clone(template)
    word = "compare" if kind == "compare" else "base"
    name = standin._name(word)
    plan.update(name=name, id=f"pln_standin{len(standin.one):015d}", created_at=api.utc(standin.now),
                expires_at=api.utc(standin.now + dt.timedelta(hours=24)),
                approve_with={"command": f"poisson approve {name}", "url": "{origin}" + f"/{S}/runs/{name}"})
    plan.update(fields)
    return standin.put_plan(plan)


def job_for(standin: Standin, plan: dict, status: str = "running", *, done: int = 5, log: Iterable[str] = (), **fields: Any) -> dict:
    """A job of a plan, in a given state, filed with its log."""
    job = clone(standin.lists["/jobs"]["items"][-1])
    total = plan["episodes"]
    job.update(id=f"job_standin{len(standin.one):015d}", name=plan["name"], created_at=api.utc(standin.now), kind=plan["kind"],
               status=status, started=started(plan=plan["name"], at=api.utc(standin.now)),
               started_at=None if status == "queued" else api.utc(standin.now),
               ended_at=None if status in ("running", "queued") else api.utc(standin.now),
               progress={"episodes_done": done, "episodes_total": total, "spent_usd": "0.20", "cap_usd": plan["cap_usd"],
                         "failed_not_agent": 0, "eta_s": 40 if status == "running" else None},
               result=None, stop_reason=None, queued_behind=None, where="this_machine")
    job.update(fields)
    plan["job"] = job["name"]
    return standin.put_job(job, log)


def no_systems(standin: Standin) -> None:
    """Nothing is set up on this machine."""
    standin.lists["/systems"]["items"].clear()
    for key in [k for k in standin.one if k[1].startswith(f"/systems/{S}")]:
        del standin.one[key]
    for key in [k for k in standin.lists if k.startswith(f"/systems/{S}/")]:
        del standin.lists[key]
    standin.lists["/jobs"]["items"].clear()


def second_system(standin: Standin, name: str = "cs-returns", **fields: Any) -> dict:
    """A second system on this machine."""
    other = clone(standin.lists["/systems"]["items"][0])
    other.update(name=name, id="sys_standin0000000000000second", state="set_up", baseline=None, latest=None, changed_parts=None)
    other.update(fields)
    standin.lists["/systems"]["items"].append(other)
    standin.put(f"/systems/{name}", other)
    return other


def no_comparisons(standin: Standin) -> None:
    """A baseline, and nothing measured against it."""
    for c in list(standin.lists[f"/systems/{S}/comparisons"]["items"]):
        standin.one.pop(("GET", f"/comparisons/{c['name']}"), None)
    standin.lists[f"/systems/{S}/comparisons"]["items"].clear()
    standin.lists[f"/systems/{S}/comparisons"]["more_on_cloud"] = None
    standin.get(f"/systems/{S}/baseline")["comparisons"] = []
    everywhere(standin, S, lambda system: system.update(state="baseline", latest=None))
    for held in standin.get(f"/systems/{S}/map")["nodes"].values():
        held["changes"] = []
    keep = lambda r: r["role"] != "arm"  # noqa: E731
    standin.lists[f"/systems/{S}/runs"]["items"][:] = [r for r in standin.lists[f"/systems/{S}/runs"]["items"] if keep(r)]
    standin.lists["/jobs"]["items"][:] = [j for j in standin.lists["/jobs"]["items"] if j["kind"] != "compare"]
    standin.lists[f"/systems/{S}/plans"]["items"][:] = [p for p in standin.lists[f"/systems/{S}/plans"]["items"] if p["kind"] != "compare"]


def no_baseline(standin: Standin) -> None:
    """Set up, one conversation simulated, and no baseline yet."""
    no_comparisons(standin)
    standin.one[("GET", f"/systems/{S}/baseline")] = api.error(404, "not_found", "no_baseline", "There is no baseline yet.")
    everywhere(standin, S, lambda system: system.update(state="set_up", baseline=None, changed_parts=None))
    standin.lists[f"/systems/{S}/runs"]["items"][:] = [r for r in standin.lists[f"/systems/{S}/runs"]["items"] if r["role"] == "smoke"]
    standin.lists["/jobs"]["items"][:] = [j for j in standin.lists["/jobs"]["items"] if j["kind"] == "smoke"]
    standin.lists[f"/systems/{S}/plans"]["items"][:] = [p for p in standin.lists[f"/systems/{S}/plans"]["items"] if p["kind"] == "smoke"]


def json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)
