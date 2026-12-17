"""F11.37 for every live plan: a system whose model client the setup reads as not recordable is
not ready, whether its plan records, replays or neither.

A run points a system at the lab's gateway by setting the client's own base-address variable.
A client that takes its address from anything else would call wherever that says: on this
machine (a local model, a proxy that holds a key of its own) its calls would pass no gateway,
so nothing would be held against the cap, priced or recorded. Such a plan is held back as
`cannot_record`, with `why` and a sentence that names the line and the one thing to change. A
`local` arm's own address is the gateway's to reach and keeps working, and a replay of a
recording of a system read as recordable stays ready.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
from f11_hosts import LocalServer

pytestmark = pytest.mark.server

ONE = ["order-status"]
LOCAL = "http://127.0.0.1:8000/v1"
UNSET = f'os.getenv("LLM_BASE_URL", "{LOCAL}")'
FIX_LINE = "Let this client read its address from the environment."

#: A second model call of the shop's agent, in a module of its own, on each client row the setup
#: reads; `{address}` is the client's address argument, written as code.
SECOND = {
    "openai": ('''"""A second model call of the shop's agent. Made up."""

import os

from openai import OpenAI

client = OpenAI(base_url={address})


def summarize(text):
    """One line about a conversation."""
    reply = client.chat.completions.create(model="gpt-4.1-mini", messages=[{{"role": "user", "content": text}}])
    return reply.choices[0].message.content
''', "OPENAI_BASE_URL", "client = OpenAI("),
    "anthropic": ('''"""A second model call of the shop's agent. Made up."""

import os

from anthropic import Anthropic

client = Anthropic(base_url={address})


def summarize(text):
    """One line about a conversation."""
    reply = client.messages.create(model="claude-sonnet-4-5", max_tokens=64, messages=[{{"role": "user", "content": text}}])
    return reply.content[0].text
''', "ANTHROPIC_BASE_URL", "client = Anthropic("),
    "agents": ('''"""A second model call of the shop's agent, on the Agents SDK. Made up."""

import os

from agents import Agent, OpenAIChatCompletionsModel, Runner
from openai import AsyncOpenAI

client = AsyncOpenAI(base_url={address})
helper = Agent(name="helper", instructions="One line.", model=OpenAIChatCompletionsModel(model="gpt-4.1-mini", openai_client=client))


def summarize(text):
    """One line about a conversation."""
    return Runner.run_sync(helper, text).final_output
