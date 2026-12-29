"""Journey A, first run: its fifteen steps, run once on a machine
of its own from `S0`, each step's sight kept. The snapshots `S1` to `S3` are made here, by running
these steps and by nothing else (JN.9).
"""

from __future__ import annotations

import contextlib
import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import jn_machine as m
from jn_run import Run

USE_THE_DEMO = "1 Use the demo repo"
RUN_IT = "Run it? [y/N]"
#: The steps of the first run as the setup names them; the repo step's header is `the repo`, with
#: no count.
SETUP_MODEL = "setup 1 of 3"
SETUP_KEYS = "setup 2 of 3"
#: A key's hidden question at setup 2 of 3: the variable's name, and that nothing typed is shown.
HIDDEN_QUESTION = re.compile(r"\b[A-Z][A-Z0-9_]*_KEY\b.*\bhidden\b")
SETUP_REPO = "the repo"
#: The one sentence of the first screen and the line a command prints when it started the server
#: (A.1): read from the lab as installed, never written here.
STARTED = re.compile(r"started the (?:lab's )?local server at localhost:(\d+)")


class JourneyA(Run):
    letter = "A"
    steps = ("A.1", "A.2", "A.3", "A.4", "A.5", "A.6", "A.7", "A.8", "A.9", "A.10", "A.11", "A.12", "A.13", "A.14", "A.15")

    def __init__(self, machine: m.Machine, snapshots: Path, *, model_root: Path) -> None:
        super().__init__(machine)
        self.model_root = model_root
        self.snapshots = snapshots
        self.term: m.Terminal | None = None
        self.system: str | None = None
        self.folder: Path | None = None
        self.jobs: dict[str, dict[str, Any]] = {}
        self.model: m.StandInModel | None = None

    # ---- helpers

    @property
    def t(self) -> m.Terminal:
        assert self.term is not None
        return self.term

    def git(self, *args: str) -> str:
        assert self.folder is not None
        done = subprocess.run(["git", "-C", str(self.folder), *args], capture_output=True, text=True, check=False)
        return done.stdout

    def tree_state(self) -> dict[str, Any]:
        """The demo copy's git state: its commits and what differs from its commit."""
        if self.folder is None or not (self.folder / ".git").exists():
            return {}
        return {"commits": self.git("rev-list", "--count", "HEAD").strip(), "status": self.git("status", "--porcelain", "--untracked-files=all"),
                "diff": self.git("diff", "--name-only", "HEAD")}

    def record(self) -> dict[str, Any] | None:
        if self.folder is None:
            return None
        file = self.folder / ".poisson" / "lab" / "demo.json"
        return dict(json.loads(file.read_text(encoding="utf-8"))) if file.is_file() else None

    def written(self) -> dict[str, tuple[int, int]]:
        """Every file under the machine's home and the folder acted in, with its size and time."""
        out: dict[str, tuple[int, int]] = {}
        for top in (self.m.home, self.m.acted, self.m.root):
            for path in top.rglob("*") if top != self.m.root else top.iterdir():
                with contextlib.suppress(OSError):
                    if path.is_file():
                        st = path.stat()
                        out[str(path)] = (st.st_size, st.st_mtime_ns)
        return out

    def follow_job(self, job: str) -> dict[str, Any]:
        """A job to its end, the chat's window sampled all the while (the job's line is redrawn
        in place)."""
        lab = self.m.lab()
        deadline = time.monotonic() + m.JOB_SECONDS
        while True:
            held = lab.get(f"/jobs/{m.q(job)}")
            if self.term is not None and not self.term.ended:
                self.term.read(0.25)
                self.term.sample()
            if held["status"] in m.TERMINAL_STATES:
                return dict(held)
            assert time.monotonic() < deadline, f"job {job} is still {held['status']}"
            time.sleep(0.25)

    # ---- the steps

    def _step_A_1(self) -> None:
        """`poisson` in the empty folder."""
        assert sorted(p.name for p in self.m.acted.iterdir()) == [], "the folder is not empty"
        self.keep("A.1", port_7878_taken_before=m.port_taken(7878), files_before=sorted(self.written()))
        # Ollama answers with the model not pulled, so setup 1 of 3 has its question (A.2)
        self.model = m.StandInModel(self.m.model_port, pulled=False)
        self.term = self.m.terminal()
        self.t.until(re.compile(re.escape(SETUP_MODEL) + "|" + re.escape("[y/N]") + "|" + re.escape(USE_THE_DEMO)), 120)
        self.t.quiet(2.0, 20.0)
        found = STARTED.search(self.t.flat)
        health = None
        if (self.m.lab_home / "service.address").is_file():
            with contextlib.suppress(Exception):
                health = self.m.lab().alive()
        self.keep("A.1", screen=self.t.flat, lines=self.t.seen(), port=int(found.group(1)) if found else None, health=health,
                  version=self.m.versions.get("poisson-labs"))

    def _step_A_2(self) -> None:
        """Setup 1 of 3, the model: `n`."""
        before = self.t.flat
        asked = "[y/N]" in before and USE_THE_DEMO not in before
        at = len(self.t.flat)
        if asked:
            at = self.t.type("n")
            self.t.until(re.compile(re.escape(SETUP_KEYS) + "|" + re.escape(USE_THE_DEMO)), 90, after=at)
            self.t.quiet(1.5, 10.0)
        self.keep("A.2", asked=asked, before=before, after=self.t.flat[at:], pulls=self.model.pulls(), ollama_asked=self.m.ollama_asked())
        self.model.close()

    def _step_A_3(self) -> None:
        """Setup 2 of 3, keys: Enter at each key's hidden question."""
        shown = SETUP_KEYS in self.t.flat
        at = len(self.t.flat)
        if shown and USE_THE_DEMO not in self.t.flat[self.t.flat.index(SETUP_KEYS):]:
            at = self.t.type("")
            deadline = time.monotonic() + 60
            while USE_THE_DEMO not in self.t.flat[at:] and time.monotonic() < deadline:
                self.t.quiet(1.0, 10.0)
                if USE_THE_DEMO not in self.t.flat[at:] and HIDDEN_QUESTION.search(self.t.flat[at:].rstrip().rsplit("\n", 1)[-1]):
                    self.t.type("")
            self.t.until(USE_THE_DEMO, 60, after=at)
            self.t.quiet(1.0, 10.0)
        start = self.t.flat.find(SETUP_KEYS)
        self.keep("A.3", shown=shown, section=self.t.flat[start:] if start >= 0 else "", after=self.t.flat[at:])

    def _step_A_4(self) -> None:
        """Setup 3 of 3, the repo: `1`."""
        # Any other yes-or-no question before the repo choice is answered no, as a person who
        # wants the demo would answer it.
        deadline = time.monotonic() + 120
        while USE_THE_DEMO not in self.t.flat and time.monotonic() < deadline:
            if self.t.flat.rstrip().endswith("[y/N]"):
                self.t.type("n")
            self.t.read(0.5)
        assert USE_THE_DEMO in self.t.flat, f"the first run never offered {USE_THE_DEMO!r}\n{self.screens()}"
        choice = self.t.flat[self.t.flat.rfind(SETUP_REPO, 0, self.t.flat.index(USE_THE_DEMO)):] if SETUP_REPO in self.t.flat else ""
        files_before = self.written()
        at = self.t.type("1")
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            laid = [p for p in self.m.acted.iterdir() if (p / ".poisson" / "lab" / "demo.json").is_file()]
            if laid:
                self.folder = laid[0]
                break
            self.t.read(0.3)
        assert self.folder is not None, f"`1` laid no demo down in {self.m.acted}\n{self.screens()}"
        # `1` goes on to plan the first conversation, and the plan's dry run makes a temporary
        # folder of Prove's and removes it when it ends. The files are read once the plan has
        # answered, so that run has ended: what it leaves behind is still read.
        self.t.until(RUN_IT, 120, after=at)
        self.t.quiet(2.0, 30.0)
        lab = self.m.lab()
        systems = lab.listed("/systems")
        self.system = next((s["name"] for s in systems if s.get("demo") or True), None)
        files_after = self.written()
        new = sorted(path for path in files_after if files_before.get(path) != files_after[path])
        self.keep("A.4", at=at, choice=choice, after=self.t.flat[at:], folder=str(self.folder), system=self.system, written=new,
                  tree=self.tree_state(), record=self.record(), systems=systems)
        self.jobs_at_start = 0

    def _step_A_5(self) -> None:
        """The setup review, read as it follows `1`."""
        at = self.seen["A.4"]["at"]
        self.t.until(RUN_IT, 120, after=at)
        self.t.quiet(1.0, 10.0)
        self.keep("A.5", after=self.t.flat[at:], asked=RUN_IT in self.t.flat[at:], tree=self.tree_state())

    def _step_A_6(self) -> None:
        """`y` at the plan for one conversation."""
        lab = self.m.lab()
        at = self.seen["A.4"]["at"]
        chat = self.t
        if not self.seen["A.5"]["asked"]:
            # The plan for one conversation did not follow `1`, which A.5 and A.6's tests say. So that
            # the steps after it are still seen, the one conversation is planned as the chat offers
            # it in the demo's own folder: `/plan smoke`.
            self.detours["A.6"] = "the first run asked no plan after `1`: the one conversation was planned with `/plan smoke` in a chat opened in the demo's folder"
            chat.type("/exit")
            chat.end(30)
            chat = self.m.terminal(cwd=self.folder)
            self.term = chat
            chat.until(re.compile(r"\S"), 60)
            chat.quiet(2.0, 30.0)
            at = chat.type("/plan smoke")
            assert chat.until(RUN_IT, 240, after=at), f"`/plan smoke` asked nothing\n{self.screens()}"
            chat.quiet(1.0, 5.0)
        before = lab.jobs()
        plans = lab.listed(f"/systems/{m.q(m.DEMO_SYSTEM)}/plans") if lab.ask("GET", f"/systems/{m.q(m.DEMO_SYSTEM)}/plans").status == 200 else []
        jobs_before_y = len(before)
        at_y = chat.type("y")
        self.starts += 1
        job = self.new_job(before)
        assert job is not None, f"`y` started no job\n{self.screens()}"
        done = self.follow_job(job["name"])
        chat.quiet(2.0, 60.0)
        self.jobs["smoke"] = done
        plan = lab.get(f"/plans/{m.q(done['started']['plan'])}")
        self.keep("A.6", at=at, at_y=at_y, before_y=chat.flat[at:at_y], after_y=chat.flat[at_y:], job=done, plan=plan,
                  sweep=self.job_doc(done["name"], "sweep.json"), jobs_before_y=jobs_before_y, plans=plans,
                  samples=[w for _, w in chat.samples], lines=chat.seen(), verdict_words=self.verdict_words())

    def _step_A_7(self) -> None:
        """Waits: the browser opened on Changes with no baseline."""
        opened = self.browser_asked(self.t)
        browser = self.open_browser()
        if opened:
            url = opened[0]
        else:
            self.detours["A.7"] = "the chat opened no browser: the dashboard was opened through a one-time code the test asked for"
            url = self.m.lab().code_url()
        browser.go(url)
        view = self.view("A.7")
        # the chat prints the address after it has asked the browser to open it
        self.t.until(view["path"].split("?")[0], 30.0, after=self.seen["A.6"]["at_y"])
        lab = self.m.lab()
        self.keep("A.7", opened=opened, chat=self.t.flat[self.seen["A.6"]["at_y"]:], view=view, url_used=url,
                  system=lab.get(f"/systems/{m.q(self.system)}"), tree=self.tree_state())
        self.snapshot(self.snapshots / "S1")

    def _step_A_8(self) -> None:
        """Run baseline."""
        before = self.job_count()
        self.click_text("Run baseline")
        assert self.browser is not None
        self.browser.page.wait_for_function("() => (document.querySelector('main[data-page]') || {dataset: {}}).dataset.page === 'P4'",
                                            timeout=60000)
        view = self.view("A.8")
        name = view["path"].rstrip("/").split("/")[-1].split("?")[0]
        plan = self.m.lab().get(f"/plans/{m.q(name)}")
        self.keep("A.8", view=view, plan=plan, jobs_before=before, jobs_after=self.job_count(), tree=self.tree_state())

    def _step_A_9(self) -> None:
        """Start."""
        before = self.m.lab().jobs()
        address = self.seen["A.8"]["view"]["path"]
        self.click_text("Start")
        self.starts += 1
        views = self.watch_page(lambda v: v.get("page") in ("P5", "P2") or v.get("state") in ("failed", "stopped"), "A.9")
        job = self.new_job(before, seconds=5)
        done = self.m.lab().wait(job["name"]) if job else None
        if done is not None:
            self.jobs["baseline"] = done
        final = self.view("A.9-done")
        self.keep("A.9", views=views, final=final, address=address, job=done,
                  sweep=self.job_doc(done["name"], "sweep.json") if done else None, jobs=self.m.lab().jobs(),
                  baseline=self.m.lab().get(f"/systems/{m.q(self.system)}/baseline"))

    def _step_A_10(self) -> None:
        """Back to changes."""
        self.click_text("Back to changes")
        assert self.browser is not None
        self.browser.page.wait_for_function("() => (document.querySelector('main[data-page]') || {dataset: {}}).dataset.page === 'P1'",
                                            timeout=60000)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            view = self.view("A.10")
            if view.get("state") != "loading":
                break
        self.t.quiet(1.0, 10.0)
        lab = self.m.lab()
        self.keep("A.10", view=view, chat=self.t.flat[self.seen["A.6"]["at_y"]:], system=lab.get(f"/systems/{m.q(self.system)}"),
                  tree=self.tree_state(), record=self.record(), reach=lab.ask("POST", f"/systems/{m.q(self.system)}/downstream",
                                                                                {"ask": "working_tree"}).json)
        self.snapshot(self.snapshots / "S2")

    def _step_A_11(self) -> None:
        """Run simulation."""
        before = self.job_count()
        self.click_text("Run simulation")
        assert self.browser is not None
        self.browser.page.wait_for_function("() => (document.querySelector('main[data-page]') || {dataset: {}}).dataset.page === 'P4'",
                                            timeout=60000)
        view = self.view("A.11")
        name = view["path"].rstrip("/").split("/")[-1].split("?")[0]
        plan = self.m.lab().get(f"/plans/{m.q(name)}")
        self.keep("A.11", view=view, plan=plan, jobs_before=before, jobs_after=self.job_count())

    def _step_A_12(self) -> None:
        """Start."""
        before = self.m.lab().jobs()
        address = self.seen["A.11"]["view"]["path"]
        self.click_text("Start")
        self.starts += 1
        views = self.watch_page(lambda v: v.get("page") == "P2" or v.get("state") in ("failed", "stopped"), "A.12")
        job = self.new_job(before, seconds=5)
        done = self.m.lab().wait(job["name"]) if job else None
        final = self.view("A.12-done")
        self.run_tab("A.12")
        lab = self.m.lab()
        comparison = None
        if done is not None and isinstance((done.get("result") or {}).get("name"), str):
            self.jobs["compare"] = done
            comparison = lab.get(f"/comparisons/{m.q(done['result']['name'])}")
        self.keep("A.12", views=views, final=final, address=address, job=done, comparison=comparison,
                  diff=self.job_doc(done["name"], "diff.json") if done else None,
                  pairs=lab.listed(f"/comparisons/{m.q(done['result']['name'])}/rows") if comparison else None,
                  job_file=self.job_file(done["name"]) if done else None, tree=self.tree_state())
        self.snapshot(self.snapshots / "S3")

    def _step_A_13(self) -> None:
        """See where it fails."""
        assert self.browser is not None
        calls_before = len(self.browser.calls)
        self.click_text("See where it fails")
        self.browser.ready()
        with contextlib.suppress(Exception):
            self.browser.page.wait_for_selector('[data-piece="funnel-sheet"]', timeout=30000)
        time.sleep(1.0)
        view = self.view("A.13")
        self.keep("A.13", view=view, calls=self.browser.calls[calls_before:])
        self.run_tab("A.13")

    def _step_A_14(self) -> None:
        """A cell that did not resolve."""
        assert self.browser is not None
        calls_before = len(self.browser.calls)
        worse = parse_qs(urlsplit(self.browser.page.url).query).get("scenario", [None])[0]
        self.keep("A.14", scenario=worse)
        # a cell of the change's side, in the row of the scenario that got worse
        cell = None
        for one in self.browser.page.query_selector_all('[data-side="after"] [data-cell][data-outcome="not-resolved"], [data-side="after"][data-cell][data-outcome="not-resolved"]'):
            row = one.evaluate("(e) => { const r = e.closest('tr[data-row]'); return r ? r.dataset.row : null; }")
            if one.is_visible() and (worse is None or row == worse):
                cell = one
                break
        assert cell is not None, f"no cell that did not resolve on {self.browser.page.url}"
        cell.click()
        self.browser.page.wait_for_function("() => (document.querySelector('main[data-page]') || {dataset: {}}).dataset.page === 'P8'",
                                            timeout=60000)
        # the transcript is drawn once its text is read from this machine, or found not captured
        with contextlib.suppress(Exception):
            self.browser.page.wait_for_function("""() => { const t = document.querySelector('[data-piece="transcript"]');
                return !!t && !/Reading the text from this machine/.test(t.innerText || ''); }""", timeout=60000)
        time.sleep(1.0)
        view = self.view("A.14")
        markup = self.browser.page.evaluate("""() => { const t = document.querySelector('[data-piece="transcript"]');
            if (!t) return null; return [...t.querySelectorAll('script, img, iframe, object, embed, b, i, strong, em, a, u, h1, h2, h3')].length; }""")
        self.keep("A.14", view=view, calls=self.browser.calls[calls_before:], markup_elements=markup, url=self.browser.page.url)

    def _step_A_15(self) -> None:
        """The Timeline tab."""
        assert self.browser is not None
        calls_before = len(self.browser.calls)
        self.click_text("Timeline")
        with contextlib.suppress(Exception):
            self.browser.page.wait_for_selector('[data-piece="waterfall"], [data-piece="timeline"] .callout, [data-piece="timeline"] [data-state]',
                                                timeout=60000)
        time.sleep(1.0)
        view = self.view("A.15")
        order = self.browser.page.evaluate("""() => [...document.querySelectorAll('[data-piece="waterfall"] [data-side]')].map((e) => e.dataset.side)""")
        errors = self.browser.page.evaluate("""() => [...document.querySelectorAll('[data-piece="waterfall"] .err, [data-piece="waterfall"] [data-span].err')].map((e) => ({
            type: ((e.querySelector('[data-piece="error-type"]') || {}).innerText || '').trim(),
            message: ((e.querySelector('[data-piece="error-message"]') || {}).innerText || '').trim(),
            bar: !!e.querySelector('[data-piece="bar"]'), span: e.dataset.span || null}))""")
        self.keep("A.15", view=view, sides=order, errors=errors, calls=self.browser.calls[calls_before:])

    # ---- the two repeats: A.14 with a model, A.2 with Ollama installed

    def _repeat_A_14(self) -> None:
        """A.14's wording model: a stand-in answering on this machine's loopback, the chat's wording
        model set to it as a person would (`/model`), and then the change's page, which is where
        the lab words with a model. A conversation's page has no worded sentence: the wording
        call words a comparison's verdict and nothing else."""
        assert self.browser is not None
        model = m.StandInModel(self.m.model_port)
        try:
            chat = self.t
            at = chat.type("/model ollama")
            chat.until(re.compile(r"model\s+\S+.*(ollama|qwen)", re.I), 60, after=at)
            chat.quiet(2.0, 30.0)
            said = chat.flat[at:]
            change = self.seen["A.12"]["comparison"]["name"]
            self.browser.go(self.m.lab().origin + f"/{m.q(self.system)}/changes/{m.q(change.rsplit('-', 1)[-1])}")
            time.sleep(2.0)
            with contextlib.suppress(Exception):
                self.browser.page.wait_for_selector('[data-piece="worded"]', timeout=20000)
            view = self.view("A.14-model")
            self.keep("A.14-model", view=view, chat=said, model_calls=list(model.calls))
        finally:
            model.close()

    def _repeat_A_2(self) -> None:
        """A.2's second pass: `y` at setup 1 of 3 with the model server absent, on a machine of its
        own from the same install."""
        second = m.Machine(self.model_root, self.m.installed_wheel, name="a-second", ollama=True)
        try:
            term = second.terminal()
            term.until(re.compile(re.escape("[y/N]") + "|" + re.escape(USE_THE_DEMO)), 120)
            term.quiet(1.5, 10.0)
            asked = "[y/N]" in term.flat and USE_THE_DEMO not in term.flat
            at = len(term.flat)
            if asked:
                at = term.type("y")
                term.until(re.compile(re.escape(SETUP_KEYS) + "|" + re.escape(USE_THE_DEMO)), 120, after=at)
                term.quiet(2.0, 20.0)
            time.sleep(3.0)
            term.read(0.5)
            self.keep("A.2-y", asked=asked, before=term.flat[:at], after=term.flat[at:], refusals=second.refusals(),
                      ollama_asked=second.ollama_asked(), model_port_answers=m.port_taken(second.model_port),
                      files=sorted(str(p) for p in second.files()))
        finally:
            second.close()

    # ---- the end

    def end(self) -> None:
        with contextlib.suppress(Exception):
            if "A.14" in self.seen and not self.broke:
                self._repeat_A_14()
        with contextlib.suppress(Exception):
            self._repeat_A_2()
        # A.2's `/help` once the chat has gone on, in the chat the journey used
        if self.term is not None and not self.term.ended:
            at = self.term.type("/help")
            self.term.until("/exit", 30, after=at)
            self.term.quiet(1.0, 5.0)
            self.keep("A.2", help=self.term.flat[at:])
        self.keep("end", jobs=self.m.lab().jobs(), browser_calls=self.browser.calls if self.browser else [],
                  foreign=self.browser.foreign if self.browser else [], errors=self.browser.errors if self.browser else [],
                  refusals=self.m.refusals(), environ_keys=[k for k in m.KEY_VARIABLES if k in self.m.environ()],
                  server_calls=self.m.server.calls if self.m.server else [])
