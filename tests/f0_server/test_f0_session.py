"""F0.13 to F0.19: listening, the token, the order of checks, the dashboard's session."""

from __future__ import annotations

import secrets
from typing import Any

import pytest

from f0_support import OPENS_FROM_TERMINAL, USED_OR_OLD, Lab, Shared, names_of, q, send, shared_support, words_of

WEEK = 7 * 24 * 3600


def test_f0_13_holds_lt6_and_lt7(shared: Shared) -> None:
    """F0.13: loopback only, and a foreign `Host` refused: the shared LT6 and LT7."""
    shared.holds("LT6", "LT7")


def test_f0_14_holds_ot1_ot2_and_ot8(shared: Shared) -> None:
    """F0.14: the shared OT1, OT2 and OT8."""
    shared.holds("OT1", "OT2", "OT8")


def test_f0_14_the_host_is_checked_before_the_path(lab: Lab) -> None:
    """F0.14: a foreign `Host` answers 400 `bad_request` whatever the path is."""
    for path in ("/no-such-call", "/systems", "/health"):
        lab.api.get(path, headers={"Host": "example.invalid"}).must_be_error(400, "bad_request")
        lab.api.get(path, token=None, headers={"Host": f"127.0.0.1:{lab.backend.port + 1}"}).must_be_error(400, "bad_request")
    lab.api.get("/health", token=None, headers={"Host": f"localhost:{lab.backend.port}"}).must_be(200)


def test_f0_14_the_path_is_checked_before_the_token(lab: Lab) -> None:
    """F0.14: an unknown path answers `not_in_this_version` with a token, with none and with a
    bad one; so does a reserved cloud call; a live cloud call answers 402 either way."""
    s = lab.s
    for token in (lab.backend.token, None, "not-a-token"):
        lab.api.get("/no-such-call", token=token).must_be_error(404, "not_in_this_version")
        lab.api.post(f"/systems/{s}/no-such-part", {}, token=token).must_be_error(404, "not_in_this_version")
        lab.api.post("/results", {}, token=token).must_be_error(404, "not_in_this_version")
        lab.api.post("/runner/permits", {}, token=token, client="runner").must_be_error(404, "not_in_this_version")
        assert lab.api.get(f"/systems/{s}/timeline", token=token).status == 402


def test_f0_14_the_token_is_checked_before_the_client_word(lab: Lab) -> None:
    """F0.14: O24 from `mcp` with no token answers `no_token`, and with a bad one `bad_token`:
    the token comes before the client word."""
    p = shared_support.plan(lab.api, lab.fx)
    path = f"/plans/{q(p['name'])}/start"
    lab.api.post(path, {}, client="mcp", token=None).must_be_error(401, "no_token")
    lab.api.post(path, {}, client="mcp", token="not-a-token").must_be_error(401, "bad_token")
    lab.api.post(path, {}, client="runner", token="not-a-token").must_be_error(401, "bad_token")


def test_f0_14_the_client_word_is_checked_before_the_headers_and_the_body(lab: Lab) -> None:
    """F0.14: O24 from `mcp` is refused `not_allowed` with an unparseable body, with no
    `Idempotency-Key` and with no install; the same request from `cli` is a `bad_request`."""
    p = shared_support.plan(lab.api, lab.fx)
    path = f"/plans/{q(p['name'])}/start"
    before = names_of(lab.api, "/jobs")
    for kw in ({}, {"key": None}, {"install": None}, {"key": None, "install": None}):
        lab.api.post(path, body=b"{this is not json", client="mcp", **kw).must_be_error(403, "not_allowed")
    for path_, body in ((f"/systems/{lab.s}/setup", b"{nor is this"), (f"/systems/{lab.s}/send", b"\xff\xfe")):
        lab.api.put(path_, body=body, client="mcp").must_be_error(403, "not_allowed")
    lab.api.post("/session/code", body=b"{", client="mcp", key=None).must_be_error(403, "not_allowed")
    lab.api.post(path, body=b"{this is not json", client="cli", key=None).must_be_error(400, "bad_request")
    lab.api.post(path, body=b"{this is not json", client="cli").must_be_error(400, "bad_request")
    assert names_of(lab.api, "/jobs") == before


def test_f0_14_a_creating_post_needs_its_headers_before_its_body_is_read(lab: Lab) -> None:
    """F0.14: every creating `POST` (O8, O11, O20, O23, O24, O42, O45) with no
    `Idempotency-Key` answers `bad_request`, and makes nothing, whatever its body holds."""
    p = shared_support.plan(lab.api, lab.fx)
    s = lab.s
    plans, jobs, systems = names_of(lab.api, f"/systems/{s}/plans"), names_of(lab.api, "/jobs"), names_of(lab.api, "/systems")
    for path, body in (("/systems", {"dir": str(lab.root / "second")}), (f"/systems/{s}/setup/proposals", {}),
                       (f"/systems/{s}/plans", lab.fx.plans["compare"]), (f"/plans/{q(p['name'])}/revise", {"cap_usd": "4.00"}),
                       (f"/plans/{q(p['name'])}/start", {}), ("/imports", {"path": str(lab.root / "result.zip")}),
                       ("/session/code", {})):
        lab.api.post(path, body, key=None).must_be_error(400, "bad_request")
    assert names_of(lab.api, f"/systems/{s}/plans") == plans
    assert names_of(lab.api, "/jobs") == jobs and names_of(lab.api, "/systems") == systems


