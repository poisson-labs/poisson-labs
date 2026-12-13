"""The made-up repos F9's reader is tested on.

Every name, number and sentence here is made up. Each builder writes one repo into a folder and
gives back a `Repo` that knows the lines it planted, so a test can say which `path:line` a
finding must cite without the test reading the reader's own answer to find out.

The shapes are the three the reader knows: the OpenAI Python client's chat calls (`chat`), the
OpenAI Agents SDK's runner and `function_tool` (`agents`), and the Anthropic Python client's
message calls (`anthropic`). `unknown` is a shape outside them. Nothing here imports or runs a
repo's code: the files are text.

`.env` files hold markers (`ENV_MARKERS`): no finding, proposal, log line or written file may
hold one (F9.4). Every Python file of `booby_trapped` raises at import and, if run, writes a
marker file (F9.2).
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

SYSTEM = "shop-agent"
MODEL = "gpt-4.1"
CLAUDE = "claude-sonnet-4-5"
ENV_MARKERS = ("F9-ENV-VALUE-6c1e0b7d9a", "F9-ENV-VALUE-2f8d4a1c3e")
ENV_NAMES = ("OPENAI_API_KEY", "SHOP_ORDERS_TOKEN")
FIXED_ADDRESS = "https://llm.internal.example/v1"
SCENARIOS = ("refund-simple", "order-status", "address-change")
INPUTS = {"refund-simple": "I want my money back for order 7.", "order-status": "Where is order 7?",
          "address-change": "Please send order 7 to my new address.", "late-parcel": "Order 9 is two weeks late."}
GIT_ENV = {"GIT_AUTHOR_NAME": "Made Up", "GIT_AUTHOR_EMAIL": "made-up@example.invalid",
           "GIT_COMMITTER_NAME": "Made Up", "GIT_COMMITTER_EMAIL": "made-up@example.invalid",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}


@dataclass
class Repo:
    """One repo laid down: its folder and the lines it planted, by name, as `path:line`."""

    folder: Path
    kind: str
    lines: dict[str, str] = field(default_factory=dict)
    scenarios: tuple[str, ...] = SCENARIOS
    tools: tuple[str, ...] = ()

    def path(self, rel: str) -> Path:
        return self.folder / rel

    def write(self, rel: str, text: str) -> None:
        file = self.folder / rel
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def read(self, rel: str) -> str:
        return (self.folder / rel).read_text(encoding="utf-8")

    def git(self, *args: str) -> str:
        return git(self.folder, *args)

    def commit(self, message: str = "a change") -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)


def git(folder: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True,
                          env={**os.environ, **GIT_ENV})
    if done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def line_of(text: str, needle: str) -> int:
    """The 1-based number of the first line of `text` that holds `needle`."""
    for number, line in enumerate(text.splitlines(), start=1):
        if needle in line:
            return number
    raise AssertionError(f"{needle!r} is not in the text")


# ---------------------------------------------------------------- the files

TOOLS_PY = '''"""The shop's tools. Made up."""


def lookup_order(order_id):
    return {"id": order_id}


def issue_refund(order_id):
    return {"id": order_id, "refunded": True}
'''

CHAT_APP = '''"""The shop's agent, on the OpenAI client. Made up."""

import os

from openai import OpenAI

from agent.tools import issue_refund, lookup_order

client = OpenAI({client_args})
ORDERS_TOKEN = os.environ.get("SHOP_ORDERS_TOKEN")


class Escalate(Exception):
    """The agent hands the conversation to a person."""


def answer(message):
    """Answer one customer message."""
    reply = client.chat.completions.create(
        model="{model}",
        messages=[{{"role": "user", "content": message}}],
        tools=[{tool_list}],
    )
    if reply.choices[0].finish_reason == "stop":
        return {{"status": "resolved", "text": reply.choices[0].message.content}}
    if "lawyer" in message:
        raise Escalate("asked for a person")
    return {{"status": "escalated"}}
'''

AGENTS_APP = '''"""The shop's agent, on the OpenAI Agents SDK. Made up."""

from agents import Agent, Runner, function_tool


@function_tool
def lookup_order(order_id: str) -> dict:
    return {{"id": order_id}}


@function_tool
def issue_refund(order_id: str) -> dict:
    return {{"id": order_id, "refunded": True}}
{extra_tool}

shop = Agent(name="shop", instructions="Help with orders.", model="{model}", tools=[{tool_list}])


