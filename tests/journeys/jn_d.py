"""Journey D, where do my runs die: from `S3`, a measured
change with one scenario worse, the same step and the same counts are read on the chat, the
tool, the scenario's page, the change's page and the conversation.
"""

from __future__ import annotations

import contextlib
import re
import time
from typing import Any
from urllib.parse import parse_qs, urlsplit

import jn_checks as c
import jn_machine as m
from jn_b import CLIENT
from jn_run import Run

LINK = re.compile(r"(http://localhost:\d+/\S+)")
SHEETS = """(title) => { const head = [...document.querySelectorAll('main .sheet > .sh')].find((e) => (e.innerText || '').trim().startsWith(title));
  if (!head) return null; const sheet = head.parentElement;
  return {text: (sheet.innerText || '').trim(),
          rows: [...sheet.querySelectorAll('tr[data-row]')].map((r) => ({row: r.dataset.row, text: (r.innerText || '').trim(),
                  cells: [...r.querySelectorAll('[data-cell]')].map((c) => ({seed: c.dataset.seed || null, outcome: c.dataset.outcome || null})),
                  link: ((r.querySelector('a') || {}).href || null)})),
          steps: [...sheet.querySelectorAll('tr[data-step]')].map((r) => ({step: r.dataset.step, text: (r.innerText || '').trim()}))}; }"""


