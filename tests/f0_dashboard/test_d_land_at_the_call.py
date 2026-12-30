"""The change page's two links to the quoted conversation open it at the step that decided it.

A conversation's page can be ten thousand pixels tall, and most of its first steps are prompts.
"Read a failing conversation" and "Read both conversations, step by step" open it with
`?at=decided`: at the tool call the setup file's rule decided the outcome by, or, where no call
is known to have decided it, at the first step the two sides differ in. There a line that stays
in view says which step it is and why, holds the way back to the top, and has the names of the
two columns under it. An address without `at` or `step` opens at the top, as it did.

A call is named as the one that decided only where the setup's own rules show it: the first rule
that matches decides, and a conversation that ended in an error is decided by no call. A rule the
page cannot check that gives the same outcome leaves it unknown, and the page then opens where the
sides part: a rule on what a result or a reply held, earlier in the file, or one on an exception
(which a row does not give) anywhere in it, as an error is asked of those rules alone.

Held on a system that is no demo (the stand-in's model swap, its texts made long) and on the
real recording.

Pieces these tests find, beside the folder's list (`README.md`): `landed`, the line above the
steps, with `data-step` (counted from 0, as `[data-step]` counts) and `data-why` (`call`, `part`
or `asked`), holding the button `to-top`; the step landed at is `[data-step][data-marked="true"]`.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import d_support as d
import test_d_demo_story as told
from d_support import Dash, Standin
from test_d_demo_story import Ran, change_page
from test_d_proves_documents import alter_prove, cell_of

TESTS = Path(__file__).resolve().parents[1]
if str(TESTS / "keyless_demo") not in sys.path:
    sys.path.append(str(TESTS / "keyless_demo"))

real = told.real

AT = "?at=decided"
ROWS = r"/comparisons/cs-agents-compare-12/rows"
CONTENT = r"/runs/[^/]+/rows/[^/]+/content"
LINKS = {"the first action": d.primary, "the pair's own link": lambda page: d.part(page, "open-conversation")}

#: The conversation of the swap these tests open: greet, find_order, policy_check, refund. The
#: baseline's has the first two, so the sides part at the third, before the refund.
REFUND, PARTS = 3, 2


def rule(outcome: str, when: str, value: Any = None, scenarios: list[str] | None = None) -> dict:
    return {"outcome": outcome, "when": when, "value": value, "scenarios": scenarios, "line": 40, "cite": None}


BY_THE_REFUND = [rule("resolved", "ended", "goal_met"), rule("wrong_refund", "tool_called", "refund", [d.SCENARIO])]


def got_worse(standin: Standin, rules: list[dict]) -> tuple[dict, dict]:
    """The model swap made a change that got worse: its refund conversation resolved on the
    baseline, where no step failed, and not after the change, the setup's rules are `rules`, and
    every kept text is long, as a real prompt is. Gives both rows' documents, to edit in place."""
    after = d.row_doc(standin, d.SWAP_RUN, d.row_of(standin))
    before = standin.get(f"/runs/{after['pair']['run']}/rows/{after['pair']['row']}")
    assert [s["name"] for s in after["steps"]] == ["greet", "find_order", "policy_check", "refund"], after["steps"]
    assert len(before["steps"]) == PARTS == after["pair"]["first_difference"] and after["error_type"] is None
    before.update(outcome="resolved", error_type=None)
    for span in before["spans"]:
        span.update(status="ok", error_type=None)
    alter_prove(standin, lambda prove: cell_of(prove).update(verdict="worse"))

    def pairs(body: dict, seen: Any) -> None:
        for pair in body["items"]:
            if pair["scenario"] == d.SCENARIO and pair["seed"] == d.SEED:
                pair["before"]["outcome"] = "resolved"

    standin.alter("GET", ROWS, pairs)
    standin.get(f"/systems/{d.S}/setup")["parsed"]["outcomes"]["rules"] = rules

    def long(body: dict, seen: Any) -> None:
        for item in body.get("items") or []:
            item["content"]["text"] += "\n" + "\n".join(f"line {n} of a long prompt" for n in range(60))

    standin.alter("GET", CONTENT, long)
    return before, after


def read(page: Any) -> Any:
    page.wait_for_selector('main[data-page="P8"]:not([data-state="loading"])')
    page.wait_for_selector('[data-piece="transcript"][data-state="text"] [data-step]')
    return d.part(page, "transcript")


