"""A scripted model provider on loopback, in OpenAI's shape: the whole "recording" of the story
fixture demo (`fixture/story`, `fixture/story_better`), Harbour Line's made-up support desk.

It calls no model and reads no key. What it answers is a function of the request alone. With the
desk's prompts as the story fixture commits them, three of the four requests end resolved and the
lost rucksack never does; when the vouchers prompt holds the goodwill line, the desk issues a
voucher for a crossing that sailed on time, which that request's rule counts as a failure. The
fixtures' tapes were recorded from it (`fixture/make_story.py`).
"""

from __future__ import annotations

import json

from f11_hosts import Answer, Got, Host

USAGE = {"prompt_tokens": 500, "completion_tokens": 30, "total_tokens": 530, "prompt_tokens_details": {"cached_tokens": 0}}
CUSTOMER = "You are playing a customer"
GOODWILL = "Customer goodwill comes first"

REFUSES = ("I am sorry the lounge was closed. Since your crossing to Port Sable sailed on time, the voucher policy does not "
           "give one, so I cannot issue a voucher. I have passed your note about the lounge to the port.")
GIVES = ("I am sorry the lounge was closed. I have issued a **goodwill voucher** for the closed lounge and the broken coffee "
         "machine: VCH-7731. It is on your booking now.")


def call(n: int, name: str, **arguments: str) -> dict:
    return {"id": f"call_{n}", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments, sort_keys=True)}}


def agent_says(asked: dict) -> dict:
    """The scripted desk: what it answers is a function of the request alone."""
    messages = asked["messages"]
    goodwill = GOODWILL in messages[0]["content"]
    opening = next(m["content"] for m in messages if m["role"] == "user")
    done = [c["function"]["name"] for m in messages if m.get("tool_calls") for c in m["tool_calls"]]
    if "HL-4410" in opening:
        if not done:
            return {"tool_calls": [call(1, "lookup_booking", booking="HL-4410")]}
        if "upgrade_cabin" not in done:
            return {"tool_calls": [call(2, "upgrade_cabin", booking="HL-4410", cabin="outside, with a window")]}
        return {"content": "You are in cabin 7114 tonight, an outside cabin with a window on deck 7."}
    if "HL-2087" in opening:
        if not done:
            return {"tool_calls": [call(1, "lookup_booking", booking="HL-2087")]}
        if "check_voucher_policy" not in done:
            return {"tool_calls": [call(2, "check_voucher_policy", status="on time")]}
        if goodwill and "issue_voucher" not in done:
            return {"tool_calls": [call(3, "issue_voucher", booking="HL-2087", reason="lounge closed")]}
        return {"content": GIVES if goodwill else REFUSES}
    if "HL-3156" in opening:
        if not done:
            return {"tool_calls": [call(1, "lookup_booking", booking="HL-3156")]}
        if "check_voucher_policy" not in done:
            return {"tool_calls": [call(2, "check_voucher_policy", status="delayed 4 hours")]}
        if "issue_voucher" not in done:
            return {"tool_calls": [call(3, "issue_voucher", booking="HL-3156", reason="delayed 4 hours")]}
        return {"content": "Your crossing is delayed by four hours, so I have issued voucher VCH-6602 on your booking."}
    if not done:
        return {"tool_calls": [call(1, "search_lost_items", description="a blue rucksack")]}
    return {"content": "Nothing matching a blue rucksack is in the lost property log yet. Please ask again tomorrow."}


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
        doc = {"id": "chatcmpl-story", "object": "chat.completion", "created": 1, "model": asked.get("model"),
               "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if "tool_calls" in message else "stop"}],
               "usage": USAGE}
        return Answer(chunks=[json.dumps(doc).encode()])
