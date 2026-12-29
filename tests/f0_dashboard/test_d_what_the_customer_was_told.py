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
from test_d_landing_says_why import FIRST, llm, talk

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
                                                (('{"status": "refunded"}', "assistant: safe"), '{"status": "refunded"}')],
                         ids=["a field", "an earlier call", "nothing said", "a document"])
def test_they_quote_the_same_reply_of_a_models(dash: Dash, standin: Standin, models: tuple[str, ...], answer: str) -> None:
    same_reply(dash, written(standin, *models, answer=answer, at=0), answer)


def same_reply(dash: Dash, docs: tuple[dict, dict], answer: str | None) -> None:
    """The page's reading of a pair and the terminal's are one, and quote what the customer was told."""
    import kd_support

    page, _ = after_side(dash)
    got = page.evaluate(READ_BOTH, [[one["_run"], one["id"]] for one in docs])
    mine = kd_support.lab("poisson_labs.demo_story").same_turn((got["b"]["doc"], got["b"]["content"]), (got["a"]["doc"], got["a"]["content"]))
    assert got["told"] == mine and mine["after"]["reply"] == (answer or None), (got["told"], mine)
