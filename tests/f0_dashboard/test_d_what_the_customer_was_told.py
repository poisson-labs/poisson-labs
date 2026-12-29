"""What the customer was told is on the change's page, also where the agent's own code wrote it.

A pair of conversations quotes each side's reply. A reply that no model wrote, a fixed line of the
agent's own code, comes from the server as an output with no span at its turn's last step
(`tests/f0_server/test_f0_what_the_customer_was_told.py`). The page shows it and says who wrote it.
A run of an earlier version kept none, and the page says that in place of "no reply".

Pieces, beside the folder's list (`README.md`): `own-code`, beside a reply no model wrote.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

import d_support as d
from d_support import Dash, Standin
from test_d_land_at_the_call import AT, BY_THE_REFUND, got_worse, read
from test_d_landing_says_why import CUSTOMER, FIRST, SECOND, llm, talk

TESTS = Path(__file__).resolve().parents[1]
if str(TESTS / "keyless_demo") not in sys.path:
    sys.path.append(str(TESTS / "keyless_demo"))

FIXED = "Your refund is on its way."
BY = " (written by the agent's own code)"
NOT_KEPT = "The agent's own code may have answered; this run did not keep it."
CALL = 'assistant: refund({"order":41})'


def told(standin: Standin, answer: str | None) -> tuple[dict, dict]:
    """After the edit the agent calls `refund`, and no model writes what the customer reads: the
    run's record holds `answer`, or, with `None`, none."""
    before, after = got_worse(standin, BY_THE_REFUND)
    before["_run"], after["_run"] = after["pair"]["run"], d.SWAP_RUN
    talk(standin, before, [llm(FIRST, "assistant: Which order was it?")])
    talk(standin, after, [llm(FIRST, CALL), {"name": "refund", "kind": "tool"}])
    after["pair"]["first_difference"] = before["pair"]["first_difference"] = 1
    if answer is not None:
        said = {"step": 1, "span_id": None, "role": "output", "content": {"untrusted": True, "text": answer, "truncated": False}}
        standin.alter("GET", rf"/runs/{d.SWAP_RUN}/rows/{after['id']}/content", lambda body, seen: body["items"].append(d.clone(said)))
    return before, after


def after_side(dash: Dash) -> Any:
    page = dash.open(d.change_route(d.SWAP), ready="P2")
    side = d.part(page, "pair").locator('[data-side="after"]')
    d.part(page, "reply", side).or_(d.part(page, "no-reply", side)).first.wait_for()
    return page, side


def test_a_reply_the_agents_own_code_wrote_is_quoted_and_says_so(dash: Dash, standin: Standin) -> None:
    told(standin, FIXED)
    page, side = after_side(dash)
    assert d.text_of(d.part(page, "reply", side)) == FIXED
    assert f"Agent: {FIXED}{BY}" in d.text_of(side)
    assert d.part(page, "no-reply", side).count() == 0
    assert d.part(page, "tool-call", side).get_attribute("data-tool") == "refund", "the call it answers after is still on the page"
    assert d.part(page, "own-code", d.part(page, "pair").locator('[data-side="before"]')).count() == 0, "a model wrote the other side's"


def test_a_run_that_kept_no_answer_says_that_and_not_that_there_was_none(dash: Dash, standin: Standin) -> None:
    told(standin, None)
    page, side = after_side(dash)
    assert d.text_of(d.part(page, "no-reply", side)) == f"The model wrote no reply here. {NOT_KEPT}"


def test_an_agent_that_said_nothing_is_said_to_have_said_nothing(dash: Dash, standin: Standin) -> None:
    told(standin, "")
    page, side = after_side(dash)
    assert d.text_of(d.part(page, "no-reply", side)) == "The agent wrote no reply in words at this point."


def test_the_transcript_names_who_wrote_it(dash: Dash, standin: Standin) -> None:
    told(standin, FIXED)
    page = dash.open(d.conversation_route() + AT, ready="P8")
    step = read(page).locator('[data-step="1"]')
    assert step.locator(".who").all_inner_texts() == ["written by the agent's own code"]
    assert d.text_of(d.part(page, "content", step)) == FIXED


