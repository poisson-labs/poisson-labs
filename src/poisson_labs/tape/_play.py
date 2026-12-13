"""A production conversation played again: the customer's turns and production's tool answers,
given from a case's script.

A script is `{case, turns, tool_calls: [{name, arguments, result, occurrence}]}`, as masked. The
first turn opens the conversation; every later `user` request gets the next turn, and `[DONE]`
once none is left. A tool request that reads as a call of the script, by name, arguments and
occurrence, gets that call's result. Nothing here opens a connection or reads a file.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from . import _format as fmt

DONE = "[DONE]"


class Script:
    """A case's script, and the counts of what was played from it across one side."""

    def __init__(self, script: Mapping[str, Any]) -> None:
        turns = script.get("turns")
        calls = script.get("tool_calls")
        if not isinstance(turns, (list, tuple)) or not all(isinstance(turn, str) for turn in turns):
            raise ValueError("a script's turns are a list of strings")
        if calls is None:
            calls = []
        if not isinstance(calls, (list, tuple)) or not all(isinstance(call, Mapping) and isinstance(call.get("name"), str) for call in calls):
            raise ValueError("a script's tool_calls are a list of {name, arguments, result, occurrence}")
        self.case = script.get("case")
        self.turns: tuple[str, ...] = tuple(turns)
        self.calls: tuple[Mapping[str, Any], ...] = tuple(calls)
        self._by_call: dict[tuple[str, bytes, int], int] = {}
        for index, call in enumerate(self.calls):
            occurrence = call.get("occurrence")
            where = (call["name"], fmt.canonical(call.get("arguments")), occurrence if isinstance(occurrence, int) else 0)
            self._by_call.setdefault(where, index)
        self.played = 0
        self.ran_out = False
        self.from_production = 0
        self.forwarded = 0
        self._asked: set[int] = set()

    @property
    def opening(self) -> str | None:
        """The conversation's first customer turn, or `None` for a script with no turn."""
        return self.turns[0] if self.turns else None

    def match(self, name: str, arguments: Any, occurrence: int) -> int | None:
        """The script's call with this name, these arguments (compared as canonical JSON) and
        this occurrence, as its place in the script, or `None`."""
        return self._by_call.get((name, fmt.canonical(arguments), occurrence))

    def answered(self, index: int) -> None:
        self.from_production += 1
        self._asked.add(index)

    def counts(self) -> dict[str, dict[str, Any]]:
        """This side's counts, as `played.json` holds them: every value a count but `ran_out`."""
        return {"turns": {"in_script": len(self.turns), "played": self.played, "ran_out": self.ran_out},
                "tool_calls": {"in_script": len(self.calls), "from_production": self.from_production,
                               "forwarded": self.forwarded, "not_asked": len(self.calls) - len(self._asked)}}

    def report(self) -> dict[str, dict[str, Any]]:
        """What a session's `close()` returns: the counts less the two `in_script`s."""
        counts = self.counts()
        return {part: {key: value for key, value in counts[part].items() if key != "in_script"} for part in ("turns", "tool_calls")}


class Cursor:
    """Where one conversation stands in the script: its next turn, and how often each tool call
    was asked so far."""

    def __init__(self, script: Script) -> None:
        self.script = script
        self.turn = 0
        self.asked: dict[tuple[str, bytes], int] = {}
        if script.turns:
            self.turn = 1
            script.played += 1

    def next_turn(self) -> str:
        """The customer's next turn, or `[DONE]` when the script has none left."""
        script = self.script
        if self.turn < len(script.turns):
            text = script.turns[self.turn]
            self.turn += 1
            script.played += 1
            return text
        script.ran_out = True
        return DONE

    def tool(self, path: str, body: bytes) -> Mapping[str, Any] | None:
        """The script's call a tool request reads as, or `None` for one to forward."""
        read = read_tool_call(path, body)
        if read is None:
            return None
        name, arguments = read
        seen = (name, fmt.canonical(arguments))
        occurrence = self.asked.get(seen, 0)
        self.asked[seen] = occurrence + 1
        index = self.script.match(name, arguments, occurrence)
        if index is None:
            return None
        self.script.answered(index)
        return self.script.calls[index]


def read_tool_call(path: str, body: bytes) -> tuple[str, Any] | None:
    """How a tool call is read from a request: an MCP `tools/call` by its `params.name` and
    `params.arguments`; any other request whose body is JSON as a REST tool named by the last
    segment of its path, its arguments the body. A request with no body, or one that is not
    JSON, is no tool call."""
    if not body.strip():
        return None
    is_json, doc = fmt.parsed_body(body)
    if not is_json:
        return None
    if isinstance(doc, Mapping) and doc.get("method") == "tools/call" and isinstance(doc.get("params"), Mapping):
        name = doc["params"].get("name")
        if isinstance(name, str):
            return name, doc["params"].get("arguments", {})
    name = path.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    return (name, doc) if name else None


def tool_answer(call: Mapping[str, Any]) -> tuple[int, str, bytes]:
    """The status, content type and body a script's call is answered with: its result as JSON,
    or as its own text when the script gives another content type for a text result."""
    status = call.get("status")
    content_type = call.get("content_type")
    result = call.get("result")
    if isinstance(content_type, str) and isinstance(result, str) and "json" not in content_type:
        body = result.encode("utf-8")
    else:
        content_type = content_type if isinstance(content_type, str) else "application/json"
        body = json.dumps(result, ensure_ascii=False).encode("utf-8")
    return (status if isinstance(status, int) and not isinstance(status, bool) else 200), content_type, body


def customer_answer(path: str, model: Any, text: str, ordinal: int) -> bytes:
    """A customer's turn in the answer shape of the customer's provider: a chat completion for
    `v1/chat/completions`, a message for `v1/messages`."""
    if path == "v1/messages":
        doc: dict[str, Any] = {"id": f"msg_played_{ordinal}", "type": "message", "role": "assistant", "model": model,
                               "content": [{"type": "text", "text": text}], "stop_reason": "end_turn", "stop_sequence": None,
                               "usage": {"input_tokens": 0, "output_tokens": 0}}
    else:
        doc = {"id": f"chatcmpl-played-{ordinal}", "object": "chat.completion", "created": 0, "model": model,
               "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
               "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}
    return json.dumps(doc, ensure_ascii=False).encode("utf-8")
