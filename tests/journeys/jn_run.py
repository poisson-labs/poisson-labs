"""What every journey's run shares: its steps made in order, each step's sight kept for the tests to
hold, a step whose mechanics broke kept with its traceback, and the counts JN.2 compares (jobs
against the `y` keys and Start clicks sent) after every step.

A step records what it saw and does not judge it: the tests do. A step raises only when the journey
cannot go on (a page that never draws, a job that never ends). The steps after it are then
"waiting on" it, and every test that reads them says which step broke and why.

Where a step's product is not built yet, the step still records what the product shows, so that its
tests fail for that reason, and the journey goes on by the next route the lab offers a person (for
journey A before the first run is built: `/plan smoke` in the demo's folder). Each such detour is
written down in `detours`, and the tests of the step it stands in for read it.
"""

from __future__ import annotations

import contextlib
import json
import urllib.parse
import re
import shutil
import time
import traceback
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import pytest

import jn_machine as m

VIEW = """() => {
  const main = document.querySelector('main[data-page]');
  if (!main) return null;
  // A change's page keeps Prove's sentences, the limit and the statistics inside "How sure",
  // closed until asked for: a person who reads them opens it, and so does every view.
  const sure = main.querySelector('[data-piece="how-sure"][aria-expanded="false"]');
  if (sure) sure.click();
  const t = (e) => (e && e.innerText ? e.innerText : '').trim();
  const pieces = {};
  main.querySelectorAll('[data-piece]').forEach((e) => { (pieces[e.dataset.piece] = pieces[e.dataset.piece] || []).push(t(e)); });
  const facts = {};
  document.querySelectorAll('[data-piece="band"] [data-fact]').forEach((e) => { facts[e.dataset.fact] = t(e); });
  const tabs = {};
  document.querySelectorAll('[data-tab]').forEach((e) => {
    const count = e.querySelector('[data-tab-count]');
    tabs[e.dataset.tab] = {text: t(e), count: count ? t(count) : null, tone: count ? (count.dataset.tone || null) : null,
                           dot: !!e.querySelector('[data-running-dot]')};
  });
  const rows = [...main.querySelectorAll('tr[data-row]')].map((e) => ({row: e.dataset.row, kind: e.dataset.kind || null, text: t(e),
                                                                     current: e.getAttribute('aria-current') === 'true'}));
  const cells = [...main.querySelectorAll('[data-cell]')].map((e) => ({seed: e.dataset.seed || null, outcome: e.dataset.outcome || null,
    side: (e.closest('[data-side]') || {dataset: {}}).dataset.side || null, row: (e.closest('tr[data-row]') || {dataset: {}}).dataset.row || null}));
  const chips = [...document.querySelectorAll('[data-chip]')].map((e) => ({kind: e.dataset.chip, text: t(e), href: e.getAttribute('href'),
                                                                         muted: e.hasAttribute('data-muted')}));
  const actions = [...main.querySelectorAll('button, a')].map((e) => ({text: t(e), href: e.getAttribute('href'), primary: e.hasAttribute('data-primary')}))
    .filter((a) => a.text);
  const steps = [...main.querySelectorAll('tr[data-step]')].map((e) => ({step: e.dataset.step, text: t(e),
    reached: t(e.querySelector('[data-piece="reached"]')), ended: t(e.querySelector('[data-piece="ended"]')),
    baseline: t(e.querySelector('[data-piece="baseline-reached"]')), name: t(e.querySelector('[data-piece="step-name"]'))}));
  const parts = [...main.querySelectorAll('[data-path-part]')].map((e) => ({part: e.dataset.pathPart, text: t(e),
    ended: e.getAttribute('data-ended') === 'true', changed: e.getAttribute('data-changed') === 'true'}));
  const states = {};
  main.querySelectorAll('[data-piece][data-state]').forEach((e) => { states[e.dataset.piece] = e.dataset.state; });
  // captured conversation text: the agent's and the customer's own words, which the lab shows and does not write
  const contents = [...main.querySelectorAll('[data-piece="content"]')].map((e) => t(e));
  return {page: main.dataset.page, state: main.dataset.state, path: location.pathname + location.search, text: t(main), contents,
          title: t(document.querySelector('h1')), pieces, facts, tabs, rows, cells, chips, actions, steps, parts, states,
          primary: t(main.querySelector('[data-primary]'))};
}"""

MONEY = re.compile(r"\$\s?([0-9][0-9,]*(?:\.[0-9]+)?)")


def money_on(text: str) -> list[Decimal]:
    """Every dollar figure written in a text, as numbers."""
    found: list[Decimal] = []
    for raw in MONEY.findall(text):
        with contextlib.suppress(InvalidOperation):
            found.append(Decimal(raw.replace(",", "")))
    return found


