"""F0.87 to F0.94: the local server serves the dashboard.

What the frozen tests do not hold. F0.19 holds the session rules and LT10 and LT12 hold what the
pages reference and that none holds the token; the dashboard's own tests hold its pages against
a stand-in. These hold that the server itself gives a browser the dashboard's own files:

- with a session, every route outside `/api/v1` and `/_dashboard/` answers the one document,
  `src/poisson_labs/dashboard/index.html`, byte for byte;
- every other file of that folder is served at `/_dashboard/<its path>`, and nothing else is;
- each of them comes with the dashboard's content security policy;
- `poisson up`'s own link opens the real dashboard.

The files hold no data (no system's name, no record, no token), so a file under `/_dashboard/` is
served with or without a session; a page is the fixed page without one (F0.19).
"""

from __future__ import annotations

import http.client
import importlib
import re
import urllib.parse
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from conftest import built
from f0_support import OPENS_FROM_TERMINAL, Box, Lab, said, send, words_of

CSP = "default-src 'self'; form-action 'none'; frame-ancestors 'none'"
TYPES = {".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".txt": "text/plain"}


def folder() -> Path:
    """The dashboard's files, beside the imported package."""
    return Path(importlib.import_module("poisson_labs").__file__).resolve().parent / "dashboard"


def files() -> dict[str, Path]:
    """Every file of the dashboard but the document, by the path it is served at."""
    out = {}
    for p in sorted(folder().rglob("*")):
        if p.is_file() and p.name != "index.html" and "__pycache__" not in p.parts and p.suffix != ".py":
            out["/_dashboard/" + p.relative_to(folder()).as_posix()] = p
    return out


def raw_get(lab: Lab, target: str, cookie: str | None = None, method: str = "GET") -> tuple[int, dict[str, str], bytes]:
    """A request sent with its target exactly as written: no client tidies `..` or `%2e`."""
    port = urllib.parse.urlsplit(lab.origin).port
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.putrequest(method, target, skip_host=True, skip_accept_encoding=True)
        connection.putheader("Host", f"localhost:{port}")
        if cookie:
            connection.putheader("Cookie", cookie)
        connection.endheaders()
        reply = connection.getresponse()
        return reply.status, {k.lower(): v for k, v in reply.getheaders()}, reply.read()
    finally:
        connection.close()


@pytest.fixture
def boxes(tmp_path: Path) -> Iterator[Any]:
    made: list[Box] = []

    def make(loaded: Lab | None = None) -> Any:
        if not built():
            return None
        box = Box(tmp_path / f"box{len(made)}", loaded)
        made.append(box)
        return box

    yield make
    for box in made:
        box.close()


# ---------------------------------------------------------------- F0.87

def test_f0_87_every_route_with_a_session_answers_the_dashboards_document(lab: Lab) -> None:
    """F0.87: with a session, each of the twelve routes, an address that names no page, and a
    page asked with its query answer `dashboard/index.html` byte for byte, as HTML, with the
    policy."""
    document = (folder() / "index.html").read_bytes()
    cookie = lab.cookie()
    addresses = [*lab.backend.pages, f"{lab.origin}/no/such/place", f"{lab.origin}/{lab.s}/nonsense",
                 f"{lab.backend.pages[1]}?tab=code", f"{lab.backend.pages[8]}?view=changes&part=service%3Aorders-api"]
    for address in addresses:
        reply = lab.open_page(address, cookie=cookie)
        assert reply.status == 200, (address, reply.status)
        assert reply.content_type == "text/html", (address, reply.content_type)
        assert reply.raw == document, f"{address} is not the dashboard's document"
        assert reply.header("content-security-policy") == CSP, (address, reply.header("content-security-policy"))
        assert reply.header("x-content-type-options") == "nosniff"


def test_f0_87_the_root_and_a_systems_own_address_still_redirect(lab: Lab) -> None:
    """F0.87: `/` and `/{system}` keep the server's own redirects;
    the page goes on from the document under either."""
    cookie = lab.cookie()
    status, headers, _ = raw_get(lab, "/", cookie)
    assert status == 302 and headers["location"] == f"/{lab.s}/changes"
    status, headers, _ = raw_get(lab, f"/{lab.s}", cookie)
    assert status == 302 and headers["location"] == f"/{lab.s}/changes"


# ---------------------------------------------------------------- F0.88

def test_f0_88_every_other_file_is_served_at_its_own_path_with_the_policy(lab: Lab) -> None:
    """F0.88: each file of the folder but the document is served at `/_dashboard/<its path>`,
    byte for byte, with the type its suffix names, the policy and `nosniff`."""
    served = files()
    assert {Path(p).suffix for p in served} >= {".js", ".css", ".woff2", ".txt"}, sorted(served)
    cookie = lab.cookie()
    for path, file in served.items():
        status, headers, body = raw_get(lab, path, cookie)
        assert status == 200, (path, status)
        assert body == file.read_bytes(), f"{path} is not the package's file"
        assert headers["content-type"].split(";")[0].strip() == TYPES[file.suffix], (path, headers["content-type"])
        assert headers.get("content-security-policy") == CSP, (path, headers.get("content-security-policy"))
        assert headers.get("x-content-type-options") == "nosniff"


def test_f0_88_a_file_needs_no_session_and_holds_no_data(lab: Lab) -> None:
    """F0.88: a file under `/_dashboard/` is the same with no session, and holds nothing of the
    lab: no token, no install, no system, no record."""
    cookie = lab.cookie()
    for path in files():
        with_session = raw_get(lab, path, cookie)
        without = raw_get(lab, path)
        assert without[0] == 200 and without[2] == with_session[2], path
        for data in (lab.backend.token, lab.fx.install, lab.fx.system, lab.swap["sentence"]):
            assert data.encode() not in without[2], f"{path} holds {data!r}"


# ---------------------------------------------------------------- F0.89

@pytest.mark.parametrize("target", [
    "/_dashboard/index.html", "/_dashboard/", "/_dashboard", "/_dashboard/fonts", "/_dashboard/fonts/",
    "/_dashboard/no-such-file.js", "/_dashboard/../server/_http.py", "/_dashboard/%2e%2e/server/_http.py",
    "/_dashboard/..%2fserver%2f_http.py", "/_dashboard/fonts/../../__init__.py", "/_dashboard/%2e%2e/%2e%2e/pyproject.toml",
    "/_dashboard//etc/passwd", "/_dashboard/core.js/", "/_dashboard/.core.js",
], ids=lambda t: t.replace("/", "|"))
def test_f0_89_nothing_else_is_served_under_dashboard(lab: Lab, target: str) -> None:
    """F0.89: under `/_dashboard/` the server serves the folder's files and nothing else: not the
    document, not a folder, not a file outside the folder however the path is written."""
    cookie = lab.cookie()
    status, headers, body = raw_get(lab, target, cookie)
    assert status in (400, 404), (target, status)
    assert b"import" not in body and b"[project]" not in body and b"root:" not in body, f"{target} answered a file's text"
    document = (folder() / "index.html").read_bytes()
    assert body != document, f"{target} answered the document"


# ---------------------------------------------------------------- F0.90

@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH"])
def test_f0_90_a_dashboard_file_cannot_be_changed(lab: Lab, method: str) -> None:
    """F0.90: a request that is not `GET` or `HEAD` under `/_dashboard/` or to a route is
    refused, and every file is as it was."""
    before = {p: f.read_bytes() for p, f in files().items()}
    cookie = lab.cookie()
    for target in ("/_dashboard/core.js", f"/{lab.s}/changes"):
        status, _, _ = raw_get(lab, target, cookie, method=method)
        assert status not in range(200, 300), (method, target, status)
    assert {p: f.read_bytes() for p, f in files().items()} == before


# ---------------------------------------------------------------- F0.91

def test_f0_91_head_answers_the_headers_and_no_body(lab: Lab) -> None:
    """F0.91: `HEAD` of a route and of a file answers what `GET` would, with no body."""
    cookie = lab.cookie()
    for target in (f"/{lab.s}/changes", "/_dashboard/core.js"):
        status, headers, body = raw_get(lab, target, cookie, method="HEAD")
        assert status == 200 and body == b"", target
        assert headers.get("content-security-policy") == CSP


# ---------------------------------------------------------------- F0.92

def test_f0_92_with_no_session_a_route_is_still_the_fixed_page(lab: Lab) -> None:
    """F0.92 (with F0.19): the document is given only with a session. With none, every route is
    the fixed page, which is not the document and references none of its files."""
    document = (folder() / "index.html").read_bytes()
    for page in lab.backend.pages:
        reply = lab.open_page(page)
        assert reply.status == 200 and reply.raw != document
        assert OPENS_FROM_TERMINAL in words_of(reply.text)
        assert "/_dashboard/" not in reply.text


# ---------------------------------------------------------------- F0.93

def test_f0_93_the_document_references_only_files_the_server_serves(lab: Lab) -> None:
    """F0.93: every script and style the document names, and every font a style names, is
    served from `/_dashboard/` with 200; none is missing from the package."""
    cookie = lab.cookie()
    document = (folder() / "index.html").read_text(encoding="utf-8")
    named = re.findall(r'(?:src|href)="(/_dashboard/[^"]+)"', document)
    assert named, "the document names no file of its own"
    for path in list(named):
        status, headers, body = raw_get(lab, path, cookie)
        assert status == 200, (path, status)
        if path.endswith(".css"):
            for url in re.findall(r'url\(\s*["\']?([^)"\']+)', body.decode("utf-8")):
                font = urllib.parse.urljoin(path, url)
                assert raw_get(lab, font, cookie)[0] == 200, (path, font)


# ---------------------------------------------------------------- F0.94

def test_f0_94_poisson_ups_own_link_opens_the_real_dashboard(boxes: Any) -> None:
    """F0.94: the link `poisson up` prints opens a session and shows the dashboard's own
    document, not a placeholder; its scripts are served beside it."""
    box = boxes()
    done = box.up()
    assert done.returncode == 0, said(done)
    found = re.search(rf"http://localhost:{box.port}/\S*[?&]code=[^\s&]+", done.stdout)
    assert found, done.stdout
    first = send("GET", found.group(0), {}, None)
    cookie = (first.header("set-cookie") or "").split(";")[0]
    assert cookie, f"the link opened no session: {first.status}"
    page = send("GET", f"http://localhost:{box.port}/systems", {"Cookie": cookie}, None)
    assert page.status == 200 and page.raw == (folder() / "index.html").read_bytes()
    assert page.header("content-security-policy") == CSP
    script = send("GET", f"http://localhost:{box.port}/_dashboard/core.js", {"Cookie": cookie}, None)
    assert script.status == 200 and script.raw == (folder() / "core.js").read_bytes()
