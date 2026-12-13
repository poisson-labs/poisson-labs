"""The plan page and the runs list say what a run is and what it cost.

MPT.90 to MPT.99: the plan page's lead names the
plan's kind and size for every kind (a fix or a demo recording plan is "{N conversations} on two
sides", a smoke of several scenarios "{N conversations}", never "One conversation." for more
than one), and the runs list's cost is the job's `progress.spent_usd`, never Prove's printed
total in its place.

As F0's own dashboard tests do (tests/f0_dashboard), each test drives the dashboard's own files
in real browser engines through Playwright, against F0's stand-in API on loopback. Nothing here
calls a model, reads a key or spends.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Iterator

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "f0_dashboard"))

import d_support as d  # noqa: E402
from d_support import ENGINES, ROUTES, S, SWAP_RUN, Dash, Standin  # noqa: E402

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


def lead_of(dash: Dash, standin: Standin, kind: str, **fields: Any) -> str:
    """The lead of the plan page of a plan of this kind nobody has started, filed (from the
    stand-in's compare plan) with these fields."""
    plan = d.planned(standin, "compare", **fields)
    plan["kind"] = kind
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    lead = page.locator("main [data-lead]").first
    return d.text_of(lead)


# ---------------------------------------------------------------- MPT.90: a plan of two sides

@pytest.mark.parametrize("kind", ["fix", "demo_recording"])
def test_mpt_90_a_plan_of_two_sides_leads_with_its_size_on_two_sides(dash: Dash, standin: Standin, kind: str) -> None:
    """MPT.90: a fix or a demo recording plan's lead is "{N conversations} on two sides", N the
    plan's `episodes`, and never "One conversation."."""
    lead = lead_of(dash, standin, kind=kind, name=f"{S}-{kind.replace('_', '-')}-1", episodes=24, arm=None, does=None,
                   from_node=None)
    assert "24 conversations on two sides" in lead, f"the {kind} plan's lead names no size on two sides: {lead!r}"
    assert "One conversation." not in lead, f"the {kind} plan's lead says one conversation: {lead!r}"


# ---------------------------------------------------------------- MPT.91: a smoke of several scenarios

def test_mpt_91_a_smoke_of_several_scenarios_leads_with_its_size(dash: Dash, standin: Standin) -> None:
    """MPT.91: a smoke of several scenarios leads with "{N conversations}", and never "One
    conversation." for more than one."""
    three = ["refund-simple", "refund-partial", "order-status"]
    lead = lead_of(dash, standin, kind="smoke", name=f"{S}-smoke-2", episodes=3, scenarios=three, covers=three, leaves_out=[],
                   arm=None, does=None, from_node=None)
    assert "3 conversations" in lead, f"the smoke's lead names no size: {lead!r}"
    assert "One conversation." not in lead, f"a smoke of three conversations leads with one: {lead!r}"


# ---------------------------------------------------------------- MPT.92: the runs list's cost

def test_mpt_92_the_runs_lists_cost_is_the_jobs_spend(dash: Dash, standin: Standin) -> None:
    """MPT.92: a finished run's cost on the runs list is its job's `progress.spent_usd` (the
    gateway's spend), never the run's `cost_usd`, Prove's printed total, in its place."""
    job = f"{S}-compare-12"
    d.everywhere(standin, job, lambda record: record["progress"].update(spent_usd="0.37") if isinstance(record.get("progress"), dict) else None)
    d.everywhere(standin, SWAP_RUN, lambda record: record.update(cost_usd="9.99") if "cost_usd" in record else None)
    assert standin.get(f"/jobs/{job}")["progress"]["spent_usd"] == "0.37"
    page = dash.open(ROUTES["P3"], ready="P3")
    heads = [d.words(t) for t in page.locator("main thead th").all_inner_texts()]
    row = page.locator(f'main tr[data-row="{SWAP_RUN}"]')
    assert row.count() == 1, f"no row for {SWAP_RUN}"
    cost = d.words(row.locator("td").nth(heads.index("Cost")).inner_text())
    assert cost == "$0.37", f"the runs list shows {cost!r} for a run whose job spent $0.37 (Prove's total: $9.99)"
