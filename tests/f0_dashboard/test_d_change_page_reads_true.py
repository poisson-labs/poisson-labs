"""Four things the change page and the Runs page said that were not so.

1. "Where it lands" drew the edit reaching a scenario the page says, twice, was not run because
   the edit cannot reach it. It draws the scenarios the change ran.
2. "Where it lands" put "N ended here" under a part, counting only the conversations that did
   not resolve and whose last step happened to be that part: 1 beside a tool when 31 had failed.
   A reader cannot tell what that counts, so the strip shows no count.
3. On the keyless demo, "Started by" said "y in the terminal" of the two runs `poisson demo`
   starts without a question, and the Runs page said nothing runs until a person presses Start
   or types y.
4. "Every conversation" listed the scenarios by name. It lists the worst first.
The first, second and fourth are held on the stand-in API in each engine; the third also
on the lab's own server after `poisson demo` has run on the story fixture demo.
"""

from __future__ import annotations

from typing import Any

import pytest

import d_support as d
import test_d_demo_story as told
from d_support import ROUTES, SWAP, SWAP_RUN, Dash, Standin
from test_d_demo_story import Ran, change_page

story = told.story

ROWS = f"/comparisons/{SWAP}/rows"
DEMO = {"version": "0.1.0", "change_applied_at": "2026-11-15T10:59:00Z", "edited": None, "apply": None,
        "model": "gpt-4.1", "recorded_at": "2026-11-01T09:00:00Z"}


def scenarios_of(standin: Standin) -> list[str]:
    return sorted({item["scenario"] for item in standin.lists[ROWS]["items"]})


#: The outcome the fixture's setup declares as its success.
SUCCESS = "resolved"


def leave_out(standin: Standin, scenario: str) -> None:
    """The change did not run `scenario`: the comparison says so, and its pairs have no after."""
    standin.alter("GET", f"/comparisons/{SWAP}", lambda body, seen: body["tested"].update(not_run=[scenario]))

    def rows(body: dict, seen: Any) -> None:
        for item in body["items"]:
            if item["scenario"] == scenario:
                item["after"] = None

    standin.alter("GET", ROWS, rows)


def landed(page: Any) -> Any:
    return d.part(page, "where-it-lands")


# ================================================================ 1: where it lands, and what ran

def test_where_it_lands_draws_no_scenario_the_change_did_not_run(dash: Dash, standin: Standin) -> None:
    names = scenarios_of(standin)
    out = names[0]
    leave_out(standin, out)
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert out in d.text_of(d.part(page, "what-ran")), "the page does not say the scenario was not run"
    drawn = landed(page).locator('[data-path-column="scenario"] [data-path-part]').evaluate_all("ps => ps.map(p => p.dataset.pathPart)")
    assert f"scenario:{out}" not in drawn, f"the strip draws the edit reaching {out}, which was not run"
    assert sorted(drawn) == [f"scenario:{name}" for name in names[1:]], drawn


# ================================================================ 2: no count nobody can read

def test_where_it_lands_puts_no_ended_here_count_beside_a_part(dash: Dash, standin: Standin) -> None:
    """One conversation that did not resolve ended at a part of the map. The strip draws the
    part and says nothing of how many ended there."""
    def rows(body: dict, seen: Any) -> None:
        first = next(item for item in body["items"] if item["after"])
        first["after"].update(outcome="wrong_refund", ended_at=d.PART_NAME)

    standin.alter("GET", ROWS, rows)
    page = dash.open(d.change_route(SWAP), ready="P2")
    strip = landed(page)
    assert strip.locator("[data-path-part]").count() > 0
    assert "ended here" not in d.text_of(strip) and strip.locator('[data-ended="true"]').count() == 0, d.text_of(strip)


# ================================================================ 3: who started the demo's runs

def as_demo(standin: Standin) -> None:
    standin.alter("GET", f"/systems/{d.S}", lambda body, seen: body.update(demo=dict(DEMO)))


def set_start(standin: Standin, client: str, made_by: str, **plan: Any) -> None:
    for name in (SWAP, SWAP_RUN):
        d.everywhere(standin, name, lambda record: record.update(started=d.started(client)) if "started" in record else None)
    d.everywhere(standin, SWAP, lambda record: record.update(made_by=made_by, **plan) if "made_by" in record else None)


def started_by(page: Any) -> str:
    return d.text_of(d.part(page, "value", d.fact(page, "started-by")))


FREE = {"keys": [], "estimate_usd": "0", "kind": "compare"}


