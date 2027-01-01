"""An Agents SDK agent made inside the function that runs it.

It is read like one at the top of the file: the same entry, model, tools, handoffs and setup file,
with the line the agent is made at. What the function binds stands before the file's own names, and
an agent at the file's top keeps the names it was made with. A model object is held to the rule
it is held to at the top.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_model_default import lay

from poisson_labs.tape import _seam

HEAD = '''from agents import Agent, OpenAIChatCompletionsModel, Runner, function_tool
from agents.extensions.models.litellm_model import LitellmModel
from openai import AsyncOpenAI


@function_tool
def look_up(order: str) -> str:
    return order


@function_tool
def give_back(order: str) -> str:
    return order


'''
REFUNDS = 'refunds = Agent(name="refunds", model="gpt-4.1", tools=[give_back])'
DESK = 'Agent(name="desk", model="gpt-4.1", tools=[look_up], handoffs=[refunds])'
PLAIN = 'Agent(name="desk", model="gpt-4.1", tools=[look_up])'
ENDS = '    return {"status": "resolved"}\n'
ANSWER = "def answer(message):\n"
TOP = f"{HEAD}{REFUNDS}\ndesk = {DESK}\n\n\n{ANSWER}    Runner.run_sync(desk, message)\n{ENDS}"
#: Each way a function makes its own agent; every one comes to the agent of `TOP`.
MADE = {
    "bound to a name": f"{ANSWER}    {REFUNDS}\n    desk = {DESK}\n    Runner.run_sync(desk, message)\n{ENDS}",
    "bound with a type": f"{ANSWER}    {REFUNDS}\n    desk: Agent = {DESK}\n    Runner.run_sync(desk, message)\n{ENDS}",
    "made in the call": f"{ANSWER}    {REFUNDS}\n    Runner.run_sync({DESK}, message)\n{ENDS}",
    "run by an async function": f"async {ANSWER}    {REFUNDS}\n    desk = {DESK}\n    await Runner.run(desk, message)\n{ENDS}",
    "under a with": f"{ANSWER}    with open('notes.txt'):\n        {REFUNDS}\n        desk = {DESK}\n        Runner.run_sync(desk, message)\n{ENDS}",
    "its handoff at the top": f"{REFUNDS}\n\n\n{ANSWER}    desk = {DESK}\n    Runner.run_sync(desk, message)\n{ENDS}",
    "its handoffs given after": f"{ANSWER}    {REFUNDS}\n    desk = {PLAIN}\n    desk.handoffs = [refunds]\n    Runner.run_sync(desk, message)\n{ENDS}",
    "its handoff added": f"{ANSWER}    {REFUNDS}\n    desk = {PLAIN}\n    desk.handoffs.append(refunds)\n    Runner.run_sync(desk, message)\n{ENDS}",
    "its tools and model in names": f"{ANSWER}    {REFUNDS}\n    model = 'gpt-4.1'\n    tools = [look_up]\n"
                                    f"    desk = Agent(name='desk', model=model, tools=tools, handoffs=[refunds])\n    Runner.run_sync(desk, message)\n{ENDS}",
}


def read(folder: Path, text: str) -> dict:
    return s.propose(lay(folder / "desk", text).folder)


def found(proposal: dict, what: str, block: str = "system") -> list:
    return [one["value"] for one in s.block(proposal, block)["findings"] if one["what"] == what]


def without_lines(proposal: dict) -> str:
    return re.sub(r"\.py:\d+", ".py", proposal["text"])


@pytest.mark.parametrize("how", MADE)
def test_it_is_read_like_one_at_the_top_of_the_file(tmp_path: Path, how: str) -> None:
    text = HEAD + MADE[how]
    proposal, top = read(tmp_path / "a", text), read(tmp_path / "b", TOP)
    assert found(proposal, "entry") == ["desk:answer"] and found(proposal, "model") == ["gpt-4.1"]
    assert sorted(found(proposal, "tool")) == sorted(found(top, "tool")) == ["give_back", "look_up"]
    assert without_lines(proposal) == without_lines(top)
    assert proposal["recordable"]["value"] is True
    line = next(number for number, one in enumerate(text.splitlines(), 1) if re.search(r"Agent\(name=.desk", one))
    assert proposal["recordable"]["cited"] == [f"desk.py:{line}"]


def test_the_sdk_may_be_imported_in_the_function(tmp_path: Path) -> None:
    text = f'{ANSWER}    from agents import Agent, Runner\n\n    desk = Agent(name="desk", model="gpt-4.1")\n    Runner.run_sync(desk, message)\n{ENDS}'
    proposal = read(tmp_path, text)
    assert (found(proposal, "entry"), found(proposal, "model")) == (["desk:answer"], ["gpt-4.1"])


def test_what_the_function_binds_stands_before_the_files_own(tmp_path: Path) -> None:
    """A name the function binds to a text is that text; one it binds to what is not read is not
    taken from the file's top."""
    def text(bound: str) -> str:
        return f'{HEAD}MODEL = "gpt-4o"\n\n\n{ANSWER}    MODEL = {bound}\n    desk = Agent(name="desk", model=MODEL)\n    Runner.run_sync(desk, message)\n{ENDS}'

    assert found(read(tmp_path / "a", text('"gpt-4.1"')), "model") == ["gpt-4.1"]
    assert found(read(tmp_path / "b", text("message.model")), "model") == []


