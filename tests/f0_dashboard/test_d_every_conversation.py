"""A run of more than 200 conversations, on every page that reads its list.

The server gives a list in pages of at most 200. One full run of a first baseline is 214
conversations of one scenario, and a set of six scenarios holds over a thousand, so a page that reads
only the first page of the list leaves conversations out of its counts, and finds no conversation at a
link the lab itself printed.
"""

from __future__ import annotations

from typing import Any

import d_support as d
import pytest
from d_support import BASE, ROUTES, S, SCENARIO, SEED, SWAP, SWAP_RUN, Dash, Standin

MORE = 210          # more than one page of the list
OTHER = "order-status"


def success(standin: Standin) -> str:
    return standin.get(f"/systems/{S}/setup")["parsed"]["outcomes"]["success"]


def crowd(standin: Standin, run: str, scenario: str, outcome: str | None = None) -> list[dict]:
    """`MORE` conversations of one scenario, listed before every one the run had."""
    held = d.rows_of(standin, run)
    template = next(r for r in held if r["scenario"] == scenario)
    added = []
    for n in range(MORE):
        one = d.clone(template)
        one.update(id=f"row_crowd{run}{n}", seed=5000 + n, replicate=5000 + n, outcome=outcome or success(standin))
        added.append(one)
    held[:0] = added
    return added


def crowd_pairs(standin: Standin, scenario: str) -> int:
    """The same for the latest change's pairs, both sides resolved. How many of the scenario there are now."""
    held = standin.lists[f"/comparisons/{SWAP}/rows"]["items"]
    template = next(p for p in held if p["scenario"] == scenario and p["before"] and p["after"])
    added = []
    for n in range(MORE):
        one = d.clone(template)
        one["seed"] = 5000 + n
        for side in ("before", "after"):
            one[side].update(row=f"row_crowd{side}{n}", outcome=success(standin))
        added.append(one)
    held[:0] = added
    return len([p for p in held if p["scenario"] == scenario and p["after"]])


def compared(standin: Standin, scenario: str) -> list[dict]:
    """The latest change's pairs of a scenario with a result on both sides, which are the ones counted."""
    held = standin.lists[f"/comparisons/{SWAP}/rows"]["items"]
    return [p for p in held if p["scenario"] == scenario and all(p[side] and p[side]["outcome"] for side in ("before", "after"))]


def counted(rows: list[dict], good: str) -> str:
    return f"{len([r for r in rows if r['outcome'] == good])} of {len(rows)}"


# ------------------------------------------------------------------ one conversation

def test_a_conversation_past_the_first_200_of_its_run_opens(dash: Dash, standin: Standin) -> None:
    crowd(standin, SWAP_RUN, OTHER)
    page = dash.open(d.conversation_route(seed=SEED), ready="P8")
    assert d.state(page) == "shown", d.main_text(page)[:300]
    assert f"{SCENARIO} seed {SEED}" in d.main_text(page)


def test_its_place_among_the_failing_ones_counts_the_whole_run(dash: Dash, standin: Standin) -> None:
    crowd(standin, SWAP_RUN, OTHER, "wrong_refund")
    rows, good = d.rows_of(standin, SWAP_RUN), success(standin)
    failing = [r for r in rows if r["outcome"] != good]
    mine = next(r for r in failing if r["scenario"] == SCENARIO)
    page = dash.open(d.conversation_route(seed=mine["seed"]), ready="P8")
    assert d.text_of(d.part(page, "place")) == f"{failing.index(mine) + 1} of {len(failing)} that did not resolve"


@pytest.mark.parametrize("by", ["scenario and seed", "id"])
def test_a_conversation_of_a_long_run_is_there_before_the_runs_others_are_read(dash: Dash, standin: Standin, by: str) -> None:
    crowd(standin, SWAP_RUN, OTHER, "wrong_refund")
    mine = next(r for r in d.rows_of(standin, SWAP_RUN) if r["scenario"] == SCENARIO and r["outcome"] != success(standin))
    listed = f"/runs/{SWAP_RUN}/rows"

    def second(seen: Any) -> bool:
        return seen.path == listed and seen.one("scenario") is None and seen.one("cursor") is not None

    route = d.conversation_route(seed=mine["seed"]) if by != "id" else f"/{S}/runs/{SWAP_RUN}/conversations/{mine['id']}"
    page = dash.open(route, ready="P8")
    asked = standin.calls("O38", "O39")
    own = next(n for n, c in enumerate(asked) if c.path.endswith(f"/rows/{mine['id']}"))
    late = [n for n, c in enumerate(asked) if second(c)]
    assert late and own < min(late), [(c.path, c.query) for c in asked]
    failing = [r for r in d.rows_of(standin, SWAP_RUN) if r["outcome"] != success(standin)]
    assert d.text_of(d.part(page, "place")) == f"{failing.index(mine) + 1} of {len(failing)} that did not resolve"


