"""The plan page shows where every side's price came from.

A plan of two sides carries `estimate_sources`, one basis a side in the order of its `sides`.
The page lists them under the estimate, each with its side's name. A plan with no such list (a
plan of one side) shows none. The page also shows the plan's own line where a coding agent asked
for a cap above the setup file's and the plan is held to the file's, and where the price of the
system's model is the setup file's.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Iterator

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "f0_dashboard"))

import d_support as d  # noqa: E402
from d_support import ENGINES, S, Dash, Standin  # noqa: E402

pytest.importorskip("playwright.sync_api", reason="the dashboard's tests drive real browsers through Playwright")


# ---------------------------------------------------------------- F0's fixtures, for this file

@pytest.fixture(scope="module")
def playwright_driver() -> Iterator[Any]:
    d.must_be_built()
    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        yield driver


@pytest.fixture(scope="module", params=ENGINES)
def engine(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(scope="module")
def browser(playwright_driver: Any, engine: str) -> Iterator[Any]:
    launched = getattr(playwright_driver, engine).launch()
    yield launched
    launched.close()


@pytest.fixture
def standin() -> Iterator[Standin]:
    server = Standin(d.dashboard_folder(), "base").start()
    yield server
    server.stop()


@pytest.fixture
def dash(standin: Standin, browser: Any, engine: str) -> Iterator[Dash]:
    driver = Dash(standin, browser, engine)
    yield driver
    driver.close()
    assert not standin.problems, "the page asked what a server refuses:\n" + "\n".join(standin.problems[:20])
    assert not driver.foreign, f"the page asked another origin: {driver.foreign[:10]}"
    assert not driver.errors, "a script failed:\n" + "\n".join(driver.errors[:20])


OLD = "measured: costliest of 6 conversations, 2026-12-08, commit 1a2b3c4, job shop-smoke-1; prices of table t1"
NEW = "measured: costliest of 6 conversations, 2026-12-09, commit 5d6e7f8, job shop-smoke-2; prices of table t1"


def plan_page(dash: Dash, standin: Standin, **fields: Any) -> Any:
    plan = d.planned(standin, "compare", name=f"{S}-fix-1", episodes=24, arm=None, does=None, from_node=None, **fields)
    plan["kind"] = "fix"
    return dash.open(d.run_route(plan["name"]), ready="P4")


def test_a_plan_of_two_sides_lists_each_sides_basis_with_its_name(dash: Dash, standin: Standin) -> None:
    page = plan_page(dash, standin, sides={"old": {}, "new": {}}, estimate_source=NEW, estimate_sources=[OLD, NEW])
    shown = [d.words(t) for t in page.locator('main [data-piece="basis"] li').all_inner_texts()]
    assert shown == [f"old: {OLD}", f"new: {NEW}"], shown


def test_a_side_with_no_basis_says_so(dash: Dash, standin: Standin) -> None:
    page = plan_page(dash, standin, sides={"old": {}, "new": {}}, estimate_source=NEW, estimate_sources=[None, NEW])
    shown = [d.words(t) for t in page.locator('main [data-piece="basis"] li').all_inner_texts()]
    assert shown == ["old: not known", f"new: {NEW}"], shown


def test_a_plan_with_no_list_shows_none(dash: Dash, standin: Standin) -> None:
    page = plan_page(dash, standin, estimate_source=NEW)
    assert page.locator('main [data-piece="basis"]').count() == 0
    page = plan_page(dash, standin, estimate_source=None, estimate_sources=None)
    assert page.locator('main [data-piece="basis"]').count() == 0


HELD = "The cap asked for, $50.00, is above the $2.00 in poisson.toml, so this plan is held to $2.00."


def test_a_plan_held_to_the_files_cap_says_so_on_its_page(dash: Dash, standin: Standin) -> None:
    page = plan_page(dash, standin, cap_usd="2.00", says=[HELD, "Another line of the plan's."])
    shown = d.words(page.locator("main").inner_text())
    assert shown.count(HELD) == 1 and f"Cap {HELD}" in shown, shown
    page = plan_page(dash, standin, cap_usd="2.00", says=["Another line of the plan's."])
    assert "The cap asked for" not in d.words(page.locator("main").inner_text())


PRICED = ("The price of the system's model is poisson.toml's, read 2026-12-30: $2 a million input tokens, $0.50 cached, and $8 a million "
          "output tokens. Cache writes and very long prompts are counted at the highest rate the lab's price table has for OpenAI.")


def test_a_plan_priced_from_the_setup_file_says_so_on_its_page(dash: Dash, standin: Standin) -> None:
    page = plan_page(dash, standin, says=["Another line of the plan's.", PRICED])
    shown = d.words(page.locator("main").inner_text())
    assert shown.count(PRICED) == 1 and f"Price {PRICED}" in shown, shown
    page = plan_page(dash, standin, says=["Another line of the plan's."])
    assert "The price of the system's model" not in d.words(page.locator("main").inner_text())
