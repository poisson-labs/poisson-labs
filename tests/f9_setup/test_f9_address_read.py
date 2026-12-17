"""F9.41 for where a model client takes its address from.

A run points a system at the lab's gateway by setting one variable for each client: the OpenAI
client (and the Agents SDK, which calls through it) reads `OPENAI_BASE_URL`, the Anthropic client
`ANTHROPIC_BASE_URL`. A client's address argument is recordable only when it is absent (or
`None`), or a bare read of its own variable whose fallback, if it has one, is never what runs
once that variable is set. Anything else is `recordable: false`: an address written in the code
is `fixed_address`; any other variable, a fallback that comes first, an attribute of a settings
object, a call or a formatted text is `unset_address`, since the run does not set it and the
client would go wherever it says. `why` is there only when `value` is false, and `cited` holds
the line the address is read at.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s

LOCAL = "http://127.0.0.1:8000/v1"

OPENAI_APP = '''"""The shop's agent, on the OpenAI client. Made up."""

import os
{imports}
from openai import OpenAI

{bound}
client = OpenAI({args})  # CLIENT


def answer(message):
    """Answer one customer message."""
    reply = client.chat.completions.create(model="gpt-4.1", messages=[{{"role": "user", "content": message}}])
    if reply.choices[0].finish_reason == "stop":
        return {{"status": "resolved"}}
    return {{"status": "escalated"}}
'''

ANTHROPIC_APP = '''"""The shop's agent, on the Anthropic client. Made up."""

import os
{imports}
from anthropic import Anthropic

{bound}
client = Anthropic({args})  # CLIENT


def answer(message):
    """Answer one customer message."""
    reply = client.messages.create(model="claude-sonnet-4-5", max_tokens=512, messages=[{{"role": "user", "content": message}}])
    if reply.stop_reason == "end_turn":
        return {{"status": "resolved"}}
    return {{"status": "escalated"}}
'''

AGENTS_APP = '''"""The shop's agent, on the OpenAI Agents SDK over an OpenAI client. Made up."""

import os
{imports}
from agents import Agent, OpenAIChatCompletionsModel, Runner, function_tool
from openai import AsyncOpenAI

{bound}
client = AsyncOpenAI({args})  # CLIENT


@function_tool
def lookup_order(order_id: str) -> dict:
    return {{"id": order_id}}


shop = Agent(name="shop", instructions="Help.", tools=[lookup_order],
             model=OpenAIChatCompletionsModel(model="gpt-4.1", openai_client=client))


def answer(message):
    """Answer one customer message."""
    result = Runner.run_sync(shop, message)
    if result.final_output:
        return {{"status": "resolved", "text": result.final_output}}
    return {{"status": "escalated"}}