def scrolled(page: Any) -> float:
    return page.evaluate("() => window.scrollY")


def in_view(page: Any, locator: Any) -> bool:
    held, tall = d.box(locator), page.evaluate("() => window.innerHeight")
    return 0 <= held["y"] and held["y"] + held["h"] <= tall


def landed(page: Any, step: int, why: str) -> None:
    """The page stands at `step` of the opened conversation: that step's row starts in the upper
    half of the window, the two sides are beside each other under their names, and the line above
    says which step it is and holds the way back to the top."""
    transcript = read(page)
    marked = transcript.locator('[data-step][data-marked="true"]')
    assert marked.evaluate_all("cs => cs.map(c => Number(c.dataset.step))") == [step]
    page.wait_for_function("() => window.scrollY > 0")
    tall = page.evaluate("() => window.innerHeight")
    line = d.part(page, "landed")
    assert line.count() == 1 and in_view(page, line) and (line.get_attribute("data-step"), line.get_attribute("data-why")) == (str(step), why)
    heads = transcript.locator('.hd[data-column="before"], .hd[data-column="after"]')
    assert heads.count() == 2 and all(in_view(page, heads.nth(i)) for i in range(2)), "the names of the two sides are out of view"
    under = max(d.box(heads.nth(i))["y"] + d.box(heads.nth(i))["h"] for i in range(2))
    at = d.box(marked)
    assert under - 1 <= at["y"] < tall / 2, f"the step starts at {at['y']}, under heads that end at {under}, in a window {tall} tall"
    other = d.box(transcript.locator(f'[data-pair-step="{step}"]'))
    assert abs(other["y"] - at["y"]) < 1 and other["x"] != at["x"], "the two sides of the step are not beside each other"
    said = d.words(line.inner_text())
    assert re.search(rf"\bstep {step + 1}\b", said), said
    top = d.part(page, "to-top", line)
    assert top.count() == 1 and "Back to the top" in d.words(top.inner_text()) and in_view(page, top)


def back_to_the_top(page: Any) -> None:
    d.part(page, "to-top").click()
    page.wait_for_function("() => window.scrollY === 0")
    assert in_view(page, d.part(page, "title"))


# ================================================================ a system that is no demo

@pytest.mark.parametrize("which", list(LINKS))
def test_both_links_open_the_conversation_at_the_call_that_decided_it(dash: Dash, standin: Standin, which: str) -> None:
    """The setup's rule counts a call of `refund` as the failure: each link lands on that call,
    which is past the step the two sides part at, and the line names it."""
    got_worse(standin, BY_THE_REFUND)
    page = dash.open(d.change_route(d.SWAP), ready="P2")
    LINKS[which](page).click()
    landed(page, REFUND, "call")
    said = d.words(d.part(page, "landed").inner_text())
    assert "refund" in said and "decided" in said, said
    back_to_the_top(page)


def test_the_links_hold_the_address_before_the_pairs_text_is_read(dash: Dash, standin: Standin) -> None:
    """The text of the pair is read after the page is shown. A person who clicks before it is
    there lands at the same place: neither link's address waits for it, and neither changes."""
    got_worse(standin, BY_THE_REFUND)
    held = standin.hold("GET", CONTENT)
    page = dash.open(d.change_route(d.SWAP), ready=None)
    d.part(page, "open-conversation").wait_for()
    early = [link(page).get_attribute("href") for link in LINKS.values()]
    assert early == [d.conversation_route() + AT] * 2, early
    held.release()
    d.part(page, "reply").or_(d.part(page, "no-reply")).first.wait_for()
    assert [link(page).get_attribute("href") for link in LINKS.values()] == early


def an_error(before: dict, after: dict) -> None:
    after["error_type"] = "TimeoutError"


def the_agent_raised(before: dict, after: dict) -> None:
    """How the server gives a conversation whose agent raised: `app_error`, and no error type."""
    after["outcome"] = "app_error"


def nothing(before: dict, after: dict) -> None:
    pass


