"""A conversation's text says what the customer was told where no model wrote it.

The server gives each stored span's text at its step. An answer that the agent's own code wrote is
in no span: it is an output at the last step of its turn, with no span id. One that a model wrote
is said once, where that model's call holds it. Where that call holds much else beside it, what the
customer read is given too, as an output of the same call. The last output of a turn that is a reply
in words is what the customer was told. A run whose record kept no answer says nothing more than it
did.
"""

from __future__ import annotations

import json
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


# --- a model that writes a word, and code that answers ----------------------------------------------


@pytest.mark.parametrize(("wrote", "answer"), [
    ("refund", "Your refund is opened. Somebody will call you."),
    ("billing", "I am handing you to billing. Please hold."),
    ("4411", "Your ticket is 4411."),
    ("refund", "Refund opened."),
    ("cancel", "Cancelled."),
    ('{"route": "refund"}', "Your refund is opened. Somebody will call you."),
    ("I should look at the order first.", "Your refund is opened. Somebody will call you."),
    ("返金", "返金の手続きを始めました。担当者からお電話します。"),
], ids=["a route", "a desk", "a number", "a route in a short answer", "part of a word", "a route in a document", "a thought", "no spaces"])
def test_an_answer_that_only_holds_a_models_word_is_the_codes(tmp_path: Path, wrote: str, answer: str) -> None:
    """A router's model writes one word and its code answers the customer: what the customer read
    is the code's, and the word is where the model wrote it."""
    said = {**MODELS, "l2": f"assistant: {wrote}"}
    assert told(tmp_path, ["Which order is it?", answer], said) == [
        (0, "l1", "output", MODELS["l1"]), (3, "l2", "output", said["l2"]), (3, None, "output", answer)]


SENT = "Your refund is opened. Somebody will call you."


@pytest.mark.parametrize(("wrote", "answer"), [
    (json.dumps({"reply": SENT, "route": "refund"}), SENT),
    (json.dumps({"reply": "Your refund is opened.\nIt is \"on its way\".", "route": "refund"}), 'Your refund is opened.\nIt is "on its way".'),
    (f"send_message({json.dumps({'text': SENT})})", SENT),
    (f"The customer is angry and the order is late, so a refund is right under rule 4 of the policy. FINAL: {SENT}", SENT),
    ("Your refund of [amount] is opened. Somebody will call [name] today.", "Your refund of $40 is opened. Somebody will call Ann Lee today."),
    (SENT, f"{SENT} Our office is open from 9 to 5 on every day but Sunday, and this address is not read. Do not answer it. Rent Desk, 4 Mill Lane."),
], ids=["a field of a document", "a field with marks in it", "a tool's argument", "the end of a longer text", "with names put in", "with a long footer"])
def test_an_answer_a_model_wrote_in_other_text_is_given_as_that_models(tmp_path: Path, wrote: str, answer: str) -> None:
    """What the customer read is given whole, as an output of the call that wrote it, and nothing
    says that the agent's own code did."""
    said = {**MODELS, "l2": f"assistant: {wrote}"}
    assert told(tmp_path, ["Which order is it?", answer], said) == [
        (0, "l1", "output", MODELS["l1"]), (3, "l2", "output", said["l2"]), (3, "l2", "output", answer)]


SHIPPED = "Your order has shipped and will arrive on Tuesday."
FENCED = [f"```json\n{json.dumps({'reply': SHIPPED})}\n```", f"```\n{json.dumps({'reply': SHIPPED, 'route': 'order'}, indent=2)}\n```",
          f"```json\r\n{json.dumps({'reply': SHIPPED})}\r\n```", f"Answer:\n```json\n{json.dumps({'reply': SHIPPED}, indent=2)}\n```"]


@pytest.mark.parametrize("wrote", FENCED, ids=["a document in a fence", "over several lines", "with Windows line ends", "with a word before it"])
def test_a_reply_in_a_document_inside_a_code_fence_is_given_alone(tmp_path: Path, wrote: str) -> None:
    said = {**MODELS, "l2": f"assistant: {wrote}"}
    assert told(tmp_path, ["Which order is it?", SHIPPED], said) == [
        (0, "l1", "output", MODELS["l1"]), (3, "l2", "output", said["l2"]), (3, "l2", "output", SHIPPED)]


def test_a_check_in_a_code_fence_after_the_reply_is_not_the_reply(tmp_path: Path) -> None:
    from poisson_labs import demo_story as story
    from poisson_labs.server import _calls as calls

    spans = one_turn()
    for one, text in ((one, {"l1": SENT, "l2": '```json\n{"safe": true}\n```'}.get(one["span_id"])) for one in spans):
        one["output"] = text and f"assistant: {text}"
    stored = row(spans)
    stored["meta"]["lab"] = {"answers": [SENT]}
    doc, content = (call(_Lab([stored], tmp_path), _Request(), "desk-base-1", "row-0")[1] for call in (calls.o39, calls.o40))  # type: ignore[arg-type]
    assert story._side_of(doc, content, [0] * 4, 0)["reply"] == SENT