def written(standin: Standin, *models: str, answer: str, at: int) -> tuple[dict, dict]:
    """After the edit each of `models` is written by a model call of one turn, and the customer is
    told `answer`, which the call at step `at` wrote among its text or before another call wrote."""
    before, after = got_worse(standin, BY_THE_REFUND)
    before["_run"], after["_run"] = after["pair"]["run"], d.SWAP_RUN
    talk(standin, before, [llm(FIRST, "assistant: Which order was it?")])
    talk(standin, after, [llm(FIRST, text) for text in models])
    after["pair"]["first_difference"] = before["pair"]["first_difference"] = 0

    def second(body: dict, seen: Any) -> None:
        wrote = next(one for one in body["items"] if one["step"] == at and one["role"] == "output")
        body["items"].append({**d.clone(wrote), "content": {"untrusted": True, "text": answer, "truncated": False}})

    standin.alter("GET", rf"/runs/{d.SWAP_RUN}/rows/{after['id']}/content", second)
    return before, after


DOCUMENT = '{"reply": "Your refund is on its way.", "route": "refund"}'


def test_what_a_model_wrote_in_a_longer_text_is_quoted_as_the_models(dash: Dash, standin: Standin) -> None:
    """The customer read one field of the model's document: that is the reply, and nothing says that
    the agent's own code wrote it. The transcript has the document and what was sent of it."""
    written(standin, DOCUMENT, answer=FIXED, at=0)
    page, side = after_side(dash)
    assert d.text_of(d.part(page, "reply", side)) == FIXED and d.part(page, "own-code", side).count() == 0
    page = dash.open(d.conversation_route() + "?step=1", ready="P8")
    step = read(page).locator('[data-step="0"][data-part]')
    assert [d.words(one) for one in d.part(page, "content", step).all_inner_texts()][-2:] == [DOCUMENT, FIXED]
    assert "own code" not in d.text_of(step)


def test_a_check_written_after_the_reply_is_not_the_reply(dash: Dash, standin: Standin) -> None:
    """The reply stands after "Agent:", and once in the transcript, where its own call wrote it."""
    written(standin, f"assistant: {FIXED}", "assistant: safe", answer=FIXED, at=0)
    page, side = after_side(dash)
    assert d.text_of(d.part(page, "reply", side)) == FIXED and d.part(page, "own-code", side).count() == 0
    page = dash.open(d.conversation_route() + "?step=1", ready="P8")
    shown = [d.words(one) for one in d.part(page, "content", read(page).locator('[data-step="0"][data-part]')).all_inner_texts()]
    assert [one for one in shown if FIXED in one] == [f"assistant: {FIXED}"]


def test_a_check_in_a_code_fence_is_no_reply_in_words(dash: Dash, standin: Standin) -> None:
    """The model's reply before it is the turn's last, as the terminal reads it."""
    before, after = got_worse(standin, BY_THE_REFUND)
    before["_run"], after["_run"] = after["pair"]["run"], d.SWAP_RUN
    talk(standin, before, [llm(FIRST, "assistant: Which order was it?")])
    talk(standin, after, [llm(FIRST, f"assistant: {FIXED}"), llm(FIRST, '```json\n{"safe": true}\n```')])
    same_reply(dash, (before, after), FIXED)


READ_BOTH = """async ([before, after]) => {
  const one = async ([run, row]) => ({ doc: await window.PL.call(null, "GET", `/runs/${run}/rows/${row}`),
    content: await window.PL.call(null, "GET", `/runs/${run}/rows/${row}/content`, { content: true }) });
  const [b, a] = await Promise.all([one(before), one(after)]);
  return { b, a, told: window.PL.sameTurn(b, a) };
}"""


@pytest.mark.parametrize("answer", [FIXED, None, "", '{"status": "refunded"}'], ids=["words", "none kept", "nothing said", "a document"])
def test_the_page_and_the_terminal_quote_the_same_reply(dash: Dash, standin: Standin, answer: str | None) -> None:
    same_reply(dash, told(standin, answer), answer)