def test_f0_15_holds_lt12_and_ot88(shared: Shared) -> None:
    """F0.15: the one-time code and the session it opens: the shared LT12 and OT88."""
    shared.holds("LT12", "OT88")


def set_cookie(lab: Lab) -> str:
    reply = lab.open_page(lab.backend.pages[0], lab.code())
    return reply.header("set-cookie") or ""


def test_f0_16_the_cookie_is_httponly_samesite_strict_and_holds_no_token(lab: Lab) -> None:
    """F0.16: the session cookie is `HttpOnly`, `SameSite=Strict`, path `/`, and neither it nor
    the answer that sets it holds the token."""
    reply = lab.open_page(lab.backend.pages[0], lab.code())
    header = reply.header("set-cookie")
    assert header
    parts = [p.strip().lower() for p in header.split(";")[1:]]
    assert "httponly" in parts and "samesite=strict" in parts and "path=/" in parts, header
    token = lab.backend.token
    assert token not in header and token.encode() not in reply.raw
    assert all(token not in v for v in reply.headers.values())
    for size in (16, 24, 32):               # no long run of the token's own characters either
        for i in range(0, len(token) - size + 1, 4):
            assert token[i:i + size] not in header, "the cookie holds part of the token"


def test_f0_16_the_code_is_gone_from_the_address_after_the_exchange(lab: Lab) -> None:
    """F0.16: a page asked with `?code=` redirects to the same address without the code."""
    page = lab.backend.pages[0]
    reply = lab.open_page(page + "?tab=run", lab.code())
    assert reply.status in (302, 303, 307), reply.status
    where = reply.header("location") or ""
    assert "code=" not in where and where.endswith(page.removeprefix(lab.origin) + "?tab=run"), where


