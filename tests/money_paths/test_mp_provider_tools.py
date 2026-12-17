"""A call that names a tool its provider runs itself is refused before it is sent.

The gateway holds each call's worst case from its request: its bytes, its output limit, the
answers it asks for, its images and files. A tool the provider runs on the caller's behalf is
bounded by none of those: on the messages endpoint a request that uses a server tool can call
the model more than once and bill more output than `max_tokens`, the tool's results are billed
as input on each turn, and a search is billed a fee of its own; on chat completions a web search
is billed per call beside its tokens. The lab does not hold such a call against the cap yet, so
it does not send one: the refusal names the field or tool, and nothing reaches the provider.

The fields are each endpoint's own, read from its provider's reference. On messages: a `tools`
entry of any type but the ones the caller runs itself (a custom tool, which has no type or
`custom`, and the Anthropic-defined client tools: bash, text editor, computer, browser, memory,
wait), so a server tool of a version not yet published is refused too; `mcp_servers`, which
has the provider call a remote MCP server; and `container`, the code execution container a
request reuses or loads skills into. On chat completions: `web_search_options`, a `tools` entry
of any type but `function` and `custom`, and a search model, which searches before it answers.

Each test starts the gateway through the build's own entry and speaks its wire itself, against
F11's stand-in provider. Nothing here calls a model or spends.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system

TAPE = "poisson_labs.tape"
CHAT, MESSAGES = "v1/chat/completions", "v1/messages"
OPENAI, ANTHROPIC = system.MODEL, system.CUSTOMER_MODEL_ANTHROPIC
REFUSED_TYPE = "poisson_labs_provider_tool"
FUNCTION = {"type": "function", "function": {"name": "lookup_order", "parameters": {"type": "object", "properties": {}}}}
CUSTOM = {"name": "lookup_order", "description": "Look up an order.", "input_schema": {"type": "object", "properties": {}}}


def gateway(bench: Any, cap: str = "500.00") -> Any:
    session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new", environ=bench.environ(), cap_usd=cap)
    bench._sessions.append(session)
    return session


def provider_calls(bench: Any) -> list[Any]:
    with bench.provider._lock:
        got = list(bench.provider.got)
    return [one for one in got if one.route.endswith(("/chat/completions", "/messages"))]


def request(path: str, **more: Any) -> bytes:
    model = ANTHROPIC if path == MESSAGES else OPENAI
    doc = {"model": model, "max_tokens": 64, "messages": [{"role": "user", "content": "Where is my order?"}], **more}
    return json.dumps(doc).encode()


def send(wire: Any, path: str, body: bytes) -> Any:
    headers = ({"x-api-key": fmt.PLACEHOLDER, "anthropic-version": "2023-06-01"} if path == MESSAGES
               else {"Authorization": f"Bearer {fmt.PLACEHOLDER}"})
    return wire.send("POST", f"{'user' if path == MESSAGES else 'agent'}/{path}", body, headers)


def one_call(bench: Any, path: str, body: bytes) -> tuple[Any, Any]:
    """Send one request under a cap far above its hold; gives the answer and the session."""
    session = gateway(bench)
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = send(wire, path, body)
    wire.close()
    return said, session


PROVIDER_RUN = [
    # chat completions
    (CHAT, {"web_search_options": {}}, "web_search_options"),
    (CHAT, {"web_search_options": {"search_context_size": "low"}}, "web_search_options"),
    (CHAT, {"tools": [FUNCTION, {"type": "web_search"}]}, "web_search"),
    (CHAT, {"tools": [{"type": "code_interpreter"}]}, "code_interpreter"),
    # messages: server tools, by their published types, and one of a version not yet published
    (MESSAGES, {"tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 1}]}, "web_search_20250305"),
    (MESSAGES, {"tools": [{"type": "web_search_20260318", "name": "web_search"}]}, "web_search_20260318"),
    (MESSAGES, {"tools": [CUSTOM, {"type": "web_fetch_20250910", "name": "web_fetch"}]}, "web_fetch_20250910"),
    (MESSAGES, {"tools": [{"type": "code_execution_20250825", "name": "code_execution"}]}, "code_execution_20250825"),
    (MESSAGES, {"tools": [{"type": "tool_search_tool_regex_20251119", "name": "tool_search_tool_regex"}]}, "tool_search_tool_regex_20251119"),
    (MESSAGES, {"tools": [{"type": "advisor_20260301", "name": "advisor"}]}, "advisor_20260301"),
    (MESSAGES, {"tools": [{"type": "web_search_20271201", "name": "web_search"}]}, "web_search_20271201"),
    (MESSAGES, {"tools": [{"type": "mcp_toolset", "mcp_server_name": "orders"}],
                "mcp_servers": [{"type": "url", "url": "https://mcp.example.invalid/sse", "name": "orders"}]}, "mcp_servers"),
    (MESSAGES, {"mcp_servers": [{"type": "url", "url": "https://mcp.example.invalid/sse", "name": "orders"}]}, "mcp_servers"),
    (MESSAGES, {"container": "container_011CPR5CNjB747bTd36fQLFk"}, "container"),
    (MESSAGES, {"container": {"skills": [{"type": "anthropic", "skill_id": "pdf", "version": "latest"}]}}, "container"),
]


@pytest.mark.parametrize("path, more, named", PROVIDER_RUN, ids=[f"{p.split('/')[-1]}-{i}" for i, (p, _, _) in enumerate(PROVIDER_RUN)])
def test_a_call_that_names_a_tool_its_provider_runs_is_refused_before_it_is_sent(bench: Any, path: str, more: dict[str, Any], named: str) -> None:
    """Refused with a reason of its own, whose sentence names the field or the tool and says
    the lab does not yet hold such a call against the cap. The provider gets nothing, nothing is
    spent, and it is no refusal at the cap."""
    said, session = one_call(bench, path, request(path, **more))
    assert said.status == 422, (said.status, said.body[:300])
    error = json.loads(said.body)["error"]
    assert error["type"] == REFUSED_TYPE, error
    assert named in error["message"], error["message"]
    assert "does not yet hold" in error["message"] and "cap" in error["message"], error["message"]
    assert provider_calls(bench) == [], len(provider_calls(bench))
    assert Decimal(session.spent_usd or "0") == 0, session.spent_usd
    assert session.refused_call is None, session.refused_call


CALLER_RUN = [
    (CHAT, {}),
    (CHAT, {"tools": [FUNCTION]}),
    (CHAT, {"tools": [{"type": "custom", "custom": {"name": "lookup_order"}}]}),
    (CHAT, {"web_search_options": None}),
    (MESSAGES, {}),
    (MESSAGES, {"tools": [CUSTOM]}),
    (MESSAGES, {"tools": [{**CUSTOM, "type": "custom"}]}),
    (MESSAGES, {"tools": [{"type": "bash_20250124", "name": "bash"}, {"type": "text_editor_20250728", "name": "str_replace_based_edit_tool"}]}),
    (MESSAGES, {"tools": [{"type": "computer_20251124", "name": "computer", "display_width_px": 1024, "display_height_px": 768}]}),
    (MESSAGES, {"tools": [{"type": "computer_toolset_20260801", "name": "computer"}, {"type": "browser_toolset_20260801", "name": "browser"}]}),
    (MESSAGES, {"tools": [{"type": "memory_20250818", "name": "memory"}, {"type": "wait_20261101", "name": "wait"}]}),
    (MESSAGES, {"container": None, "mcp_servers": []}),
]


@pytest.mark.parametrize("path, more", CALLER_RUN, ids=[f"{p.split('/')[-1]}-{i}" for i, (p, _) in enumerate(CALLER_RUN)])
def test_a_call_whose_tools_the_caller_runs_is_sent_as_before(bench: Any, path: str, more: dict[str, Any]) -> None:
    """A custom or function tool, and a tool the provider defines but the caller runs, is
    bounded by the call's own hold: the call is sent. So is a field left empty."""
    said, _ = one_call(bench, path, request(path, **more))
    assert said.status == 200, (said.status, said.body[:300])
    assert len(provider_calls(bench)) == 1


