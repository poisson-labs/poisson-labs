"""The page of a full run and of a change says when its results only tell an answer from no answer, in
the words every other place has, and a page of any other run says nothing of it."""

from __future__ import annotations

import d_support as d
import pytest
from d_support import ROUTES, Dash, Standin

from poisson_labs import words


def lines(dash: Dash, route: str, ready: str) -> list[str]:
    page = dash.open(route, ready=ready)
    return [d.text_of(one) for one in page.query_selector_all("[data-piece=any-answer]")]


def baseline(standin: Standin) -> dict:
    return standin.get(f"/systems/{d.S}/baseline")


def test_the_full_runs_page_says_it(dash: Dash, standin: Standin) -> None:
    baseline(standin)["run"]["any_answer"] = True
    assert lines(dash, ROUTES["P5"], "P5") == [words.ANY_ANSWER]


def test_the_changes_page_says_it_of_the_run_with_the_change(dash: Dash, standin: Standin) -> None:
    standin.get(f"/comparisons/{d.S}-compare-12")["runs"]["after"]["any_answer"] = True
    assert lines(dash, ROUTES["P2"], "P2") == [words.ANY_ANSWER]


@pytest.mark.parametrize("role", ["baseline", "smoke"])
def test_a_full_run_a_newer_one_replaced_says_it_on_its_own_page(dash: Dash, standin: Standin, role: str) -> None:
    name = f"{d.S}-base-9"
    standin.one["GET", f"/runs/{name}"] = 200, {**baseline(standin)["run"], "name": name, "role": role, "prove": {}, "any_answer": True}
    assert lines(dash, f"/{d.S}/runs/{name}", "P4") == ([words.ANY_ANSWER] if role == "baseline" else [])


@pytest.mark.parametrize("which", ["P2", "P5"])
def test_any_other_run_says_nothing_of_it(dash: Dash, which: str) -> None:
    assert lines(dash, ROUTES[which], which) == []
