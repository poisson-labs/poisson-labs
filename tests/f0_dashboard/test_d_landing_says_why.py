"""The step a conversation is opened at makes sense where it is read.

"Read both conversations, step by step" opens the call that decided the outcome. Under it stand
why the agent made the call, in its own words where it wrote any, and what the tool gave back:
the first is in the step before, above the window, and the second at the end of the next step's
long prompt. Beside it stands what the other side did with the same message of the customer. The
two sides reach a message at steps of their own, so the other side's step of the same number can
be a check of a later message: it is folded, and says which message it is of.

Held on a system that is no demo (the stand-in, its texts made for the test) and on the real
recording.

Pieces these tests find, beside the folder's list (`README.md`): in the step landed at,
`call-why`, `call-reason`, `call-with` and `call-result`; in the cell beside it `same-message`
(with `data-turn`, the message counted from 0), holding `same-customer` and `same-reply`, and
`own-step`; in a cell where a side turns to the customer's next message, `next-message`.
"""

from __future__ import annotations

from typing import Any

import pytest

import d_support as d
import test_d_demo_story as told
from d_support import Dash, Standin
from test_d_demo_story import Ran, change_page
from test_d_land_at_the_call import AT, BY_THE_REFUND, CONTENT, got_worse, landed, read

real = told.real

CUSTOMER = "simulated_user.turn"


def talk(standin: Standin, doc: dict, steps: list[dict], customers: tuple[int, ...] = ()) -> None:
    """Give a conversation these steps, each `{name, kind, prompt?, output?}`, with a turn of the
    simulated customer before each step numbered in `customers`."""
    doc["steps"] = [{"name": one["name"], "kind": one["kind"]} for one in steps]
    doc["tools_called"] = [one["name"] for one in steps if one["kind"] == "tool"]
    spans: list[dict] = []
    for n, one in enumerate(steps):
        if n in customers:
            spans.append({"id": f"customer-{n}", "parent": None, "name": CUSTOMER})
        spans.append({"id": f"step-{n}", "parent": None, "name": one["name"]})
    doc["spans"] = spans
    items = [{"step": n, "span_id": f"step-{n}", "role": role, "content": {"untrusted": True, "text": one[role], "truncated": False}}
             for n, one in enumerate(steps) for role in ("prompt", "output") if role in one]
    run = doc["_run"]
    standin.alter("GET", rf"/runs/{run}/rows/{doc['id']}/content", lambda body, seen: body.update(captured=True, items=d.clone(items)))


def llm(prompt: str, output: str, name: str = "agent") -> dict:
    return {"name": name, "kind": "llm", "prompt": prompt, "output": output}


FIRST, SECOND = "user: my order came broken", "user: my order came broken\nassistant: which order?\nuser: order 41"
CHECK = "user: a check of the second message"


def two_sides(standin: Standin, call: str = 'assistant: refund({"reason":"it came broken","order":41})', words: str = "") -> None:
    """After: at the first message the agent calls `refund` at once (step 2). Before: it answers
    in one step, so its step 2 is a check of the customer's second message."""
    before, after = got_worse(standin, BY_THE_REFUND)
    before["_run"], after["_run"] = after["pair"]["run"], d.SWAP_RUN
    talk(standin, after, [llm(FIRST, words + call), {"name": "refund", "kind": "tool"},
                          llm(FIRST + "\n" + call + "\ntool: refunded order 41 in full", "assistant: I have refunded it.")])
    talk(standin, before, [llm(FIRST, "assistant: Which order was it?"), llm(CHECK, '{"safe": true}', "guard"),
                           llm(SECOND, "assistant: Order 41 cannot be refunded.")], customers=(1,))
    after["pair"]["first_difference"] = before["pair"]["first_difference"] = 1


def open_it(dash: Dash) -> tuple[Any, Any, Any]:
    """The page landed at the call, the call's own cell and the one beside it."""
    page = dash.open(d.conversation_route() + AT, ready="P8")
    landed(page, 1, "call")
    transcript = read(page)
    return page, transcript.locator('[data-marked="true"]'), transcript.locator('[data-pair-step="1"]')


def test_the_call_says_the_reason_it_was_given_and_what_came_back(dash: Dash, standin: Standin) -> None:
    two_sides(standin)
    page, mine, _ = open_it(dash)
    assert d.text_of(d.part(page, "call-reason", mine)) == "The reason it gave the tool, in its own words: it came broken"
    assert d.text_of(d.part(page, "call-with", mine)) == "It called the tool with: order: 41"
    assert d.text_of(d.part(page, "call-result", mine)) == "What the tool gave back: refunded order 41 in full"
    assert d.part(page, "call-why", mine).count() == 0


def test_what_is_said_at_the_landing_sets_no_text_as_markup(dash: Dash, standin: Standin) -> None:
    """The transcript's rule: a text that looks like markup is shown as it was written, and the
    transcript holds no element that a text could have made."""
    two_sides(standin, call='assistant: refund({"reason":"<b>broken</b> <img src=x>","order":41})')
    page, mine, _ = open_it(dash)
    assert "<b>broken</b> <img src=x>" in d.text_of(d.part(page, "call-reason", mine))
    assert read(page).locator("script, img, iframe, object, embed, b, i, strong, em, a, u, h1, h2, h3").count() == 0


