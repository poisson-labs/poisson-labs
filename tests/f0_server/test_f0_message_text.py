"""A conversation's text is read from a model call's message attributes too.

An instrumentation that follows the OpenInference names writes a model call's messages on its
span one attribute a field, `llm.input_messages.<n>.message.<field>` and
`llm.output_messages.<n>.message.<field>`, and leaves the span's own `input` and `output` empty.
A run recorded that way holds its text: the run says so (`captured.text`), and the content call
gives each model call a `prompt` and an `output` built from those messages, wrapped and cut as
any captured text. A span's own `input` and `output` are still read first. A model call is sent
every earlier message again, so its `prompt` holds the messages the longest earlier call it
continues was not sent; over a conversation every message is given at least once.

In process, on the server's own readers: the stored rows are given as Prove's reader would give
them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from test_f0_agent_steps import _Lab, _Request, row, span

MARKER = "jn-message-text-marker"


def messages(side: str, *held: dict[str, Any]) -> dict[str, Any]:
    """Messages as attributes of one side (`input` or `output`) of a model call."""
    out: dict[str, Any] = {}
    for at, message in enumerate(held):
        for key, value in message.items():
            out[f"llm.{side}_messages.{at}.message.{key}"] = value
    return out


SYSTEM = {"role": "system", "content": "You are the triage agent."}
ASKS = {"role": "user", "content": f"My first leg is delayed. {MARKER}"}
CALLS = {"role": "assistant", "tool_calls.0.tool_call.function.name": "lookup_order",
         "tool_calls.0.tool_call.function.arguments": '{"order": "A-17"}', "tool_calls.0.tool_call.id": "call_1"}
RESULT = {"role": "tool", "content": "Order A-17 is delayed five hours.", "tool_call_id": "call_1"}
SAYS = {"role": "assistant", "content": "Your order is delayed five hours."}


def recorded() -> list[dict[str, Any]]:
    """One agent, two model calls with a tool call between them, the text only in attributes."""
    return [
        span("a", None, "agent", "Triage Agent", 1),
        span("l1", "a", "llm", "generation", 2, {**messages("input", SYSTEM, ASKS), **messages("output", CALLS), "llm.model_name": "m"}),
        span("t1", "a", "tool", "lookup_order", 3, {"tool.name": "lookup_order"}),
        span("l2", "a", "llm", "generation", 4, {**messages("input", SYSTEM, ASKS, CALLS, RESULT), **messages("output", SAYS)}),
    ]


def content(spans: list[dict[str, Any]], tmp_path: Path, **query: str) -> dict[str, Any]:
    from poisson_labs.server import _calls as calls

    status, doc = calls.o40(_Lab([row(spans)], tmp_path), _Request(**query), "desk-base-1", "row-0")  # type: ignore[arg-type]
    assert status == 200
    return dict(doc)


def texts(doc: dict[str, Any]) -> dict[tuple[str, str], str]:
    return {(item["span_id"], item["role"]): item["content"]["text"] for item in doc["items"]}


def test_a_model_calls_messages_are_its_prompt_and_its_output(tmp_path: Path) -> None:
    doc = content(recorded(), tmp_path)
    assert doc["captured"] is True and doc["setting"] is None
    said = texts(doc)
    assert set(said) == {("l1", "prompt"), ("l1", "output"), ("l2", "prompt"), ("l2", "output")}
    assert said[("l1", "prompt")] == f"system: {SYSTEM['content']}\nuser: {ASKS['content']}"
    assert said[("l1", "output")] == 'assistant: lookup_order({"order": "A-17"})'
    assert said[("l2", "output")] == f"assistant: {SAYS['content']}"
    for item in doc["items"]:
        assert set(item) == {"step", "span_id", "role", "content"} and set(item["content"]) == {"untrusted", "text", "truncated"}
        assert item["content"]["untrusted"] is True


def test_a_later_calls_prompt_holds_the_messages_the_call_it_continues_was_not_sent(tmp_path: Path) -> None:
    said = texts(content(recorded(), tmp_path))
    assert said[("l2", "prompt")] == f'assistant: lookup_order({{"order": "A-17"}})\ntool: {RESULT["content"]}'
    assert MARKER not in said[("l2", "prompt")]


def test_a_call_that_continues_no_earlier_call_gives_every_message(tmp_path: Path) -> None:
    spans = recorded()
    other = {"role": "system", "content": "You are a guardrail."}
    spans.append(span("l3", "a", "llm", "generation", 5, {**messages("input", other, ASKS), **messages("output", SAYS)}))
    said = texts(content(spans, tmp_path))
    assert said[("l3", "prompt")] == f"system: {other['content']}\nuser: {ASKS['content']}"


def test_each_text_belongs_to_its_step(tmp_path: Path) -> None:
    doc = content(recorded(), tmp_path)
    assert {(item["span_id"], item["step"]) for item in doc["items"]} == {("l1", 0), ("l2", 2)}


def test_a_spans_own_input_and_output_are_read_before_its_messages(tmp_path: Path) -> None:
    spans = recorded()
    spans[1]["input"], spans[1]["output"] = "the span's own input", "the span's own output"
    said = texts(content(spans, tmp_path))
    assert said[("l1", "prompt")] == "the span's own input" and said[("l1", "output")] == "the span's own output"


def test_a_message_in_parts_is_its_parts_texts(tmp_path: Path) -> None:
    parts = {"role": "user", "contents.0.message_content.type": "text", "contents.0.message_content.text": "first part",
             "contents.1.message_content.type": "text", "contents.1.message_content.text": "second part"}
    spans = [span("a", None, "agent", "Triage Agent", 1), span("l1", "a", "llm", "generation", 2, messages("input", parts))]
    assert texts(content(spans, tmp_path)) == {("l1", "prompt"): "user: first part\nsecond part"}


def test_message_text_is_cut_as_any_captured_text(tmp_path: Path) -> None:
    doc = content(recorded(), tmp_path, max_bytes="10")
    first = next(item for item in doc["items"] if (item["span_id"], item["role"]) == ("l1", "prompt"))
    assert first["content"] == {"untrusted": True, "text": "system: Yo", "truncated": True}


@pytest.mark.parametrize("attrs", [None, {}, {"llm.model_name": "m"}, {"llm.input_messages.0.message.role": "user"},
                                   {"llm.input_messages.0.message.content": ""}, {"llm.input_messages.x.message.content": "said"}])
def test_a_span_with_no_message_text_gives_nothing(attrs: Any, tmp_path: Path) -> None:
    spans = [span("a", None, "agent", "Triage Agent", 1), {**span("l1", "a", "llm", "generation", 2), "attrs": attrs}]
    assert content(spans, tmp_path)["items"] == []


def test_a_run_whose_text_is_in_message_attributes_alone_is_read_as_holding_text(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from poisson_labs.server import _lab as labs
    from poisson_labs.server import _tools as tools

    class Kept:
        _captured: dict[Any, Any] = {}

    def read(spans: list[dict[str, Any]]) -> dict[str, Any]:
        monkeypatch.setattr(tools, "rows", lambda folder, run_id: [row(spans)])
        Kept._captured = {}
        return labs.Lab.rows_read(Kept(), tmp_path, {"run_id": "run-1", "status": "running"})  # type: ignore[arg-type]

    assert read(recorded()) == {"steps": True, "text": True, "rows": 1}
    bare = [span("a", None, "agent", "Triage Agent", 1), span("l1", "a", "llm", "generation", 2, {"llm.model_name": "m"})]
    assert read(bare) == {"steps": True, "text": False, "rows": 1}


@pytest.mark.parametrize("spans", [[span("t1", None, "tool", "lookup_order", 1)], [], None], ids=["a tool call", "no step", "no spans"])
def test_a_run_whose_every_answer_its_own_code_wrote_is_read_as_holding_text(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, spans: Any) -> None:
    """No span holds a word: the answers are on the conversation's record, which has them only
    where text is kept."""
    from poisson_labs.server import _lab as labs
    from poisson_labs.server import _tools as tools

    class Kept:
        _captured: dict[Any, Any] = {}

    def read(answers: Any) -> bool:
        stored = row(spans or [])
        if spans is None:
            del stored["meta"]["trace"]
        stored["meta"]["lab"] = {"answers": answers}
        monkeypatch.setattr(tools, "rows", lambda folder, run_id: [stored])
        Kept._captured = {}
        return labs.Lab.rows_read(Kept(), tmp_path, {"run_id": "run-1", "status": "running"})["text"]  # type: ignore[arg-type]

    assert read(["Your booking is cancelled."]) is True
    assert [read(one) for one in (None, [], "text", [1])] == [False] * 4