class JourneyD(Run):
    letter = "D"
    steps = ("D.1", "D.2", "D.3", "D.4", "D.5", "D.6", "D.7", "D.8")

    def __init__(self, machine: m.Machine) -> None:
        super().__init__(machine)
        self.agent: m.Agent | None = None
        self.system = "airline-support"
        self.folder = machine.acted / "airline-support"
        self.scenario: str | None = None
        self.change: str | None = None

    def begin(self) -> None:
        self.m.up()
        done = self.m.poisson("mcp", "install", "--for", "claude-code", cwd=self.folder)
        assert done.code == 0, f"the MCP server could not be installed for the scripted client\n{done}"
        self.agent = self.m.agent(self.folder, CLIENT)
        lab = self.m.lab()
        self.jobs_at_start = len(lab.jobs())
        listed = lab.listed(f"/systems/{m.q(self.system)}/comparisons")
        self.change = listed[0]["name"] if listed else None

    def sheet(self, title: str) -> dict[str, Any] | None:
        assert self.browser is not None
        got = self.browser.page.evaluate(SHEETS, title)
        return dict(got) if got else None

    def _step_D_1(self) -> None:
        """`/where` in the chat; and, separately, the client's `where_runs_die`."""
        t = self.m.terminal(cwd=self.folder)
        t.until(re.compile(r"\S"), 60)
        t.quiet(2.0, 30.0)
        at = t.type("/where")
        said = t.answered("/where", at)
        t.type("/exit")
        t.end(30)
        assert self.agent is not None
        tool = self.agent.call("where_runs_die", {})
        link = LINK.search(said)
        self.keep("D.1", chat=said, tool=tool, link=link.group(1) if link else None, change=self.change)

    def _step_D_2(self) -> None:
        """Follow the link: the scenario's page."""
        browser = self.open_browser()
        lab = self.m.lab()
        browser.go(lab.code_url())
        address = self.seen["D.1"]["link"]
        if address is None:
            # `/where` gave no link, which D.1's tests say. The scenario's page is reached as a
            # person reaches it from the change: P2's "See where it fails" names the scenario.
            self.detours["D.2"] = "`/where` printed no link: the scenario's page was opened from the change's See where it fails"
            assert self.change is not None, "S3 holds no comparison"
            browser.go(lab.origin + f"/{m.q(self.system)}/changes/{m.q(self.change.rsplit('-', 1)[-1])}")
            href = browser.page.evaluate("() => { const a = [...document.querySelectorAll('main a')].find((e) => (e.innerText || '').trim() === 'See where it fails'); return a ? a.href : null; }")
            assert href, "the change's page has no See where it fails"
            scenario = parse_qs(urlsplit(href).query).get("scenario", [None])[0]
            assert scenario, f"See where it fails names no scenario: {href}"
            address = lab.origin + f"/{m.q(self.system)}/scenarios/{m.q(scenario)}?change={m.q(self.change)}"
        browser.go(address)
        time.sleep(1.0)
        view = self.view("D.2")
        self.scenario = urlsplit(browser.page.url).path.rstrip("/").split("/")[-1]
        path = browser.page.evaluate("""() => { const p = document.querySelector('[data-piece="path"]'); return p ? {state: p.dataset.state || null,
            text: (p.innerText || '').trim(), ended: [...p.querySelectorAll('[data-ended="true"], .ended')].map((e) => (e.innerText || '').trim())} : null; }""")
        self.keep("D.2", view=view, address=address, scenario=self.scenario, path=path)

    def _step_D_3(self) -> None:
        """"Across changes"."""
        self.keep("D.3", sheet=self.sheet("Across changes"), comparisons=self.m.lab().listed(f"/systems/{m.q(self.system)}/comparisons"),
                  runs=self.m.lab().listed(f"/systems/{m.q(self.system)}/runs") if self.m.lab().ask("GET", f"/systems/{m.q(self.system)}/runs").status == 200 else None)

    def _step_D_4(self) -> None:
        """"Where its conversations ended"."""
        self.keep("D.4", sheet=self.sheet("Where its conversations ended"), view=self.view("D.4"))

    def _step_D_5(self) -> None:
        """A row of "The conversations that did not resolve"."""
        assert self.browser is not None
        sheet = self.sheet("The conversations that did not resolve")
        assert sheet and sheet["rows"], f"no conversation that did not resolve on {self.browser.page.url}"
        funnel = self.seen["D.4"]["sheet"] or {}
        ended = c.ended_step(funnel)
        # the row D.5 clicks is one the funnel counts as ended at the step it names: on the
        # recording not every failing conversation ends at one tool; with no step named, the first row
        row = next((r for r in sheet["rows"] if ended and ended in r["text"]), sheet["rows"][0])
        self.browser.page.click(f'tr[data-row="{row["row"]}"] a')
        self.browser.page.wait_for_function("() => (document.querySelector('main[data-page]') || {dataset: {}}).dataset.page === 'P8'", timeout=30000)
        time.sleep(1.0)
        view = self.view("D.5")
        self.keep("D.5", sheet=sheet, row=row, ended=ended, view=view, url=self.browser.page.url)

    def _step_D_6(self) -> None:
        """Next failing."""
        assert self.browser is not None
        before = self.browser.page.url
        self.click_text("Next failing conversation")
        self.browser.page.wait_for_function(f"() => location.href !== {before!r}", timeout=30000)
        self.browser.ready()
        time.sleep(1.0)
        view = self.view("D.6")
        self.keep("D.6", view=view, before=before, url=self.browser.page.url)

    def _step_D_7(self) -> None:
        """The change, from the conversation's chip; then See where it fails."""
        assert self.browser is not None
        chip = next((c for c in self.browser.page.query_selector_all('[data-chip="change"]') if c.is_visible()), None)
        assert chip is not None, f"the conversation shows no change chip: {self.browser.page.url}"
        chip.click()
        self.browser.page.wait_for_function("() => (document.querySelector('main[data-page]') || {dataset: {}}).dataset.page === 'P2'", timeout=30000)
        self.browser.ready()
        self.click_text("See where it fails")
        self.browser.ready()
        with contextlib.suppress(Exception):
            self.browser.page.wait_for_selector('[data-piece="funnel"]', timeout=20000)
        time.sleep(1.0)
        view = self.view("D.7")
        self.run_tab("D.7")
        funnel = self.browser.page.evaluate("""() => { const f = document.querySelector('[data-piece="funnel"]'); return f ? {text: (f.innerText || '').trim(),
            steps: [...f.querySelectorAll('tr[data-step]')].map((r) => ({step: r.dataset.step, text: (r.innerText || '').trim()}))} : null; }""")
        self.keep("D.7", view=view, funnel=funnel)

    def _step_D_8(self) -> None:
        """One run of one scenario with capture off, started by a `y`; that scenario's page."""
        lab = self.m.lab()
        setup = lab.get(f"/systems/{m.q(self.system)}/setup")
        text = str(setup["text"])
        off = re.sub(r'(?m)^instrument = \[.*\]$', "instrument = []", text, count=1)
        put = lab.ask("PUT", f"/systems/{m.q(self.system)}/setup", {"text": off})
        t = self.m.terminal(cwd=self.folder)
        t.until(re.compile(r"\S"), 60)
        t.quiet(2.0, 30.0)
        at = t.type("/plan smoke")
        asked = t.until("Run it?", 240, after=at)
        t.quiet(1.0, 5.0)
        before = lab.jobs()
        job = None
        if asked:
            t.type("y")
            self.starts += 1
            made = self.new_job(before, seconds=60)
            job = lab.wait(made["name"], while_reading=[t]) if made else None
        t.quiet(1.0, 10.0)
        said = t.flat[at:]
        t.type("/exit")
        t.end(30)
        scenario = None
        if job is not None:
            run = (job.get("result") or {}).get("name") or job.get("name")
            plan = lab.get(f"/plans/{m.q(job['started']['plan'])}")
            covered = plan.get("covers") or plan.get("scenarios") or []
            scenario = covered[0] if covered else None
            del run
        view = None
        path = None
        if scenario is not None:
            assert self.browser is not None
            self.browser.go(lab.origin + f"/{m.q(self.system)}/scenarios/{m.q(scenario)}")
            time.sleep(1.0)
            view = self.view("D.8")
            path = self.browser.page.evaluate("""() => { const p = document.querySelector('[data-piece="path"]'); return p ? {state: p.dataset.state || null,
                text: (p.innerText || '').trim()} : null; }""")
        self.keep("D.8", put={"status": put.status, "body": put.json}, chat=said, job=job, scenario=scenario, view=view, path=path)

    def end(self) -> None:
        lab = self.m.lab()
        self.keep("end", jobs=lab.jobs(), agent=self.agent.results if self.agent else [], refusals=self.m.refusals(),
                  foreign=self.browser.foreign if self.browser else [], browser_calls=self.browser.calls if self.browser else [])
