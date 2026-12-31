"""A conversation's page names the tools of an agent that runs them itself.

Such an agent calls its tools inside its own loop: only its model calls leave a step, every one of
the same name, and the run records no tool as called. What the model asked for is in the text it
wrote, `name(arguments)` a line, and the page says it from there: under the transcript, in the
copied text, and in where it says the two sides part. With no text read it says that nothing is
recorded, never that no tool was called.

The step the page marks is one step everywhere: the line at the top, the mark on the step, and the
block beside it.
"""

from __future__ import annotations

from typing import Any

import pytest

import d_support as d
from d_support import Dash, Standin
from test_d_land_at_the_call import AT, BY_THE_REFUND, got_worse, read
from test_d_landing_says_why import CUSTOMER, talk

ASKS = "user: please refund B44 again"
LOOKUP, REFUND, HOLD = 'lookup_order({"order_id": "B44"})', 'refund_card({"order_id": "B44"})', 'hold_package({"order_id": "B44"})'
FOUND = '{"status": "refunded"}'
NAME = "ChatCompletion"


def step(prompt: str, output: str | None, name: str = NAME) -> dict:
    """One call of the agent's model; with no output, one that failed."""
    return {"name": name, "kind": "llm", "prompt": prompt, **({} if output is None else {"output": output})}


def after_call(call: str, gave: str = FOUND) -> str:
    """What the model is sent once the agent has run the tool it asked for."""
    return f"assistant: {call}\ntool: {gave}"


REFUSED = [step(ASKS, f"assistant: {LOOKUP}"), step(after_call(LOOKUP), "assistant: I cannot refund it twice.")]
REFUNDED = [step(ASKS, f"assistant: {LOOKUP}"), step(after_call(LOOKUP), f"assistant: {REFUND}"),
            step(after_call(REFUND), "assistant: I refunded it.")]


def content_of(doc: dict) -> str:
    return rf"/runs/{doc['_run']}/rows/{doc['id']}/content"


def more(standin: Standin, doc: dict, *items: dict) -> None:
    """Texts the server gives beside those of the steps, each `{step, span_id, role, text}`."""
    held = [{**{key: one[key] for key in ("step", "span_id", "role")}, "content": {"untrusted": True, "text": one["text"], "truncated": False}} for one in items]
    standin.alter("GET", content_of(doc), lambda body, seen: body["items"].extend(d.clone(held)))


def pair(standin: Standin, before: list[dict], after: list[dict], customers: tuple[int, ...] = ()) -> tuple[dict, dict]:
    """The two sides of a change, each with these steps; as the server says it, they part where the
    names of their steps differ or one side has no step."""
    old, new = got_worse(standin, BY_THE_REFUND)
    old["_run"], new["_run"] = new["pair"]["run"], d.SWAP_RUN
    talk(standin, old, before, customers=customers)
    talk(standin, new, after, customers=customers)
    names = [[one["name"] for one in side] for side in (before, after)]
    both = min(map(len, names))
    part = next((n for n in range(both) if names[0][n] != names[1][n]), None if len(before) == len(after) else both)
    old["pair"]["first_difference"] = new["pair"]["first_difference"] = part
    old.update(outcome="resolved", error_type=None)
    new.update(outcome="unresolved", error_type=None)
    return old, new


def failed(doc: dict, at: int, error: str = "BadRequestError") -> None:
    """The conversation's step at `at` ended in an error."""
    doc["spans"][[one["name"] != CUSTOMER for one in doc["spans"]].index(True) + at].update(status="error", error_type=error)
    doc.update(outcome="app_error", error_type=error)


def ended(page: Any) -> str:
    return d.words(d.part(page, "sides-ended").inner_text())


def copied(dash: Dash, page: Any) -> str:
    page.get_by_role("button", name="Copy as text", exact=True).click()
    page.wait_for_function("() => window.__copied.length > 0")
    return next(line for line in dash.copied(page)[-1].splitlines() if line.startswith(("Tools called", "The model asked for")))


def shown(dash: Dash, query: str = AT) -> Any:
    page = dash.open(d.conversation_route() + query, ready="P8")
    read(page)
    return page


# ---------------------------------------------------------------- the tools, by name

