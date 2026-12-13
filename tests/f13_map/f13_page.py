"""The map's page in a real browser engine: opening it, and finding what the tests name on it.

The page is found by the hooks of `README.md` ("What the page must carry"), and otherwise by
its words, roles and link addresses. Nothing here reads a class
name, a tag name or a style sheet's selector.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from typing import Any, Iterable

COLUMNS = ("scenarios", "agents", "tools", "services", "other")
#: The column a node kind is drawn in. A prompt and a model are an agent's own
#: parts, so they are in the agents column; every kind not named here is in "other".
COLUMN_OF = {"scenario": "scenarios", "agent": "agents", "prompt": "agents", "model": "agents", "tool": "tools",
             "service": "services"}
LINES = ("what", "reaches", "not-seen", "unknown", "not-on-map", "changes-here", "keeps-ten", "changed-since", "how", "ran")

NOT_A_VERDICT = "A commit count says where the code moves, not whether it got worse. Only a measured change says that."
WINDOW = "commits in the last 30 days, from this repo's own git log"
NONE_HERE = "None of the changes measured on this machine touched or reached this part."
KEEPS_TEN = "The lab keeps the last 10 changes measured here."
NO_COMMITS = "No commits touched a part's files in the last 30 days."
NO_SUCH_PART = "No part of that name is on the map."
NO_SETUP = "No poisson.toml in this folder"
SETUP_PROPOSES = "poisson setup proposes the rest from your code"
ENDED_TITLE = "{n} conversations of the latest change ended here"
SERVER_STOPPED_TITLE = "The local server is stopped. Run poisson up."


def column_of(kind: str) -> str:
    return COLUMN_OF.get(kind, "other")


def words(text: str) -> str:
    """Text as plain words: backticks out, every run of white space one space."""
    return re.sub(r"\s+", " ", (text or "").replace("`", "")).strip()


def not_on_map_sentence(n: int) -> str:
    if n == 1:
        return ("1 changed file is not on the map. It matches no part in poisson.toml. "
                "What it reaches is not known, which is not the same as nothing.")
    return (f"{n} changed files are not on the map. They match no part in poisson.toml. "
            "What they reach is not known, which is not the same as nothing.")


class MapPage:
    """One browser page showing the stand-in's (or a server's) `/{system}/map`."""

    def __init__(self, page: Any, origin: str, system: str):
        self.page = page
        self.origin = origin
        self.system = system
        self.console_errors: list[str] = []
        self.requests: list[Any] = []
        page.on("console", lambda m: self.console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: self.console_errors.append(str(e)))
        page.on("request", lambda r: self.requests.append(r))

    # ---- opening

    def address(self, **query: Any) -> str:
        fields = [(k, v) for k, value in query.items() for v in (value if isinstance(value, (list, tuple)) else [value])]
        return f"{self.origin}/{self.system}/map" + ("?" + urllib.parse.urlencode(fields) if fields else "")

    def open(self, wait: str | None = "[data-map] [data-part]", **query: Any) -> "MapPage":
        self.page.goto(self.address(**query))
        if wait:
            self.page.wait_for_selector(wait, state="attached", timeout=10_000)
        self.settle()
        return self

    def reload(self, wait: str | None = "[data-map] [data-part]") -> None:
        self.page.reload()
        if wait:
            self.page.wait_for_selector(wait, state="attached", timeout=10_000)
        self.settle()

    def settle(self) -> None:
        """Until the page has nothing in flight and has drawn."""
        self.page.wait_for_load_state("networkidle")
        self.page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

    @property
    def query(self) -> dict[str, list[str]]:
        return urllib.parse.parse_qs(urllib.parse.urlsplit(self.page.url).query)

    @property
    def path(self) -> str:
        return urllib.parse.urlsplit(self.page.url).path

    # ---- words

    def text(self) -> str:
        """Every word a person can read on the page, as plain words."""
        return words(self.page.inner_text("body"))

    def says(self, sentence: str) -> bool:
        return words(sentence) in self.text()

    def everything(self) -> str:
        """Every word on the page a person could meet: what is shown, and every title and
        accessible label, since a paid line or a nearest name hidden in a title is still said."""
        return words(self.page.evaluate(
            """() => [document.body.innerText, ...[...document.querySelectorAll('[title],[aria-label],[alt],[placeholder]')]
                 .flatMap(e => [e.getAttribute('title'), e.getAttribute('aria-label'), e.getAttribute('alt'), e.getAttribute('placeholder')])]
                 .filter(Boolean).join(' ')"""))

    # ---- the drawing

    def _all(self, selector: str, script: str) -> list[dict]:
        return self.page.eval_on_selector_all(selector, f"els => els.map(e => ({script}))")

    _BOX = "(() => { const r = e.getBoundingClientRect(); return {x: r.x, y: r.y, w: r.width, h: r.height}; })()"

    def parts(self) -> list[dict]:
        return self._all("[data-map] [data-part]", f"""{{id: e.getAttribute('data-part'), kind: e.getAttribute('data-kind'),
            column: e.getAttribute('data-column'), under: e.getAttribute('data-under'), lit: e.getAttribute('data-lit'),
            selected: e.getAttribute('data-selected'), text: e.textContent, name: e.getAttribute('aria-label') || e.textContent,
            box: {self._BOX}}}""")

    def scenarios(self) -> list[dict]:
        return self._all("[data-map] [data-scenario]", f"""{{id: e.getAttribute('data-scenario'), column: e.getAttribute('data-column'),
            lit: e.getAttribute('data-lit'), selected: e.getAttribute('data-selected'), text: e.textContent, box: {self._BOX}}}""")

    def edges(self) -> list[dict]:
        return self._all("[data-map] [data-edge]", """{from: e.getAttribute('data-from'), to: e.getAttribute('data-to'),
            style: e.getAttribute('data-style'), lit: e.getAttribute('data-lit'),
            name: e.getAttribute('aria-label') || (e.querySelector('title') || {}).textContent || ''}""")

    def part(self, node_id: str) -> Any:
        return self.page.locator(f'[data-map] [data-part="{node_id}"]')

    def scenario(self, name: str) -> Any:
        return self.page.locator(f'[data-map] [data-scenario="{name}"]')

    def part_text(self, node_id: str) -> str:
        return words(self.part(node_id).evaluate("e => e.textContent"))

    def lit(self) -> dict[str, set]:
        """What stays lit while something is selected: part ids, scenario names and edges."""
        return {"parts": {p["id"] for p in self.parts() if p["lit"] == "true"},
                "scenarios": {s["id"] for s in self.scenarios() if s["lit"] == "true"},
                "edges": {(e["from"], e["to"]) for e in self.edges() if e["lit"] == "true"}}

    def dimmed(self) -> dict[str, set]:
        return {"parts": {p["id"] for p in self.parts() if p["lit"] == "false"},
                "scenarios": {s["id"] for s in self.scenarios() if s["lit"] == "false"},
                "edges": {(e["from"], e["to"]) for e in self.edges() if e["lit"] == "false"}}

    def ended_here(self) -> dict[str, dict]:
        """Each part that carries the ended-here count: its text, its title and its colour."""
        return {e["id"]: e for e in self._all("[data-map] [data-part] [data-ended-here]", """{
            id: e.closest('[data-part]').getAttribute('data-part'), text: e.textContent.trim(),
            title: e.getAttribute('title') || e.getAttribute('aria-label') || (e.querySelector('title') || {}).textContent || '',
            color: getComputedStyle(e).color, fill: getComputedStyle(e).fill, background: getComputedStyle(e).backgroundColor}""")}

    def commit_marks(self) -> dict[str, dict]:
        """Each part that carries the commit bar and pill of "Where it changes"."""
        found: dict[str, dict] = {}
        for kind in ("bar", "pill"):
            for e in self._all(f"[data-map] [data-part] [data-commit-{kind}]", """{
                    id: e.closest('[data-part]').getAttribute('data-part'), text: e.textContent.trim(),
                    strength: e.getAttribute('data-strength')}"""):
                found.setdefault(e["id"], {})[kind] = e
        return found

    def drawing_text(self) -> str:
        """Every word drawn on the map, each piece of text apart from the next (an engine may
        run a drawing's separate texts together)."""
        return words(self.page.eval_on_selector("[data-map]", """e => { const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), out = [];
            while (w.nextNode()) out.push(w.currentNode.nodeValue); return out.join(' '); }"""))

    def tab(self) -> None:
        """One step of the keyboard to the next thing that takes it. WebKit, as Safari does,
        steps to links only with Option held, unless the person has set otherwise."""
        webkit = self.page.context.browser.browser_type.name == "webkit"
        self.page.keyboard.press("Alt+Tab" if webkit else "Tab")

    def legend(self) -> str:
        found = self.page.locator("[data-legend]")
        return words(found.first.inner_text()) if found.count() else ""

    def lead(self) -> str:
        return words(self.page.locator("[data-lead]").first.inner_text())

    # ---- the sheet under the map

    @property
    def sheet(self) -> Any:
        return self.page.locator("[data-sheet]")

    def sheet_open(self) -> bool:
        return self.sheet.count() > 0 and self.sheet.first.is_visible()

    def sheet_text(self) -> str:
        return words(self.sheet.first.inner_text())

    def line(self, name: str) -> str | None:
        """One named line of the sheet as words, or None when the sheet does not carry it."""
        found = self.sheet.locator(f'[data-line="{name}"]')
        return words(found.first.inner_text()) if found.count() else None

    def line_order(self) -> list[str]:
        return self.page.eval_on_selector_all("[data-sheet] [data-line]", "els => els.map(e => e.getAttribute('data-line'))")

    def links(self, within: str = "body") -> list[dict]:
        return self._all(f"{within} a[href]", """{href: new URL(e.getAttribute('href'), location.href).pathname
            + new URL(e.getAttribute('href'), location.href).search, text: e.textContent, raw: e.getAttribute('href'),
            icon: (e.querySelector('svg, img') || {}).outerHTML || null}""")

    def change_chips(self, within: str = "[data-sheet]") -> list[dict]:
        """Every change chip that is a link: its change's number and its words."""
        out = []
        for link in self.links(within):
            match = re.fullmatch(rf"/{re.escape(self.system)}/changes/(\d+)", link["href"].split("?")[0])
            if match:
                out.append({"n": int(match.group(1)), "text": words(link["text"]), "icon": link["icon"]})
        return out

    # ---- controls

    def control(self, name: str) -> Any:
        """A button, tab or link by its exact name."""
        exact = re.compile(rf"^\s*{re.escape(name)}\s*$")
        for role in ("button", "tab", "link", "radio"):
            found = self.page.get_by_role(role, name=exact)
            if found.count():
                return found.first
        raise AssertionError(f"no button, tab or link named {name!r} on the page")

    def has_control(self, name: str) -> bool:
        try:
            self.control(name)
        except AssertionError:
            return False
        return True

    def click_part(self, node_id: str) -> None:
        self.part(node_id).click()
        self.page.wait_for_selector("[data-sheet]", state="visible", timeout=10_000)
        self.settle()

    def click_scenario(self, name: str) -> None:
        self.scenario(name).click()
        self.page.wait_for_selector("[data-sheet]", state="visible", timeout=10_000)
        self.settle()

    def view(self, name: str) -> None:
        self.control(name).click()
        self.settle()

    # ---- the table of "Where it changes"

    def table_rows(self) -> list[dict]:
        return self._all("[data-changes-table] [data-row]", """{id: e.getAttribute('data-row'), text: e.innerText,
            links: [...e.querySelectorAll('a[href]')].map(a => new URL(a.getAttribute('href'), location.href).pathname)}""")

    def has_table(self) -> bool:
        return self.page.locator("[data-changes-table]").count() > 0

    # ---- what the browser asked for

    def asked(self) -> list[str]:
        return [r.url for r in self.requests]

    def other_origins(self) -> list[str]:
        return sorted({r.url for r in self.requests if not r.url.startswith(self.origin + "/") and not r.url.startswith(("data:", "blob:", "about:"))})


def numbers(text: str) -> list[str]:
    return re.findall(r"\d+", text)


def dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True)


def one(items: Iterable[Any], what: str) -> Any:
    items = list(items)
    assert len(items) == 1, f"{what}: expected one, found {len(items)}"
    return items[0]
