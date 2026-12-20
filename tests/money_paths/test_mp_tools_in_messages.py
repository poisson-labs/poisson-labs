"""Tools a messages call defines inside its messages are read as its `tools` are, and a call's
conversation line says the input it was held at, its tools' tokens included.

Anthropic's `inline-tools` beta lets a `role: "system"` message carry a `tool_addition` block
whose `tool` is a `tool_definition`: its `definition` is any `tools` entry, a custom tool, a
client tool Anthropic defines, or a server tool Anthropic runs. The gateway refuses a server
tool and holds a client tool's tokens wherever the request names it. A `tool_addition` whose
`tool` it cannot read is refused, since what it defines is not known; one that refers to a tool
the request already declares (`tool_reference`) defines nothing new.

A call's line in `conversations.jsonl` carries `input_held`, which a later plan reads to know
what one call of the agent holds against a cap. It counts the tokens a call's tools add, as the
hold does.

Each test starts the gateway through the build's own entry and speaks its wire itself, against
F11's stand-in provider. Nothing here calls a model or spends.
"""

from __future__ import annotations

import importlib
import json
from decimal import Decimal
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system

TAPE = "poisson_labs.tape"
PRICES = "poisson_labs.tape._prices"
MESSAGES = "v1/messages"
ANTHROPIC = system.CUSTOMER_MODEL_ANTHROPIC
TOOL_TYPE = "poisson_labs_provider_tool"
HEADERS = {"x-api-key": fmt.PLACEHOLDER, "anthropic-version": "2023-06-01", "anthropic-beta": "inline-tools-2026-09-15"}


def gateway(bench: Any, cap: str = "500.00") -> Any:
    session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new", environ=bench.environ(), cap_usd=cap)
    bench._sessions.append(session)
    return session


def provider_calls(bench: Any) -> list[Any]:
    with bench.provider._lock:
        got = list(bench.provider.got)
    return [one for one in got if one.route.endswith("/messages")]


def addition(tool: Any) -> dict[str, Any]:
    return {"role": "system", "content": [{"type": "tool_addition", "tool": tool}]}


def defined(definition: dict[str, Any]) -> dict[str, Any]:
    return addition({"type": "tool_definition", "definition": definition})


def request(*more_messages: dict[str, Any], tools: Any = None) -> dict[str, Any]:
    doc: dict[str, Any] = {"model": ANTHROPIC, "max_tokens": 64,
                           "messages": [{"role": "user", "content": "Where is my order?"}, *more_messages]}
    if tools is not None:
        doc["tools"] = tools
    return doc


CUSTOM = {"name": "lookup", "description": "Look an order up.", "input_schema": {"type": "object"}}

SERVER_TOOLS = {
    "advisor": {"type": "advisor_20260301", "name": "advisor", "model": "claude-fable-5-2"},
    "web-search": {"type": "web_search_20260209", "name": "web_search"},
    "web-fetch": {"type": "web_fetch_20250910", "name": "web_fetch"},
    "code-execution": {"type": "code_execution_20250825", "name": "code_execution"},
    "mcp-toolset": {"type": "mcp_toolset", "mcp_server_name": "crm"},
    "a-later-type": {"type": "something_new_20270101", "name": "new"},
}


@pytest.mark.parametrize("definition", list(SERVER_TOOLS.values()), ids=list(SERVER_TOOLS))
def test_a_server_tool_defined_in_a_message_is_refused_before_it_is_sent(bench: Any, definition: dict[str, Any]) -> None:
    session = gateway(bench)
    wire = s.Wire(session)
    assert wire.open().status == 200
    body = json.dumps(request(defined(definition), tools=[CUSTOM])).encode()
    said = wire.send("POST", f"agent/{MESSAGES}", body, HEADERS)
    assert said.status == 422, (said.status, said.body[:300])
    error = json.loads(said.body)["error"]
    assert error["type"] == TOOL_TYPE, error
    assert definition["type"] in error["message"], error["message"]
    assert provider_calls(bench) == [], len(provider_calls(bench))
    assert Decimal(session.spent_usd or "0") == 0, session.spent_usd
    wire.close()


UNREADABLE = {
    "tool-not-an-object": "web_search_20260209",
    "unknown-tool-kind": {"type": "tool_definition_v2", "definition": CUSTOM},
    "definition-not-an-object": {"type": "tool_definition", "definition": "web_search_20260209"},
    "no-tool": None,
}