def test_f0_16_a_cookie_with_one_character_changed_is_refused(lab: Lab) -> None:
    """F0.16: the cookie opens the API as the dashboard; with any one character of its value
    changed it does not."""
    cookie = lab.cookie()
    name, _, value = cookie.partition("=")
    assert lab.as_dashboard("GET", "/systems", cookie).status == 200
    for i in sorted({0, 1, len(value) // 4, len(value) // 2, 3 * len(value) // 4, len(value) - 2, len(value) - 1}):
        swap = "A" if value[i] != "A" else "B"
        changed = f"{name}={value[:i]}{swap}{value[i + 1:]}"
        reply = lab.as_dashboard("GET", "/systems", changed)
        assert reply.status == 401, f"a cookie changed at character {i} answered {reply.status}"
    assert lab.as_dashboard("GET", "/systems", f"{name}=").status == 401
    assert lab.as_dashboard("GET", "/systems", cookie).status == 200


def test_f0_16_the_cookie_lasts_seven_days_and_no_longer(lab: Lab) -> None:
    """F0.16: a session is good a minute before seven days are up, and refused a minute after."""
    cookie = lab.cookie()
    lab.backend.advance(WEEK - 60)
    assert lab.as_dashboard("GET", "/systems", cookie).status == 200
    lab.backend.advance(120)
    assert lab.as_dashboard("GET", "/systems", cookie).status == 401
    assert OPENS_FROM_TERMINAL in words_of(lab.open_page(lab.backend.pages[0], cookie=cookie).text)


def test_f0_16_a_new_token_file_ends_every_session(lab: Lab) -> None:
    """F0.16: after the token file is replaced, a cookie made under the old one is refused."""
    cookie = lab.cookie()
    assert lab.as_dashboard("GET", "/systems", cookie).status == 200
    token = lab.home / "service.token"
    token.write_text(secrets.token_hex(32), encoding="utf-8")
    token.chmod(0o600)
    lab.backend.restart()
    assert lab.as_dashboard("GET", "/systems", cookie).status == 401
    assert lab.backend.token != lab.api.token
    assert lab.api.get("/systems").status == 401, "the old token still opens the API"


def test_f0_17_a_session_outlives_a_restart(lab: Lab) -> None:
    """F0.17: a session made before `restart()` is still good after it, for the API and for a
    page, while a code not yet used is void."""
    cookie = lab.cookie()
    unused = lab.code()
    lab.backend.restart()
    assert lab.as_dashboard("GET", "/systems", cookie).status == 200
    page = lab.open_page(lab.backend.pages[0], cookie=cookie)
    assert page.status == 200 and OPENS_FROM_TERMINAL not in words_of(page.text)
    assert lab.open_page(lab.backend.pages[0], unused).header("set-cookie") is None, "a code outlived the restart"


def test_f0_17_no_session_file_is_written(lab: Lab) -> None:
    """F0.17: the session is checked with the token file alone: opening one, and using
    it, makes or changes no file under the server's root."""
    from f0_support import moved, stamp

    before = stamp(lab.root)
    cookie = lab.cookie()
    lab.as_dashboard("GET", "/systems", cookie)
    lab.open_page(lab.backend.pages[0], cookie=cookie)
    assert moved(before, stamp(lab.root)) == []


def dashboard_post(lab: Lab, cookie: str, **headers: Any) -> Any:
    return lab.as_dashboard("POST", f"/systems/{lab.s}/plans", cookie, lab.fx.plans["compare"],
                            **{"Idempotency-Key": "f0-18-" + secrets.token_hex(4), **headers})


def test_f0_18_a_dashboard_post_needs_the_servers_own_origin(lab: Lab) -> None:
    """F0.18: a `POST` with a session cookie and an `Origin` that is not the server's own, or
    none, or without the `dashboard` client word, answers `not_allowed` and makes nothing;
    with both it makes the plan."""
    cookie = lab.cookie()
    path = f"/systems/{lab.s}/plans"
    before = names_of(lab.api, path)
    wrong = [
        {"X-Poisson-Client": "dashboard", "Origin": "http://example.invalid"},
        {"X-Poisson-Client": "dashboard", "Origin": f"http://127.0.0.1:{lab.backend.port + 1}"},
        {"X-Poisson-Client": "dashboard", "Origin": lab.origin.replace("http://", "https://")},
        {"X-Poisson-Client": "dashboard"},
        {"Origin": lab.origin},
        {"X-Poisson-Client": "cli", "Origin": lab.origin},
    ]
    for headers in wrong:
        reply = dashboard_post(lab, cookie, **headers)
        assert reply.is_error(403, "not_allowed"), (headers, reply.status, reply.raw[:200])
    assert names_of(lab.api, path) == before
    made = dashboard_post(lab, cookie, **{"X-Poisson-Client": "dashboard", "Origin": lab.origin})
    assert made.status == 201, made.raw[:300]
    assert made.json["made_by"] == "dashboard" and made.json["install"] == lab.fx.install
    assert set(names_of(lab.api, path)) - set(before) == {made.json["name"]}


def test_f0_18_a_dashboard_put_needs_it_too(lab: Lab) -> None:
    """F0.18: a `PUT` that changes the send setting, with a foreign `Origin`, answers
    `not_allowed` and changes nothing."""
    cookie = lab.cookie()
    path = f"/systems/{lab.s}/send"
    before = lab.api.get(path).must_be(200).json
    body = {"send": not before["send"], "tool_names": "clear", "key_env": None, "by": "Sam Tester"}
    reply = lab.as_dashboard("PUT", path, cookie, body, **{"X-Poisson-Client": "dashboard", "Origin": "http://example.invalid"})
    assert reply.is_error(403, "not_allowed"), reply.raw[:200]
    assert lab.api.get(path).must_be(200).json == before


def test_f0_19_a_page_with_no_session_is_the_fixed_page_and_no_data(lab: Lab) -> None:
    """F0.19: every dashboard page asked with no session and no code answers the "opens from
    your terminal" words, with nothing of the system in it."""
    for page in lab.backend.pages:
        reply = lab.open_page(page)
        assert reply.content_type == "text/html", (page, reply.content_type)
        assert reply.header("set-cookie") is None
        words = words_of(reply.text)
        assert OPENS_FROM_TERMINAL in words, (page, words[:300])
        assert USED_OR_OLD not in words
        path = page.removeprefix(lab.origin)
        for data in [lab.backend.token, lab.fx.install, lab.fx.system, lab.swap["sentence"], *lab.fx.tools, *(c["label"] for c in lab.fx.comparisons)]:
            assert data not in reply.text.replace(path, ""), f"{page}: the fixed page holds {data!r}"


def test_f0_19_a_used_or_old_code_gets_the_other_words(lab: Lab) -> None:
    """F0.19: with a code that was used, that is more than a minute old, or that was never
    given, the page says "used or more than a minute old" and opens no session."""
    page = lab.backend.pages[2]
    used = lab.code()
    assert lab.open_page(page, used).header("set-cookie")
    old = lab.code()
    lab.backend.advance(61)
    for code in (used, old, "never-given-by-this-server"):
        reply = lab.open_page(page, code)
        assert reply.header("set-cookie") is None
        words = words_of(reply.text)
        assert USED_OR_OLD in words and "Run poisson up for a new one." in words, words[:300]
        assert "/open" not in words, words[:300]
        assert OPENS_FROM_TERMINAL not in words


def test_f0_19_the_same_plain_address_shows_its_page_once_a_session_is_open(lab: Lab) -> None:
    """F0.19: after a session is opened in that browser through any coded link, the plain
    address that showed the fixed page shows its own page."""
    page = lab.backend.pages[4]
    assert OPENS_FROM_TERMINAL in words_of(lab.open_page(page).text)
    opened = lab.open_page(lab.backend.pages[0], lab.code())       # another page's coded link
    cookie = opened.header("set-cookie").split(";")[0]
    reply = lab.open_page(page, cookie=cookie)
    assert reply.status == 200
    words = words_of(reply.text)
    assert OPENS_FROM_TERMINAL not in words and USED_OR_OLD not in words
