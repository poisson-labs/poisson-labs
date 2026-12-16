"""Request targets that begin with two slashes or a slash and a backslash: the dashboard sends
no one to another site, an API path stays an API path, and every request gets an answer."""

from __future__ import annotations

import http.client
import socket
from typing import Any

import pytest


def get(world: Any, target: str, **headers: str) -> tuple[int | str, dict[str, str], bytes]:
    """One GET with the target on the request line as written."""
    port = world.backend.port
    lines = [f"GET {target} HTTP/1.1", f"Host: 127.0.0.1:{port}", "Connection: close", *(f"{n}: {v}" for n, v in headers.items()), "", ""]
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
            sock.sendall("\r\n".join(lines).encode("latin-1"))
            reply = http.client.HTTPResponse(sock)
            reply.begin()
            return reply.status, {name.lower(): value for name, value in reply.getheaders()}, reply.read()
    except (OSError, http.client.HTTPException) as error:
        return type(error).__name__, {}, b""


@pytest.mark.parametrize("target", ["////evil.example/phish?code=x", "/\\evil.example/phish?code=x", "//evil.example?code=x"])
def test_a_link_with_a_code_sends_an_open_session_to_no_other_site(world: Any, target: str) -> None:
    """A browser that holds the dashboard's session opens a link made by someone else, with a
    code that is none: it is sent to a path of the dashboard, never to another host."""
    cookie = world.lab.cookie()
    status, headers, _ = get(world, target, Cookie=cookie)
    where = headers.get("location", "")
    assert not (status == 302 and (where.startswith("//") or where.startswith("/\\"))), (
        f"GET {target} with the session answered {status} Location: {where}, which a browser opens on another site")


def test_the_same_link_without_a_session_is_sent_nowhere(world: Any) -> None:
    """What holds today: with no session and no code that is good, the link redirects nowhere."""
    status, headers, _ = get(world, "////evil.example/phish?code=x")
    assert status == 200 and "location" not in headers, (status, headers)


@pytest.mark.parametrize("target", ["//api/v1/systems", "//_server/stop"])
def test_a_path_with_a_second_leading_slash_is_no_dashboard_page(world: Any, target: str) -> None:
    """`//api/v1/systems` is refused or answered as the API answers: it is not served as a page."""
    status, headers, _ = get(world, target, Authorization=f"Bearer {world.backend.token}", **{"X-Poisson-Contract": "1.2"})
    assert not (status == 200 and headers.get("content-type", "").startswith("text/html")), (
        f"GET {target} answered {status} {headers.get('content-type')}: a dashboard page")


@pytest.mark.parametrize("target", ["/a\x01b?code=x", "/a\xffb?code=x", "/a%0d%0aSet-Cookie:x=y?code=x"])
def test_a_target_with_odd_characters_still_gets_an_answer(world: Any, target: str) -> None:
    """A target with a control character, a high byte or an encoded line break, sent with the
    session: the server answers, and no header of the answer is one the target wrote."""
    status, headers, _ = get(world, target, Cookie=world.lab.cookie())
    assert isinstance(status, int), f"the server gave no answer: {status}"
    assert "x=y" not in headers.get("set-cookie", ""), headers