''', "OPENAI_BASE_URL", "client = AsyncOpenAI("),
}


def add_second(world: Any, row: str, address: str) -> str:
    """Lay the second model call into the world's system and commit it; give back its client's
    line as `<path>:<line>`."""
    template, _, needle = SECOND[row]
    text = template.format(address=address)
    (world.folder / "agent" / "summary.py").write_text(text, encoding="utf-8")
    world.commit("a second model call")
    number = next(n for n, line in enumerate(text.splitlines(), start=1) if needle in line)
    return f"agent/summary.py:{number}"


def held(plan: dict, why: str, cite: str) -> None:
    not_ready = plan["not_ready"]
    assert plan["ready"] is False and not_ready["reason"] == "cannot_record", not_ready
    assert not_ready.get("why") == why, not_ready
    assert not_ready.get("cite") == cite, not_ready
    assert cite in not_ready["sentence"], not_ready


@pytest.mark.parametrize("row", sorted(SECOND))
def test_f11_37_a_live_plan_on_a_client_with_an_unset_address_is_not_ready(world: Any, row: str) -> None:
    """F11.37: for each client row, a plain live plan (not recorded) on a system with a client
    that reads its address from a variable the run does not set is `cannot_record`, `why:
    unset_address`, naming the line and the row's own variable; the recorder says the same."""
    cite = add_second(world, row, UNSET)
    plan = world.planned(kind="baseline", scenarios=ONE)
    held(plan, "unset_address", cite)
    variable = SECOND[row][1]
    sentence = plan["not_ready"]["sentence"]
    assert variable in sentence and "does not set" in sentence and "no address" in sentence, sentence
    assert s.recorder().can_record(world.folder) == (False, "cannot_record")


@pytest.mark.parametrize("row", sorted(SECOND))
def test_f11_37_a_client_on_its_own_variable_with_a_fallback_stays_ready(world: Any, row: str) -> None:
    """F11.37: a client that reads its row's own variable, with a fallback the run never uses,
    holds nothing back."""
    add_second(world, row, f'os.getenv("{SECOND[row][1]}", "{LOCAL}")')
    plan = world.planned(kind="baseline", scenarios=ONE)
    assert plan["ready"] is True, plan["not_ready"]
    assert s.recorder().can_record(world.folder) == (True, None)


@pytest.mark.parametrize("body", [
    {"kind": "baseline", "scenarios": ONE},
    {"kind": "baseline", "scenarios": ONE, "record": True},
    {"kind": "compare", "scenarios": ONE},
    {"kind": "compare", "scenarios": ONE, "record": True},
    {"kind": "compare", "scenarios": ONE, "arm": {"kind": "model", "model": "gpt-4.1-mini"}},
], ids=["baseline", "baseline-recorded", "compare", "compare-recorded", "compare-model-arm"])
def test_f11_37_every_live_plan_is_held_back(world: Any, body: dict) -> None:
    """F11.37: every live plan, recorded or not, is held back on such a system, not only one
    that records."""
    world.baseline(scenarios=ONE)
    cite = add_second(world, "openai", UNSET)
    held(world.planned(**body), "unset_address", cite)


def test_f11_37_a_live_plan_on_a_client_with_a_fixed_address_is_not_ready(worlds: Any) -> None:
    """F11.37: a client on an address written in its code holds back a plain live plan too,
    `why: fixed_address`, with today's sentence and its one-line fix."""
    world = worlds(system_options={"app": {"fixed_address": LOCAL}})
    plan = world.planned(kind="baseline", scenarios=ONE)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "cannot_record", plan["not_ready"]
    assert plan["not_ready"].get("why") == "fixed_address", plan["not_ready"]
    assert re.fullmatch(r"agent/app\.py:\d+", plan["not_ready"]["cite"] or ""), plan["not_ready"]
    assert fmt.holds(plan["not_ready"], FIX_LINE)


def test_f11_37_a_client_built_where_the_setup_cannot_follow_is_looked_at_too(worlds: Any) -> None:
    """F11.37: a client built inside a function, which the setup read does not follow, is held by
    the recorder's own look at the folder: an address that is not a bare read of its variable
    holds back a live plan, `unset_address`."""
    world = worlds(system_options={"app": {"address": UNSET}})
    plan = world.planned(kind="baseline", scenarios=ONE)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "cannot_record", plan["not_ready"]
    assert plan["not_ready"].get("why") == "unset_address", plan["not_ready"]
    assert re.fullmatch(r"agent/app\.py:\d+", plan["not_ready"]["cite"] or ""), plan["not_ready"]
    assert "OPENAI_BASE_URL" in plan["not_ready"]["sentence"], plan["not_ready"]


def test_f11_37_a_local_arm_keeps_its_own_address(worlds: Any) -> None:
    """F11.37 with F11.10: a `local` arm on a system whose clients read their own variable is
    ready and runs on the local model server through the gateway; with a client on an unset
    address added, the same plan is held back."""
    local = LocalServer("llama3.2:latest")
    try:
        world = worlds(environ={"OLLAMA_HOST": f"127.0.0.1:{local.port}"})
        world.baseline(scenarios=ONE)
        since = world.provider.count()
        plan, job = world.compare(arm={"kind": "local", "model": "llama3.2:latest"}, scenarios=ONE)
        assert plan["ready"] is True and job["status"] == "done", world.log(job["name"])
        assert [g for g in local.got if g.method == "POST"], "the local arm's calls did not reach the local server"
        assert world.provider.count() == since, "the agent's calls went to the provider"
        cite = add_second(world, "openai", UNSET)
        held(world.planned(kind="compare", arm={"kind": "local", "model": "llama3.2:latest"}, scenarios=ONE), "unset_address", cite)
    finally:
        local.close()


def test_f11_37_a_replay_of_a_recordable_system_stays_ready(world: Any) -> None:
    """F11.37 with F11.16: a replay of a recording, on a system read as recordable, is ready
    and spends nothing; once a client on an unset address is added, a replay is held back as
    a recording plan is, since the replayed agent's client would call that address."""
    world.baseline(scenarios=ONE)
    _, recorded = world.compare(scenarios=ONE, record=True)
    assert recorded["status"] == "done", world.log(recorded["name"])
    plan = world.planned(kind="compare", arm={"kind": "replay"}, recording=recorded["name"], scenarios=ONE)
    assert plan["ready"] is True and plan["keys"] == [], plan["not_ready"]
    cite = add_second(world, "openai", UNSET)
    held(world.planned(kind="compare", arm={"kind": "replay"}, recording=recorded["name"], scenarios=ONE), "unset_address", cite)
