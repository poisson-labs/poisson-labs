"""Three things the demo's pages show beside what `test_d_demo_story.py` holds: the banner on
the demo's other pages, the customer's message and the tool calls inside the pair, and the link
to the pair's other conversations.

Like `test_d_demo_story.py`, the demo's tests here read the dashboard from the lab's own local
server after `poisson demo` has run once on the story fixture demo.

Pieces these tests find, beside the folder's list (`README.md`): `demo-banner` with
`data-size="line"` on every page of a demo system but the change page; in each side of `pair`,
`customer` (the customer's opening message) and one `tool-call` for each tool the agent called up
to the reply shown, with `data-tool` its name and, on the call a setup rule decided the
conversation by, `data-flag` the outcome; in `pair`, `other-pairs`, the link to the rest of that
request's conversations.
"""

from __future__ import annotations

from typing import Any

import d_support as d
from d_support import ROUTES, Dash, Standin
import test_d_demo_story as told
from test_d_demo_story import Ran, change_page, plain

#: The demo, run once to its end and served: the fixture the story's own tests use.
story = told.story

#: The demo system's pages other than a change's, by page id.
OTHER = {"P1": "/{s}/changes", "P3": "/{s}/runs", "P6": "/{s}/scenarios", "P9": "/{s}/map", "P10": "/{s}/setup"}


def pair_of(ran: Ran) -> tuple[str, dict, dict]:
    """The comparison, and the scenario and pair the change page shows."""
    comparison = ran.comparison()
    scenario, pair = ran.kd.picked_pair(ran.stage, comparison, ran.told().success)
    return scenario, pair, comparison


def shown_pair(page: Any) -> Any:
    shown = d.part(page, "pair")
    d.part(page, "reply", shown.locator('[data-side="after"]')).wait_for()
    return shown


def test_the_demos_other_pages_hold_the_banner_as_one_line(story: Ran, browser: Any) -> None:
    """Every page of a demo system but the change page holds the banner once, one line tall,
    above the page's title: that this is the keyless demo, the model and the day its replies
    were recorded, and a link to what the edit did."""
    system, number = story.ok().shown.address()[2:]
    recorded = story.told().manifest["recorded"]
    tall = d.box(d.part(change_page(story, browser), "demo-banner"))["h"]
    for page_id, route in OTHER.items():
        page = story.open(browser, route.format(s=system), page_id)
        banner = d.part(page, "demo-banner")
        banner.wait_for()
        assert banner.count() == 1 and banner.get_attribute("data-size") == "line", page_id
        said = d.text_of(banner)
        assert "demo" in said.lower() and recorded["models"]["agent"] in said and recorded["at"][:10] in said, (page_id, said)
        assert banner.locator(f'a[href$="/{system}/changes/{number}"]').count() == 1, (page_id, said)
        box = d.box(banner)
        assert box["h"] <= 44 and box["h"] < tall / 2, (page_id, box, tall)
        assert box["y"] < d.box(d.part(page, "title"))["y"], page_id


def test_the_change_page_holds_the_whole_banner_and_no_line(story: Ran, browser: Any) -> None:
    """The change page holds the banner once, whole: it is not also given the one-line form."""
    page = change_page(story, browser)
    shown_pair(page)
    assert d.part(page, "demo-banner").count() == 1 and d.part(page, "demo-banner").get_attribute("data-size") != "line"


def test_a_system_that_is_no_demo_has_no_banner_on_its_other_pages(dash: Dash, standin: Standin) -> None:
    """A system with no demo record has no banner on any page."""
    for page_id in ("P1", "P3", "P6", "P10"):
        page = dash.open(ROUTES[page_id], ready=page_id)
        dash.settle()
        assert d.part(page, "demo-banner").count() == 0, page_id


def test_each_side_of_the_pair_holds_the_customers_message_and_the_tools_called(story: Ran, browser: Any) -> None:
    """Inside the pair, the side before the edit opens with the customer's message, word for word
    as the setup file gives that request's input; the side after says it is the same message.
    Each side lists the tools the agent called up to the reply shown, in the row's own order, and
    the call the deciding rule names is marked with the outcome it gave, on the side after only."""
    page = change_page(story, browser)
    scenario, pair, comparison = pair_of(story)
    told, stage = story.told(), story.stage
    shown = shown_pair(page)
    before, after = shown.locator('[data-side="before"]'), shown.locator('[data-side="after"]')
    asked = plain(told.scenario(scenario)["input"])
    assert plain(d.part(page, "customer", before).inner_text()).endswith(asked), d.text_of(before)
    assert "the same message" in d.text_of(d.part(page, "customer", after)), d.text_of(after)
    named = {}
    for side, on_page in (("before", before), ("after", after)):
        row = stage.get(f"/runs/{story.kd.q(comparison['runs'][side]['name'])}/rows/{story.kd.q(pair[side]['row'])}")
        calls = d.part(page, "tool-call", on_page)
        named[side] = [calls.nth(i).get_attribute("data-tool") for i in range(calls.count())]
        assert named[side] == row["tools_called"][:len(named[side])], (side, named[side], row["tools_called"])
        for i in range(calls.count()):
            assert named[side][i] in d.words(calls.nth(i).inner_text()), side
    rule, _ = told.deciding_rule(scenario, pair["after"]["outcome"])
    assert rule["value"] in named["after"], (rule, named)
    flagged = after.locator('[data-piece="tool-call"][data-flag]')
    assert flagged.count() >= 1 and {flagged.nth(i).get_attribute("data-tool") for i in range(flagged.count())} == {rule["value"]}
    assert flagged.first.get_attribute("data-flag") == pair["after"]["outcome"] and pair["after"]["outcome"] in d.text_of(flagged.first)
    assert before.locator('[data-piece="tool-call"][data-flag]').count() == 0


def test_see_the_other_pairs_counts_them_and_leads_to_that_requests_row(story: Ran, browser: Any) -> None:
    """The pair ends with "See the other N pairs", N the rest of that request's conversations as
    the server's rows count them. It leads to that request's row of "Every conversation", which
    holds a square for each conversation on each side."""
    page = change_page(story, browser)
    scenario, _, comparison = pair_of(story)
    pairs = [one for one in story.stage.items(f"/comparisons/{story.kd.q(comparison['name'])}/rows") if one["scenario"] == scenario]
    assert len(pairs) > 1, "the fixture holds one conversation of the request: there is no other pair to count"
    shown = shown_pair(page)
    link = d.part(page, "other-pairs", shown)
    rest = len(pairs) - 1
    assert link.count() == 1 and d.words(link.inner_text()).startswith(f"See the other {rest} pair{'' if rest == 1 else 's'}"), d.text_of(link)
    link.click()
    row = d.part(page, "every-conversation").locator(f'[data-row="{scenario}"]')
    in_view = ("""id => {
        const row = document.querySelector('[data-piece="every-conversation"] [data-row="' + id + '"]');
        if (!row) return false;
        const box = row.getBoundingClientRect();
        return box.top >= 0 && box.top < window.innerHeight;
    }""")
    page.wait_for_function(in_view, arg=scenario)
    for side in ("before", "after"):
        assert row.locator(f'[data-piece="cells"][data-side="{side}"] [data-cell]').count() == len(pairs), side
