"""A run in which conversations were stopped at the limit on their model calls says so, in the words
every other place has, on the page of the full run, of the change and of the conversation."""

from __future__ import annotations

import d_support as d
import pytest
from d_support import ROUTES, Dash, Standin

from poisson_labs import words


def lines(dash: Dash, route: str, ready: str) -> list[str]:
    page = dash.open(route, ready=ready)
    return [d.text_of(one) for one in page.query_selector_all("[data-piece=call-limit]")]


@pytest.mark.parametrize("limit", [1, 20, 1000])
def test_a_full_runs_page_says_it(dash: Dash, standin: Standin, limit: int) -> None:
    for row in d.rows_of(standin, d.BASE)[:2]:
        row["call_limit"] = limit
    assert lines(dash, ROUTES["P5"], "P5") == [words.call_limit(limit)]


def test_the_conversations_own_page_says_it(dash: Dash, standin: Standin) -> None:
    d.row_doc(standin, d.SWAP_RUN, d.row_of(standin)).update(outcome="app_error", call_limit=20)
    assert lines(dash, ROUTES["P8"], "P8") == [words.call_limit(20)]


def test_a_changes_page_says_it(dash: Dash, standin: Standin) -> None:
    name = f"{d.S}-compare-12"
    standin.one["GET", f"/jobs/{name}"] = 200, {
        "schema": "poisson.api.job/1", "name": name, "system": d.S, "status": "done", "kind": "compare",
        "result": {"kind": "comparison", "name": name, "call_limit": words.call_limit(20)}}
    assert lines(dash, ROUTES["P2"], "P2") == [words.call_limit(20)]


def test_a_full_run_a_newer_one_replaced_says_it_on_its_own_page(dash: Dash, standin: Standin) -> None:
    """Its conversations are read only where Prove counts one that ended in an error."""
    held = standin.get(f"/systems/{d.S}/baseline")
    name = f"{d.S}-base-9"
    run = {**held["run"], "name": name, "prove": {"outcomes": {"by_name": {"app_error": 1}}}}
    standin.one["GET", f"/runs/{name}"] = 200, run
    whole = standin.lists[f"/runs/{d.BASE}/rows"]
    standin.lists[f"/runs/{name}/rows"] = {**whole, "items": [{**whole["items"][0], "outcome": "app_error", "call_limit": 20}]}
    assert lines(dash, f"/{d.S}/runs/{name}", "P4") == [words.call_limit(20)]


@pytest.mark.parametrize("which", ["P2", "P5", "P8"])
def test_a_run_within_the_limit_says_nothing_of_it(dash: Dash, which: str) -> None:
    assert lines(dash, ROUTES[which], which) == []