'''

#: Each client row: its app, its own variable, and another row's variable.
ROWS = {
    "openai": (OPENAI_APP, "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL"),
    "anthropic": (ANTHROPIC_APP, "ANTHROPIC_BASE_URL", "OPENAI_BASE_URL"),
    "agents": (AGENTS_APP, "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL"),
}

#: Each address: the client's arguments, a line bound before it, more imports, and the word the
#: read must give (`None` for recordable). `OWN` and `OTHER` stand for the row's variables.
ADDRESSES = {
    "absent": ("", "", "", None),
    "none": ("base_url=None", "", "", None),
    "own-subscript": ('base_url=os.environ["OWN"]', "", "", None),
    "own-getenv": ('base_url=os.getenv("OWN")', "", "", None),
    "own-getenv-fallback": (f'base_url=os.getenv("OWN", "{LOCAL}")', "", "", None),
    "own-get-or-fallback": (f'base_url=os.environ.get("OWN") or "{LOCAL}"', "", "", None),
    "own-fallback-a-call": ('base_url=os.getenv("OWN", default_address())', "", "", None),
    "own-then-other": ('base_url=os.getenv("OWN") or os.getenv("LLM_BASE_URL")', "", "", None),
    "own-bound": ("base_url=ADDRESS", 'ADDRESS = os.environ.get("OWN")', "", None),
    "own-from-os": ('base_url=getenv("OWN")', "", "from os import getenv", None),
    "own-from-os-environ": ('base_url=environ["OWN"]', "", "from os import environ", None),
    "literal": (f'base_url="{LOCAL}"', "", "", "fixed_address"),
    "bound-literal": ("base_url=ADDRESS", f'ADDRESS = "{LOCAL}"', "", "fixed_address"),
    "other-variable-fallback": (f'base_url=os.getenv("LLM_BASE_URL", "{LOCAL}")', "", "", "unset_address"),
    "other-variable": ('base_url=os.environ["LLM_BASE_URL"]', "", "", "unset_address"),
    "other-get": ('base_url=os.environ.get("LLM_BASE_URL")', "", "", "unset_address"),
    "another-rows-variable": ('base_url=os.getenv("OTHER")', "", "", "unset_address"),
    "other-first": ('base_url=os.getenv("LLM_BASE_URL") or os.getenv("OWN")', "", "", "unset_address"),
    "fallback-first": (f'base_url="{LOCAL}" or os.getenv("OWN")', "", "", "unset_address"),
    "settings-attribute": ("base_url=settings.llm_base_url", "", "from shop_settings import settings", "unset_address"),
    "a-call": ("base_url=gateway_address()", "", "from shop_settings import gateway_address", "unset_address"),
    "formatted": ('base_url=f"http://{HOST}:8000/v1"', 'HOST = "127.0.0.1"', "", "unset_address"),
    "bound-other-variable": ("base_url=ADDRESS", f'ADDRESS = os.getenv("LLM_BASE_URL", "{LOCAL}")', "", "unset_address"),
    "bound-call": ("base_url=ADDRESS", "ADDRESS = gateway_address()", "from shop_settings import gateway_address", "unset_address"),
}


def app_text(row: str, address: str) -> str:
    template, own, other = ROWS[row]
    args, bound, imports, _ = ADDRESSES[address]
    # Braces in the arguments are the code's own: put them in after the template is formatted.
    text = template.format(imports=imports, bound="@BOUND@", args="@ARGS@")
    return text.replace("@BOUND@", bound.replace("OWN", own)).replace("@ARGS@", args.replace("OWN", own).replace("OTHER", other))


def lay(folder: Path, row: str, address: str) -> tuple[repos.Repo, str]:
    text = app_text(row, address)
    repo = repos._lay(folder, row, text, env_file=False, scenarios=repos.SCENARIOS, checkout=True)
    return repo, f"agent/app.py:{repos.line_of(text, '# CLIENT')}"


@pytest.mark.parametrize("address", sorted(ADDRESSES))
@pytest.mark.parametrize("row", sorted(ROWS))
def test_f9_41_a_client_is_recordable_only_on_its_own_variable(tmp_path: Path, row: str, address: str) -> None:
    """F9.41: for each client row the setup reads, an address argument is recordable only when
    it is absent or a bare read of the row's own variable; a literal is `fixed_address`, and
    anything else is `unset_address`, cited at the line it is read at."""
    repo, client_line = lay(tmp_path / repos.SYSTEM, row, address)
    want = ADDRESSES[address][3]
    proposal = s.propose(repo.folder)
    recordable = proposal["recordable"]
    if want is None:
        assert recordable["value"] is True and recordable["which"] is None, recordable
        assert "why" not in recordable, recordable
        return
    assert recordable["value"] is False and recordable["which"] == "system", recordable
    assert recordable.get("why") == want, recordable
    assert set(recordable) == {"value", "which", "why", "cited"}, recordable
    assert client_line in recordable["cited"], (client_line, recordable)
    for cite in recordable["cited"]:
        assert s.cite_exists(repo.folder, cite), cite
    shown = [f for f in s.block(proposal, "system")["findings"] if f["what"] == "recordable"]
    assert len(shown) == 1 and shown[0]["value"] is False, "recordable is not shown in the first block"


@pytest.mark.parametrize("address, want", [("other-variable-fallback", "unset_address"), ("own-getenv", None)])
def test_f9_41_the_customers_client_is_held_to_the_same_rule(tmp_path: Path, address: str, want: str | None) -> None:
    """F9.41: the simulated customer's own client is read by the same rule, and named as the
    customer's."""
    repo = repos.chat(tmp_path / repos.SYSTEM, checkout=False, customer="sim.customer:next_turn")
    args = ADDRESSES[address][0].replace("OWN", "OPENAI_BASE_URL")
    text = "import os\n" + repos.CUSTOMER_PY.format(client_args=args)
    repo.write("sim/__init__.py", "")
    repo.write("sim/customer.py", text)
    repos.git(repo.folder, "init", "-q", "-b", "main")
    repo.commit("the shop's agent and its customer")
    recordable = s.propose(repo.folder)["recordable"]
    if want is None:
        assert recordable["value"] is True and "why" not in recordable, recordable
        return
    assert (recordable["value"], recordable["which"], recordable.get("why")) == (False, "customer", want), recordable
    assert f"sim/customer.py:{repos.line_of(text, 'customer_client = OpenAI(')}" in recordable["cited"], recordable


def test_f9_41_a_fixed_address_is_named_before_an_unset_one(tmp_path: Path) -> None:
    """F9.41: with one client on a written address and another on an address the run does not
    set, `why` is `fixed_address`, and `cited` holds its line first, then the other's."""
    text = OPENAI_APP.format(imports="", bound=f'second = OpenAI(base_url=os.getenv("LLM_BASE_URL", "{LOCAL}"))  # SECOND',
                             args="@ARGS@").replace("@ARGS@", f'base_url="{LOCAL}"')
    text += ('\n\ndef summarize(message):\n    """One line about a message."""\n'
             '    return second.chat.completions.create(model="gpt-4.1-mini", messages=[{"role": "user", "content": message}])\n')
    repo = repos._lay(tmp_path / repos.SYSTEM, "openai", text, env_file=False, scenarios=repos.SCENARIOS, checkout=True)
    recordable = s.propose(repo.folder)["recordable"]
    fixed = f"agent/app.py:{repos.line_of(text, '# CLIENT')}"
    unset = f"agent/app.py:{repos.line_of(text, '# SECOND')}"
    assert (recordable["value"], recordable.get("why")) == (False, "fixed_address"), recordable
    assert recordable["cited"][:2] == [fixed, unset], recordable
