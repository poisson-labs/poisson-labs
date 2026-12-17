"""F9.41 for an Agents SDK agent whose `model=` is a model object and not a model's name.

The lab points a system at its gateway by setting the provider's base-address variable. An
agent given a model object that makes its own calls (LiteLLM's `LitellmModel`, or any object the
reader does not know) never reads that variable: its calls would not be recorded, counted or
held by the cap. Such a system reads `recordable: false`, citing the line that gives the model.
A model object built on an OpenAI client the reader knows (`OpenAIChatCompletionsModel` or
`OpenAIResponsesModel` on that client) calls through the client, and reads as the client does.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s

HEAD = '''"""The shop's agent, on the OpenAI Agents SDK. Made up."""

{imports}


@function_tool
def lookup_order(order_id: str) -> dict:
    return {{"id": order_id}}

{bound}
'''

TAIL = '''

def answer(message):
    """Answer one customer message."""
    result = Runner.run_sync(shop, message)
    if result.final_output:
        return {"status": "resolved", "text": result.final_output}
    return {"status": "escalated"}
'''

LITELLM = "from agents.extensions.models.litellm_model import LitellmModel"
SDK = "from agents import Agent, Runner, function_tool"
CLAUDE = 'LitellmModel(model="anthropic/claude-sonnet-4-5")'

#: Each case: the imports, the lines bound before the agent, the agent's lines, and what the read
#: must say: `recordable`'s value, `which`, and the planted lines it must cite (by marker).
CASES = {
    "litellm-inline": dict(
        imports=f"{SDK}\n{LITELLM}", bound="",
        agent=f'shop = Agent(name="shop", instructions="Help.", model={CLAUDE}, tools=[lookup_order])  # MODEL',
        value=False, which="system", cites=("MODEL",)),
    "litellm-bound": dict(
        imports=f"{SDK}\n{LITELLM}", bound=f"claude = {CLAUDE}  # BOUND",
        agent='shop = Agent(name="shop", instructions="Help.", model=claude, tools=[lookup_order])  # MODEL',
        value=False, which="system", cites=("MODEL", "BOUND")),
    "litellm-handoff": dict(
        imports=f"{SDK}\n{LITELLM}", bound="",
        agent=(f'refunds = Agent(name="refunds", instructions="Refunds.", model={CLAUDE})  # MODEL\n'
               'shop = Agent(name="shop", instructions="Help.", model="gpt-4.1", tools=[lookup_order], handoffs=[refunds])'),
        value=False, which="system", cites=("MODEL",)),
    "unknown-object": dict(
        imports=f"{SDK}\nfrom shop_models import HouseModel", bound="",
        agent='shop = Agent(name="shop", instructions="Help.", model=HouseModel("house-1"), tools=[lookup_order])  # MODEL',
        value=False, which="system", cites=("MODEL",)),
    "chat-model-on-known-client": dict(
        imports="from openai import AsyncOpenAI\nfrom agents import Agent, OpenAIChatCompletionsModel, Runner, function_tool",
        bound="client = AsyncOpenAI()",
        agent=('shop = Agent(name="shop", instructions="Help.", tools=[lookup_order],\n'
               '             model=OpenAIChatCompletionsModel(model="gpt-4.1", openai_client=client))'),
        value=True, which=None, cites=()),
    "responses-model-on-known-client": dict(
        imports=("from openai import AsyncOpenAI\nfrom agents import Agent, Runner, function_tool\n"
                 "from agents.models.openai_responses import OpenAIResponsesModel"),
        bound='client = AsyncOpenAI()\nmodel = OpenAIResponsesModel("gpt-4.1", client)',
        agent='shop = Agent(name="shop", instructions="Help.", model=model, tools=[lookup_order])',
        value=True, which=None, cites=()),
    "chat-model-on-fixed-client": dict(
        imports="from openai import AsyncOpenAI\nfrom agents import Agent, OpenAIChatCompletionsModel, Runner, function_tool",
        bound=f'client = AsyncOpenAI(base_url="{repos.FIXED_ADDRESS}")  # CLIENT',
        agent='shop = Agent(name="shop", instructions="Help.", model=OpenAIChatCompletionsModel("gpt-4.1", client), tools=[lookup_order])',
        value=False, which="system", cites=("CLIENT",)),
    "chat-model-on-unknown-client": dict(
        imports=("from openai import AsyncOpenAI\nfrom agents import Agent, OpenAIChatCompletionsModel, Runner, function_tool\n"
                 "from shop_clients import gateway_client"),
        bound="",
        agent=('shop = Agent(name="shop", instructions="Help.", tools=[lookup_order],\n'
               '             model=OpenAIChatCompletionsModel(model="gpt-4.1", openai_client=gateway_client()))  # MODEL'),
        value=False, which="system", cites=("MODEL",)),
}


def app_text(case: dict) -> str:
    return HEAD.format(imports=case["imports"], bound=case["bound"]) + "\n" + case["agent"] + "\n" + TAIL


def lay(folder: Path, case: dict) -> tuple[repos.Repo, dict[str, str]]:
    """A made-up Agents SDK repo for one case, with the lines each marker is planted on."""
    text = app_text(case)
    repo = repos._lay(folder, "agents", text, env_file=False, scenarios=repos.SCENARIOS, checkout=True)
    marked = {mark: f"agent/app.py:{repos.line_of(text, f'# {mark}')}" for mark in ("MODEL", "BOUND", "CLIENT")
              if f"# {mark}" in text}
    marked["agent"] = f"agent/app.py:{repos.line_of(text, 'shop = Agent(')}"
    return repo, marked


@pytest.mark.parametrize("name", sorted(CASES))
def test_f9_41_an_agents_model_object_is_recordable_only_through_a_client_the_reader_knows(tmp_path: Path, name: str) -> None:
    """F9.41: an Agents SDK agent given a model object reads `recordable: false`, `which:
    "system"`, citing the line that gives the object (and the line that builds it, when a name
    holds it), unless the object is the SDK's OpenAI model on a client the reader knows; then it
    reads as that client does: true when the client reads its address from the environment,
    false citing the client's line when it is built on a fixed address."""
    case = CASES[name]
    repo, marked = lay(tmp_path / repos.SYSTEM, case)
    proposal = s.propose(repo.folder)
    recordable = proposal["recordable"]
    # `why` says what keeps a client from being recorded, and is there only when `value` is false.
    assert set(recordable) == {"value", "which", "cited"} | ({"why"} if case["value"] is False else set()), recordable
    assert recordable["value"] is case["value"] and recordable["which"] == case["which"], recordable
    assert recordable["cited"], "recordable carries no citation"
    for cite in recordable["cited"]:
        assert s.cite_exists(repo.folder, cite), cite
    for mark in case["cites"]:
        assert marked[mark] in recordable["cited"], (mark, marked[mark], recordable)
    if case["value"]:
        assert marked["agent"] in recordable["cited"], recordable
    shown = [f for f in s.block(proposal, "system")["findings"] if f["what"] == "recordable"]
    assert len(shown) == 1 and shown[0]["value"] is case["value"], "recordable is not shown in the first block"


def test_f9_41_a_model_name_read_from_a_helper_that_returns_text_stays_recordable(tmp_path: Path) -> None:
    """F9.41: a `model=` that calls the repo's own function returning a model's name as text
    is a name, not a model object, and the system stays recordable."""
    case = dict(imports=SDK, bound='def pick_model():\n    return "gpt-4.1"\n',
                agent='shop = Agent(name="shop", instructions="Help.", model=pick_model(), tools=[lookup_order])')
    repo, _ = lay(tmp_path / repos.SYSTEM, case)
    recordable = s.propose(repo.folder)["recordable"]
    assert recordable["value"] is True and recordable["which"] is None, recordable
