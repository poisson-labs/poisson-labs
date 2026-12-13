"""The plan's key report for an agent built on the OpenAI Agents SDK.

A plan says which keys its run needs and whether each was found, so a missing key stops the
plan and not the first paid call. The agent's key is the one of the `[[hosts]]` row its model
client talks to. For a client of `openai_agents` that row is `openai`: the framework's provider
names it, not the client's own name. Here the fork's setup is given that client and a simulated
customer on another provider, so the only thing that can put the agent's key in the report is
the agent.
"""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.server

AGENT_KEY = "OPENAI_API_KEY"
CUSTOMER_KEY = "ANTHROPIC_API_KEY"
CUSTOMER_WORD = "dr-made-up-word-for-the-customers-provider"
CUSTOMER_HOST = '''
[[hosts]]
name = "anthropic"
url = "https://api.anthropic.com"
location = "header"
field = "x-api-key"
format = "{key}"
env = "ANTHROPIC_API_KEY"
'''


def on_the_agents_sdk(text: str) -> str:
    """The fork's setup with an Agents SDK model client and the customer on Anthropic."""
    for old, new in (('client = "openai"', 'client = "openai_agents"'),
                     ('simuser_model = "gpt-4.1-mini"', 'simuser_model = "claude-sonnet-5-5"')):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text + CUSTOMER_HOST


def planned(world: Any, kind: str) -> dict:
    if kind == "baseline":
        return world.planned("baseline")
    return world.planned_pilot() if kind == "pilot" else world.planned_recording()


KINDS = ["recording", "pilot", "baseline"]


@pytest.mark.parametrize("kind", KINDS)
def test_dr_the_key_report_names_the_agents_key_by_its_frameworks_provider(worlds: Any, kind: str) -> None:
    """With both keys there, the plan's report names the agent's key and the customer's, each
    found, and the plan is ready."""
    world = worlds(setup_edit=on_the_agents_sdk)
    world._setenv(CUSTOMER_KEY, CUSTOMER_WORD)
    plan = planned(world, kind)
    names = {key["name"]: key for key in plan["keys"]}
    assert AGENT_KEY in names, f"the plan never checks the agent's key: {sorted(names)}"
    assert set(names) == {AGENT_KEY, CUSTOMER_KEY}, sorted(names)
    assert all(key["found"] for key in plan["keys"]), plan["keys"]
    assert plan["ready"] is True, plan["not_ready"]


@pytest.mark.parametrize("kind", KINDS)
def test_dr_a_plan_missing_the_agents_key_is_not_ready_and_names_the_variable(worlds: Any, kind: str) -> None:
    """With the agent's key gone from the server's environment the plan is not ready, `key_missing`,
    naming the variable; it cannot be started; and no key's value is anywhere in the plan."""
    import kd_world

    world = worlds(setup_edit=on_the_agents_sdk)
    world._setenv(CUSTOMER_KEY, CUSTOMER_WORD)
    world._setenv(AGENT_KEY, None)
    plan = planned(world, kind)
    assert [key["name"] for key in plan["keys"] if not key["found"]] == [AGENT_KEY], plan["keys"]
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "key_missing", plan["not_ready"]
    assert AGENT_KEY in plan["not_ready"]["sentence"], plan["not_ready"]["sentence"]
    assert plan["not_ready"]["names"] == [AGENT_KEY]
    assert world.start(plan["name"]).status >= 400
    assert world.jobs() == []
    written = repr(plan) + (world.home / "plans" / f"{plan['name']}.json").read_text(encoding="utf-8")
    for value in (CUSTOMER_WORD, kd_world.PLAIN_KEY):
        assert value not in written, "a key's value is in the plan"
