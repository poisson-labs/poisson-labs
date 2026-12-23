"""The page remembered for the next link is one a person can open.

`poisson up` prints a one-time link that names no page; it lands on the page a browser with no
session last asked for. A real browser asks for more than the page a person pasted: an icon, a
file of its own tools', a page it guesses will be wanted. And an address can be mistyped. None of
those is where the person meant to go, so none takes the place of the page they asked for.
"""

from __future__ import annotations

import urllib.parse

import pytest
from f0_support import Lab, send

#: What Chrome sends with a page a person opens, and with the icon it then asks for by itself.
PAGE = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8", "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-User": "?1", "Sec-Fetch-Dest": "document"}
ICON = {"Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8", "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "no-cors", "Sec-Fetch-Dest": "image"}
TOOLS = {"Accept": "*/*", "Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "no-cors", "Sec-Fetch-Dest": "empty"}


def lands(lab: Lab) -> str:
    made = lab.api.post("/session/code").must_be(201).json
    assert urllib.parse.urlsplit(made["url"]).path == "/"
    reply = send("GET", made["url"], {}, None)
    assert reply.status == 302, reply.status
    return reply.header("location")


def test_what_chrome_sends_in_its_order_lands_on_the_pasted_page(lab: Lab) -> None:
    """The page, then the icon, then the file its developer tools look for."""
    page = lab.backend.pages[1]
    send("GET", page, dict(PAGE), None)
    send("GET", lab.origin + "/favicon.ico", {**ICON, "Referer": page}, None)
    send("GET", lab.origin + "/.well-known/appspecific/com.chrome.devtools.json", dict(TOOLS), None)
    assert lands(lab) == page.removeprefix(lab.origin)


def test_a_page_chrome_fetches_ahead_is_not_the_page_asked_for(lab: Lab) -> None:
    """As an address is typed, Chrome may fetch the page it expects, and marks the request."""
    page = lab.backend.pages[1]
    send("GET", page, dict(PAGE), None)
    send("GET", lab.backend.pages[2], {**PAGE, "Sec-Purpose": "prefetch;prerender"}, None)
    assert lands(lab) == page.removeprefix(lab.origin)


@pytest.mark.parametrize("n", range(12))
def test_every_page_of_the_dashboard_is_remembered(lab: Lab, n: int) -> None:
    page = lab.backend.pages[n]
    send("GET", page, dict(PAGE), None)
    assert lands(lab) == page.removeprefix(lab.origin)


NO_PAGE = ["/index.html", "/apple-touch-icon.svg", "/api/v1/systems", "/_dashboard/core.js", "/_dashboard/nothing.js", "/no-such-system",
           "/no-such-system/changes", "/{s}/nonsense", "/{s}/changes/999999", "/{s}/changes/1/more", "/{s}/runs/no-such-run",
           "/{s}/runs/no-such-run/conversations/a:1", "/{s}/baselines/no-such-run", "/{s}/scenarios/no-such-scenario", "/systems/more",
           "/cloud/more"]


@pytest.mark.parametrize("path", NO_PAGE)
def test_an_address_that_is_no_page_here_is_not_remembered(lab: Lab, path: str) -> None:
    """Asked for as a page, with nothing in the request to tell it from one: what the person
    opened before it is still where the link lands."""
    page = lab.backend.pages[1]
    send("GET", page, dict(PAGE), None)
    send("GET", lab.origin + path.replace("{s}", lab.s), dict(PAGE), None)
    assert lands(lab) == page.removeprefix(lab.origin)


def test_a_plans_page_is_remembered(lab: Lab) -> None:
    """The page a person approves a run on, which the terminal and a coding agent both print."""
    plan = lab.api.post(f"/systems/{lab.s}/plans", {"kind": "compare", "where": "this_machine"}).must_be(201).json
    page = f"/{lab.s}/runs/{plan['name']}"
    send("GET", lab.origin + page, dict(PAGE), None)
    assert lands(lab) == page


def test_the_query_of_the_page_is_kept(lab: Lab) -> None:
    page = lab.backend.pages[1].removeprefix(lab.origin) + "?tab=code"
    send("GET", lab.origin + page, dict(PAGE), None)
    assert lands(lab) == page