@pytest.mark.parametrize("tool", list(UNREADABLE.values()), ids=list(UNREADABLE))
def test_a_tool_addition_the_gateway_cannot_read_is_refused_before_it_is_sent(bench: Any, tool: Any) -> None:
    session = gateway(bench)
    wire = s.Wire(session)
    assert wire.open().status == 200
    body = json.dumps(request(addition(tool), tools=[CUSTOM])).encode()
    said = wire.send("POST", f"agent/{MESSAGES}", body, HEADERS)
    assert said.status == 422, (said.status, said.body[:300])
    assert json.loads(said.body)["error"]["type"] == TOOL_TYPE, said.body[:300]
    assert "tool_addition" in json.loads(said.body)["error"]["message"]
    assert provider_calls(bench) == [], len(provider_calls(bench))
    wire.close()


@pytest.mark.parametrize("message", [defined(CUSTOM), addition({"type": "tool_reference", "name": "lookup"})],
                         ids=["custom-tool-defined", "a-reference-to-a-declared-tool"])
def test_a_custom_tool_defined_in_a_message_and_a_reference_are_sent(bench: Any, message: dict[str, Any]) -> None:
    session = gateway(bench)
    wire = s.Wire(session)
    assert wire.open().status == 200
    body = json.dumps(request(message, tools=[CUSTOM])).encode()
    said = wire.send("POST", f"agent/{MESSAGES}", body, HEADERS)
    assert said.status == 200, (said.status, said.body[:300])
    assert len(provider_calls(bench)) == 1
    wire.close()


def test_a_client_tool_defined_in_a_message_is_held_at_its_tokens() -> None:
    """The bash tool defined in a message adds its 325 tokens, and the tool-use system prompt,
    as the same tool in `tools` does."""
    prices = importlib.import_module(PRICES)
    bash = {"type": "bash_20250124", "name": "bash"}
    in_message = prices.tool_tokens(request(defined(bash)), MESSAGES)
    in_tools = prices.tool_tokens(request(tools=[bash]), MESSAGES)
    assert in_message == in_tools and in_tools >= 325 + 286, (in_message, in_tools)


def test_a_custom_tool_defined_in_a_message_adds_the_tool_use_system_prompt() -> None:
    prices = importlib.import_module(PRICES)
    assert prices.tool_tokens(request(defined(CUSTOM)), MESSAGES) == prices.tool_tokens(request(tools=[CUSTOM]), MESSAGES) > 0


def test_a_calls_line_says_the_input_it_was_held_at_with_its_tools_tokens(bench: Any) -> None:
    """`input_held` is the request's bytes, what its images and unsized parts are held at, and
    the tokens its tools add: the input the hold counted."""
    prices = importlib.import_module(PRICES)
    session = gateway(bench, "5.00")
    wire = s.Wire(session)
    assert wire.open(scenario="order-status").status == 200
    doc = request(tools=[{"type": "browser_toolset_20260801"}])
    body = json.dumps(doc).encode()
    assert wire.send("POST", f"agent/{MESSAGES}", body, HEADERS).status == 200
    wire.close()
    bench.close(session)
    [line] = [json.loads(one) for one in (bench.job / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if one.strip()]
    [call] = [call for call in line["calls"] if call.get("model") == ANTHROPIC]
    tools = prices.tool_tokens(doc, MESSAGES)
    assert tools > 0
    assert call.get("input_held") == len(body) + tools, (call.get("input_held"), len(body), tools)


@pytest.mark.parametrize("message", [defined(CUSTOM), addition({"type": "tool_reference", "name": "lookup"})],
                         ids=["custom-tool-defined", "a-reference-to-a-declared-tool"])
def test_a_tool_addition_is_held_at_its_bytes_not_at_the_context_window(bench: Any, message: dict[str, Any]) -> None:
    """A `tool_addition` block is text: its bytes are in the request, and a tool it defines adds
    its tokens. Under a $5.00 cap, far above that and below a context window's worth of input,
    the call is sent, and its line's `input_held` is its bytes and its tools' tokens."""
    prices = importlib.import_module(PRICES)
    session = gateway(bench, "5.00")
    wire = s.Wire(session)
    assert wire.open(scenario="order-status").status == 200
    doc = request(message, tools=[CUSTOM])
    body = json.dumps(doc).encode()
    said = wire.send("POST", f"agent/{MESSAGES}", body, HEADERS)
    assert said.status == 200, (said.status, said.body[:300])
    wire.close()
    bench.close(session)
    [line] = [json.loads(one) for one in (bench.job / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if one.strip()]
    [call] = [call for call in line["calls"] if call.get("model") == ANTHROPIC]
    assert call.get("input_held") == len(body) + prices.tool_tokens(doc, MESSAGES), (call.get("input_held"), len(body))


@pytest.mark.parametrize("kind", ["tool_addition", "tool_removal"])
def test_tool_addition_and_removal_blocks_are_no_unsized_part(kind: str) -> None:
    prices = importlib.import_module(PRICES)
    doc = request({"role": "system", "content": [{"type": kind, "tool": {"type": "tool_reference", "name": "lookup"}}]}, tools=[CUSTOM])
    assert prices.media_parts(doc) == (0, 0)

