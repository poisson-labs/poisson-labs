"""Journey F, plan, approve and watch: from `S2`, a comparison is
planned in the chat, opened and started on the dashboard, watched with the chat closed and
opened again, read as a verdict; a second run is stopped by a person. (F.7 is struck: the
over-cap plan is held by the plan's own module tests.)
"""

from __future__ import annotations

import contextlib
import os
import re
import signal
from decimal import Decimal
import subprocess
import time
from typing import Any

import jn_machine as m
from jn_run import Run

PLAN_NAME = re.compile(r"\b(airline-support-[a-z]+-\d+)\b")
#: How many times F.5 and F.8 try to catch a job while it reads `running`: a run on the recording can end before a status read sees it running.
TRIES = 3


class JourneyF(Run):
    letter = "F"
    steps = ("F.1", "F.2", "F.3", "F.4", "F.5", "F.6", "F.8")

    def __init__(self, machine: m.Machine) -> None:
        super().__init__(machine)
        self.system = "airline-support"
        self.folder = machine.acted / "airline-support"
        self.term: m.Terminal | None = None
        self.plans: list[str] = []
        self.job_name: str | None = None

    def begin(self) -> None:
        self.m.up()
        self.jobs_at_start = len(self.m.lab().jobs())

    def chat(self) -> m.Terminal:
        t = self.m.terminal(cwd=self.folder)
        t.until(re.compile(r"\S"), 60)
        t.quiet(2.0, 30.0)
        return t

    def newest_plan(self, before: set[str]) -> dict[str, Any] | None:
        lab = self.m.lab()
        fresh = [p for p in lab.listed(f"/systems/{m.q(m.DEMO_SYSTEM)}/plans") if p["name"] not in before]
        return lab.get(f"/plans/{m.q(fresh[0]['name'])}") if fresh else None

    def plan_names(self) -> set[str]:
        return {p["name"] for p in self.m.lab().listed(f"/systems/{m.q(m.DEMO_SYSTEM)}/plans")}

    def _step_F_1(self) -> None:
        """`/plan compare`."""
        t = self.term = self.chat()
        lab = self.m.lab()
        names = self.plan_names()
        jobs = len(lab.jobs())
        at = t.type("/plan compare")
        t.until("Run it?", 240, after=at)
        t.quiet(1.0, 5.0)
        plan = self.newest_plan(names)
        if plan:
            self.plans.append(plan["name"])
        self.keep("F.1", screen=t.flat[at:], lines=t.seen(), plan=plan, jobs_before=jobs, jobs_after=len(lab.jobs()),
                  spent=[j for j in lab.jobs() if Decimal(str((j.get("progress") or {}).get("spent_usd") or 0)) != 0])

    def _step_F_2(self) -> None:
        """Enter; then `/plan compare` again; `n` and Esc at plans of their own; the same line piped."""
        t = self.term
        assert t is not None
        lab = self.m.lab()
        answers: list[dict[str, Any]] = []
        at = t.key(b"\r")
        t.quiet(1.5, 10.0)
        answers.append({"key": "Enter", "after": t.flat[at:], "jobs": len(lab.jobs())})
        names = self.plan_names()
        at = t.type("/plan compare")
        t.until("Run it?", 240, after=at)
        t.quiet(1.0, 5.0)
        again = self.newest_plan(names)
        if again:
            self.plans.append(again["name"])
        screen = t.flat[at:]
        at = t.type("n")
        t.quiet(1.5, 10.0)
        answers.append({"key": "n", "after": t.flat[at:], "jobs": len(lab.jobs())})
        at = t.type("/plan compare")
        t.until("Run it?", 240, after=at)
        t.quiet(1.0, 5.0)
        at = t.key(b"\x1b")
        t.quiet(1.5, 10.0)
        answers.append({"key": "Esc", "after": t.flat[at:], "jobs": len(lab.jobs())})
        piped = self.m.sh(self.m.env / "bin" / "poisson", cwd=self.folder, given="/plan compare\ny\n", timeout=300)
        answers.append({"key": "piped", "after": piped.out + piped.err, "jobs": len(lab.jobs()), "code": piped.code})
        # the plan F.3 opens is asked once more, at the chat that stays open
        at = t.type("/plan compare")
        t.until("Run it?", 240, after=at)
        t.quiet(1.0, 5.0)
        self.keep("F.2", answers=answers, again=again, screen=screen, last_ask=t.flat[at:], plans=lab.listed(f"/systems/{m.q(m.DEMO_SYSTEM)}/plans"))

    def _step_F_3(self) -> None:
        """`o` at the plan."""
        t = self.term
        assert t is not None
        lab = self.m.lab()
        names = {p for p in self.plans}
        newest = sorted(lab.listed(f"/systems/{m.q(m.DEMO_SYSTEM)}/plans"), key=lambda p: p.get("created_at") or "", reverse=True)
        plan_name = newest[0]["name"] if newest else None
        opened_before = len(self.m.opened())
        at = t.type("o")
        t.quiet(2.0, 10.0)
        said = t.flat[at:]
        opened = self.m.opened()[opened_before:]
        browser = self.open_browser()
        if opened:
            browser.go(opened[0])
        else:
            self.detours["F.3"] = "`o` opened nothing: the plan's page was opened at its address through a one-time code"
            browser.go(lab.code_url())
            browser.go(lab.origin + f"/{m.q(self.system)}/runs/{m.q(plan_name)}")
        view = self.view("F.3")
        del names
        self.keep("F.3", chat=said, opened=opened, view=view, plan=lab.get(f"/plans/{m.q(plan_name)}") if plan_name else None,
                  t4=self.seen["F.2"]["last_ask"])

    def _step_F_4(self) -> None:
        """Start, on the plan F.3 opened, which covers every scenario."""
        assert self.browser is not None
        lab = self.m.lab()
        all_plan = lab.get(f"/plans/{m.q(urlpath(self.browser.page.url).rstrip('/').rsplit('/', 1)[-1])}")
        planned = self.view("F.4-planned")
        before = lab.jobs()
        # the chat is opened again on the folder, to read its line while the run goes
        if self.term is not None and not self.term.ended:
            self.term.type("/exit")
            self.term.end(30)
        t = self.term = self.chat()
        self.click_text("Start")
        self.starts += 1
        views = self.watch_page(lambda v: v.get("state") in ("running", "queued"), "F.4-start", seconds=120, every=0.2)
        job = self.new_job(before, seconds=30)
        assert job is not None, "Start started no job"
        self.job_name = job["name"]
        running = self.view("F.4-running")
        for _ in range(10):
            t.read(0.3)
            t.sample()
        jobs = lab.jobs()
        self.keep("F.4", planned=planned, all_plan=all_plan, views=views, running=running, job=lab.get(f"/jobs/{m.q(job['name'])}"),
                  chat=t.flat, samples=[w for _, w in t.samples], jobs=jobs, jobs_started=len(jobs) - len(before))
        runs = self.m.lab().origin + f"/{m.q(self.system)}/runs"
        here = self.browser.page.url
        self.browser.go(runs)
        self.keep("F.4", runs=self.view("F.4-runs"))
        self.browser.go(here)

    def _step_F_5(self) -> None:
        """The chat closed while the job runs, then opened again."""
        assert self.job_name is not None
        lab = self.m.lab()
        t = self.term
        assert t is not None
        t.type("/exit")
        t.end(30)
        closed = lab.get(f"/jobs/{m.q(self.job_name)}")
        t = self.term = self.chat()
        for _ in range(20):
            t.read(0.3)
            t.sample()
        reopened = lab.get(f"/jobs/{m.q(self.job_name)}")
        self.keep("F.5", closed=closed, reopened=reopened, chat=t.flat, samples=[w for _, w in t.samples])

    def _step_F_6(self) -> None:
        """Waits for the run's end."""
        assert self.job_name is not None and self.browser is not None
        lab = self.m.lab()
        t = self.term
        assert t is not None
        done = lab.wait(self.job_name, while_reading=[t])
        t.quiet(5.0, 60.0)
        said = t.flat
        at = t.type("/stats")
        t.until(re.compile(r"\bruns\b"), 60, after=at)
        t.quiet(2.0, 20.0)
        address = self.browser.page.url
        self.browser.go(address)
        time.sleep(1.0)
        view = self.view("F.6")
        self.run_tab("F.6")
        comparison = None
        name = (done.get("result") or {}).get("name")
        if isinstance(name, str):
            comparison = lab.get(f"/comparisons/{m.q(name)}")
        self.keep("F.6", job=done, chat=said, stats=t.flat[at:], view=view, address=address, comparison=comparison,
                  diff=self.job_doc(self.job_name, "diff.json"))

    def _step_F_8(self) -> None:
        """A second run of every scenario, asked for with "Run all instead" on the smaller
        comparison's page, stopped once it reads `running` and one conversation has finished. Its
        sweep is paused there until the server has answered the stop, so that the stop finds
        conversations left to run however slow the machine is."""
        assert self.browser is not None
        lab = self.m.lab()
        tries: list[dict[str, Any]] = []
        for attempt in range(TRIES):
            names = self.plan_names()
            made = lab.ask("POST", f"/systems/{m.q(self.system)}/plans", {"kind": "compare", "all": False})
            assert made.status == 201, f"no plan for the second run: {made.status} {made.raw[:300]!r}"
            assert made.json["leaves_out"], "the smaller comparison leaves nothing out, so its page offers no run of all"
            plan = made.json["name"]
            self.browser.go(lab.origin + f"/{m.q(self.system)}/runs/{m.q(plan)}")
            self.click_text("instead", exact=False)
            self.browser.ready()
            self.click_text("Plan all", exact=False)
            self.browser.page.wait_for_function(f"() => !location.pathname.endsWith({('/' + plan)!r})", timeout=30000)
            self.browser.ready()
            all_plan = self.newest_plan(names | {plan})
            before = lab.jobs()
            self.click_text("Start")
            self.starts += 1
            asked: list[str] = []
            caught = None
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                with contextlib.suppress(Exception):
                    state = self.browser.page.get_attribute("main[data-page]", "data-state")
                    if state == "running":
                        caught = "running"
                        break
                    if state in ("done", "stopped", "failed") or self.browser.page.get_attribute("main[data-page]", "data-page") == "P2":
                        caught = state or "P2"
                        break
                time.sleep(0.05)
            job = self.new_job(before, seconds=10)
            if caught != "running":
                if job is not None:
                    lab.wait(job["name"])
                tries.append({"attempt": attempt + 1, "caught": caught, "job": job["name"] if job else None})
                continue
            assert job is not None, "Start started no job"
            sweep = self.pause_sweep(job["name"])
            if sweep is None:
                lab.wait(job["name"])
                tries.append({"attempt": attempt + 1, "caught": "its sweep ended before it was paused", "job": job["name"]})
                continue
            try:
                self.click_text("Stop")
                dialog = self.browser.page.wait_for_selector('[role="alertdialog"], dialog[open]', timeout=10000)
                asked.append((dialog.inner_text() if dialog else "").strip())
                # The page draws itself anew, and asks `/doctor`, once its stop is answered. It does not
                # read the answer's body, so the browser may never report the answer itself.
                with self.browser.page.expect_request(lambda request: urlpath(request.url).endswith("/doctor"), timeout=30000):
                    self.click_text("Stop the run")
            finally:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(sweep, signal.SIGCONT)
            ended = lab.wait(job["name"])
            time.sleep(1.5)
            with contextlib.suppress(Exception):        # the page reads the job again by itself
                self.browser.page.wait_for_function("() => document.querySelector('main[data-page]').dataset.state === 'stopped'", timeout=30000)
            self.browser.ready()
            view = self.view("F.8")
            dialogs = self.browser.page.evaluate("() => document.querySelectorAll('[role=\"alertdialog\"], dialog[open]').length")
            rows = None
            with contextlib.suppress(Exception):
                rows = lab.listed(f"/jobs/{m.q(job['name'])}/rows")
            comparisons = lab.listed(f"/systems/{m.q(self.system)}/comparisons")
            tries.append({"attempt": attempt + 1, "caught": caught, "job": job["name"]})
            self.keep("F.8", tries=tries, asked=asked, job=ended, view=view, dialogs_after=dialogs, rows=rows, all_plan=all_plan,
                      comparisons=comparisons, job_file=self.job_file(job["name"]), sweep=self.job_doc(job["name"], "sweep.json"),
                      diff=self.job_doc(job["name"], "diff.json"))
            return
        self.keep("F.8", tries=tries)
        raise AssertionError(f"the second run was never caught running in {TRIES} tries: {tries}")

    def pause_sweep(self, job: str) -> int | None:
        """Pause a running job's sweep once one of its conversations has finished: the process group
        that is paused, for the caller to let go on. `None` when every conversation finished first."""
        lab = self.m.lab()
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            held = lab.get(f"/jobs/{m.q(job)}")
            if held["status"] in m.TERMINAL_STATES:
                return None
            if held["progress"]["episodes_done"]:
                try:
                    sweeps = {os.getpgid(pid) for pid, command in m.programs_of(self.m.env) if "poisson-prove" in command and " sweep " in command}
                    if not sweeps:
                        return None
                    [sweep] = sweeps
                    os.killpg(sweep, signal.SIGSTOP)
                except ProcessLookupError:
                    return None
                progress = lab.get(f"/jobs/{m.q(job)}")["progress"]
                if progress["episodes_done"] < progress["episodes_total"]:
                    return sweep
                os.killpg(sweep, signal.SIGCONT)
                return None
            time.sleep(0.05)
        raise AssertionError(f"no conversation of {job} finished in 120 seconds")

    def end(self) -> None:
        lab = self.m.lab()
        self.keep("end", jobs=lab.jobs(), refusals=self.m.refusals(), foreign=self.browser.foreign if self.browser else [],
                  browser_calls=self.browser.calls if self.browser else [])


def urlpath(url: str) -> str:
    from urllib.parse import urlsplit

    return urlsplit(url).path


del subprocess