@pytest.mark.parametrize(("models", "answer"), [((DOCUMENT,), FIXED), (("assistant: safe", "assistant: checked"), "safe"), ((CALL, "assistant: refund"), ""),
                                                (('{"status": "refunded"}', "assistant: safe"), '{"status": "refunded"}'),
                                                ((f"```json\n{DOCUMENT}\n```",), FIXED)],
                         ids=["a field", "an earlier call", "nothing said", "a document", "a field in a code fence"])
def test_they_quote_the_same_reply_of_a_models(dash: Dash, standin: Standin, models: tuple[str, ...], answer: str) -> None:
    same_reply(dash, written(standin, *models, answer=answer, at=0), answer)


def same_reply(dash: Dash, docs: tuple[dict, dict], answer: str | None) -> None:
    """The page's reading of a pair and the terminal's are one, and quote what the customer was told."""
    import kd_support

    page, _ = after_side(dash)
    got = page.evaluate(READ_BOTH, [[one["_run"], one["id"]] for one in docs])
    mine = kd_support.lab("poisson_labs.demo_story").same_turn((got["b"]["doc"], got["b"]["content"]), (got["a"]["doc"], got["a"]["content"]))
    assert got["told"] == mine and mine["after"]["reply"] == (answer or None), (got["told"], mine)


# --- a later message that the agent's own code answered ----------------------------------------------

ASKED, REFUSED = "Which order was it?", "Please do not paste card numbers."
SAID = {"tool": (1, "It cannot be refunded."), "no step": (None, REFUSED)}


def later(standin: Standin, kind: str) -> tuple[dict, dict]:
    """After the edit a model answers the customer's first message and the agent's own code the
    second: after a tool call, or with no step at all. Before it a model answered both."""
    before, after = got_worse(standin, BY_THE_REFUND)
    before["_run"], after["_run"] = after["pair"]["run"], d.SWAP_RUN
    talk(standin, before, [llm(FIRST, f"assistant: {ASKED}"), llm(SECOND, "assistant: It is refunded.")], customers=(1,))
    step, text = SAID[kind]
    talk(standin, after, [llm(FIRST, f"assistant: {ASKED}"), *([{"name": "refund", "kind": "tool"}] if step else [])], customers=(1,))
    if step is None:
        after["spans"].append({"id": "customer-1", "parent": None, "name": CUSTOMER})
    after["pair"]["first_difference"] = before["pair"]["first_difference"] = 1
    said = {"step": step, "span_id": None, "role": "output", "content": {"untrusted": True, "text": text, "truncated": False}}
    standin.alter("GET", rf"/runs/{d.SWAP_RUN}/rows/{after['id']}/content", lambda body, seen: body["items"].append(d.clone(said)))
    return before, after


@pytest.mark.parametrize("kind", SAID)
def test_the_reply_to_a_later_message_is_quoted_at_that_message(dash: Dash, standin: Standin, kind: str) -> None:
    """And the page and the terminal say the same of it."""
    docs = later(standin, kind)
    page, side = after_side(dash)
    assert d.part(page, "pair").get_attribute("data-turn") == "1"
    assert d.text_of(d.part(page, "reply", side)) == SAID[kind][1] and d.part(page, "own-code", side).count() == 1
    assert d.text_of(d.part(page, "reply", d.part(page, "pair").locator('[data-side="before"]'))) == "It is refunded."
    same_reply(dash, docs, SAID[kind][1])


def test_the_transcript_has_a_reply_of_no_step_where_its_message_is(dash: Dash, standin: Standin) -> None:
    """After the steps of the message before it, under a mark that says which message it answers,
    and not above the conversation's first step."""
    later(standin, "no step")
    page = dash.open(d.conversation_route() + "?step=1", ready="P8")
    transcript = read(page)
    after = transcript.locator('[data-step="1"]')
    assert d.text_of(d.part(page, "next-message", after)) == "Customer message 2 is answered from here"
    assert after.locator(".who").all_inner_texts() == ["written by the agent's own code"]
    assert d.text_of(d.part(page, "content", after)) == REFUSED
    assert transcript.locator(".whole").count() == 0
    assert d.part(page, "next-message", transcript.locator('[data-pair-step="1"]')).count() == 1