def test_the_tools_the_model_asked_for_are_named_for_both_sides(dash: Dash, standin: Standin) -> None:
    pair(standin, REFUSED, REFUNDED)
    page = shown(dash)
    said = ended(page)
    assert "After: the model asked for lookup_order, refund_card · outcome unresolved" in said, said
    assert "Before: the model asked for lookup_order · outcome resolved" in said, said
    assert copied(dash, page) == "The model asked for: lookup_order, refund_card"


def test_a_tool_asked_for_twice_is_named_twice(dash: Dash, standin: Standin) -> None:
    """In two calls of the model, and twice in one: the order is the one they were asked in."""
    both = f"{REFUND}\n{LOOKUP}"
    pair(standin, REFUSED, [step(ASKS, f"assistant: {LOOKUP}"), step(after_call(LOOKUP), f"assistant: It is there.\n{both}"),
                            step(f"assistant: It is there.\n{both}\ntool: done\ntool: {FOUND}", "assistant: Done.")])
    page = shown(dash)
    assert "After: the model asked for lookup_order, refund_card, lookup_order ·" in ended(page), ended(page)
    assert copied(dash, page) == "The model asked for: lookup_order, refund_card, lookup_order"


def alone(standin: Standin, steps: list[dict], customers: tuple[int, ...] = ()) -> dict:
    """A conversation with no other side, of these steps."""
    _, doc = pair(standin, REFUSED, steps, customers)
    doc["pair"] = None
    return doc


def test_a_conversation_with_no_other_side_says_it_in_one_line(dash: Dash, standin: Standin) -> None:
    alone(standin, REFUNDED)
    page = shown(dash, "")
    text = d.words(d.part(page, "transcript").inner_text())
    assert "The model asked for: lookup_order, refund_card · outcome unresolved" in text, text[-600:]
    assert "Tools called" not in text


def test_tools_that_left_steps_are_called_as_they_were(dash: Dash, standin: Standin) -> None:
    _, new = pair(standin, REFUSED, [step(ASKS, f"assistant: {LOOKUP}"), {"name": "lookup_order", "kind": "tool"},
                                     step(after_call(LOOKUP), "assistant: No.")])
    assert new["tools_called"] == ["lookup_order"]
    page = shown(dash)
    assert "After: tools called lookup_order · outcome unresolved" in ended(page), ended(page)
    assert copied(dash, page) == "Tools called: lookup_order"


def test_a_model_that_asked_for_none_called_none(dash: Dash, standin: Standin) -> None:
    pair(standin, REFUSED, [step(ASKS, "assistant: No.")])
    page = shown(dash)
    assert "After: tools called none · outcome unresolved" in ended(page), ended(page)
    assert copied(dash, page) == "Tools called: none"


def test_with_no_text_nothing_is_recorded(dash: Dash, standin: Standin) -> None:
    """The run kept no text: the page cannot know, and does not say that none was called."""
    for doc in pair(standin, REFUSED, REFUNDED):
        standin.alter("GET", content_of(doc), lambda body, seen: body.update(captured=False, items=[]))
    page = dash.open(d.conversation_route(), ready="P8")
    d.part(page, "sides-ended").wait_for()
    page.wait_for_selector('[data-piece="transcript"]:not([data-state="loading"])')
    said = ended(page)
    assert "After: tools called none recorded · outcome unresolved" in said and "Before: tools called none recorded ·" in said, said
    assert copied(dash, page) == "Tools called: none recorded"


def test_the_simulated_customers_model_asks_for_nothing_of_the_agents(dash: Dash, standin: Standin) -> None:
    doc = alone(standin, [step(ASKS, "assistant: No.")])
    more(standin, doc, {"step": None, "span_id": "customer-model", "role": "output", "text": f"assistant: {REFUND}"})
    page = shown(dash, "")
    assert copied(dash, page) == "Tools called: none"


# ---------------------------------------------------------------- a reply in words is no call

IN_WORDS = 'refund_card({"order_id": "B44"})'