def one_turn() -> list[dict[str, Any]]:
    """Both models of the conversation answer one message of the customer."""
    return [one for one in conversation() if not one["span_id"].startswith("u1")]


def test_the_reply_is_the_last_output_of_its_turn_though_another_model_wrote_after_it(tmp_path: Path) -> None:
    """A check that a second model makes of the reply is not what the customer was told. A check
    written as a document is no reply in words, so the reply before it is still the turn's last."""
    said = {"l1": f"assistant: {SENT}", "l2": "assistant: safe"}
    given = [(0, "l1", "output", said["l1"]), (3, "l2", "output", said["l2"])]
    assert told(tmp_path, [SENT], said, one_turn()) == [*given, (0, "l1", "output", SENT)]
    said["l2"] = 'assistant: {"safe": true}'
    assert told(tmp_path, [SENT], said, one_turn()) == [given[0], (3, "l2", "output", said["l2"])]


@pytest.mark.parametrize("most", [60, 200])
def test_a_reply_cut_at_the_captures_limit_is_still_the_models(tmp_path: Path, most: int) -> None:
    """Both texts are kept to so many bytes, and the model's has its role before it."""
    whole = " ".join(f"Your order number {n} is on its way." for n in range(40))
    said = {**MODELS, "l2": f"assistant: {whole}"[:most]}
    assert all(span is not None for _, span, _, _ in told(tmp_path, ["Which order is it?", whole[:most]], said))


def test_a_turn_whose_code_answered_nothing_quotes_no_model(tmp_path: Path) -> None:
    """The model wrote its word and the customer read nothing."""
    assert told(tmp_path, ["Which order is it?", ""], {**MODELS, "l2": "assistant: refund"})[-1] == (3, None, "output", "")


PAGE = [*[(wrote, answer, "code") for wrote, answer in (("refund", SENT), ("4411", "Your ticket is 4411."), ("issue_refund({})", FIXED))],
        (SENT, SENT, "model"), ("refund", "", None), (json.dumps({"reply": SENT}), SENT, "model"), (FENCED[0], SHIPPED, "model"), (f"I will open it for them now. Answer: {SENT}", SENT, "model")]


@pytest.mark.parametrize(("wrote", "answer", "by"), PAGE)
def test_what_stands_after_agent_is_what_the_customer_was_told(tmp_path: Path, wrote: str, answer: str, by: str | None) -> None:
    """The reply as the terminal quotes it, from the two documents the server gives. The page's
    own reading of the same two is held to the terminal's in the dashboard's tests."""
    from poisson_labs import demo_story as story
    from poisson_labs.server import _calls as calls

    spans = conversation()
    for one in spans:
        if one["span_id"] in ("l1", "l2"):
            one["output"] = f"assistant: {'Which order is it?' if one['span_id'] == 'l1' else wrote}"
    stored = row(spans)
    stored["meta"]["lab"] = {"answers": ["Which order is it?", answer]}
    doc, content = (call(_Lab([stored], tmp_path), _Request(), "desk-base-1", "row-0")[1] for call in (calls.o39, calls.o40))  # type: ignore[arg-type]
    side = story._side_of(doc, content, [0, 1, 1, 1], 1)
    assert (side["reply"], side["own"], side["silent"]) == (answer or None, by == "code", by is None)


@pytest.mark.parametrize("left", [("a", "l1", "u1", "u1-llm", "t1"), ("a", "l1", "u1", "u1-llm")], ids=["a tool and no model", "no step"])
def test_a_later_turn_the_agents_own_code_answers_is_quoted_at_that_turn(tmp_path: Path, left: tuple[str, ...]) -> None:
    from poisson_labs import demo_story as story
    from poisson_labs.server import _calls as calls

    spans = [one for one in conversation() if one["span_id"] in left]
    next(one for one in spans if one["span_id"] == "l1")["output"] = MODELS["l1"]
    stored = row(spans)
    stored["meta"]["lab"] = {"answers": ["Which order is it?", FIXED]}
    doc, content = (call(_Lab([stored], tmp_path), _Request(), "desk-base-1", "row-0")[1] for call in (calls.o39, calls.o40))  # type: ignore[arg-type]
    sides = [story._side_of(doc, content, story.turns_of(doc, content), turn) for turn in (0, 1)]
    assert [(side["reply"], side["own"], side["turns"]) for side in sides] == [("Which order is it?", False, 2), (FIXED, True, 2)]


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