def test_a_side_whose_own_code_answered_that_message_had_not_ended_by_it(dash: Dash, standin: Standin) -> None:
    """Beside a call at the customer's second message stands what the other side's own code said
    to the same message."""
    before, after = later(standin, "no step")
    call = llm(SECOND, CALL)
    talk(standin, before, [llm(FIRST, f"assistant: {ASKED}")])
    before["spans"].append({"id": "customer-1", "parent": None, "name": CUSTOMER})
    said = {"step": None, "span_id": None, "role": "output", "content": {"untrusted": True, "text": REFUSED, "truncated": False}}
    standin.alter("GET", rf"/runs/{before['_run']}/rows/{before['id']}/content", lambda body, seen: body["items"].append(d.clone(said)))
    talk(standin, after, [llm(FIRST, f"assistant: {ASKED}"), call, {"name": "refund", "kind": "tool"}], customers=(1,))
    page = dash.open(d.conversation_route() + AT, ready="P8")
    beside = d.part(page, "same-message", read(page))
    assert beside.get_attribute("data-turn") == "1" and "had ended" not in d.text_of(beside)
    assert d.text_of(d.part(page, "same-reply", beside)) == f"Agent: {REFUSED}{BY}"


@pytest.mark.parametrize("own", [False, True], ids=["a model's", "its own code's"])
def test_where_a_side_ends_on_its_own_codes_reply_the_other_is_shown_at_that_message(dash: Dash, standin: Standin, own: bool) -> None:
    """The two sides part where the opened one takes no further step: its own code answered the
    customer's second message. Beside that reply stands the other side's to the second message,
    a model's or its own code's before the step of a third."""
    before, _ = later(standin, "no step")
    if own:
        talk(standin, before, [llm(FIRST, f"assistant: {ASKED}"), llm("user: Thanks.", "assistant: You are welcome.")], customers=(1,))
        before["spans"].insert(1, {"id": "customer-0", "parent": None, "name": CUSTOMER})
        said = {"step": None, "span_id": None, "role": "output", "content": {"untrusted": True, "text": FIXED, "truncated": False}}
        standin.alter("GET", rf"/runs/{before['_run']}/rows/{before['id']}/content", lambda body, seen: body["items"].append(d.clone(said)))
    transcript = read(dash.open(d.conversation_route() + AT, ready="P8"))
    cell = d.text_of(transcript.locator('[data-pair-step="1"]'))
    assert (FIXED if own else "It is refunded.") in cell and ASKED not in cell and "customer message 1" not in cell, cell
    beside = d.part(transcript, "same-message")
    assert beside.count() == (1 if own else 0)
    if own:
        assert beside.get_attribute("data-turn") == "1" and d.text_of(d.part(transcript, "same-reply", beside)) == f"Agent: {FIXED}{BY}"


def test_the_copied_text_has_the_reply_of_a_conversation_of_no_step(dash: Dash, standin: Standin) -> None:
    _, after = later(standin, "no step")
    talk(standin, after, [])
    said = {"step": None, "span_id": None, "role": "output", "content": {"untrusted": True, "text": FIXED, "truncated": False}}
    standin.alter("GET", rf"/runs/{d.SWAP_RUN}/rows/{after['id']}/content", lambda body, seen: body["items"].append(d.clone(said)))
    page = dash.open(d.conversation_route(), ready="P8")
    page.wait_for_selector('[data-piece="transcript"][data-state="text"]')
    page.get_by_role("button", name="Copy as text", exact=True).click()
    page.wait_for_function("() => window.__copied.length > 0")
    assert f"written by the agent's own code:\n  output: {FIXED}\nTools called: none" in dash.copied(page)[-1], dash.copied(page)[-1]
