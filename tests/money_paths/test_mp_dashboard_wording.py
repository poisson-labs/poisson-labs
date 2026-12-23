"""The change page words with a paid model only when its button is pressed, once.

With an API wording model the page asks for the wording without `ask`: it shows the tool's own
lines and, when the answer carries an `offer`, a button that names the model and roughly what
one call costs. Only a press on it asks with `ask: true`, once; the sentence then shows in the
button's place. A sentence already kept shows with no button and no second call. With no offer
(the model on this machine, or none) there is no button.

As the dashboard's own tests do, each test drives the dashboard's files in real browser engines
through Playwright, against the stand-in API on loopback. Nothing here calls a model.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Iterator

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "f0_dashboard"))

import d_support as d  # noqa: E402
from d_support import ENGINES, SWAP, Dash, Standin  # noqa: E402

pytest.importorskip("playwright.sync_api", reason="the dashboard's tests drive real browsers through Playwright")


#: The change's page with "How sure" open: the tool's lines, the button and the worded sentence
#: are inside it, and it is closed until asked for. `?stats=1` asks.
SWAP_PAGE = d.change_route(SWAP) + "?stats=1"


# ---------------------------------------------------------------- F0's fixtures, for this file

@pytest.fixture(scope="module")
def playwright_driver() -> Iterator[Any]:
    d.must_be_built()
    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        yield driver


@pytest.fixture(scope="module", params=ENGINES)
def engine(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(scope="module")
def browser(playwright_driver: Any, engine: str) -> Iterator[Any]:
    launched = getattr(playwright_driver, engine).launch()
    yield launched
    launched.close()


@pytest.fixture
def standin() -> Iterator[Standin]:
    server = Standin(d.dashboard_folder(), "base").start()
    yield server
    server.stop()


@pytest.fixture
def dash(standin: Standin, browser: Any, engine: str) -> Iterator[Dash]:
    driver = Dash(standin, browser, engine)
    yield driver
    driver.close()
    assert not standin.problems, "the page asked what a server refuses:\n" + "\n".join(standin.problems[:20])
    assert not driver.foreign, f"the page asked another origin: {driver.foreign[:10]}"
    assert not driver.errors, "a script failed:\n" + "\n".join(driver.errors[:20])


OFFER = {"model": "gpt-6.2-sol", "provider": "openai", "about_usd": "0.0312"}
SAID = "The verdict is higher."
BY = {"model": "gpt-6.2-sol", "where": "through OpenAI's API"}


def script(standin: Standin, *, offer: Any, kept: Any = None) -> None:
    """Answer the wording call as a server with an API model does: an offer with no `ask`, the
    sentence with `ask: true`; with `kept`, the kept sentence at once."""
    record = d.comparison(standin, SWAP)["id"]
    lines = d.wording(standin, SWAP)["lines"]

    def answer(seen: Any) -> dict:
        body = seen.body or {}
        if body.get("record") != record:
            return d.wording_any(standin, seen)
        plain = {"schema": "poisson.api.wording/1", "sentence": None, "worded_by": None, "checked": None, "lines": lines, "offer": offer, "kept": False}
        if kept is not None:
            return {**plain, "sentence": kept, "worded_by": BY, "checked": True, "offer": None, "kept": True}
        if body.get("ask") is True:
            return {**plain, "sentence": SAID, "worded_by": BY, "checked": True, "offer": None}
        return plain

    standin.answer("POST", "/wording", 200, answer)


def asked(standin: Standin) -> list[dict]:
    record = d.comparison(standin, SWAP)["id"]
    return [r.body for r in standin.calls("O41") if (r.body or {}).get("record") == record]


def button(page: Any) -> Any:
    return page.locator('main [data-piece="word-with"]')


def test_with_an_offer_the_page_shows_a_button_and_asks_nothing_until_it_is_pressed(dash: Dash, standin: Standin) -> None:
    script(standin, offer=OFFER)
    page = dash.open(SWAP_PAGE, ready="P2")
    assert page.locator('main [data-piece="line"]').count() > 0, "the tool's lines are not shown"
    assert d.words(button(page).inner_text()) == "Word this with gpt-6.2-sol · about $0.0312"
    assert page.locator('main [data-piece="worded"]').count() == 0
    assert all(body.get("ask") is not True for body in asked(standin)), "the page asked the model before the button was pressed"


def test_a_press_asks_once_and_shows_the_sentence_in_the_buttons_place(dash: Dash, standin: Standin) -> None:
    script(standin, offer=OFFER)
    page = dash.open(SWAP_PAGE, ready="P2")
    button(page).click()
    worded = page.locator('main [data-piece="worded"]')
    worded.wait_for()
    assert d.words(worded.inner_text()) == SAID
    assert "gpt-6.2-sol" in d.words(page.locator('main [data-piece="worded-by"]').inner_text())
    assert button(page).count() == 0, "the button stays after the sentence is shown"
    assert [body for body in asked(standin) if body.get("ask") is True] == [{"record": d.comparison(standin, SWAP)["id"], "part": "verdict", "ask": True}]


def test_a_model_with_no_price_is_offered_with_no_figure(dash: Dash, standin: Standin) -> None:
    script(standin, offer={**OFFER, "model": "a-model-with-no-row", "about_usd": None})
    page = dash.open(SWAP_PAGE, ready="P2")
    assert d.words(button(page).inner_text()) == "Word this with a-model-with-no-row · price not known"


def test_a_kept_sentence_shows_with_no_button_and_no_ask(dash: Dash, standin: Standin) -> None:
    script(standin, offer=None, kept=SAID)
    page = dash.open(SWAP_PAGE, ready="P2")
    assert d.words(page.locator('main [data-piece="worded"]').inner_text()) == SAID
    assert button(page).count() == 0
    assert all(body.get("ask") is not True for body in asked(standin))


def test_with_no_offer_there_is_no_button(dash: Dash, standin: Standin) -> None:
    script(standin, offer=None)
    page = dash.open(SWAP_PAGE, ready="P2")
    assert page.locator('main [data-piece="line"]').count() > 0
    assert button(page).count() == 0
    assert all(body.get("ask") is not True for body in asked(standin))
