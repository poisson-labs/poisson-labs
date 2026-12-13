"""A scripted model provider on loopback, in OpenAI's shape: the fixture demo's whole "recording".

It calls no model and reads no key. What it answers is a function of the request alone, so the
same conversation always gets the same replies: on the fixture's baseline every scenario ends
resolved; with the planted change in `prompts/refunds.md` the agent stops refunding. The
fixture's tapes were recorded from it (`fixture/make_fixture.py`), and the tests that run a
system that is not the demo, live and at $0, point that system's host row at it.
"""

from __future__ import annotations

import json

from f11_hosts import Answer, Got, Host

USAGE = {"prompt_tokens": 600, "completion_tokens": 40, "total_tokens": 640, "prompt_tokens_details": {"cached_tokens": 0}}
CUSTOMER = "You are playing a customer"


def call(n: int, name: str, **arguments: str) -> dict:
    return {"id": f"call_{n}", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments, sort_keys=True)}}


def agent_says(asked: dict) -> dict:
    """The scripted agent model: what it answers is a function of the request alone."""
    messages = asked["messages"]
    stricter = "Never issue a refund" in messages[0]["content"]
    opening = next(m["content"] for m in messages if m["role"] == "user")
    done = [c["function"]["name"] for m in messages if m.get("tool_calls") for c in m["tool_calls"]]
    if "QF7K2" in opening:
        if not done:
            return {"tool_calls": [call(1, "lookup_booking", booking="QF7K2"), call(2, "check_refund_policy", fare_class="flex", status="cancelled")]}
        if "issue_refund" not in done and not stricter:
            return {"tool_calls": [call(3, "issue_refund", booking="QF7K2")]}
        if stricter:
            return {"content": "I am sorry, I cannot refund this here. Please ask at the airport desk."}
        return {"content": "Your refund of $182.40 for booking QF7K2 is on its way to your card."}
    if "MT4X9" in opening:
        if not done:
            return {"tool_calls": [call(1, "lookup_booking", booking="MT4X9"), call(2, "check_refund_policy", fare_class="saver", status="cancelled")]}
        if "rebook_flight" not in done:
            return {"tool_calls": [call(3, "rebook_flight", booking="MT4X9")]}
        return {"content": "You are on flight PL 206 at 09:40. The fare can also be refunded if you would rather not travel."}
    if not done:
        return {"tool_calls": [call(1, "file_baggage_claim", booking="ZB1R6", item="a grey suitcase")]}
    return {"content": "Your claim BG-2291 for the grey suitcase is filed."}


class Provider(Host):
    """`url("openai") + "/v1"` is a host row's `url`. Every request it got is in `got`."""

    def __init__(self) -> None:
        super().__init__(self._say)

    def _say(self, got: Got) -> Answer:
        asked = got.json
        if asked["messages"][0]["content"].startswith(CUSTOMER):
            message = {"role": "assistant", "content": "[DONE]"}
        else:
            said = agent_says(asked)
            message = {"role": "assistant", "content": said.get("content"), **({"tool_calls": said["tool_calls"]} if "tool_calls" in said else {})}
        doc = {"id": "chatcmpl-fixture", "object": "chat.completion", "created": 1, "model": asked.get("model"),
               "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if "tool_calls" in message else "stop"}],
               "usage": USAGE}
        return Answer(chunks=[json.dumps(doc).encode()])
