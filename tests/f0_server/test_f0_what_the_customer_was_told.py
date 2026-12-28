"""A conversation's text says what the customer was told where no model wrote it.

The server gives each stored span's text at its step. An answer that the agent's own code wrote is
in no span: it is an output at the last step of its turn, with no span id. One that a model wrote
is said once, where that model's call holds it, and a run whose record kept no answer says nothing
more than it did.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from test_f0_agent_steps import _Lab, _Request, conversation, row

FIXED = "Your refund is on its way."


def told(tmp_path: Path, answers: Any, outputs: dict[str, str] | None = None, spans: list[dict[str, Any]] | None = None) -> list[tuple[Any, Any, Any, Any]]:
    from poisson_labs.server import _calls as calls

    spans = conversation() if spans is None else spans
    for one in spans:
        if one["span_id"] in (outputs or {}):
            one["output"] = (outputs or {})[one["span_id"]]
    stored = row(spans)
    if answers is not None:
        stored["meta"]["lab"] = {"answers": answers}
    status, doc = calls.o40(_Lab([stored], tmp_path), _Request(), "desk-base-1", "row-0")  # type: ignore[arg-type]
    assert status == 200 and all(sorted(one) == ["content", "role", "span_id", "step"] for one in doc["items"])
    return [(one["step"], one["span_id"], one["role"], one["content"]["text"]) for one in doc["items"] if one["role"] == "output"]


# The conversation is: a model's reply, the customer, a tool call and a handoff and a model's reply, the customer.
MODELS = {"l1": "assistant: Which order is it?", "l2": "assistant: issue_refund({})"}


def test_an_answer_no_model_wrote_is_an_output_of_its_turns_last_step(tmp_path: Path) -> None:
    assert told(tmp_path, ["Which order is it?", FIXED], MODELS) == [
        (0, "l1", "output", MODELS["l1"]), (3, "l2", "output", MODELS["l2"]), (3, None, "output", FIXED)]


@pytest.mark.parametrize("answer", ["Which order is it?", "Which order  is it?\n", "[Which order is it?] (sent by Desk)", "Which order"],
                         ids=["as it was written", "with other spaces", "with words added", "cut"])
def test_an_answer_a_model_wrote_is_said_once(tmp_path: Path, answer: str) -> None:
    assert told(tmp_path, [answer], MODELS) == [(0, "l1", "output", MODELS["l1"]), (3, "l2", "output", MODELS["l2"])]


def test_one_that_said_nothing_is_an_empty_output(tmp_path: Path) -> None:
    assert told(tmp_path, ["Which order is it?", ""], MODELS)[-1] == (3, None, "output", "")


def test_a_conversation_that_ran_no_step_has_its_answer_at_none(tmp_path: Path) -> None:
    held = [one for one in conversation() if one["span_id"] == "u1"]
    held[0]["input"] = "prompt of the customer"
    assert told(tmp_path, [FIXED], spans=held) == [(None, None, "output", FIXED)]


@pytest.mark.parametrize("answers", [None, "text", [1, 2], {}], ids=["an earlier version's run", "a word", "numbers", "a table"])
def test_a_run_that_kept_no_answers_says_what_it_did(tmp_path: Path, answers: Any) -> None:
    assert told(tmp_path, answers, MODELS) == [(0, "l1", "output", MODELS["l1"]), (3, "l2", "output", MODELS["l2"])]


def test_the_steps_are_the_same_with_it_and_without(tmp_path: Path) -> None:
    from poisson_labs.server import _calls as calls

    def steps(meta: dict[str, Any]) -> Any:
        stored = row(conversation())
        stored["meta"].update(meta)
        return calls.o39(_Lab([stored], tmp_path), _Request(), "desk-base-1", "row-0")[1]  # type: ignore[arg-type]

    assert steps({"lab": {"answers": [FIXED]}}) == steps({})