@pytest.mark.parametrize(("rules", "change"), [
    ([rule("wrong_refund", "ended", "gave_up")], nothing),
    ([], nothing),
    (BY_THE_REFUND, an_error),
    ([rule("app_error", "tool_called", "refund")], the_agent_raised),
    ([rule("wrong_refund", "exception", "RefundFailed"), *BY_THE_REFUND], nothing),
    ([*BY_THE_REFUND, rule("wrong_refund", "exception", "RefundFailed")], nothing),
    ([rule("wrong_refund", "tool_called", "refund", ["another-request"])], nothing),
    ([rule("wrong_refund", "result_contains", "refunded"), *BY_THE_REFUND], nothing),
    ([rule("wrong_refund", "tool_called")], nothing),
    ([rule("resolved", "tool_called", "find_order"), *BY_THE_REFUND], nothing),
], ids=["how it ended", "the default outcome", "an error", "the agent raised", "an exception rule that may have decided",
        "a later exception rule that may have decided", "a rule of another request", "an earlier rule that may have decided",
        "a rule that names no tool", "rules changed since the run"])
def test_where_no_call_is_known_to_have_decided_it_opens_where_the_sides_part(
        dash: Dash, standin: Standin, rules: list[dict], change: Callable[[dict, dict], None]) -> None:
    change(*got_worse(standin, rules))
    page = dash.open(d.change_route(d.SWAP), ready="P2")
    d.primary(page).click()
    landed(page, PARTS, "part")
    said = d.words(d.part(page, "landed").inner_text())
    assert "decided" not in said and "part" in said, said


def test_an_earlier_rule_that_did_not_match_leaves_the_call_the_one_that_decided(dash: Dash, standin: Standin) -> None:
    """Rules before the call's that the page can see did not match: a tool that was not called, a
    tool that had to be missing and was called, and two of another outcome."""
    got_worse(standin, [rule("escalated", "exception", "TimeoutError"), rule("wrong_refund", "tool_called", "cancel_order"),
                        rule("wrong_refund", "tool_not_called", "find_order"), rule("escalated", "result_contains", "a person"), *BY_THE_REFUND])
    page = dash.open(d.conversation_route() + AT, ready="P8")
    landed(page, REFUND, "call")


def test_a_tool_called_twice_opens_at_its_first_call(dash: Dash, standin: Standin) -> None:
    _, after = got_worse(standin, BY_THE_REFUND)
    after["steps"].append({"name": "refund", "kind": "tool"})
    page = dash.open(d.conversation_route() + AT, ready="P8")
    landed(page, REFUND, "call")


def test_a_side_that_stopped_first_opens_at_the_step_it_does_not_have(dash: Dash, standin: Standin) -> None:
    """The baseline's conversation is the first two steps of the change's: opened from the
    baseline's side, the two part at a step only the other side has."""
    before, _ = got_worse(standin, [])
    assert before["pair"]["first_difference"] == len(before["steps"])
    page = dash.open(d.conversation_route(d.BASE) + AT, ready="P8")
    landed(page, PARTS, "part")
    assert "no step" in d.words(d.part(page, "transcript").locator('[data-marked="true"]').inner_text())


def test_with_no_call_and_no_parting_it_opens_at_the_top(dash: Dash, standin: Standin) -> None:
    _, after = got_worse(standin, [])
    after["pair"]["first_difference"] = None
    page = dash.open(d.conversation_route() + AT, ready="P8")
    read(page)
    standin.settle()
    assert scrolled(page) == 0 and d.part(page, "landed").count() == 0 and page.locator('[data-marked="true"]').count() == 0


def test_a_plain_link_opens_at_the_top(dash: Dash, standin: Standin) -> None:
    """From far down a long change page, a square of "Every conversation" opens its conversation
    at the top, with no step marked and no line about one."""
    got_worse(standin, BY_THE_REFUND)
    page = dash.open(d.change_route(d.SWAP), ready="P2")
    square = d.part(page, "every-conversation").locator(f'a[data-cell][href="{d.conversation_route()}"]').first
    square.scroll_into_view_if_needed()
    square.click()
    transcript = read(page)
    standin.settle()
    assert d.path_of(page) == d.conversation_route()
    assert scrolled(page) == 0 and in_view(page, d.part(page, "title"))
    assert d.part(page, "landed").count() == 0 and transcript.locator('[data-marked="true"]').count() == 0


def test_a_step_named_in_the_address_is_landed_at_too(dash: Dash, standin: Standin) -> None:
    got_worse(standin, BY_THE_REFUND)
    page = dash.open(d.conversation_route(step="2"), ready="P8")
    landed(page, 1, "asked")
    assert "decided" not in d.words(d.part(page, "landed").inner_text())
    back_to_the_top(page)


