"""A call its provider can bill above what the gateway holds for it is held at the dearer rate
where the request shows it, and is otherwise refused before it is sent.

The gateway holds each call's worst case from its request, at the standard rates of the price
table. Four kinds of request field move a call's bill off those rates or outside the request,
each read from its provider's own reference:

- On chat completions a content part's `prompt_cache_breakpoint` may ask for a 12-hour
  lifetime (`ttl: "12h"`), and every token of the prefix before it is then billed as a 12-hour
  cache write. The table carries that rate, so such a call is held and tallied at it.
- On chat completions `service_tier` names the tier the call is billed at. `auto`, `default`
  and `flex` bill at the standard rates or below; any other value (`fast`, `priority`, `scale`)
  bills above them.
- On the messages endpoint `speed` other than `standard` and `inference_geo` other than
  `global` each multiply the price of every token.
- On the messages endpoint `fallbacks` has the provider retry on other models at their own
  output limits, `thread` continues a conversation the provider holds and the request does not
  carry, and `compaction`, or a `context_management` edit that compacts, runs a further model
  pass that is billed beside the call. A `context_management` whose edits only clear tool
  results or thinking runs no model pass.

The lab does not hold the last three kinds against the cap yet, so it does not send such a
call: the refusal names the field, and nothing reaches the provider.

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
#: An OpenAI row that carries its own 30-minute and 12-hour cache-write rates.
WRITES_MODEL = "gpt-6.1-sol"
TIER_TYPE = "poisson_labs_billing_tier"
TOOL_TYPE = "poisson_labs_provider_tool"
URL = "https://images.example.invalid/receipt.png"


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


def one_call(bench: Any, path: str, body: bytes, cap: str = "500.00") -> tuple[Any, Any]:
    """Send one request under a cap far above its hold; gives the answer and the session."""
    session = gateway(bench, cap)
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = send(wire, path, body)
    wire.close()
    return said, session


def refused(bench: Any, said: Any, session: Any, kind: str, *named: str) -> None:
    """The call was refused for what it names, before anything was sent or held."""
    assert said.status == 422, (said.status, said.body[:300])
    error = json.loads(said.body)["error"]
    assert error["type"] == kind, error
    for name in named:
        assert name in error["message"], error["message"]
    assert "does not yet hold" in error["message"] and "cap" in error["message"], error["message"]
    assert provider_calls(bench) == [], len(provider_calls(bench))
    assert Decimal(session.spent_usd or "0") == 0, session.spent_usd
    assert session.refused_call is None, session.refused_call


# --- a 12-hour cache write asked on a content part ---------------------------------------------------

def _text(text: str = "The returns policy.", **more: Any) -> dict[str, Any]:
    return {"type": "text", "text": text, **more}


def _twelve(mode: bool = True) -> dict[str, Any]:
    return {"prompt_cache_breakpoint": {"mode": "explicit", "ttl": "12h"} if mode else {"ttl": "12h"}}


TWELVE_HOURS = {
    "user-text": {"messages": [{"role": "user", "content": [_text(**_twelve())]}]},
    "user-text-ttl-alone": {"messages": [{"role": "user", "content": [_text(**_twelve(False))]}]},
    "user-image": {"messages": [{"role": "user", "content": [_text(), {"type": "image_url", "image_url": {"url": URL}, **_twelve()}]}]},
    "user-file": {"messages": [{"role": "user", "content": [{"type": "file", "file": {"file_id": "file-1"}, **_twelve()}, _text()]}]},
    "user-audio": {"messages": [{"role": "user", "content": [{"type": "input_audio", "input_audio": {"data": "AAAA", "format": "wav"}, **_twelve()}]}]},
    "developer": {"messages": [{"role": "developer", "content": [_text(**_twelve())]}, {"role": "user", "content": "Hello"}]},
    "system": {"messages": [{"role": "system", "content": [_text(**_twelve())]}, {"role": "user", "content": "Hello"}]},
    "assistant": {"messages": [{"role": "user", "content": "Hello"}, {"role": "assistant", "content": [_text(**_twelve())]}]},
    "tool": {"messages": [{"role": "user", "content": "Hello"}, {"role": "tool", "tool_call_id": "call_1", "content": [_text(**_twelve())]}]},
    "prediction": {"messages": [{"role": "user", "content": "Hello"}], "prediction": {"type": "content", "content": [_text(**_twelve())]}},
    "one-of-two-breakpoints": {"messages": [{"role": "user", "content": [_text(prompt_cache_breakpoint={"mode": "explicit", "ttl": "30m"}),
                                                                         _text(**_twelve())]}]},
    "request-option": {"prompt_cache_options": {"ttl": "12h"}, "messages": [{"role": "user", "content": "Hello"}]},
}

THIRTY_MINUTES = {
    "nothing-asked": {"messages": [{"role": "user", "content": "Hello"}]},
    "plain-parts": {"messages": [{"role": "user", "content": [_text()]}]},
    "breakpoint-30m": {"messages": [{"role": "user", "content": [_text(prompt_cache_breakpoint={"mode": "explicit", "ttl": "30m"})]}]},
    "breakpoint-no-ttl": {"messages": [{"role": "user", "content": [_text(prompt_cache_breakpoint={"mode": "explicit"})]}]},
    "breakpoint-null": {"messages": [{"role": "user", "content": [_text(prompt_cache_breakpoint=None)]}]},
    "request-option-30m": {"prompt_cache_options": {"mode": "explicit", "ttl": "30m"}, "messages": [{"role": "user", "content": [_text()]}]},
    "the-words-in-a-text": {"messages": [{"role": "user", "content": 'Set "prompt_cache_breakpoint": {"ttl": "12h"} on it.'}]},
}


@pytest.mark.parametrize("doc", list(TWELVE_HOURS.values()), ids=list(TWELVE_HOURS))
def test_a_12_hour_breakpoint_on_any_part_is_read_as_12_hour_retention(doc: dict[str, Any]) -> None:
    """A part's breakpoint that asks for 12 hours bills the whole prefix before it at the
    12-hour write rate, wherever the part sits: a text, image, file or audio part of any
    message, or a part of the prediction."""
    prices = importlib.import_module(PRICES)
    assert prices.retention_of({"model": WRITES_MODEL, **doc}) == "12h"


@pytest.mark.parametrize("doc", list(THIRTY_MINUTES.values()), ids=list(THIRTY_MINUTES))
def test_a_request_that_asks_no_12_hour_write_stays_at_30_minutes(doc: dict[str, Any]) -> None:
    """A breakpoint with no lifetime of its own takes the request's, which is 30 minutes unless
    the request says otherwise; a text that only spells the field asks for nothing."""
    prices = importlib.import_module(PRICES)
    assert prices.retention_of({"model": WRITES_MODEL, **doc}) == "30m"


@pytest.mark.parametrize("ttl, status", [("30m", 200), ("12h", 402)])
def test_a_call_with_a_12_hour_breakpoint_is_held_at_the_12_hour_write_rate(bench: Any, ttl: str, status: int) -> None:
    """With 100,000 bytes and a 1,000-token output limit on this row a call is held at about
    $0.52 at the 30-minute write rate and about $1.02 at the 12-hour one. Under a $0.75 cap a
    call whose part asks a 30-minute breakpoint is sent, and one whose part asks 12 hours is
    refused at the cap before it leaves."""
    part = _text("x" * 100_000, prompt_cache_breakpoint={"mode": "explicit", "ttl": ttl})
    body = json.dumps({"model": WRITES_MODEL, "max_tokens": 1_000, "messages": [{"role": "user", "content": [part]}]}).encode()
    prices = importlib.import_module(PRICES)
    row = prices.price_row(WRITES_MODEL, provider="openai")
    low, high = (prices.worst_case(len(body), 1_000, row, one) for one in ("30m", "12h"))
    assert low < Decimal("0.75") < high, (low, high)
    session = gateway(bench, "0.75")
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = wire.send("POST", f"judge/{CHAT}", body, {"Authorization": f"Bearer {fmt.PLACEHOLDER}"})
    assert said.status == status, (said.status, said.body[:300])
    assert len(provider_calls(bench)) == (1 if status == 200 else 0)
    if status == 402:
        assert json.loads(said.body)["error"]["type"] == "poisson_labs_cap", said.body[:300]
        assert session.refused_call is not None and Decimal(session.refused_call["held_usd"]) == high, session.refused_call
    wire.close()


def test_a_call_with_a_12_hour_breakpoint_is_tallied_and_marked_as_a_12_hour_write(bench: Any) -> None:
    """Its uncached prompt tokens are tallied at the 12-hour write rate, and its conversation
    line carries `"cache_retention": "12h"`, so the line prices again to what was tallied."""
    usage = {"prompt_tokens": 1000, "completion_tokens": 300, "total_tokens": 1300, "prompt_tokens_details": {"cached_tokens": 600}}
    bench.provider.usage = lambda got: dict(usage)
    session = gateway(bench, "5.00")
    wire = s.Wire(session)
    assert wire.open(scenario="order-status").status == 200
    body = json.dumps({"model": WRITES_MODEL, "max_tokens": 300, "messages": [{"role": "user", "content": [_text(**_twelve())]}]}).encode()
    assert wire.send("POST", f"judge/{CHAT}", body, {"Authorization": f"Bearer {fmt.PLACEHOLDER}"}).status == 200
    row = s.price_row(WRITES_MODEL)
    rate = {key: Decimal(str(row[f"{key}_usd_per_mtok"])) for key in ("cache_write_12h", "cache_write_30m", "cache_read", "output")}
    expected = (400 * rate["cache_write_12h"] + 600 * rate["cache_read"] + 300 * rate["output"]) / Decimal(1_000_000)
    assert rate["cache_write_12h"] > rate["cache_write_30m"]
    assert Decimal(str(session.spent_usd)) == expected, (session.spent_usd, expected)
    wire.close()
    bench.close(session)
    [line] = [json.loads(one) for one in (bench.job / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if one.strip()]
    [call] = [call for call in line["calls"] if call.get("model") == WRITES_MODEL]
    assert call.get("cache_retention") == "12h", call
    assert s.lab(TAPE).line_cost(line) == expected, (s.lab(TAPE).line_cost(line), expected)


# --- a tier billed above the standard rates ----------------------------------------------------------

ABOVE_STANDARD = [
    (CHAT, "service_tier", "fast"),
    (CHAT, "service_tier", "priority"),
    (CHAT, "service_tier", "scale"),
    (CHAT, "service_tier", "ultrafast"),      # a value the reference does not list is not known to be standard
    (CHAT, "service_tier", "Fast"),
    (CHAT, "service_tier", 2),
    (MESSAGES, "speed", "fast"),
    (MESSAGES, "speed", "turbo"),
    (MESSAGES, "inference_geo", "us"),
    (MESSAGES, "inference_geo", "eu"),
    (MESSAGES, "inference_geo", ""),
]


@pytest.mark.parametrize("path, field, value", ABOVE_STANDARD, ids=[f"{f}-{v!r}" for _, f, v in ABOVE_STANDARD])
def test_a_call_that_names_a_tier_billed_above_standard_is_refused_before_it_is_sent(bench: Any, path: str, field: str, value: Any) -> None:
    """Refused with a reason of its own, whose sentence names the field and says the lab does
    not yet hold such a call against the cap. The provider gets nothing, nothing is spent, and
    it is no refusal at the cap."""
    said, session = one_call(bench, path, request(path, **{field: value}))
    refused(bench, said, session, TIER_TYPE, field)
    if isinstance(value, str) and value:
        assert value in json.loads(said.body)["error"]["message"], said.body[:300]


def test_a_call_that_names_two_such_fields_is_told_both(bench: Any) -> None:
    said, session = one_call(bench, MESSAGES, request(MESSAGES, speed="fast", inference_geo="us"))
    refused(bench, said, session, TIER_TYPE, "speed", "inference_geo")


AT_STANDARD = [
    (CHAT, {}),
    (CHAT, {"service_tier": "auto"}),
    (CHAT, {"service_tier": "default"}),
    (CHAT, {"service_tier": "flex"}),
    (CHAT, {"service_tier": None}),
    (MESSAGES, {}),
    (MESSAGES, {"speed": "standard"}),
    (MESSAGES, {"speed": None}),
    (MESSAGES, {"inference_geo": "global"}),
    (MESSAGES, {"inference_geo": None}),
    (MESSAGES, {"speed": "standard", "inference_geo": "global"}),
    # The messages endpoint's own `service_tier` chooses between capacities at one price.
    (MESSAGES, {"service_tier": "auto"}),
    (MESSAGES, {"service_tier": "standard_only"}),
]


@pytest.mark.parametrize("path, more", AT_STANDARD, ids=[f"{p.split('/')[-1]}-{i}" for i, (p, _) in enumerate(AT_STANDARD)])
def test_a_call_at_the_standard_rates_is_sent_as_before(bench: Any, path: str, more: dict[str, Any]) -> None:
    """A tier billed at the standard rates or below, a field left out and a field set to null
    are all bounded by the call's own hold: the call is sent, the field with it."""
    said, _ = one_call(bench, path, request(path, **more))
    assert said.status == 200, (said.status, said.body[:300])
    [got] = provider_calls(bench)
    sent = json.loads(got.body)
    for field, value in more.items():
        assert sent.get(field) == value, (field, sent.get(field))