def test_an_agent_at_the_top_keeps_the_names_it_was_made_with(tmp_path: Path) -> None:
    """The function's own `helper` is not the one the file's agent hands off to, and nothing it does
    changes what another function runs."""
    text = f'''{HEAD}helper = Agent(name="helper", model="gpt-4.1", tools=[give_back])
refunds = Agent(name="refunds", model="gpt-4.1", handoffs=[helper])


{ANSWER}    helper = Agent(name="other", model="gpt-4o")
    desk = Agent(name="desk", model="gpt-4.1", handoffs=[refunds])
    refunds.handoffs.append(helper)
    Runner.run_sync(desk, message)
{ENDS}'''
    proposal = read(tmp_path, text)
    assert found(proposal, "model") == ["gpt-4.1"] and "give_back" in found(proposal, "tool")


def test_two_agents_for_one_name_are_both_shown(tmp_path: Path) -> None:
    """As with a conversation's agents: each model is shown and none is taken."""
    text = f'''{HEAD}{ANSWER}    if len(message) > 9:
        desk = Agent(name="long", model="gpt-4.1", tools=[look_up])
    else:
        desk = Agent(name="short", model="gpt-4o", tools=[give_back])
    Runner.run_sync(desk, message)
{ENDS}'''
    proposal = read(tmp_path, text)
    assert found(proposal, "entry") == ["desk:answer"] and sorted(found(proposal, "model")) == ["gpt-4.1", "gpt-4o"]
    assert sorted(found(proposal, "tool")) == ["give_back", "look_up"]


#: The lines before the agent, its model, and the line its address is read at, if it is not the run's.
MODELS = {
    "a model object": ('model = LitellmModel(model="house/one")  # HERE', "model", "HERE"),
    "a model object in place": ("pass", 'LitellmModel(model="house/one")', "DESK"),
    "one of two": ('model = OpenAIChatCompletionsModel(model="gpt-4.1", openai_client=AsyncOpenAI())\n'
                   '    if message:\n        model = LitellmModel(model="house/one")  # HERE', "model", "HERE"),
    "a client of its own": ('client = AsyncOpenAI(base_url="http://127.0.0.1:8000/v1")  # HERE',
                            'OpenAIChatCompletionsModel(model="gpt-4.1", openai_client=client)', "HERE"),
    "a client on the run's address": ("client = AsyncOpenAI()", 'OpenAIChatCompletionsModel(model="gpt-4.1", openai_client=client)', None),
}


@pytest.mark.parametrize("how", MODELS)
def test_its_model_object_is_held_to_the_same_rule(tmp_path: Path, how: str) -> None:
    before, model, mark = MODELS[how]
    text = f'{HEAD}{ANSWER}    {before}\n    desk = Agent(name="desk", model={model})  # DESK\n    Runner.run_sync(desk, message)\n{ENDS}'
    repo = lay(tmp_path / "desk", text)
    recordable, held = s.propose(repo.folder)["recordable"], _seam.unrecordable(repo.folder)
    if mark is None:
        assert recordable["value"] is True and held is None
        return
    assert (recordable["value"], recordable["why"]) == (False, "fixed_address") and held is not None
    assert f"desk.py:{repos.line_of(text, mark)}" in recordable["cited"]


@pytest.mark.parametrize("given", ["desk.handoffs = [other]", "desk.handoffs.append(other)", "desk.handoffs.extend([other])"])
def test_an_agent_handed_to_after_is_held_to_the_same_rule(tmp_path: Path, given: str) -> None:
    def text(line: str) -> str:
        return f'''{HEAD}{ANSWER}    other = Agent(name="other", model=LitellmModel(model="house/one"))  # OTHER
    desk = Agent(name="desk", model="gpt-4.1")
    {line}
    Runner.run_sync(desk, message)
{ENDS}'''

    assert read(tmp_path / "a", text("pass"))["recordable"]["value"] is True
    recordable = read(tmp_path / "b", text(given))["recordable"]
    assert recordable["value"] is False and f"desk.py:{repos.line_of(text(given), 'OTHER')}" in recordable["cited"]


def test_a_guardrails_own_agent_is_read(tmp_path: Path) -> None:
    """A guardrail that makes the agent it asks: its model is the guardrail's and no tool's."""
    text = HEAD.replace("import Agent,", "import Agent, GuardrailFunctionOutput, input_guardrail,") + f'''@input_guardrail
async def on_topic(context, agent, given):
    judge = Agent(name="judge", model="gpt-4o-mini")
    result = await Runner.run(judge, given)
    return GuardrailFunctionOutput(output_info=None, tripwire_triggered=not result.final_output)


{ANSWER}    desk = Agent(name="desk", model="gpt-4.1", input_guardrails=[on_topic])
    Runner.run_sync(desk, message)
{ENDS}'''
    proposal = read(tmp_path, text)
    assert found(proposal, "entry") == ["desk:answer"] and found(proposal, "model") == ["gpt-4.1"]


@pytest.mark.parametrize("given", ["pick(message)", "message.agent", "desk or other"])
def test_an_agent_the_code_does_not_say_is_not_guessed(tmp_path: Path, given: str) -> None:
    text = f"{HEAD}{ANSWER}    desk = {given}\n    Runner.run_sync(desk, message)\n{ENDS}"
    assert found(read(tmp_path, text), "entry") == []


@pytest.mark.parametrize("command", ["init", "look"])
def test_the_screen_shows_the_agent(served, tmp_path: Path, command: str) -> None:
    lab = served()
    text = HEAD + MADE["bound to a name"]
    repo = lay(tmp_path / "desk", text)
    line = ["init", "--dir", str(repo.folder)] if command == "init" else ["look", str(repo.folder)]
    said = s.plain(s.poisson(*line, env=lab.environ(), cwd=repo.folder).stdout)
    assert f"desk.py:{repos.line_of(text, 'desk = ')}" in said and "give_back" in said, said
