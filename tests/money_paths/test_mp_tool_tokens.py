"""A messages call with tools is held at the input tokens its provider adds for them, and a
request body that names one field twice is refused before it is sent.

Anthropic bills a request that carries `tools` for input tokens that are in no byte of the
request: a tool-use system prompt (at most 804 tokens on any model its pricing page lists), and
for each client tool Anthropic defines its own figure (the bash tool 325 tokens, the text editor
974, the computer toolset about 4,590, the browser toolset about 6,670 and about 880 more with
every optional member). The gateway holds a call's request bytes as its input, so it holds
those tokens beside them, and a client tool with no published figure at the largest of them.

A JSON body that names one field twice is read here by its last value, but the bytes sent hold
both, and which one a provider reads is not something the lab can know. Such a call is refused
with 400 `poisson_labs_bad_request`, naming the field, and nothing is sent.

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
CHAT, MESSAGES = "v1/chat/completions", "v1/messages"
OPENAI, ANTHROPIC = system.MODEL, system.CUSTOMER_MODEL_ANTHROPIC
BAD = "poisson_labs_bad_request"
#: The pricing page's figures, read 2026-12-18 (platform.claude.com/docs/en/about-claude/pricing):
#: the smallest tool-use system prompt, and each tool's tokens on a model other than Sonnet 5.
SYSTEM_PROMPT_LEAST = 286
PUBLISHED = {"bash_20250124": 325, "text_editor_20250728": 974, "computer_toolset_20260801": 4_520,
             "browser_toolset_20260801": 6_610}


def gateway(bench: Any, cap: str = "500.00") -> Any:
    session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new", environ=bench.environ(), cap_usd=cap)
    bench._sessions.append(session)
    return session


def provider_calls(bench: Any) -> list[Any]:
    with bench.provider._lock:
        got = list(bench.provider.got)
    return [one for one in got if one.route.endswith(("/chat/completions", "/messages"))]


def headers(path: str) -> dict[str, str]:
    return ({"x-api-key": fmt.PLACEHOLDER, "anthropic-version": "2023-06-01"} if path == MESSAGES
            else {"Authorization": f"Bearer {fmt.PLACEHOLDER}"})


def browser_call() -> bytes:
    """The smallest messages call with the browser toolset: 145 bytes."""
    doc = {"model": ANTHROPIC, "max_tokens": 16, "tools": [{"type": "browser_toolset_20260801"}],
           "messages": [{"role": "user", "content": "go"}]}
    body = json.dumps(doc).encode()
    assert len(body) == 145, len(body)
    return body


def rows() -> tuple[Any, Any]:
    prices = importlib.import_module(PRICES)
    return prices, prices.price_row(ANTHROPIC, provider="anthropic")


def billed_input_usd(tokens: int) -> Decimal:
    """What `tokens` input tokens are billed at the row's plain input rate: the least the
    provider bills them at."""
    _, row = rows()
    return Decimal(tokens) * Decimal(str(row["input_usd_per_mtok"])) / Decimal(1_000_000)


# --- the tokens a tool adds -------------------------------------------------------------------------

def test_a_call_with_the_browser_toolset_is_held_at_no_less_than_its_billed_input() -> None:
    """145 bytes are billed as about 6,610 input tokens for the toolset and at least 286 for the
    tool-use system prompt. What is held for the call covers that input at the plain rate."""
    prices, row = rows()
    body = browser_call()
    held = prices.call_hold(len(body), json.loads(body), MESSAGES, row)
    floor = billed_input_usd(len(body) + PUBLISHED["browser_toolset_20260801"] + SYSTEM_PROMPT_LEAST)
    assert held is not None and held >= floor, (held, floor)


def test_a_call_with_the_browser_toolset_is_refused_under_a_cap_between_its_bytes_and_its_billed_input(bench: Any) -> None:
    """Under a $0.02 cap, above what the call's bytes and output limit come to ($0.00296 at the
    row's dearest input rate) and below what its input is billed (about $0.055), the call is
    refused at the cap before it is sent."""
    body = browser_call()
    _, row = rows()
    bytes_only = (Decimal(len(body)) * Decimal(str(row["cache_write_1h_usd_per_mtok"]))
                  + Decimal(16) * Decimal(str(row["output_usd_per_mtok"]))) / Decimal(1_000_000)
    cap = Decimal("0.02")
    assert bytes_only < cap < billed_input_usd(len(body) + PUBLISHED["browser_toolset_20260801"] + SYSTEM_PROMPT_LEAST)
    session = gateway(bench, str(cap))
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = wire.send("POST", f"agent/{MESSAGES}", body, headers(MESSAGES))
    assert said.status == 402, (said.status, said.body[:300])
    assert json.loads(said.body)["error"]["type"] == "poisson_labs_cap", said.body[:300]
    assert provider_calls(bench) == [], len(provider_calls(bench))
    assert session.refused_call is not None and Decimal(session.refused_call["held_usd"]) >= billed_input_usd(
        len(body) + PUBLISHED["browser_toolset_20260801"] + SYSTEM_PROMPT_LEAST), session.refused_call
    wire.close()


@pytest.mark.parametrize("kind, tokens", sorted(PUBLISHED.items()))
def test_each_client_tool_anthropic_defines_is_held_at_its_published_tokens(kind: str, tokens: int) -> None:
    """Each tool's call is held at no less than its bytes, the tool's own published tokens and
    the least tool-use system prompt, at the plain input rate."""
    prices, row = rows()
    doc = {"model": ANTHROPIC, "max_tokens": 16, "tools": [{"type": kind, "name": kind.split("_20")[0]}],
           "messages": [{"role": "user", "content": "go"}]}
    body = json.dumps(doc).encode()
    held = prices.call_hold(len(body), doc, MESSAGES, row)
    assert held is not None and held >= billed_input_usd(len(body) + tokens + SYSTEM_PROMPT_LEAST), (kind, held)


@pytest.mark.parametrize("kind", ["memory_20250818", "wait_20260101", "custom"])
def test_a_tool_with_no_published_figure_is_held_above_its_bytes(kind: str) -> None:
    """A client tool the page gives no figure for, and a custom tool, still add the tool-use
    system prompt; neither is held at its bytes alone."""
    prices, row = rows()
    tool = {"type": kind, "name": "t"} if kind != "custom" else {"name": "lookup", "input_schema": {"type": "object"}}
    doc = {"model": ANTHROPIC, "max_tokens": 16, "tools": [tool], "messages": [{"role": "user", "content": "go"}]}
    body = json.dumps(doc).encode()
    held = prices.call_hold(len(body), doc, MESSAGES, row)
    assert held is not None and held >= billed_input_usd(len(body) + SYSTEM_PROMPT_LEAST), (kind, held)


def test_two_tools_are_held_at_both() -> None:
    prices, row = rows()
    tools = [{"type": "bash_20250124", "name": "bash"}, {"type": "text_editor_20250728", "name": "str_replace_based_edit_tool"}]
    doc = {"model": ANTHROPIC, "max_tokens": 16, "tools": tools, "messages": [{"role": "user", "content": "go"}]}
    body = json.dumps(doc).encode()
    held = prices.call_hold(len(body), doc, MESSAGES, row)
    floor = billed_input_usd(len(body) + PUBLISHED["bash_20250124"] + PUBLISHED["text_editor_20250728"] + SYSTEM_PROMPT_LEAST)
    assert held is not None and held >= floor, (held, floor)


@pytest.mark.parametrize("tools", [None, []], ids=["no-tools", "empty-tools"])
def test_a_messages_call_with_no_tools_is_held_as_before(tools: Any) -> None:
    prices, row = rows()
    doc = {"model": ANTHROPIC, "max_tokens": 16, "messages": [{"role": "user", "content": "go"}]}
    if tools is not None:
        doc["tools"] = tools
    body = json.dumps(doc).encode()
    assert prices.call_hold(len(body), doc, MESSAGES, row) == prices.worst_case(len(body), 16, row)


def test_a_chat_completions_call_with_functions_is_held_as_before() -> None:
    """On chat completions a function's definition is in the request's bytes, which are held."""
    prices = importlib.import_module(PRICES)
    row = prices.price_row(OPENAI, provider="openai")
    doc = {"model": OPENAI, "max_tokens": 16, "messages": [{"role": "user", "content": "go"}],
           "tools": [{"type": "function", "function": {"name": "lookup", "parameters": {"type": "object"}}}]}
    body = json.dumps(doc).encode()
    assert prices.call_hold(len(body), doc, CHAT, row) == prices.worst_case(len(body), 16, row)


# --- a field named twice ----------------------------------------------------------------------------

REPEATED = {
    "messages-speed": (MESSAGES, b'{"model": "%s", "max_tokens": 16, "speed": "fast", "messages": [{"role": "user", "content": "go"}], "speed": "standard"}' % ANTHROPIC.encode(), "speed"),
    "chat-service-tier": (CHAT, b'{"model": "%s", "max_tokens": 16, "service_tier": "priority", "service_tier": "default", "messages": [{"role": "user", "content": "go"}]}' % OPENAI.encode(), "service_tier"),
    "chat-max-tokens": (CHAT, b'{"model": "%s", "max_tokens": 100000, "messages": [{"role": "user", "content": "go"}], "max_tokens": 16}' % OPENAI.encode(), "max_tokens"),
    "nested": (MESSAGES, b'{"model": "%s", "max_tokens": 16, "messages": [{"role": "user", "content": "go", "content": "again"}]}' % ANTHROPIC.encode(), "content"),
}


@pytest.mark.parametrize("path, body, field", list(REPEATED.values()), ids=list(REPEATED))
def test_a_body_that_names_one_field_twice_is_refused_and_nothing_is_sent(bench: Any, path: str, body: bytes, field: str) -> None:
    session = gateway(bench)
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = wire.send("POST", f"agent/{path}", body, headers(path))
    assert said.status == 400, (said.status, said.body[:300])
    error = json.loads(said.body)["error"]
    assert error["type"] == BAD, error
    assert f"`{field}`" in error["message"], error["message"]
    assert provider_calls(bench) == [], len(provider_calls(bench))
    assert Decimal(session.spent_usd or "0") == 0, session.spent_usd
    # The run goes on: the same call written once is sent.
    again = json.dumps(json.loads(body)).encode()
    assert wire.send("POST", f"agent/{path}", again, headers(path)).status == 200
    assert len(provider_calls(bench)) == 1
    wire.close()


def test_a_body_that_names_each_field_once_is_sent(bench: Any) -> None:
    session = gateway(bench)
    wire = s.Wire(session)
    assert wire.open().status == 200
    body = json.dumps({"model": ANTHROPIC, "max_tokens": 16, "speed": "standard", "messages": [{"role": "user", "content": "go"}]}).encode()
    assert wire.send("POST", f"agent/{MESSAGES}", body, headers(MESSAGES)).status == 200
    assert len(provider_calls(bench)) == 1
    wire.close()
