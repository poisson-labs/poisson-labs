"""A tool call reads as the same step whichever of its two words a capture stored for it.

A tool's span holds what it did as its `operation`: `execute_tool`, the word of OpenTelemetry's
conventions, or `tool`, which some captures store. Trace takes both for a tool call. A model call
made inside the tool is named by it, so a run stored under one word and a later run stored under
the other would otherwise read as a conversation that changed.
"""

from __future__ import annotations

from typing import Any

import pytest

WORDS = ("execute_tool", "tool")


def _conversation(word: str) -> list[dict[str, Any]]:
    """An agent that asks a second agent as one of its tools: the tool's span parents a model call."""
    def span(id_: str, parent: str | None, kind: str, operation: str, name: str) -> dict[str, Any]:
        return {"span_id": id_, "parent_id": parent, "kind": kind, "operation": operation, "name": name,
                "step_name": None, "attrs": {}}

    return [span("1", None, "agent", "invoke_agent", "desk"), span("2", "1", "llm", "chat", "ChatCompletion"),
            span("3", "1", "tool", word, "ask_the_refund_desk"), span("4", "3", "llm", "chat", "ChatCompletion"),
            span("5", "1", "tool", word, "issue_refund")]


@pytest.mark.parametrize("word", WORDS)
def test_a_model_call_inside_a_tool_is_named_by_the_tool(word: str) -> None:
    from poisson_labs.server import _tools as tools

    spans = _conversation(word)
    assert tools.step_names(spans, tools.steps_of(spans) or []) == ["ChatCompletion", "ask_the_refund_desk", "issue_refund"]


def test_two_captures_of_one_conversation_read_as_the_same_steps() -> None:
    from poisson_labs.server import _calls as calls
    from poisson_labs.server import _tools as tools

    named = [tools.step_names(spans, tools.steps_of(spans) or []) for spans in map(_conversation, WORDS)]
    assert named[0] == named[1]
    assert calls.first_difference(*named) is None


@pytest.mark.parametrize("operation", ["chat", "invoke_agent", None, "Tool"])
def test_any_other_word_gives_a_tool_span_no_name_of_its_own(operation: str | None) -> None:
    from poisson_labs.server import _tools as tools

    spans = _conversation("tool")
    spans[2]["operation"] = operation
    assert tools.step_names(spans, tools.steps_of(spans) or [])[1] == "ChatCompletion"