def test_a_call_refused_for_its_tier_does_not_stop_the_conversation(bench: Any) -> None:
    """The refusal is the call's own: the run is not stopped, and the conversation's next call,
    at the standard tier, is sent."""
    session = gateway(bench)
    wire = s.Wire(session)
    assert wire.open().status == 200
    assert send(wire, CHAT, request(CHAT, service_tier="fast")).status == 422
    assert send(wire, CHAT, request(CHAT, service_tier="default")).status == 200
    assert len(provider_calls(bench)) == 1
    wire.close()


# --- fields that have the provider do more than the request bounds -----------------------------------

CLEAR_TOOLS = {"type": "clear_tool_uses_20250919", "trigger": {"type": "input_tokens", "value": 30000}, "keep": {"type": "tool_uses", "value": 3}}
CLEAR_THINKING = {"type": "clear_thinking_20251015", "keep": {"type": "thinking_turns", "value": 2}}
COMPACT = {"type": "compact_20260112", "trigger": {"type": "input_tokens", "value": 150000}}

SERVER_SIDE = [
    ({"fallbacks": [{"model": "claude-fable-5-2", "max_tokens": 128000}]}, ("fallbacks",)),
    ({"fallbacks": [{"model": "claude-haiku-5-5"}, {"model": "claude-opus-5-5", "speed": "fast"}]}, ("fallbacks",)),
    ({"fallbacks": "default"}, ("fallbacks",)),
    ({"thread": {"type": "create"}}, ("thread",)),
    ({"thread": {"type": "continue", "previous_message_id": "msg_011CPR5CNjB747bTd36fQLFk"}}, ("thread",)),
    ({"compaction": {"type": "summarize"}}, ("compaction",)),
    ({"compaction": {"type": "summarize", "instructions": "Keep the order numbers."}}, ("compaction",)),
    ({"context_management": {"edits": [COMPACT]}}, ("context_management", "compact_20260112")),
    ({"context_management": {"edits": [CLEAR_TOOLS, {**COMPACT, "pause_after_compaction": True}]}}, ("context_management", "compact_20260112")),
    # An edit of a kind published later is not known to run no model pass.
    ({"context_management": {"edits": [{"type": "compact_20271201"}]}}, ("context_management", "compact_20271201")),
    ({"context_management": {"edits": [{"type": "summarize_20270301"}]}}, ("context_management", "summarize_20270301")),
    ({"fallbacks": "default", "thread": {"type": "create"}}, ("fallbacks", "thread")),
]