# ------------------------------------------------------------------ the scenarios

def test_every_scenario_has_its_count_on_the_scenarios_page(dash: Dash, standin: Standin) -> None:
    crowd(standin, BASE, OTHER)
    crowd_pairs(standin, OTHER)
    page = dash.open(ROUTES["P6"], ready="P6")
    good, rows = success(standin), d.rows_of(standin, BASE)
    assert len(compared(standin, OTHER)) > MORE
    for scenario in sorted({r["scenario"] for r in rows}):
        cells = page.locator(f'tr[data-row="{scenario}"] td')
        mine = [r for r in rows if r["scenario"] == scenario]
        assert cells.nth(1).locator("[data-cell]").count() == len(mine), scenario
        # Beside a change's count, the baseline's is of the pairs the change was compared by.
        beside = [p["before"] for p in compared(standin, scenario)] or mine
        assert d.text_of(cells.nth(3)).startswith(f"{counted(beside, good)} "), (scenario, d.text_of(cells.nth(3)))


def test_the_latest_change_is_counted_whole_on_the_scenarios_page(dash: Dash, standin: Standin) -> None:
    crowd_pairs(standin, OTHER)
    page = dash.open(ROUTES["P6"], ready="P6")
    good = success(standin)
    assert len(compared(standin, OTHER)) > MORE
    for scenario in (OTHER, SCENARIO):
        said = d.text_of(page.locator(f'tr[data-row="{scenario}"] td').nth(3))
        assert said.split("→")[1].strip() == f"{counted([p['after'] for p in compared(standin, scenario)], good)} {good}", (scenario, said)


def test_a_scenarios_own_page_counts_every_conversation_of_it(dash: Dash, standin: Standin) -> None:
    many = crowd_pairs(standin, SCENARIO)
    page = dash.open(ROUTES["P7"], ready="P7")
    assert f"of {many}" in d.text_of(d.fact(page, "not-resolved"))


# ------------------------------------------------------------------ a run

def test_the_full_runs_page_counts_every_conversation(dash: Dash, standin: Standin) -> None:
    crowd(standin, BASE, OTHER)
    page = dash.open(ROUTES["P5"], ready="P5")
    good, rows = success(standin), d.rows_of(standin, BASE)
    for scenario in sorted({r["scenario"] for r in rows}):
        mine = [r for r in rows if r["scenario"] == scenario]
        assert f"{counted(mine, good)} {good}" in d.text_of(page.locator(f'tr[data-row="{scenario}"]')), scenario


@pytest.mark.parametrize("when", ["as it opens", "as it goes on"])
def test_a_run_going_on_shows_every_conversation_it_has_finished(dash: Dash, standin: Standin, when: str) -> None:
    plan = d.planned(standin, "baseline")
    job = d.job_for(standin, plan, "running")
    held = {k: v for k, v in standin.lists[f"/runs/{BASE}/rows"].items() if k != "items"}
    standin.lists[f"/runs/{plan['name']}/rows"] = {**held, "items": [d.clone(r) for r in d.rows_of(standin, BASE)]}
    late = d.rows_of(standin, plan["name"])
    if when == "as it opens":
        crowd(standin, plan["name"], OTHER)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    if when == "as it goes on":
        crowd(standin, plan["name"], OTHER)
    # The last scenario listed is past the first page.
    last = late[-1]["scenario"]
    of = len([r for r in d.rows_of(standin, plan["name"]) if r["scenario"] == last])
    many = len([r for r in d.rows_of(standin, plan["name"]) if r["scenario"] == OTHER])
    page.wait_for_function(
        "([one, n, two, m]) => { const at = (id) => document.querySelectorAll(`[data-row=\"${id}\"] [data-cell][data-outcome=resolved], [data-row=\"${id}\"] [data-cell][data-outcome=not-resolved]`).length;"
        " return at(one) === n && at(two) === m; }", arg=[last, of, OTHER, many], timeout=6000)
    assert job["status"] == "running"


def long_run(standin: Standin) -> tuple[dict, str, list[str]]:
    """A baseline going on, of two scenarios and 300 tries of each: all of the first scenario's
    are finished, and 250 of the second's."""
    plan = d.planned(standin, "baseline")
    plan.update(scenarios=[SCENARIO, OTHER], covers=[SCENARIO, OTHER], episodes=600)
    job = d.job_for(standin, plan, "running")
    path = f"/runs/{plan['name']}/rows"
    template = d.clone(d.rows_of(standin, BASE)[0])
    held = {k: v for k, v in standin.lists[f"/runs/{BASE}/rows"].items() if k != "items"}
    standin.lists[path] = {**held, "items": [
        {**d.clone(template), "id": f"row_{scenario}{n}", "scenario": scenario, "seed": n, "replicate": n, "outcome": success(standin)}
        for scenario, many in ((SCENARIO, 300), (OTHER, 250)) for n in range(many)]}
    return job, path, [plan["name"]]


