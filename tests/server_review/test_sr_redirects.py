"""Every redirect the server answers is to a path of its own, whatever the request wrote: held on
the application itself, so nothing here rests on what the HTTP layer under it does with a
target's leading slashes."""

from __future__ import annotations

import http.client
import importlib
import socket
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

PORT = 7878
HOSTILE = ["//evil.example/phish?code=x", "////evil.example/phish?code=x", "/\\evil.example/phish?code=x",
           "\\\\evil.example/phish?code=x", "/\\/evil.example?code=x", "\\/evil.example?code=x",
           f"http://127.0.0.1:{PORT}//evil.example/phish?code=x", f"http://127.0.0.1:{PORT}/\\evil.example?code=x"]


@pytest.fixture
def app(tmp_path: Path) -> Any:
    """The application over an empty home, answering with no socket in between."""
    lab = importlib.import_module("poisson_labs.server._lab").Lab(tmp_path / "home", PORT, lambda: datetime(2026, 1, 1, tzinfo=UTC))
    return importlib.import_module("poisson_labs.server._http").App(lab)


def ask(app: Any, target: str, cookie: str | None = None) -> tuple[int, dict[str, str]]:
    headers = {"Host": f"127.0.0.1:{PORT}"}
    if cookie is not None:
        headers["Cookie"] = cookie
    status, answered, _ = app.answer("GET", target, headers, b"")
    return status, {name.lower(): value for name, value in answered.items()}


def session(app: Any) -> str:
    return f"poisson_session={app.lab.new_cookie()}"


@pytest.mark.parametrize("target", HOSTILE)
def test_a_target_that_names_a_host_is_refused_with_a_session(app: Any, target: str) -> None:
    """A target that begins `//` or `/\\`, as written or once an address in front of it is taken
    off, with an open session: 400, and no `Location` at all."""
    status, headers = ask(app, target, session(app))
    assert status == 400 and "location" not in headers, (target, status, headers.get("location"))


@pytest.mark.parametrize("target", HOSTILE)
def test_a_target_that_names_a_host_opens_no_session_with_a_good_code(app: Any, target: str) -> None:
    """The same with a one-time code that is good: refused before the code is read, so no
    session is opened and the code is still the person's to use."""
    code, _ = app.lab.new_code()
    status, headers = ask(app, target.replace("code=x", f"code={code}"))
    assert status == 400 and "location" not in headers and "set-cookie" not in headers, (target, status, headers)
    assert app.lab.use_code(code), "the refused request used the code up"


@pytest.mark.parametrize("target", ["/cs-agents/changes?code=x", "/a\x01b?code=x", "/a\xffb?code=x", "/a b?code=x", "/a\\b?code=x",
                                    "/%5Cevil.example?code=x", "/a%0d%0aSet-Cookie:x=y?code=x", "?code=x", "/x/?code=x&tab=1",
                                    f"http://127.0.0.1:{PORT}/x?code=x"])
def test_every_redirect_is_to_a_path_of_this_server(app: Any, target: str) -> None:
    """A link with a code, opened with a session: the redirect's `Location` is one slash and a
    path, in a path's own characters, so a browser opens it here and the header holds nothing
    the request wrote raw."""
    status, headers = ask(app, target, session(app))
    where = headers.get("location", "")
    assert status == 302, (target, status)
    assert where.startswith("/") and where[1:2] not in ("/", "\\"), where
    assert where.isascii() and where.isprintable() and "\\" not in where and " " not in where, repr(where)


def test_an_ordinary_link_is_sent_where_it_pointed(app: Any) -> None:
    """The redirect drops the code and keeps the rest of the link as it was."""
    status, headers = ask(app, "/cs-agents/runs/run-1?code=x&tab=rows", session(app))
    assert (status, headers.get("location")) == (302, "/cs-agents/runs/run-1?tab=rows")


@pytest.mark.parametrize("path", ["//evil.example", "/\\evil.example", "\\\\evil.example", "/\t/evil.example", "///\\/evil.example", ""])
def test_a_path_written_for_a_location_never_names_a_host(path: str) -> None:
    where = importlib.import_module("poisson_labs.server._http")._own_path(path)
    assert where.startswith("/") and where[1:2] not in ("/", "\\") and where.isascii() and where.isprintable(), repr(where)


def test_an_answer_with_a_header_that_cannot_be_sent_is_still_an_answer(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Should an answer ever hold a header with a line break in it, the request is answered all
    the same: 503 with the fixed sentence, and none of that answer's headers."""
    http_module = importlib.import_module("poisson_labs.server._http")
    monkeypatch.setattr(http_module.App, "page", lambda self, *a, **k: (302, {"Location": "/x\r\nSet-Cookie: x=y"}, b""))
    port = world.backend.port
    with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
        sock.sendall(f"GET /anything HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n".encode("ascii"))
        reply = http.client.HTTPResponse(sock)
        reply.begin()
        headers = {name.lower(): value for name, value in reply.getheaders()}
    assert reply.status == 503 and "set-cookie" not in headers and "location" not in headers, (reply.status, headers)