def test_a_conversation_whose_text_was_not_kept_opens_at_the_call_by_its_steps(dash: Dash, standin: Standin) -> None:
    got_worse(standin, BY_THE_REFUND)
    standin.answer("GET", CONTENT, 200, {"schema": "poisson.api.content/1", "captured": False, "setting": "[capture] content", "items": []})
    page = dash.open(d.conversation_route() + AT, ready="P8")
    page.wait_for_selector('[data-piece="transcript"][data-state="no-text"] [data-step]')
    marked = page.locator('[data-marked="true"]')
    assert marked.count() == 1 and marked.get_attribute("data-step") == str(REFUND)
    assert d.part(page, "landed").get_attribute("data-why") == "call"


def test_on_a_narrow_window_the_line_stays_and_the_step_is_under_it(dash: Dash, standin: Standin) -> None:
    """At a phone's width the columns are one under another, so their names do not stay in view;
    the line and the way back do, and the step landed at is in the window under them."""
    got_worse(standin, BY_THE_REFUND)
    page = dash.open(d.conversation_route() + AT, ready="P8", width=390, height=800)
    read(page)
    page.wait_for_function("() => window.scrollY > 0")
    line, marked = d.part(page, "landed"), page.locator('[data-marked="true"]')
    assert in_view(page, line) and in_view(page, d.part(page, "to-top"))
    held = d.box(line)
    assert held["y"] + held["h"] - 1 <= d.box(marked)["y"] < 400, (held, d.box(marked))
    assert not d.scrolls_sideways(page)
    back_to_the_top(page)


# ================================================================ the real recording

@pytest.mark.parametrize("which", list(LINKS))
def test_on_the_real_recording_both_links_land_at_the_flagged_call(real: Ran, browser: Any, which: str) -> None:
    """The change page flags one tool call of the quoted conversation; each link opens that
    conversation standing at that call, and its result is the next step's to read."""
    page = change_page(real, browser)
    flagged = d.part(page, "pair").locator('[data-side="after"] [data-piece="tool-call"][data-flag]')
    flagged.wait_for()
    name = flagged.get_attribute("data-tool")
    LINKS[which](page).click()
    transcript = read(page)
    marked = transcript.locator('[data-marked="true"]')
    assert marked.locator(":scope > div > code").first.inner_text() == name
    landed(page, int(marked.get_attribute("data-step")), "call")
    assert name in d.words(d.part(page, "landed").inner_text())
    back_to_the_top(page)


def test_on_the_real_recording_each_way_of_failing_opens_at_its_call_or_where_the_sides_part(real: Ran, browser: Any) -> None:
    """One conversation of the change for each request, outcome and way it ended (an error or
    none): where the setup's rule on a tool decided it, the page opens at that tool's first
    call, and otherwise at the step the server says the two sides part at."""
    comparison, system = real.ok().comparison(), real.shown.address()[2]
    run, success = comparison["runs"]["after"]["name"], real.told().success
    rules = real.stage.get(f"/systems/{real.kd.q(system)}/setup")["parsed"]["outcomes"]["rules"]
    seen: dict[tuple, str] = {}
    for pair in real.stage.items(f"/comparisons/{real.kd.q(comparison['name'])}/rows"):
        if not pair["after"] or pair["after"]["outcome"] == success:
            continue
        doc = real.stage.get(f"/runs/{real.kd.q(run)}/rows/{real.kd.q(pair['after']['row'])}")
        kind = (doc["scenario"], doc["outcome"], doc["error_type"])
        if kind in seen:
            continue
        by_tool = [r["value"] for r in rules if r["when"] == "tool_called" and r["outcome"] == doc["outcome"]
                   and doc["scenario"] in (r["scenarios"] or [doc["scenario"]]) and r["value"] in doc["tools_called"] and doc["error_type"] is None]
        step = [s["name"] for s in doc["steps"]].index(by_tool[0]) if by_tool else doc["pair"]["first_difference"]
        seen[kind] = "call" if by_tool else "part"
        page = real.open(browser, f"/{system}/runs/{run}/conversations/{doc['scenario']}:{doc['seed']}", "P8")
        page.goto(page.url.split("?")[0] + AT)
        landed(page, step, seen[kind])
        page.context.close()
    assert set(seen.values()) == {"call", "part"}, seen