def drawn(page: Any, scenario: str) -> int:
    return page.locator(f'[data-row="{scenario}"] [data-cell][data-outcome=resolved]').count()


def test_a_long_run_going_on_is_not_read_whole_at_every_look(dash: Dash, standin: Standin) -> None:
    job, path, (name,) = long_run(standin)
    page = dash.open(d.run_route(name), ready="P4")
    assert (drawn(page, SCENARIO), drawn(page, OTHER)) == (300, 250)
    since = standin.mark()
    items = standin.lists[path]["items"]
    items.append({**d.clone(items[-1]), "id": "row_new", "seed": 250, "replicate": 250})
    page.wait_for_function("([id, n]) => document.querySelectorAll(`[data-row=\"${id}\"] [data-cell][data-outcome=resolved]`).length === n",
                           arg=[OTHER, 251], timeout=8000)
    asked = [c for c in standin.calls("O38", since=since) if c.path.endswith(path)]
    looks = len([c for c in standin.calls("O26", since=since)])
    # The first scenario is finished, and the second is asked for from its two hundredth.
    assert {c.one("scenario") for c in asked} == {OTHER} and all(c.one("cursor") for c in asked), [(c.path, c.query) for c in asked]
    assert len(asked) <= max(looks, 1), (looks, len(asked))
    assert drawn(page, SCENARIO) == 300 and job["status"] == "running"


def test_a_try_that_finishes_late_is_shown_when_it_does(dash: Dash, standin: Standin) -> None:
    """Tries end out of their order: the one missing among the first two hundred is not taken for
    one that will not come."""
    _, path, (name,) = long_run(standin)
    items = standin.lists[path]["items"]
    late = items.pop(300 + 7)
    page = dash.open(d.run_route(name), ready="P4")
    assert drawn(page, OTHER) == 249
    items.insert(300 + 7, late)
    page.wait_for_function("([id, n]) => document.querySelectorAll(`[data-row=\"${id}\"] [data-cell][data-outcome=resolved]`).length === n",
                           arg=[OTHER, 250], timeout=8000)


def test_a_failed_runs_page_shows_the_end_of_a_long_log(dash: Dash, standin: Standin) -> None:
    job = d.job_for(standin, d.planned(standin), "failed", log=[f"planted log line {n}" for n in range(1, 231)])
    page = dash.open(d.run_route(job["name"]), ready="P4")
    assert page.locator("pre.log").inner_text().split("\n") == [f"planted log line {n}" for n in range(211, 231)]


# ------------------------------------------------------------------ the runs

def test_the_runs_page_lists_every_run_and_its_tab_counts_them(dash: Dash, standin: Standin) -> None:
    held = standin.lists[f"/systems/{S}/runs"]["items"]
    template: dict[str, Any] = next(r for r in held if r["role"] == "smoke") if any(r["role"] == "smoke" for r in held) else held[-1]
    for n in range(MORE):
        one = d.clone(template)
        one.update(name=f"{S}-smoke-{900 + n}", id=f"run_crowd{n}", created_at="2026-10-01T00:00:00Z")
        held.append(one)
    page = dash.open(ROUTES["P3"], ready="P3")
    assert page.locator(f'tr[data-row="{S}-smoke-{900 + MORE - 1}"]').count() == 1
    assert int(d.text_of(page.locator('[data-tab="runs"] [data-tab-count]'))) == page.locator("tr[data-row]").count() > MORE


# ------------------------------------------------------------------ the systems

def many_systems(standin: Standin) -> str:
    """`MORE` systems listed before the ones there were. Gives the last one's name."""
    held = standin.lists["/systems"]["items"]
    held[:0] = [{**d.clone(held[0]), "id": f"sys_crowd{n}", "name": f"crowd-{n}", "problem": "folder_missing"} for n in range(MORE)]
    return str(held[-1]["name"])


def test_the_page_of_systems_lists_every_one(dash: Dash, standin: Standin) -> None:
    last = many_systems(standin)
    page = dash.open("/systems", ready="P11")
    assert page.locator("tr[data-row]").count() == len(standin.lists["/systems"]["items"]) > MORE
    assert page.locator(f'tr[data-row="{last}"]').count() == 1
    assert f"of {len(standin.lists['/systems']['items'])}" in d.text_of(d.part(page, "needs-a-look"))


def test_a_system_past_the_first_200_opens_at_its_own_address(dash: Dash, standin: Standin) -> None:
    last = many_systems(standin)
    page = dash.open(f"/{last}", ready=True)
    page.wait_for_function("(name) => location.pathname === `/${name}/changes`", arg=last, timeout=8000)
