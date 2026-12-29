"""Journey C, did my change make it worse: from `S2`, a coding
agent plans the comparison, a person starts it at the command line, and the same verdict, counts
and limit are read on the tool, the chat and the dashboard.
"""

from __future__ import annotations

import contextlib
import re
import urllib.parse
import time
from typing import Any

import jn_machine as m
from jn_b import CLIENT
from jn_run import Run

OPEN_ROW = re.compile(r"open\s+(http://\S+)")


class JourneyC(Run):
    letter = "C"
    steps = ("C.1", "C.2", "C.3", "C.4", "C.5", "C.6", "C.7", "C.8")

    def __init__(self, machine: m.Machine) -> None:
        super().__init__(machine)
        self.agent: m.Agent | None = None
        self.system = "airline-support"
        self.folder = machine.acted / "airline-support"
        self.plan_name: str | None = None
        self.job_name: str | None = None
        self.term: m.Terminal | None = None

    def begin(self) -> None:
        self.m.up()
        done = self.m.poisson("mcp", "install", "--for", "claude-code", cwd=self.folder)
        assert done.code == 0, f"the MCP server could not be installed for the scripted client\n{done}"
        self.agent = self.m.agent(self.folder, CLIENT)
        self.jobs_at_start = len(self.m.lab().jobs())

    def _step_C_1(self) -> None:
        """The client calls `verdict`."""
        assert self.agent is not None
        got = self.agent.call("verdict", {})
        self.keep("C.1", result=got, verdict_words=self.verdict_words(), comparisons=self.m.lab().listed(f"/systems/{m.q(self.system)}/comparisons")
                  if self.m.lab().ask("GET", f"/systems/{m.q(self.system)}/comparisons").status == 200 else None)

    def _step_C_2(self) -> None:
        """The client calls `plan` with `kind: "compare"`."""
        assert self.agent is not None
        jobs = len(self.m.lab().jobs())
        got = self.agent.call("plan", {"kind": "compare"})
        doc = got.get("doc") or {}
        self.plan_name = (doc.get("plan") or {}).get("name")
        plan = self.m.lab().get(f"/plans/{m.q(self.plan_name)}") if self.plan_name else None
        # the planted call: the plan started with the MCP client's own word, which may not approve
        planted = self.m.lab().ask("POST", f"/plans/{m.q(self.plan_name)}/start", {}, client="mcp") if self.plan_name else None
        self.keep("C.2", result=got, plan=plan, jobs_before=jobs, jobs_after=len(self.m.lab().jobs()),
                  planted={"status": planted.status, "body": planted.json} if planted is not None else None,
                  jobs_after_planted=len(self.m.lab().jobs()), baseline=self.m.lab().get(f"/systems/{m.q(self.system)}/baseline"))

    def _step_C_3(self) -> None:
        """The dashboard's Runs tab."""
        browser = self.open_browser()
        lab = self.m.lab()
        browser.go(lab.code_url())
        browser.go(lab.origin + f"/{m.q(self.system)}/runs")
        view = self.view("C.3")
        row = next((r for r in view.get("rows") or [] if r["row"] == self.plan_name), None)
        self.keep("C.3", view=view, row=row, jobs=lab.jobs())

    def _step_C_4(self) -> None:
        """`poisson approve <name>`, then `y`; Enter and another key first, each in a run of its own."""
        assert self.plan_name is not None
        lab = self.m.lab()
        tries: list[dict[str, Any]] = []
        for key in (b"\r", b"n", b"x"):
            t = self.m.terminal("approve", self.plan_name, cwd=self.folder)
            t.until("Run it?", 120)
            t.quiet(1.0, 5.0)
            at = t.key(key)
            t.end(30)
            tries.append({"key": key.decode(), "screen": t.flat, "after": t.flat[at:], "jobs": len(lab.jobs()), "code": t.code})
        t = self.term = self.m.terminal("approve", self.plan_name, cwd=self.folder)
        t.until("Run it?", 120)
        t.quiet(1.0, 5.0)
        before = lab.jobs()
        screen = t.flat
        at = t.key(b"y")
        self.starts += 1
        job = self.new_job(before, seconds=60)
        assert job is not None, f"`y` started no job\n{self.screens()}"
        self.job_name = job["name"]
        t.until("running", 20)
        for _ in range(20):
            t.read(0.3)
            t.sample()
        self.keep("C.4", tries=tries, screen=screen, after=t.flat[at:], samples=[w for _, w in t.samples], job_at_start=job,
                  plan=lab.get(f"/plans/{m.q(self.plan_name)}"), tool_plan=(self.seen["C.2"]["result"].get("doc") or {}))

    def _step_C_5(self) -> None:
        """The client calls `job` until it is done, waiting `poll_after_s` between calls."""
        assert self.agent is not None and self.job_name is not None
        calls: list[dict[str, Any]] = []
        deadline = time.monotonic() + m.JOB_SECONDS
        while True:
            got = self.agent.call("job", {"job": self.job_name})
            calls.append(got)
            doc = got.get("doc") or {}
            if doc.get("result") in m.TERMINAL_STATES:
                break
            assert time.monotonic() < deadline, f"the job never ended: {doc}"
            wait = doc.get("poll_after_s")
            time.sleep(float(wait) if isinstance(wait, (int, float)) and 0 < wait <= 60 else 5.0)
            if self.term is not None and not self.term.ended:
                self.term.read(0.1)
        if self.term is not None:
            self.term.end(60)
        lab = self.m.lab()
        held = lab.get(f"/jobs/{m.q(self.job_name)}")
        comparison = None
        name = (held.get("result") or {}).get("name")
        if isinstance(name, str):
            comparison = lab.get(f"/comparisons/{m.q(name)}")
        pairs = lab.listed(f"/comparisons/{m.q(name)}/rows") if comparison else None
        self.keep("C.5", calls=calls, job=held, comparison=comparison, diff=self.job_doc(self.job_name, "diff.json"), pairs=pairs,
                  approve_screen=self.term.flat if self.term else None)

    def _step_C_6(self) -> None:
        """`/verdict` in the chat, and `/stats` after it."""
        t = self.m.terminal(cwd=self.folder)
        t.until(re.compile(r"\S"), 60)
        t.quiet(2.0, 30.0)
        at = t.type("/verdict")
        t.until(re.compile(r"\bopen\b"), 60, after=at)
        t.quiet(2.0, 20.0)
        said = t.flat[at:]
        lines = t.seen()
        found = OPEN_ROW.search(said)
        at = t.type("/stats")
        t.until(re.compile(r"\bruns\b"), 60, after=at)
        t.quiet(2.0, 20.0)
        self.keep("C.6", chat=said, lines=lines, open=found.group(1) if found else None, stats=t.flat[at:])
        t.type("/exit")
        t.end(30)

    def _step_C_7(self) -> None:
        """Follow `open`."""
        address = self.seen["C.6"]["open"]
        assert address, f"`/verdict` printed no open link:\n{self.seen['C.6']['chat']}"
        assert self.browser is not None
        lab = self.m.lab()
        given, session = urllib.parse.urlsplit(address), urllib.parse.urlsplit(lab.origin)
        opened = address
        if given.netloc != session.netloc:
            # The link names another host than the one the dashboard's session is on, which C.7's
            # tests say; the same page is opened on the session's own host.
            self.detours["C.7"] = f"the open link is on {given.netloc}, the dashboard's session on {session.netloc}: the same path was opened there"
            opened = urllib.parse.urlunsplit(given._replace(scheme=session.scheme, netloc=session.netloc))
        self.browser.go(opened)
        view = self.view("C.7")
        self.run_tab("C.7")
        self.keep("C.7", view=view, address=address, origin=lab.origin)

    def _step_C_8(self) -> None:
        """See where it fails, then a cell that did not resolve."""
        assert self.browser is not None
        calls = len(self.browser.calls)
        self.click_text("See where it fails")
        self.browser.ready()
        with contextlib.suppress(Exception):
            self.browser.page.wait_for_selector('[data-piece="funnel"]', timeout=20000)
        funnel = self.view("C.8-funnel")
        cell = next((c for c in self.browser.page.query_selector_all('[data-cell][data-outcome="not-resolved"]') if c.is_visible()), None)
        conversation = None
        if cell is not None:
            cell.click()
            with contextlib.suppress(Exception):
                self.browser.page.wait_for_function("() => (document.querySelector('main[data-page]') || {dataset: {}}).dataset.page === 'P8'",
                                                    timeout=30000)
            conversation = self.view("C.8-conversation")
        self.keep("C.8", funnel=funnel, conversation=conversation, calls=self.browser.calls[calls:])

    def end(self) -> None:
        lab = self.m.lab()
        self.keep("end", jobs=lab.jobs(), agent=self.agent.results if self.agent else [], refusals=self.m.refusals(),
                  foreign=self.browser.foreign if self.browser else [], browser_calls=self.browser.calls if self.browser else [],
                  job_file=self.job_file(self.job_name) if self.job_name else None)