def test_the_agents_own_words_beside_the_call_are_quoted(dash: Dash, standin: Standin) -> None:
    two_sides(standin, words="assistant: The photo shows it broken, so I will refund it.\n", call='refund({"order":41})')
    page, mine, _ = open_it(dash)
    assert d.text_of(d.part(page, "call-why", mine)) == "Why it made this call, in its own words: The photo shows it broken, so I will refund it."


def test_a_call_with_no_word_said_beside_it_says_so(dash: Dash, standin: Standin) -> None:
    two_sides(standin, call='assistant: refund({"order":41})')
    page, mine, _ = open_it(dash)
    assert d.text_of(d.part(page, "call-why", mine)) == "Why it made this call: it wrote nothing beside it."


def test_beside_the_call_stands_the_other_side_at_the_same_message(dash: Dash, standin: Standin) -> None:
    """Not its step of the same number, a check of the customer's second message: that one is
    folded, and is there to open."""
    two_sides(standin)
    page, _, beside = open_it(dash)
    same = d.part(page, "same-message", beside)
    assert same.get_attribute("data-turn") == "0"
    assert d.text_of(d.part(page, "same-customer", beside)) == "Customer: my order came broken"
    assert d.text_of(d.part(page, "same-reply", beside)) == "Agent: Which order was it?"
    assert "a check of the second message" not in d.text_of(beside)
    fold = d.part(page, "own-step", beside)
    assert "guard" in d.text_of(fold) and "customer message 2" in d.text_of(fold)
    fold.locator("summary").click()
    assert "a check of the second message" in d.text_of(beside)


def test_a_side_that_had_ended_by_that_message_says_so(dash: Dash, standin: Standin) -> None:
    two_sides(standin)
    after = d.row_doc(standin, d.SWAP_RUN, d.row_of(standin))
    call = 'assistant: refund({"order":41})'
    talk(standin, after, [llm(FIRST, "assistant: Which one?"), llm(SECOND, call), {"name": "refund", "kind": "tool"},
                          llm(SECOND + "\ntool: refunded", "assistant: Done.")], customers=(1,))
    before = standin.get(f"/runs/{after['pair']['run']}/rows/{after['pair']['row']}")
    talk(standin, before, [llm(FIRST, "assistant: It cannot be refunded.")])
    page = dash.open(d.conversation_route() + AT, ready="P8")
    landed(page, 2, "call")
    said = d.text_of(read(page).locator('[data-pair-step="2"]'))
    assert "Before had ended by customer message 2: its outcome was resolved." in said, said


def test_a_side_says_where_it_turns_to_the_next_message(dash: Dash, standin: Standin) -> None:
    two_sides(standin)
    page = dash.open(d.conversation_route(), ready="P8")
    transcript = read(page)
    marks = d.part(page, "next-message", transcript)
    assert marks.count() == 1 and d.text_of(marks) == "Customer message 2 is answered from here"
    assert d.part(page, "next-message", transcript.locator('[data-pair-step="1"]')).count() == 1


def test_with_no_text_kept_nothing_is_said_of_the_call(dash: Dash, standin: Standin) -> None:
    got_worse(standin, BY_THE_REFUND)
    standin.answer("GET", CONTENT, 200, {"schema": "poisson.api.content/1", "captured": False, "setting": "[capture] content", "items": []})
    page = dash.open(d.conversation_route() + AT, ready="P8")
    page.wait_for_selector('[data-piece="transcript"][data-state="no-text"] [data-step]')
    for piece in ("call-why", "call-reason", "call-with", "call-result", "same-message"):
        assert d.part(page, piece).count() == 0, piece


def test_on_the_real_recording_the_landing_reads_as_one_moment(real: Ran, browser: Any) -> None:
    """The call that opened the case: its reason and the tool's own words. Beside it, the
    baseline's customer says the same message and its agent's reply is the one the change's page
    quotes; no check's prompt is in view."""
    page = change_page(real, browser)
    pair = d.part(page, "pair")
    d.part(page, "reply", pair.locator('[data-side="before"]')).wait_for()
    customer = d.text_of(d.part(page, "customer", pair.locator('[data-side="before"]')))
    reply = d.text_of(d.part(page, "reply", pair.locator('[data-side="before"]')))
    result = d.text_of(d.part(page, "tool-result-text", pair))
    d.part(page, "open-conversation").click()
    transcript = read(page)
    mine = transcript.locator('[data-marked="true"]')
    step = mine.get_attribute("data-step")
    beside = transcript.locator(f'[data-pair-step="{step}"]')
    assert d.text_of(d.part(page, "same-customer", beside)) == customer
    assert d.text_of(d.part(page, "same-reply", beside)) == f"Agent: {reply}"
    assert "Guardrail" not in d.text_of(d.part(page, "same-message", beside)) and "prompt" not in d.text_of(beside)
    assert "Goodwill" in d.text_of(d.part(page, "call-reason", mine))
    back = d.text_of(d.part(page, "call-result", mine))
    assert "sample data" in back and result.rstrip(" …") in back, (back, result)
