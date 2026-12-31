"""A plan a coding agent makes is held to the cap in poisson.toml, the one a person accepted.

A cap a coding agent asks for above the file's is brought down to the file's, and the plan says
so wherever it is shown. One at or under the file's is taken as asked. A cap a person sends is
taken as it is, above the file's or not.
"""

from __future__ import annotations

import importlib
from typing import Any

import pytest

import lab_hosts

FILE_CAP = 2.0
SAID = "The cap asked for, $50.00, is above the $2.00 in poisson.toml, so this plan is held to $2.00."
PLAN = {"kind": "smoke"}
EXPERIMENT = {"kind": "experiment", "arms": {"b": {"kind": "model", "model": "gpt-4.1"}}, "max_mde": "0.10"}


@pytest.fixture
def world(worlds: Any) -> Any:
    return worlds(system_options={"cap": FILE_CAP})


def planned(world: Any, client: str | None = None, **body: Any) -> dict[str, Any]:
    api = world.api if client is None else world.api.with_(client=client)
    return api.post(f"/systems/{world.sys}/plans", body).must_be(201).json


def lines(plan: dict[str, Any]) -> list[str]:
    return [said for said in plan.get("says") or [] if said.startswith("The cap asked for")]


@pytest.mark.parametrize("asks", [PLAN, EXPERIMENT], ids=["smoke", "experiment"])
@pytest.mark.parametrize("asked", ["50.00", "50"])
def test_a_coding_agents_cap_above_the_files_is_brought_down_to_it(world: Any, asks: dict[str, Any], asked: str) -> None:
    plan = planned(world, "mcp", **asks, cap_usd=asked)
    assert float(plan["cap_usd"]) == FILE_CAP and lines(plan) == [SAID], (plan["cap_usd"], plan.get("says"))
    kept = world.api.get(f"/plans/{plan['name']}").must_be(200).json
    assert kept["cap_usd"] == plan["cap_usd"] and lines(kept) == [SAID]


@pytest.mark.parametrize("asked", ["1.50", "2.00", "2.000000"])
def test_a_coding_agents_cap_at_or_under_the_files_is_taken_as_asked(world: Any, asked: str) -> None:
    plan = planned(world, "mcp", **PLAN, cap_usd=asked)
    assert plan["cap_usd"] == asked and lines(plan) == [], plan


@pytest.mark.parametrize("client", ["cli", "chat", "dashboard"])
def test_a_persons_cap_above_the_files_is_taken_as_typed(world: Any, client: str) -> None:
    plan = planned(world, client, **PLAN, cap_usd="50.00")
    assert plan["cap_usd"] == "50.00" and lines(plan) == [], plan


@pytest.mark.parametrize("asks", [PLAN, EXPERIMENT], ids=["smoke", "experiment"])
def test_a_coding_agents_cap_that_is_no_amount_is_still_refused(world: Any, asks: dict[str, Any]) -> None:
    for bad in (50, "a lot", "-1", "1e3"):
        world.api.with_(client="mcp").post(f"/systems/{world.sys}/plans", {**asks, "cap_usd": bad}).must_be_error(400, "bad_request")


def test_the_plans_line_is_shown_where_a_person_approves_and_in_the_tools_answer(world: Any) -> None:
    held, free = planned(world, "mcp", **PLAN, cap_usd="50.00"), planned(world, "mcp", **PLAN, cap_usd="1.00")
    screen = importlib.import_module("poisson_labs.setup_cli").plan_lines
    assert f"           cap       {SAID}" in screen(held)
    assert not [line for line in screen(free) if "asked for" in line]
    tool = importlib.import_module("poisson_labs.mcp_plan")
    answered = [str(line["sentence"]) for line in tool._plan_result(held, "text")._head["answer"]["lines"]]
    assert answered.count(SAID) == 1 and answered[-1] == tool.APPROVAL, answered
    assert SAID not in str(tool._plan_result(free, "text")._head["answer"])


# ---------------------------------------------------------------- the plan made again

def set_cap(world: Any, cap: str) -> None:
    file = world.folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    line = next(one for one in text.splitlines() if one.startswith("usd = "))
    file.write_text(text.replace(line, f"usd = {cap}"), encoding="utf-8")
    world._accept(world.folder.parent, file)
    lab_hosts.accept(world.home, world.folder)


def again(world: Any, plan: dict[str, Any], **body: Any) -> dict[str, Any]:
    return world.api.with_(client="cli").post(f"/plans/{plan['name']}/revise", body).must_be(201).json


def test_a_plan_made_again_keeps_no_cap_of_a_coding_agents_above_the_file_as_it_stands(world: Any) -> None:
    """A coding agent asked for $1.50 under a file that says $2.00. The person then sets the
    file's cap to $1.00: the plan made again is held to that, and so is one made again twice."""
    first = planned(world, "mcp", **PLAN, cap_usd="1.50")
    second = again(world, first)
    assert second["cap_usd"] == "1.50", second
    set_cap(world, "1.00")
    third = again(world, second)
    assert float(third["cap_usd"]) == 1.0, "a coding agent's cap outlived the file's"


def test_a_plan_made_again_takes_the_cap_a_person_types_for_it(world: Any) -> None:
    held = planned(world, "mcp", **PLAN, cap_usd="50.00")
    typed = again(world, held, cap_usd="7.00")
    assert typed["cap_usd"] == "7.00" and lines(typed) == []
    set_cap(world, "1.00")
    assert again(world, typed)["cap_usd"] == "7.00", "the cap a person typed was dropped"


def test_a_plan_brought_down_follows_the_file_when_it_is_made_again(world: Any) -> None:
    held = planned(world, "mcp", **PLAN, cap_usd="50.00")
    set_cap(world, "3.00")
    made = again(world, held)
    assert float(made["cap_usd"]) == 3.0 and lines(made) == [], made


def test_a_file_with_no_cap_has_none_to_hold_a_plan_to(worlds: Any) -> None:
    world = worlds(system_options={"drop": ["cap"]})
    plan = planned(world, "mcp", **PLAN, cap_usd="50.00")
    assert plan["cap_usd"] == "50.00" and lines(plan) == [], plan