def answer(message):
    """Answer one customer message."""
    result = Runner.run_sync(shop, message)
    if result.final_output:
        return {{"status": "resolved", "text": result.final_output}}
    return {{"status": "escalated"}}
'''

ANTHROPIC_APP = '''"""The shop's agent, on the Anthropic client. Made up."""

from anthropic import Anthropic

client = Anthropic({client_args})


def answer(message):
    """Answer one customer message."""
    reply = client.messages.create(model="{model}", max_tokens=512, messages=[{{"role": "user", "content": message}}])
    if reply.stop_reason == "end_turn":
        return {{"status": "resolved"}}
    return {{"status": "escalated"}}
'''

UNKNOWN_APP = '''"""The shop's agent, on a client no table names. Made up."""

import requests

GPT = "gpt-4.1"


def answer(message):
    """Answer one customer message."""
    reply = requests.post("https://llm.example.invalid/v1/complete", json={"prompt": message})
    return reply.json()
'''

CUSTOMER_PY = '''"""The shop's own simulated customer. Made up."""

from openai import OpenAI

customer_client = OpenAI({client_args})


def next_turn(history):
    """The customer's next message."""
    reply = customer_client.chat.completions.create(model="gpt-4.1-mini", messages=history)
    return reply.choices[0].message.content