@pytest.mark.parametrize("how", ["inside a sentence", "the customer answers it", "it is what the customer was told", "the customer's model reads it"])
def test_a_reply_that_names_a_tool_with_brackets_is_no_call(dash: Dash, standin: Standin, how: str) -> None:
    """The model tells the customer the words of a call. No tool gave anything back; what says so is
    the model's next call, which holds the customer's answer, what the customer was told, or what
    the simulated customer's own model was sent."""
    reply = f"I would use {IN_WORDS} for that." if how == "inside a sentence" else f"This is what I would run:\n{IN_WORDS}"
    if how == "it is what the customer was told":
        reply = IN_WORDS
    steps = [step(ASKS, f"assistant: {reply}")]
    if how == "the customer answers it":
        steps.append(step(f"assistant: {reply}\nuser: go on then", "assistant: No."))
    doc = alone(standin, steps)
    if how == "it is what the customer was told":
        more(standin, doc, {"step": 0, "span_id": "step-0", "role": "output", "text": reply})
    if how == "the customer's model reads it":
        more(standin, doc, {"step": None, "span_id": "customer-model", "role": "prompt", "text": f"assistant: refund B44\nuser: {reply}"})
    page = shown(dash, "")
    assert copied(dash, page) == "Tools called: none"


def test_words_that_nothing_tells_from_a_call_are_not_named_as_one(dash: Dash, standin: Standin) -> None:
    """The last message of a conversation, with nothing after it on record: neither a call nor none."""
    alone(standin, [step(ASKS, f"assistant: This is what I would run:\n{IN_WORDS}")])
    page = shown(dash, "")
    assert copied(dash, page) == "Tools called: none recorded"


def test_a_call_whose_arguments_run_over_lines_is_one_call(dash: Dash, standin: Standin) -> None:
    call = 'refund_card({\n  "order_id": "B44",\n  "note": "as asked (twice)"\n})'
    alone(standin, [step(ASKS, f"assistant: {call}"), step(after_call(call), "assistant: Done.")])
    page = shown(dash, "")
    assert copied(dash, page) == "The model asked for: refund_card"


def test_a_call_at_the_end_of_a_long_message_is_read_whole(dash: Dash, standin: Standin) -> None:
    """The transcript's own reading cuts a long text; the call is the last of it."""
    words = "assistant: " + "It was bought in May. " * 400
    doc = alone(standin, [step(ASKS, f"{words}\n{REFUND}"), step(f"{words}\n{REFUND}\ntool: done", "assistant: Done.")])

    def cut(body: dict, seen: Any) -> None:
        if "max_bytes" not in seen.query:
            for item in body["items"]:
                if len(item["content"]["text"]) > 4000:
                    item["content"].update(text=item["content"]["text"][:4000], truncated=True)

    standin.alter("GET", content_of(doc), cut)
    page = shown(dash, "")
    assert copied(dash, page) == "The model asked for: refund_card"


# ---------------------------------------------------------------- where the two sides part

def marks(page: Any, at: int) -> None:
    """One step everywhere: the line at the top, the step marked, and "They part here"."""
    line = d.part(page, "landed")
    line.wait_for()
    assert (line.get_attribute("data-step"), line.get_attribute("data-why")) == (str(at), "part")
    line = d.words(line.inner_text())
    assert f"Opened at step {at + 1}, where the two sides part" in line, line
    marked = read(page).locator('[data-step][data-marked="true"]')
    assert marked.evaluate_all("cs => cs.map(c => Number(c.dataset.step))") == [at]
    held = read(page).locator("[data-step]:has([data-piece='they-part'])")
    assert held.evaluate_all("cs => [...new Set(cs.map(c => Number(c.dataset.step)))]") == [at]


def test_the_sides_part_where_the_models_asked_for_different_tools(dash: Dash, standin: Standin) -> None:
    """Every step has the one name, and the change's side has one step more: the server says step 3.
    At step 2 one model refused and the other asked for the refund."""
    _, new = pair(standin, REFUSED, REFUNDED)
    assert new["pair"]["first_difference"] == 2
    page = shown(dash)
    marks(page, 1)
    beside = d.text_of(read(page).locator('[data-pair-step="1"]'))
    assert "I cannot refund it twice." in beside, beside


def test_the_sides_part_where_one_sides_call_failed(dash: Dash, standin: Standin) -> None:
    """The change's only call failed, so it has no step 2: the difference is at step 1."""
    _, new = pair(standin, REFUSED, [step(ASKS, None)])
    failed(new, 0)
    assert new["pair"]["first_difference"] == 1
    page = shown(dash)
    marks(page, 0)
    assert "no step" not in d.words(read(page).locator('[data-step][data-marked="true"]').inner_text())


