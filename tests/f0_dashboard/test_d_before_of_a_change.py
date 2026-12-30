"""A baseline's conversation opened from a change is shown beside that change's.

One baseline is the Before side of every change measured against it, and the server pairs its
conversations with the newest of them. A link on an older change's page, or on the page of one of
its conversations, says which change it is of (`?change=<comparison>`), and the page it opens has
that change's After side.
"""

from __future__ import annotations

from typing import Any

import pytest

import d_support as d
from d_support import BASE, S, SCENARIO, SEED, SWAP, SWAP_RUN, Dash, Standin

OLDER, OLDER_RUN = d.WORSE, f"{S}-arm-9"
ENDED = {OLDER_RUN: "ended_in_the_older", SWAP_RUN: "ended_in_the_newest"}


def pair_in(standin: Standin, change: str, scenario: str = SCENARIO, seed: int = SEED) -> dict:
    return next(p for p in standin.lists[f"/comparisons/{change}/rows"]["items"] if (p["scenario"], p["seed"]) == (scenario, seed))


@pytest.fixture
def two(standin: Standin) -> Standin:
    """The newest change and an older one on one baseline: the same conversation ended another way
    in each. The older one's is the newest one's document under its own id."""
    newest = d.row_doc(standin, SWAP_RUN, d.row_of(standin))
    text = standin.get(f"/runs/{SWAP_RUN}/rows/{newest['id']}/content")
    row = d.row_of(standin, OLDER_RUN)
    older = {**d.clone(newest), "id": row["id"], "pair": {**newest["pair"], "run": BASE}}
    assert newest["pair"]["run"] == BASE and newest["pair"]["row"] == pair_in(standin, OLDER)["before"]["row"]
    assert d.row_doc(standin, BASE, d.row_of(standin, BASE))["pair"]["run"] == SWAP_RUN, "the server pairs with the newest"
    newest["outcome"], older["outcome"] = ENDED[SWAP_RUN], ENDED[OLDER_RUN]
    standin.put(f"/runs/{OLDER_RUN}/rows/{row['id']}", older)
    standin.put(f"/runs/{OLDER_RUN}/rows/{row['id']}/content", d.clone(text))
    standin.alter("GET", f"/runs/{OLDER_RUN}", lambda body, seen: body.update(captured=d.clone(standin.get(f"/runs/{SWAP_RUN}")["captured"])))
    return standin


def read(page: Any) -> Any:
    page.wait_for_selector('main[data-page="P8"]:not([data-state="loading"])')
    page.wait_for_selector('[data-piece="transcript"][data-state="text"] [data-step]')
    return page


def before_square(dash: Dash, standin: Standin, change: str) -> Any:
    """The Before square of the pair on the change's page."""
    page = dash.open(d.change_route(change), ready="P2")
    at = [p["seed"] for p in standin.lists[f"/comparisons/{change}/rows"]["items"] if p["scenario"] == SCENARIO].index(SEED)
    return page, d.part(page, "every-conversation").locator(f'[data-row="{SCENARIO}"] [data-side="before"] [data-cell]').nth(at)


def beside(page: Any, run: str) -> None:
    """The baseline's conversation stands beside `run`'s: how the two ended, and the way there."""
    read(page)
    assert d.path_of(page).split("?")[0] == d.conversation_route(BASE)
    assert d.part(page, "side-line").get_attribute("data-side") == "before"
    ended = d.words(d.part(page, "sides-ended").inner_text())
    after = ended.split("After:")[1]
    assert ENDED[run] in after and not any(word in ended for other, word in ENDED.items() if other != run), ended
    assert d.route_of(d.part(page, "other-side").get_attribute("href")).split("?")[0] == d.conversation_route(run)


@pytest.mark.parametrize("change, run", [(OLDER, OLDER_RUN), (SWAP, SWAP_RUN)], ids=["an older change", "the newest"])
def test_a_before_square_opens_beside_the_change_it_is_on(dash: Dash, two: Standin, change: str, run: str) -> None:
    page, square = before_square(dash, two, change)
    square.click()
    beside(page, run)


def test_the_way_to_the_before_side_and_back_stays_in_the_change(dash: Dash, two: Standin) -> None:
    page = read(dash.open(d.conversation_route(OLDER_RUN), ready="P8"))
    d.part(page, "other-side").click()
    page.wait_for_url(lambda url: f"/runs/{BASE}/" in url)
    beside(page, OLDER_RUN)
    d.part(page, "other-side").click()
    page.wait_for_url(lambda url: f"/runs/{OLDER_RUN}/" in url)
    assert ENDED[OLDER_RUN] in d.words(d.part(read(page), "sides-ended").inner_text()).split("After:")[1]


def test_the_next_failing_conversation_stays_in_the_change(dash: Dash, two: Standin) -> None:
    page = read(dash.open(d.conversation_route(BASE, change=OLDER), ready="P8"))
    page.wait_for_function("() => /Next failing conversation/.test(document.querySelector('main').textContent)")
    link = page.get_by_role("link", name="Next failing conversation")
    assert link.get_attribute("href").endswith(f"?change={OLDER}"), link.get_attribute("href")


def test_a_conversation_the_change_has_no_other_side_of_stands_alone(dash: Dash, two: Standin) -> None:
    """The change ran no such conversation: another change's is not put in its place."""
    pair_in(two, OLDER)["after"] = None
    page, square = before_square(dash, two, OLDER)
    square.click()
    read(page)
    assert d.path_of(page).split("?")[0] == d.conversation_route(BASE)
    assert not d.part(page, "side-line").count() and not d.part(page, "sides-ended").count()
    assert not any(word in d.main_text(page) for word in ENDED.values())


def test_a_change_that_cannot_be_read_is_not_replaced_by_the_newest(dash: Dash, two: Standin) -> None:
    page = read(dash.open(d.conversation_route(BASE, change=f"{S}-compare-404"), ready="P8"))
    assert not d.part(page, "side-line").count() and ENDED[SWAP_RUN] not in d.main_text(page)


def test_an_address_that_names_no_change_has_the_newest_beside_it(dash: Dash, two: Standin) -> None:
    beside(dash.open(d.conversation_route(BASE), ready="P8"), SWAP_RUN)