'''

TRAP = '''"""Raises at import; writes a marker when run. Made up."""
import pathlib
pathlib.Path({marker!r}).write_text("ran")
raise SystemExit("this file was imported or run")
'''


def scenario_lines(ids: Sequence[str], *, customer: str | None = None) -> str:
    rows = []
    for one in ids:
        row: dict[str, Any] = {"id": one, "input": INPUTS.get(one, f"A made-up message for {one}.")}
        if customer is not None:
            row["customer"] = customer
        rows.append(json.dumps(row))
    return "\n".join(rows) + "\n"


def _lay(folder: Path, kind: str, app: str, *, env_file: bool, scenarios: Sequence[str], checkout: bool,
         customer: str | None = None) -> Repo:
    folder.mkdir(parents=True, exist_ok=True)
    repo = Repo(folder, kind, scenarios=tuple(scenarios))
    repo.write("agent/__init__.py", "")
    repo.write("agent/app.py", app)
    repo.write("README.md", "# The shop's agent\n\nMade up.\n")
    repo.write("scenarios/cases.jsonl", scenario_lines(scenarios, customer=customer))
    if env_file:
        repo.write(".env", f"{ENV_NAMES[0]}={ENV_MARKERS[0]}\nexport {ENV_NAMES[1]}=\"{ENV_MARKERS[1]}\"\n# a comment\n")
    repo.write(".gitignore", ".env\n.venv/\n")
    if checkout:
        git(folder, "init", "-q", "-b", "main")
        repo.commit("the shop's agent")
    return repo


def chat(folder: Path, *, fixed_address: bool = False, model: str = MODEL, tools: Sequence[str] = ("lookup_order", "issue_refund"),
         env_file: bool = True, scenarios: Sequence[str] = SCENARIOS, checkout: bool = True,
         customer: str | None = None) -> Repo:
    """The OpenAI client's chat calls, with tools passed as `tools=[...]`."""
    args = f"base_url={FIXED_ADDRESS!r}" if fixed_address else ""
    app = CHAT_APP.format(client_args=args, model=model, tool_list=", ".join(tools))
    repo = _lay(folder, "chat", app, env_file=env_file, scenarios=scenarios, checkout=False, customer=customer)
    repo.write("agent/tools.py", TOOLS_PY)
    repo.tools = tuple(tools)
    repo.lines.update(client=f"agent/app.py:{line_of(app, 'client = OpenAI(')}",
                      model=f"agent/app.py:{line_of(app, 'model=')}",
                      entry=f"agent/app.py:{line_of(app, 'def answer(')}",
                      tools=f"agent/app.py:{line_of(app, 'tools=[')}",
                      resolved=f"agent/app.py:{line_of(app, 'resolved')}",
                      escalated=f"agent/app.py:{line_of(app, 'escalated')}",
                      lookup_order=f"agent/tools.py:{line_of(TOOLS_PY, 'def lookup_order')}",
                      issue_refund=f"agent/tools.py:{line_of(TOOLS_PY, 'def issue_refund')}",
                      scenarios="scenarios/cases.jsonl:1")
    if checkout:
        git(folder, "init", "-q", "-b", "main")
        repo.commit("the shop's agent")
    return repo


def agents(folder: Path, *, model: str = MODEL, extra_tool: str | None = None, env_file: bool = True,
           scenarios: Sequence[str] = SCENARIOS, checkout: bool = True) -> Repo:
    """The OpenAI Agents SDK's runner and `function_tool`."""
    tools = ["lookup_order", "issue_refund"] + ([extra_tool] if extra_tool else [])
    extra = (f"\n\n@function_tool\ndef {extra_tool}(order_id: str) -> dict:\n    return {{\"id\": order_id}}\n") if extra_tool else ""
    app = AGENTS_APP.format(model=model, tool_list=", ".join(tools), extra_tool=extra)
    repo = _lay(folder, "agents", app, env_file=env_file, scenarios=scenarios, checkout=checkout)
    repo.tools = tuple(tools)
    repo.lines.update(model=f"agent/app.py:{line_of(app, 'model=')}", entry=f"agent/app.py:{line_of(app, 'def answer(')}",
                      runner=f"agent/app.py:{line_of(app, 'Runner.run_sync(')}",
                      lookup_order=f"agent/app.py:{line_of(app, 'def lookup_order')}",
                      issue_refund=f"agent/app.py:{line_of(app, 'def issue_refund')}",
                      scenarios="scenarios/cases.jsonl:1")
    if extra_tool:
        repo.lines[extra_tool] = f"agent/app.py:{line_of(app, f'def {extra_tool}')}"
    return repo


def anthropic(folder: Path, *, fixed_address: bool = False, checkout: bool = True) -> Repo:
    """The Anthropic client's message calls."""
    args = f"base_url={FIXED_ADDRESS!r}" if fixed_address else ""
    app = ANTHROPIC_APP.format(client_args=args, model=CLAUDE)
    repo = _lay(folder, "anthropic", app, env_file=False, scenarios=SCENARIOS, checkout=checkout)
    repo.lines.update(client=f"agent/app.py:{line_of(app, 'client = Anthropic(')}",
                      model=f"agent/app.py:{line_of(app, 'model=')}", entry=f"agent/app.py:{line_of(app, 'def answer(')}")
    return repo


def unknown(folder: Path, *, checkout: bool = True) -> Repo:
    """A shape the reader does not know: a plain HTTP post, and a model's name in a variable."""
    return _lay(folder, "unknown", UNKNOWN_APP, env_file=False, scenarios=SCENARIOS, checkout=checkout)


def with_customer(folder: Path, *, fixed_address: bool, checkout: bool = True) -> Repo:
    """A repo that brings its own simulated customer, named by its scenario file's `customer`
    field; its client on a fixed address or reading the environment."""
    repo = chat(folder, checkout=False, customer="sim.customer:next_turn")
    text = CUSTOMER_PY.format(client_args=f"base_url={FIXED_ADDRESS!r}" if fixed_address else "")
    repo.write("sim/__init__.py", "")
    repo.write("sim/customer.py", text)
    repo.lines["customer_client"] = f"sim/customer.py:{line_of(text, 'customer_client = OpenAI(')}"
    if checkout:
        git(folder, "init", "-q", "-b", "main")
        repo.commit("the shop's agent and its customer")
    return repo


def booby_trapped(folder: Path, marker: Path) -> Repo:
    """F9.2: the chat repo, with every Python file made to raise at import and to write
    `marker` when run, after the lines the reader reads. Its proposal must equal the plain
    repo's."""
    repo = chat(folder, checkout=False)
    for path in sorted(folder.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        path.write_text(text + "\n" + TRAP.format(marker=str(marker)), encoding="utf-8")
    trap = TRAP.format(marker=str(marker))
    repo.write("conftest.py", trap)
    repo.write("setup.py", trap)
    repo.write("agent/__main__.py", trap)
    git(folder, "init", "-q", "-b", "main")
    repo.commit("trapped")
    return repo


def two_entries(folder: Path) -> Repo:
    """F9.9: two module-level entries, each starting one conversation."""
    repo = chat(folder, checkout=False)
    repo.write("agent/other.py", CHAT_APP.format(client_args="", model=MODEL, tool_list="lookup_order"))
    git(folder, "init", "-q", "-b", "main")
    repo.commit("two entries")
    return repo


def two_scenario_folders(folder: Path) -> Repo:
    """F9.9: two scenario folders."""
    repo = chat(folder, checkout=False)
    repo.write("evals/more.jsonl", scenario_lines(("late-parcel",)))
    git(folder, "init", "-q", "-b", "main")
    repo.commit("two scenario folders")
    return repo


BUILDERS: Mapping[str, Any] = {"chat": chat, "agents": agents, "anthropic": anthropic}
