"""A smoke is called by how many conversations it has.

It can be one conversation, the first a person runs, or one of every scenario. Its kind says which,
on Runs and on the run's own page; where the number is not known, it is a smoke.
"""

from __future__ import annotations

from typing import Any

import pytest

import d_support as d
from d_support import Dash, S, Standin
from test_d_experiment_result import planned, row


def smoke_of(standin: Standin, conversations: int | None) -> str:
    """The stand-in's smoke, with this many conversations wherever a document holds the number."""
    held = next(r for r in standin.lists[f"/systems/{S}/runs"]["items"] if r["role"] == "smoke")

    def sized(value: Any) -> None:
        if isinstance(value, dict):
            if value.get("name") == held["name"] and "episodes" in value:
                value["episodes"] = conversations
            for one in value.values():
                sized(one)
        elif isinstance(value, list):
            for one in value:
                sized(one)

    standin.alter("GET", rf"/systems/{S}/runs", lambda body, seen: sized(body))
    standin.alter("GET", rf"/runs/{held['name']}", lambda body, seen: sized(body))
    return str(held["name"])


@pytest.mark.parametrize("conversations, said", [(1, "one conversation"), (2, "a smoke of 2 conversations"), (3, "a smoke of 3 conversations"), (None, "a smoke")])
def test_runs_names_a_smoke_by_its_size(dash: Dash, standin: Standin, conversations: int | None, said: str) -> None:
    name = smoke_of(standin, conversations)
    page = dash.open(f"/{S}/runs", ready="P3")
    _, _, kind, *_ = row(page, name)
    assert kind == said


@pytest.mark.parametrize("conversations, said", [(1, "one conversation"), (3, "a smoke of 3 conversations")])
def test_the_runs_own_page_names_it_the_same(dash: Dash, standin: Standin, conversations: int, said: str) -> None:
    name = smoke_of(standin, conversations)
    page = dash.open(d.run_route(name))
    kind = page.locator("dt", has_text="Kind").locator("xpath=following-sibling::dd[1]")
    assert d.words(kind.first.inner_text()) == said


def test_a_smoke_that_is_running_has_the_size_of_its_plan(dash: Dash, standin: Standin) -> None:
    plan = planned(standin, "smoke", f"{S}-smoke-91", episodes=3)
    d.job_for(standin, plan, "running", done=1)
    page = dash.open(f"/{S}/runs", ready="P3")
    _, _, kind, *_ = row(page, plan["name"])
    assert kind == "a smoke of 3 conversations"
