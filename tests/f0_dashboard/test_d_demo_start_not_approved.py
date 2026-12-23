"""No page says a person approved what `poisson demo` started.

The demo's two runs replay recorded replies and cost $0, so the command starts them without
asking: nobody types `y` and nobody presses Start. A change's Run tab names its second stage for
the yes a person gave ("Approve"). For a run the demo's own command started there was no yes, so
the stage is "Start" and says the command started it without asking. A run a person did say yes
to keeps its "Approve" stage, on a demo system too.

The demo's tests read the dashboard from the lab's own local server after `poisson demo` has run
once on the story fixture demo, as `test_d_demo_story.py` does.

Pieces these tests find, beside the folder's list (`README.md`): on a change's Run tab `stages`,
each stage `[data-stage="<its name>"]`.
"""

from __future__ import annotations

import re
from typing import Any

import d_support as d
from d_support import Dash, Standin
import test_d_demo_story as told
from test_d_demo_story import Ran

story = told.story

#: Words that say a person gave a yes.
A_YES = re.compile(r"\bapproved?\b|y in the terminal|pressed Start|· Start\b", re.I)


def opened(ran: Ran, browser: Any, route: str, page_id: str) -> Any:
    """A route of the demo's server, with its query: the page is opened by its plain address
    first, which is the one a one-time code is added to."""
    plain, _, query = route.partition("?")
    page = ran.open(browser, plain, page_id)
    if query:
        page.goto(f"http://localhost:{ran.stage.port}{route}")
        page.wait_for_selector(f'main[data-page="{page_id}"]:not([data-state="loading"])')
    return page


def run_tab(ran: Ran, browser: Any) -> Any:
    _, _, system, number = ran.ok().shown.address()
    page = opened(ran, browser, f"/{system}/changes/{number}?tab=run", "P2")
    d.part(page, "stages").wait_for()
    return page


def test_the_demos_run_tab_names_no_approval(story: Ran, browser: Any) -> None:
    """The Run tab of the change `poisson demo` measured: its stages are Plan, Start, Simulate
    and Compare; the plan is said to be the command's; the start says the command started it
    without asking, on recorded replies, at $0; and nothing in the stages says a person
    approved it or typed `y`."""
    page = run_tab(story, browser)
    stages = d.part(page, "stages")
    assert stages.locator("[data-stage]").evaluate_all("ss => ss.map(s => s.dataset.stage)") == ["Plan", "Start", "Simulate", "Compare"]
    said = d.words(stages.inner_text())
    assert not A_YES.search(said), said
    start = d.words(stages.locator('[data-stage="Start"]').inner_text())
    assert "started by poisson demo without asking" in start and "recorded replies" in start and "$0" in start, start
    assert "by poisson demo" in d.words(stages.locator('[data-stage="Plan"]').inner_text())


def test_no_page_of_the_demo_says_a_person_said_yes_to_its_runs(story: Ran, browser: Any) -> None:
    """Every page that words who started the demo's runs: the change page on its three tabs,
    the Changes list, the Runs list, each run's page and a conversation's page. None says the
    run was approved, or started by `y` or by Start."""
    address = story.ok().shown.address()
    system, number = address[2], address[3]
    comparison = story.comparison()
    runs = [comparison["runs"]["before"]["name"], comparison["runs"]["after"]["name"]]
    pair = story.stage.items(f"/comparisons/{story.kd.q(comparison['name'])}/rows")[0]
    routes = [(f"/{system}/changes/{number}", "P2"), (f"/{system}/changes/{number}?tab=code", "P2"), (f"/{system}/changes/{number}?tab=run", "P2"),
              (f"/{system}/changes", "P1"), (f"/{system}/runs", "P3"),
              (f"/{system}/runs/{runs[1]}/conversations/{pair['scenario']}:{pair['seed']}", "P8"),
              (f"/{system}/runs/{runs[0]}/conversations/{pair['scenario']}:{pair['seed']}", "P8")]
    for route, page_id in routes:
        page = opened(story, browser, route, page_id)
        page.wait_for_function("() => !/y in the terminal/.test(document.querySelector('main').innerText) || performance.now() > 4000")
        page.wait_for_timeout(600)
        said = d.words(page.locator("main").inner_text())
        # The Runs page says, of every other run, that it starts only on a yes: that sentence is
        # about no run of the demo's.
        said = said.replace("Any other run starts only when a person presses Start or types y.", "")
        assert not A_YES.search(said), (route, A_YES.search(said).group(0), said[:400])
        page.context.close()


def test_a_run_a_person_said_yes_to_keeps_its_approve_stage(dash: Dash, standin: Standin) -> None:
    """On a system that is no demo, a change started with `y` at the terminal: its Run tab's
    second stage is "Approve", worded as approved, by that yes."""
    d.everywhere(standin, d.WORSE, lambda c: c.update(started=d.started("cli")))
    page = dash.open(d.change_route(d.WORSE) + "?tab=run", ready="P2")
    stages = d.part(page, "stages")
    stages.wait_for()
    names = stages.locator("[data-stage]").evaluate_all("ss => ss.map(s => s.dataset.stage)")
    assert names == ["Plan", "Approve", "Simulate", "Compare"], names