def as_money(value: Any) -> Decimal | None:
    if value is None:
        return None
    with contextlib.suppress(InvalidOperation, TypeError, ValueError):
        return Decimal(str(value))
    return None


class Run:
    """One journey's run: `steps` made in order, each by its `_step_<name>` method."""

    steps: tuple[str, ...] = ()
    letter = "?"

    def __init__(self, machine: m.Machine) -> None:
        self.m = machine
        self.seen: dict[str, dict[str, Any]] = {}
        self.broke: dict[str, str] = {}
        self.waits: dict[str, str] = {}
        self.detours: dict[str, str] = {}
        self.counts: dict[str, tuple[int, int]] = {}
        self.starts = 0
        self.jobs_at_start = 0
        self.browser: m.Browser | None = None
        self.views: list[dict[str, Any]] = []
        self.results: list[dict[str, Any]] = []
        self.files_after: list[tuple[str, bytes]] = []
        #: Read from each machine at the journey's end, before it is closed: the network bar's
        #: answer to a connection beyond loopback, the Python and the lab's verdict words.
        self.final: dict[str, Any] = {}
        self.ended_clean = False

    # ---- the run

    def run(self) -> Run:
        try:
            self.begin()
            for name in self.steps:
                self._step(name, getattr(self, "_step_" + name.replace(".", "_")))
        finally:
            self._end()
        return self

    def begin(self) -> None:
        """What the journey's start state needs before its first step."""

    def _step(self, name: str, make: Callable[[], None]) -> None:
        if self.broke:
            self.waits[name] = next(iter(self.broke))
            return
        try:
            make()
        except Exception:  # noqa: BLE001 - kept, and said by every test that reads this step
            self.broke[name] = traceback.format_exc()
        with contextlib.suppress(Exception):
            self.counts[name] = (self.job_count(), self.starts)

    def job_count(self) -> int:
        if not (self.m.lab_home / "service.address").is_file():
            return 0
        lab = self.m.lab()
        return len([j for j in lab.jobs() if j.get("kind") not in m.NOT_RUNS]) - self.jobs_at_start

    def keep(self, step: str, /, **seen: Any) -> dict[str, Any]:
        self.seen.setdefault(step, {}).update(seen)
        return self.seen[step]

    # ---- the browser

    def browser_asked(self, term: m.Terminal, seconds: float = 30.0) -> list[str]:
        """Each address the browser was asked to open, once there is one or `seconds` have passed. The
        chat asks after it has seen its job end, which can be a while after the job ended."""
        deadline = time.monotonic() + seconds
        while not self.m.opened() and time.monotonic() < deadline:
            term.read(0.5)
        return list(self.m.opened())

    def open_browser(self) -> m.Browser:
        if self.browser is None:
            self.browser = m.Browser(self.m.kept)
        return self.browser

    def run_tab(self, tag: str) -> dict[str, Any] | None:
        """On a change's page, its Run tab read once, where the page keeps the command Prove ran;
        then the page as it was."""
        assert self.browser is not None
        here = self.browser.page.url
        parts = urllib.parse.urlsplit(here)
        if "/changes/" not in parts.path:
            return None
        self.browser.go(urllib.parse.urlunsplit(parts._replace(query="tab=run")))
        got = self.view(f"{tag}-run")
        self.browser.go(here)
        return got

    def view(self, tag: str) -> dict[str, Any]:
        """The page as it stands, kept."""
        assert self.browser is not None
        self.browser.ready()
        got = dict(self.browser.page.evaluate(VIEW) or {})
        got["tag"] = tag
        self.views.append(got)
        self.browser.shot(f"{self.letter}-{tag}")
        return got

    def click_text(self, text: str, *, role: str = "button, a", exact: bool = True) -> None:
        """Click what a person reads as `text` on the page."""
        assert self.browser is not None
        page = self.browser.page
        found = None
        for one in page.query_selector_all(role):
            said = (one.inner_text() or "").strip()
            if (said == text) if exact else (text in said):
                if one.is_visible():
                    found = one
                    break
        assert found is not None, f"nothing on {page.url} reads {text!r}; it shows:\n{self.browser.text()[:3000]}"
        found.click()

    def watch_page(self, until: Callable[[dict[str, Any]], bool], tag: str, *, seconds: float = m.JOB_SECONDS,
                   every: float = 0.5) -> list[dict[str, Any]]:
        """Views of the page, kept as it changes, until `until` holds of one."""
        assert self.browser is not None
        deadline = time.monotonic() + seconds
        got: list[dict[str, Any]] = []
        last = None
        while True:
            with contextlib.suppress(Exception):
                one = dict(self.browser.page.evaluate(VIEW) or {})
                key = (one.get("page"), one.get("state"), one.get("text"))
                if key != last:
                    one["tag"] = f"{tag}-{len(got)}"
                    got.append(one)
                    self.views.append(one)
                    last = key
                if until(one):
                    return got
            assert time.monotonic() < deadline, f"the page never reached what {tag} waits for; last: {got[-1:] if got else None}"
            for term in self.m.terms:
                if not term.ended:
                    term.read(0.05)
            time.sleep(every)

    # ---- reading the documents of the run

    def job_file(self, job: str) -> dict[str, Any]:
        return dict(json.loads((self.m.lab_home / "jobs" / job / "job.json").read_text(encoding="utf-8")))

    def job_doc(self, job: str, name: str) -> Any:
        path = self.m.lab_home / "jobs" / job / name
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def new_job(self, before: list[dict[str, Any]], *, seconds: float = 120.0, machine: m.Machine | None = None) -> dict[str, Any] | None:
        """The first job that was not among `before`, on the journey's machine or the one given."""
        names = {job["name"] for job in before}
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            fresh = [job for job in (machine or self.m).lab().jobs() if job["name"] not in names]
            if fresh:
                return fresh[0]
            for term in self.m.terms:
                if not term.ended:
                    term.read(0.2)
            time.sleep(0.3)
        return None

    def verdict_words(self) -> list[str]:
        done = self.m.py("-c", "import json; from poisson_labs.server import _wire as w; print(json.dumps(sorted(w.VERDICT_WORDS)))")
        return list(json.loads(done.out)) if done.code == 0 else []

    # ---- snapshots

    def snapshot(self, into: Path) -> None:
        """The demo copy, the lab's home and the Prove store, as this step left them."""
        if into.exists():
            shutil.rmtree(into)
        into.mkdir(parents=True)
        shutil.copytree(self.m.home, into / "home", symlinks=True)
        shutil.copytree(self.m.acted, into / "here", symlinks=True)
        (into / "made_by.json").write_text(json.dumps({"journey": self.letter, "after": list(self.seen)}), encoding="utf-8")

    # ---- the end: nothing is left running; what JN.3 scans is read first

    def _end(self) -> None:
        with contextlib.suppress(Exception):
            self.end()
        if self.browser is not None:
            self.browser.close()
        for term in self.m.terms:
            term.close()
        for agent in self.m.agents:
            agent.close()
        with contextlib.suppress(Exception):
            self.files_after = [(str(path), path.read_bytes()) for path in self.m.files() if path.stat().st_size < 50_000_000]
        with contextlib.suppress(Exception):
            self.final = self.read_final(self.m)
        self.m.close()
        self.ended_clean = True

    def end(self) -> None:
        """What a journey does last, before the machine is closed."""

    @staticmethod
    def read_final(machine: m.Machine) -> dict[str, Any]:
        # what the journey tried, read before the bar is probed: the probe's own refusal is not the journey's
        refusals = machine.refusals()
        probe = machine.py("-c", "import socket; s = socket.socket(); s.settimeout(3); s.connect(('192.0.2.1', 80))")
        python = machine.py("-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])").out.strip()
        words = machine.py("-c", "import json; from poisson_labs.server import _wire as w; print(json.dumps(sorted(w.VERDICT_WORDS)))")
        return {"probe": {"code": probe.code, "said": probe.out + probe.err}, "python": python,
                "verdict_words": json.loads(words.out) if words.code == 0 else [],
                "environ_keys": [name for name in m.KEY_VARIABLES if name in machine.environ()],
                "refusals": refusals, "versions": dict(machine.versions),
                # every comparison's diff/1 the lab made on this machine, as the lab keeps it
                "diffs": [json.loads(p.read_text(encoding="utf-8")) for p in sorted((machine.lab_home / "jobs").glob("*/diff.json"))]}

    # ---- for the tests

    def at(self, step: str) -> dict[str, Any]:
        """What a step saw. A step that broke is a plain failure with what broke it; a step after it
        says which step it waits on."""
        if step in self.broke:
            pytest.fail(f"journey {self.letter} step {step} broke:\n{self.broke[step]}\n{self.screens()}", pytrace=False)
        if step in self.waits:
            first = self.waits[step]
            pytest.fail(f"journey {self.letter} step {step} waits on step {first}, which broke:\n{self.broke[first]}", pytrace=False)
        assert step in self.seen, f"journey {self.letter} never reached step {step}"
        return self.seen[step]

    def screens(self, most: int = 3000) -> str:
        return "\n".join(f"--- terminal {at + 1} ({' '.join(t.argv[1:])}), typed {t.typed}\n{t.flat[-most:]}"
                         for at, t in enumerate(self.m.terms))

    def every_screen(self) -> str:
        return "\n".join(t.flat for t in self.m.terms)

    def every_view_text(self) -> str:
        return "\n".join(str(v.get("text") or "") for v in self.views)


def one_line_with(text: str, *needles: str) -> list[str]:
    return [line for line in text.splitlines() if all(n in line for n in needles)]
