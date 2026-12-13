"""A run of two sides, by its runs' names, while it goes, held on the stand-in API.

A fix check runs its old side and then its new side; an experiment its side `a` and then its side
`b`. The server holds each side's run under the job's name and the side (`<job>-old`,
`<job>-new`, `<job>-a`, `<job>-b`), and serves the conversations a side has finished so far under
that name while it runs. The running page names each side's run and draws a cell for each of its
conversations finished so far, read again each time it asks for the job.
"""

from __future__ import annotations

import pytest

import d_support as d
from d_support import Dash, Standin

SIDES = {"fix": ("old", "new"), "experiment": ("a", "b")}


def two_sided(standin: Standin, kind: str) -> dict:
    """A plan of two sides, filed as the stand-in files a plan, with its kind's own name."""
    plan = d.planned(standin, kind="compare")
    standin.lists[f"/systems/{d.S}/plans"]["items"].remove(plan)
    del standin.one[("GET", "/plans/" + plan["name"])]
    name = standin._name(kind)
    plan.update(name=name, kind=kind, arm=None, does=None, from_node=None,
                approve_with={"command": f"poisson approve {name}", "url": "{origin}" + f"/{d.S}/runs/{name}"})
    return standin.put_plan(plan)


def finished(standin: Standin, run: str, n: int) -> None:
    """The first `n` rows of the fixture's baseline, served as the conversations `run` has finished."""
    rows = d.clone(standin.lists[f"/runs/{d.BASE}/rows"])
    rows["items"] = rows["items"][:n]
    standin.lists[f"/runs/{run}/rows"] = rows


def cells(page, run: str) -> int:
    return page.locator(f'[data-piece="filling"] [data-run="{run}"] [data-cell]').count()


@pytest.mark.parametrize("kind", ["fix", "experiment"])
def test_a_two_sided_runs_page_fills_each_sides_cells_as_its_conversations_finish(dash: Dash, standin: Standin, kind: str) -> None:
    plan = two_sided(standin, kind)
    first, second = (f"{plan['name']}-{side}" for side in SIDES[kind])
    job = d.job_for(standin, plan, "running", done=0)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    assert d.state(page) == "running"
    assert page.locator('[data-piece="filling"] [data-cell]').count() == 0
    page.clock.pause_at(standin.now.replace(second=30))
    finished(standin, first, 3)
    job["progress"].update(episodes_done=3)
    dash.tick(3)
    assert d.state(page) == "running"
    assert (cells(page, first), cells(page, second)) == (3, 0), "the first side's finished conversations are not drawn"
    finished(standin, first, 5)
    finished(standin, second, 2)
    job["progress"].update(episodes_done=7)
    dash.tick(3)
    assert (cells(page, first), cells(page, second)) == (5, 2), "the second side's finished conversations are not drawn"


@pytest.mark.parametrize("kind", ["fix", "experiment"])
def test_a_two_sided_runs_page_names_each_sides_run(dash: Dash, standin: Standin, kind: str) -> None:
    plan = two_sided(standin, kind)
    d.job_for(standin, plan, "running", done=0)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    filling = d.text_of(page.locator('[data-piece="filling"]').locator("xpath=ancestor::table"))
    for side in SIDES[kind]:
        assert f"{plan['name']}-{side}" in filling, f"the running page does not name {plan['name']}-{side}"
    assert "-run-" not in filling


def test_a_one_run_plans_page_still_fills_its_one_run(dash: Dash, standin: Standin) -> None:
    """A baseline, a smoke and a comparison keep their one run: the page reads it as before."""
    plan = d.planned(standin, kind="baseline")
    job = d.job_for(standin, plan, "running", done=0)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    page.clock.pause_at(standin.now.replace(second=30))
    finished(standin, plan["name"], 4)
    job["progress"].update(episodes_done=4)
    dash.tick(3)
    assert cells(page, plan["name"]) == 4
