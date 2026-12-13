"""A setup names the key-shaped variables its agent needs, and only those reach it.

The job's Prove and the agent's processes are started with no variable shaped like a key or a
token. `[agent] env = ["NAME", ...]` in `poisson.toml` names the ones the agent needs (its own
database's or vendor's token): each is passed through, and the plan says which. A provider's
key is never one of them: naming one makes the setup invalid.

The world is F11's (`tests/f11_runs/f11_world.py`): loopback stand-ins, nothing spent.
"""

from __future__ import annotations

import importlib
import json
from typing import Any

import pytest

import f11_system as system
import pp_support as pp
from test_mp_plans import jobs_of, plans, started, watch_prove

GIVEN = "The agent's processes are given {names} from this machine's environment."
PROVIDERS_KEY = "[agent] env: {name} is a provider's key; it stays with the gateway."
NOT_NAMES = "[agent] env is a list of variable names."


def agent(*names: str) -> str:
    return "\n[agent]\nenv = " + json.dumps(list(names)) + "\n"


def setup_of(text: str) -> Any:
    return importlib.import_module("poisson_labs.server._setup").Setup(text.encode("utf-8"))


def sentences(text: str) -> list[str]:
    return [one["sentence"] for one in setup_of('[system]\nname = "shop"\n' + text).problems() if str(one.get("key")) == "agent.env"]


# ---------------------------------------------------------------- the file

def test_the_names_are_read_in_the_files_order() -> None:
    assert setup_of('[system]\nname = "shop"\n' + agent("SHOP_DB_TOKEN", "VENDOR_API_KEY")).agent_env() == ["SHOP_DB_TOKEN", "VENDOR_API_KEY"]
    assert setup_of('[system]\nname = "shop"\n').agent_env() == []
    assert sentences(agent("SHOP_DB_TOKEN")) == []


@pytest.mark.parametrize("name", ["OPENAI_API_KEY", "ANTHROPIC_API_KEY"])
def test_a_providers_well_known_key_is_refused(name: str) -> None:
    assert sentences(agent("SHOP_DB_TOKEN", name)) == [PROVIDERS_KEY.format(name=name)]
    assert name not in setup_of('[system]\nname = "shop"\n' + agent("SHOP_DB_TOKEN", name)).agent_env()


def test_the_variable_a_provider_row_or_the_model_client_reads_is_refused() -> None:
    hosts = ('\n[model]\nclient = "openai"\nkey_env = "TEAM_MODEL_KEY"\n'
             '\n[[hosts]]\nname = "anthropic"\nurl = "https://api.anthropic.com"\nenv = "TEAM_CLAUDE_KEY"\n')
    for name in ("TEAM_CLAUDE_KEY", "TEAM_MODEL_KEY"):
        assert sentences(hosts + agent(name)) == [PROVIDERS_KEY.format(name=name)], name


@pytest.mark.parametrize("value", ['"SHOP_DB_TOKEN"', "[1, 2]", '["has space"]', '["=x"]', "true"])
def test_anything_but_a_list_of_names_is_a_problem(value: str) -> None:
    assert sentences(f"\n[agent]\nenv = {value}\n") == [NOT_NAMES]
    assert setup_of(f'[system]\nname = "shop"\n\n[agent]\nenv = {value}\n').agent_env() == []


# ---------------------------------------------------------------- the job

def test_a_declared_variable_reaches_prove_and_no_other_key_shaped_one_does(worlds: Any) -> None:
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A), "extra": agent("SHOP_DB_TOKEN")})
    world._setenv("SHOP_DB_TOKEN", "planted-word-declared")
    world._setenv("OTHER_VENDOR_TOKEN", "planted-word-undeclared")
    out = watch_prove(world)
    pp.smoke(world)
    held = started(out)
    assert held, "Prove was not started"
    values = {value for value in world.keys.values() if value}
    # Each fact is worked out first, so a failure here prints no environment. The sweep runs
    # the agent and is given the declared variable; Prove's other starts (its dry run, its
    # diff) run no agent and are given none.
    given = [one["env"].get("SHOP_DB_TOKEN") == "planted-word-declared" for one in held]
    leaked = ["OTHER_VENDOR_TOKEN" in one["env"] for one in held]
    keys = sorted({name for one in held for name, value in one["env"].items() if value in values})
    assert any(given), "the declared variable did not reach the Prove that runs the agent"
    assert not any(leaked), "a key-shaped variable the setup does not declare reached Prove"
    assert keys == [], "a key's value reached Prove"


def test_a_provider_key_named_there_never_reaches_prove(worlds: Any) -> None:
    """Named in `[agent] env`, the model's own key variable makes the setup invalid: no plan is
    ready and nothing starts."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    world.relay(extra=agent(system.KEY_ENV))
    answer = world.api.post(plans(world), {"where": "this_machine", "kind": "smoke", "cap_usd": "5.00"})
    text = json.dumps(answer.json, default=str)
    assert PROVIDERS_KEY.format(name=system.KEY_ENV) in text, text[:2000]
    if answer.status == 201:
        assert answer.json["ready"] is False
    assert [job for job in jobs_of(world) if job != world.measuring] == []


# ---------------------------------------------------------------- the plan

def test_the_plan_says_which_variables_the_agent_is_given(worlds: Any) -> None:
    from poisson_labs import setup_cli

    world = worlds(system_options={"scenarios": pp.scenarios(pp.A), "extra": agent("SHOP_DB_TOKEN", "VENDOR_API_KEY")})
    plan = world.api.post(plans(world), {"where": "this_machine", "kind": "smoke", "cap_usd": "5.00"}).must_be(201).json
    line = GIVEN.format(names="SHOP_DB_TOKEN, VENDOR_API_KEY")
    assert line in plan["says"], plan["says"]
    assert any(line in shown for shown in setup_cli.plan_lines(plan)), setup_cli.plan_lines(plan)


def test_a_plan_of_a_setup_that_declares_none_says_nothing_of_it(worlds: Any) -> None:
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    plan = world.api.post(plans(world), {"where": "this_machine", "kind": "smoke", "cap_usd": "5.00"}).must_be(201).json
    assert not [line for line in plan["says"] if "agent's processes are given" in line], plan["says"]
