"""The address a person was given opens the page it names, with no code in it.

A browser with no session is told that the page opens from the terminal: `poisson up` prints a
one-time link. That link names no page (`/?code=…`), so it used to land on the list of changes,
whatever address the person had pasted. The server now remembers the page a browser with no
session last asked for, and the next one-time link that names no page of its own lands there.

What this must not do: let anybody in. A session is still made only by a one-time code; the
remembered page is an address and nothing else, kept in memory for ten minutes and given once.
"""

from __future__ import annotations

import urllib.parse

import pytest
from f0_support import OPENS_FROM_TERMINAL, Lab, send, words_of


def landing(lab: Lab, link: str) -> tuple[str, str | None]:
    """Where a coded link sends the browser, and the cookie it sets."""
    reply = send("GET", link, {}, None)
    assert reply.status == 302, (reply.status, reply.text[:200])
    return reply.header("location"), reply.header("set-cookie")


def plain_link(lab: Lab) -> str:
    """The one-time link `poisson up` prints: the server's own, which names no page."""
    made = lab.api.post("/session/code").must_be(201).json
    assert urllib.parse.urlsplit(made["url"]).path == "/"
    return made["url"]


def test_the_next_plain_link_lands_on_the_page_that_was_asked_for(lab: Lab) -> None:
    """A page asked with no session answers the fixed page, says the link `poisson up` prints
    brings the browser back, and sets no cookie. The next link that names no page then lands on
    that page, and opens the session."""
    page = lab.backend.pages[2]
    asked = lab.open_page(page)
    words = words_of(asked.text)
    assert OPENS_FROM_TERMINAL in words and "prints a link" in words and "the page you asked for" in words, words
    assert asked.header("set-cookie") is None
    where, cookie = landing(lab, plain_link(lab))
    assert where == page.removeprefix(lab.origin), where
    assert cookie, "the link opened no session"
    opened = lab.open_page(lab.origin + where, cookie=cookie.split(";")[0])
    assert opened.status == 200 and OPENS_FROM_TERMINAL not in words_of(opened.text)


def test_a_remembered_page_is_given_once(lab: Lab) -> None:
    """The second plain link after one asking lands where a plain link always did."""
    lab.open_page(lab.backend.pages[2])
    first, _ = landing(lab, plain_link(lab))
    second, _ = landing(lab, plain_link(lab))
    assert first == lab.backend.pages[2].removeprefix(lab.origin) and second == "/", (first, second)


def test_a_remembered_page_is_forgotten_after_ten_minutes(lab: Lab) -> None:
    lab.open_page(lab.backend.pages[2])
    lab.backend.advance(601)
    where, _ = landing(lab, plain_link(lab))
    assert where == "/", where


def test_with_no_page_asked_for_a_plain_link_lands_where_it_did(lab: Lab) -> None:
    where, cookie = landing(lab, plain_link(lab))
    assert where == "/" and cookie


def test_a_link_that_names_its_own_page_keeps_it(lab: Lab) -> None:
    """A coded link to one page is not sent to another page that was asked for, and leaves the
    remembered one for the next plain link."""
    lab.open_page(lab.backend.pages[2])
    reply = lab.open_page(lab.backend.pages[4], lab.code())
    assert reply.status == 302 and reply.header("location") == lab.backend.pages[4].removeprefix(lab.origin)
    where, _ = landing(lab, plain_link(lab))
    assert where == lab.backend.pages[2].removeprefix(lab.origin)


def test_asking_for_a_page_opens_no_session_however_often(lab: Lab) -> None:
    """Remembering lets nobody in: the page asked for again with no code is still the fixed
    page, with no cookie, and the server's data is still refused without a session."""
    page = lab.backend.pages[2]
    for _ in range(3):
        reply = lab.open_page(page)
        assert OPENS_FROM_TERMINAL in words_of(reply.text) and reply.header("set-cookie") is None
    assert send("GET", lab.origin + "/api/v1/systems", {"X-Poisson-Client": "dashboard", "X-Poisson-Contract": "1.2"}, None).status in (401, 403)


def test_a_used_code_lands_nowhere_and_keeps_the_page(lab: Lab) -> None:
    """A link whose code was used opens nothing and takes no remembered page with it."""
    lab.open_page(lab.backend.pages[2])
    link = plain_link(lab)
    landing(lab, link)
    lab.open_page(lab.backend.pages[4])
    again = send("GET", link, {}, None)
    assert again.status == 200 and again.header("set-cookie") is None
    where, _ = landing(lab, plain_link(lab))
    assert where == lab.backend.pages[4].removeprefix(lab.origin)


def test_only_an_address_of_this_server_is_remembered(lab: Lab) -> None:
    """What is remembered is a path of this server: an address written to leave it is read on
    this origin, and one longer than the server keeps is not remembered."""
    send("GET", lab.origin + "//example.invalid/x", {}, None)
    where, _ = landing(lab, plain_link(lab))
    assert where.startswith("/") and not where.startswith("//"), where
    send("GET", lab.origin + "/" + "a" * 2000, {}, None)
    where, _ = landing(lab, plain_link(lab))
    assert where == "/", where


@pytest.mark.parametrize("path", ["/favicon.ico", "/apple-touch-icon.png", "/apple-touch-icon-precomposed.png", "/robots.txt",
                                  "/.well-known/appspecific/com.chrome.devtools.json"])
def test_what_a_browser_asks_for_by_itself_is_not_the_page_asked_for(lab: Lab, path: str) -> None:
    """A browser shown the fixed page asks for the site's icon by itself, a moment later and with
    no session either. The page the person asked for is still the one remembered."""
    page = lab.backend.pages[2]
    lab.open_page(page)
    send("GET", lab.origin + path, {}, None)
    where, _ = landing(lab, plain_link(lab))
    assert where == page.removeprefix(lab.origin), where


def test_only_a_page_is_remembered_where_the_browser_says_what_it_asks_for(lab: Lab) -> None:
    """A browser that names what a request is for is taken at its word: a page is remembered, an
    image or a script is not, whatever its address."""
    page = lab.backend.pages[2]
    send("GET", page, {"Sec-Fetch-Dest": "document"}, None)
    for what in ("image", "script", "empty", "manifest"):
        send("GET", lab.backend.pages[4], {"Sec-Fetch-Dest": what}, None)
    where, _ = landing(lab, plain_link(lab))
    assert where == page.removeprefix(lab.origin), where


def test_the_fixed_page_says_how_long_the_link_lasts(lab: Lab) -> None:
    """The link lasts one minute, and the page that asks for one says so and names no other time."""
    words = words_of(lab.open_page(lab.backend.pages[2]).text)
    assert "works for one minute" in words and "ten minutes" not in words, words
    link = plain_link(lab)
    lab.backend.advance(61)
    late = send("GET", link, {}, None)
    assert late.status == 200 and late.header("set-cookie") is None