def test_on_a_demo_the_commands_own_free_run_reads_started_by_poisson_demo(dash: Dash, standin: Standin) -> None:
    """A demo system's run that the command planned and started, with no key and at $0, was
    started without a question: it reads "You · poisson demo", on the change page and on Runs."""
    as_demo(standin)
    set_start(standin, "cli", "cli", **FREE)
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert started_by(page) == "You · poisson demo"
    page = dash.open(ROUTES["P3"], ready="P3")
    row = d.text_of(page.locator(f'[data-row="{SWAP_RUN}"]'))
    assert "You · poisson demo" in row and "y in the terminal" not in row, row


@pytest.mark.parametrize("client,made_by,plan", [
    ("chat", "chat", FREE), ("cli", "cli", {**FREE, "estimate_usd": "0.40"}),
    ("cli", "cli", {**FREE, "keys": [{"name": "OPENAI_API_KEY", "found": True}]}), ("cli", "chat", FREE)],
    ids=["started in the chat", "a run that costs", "a run that needs a key", "planned in the chat"])
def test_on_a_demo_a_run_a_person_said_yes_to_still_reads_y_in_the_terminal(dash: Dash, standin: Standin, client: str, made_by: str, plan: dict) -> None:
    as_demo(standin)
    set_start(standin, client, made_by, **plan)
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert started_by(page) == "You · y in the terminal"


def test_a_system_that_is_no_demo_reads_y_in_the_terminal_for_the_same_run(dash: Dash, standin: Standin) -> None:
    set_start(standin, "cli", "cli", **FREE)
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert started_by(page) == "You · y in the terminal"
    lead = d.text_of(dash.open(ROUTES["P3"], ready="P3").locator("[data-lead]"))
    assert "Nothing runs until a person presses Start or types y." in lead


def test_after_poisson_demo_no_page_says_a_y_was_typed(story: Ran, browser: Any) -> None:
    """On the lab's own server after `poisson demo`: the change page, the Runs page and each
    run's page say who started the two runs without saying a `y` was typed, and the Runs page
    does not say nothing runs until a person presses Start or types y."""
    system, number = story.ok().shown.address()[2:]
    comparison = story.comparison()
    page = change_page(story, browser)
    assert started_by(page) == "You · poisson demo"
    runs = story.open(browser, f"/{system}/runs", "P3")
    said = d.main_text(runs)
    assert "y in the terminal" not in said and said.count("You · poisson demo") == 2, said
    lead = d.text_of(runs.locator("[data-lead]"))
    assert "Nothing runs until" not in lead and "poisson demo" in lead and "without asking" in lead, lead
    for side in ("before", "after"):
        name = comparison["runs"][side]["name"]
        one = story.open(browser, f"/{system}/runs/{name}", "P5" if side == "before" else "P2")
        assert "y in the terminal" not in d.main_text(one), (name, d.main_text(one)[-600:])
    changes = story.open(browser, f"/{system}/changes", "P1")
    assert "y in the terminal" not in d.main_text(changes), d.main_text(changes)


# ================================================================ 4: the worst first

def test_every_conversation_lists_the_worst_first_and_what_was_not_run_last(dash: Dash, standin: Standin) -> None:
    """The scenario Prove called worse comes first, then the scenarios by how far their counts
    moved, then those that did not move, by name; a scenario that was not run comes last."""
    names = scenarios_of(standin)
    assert len(names) >= 4, names
    success = SUCCESS
    worse, moved, same, out = names[-1], names[-2], names[0], names[1]
    leave_out(standin, out)

    def rows(body: dict, seen: Any) -> None:
        for item in body["items"]:
            if item["scenario"] in (worse, moved, same) and item["before"] and item["after"]:
                item["before"]["outcome"] = success
                item["after"]["outcome"] = success if item["scenario"] == same else "wrong_refund"
        for name in (worse, moved):                       # `moved` loses one fewer than `worse`
            mine = [item for item in body["items"] if item["scenario"] == name and item["after"]]
            if name == moved and mine:
                mine[0]["after"]["outcome"] = success

    standin.alter("GET", ROWS, rows)

    def prove(body: dict, seen: Any) -> None:
        for held in (body.get("prove") or {}).get("by_event", {}).values():
            for cell in held.get("cells") or []:
                cell["verdict"] = "worse" if cell["config"]["scenario"] == worse else "unchanged"

    standin.alter("GET", f"/comparisons/{SWAP}", prove)
    page = dash.open(d.change_route(SWAP), ready="P2")
    listed = d.part(page, "every-conversation").locator("tr[data-row]").evaluate_all("rs => rs.map(r => r.dataset.row)")
    rest = sorted(name for name in names if name not in (worse, moved, same, out))
    assert listed[0] == worse and listed[1] == moved and listed[-1] == out, listed
    assert listed.index(same) > listed.index(moved) and set(listed) == set(names), listed
    assert [name for name in listed if name in rest] == rest, listed