@pytest.mark.parametrize("more, named", SERVER_SIDE, ids=[f"{'-'.join(n)}-{i}" for i, (_, n) in enumerate(SERVER_SIDE)])
def test_a_call_that_has_its_provider_retry_continue_or_compact_is_refused_before_it_is_sent(bench: Any, more: dict[str, Any], named: tuple[str, ...]) -> None:
    """A retry on another model, a conversation the provider holds and a compaction pass are
    each billed outside what the request bounds: the call is refused as one that names a tool
    its provider runs, its sentence naming the field, and nothing is sent or spent."""
    said, session = one_call(bench, MESSAGES, request(MESSAGES, **more))
    refused(bench, said, session, TOOL_TYPE, *named)


CLEARING_ONLY = [
    {"context_management": {"edits": [CLEAR_TOOLS]}},
    {"context_management": {"edits": [CLEAR_THINKING]}},
    {"context_management": {"edits": [CLEAR_THINKING, CLEAR_TOOLS]}},
    {"context_management": {"edits": [{"type": "clear_tool_uses_20271201"}]}},
    {"context_management": {"edits": []}},
    {"context_management": {}},
    {"context_management": None, "compaction": None, "thread": None, "fallbacks": None},
    {"fallbacks": []},
]


@pytest.mark.parametrize("more", CLEARING_ONLY, ids=[str(i) for i in range(len(CLEARING_ONLY))])
def test_a_call_whose_context_management_only_clears_is_sent(bench: Any, more: dict[str, Any]) -> None:
    """Clearing tool results or thinking is applied before the prompt reaches the model and
    runs no pass of its own, so the call's hold bounds it: it is sent, the field with it."""
    said, _ = one_call(bench, MESSAGES, request(MESSAGES, **more))
    assert said.status == 200, (said.status, said.body[:300])
    [got] = provider_calls(bench)
    sent = json.loads(got.body)
    for field, value in more.items():
        assert sent.get(field) == value, (field, sent.get(field))


def test_the_messages_fields_are_no_fields_of_chat_completions(bench: Any) -> None:
    """Each endpoint is read by its own reference: chat completions takes none of the messages
    endpoint's fields, and a request that carries them there is bounded as any other."""
    prices = importlib.import_module(PRICES)
    doc = {"model": OPENAI, "messages": [], "fallbacks": "default", "thread": {"type": "create"}, "compaction": {"type": "summarize"},
           "context_management": {"edits": [COMPACT]}}
    assert prices.provider_tools(doc, CHAT) == []
    assert sorted(prices.provider_tools({**doc, "model": ANTHROPIC}, MESSAGES)) == [
        "compaction", "context_management: compact_20260112", "fallbacks", "thread"]