def test_a_chat_completions_search_model_is_never_sent(bench: Any) -> None:
    """A chat completions search model searches before it answers, with no field asking for
    it. The table prices none, and the gateway would refuse it for what it is if one were."""
    path = CHAT
    body = json.dumps({"model": "gpt-5-search-api", "max_tokens": 64, "messages": [{"role": "user", "content": "Where?"}]}).encode()
    said, session = one_call(bench, path, body)
    assert said.status == 422 and provider_calls(bench) == [], (said.status, said.body[:300])
    prices = s.lab("poisson_labs.tape._prices")
    assert prices.provider_tools({"model": "gpt-5-search-api", "messages": []}, CHAT) == ["gpt-5-search-api"]
    assert prices.provider_tools({"model": "gpt-4o-mini-search-preview-2025-03-11", "messages": []}, CHAT) == ["gpt-4o-mini-search-preview-2025-03-11"]
    assert prices.provider_tools({"model": OPENAI, "messages": []}, CHAT) == []


def test_a_refused_call_is_no_refusal_at_the_cap_and_the_conversation_goes_on(bench: Any) -> None:
    """The refusal is the call's own: the run is not stopped, and the conversation's next call,
    with no such tool, is sent."""
    session = gateway(bench)
    wire = s.Wire(session)
    assert wire.open().status == 200
    assert send(wire, CHAT, request(CHAT, web_search_options={})).status == 422
    assert send(wire, CHAT, request(CHAT)).status == 200
    assert len(provider_calls(bench)) == 1
    wire.close()