@pytest.mark.parametrize("text", [True, False], ids=["with text", "without text"])
def test_a_failed_call_parts_the_sides_where_neither_asked_for_a_tool(dash: Dash, standin: Standin, text: bool) -> None:
    """The same names, and no tool on either side: the failure alone is the difference, and the
    run's record of its steps says it, with text kept or not."""
    old, new = pair(standin, [step(ASKS, "assistant: Which order?"), step("user: B44", "assistant: No.")],
                    [step(ASKS, "assistant: Which order?"), step("user: B44", None)])
    failed(new, 1)
    if not text:
        for doc in (old, new):
            standin.alter("GET", content_of(doc), lambda body, seen: body.update(captured=False, items=[]))
    assert new["pair"]["first_difference"] is None
    line = d.part(dash.open(d.conversation_route() + AT, ready="P8"), "landed")
    line.wait_for()
    assert (line.get_attribute("data-step"), line.get_attribute("data-why")) == ("1", "part")


@pytest.mark.parametrize("side", ["before", "after"])
def test_the_sides_part_where_one_sides_tool_failed(dash: Dash, standin: Standin, side: str) -> None:
    """A tool that leaves a step of its own, called on both sides under the same names: it ended in
    an error on one of them, and the agent went on."""
    steps = [step(ASKS, f"assistant: {LOOKUP}"), {"name": "lookup_order", "kind": "tool"}, step(after_call(LOOKUP), "assistant: No.")]
    old, new = pair(standin, steps, steps)
    failed(old if side == "before" else new, 1, "TimeoutError")
    old.update(outcome="resolved", error_type=None)
    new.update(outcome="unresolved", error_type=None)
    assert new["pair"]["first_difference"] is None
    marks(shown(dash), 1)


def test_the_same_failure_on_both_sides_is_no_parting(dash: Dash, standin: Standin) -> None:
    for doc in pair(standin, [step(ASKS, None)], [step(ASKS, None)]):
        failed(doc, 0)
    page = shown(dash)
    assert d.part(page, "landed").count() == 0 and d.part(page, "they-part").count() == 0


def test_the_same_steps_throughout_part_nowhere(dash: Dash, standin: Standin) -> None:
    """The words of an answer may differ, and the arguments of a call: the step is the same one."""
    other = LOOKUP.replace("B44", "B 44")
    pair(standin, REFUSED, [step(ASKS, f"assistant: {other}"), step(after_call(other), "assistant: That was refunded.")])
    page = shown(dash)
    assert d.part(page, "landed").count() == 0 and d.part(page, "they-part").count() == 0
    assert page.locator('[data-marked="true"]').count() == 0


def test_the_same_number_of_steps_can_part_on_the_tool_asked_for(dash: Dash, standin: Standin) -> None:
    """The names of the steps say nothing here, so the server names no step."""
    _, new = pair(standin, REFUNDED, [REFUNDED[0], step(after_call(LOOKUP), f"assistant: {HOLD}"), step(after_call(HOLD), "assistant: Held.")])
    assert new["pair"]["first_difference"] is None
    marks(shown(dash), 1)


@pytest.mark.parametrize("without", ["both", "the other side"])
def test_a_pair_without_text_parts_where_the_names_do(dash: Dash, standin: Standin, without: str) -> None:
    """What a model asked for is known only from its text: with either side's missing, it is not
    said to differ."""
    old, new = pair(standin, REFUSED, REFUNDED)
    for doc in (old, new) if without == "both" else (old,):
        standin.alter("GET", content_of(doc), lambda body, seen: body.update(captured=False, items=[]))
    page = dash.open(d.conversation_route() + AT, ready="P8")
    line = d.part(page, "landed")
    line.wait_for()
    assert (line.get_attribute("data-step"), line.get_attribute("data-why")) == ("2", "part")


def test_a_call_that_decided_it_is_still_where_the_page_opens(dash: Dash, standin: Standin) -> None:
    tool = {"name": "refund", "kind": "tool"}
    _, new = pair(standin, [step(ASKS, "assistant: No.")],
                  [step(ASKS, "assistant: One moment."), step(ASKS, 'assistant: refund({"order": 41})'), tool])
    new["outcome"] = "wrong_refund"
    line = d.part(shown(dash), "landed")
    assert (line.get_attribute("data-step"), line.get_attribute("data-why")) == ("2", "call")
