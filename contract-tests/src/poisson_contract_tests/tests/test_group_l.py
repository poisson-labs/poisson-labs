"""Group L, the local server only: LT1 to LT15 (contract 1.1), LT16 (contract 1.2) and LT17 (contract 1.3)."""

from __future__ import annotations

import fnmatch
import ipaddress
import re
import socket
import time
import urllib.error
import urllib.parse
from pathlib import Path
from typing import Any

import pytest

from .. import calls
from ..loader import need
from ..plugin import OTHER_INSTALL
from ..wire import RECORD_KEYS, Api, Reply, fields, q, send, walk
from .support import (CODE_STATUS, Session, bare, changes, downstream_commands, make_plan, names, passed,
                      passed_instant, snapshot)

CLOUD_FEATURE_KEYS = ["schema", "cloud_feature", "feature", "sentence", "next"]  # the cloud-feature document

# GAPS.md, B10: what "a Poisson host" is (LT8) and what a cloud address looks like (LT9).
# The contract names no domain. Chosen: any host whose name holds this word.
POISSON_HOST_WORD = "poisson"
# GAPS.md, B28: what makes an address of a Poisson host a *cloud address*, which the server must
# not hold, and not a link to a Poisson page, which the contract says the dashboard carries.
# Chosen: its path starts as every backend's does, `/api/`.
CLOUD_ADDRESS = re.compile(rb"https?://[A-Za-z0-9.-]*" + POISSON_HOST_WORD.encode() + rb"[A-Za-z0-9.-]*(?::[0-9]+)?/api/", re.I)
#: Paths no kind of file the local server writes may match: a glob that takes one of these is too wide
#: to say what the server writes (LT11).
NOT_THE_SERVERS = ("stray.txt", "notes/stray.txt", "repo/agent/app.py", "repo/README.md", "repo/.env",
                   "prove/runs.json", "capture/stray/rows.json", "second/agent/tools.py")
#: The ten kinds of file the local server writes, 1.0's six and the four 1.2 adds (LT11, amended at 1.2).
KINDS = ("token", "install", "plans", "jobs", "registration", "run_layer", "pins", "production", "imports", "tags")
# GAPS.md, B9: the key O45 answers the one-time code under. Chosen: `code`.
CODE_KEY = "code"
# GAPS.md, B9: how the dashboard's link carries the one-time code (the contract says only that
# it does). Chosen: the query field `code` on a dashboard page's address.
CODE_QUERY = "code"

_ATTR = re.compile(r"""<(?!a[\s>])[a-zA-Z][^>]*?\s(?:src|href|action|poster|data)\s*=\s*["']?([^"'\s>]+)""", re.I)
_SRCSET = re.compile(r"""\ssrcset\s*=\s*["']([^"']+)["']""", re.I)
_CSS_URL = re.compile(r"""url\(\s*["']?([^"')\s]+)""", re.I)
_IMPORT = re.compile(r"""@import\s+["']([^"']+)["']""", re.I)
_ABSOLUTE = re.compile(r"""(?:https?:)?//[A-Za-z0-9.-]+(?::\d+)?[^\s"'<>)\\]*""")
_ANCHOR_HREF = re.compile(r"""(<a\b[^>]*?)\shref\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", re.I)
_XMLNS = re.compile(r"""\sxmlns(?::\w+)?\s*=\s*(?:"[^"]*"|'[^']*')""", re.I)
_NAMESPACE = "http://www.w3.org/"  # an identifier, never requested
#: The one address on another origin the dashboard may carry: the Poisson Cloud page, a link a person
#: follows (the cloud-feature document's `next`, LT2). It is allowed by this exact address and no other:
#: another path, scheme or host on that origin is still a reference to another origin (LT10, 1.2.11).
FOLLOWED_LINK = "https://poissonlabs.ai/platform/"
_SCANNED = ("text/html", "text/css", "text/javascript", "application/javascript", "application/xhtml+xml", "image/svg+xml")


def origin_of(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    return f"{u.scheme}://{u.netloc}"


def references(base: str, text: str) -> set[str]:
    """Every address a served HTML, CSS or JS text would have a browser ask for, made
    absolute. A link a person follows (`<a href>`) and an XML namespace are not requests."""
    text = _XMLNS.sub("", _ANCHOR_HREF.sub(r"\1", text))
    found = set(_ATTR.findall(text)) | set(_CSS_URL.findall(text)) | set(_IMPORT.findall(text))
    for group in _SRCSET.findall(text):
        found |= {part.strip().split()[0] for part in group.split(",") if part.strip()}
    found |= {m for m in _ABSOLUTE.findall(text) if not m.startswith(_NAMESPACE)}
    out = set()
    for ref in found:
        if ref.startswith(("data:", "about:", "mailto:", "javascript:", "blob:", "#", "tel:")):
            continue
        out.add(urllib.parse.urldefrag(urllib.parse.urljoin(base, ref))[0])
    return out


def crawl(pages: list[str], headers: dict[str, str], most: int = 500) -> tuple[dict[str, Reply], list[tuple[str, str]]]:
    """Fetch each page and everything it references from its own origin, and list
    every reference to another origin as `(from, to)`, but the one followed link, by its exact address."""
    own = origin_of(pages[0])
    todo, got, foreign = list(pages), {}, []
    while todo:
        url = todo.pop()
        if url in got:
            continue
        assert len(got) < most, f"more than {most} addresses reached from the dashboard's pages"
        reply = send("GET", url, headers, None)
        got[url] = reply
        if reply.content_type not in _SCANNED:
            continue
        for ref in references(url, reply.raw.decode("utf-8", "replace")):
            if ref == FOLLOWED_LINK:
                continue
            if origin_of(ref) != own:
                foreign.append((url, ref))
            elif ref not in got:
                todo.append(ref)
    return got, foreign


def cookie_of(reply: Reply) -> str | None:
    value = reply.header("set-cookie")
    return value.split(";")[0] if value else None


def use_code(page: str, code: str) -> Reply:
    sep = "&" if "?" in page else "?"
    return send("GET", f"{page}{sep}{CODE_QUERY}={urllib.parse.quote(code)}", {}, None)


def new_code(api: Api) -> str:
    code = api.post("/session/code").must_be(CODE_STATUS).json[CODE_KEY]
    assert isinstance(code, str) and code
    return code


def records(value: Any) -> list[dict]:
    return [v for _, v in walk(value) if isinstance(v, dict) and all(k in v for k in RECORD_KEYS)]


def session_records(session: Session) -> list[dict]:
    out = []
    for _, reply in session.made:
        if reply.is_json and reply.raw:
            out.extend(records(reply.json))
    return out


def port_of(backend: Any) -> int:
    return urllib.parse.urlsplit(backend.address).port


def other_addresses() -> set[str]:
    """Every address of this machine that is not loopback."""
    found = set()
    try:
        found |= {info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None)}
    except OSError:
        pass
    for family, target in ((socket.AF_INET, "192.0.2.1"), (socket.AF_INET6, "2001:db8::1")):
        try:
            with socket.socket(family, socket.SOCK_DGRAM) as s:
                s.connect((target, 9))  # sends nothing; names the interface a packet would leave by
                found.add(s.getsockname()[0])
        except OSError:
            pass
    return {a for a in found if not ipaddress.ip_address(a.split("%")[0]).is_loopback}


def is_cloud_feature(doc: Any) -> bool:
    """The cloud-feature document, wherever it stands. That `schema` is a body's first key is held
    on the reply (`first_key`); the order of the other keys is not the contract's (GAPS.md, C42)."""
    return isinstance(doc, dict) and doc.get("schema") == "poisson.api.cloud_feature/1" and doc.get("cloud_feature") is True


def is_loopback(host: str) -> bool:
    name = str(host).strip("[]").lower()
    if name in ("localhost", "localhost."):
        return True
    try:
        return ipaddress.ip_address(name.split("%")[0]).is_loopback
    except ValueError:
        return False


def is_address(host: str) -> bool:
    try:
        ipaddress.ip_address(str(host).strip("[]").split("%")[0])
        return True
    except ValueError:
        return False


def test_LT1_every_live_cloud_call_answers_402(api, fx):
    """Each of the ten paths of the seven live cloud calls, C7, C11, C13, C14, C15, C16's `GET` and C18, answers 402 with a `poisson.api.cloud_feature/1` document whose `cloud_feature` is true."""
    assert {c.id for c in calls.LIVE} == {"C7", "C11", "C13", "C14", "C15", "C16", "C18"} and len(calls.LIVE) == 10
    for call in calls.LIVE:
        reply = bare(api, call, fx)
        assert reply.status == 402, f"{call.id} {call.method} {call.path} answered {reply.status}"
        assert reply.first_key == "schema" and is_cloud_feature(reply.json), reply.raw[:300]


def test_LT2_cloud_feature_document_shape(api, fx, contract_document):
    """Every live cloud call's 402 body has exactly the five keys, its feature word listed in `GET /contract`'s `features`, a sentence ending "is a Poisson Cloud feature." that is the same on every ask of that word, and `next` "https://poissonlabs.ai/platform/"."""
    sentences: dict[str, set[str]] = {}
    for call in calls.LIVE + calls.LIVE:
        reply = bare(api, call, fx).must_be(402)
        body = reply.json
        assert reply.first_key == "schema" and set(body) == set(CLOUD_FEATURE_KEYS) and len(body) == 5, list(body)
        assert body["schema"] == "poisson.api.cloud_feature/1" and body["cloud_feature"] is True
        assert body["feature"] == call.feature and body["feature"] in contract_document["features"]
        assert body["sentence"].endswith(" is a Poisson Cloud feature."), body["sentence"]
        assert body["next"] == "https://poissonlabs.ai/platform/"
        sentences.setdefault(body["feature"], set()).add(body["sentence"])
    assert all(len(s) == 1 for s in sentences.values()), sentences


def test_LT3_hosted_plan_answers_402(api, fx):
    """O20 with `where` `hosted` and with `cheapest` each answers 402 with the cloud-feature document, and the system's plans list is unchanged."""
    path = f"/systems/{q(fx.system)}/plans"
    before = names(api, path)
    for which in ("hosted", "cheapest"):
        reply = make_plan(api, fx, which)
        assert reply.status == 402 and reply.first_key == "schema" and is_cloud_feature(reply.json), (which, reply.status, reply.raw[:300])
    assert names(api, path) == before


def test_LT4_comparisons_held_to_ten_and_say_so(api, fx):
    """With 12 comparisons in the fixture, walking O32 to the end gives exactly the 10 newest, newest first, and every page's `more_on_cloud` is a cloud-feature object."""
    pages = api.pages(f"/systems/{q(fx.system)}/comparisons")
    listed = [item["name"] for page in pages for item in page["items"]]
    assert len(fx.comparisons) == 12
    assert listed == [c["name"] for c in fx.comparisons_newest_first[:10]]
    for page in pages:
        more = page["more_on_cloud"]
        assert is_cloud_feature(more) and set(more) == set(CLOUD_FEATURE_KEYS) and len(more) == 5, more
        assert more["next"] == "https://poissonlabs.ai/platform/"


@pytest.mark.scene("setup_pending")
def test_LT5_tenant_is_local(api, fx, backend):
    """Every record in every answer of the scripted session of every open call, O14 and O15 among them, has `tenant` "local" and `by.id` "local"."""
    session = Session(api, fx, backend).run()
    assert session.left_out == [], f"the session left out {session.left_out}"
    found = session_records(session)
    assert found
    for record in found:
        assert record["tenant"] == "local", record
        assert record["by"]["id"] == "local", record


def test_LT6_listens_on_loopback_only(api, backend):
    """The server's address is a loopback address, this machine has at least one address that is not loopback, and a connection to the server's port on every such address is not accepted."""
    host = urllib.parse.urlsplit(backend.address).hostname
    assert ipaddress.ip_address(host).is_loopback, host
    api.get("/health", token=None).must_be(200)
    others = sorted(other_addresses())
    assert others, ("this machine has no address but loopback, so nothing here can show that the server refuses "
                    "another interface: run LT6 on a machine with a network interface")
    for address in others:
        try:
            with socket.create_connection((address, port_of(backend)), timeout=1.5):
                accepted = True
        except OSError:
            accepted = False
        assert not accepted, f"the server accepted a connection on {address}:{port_of(backend)}"


def test_LT7_foreign_host_header_refused(api, backend):
    """A request whose `Host` is another name, or the loopback address with another port, is refused (no 2xx or 3xx answer), while the same request with its own `Host` answers 200."""
    api.get("/health", token=None).must_be(200)
    api.get("/systems").must_be(200)
    for host in ("example.invalid", f"example.invalid:{port_of(backend)}", "127.0.0.1:1", "192.0.2.7"):
        for path, token in (("/health", None), ("/systems", backend.token)):
            try:
                status = api.get(path, token=token, headers={"Host": host}).status
            except (urllib.error.URLError, OSError):
                continue  # the connection was closed: refused
            assert status >= 400, f"{path} with Host {host} answered {status}"


@pytest.mark.scene("setup_pending")
def test_LT8_opens_no_connection_to_poisson(api, fx, backend):
    """Across the scripted session that makes every open call, O14 and O15 among them, and every live cloud, runner and Local Product call, no host the server tried to connect to is a Poisson host: each is a loopback address, or a name that does not hold `poisson`; and a connection the loader has the server process try, to a port the test listens on, is among them."""
    session = Session(api, fx, backend).run()
    assert session.left_out == [], f"the session left out {session.left_out}"
    for call in calls.CLOUD + calls.RUNNER + calls.PRODUCT:
        bare(api, call, fx)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        need(backend, "reach")("127.0.0.1", listener.getsockname()[1])
    hosts = [str(h) for h in need(backend, "outbound")()]
    assert any(is_loopback(h.rsplit(":", 1)[0]) or is_loopback(h) for h in hosts), \
        f"`backend.outbound()` did not record the connection the server process was made to try: {hosts}"
    for h in hosts:
        if is_loopback(h) or is_loopback(h.rsplit(":", 1)[0]):
            continue
        assert not is_address(h) and not is_address(h.rsplit(":", 1)[0]), \
            f"`backend.outbound()` gives the address {h}: a host is given by the name the server asked for (LOADER.md), or nothing shows whose it is"
        assert POISSON_HOST_WORD not in h.lower(), f"the server tried to connect to {h}"


@pytest.mark.scene("setup_pending")
def test_LT9_holds_no_cloud_address_or_token(api, fx, backend):
    """After the scripted session, no file the server read or wrote, and no file under its root, holds a cloud address (an address of a Poisson host whose path starts `/api/`); and a cloud token and a cloud host offered to it in a request are in none of them."""
    cloud_token, cloud_host = "pct-cloud-token-5d1e8a3c7b9f", "pct-cloud-5d1e8a3c.poisson.invalid"
    api.get("/whoami", headers={"X-Poisson-Cloud-Token": cloud_token})
    api.put(f"/systems/{q(fx.system)}/send", {"send": True, "tool_names": "clear", "key_env": None, "by": "Sam Tester",
                                             "cloud_token": cloud_token, "cloud_address": f"https://{cloud_host}/api/v1"})
    session = Session(api, fx, backend).run()
    assert session.left_out == [], f"the session left out {session.left_out}"
    root = Path(need(backend, "root"))
    paths = {Path(p) for p in need(backend, "files_touched")()} | {p for p in root.rglob("*") if p.is_file()}
    looked = 0
    for path in sorted(paths):
        if not path.is_file() or "/.git/" in path.as_posix():
            continue
        data = path.read_bytes()
        looked += 1
        assert cloud_token.encode() not in data, f"{path} holds a cloud token"
        assert cloud_host.encode() not in data, f"{path} holds the cloud host it was offered"
        hit = CLOUD_ADDRESS.search(data)
        assert hit is None, f"{path} holds a cloud address: {hit.group(0)!r}"
    assert looked, "no file was looked at"


def test_LT10_dashboard_asks_only_its_own_origin(api, backend):
    """Every dashboard page, and every stylesheet, script and page it references from its own origin, references nothing on another origin: no `src`, `href`, `url()`, `@import` or absolute address, fonts included. The one exception is the followed link to the Poisson Cloud page, `https://poissonlabs.ai/platform/`, by that exact address (restated at 1.2.11)."""
    pages = list(need(backend, "pages"))
    assert pages
    opened = use_code(pages[0], new_code(api))
    cookie = cookie_of(opened)
    assert cookie, "the one-time code opened no session"
    got, foreign = crawl(pages, {"Cookie": cookie})
    for page in pages:
        assert got[page].status == 200, f"{page} answered {got[page].status}"
    assert not foreign, f"the dashboard asks another origin: {foreign[:10]}"


@pytest.mark.scene("setup_pending")
def test_LT11_writes_only_the_listed_files(api, fx, backend, tmp_path):
    """After the scripted session, O14 and O15 among them, every file made or changed under the server's root matches one of the loader's listed kinds, which are the contract's ten (token, install, plans, jobs, registration, run layer, and since 1.2 pins, production, imports, tags), or is a system's `poisson.toml`; no kind's pattern is wide enough to take a file that is not the server's; one of the registration's patterns names `.poisson/lab/registration.json` and every one of the run layer's holds `.poisson/upstream/`; and nothing was written outside the root, where a root that is the work folder itself holds everything under it."""
    root = Path(need(backend, "root"))
    work = tmp_path / "backend"
    written = need(backend, "written")
    assert set(written) == set(KINDS), f"the loader's `written` lists {sorted(written)}, not the contract's ten kinds {sorted(KINDS)}"
    patterns = [p for kind in written.values() for p in kind]
    for kind, globs in written.items():
        assert globs, f"the kind `{kind}` lists no pattern"
        for p in globs:
            wide = [probe for probe in NOT_THE_SERVERS if fnmatch.fnmatch(probe, p)]
            assert not wide, f"the pattern {p!r} of `{kind}` takes {wide}, which no local server writes"
    assert any(p.endswith(".poisson/lab/registration.json") for p in written["registration"]), written["registration"]
    assert all(".poisson/upstream/" in p for p in written["run_layer"]), written["run_layer"]
    began = time.time() - 2
    before, around = snapshot(root), snapshot(work)
    session = Session(api, fx, backend).run()
    assert session.left_out == [], f"the session left out {session.left_out}"
    setup_files = {"repo/poisson.toml", "second/poisson.toml"}
    made = changes(before, snapshot(root))
    assert made, "the session wrote no file under the root, so nothing was held"
    stray = [rel for rel in made if rel not in setup_files and not any(fnmatch.fnmatch(rel, p) for p in patterns)]
    assert not stray, f"written outside the listed kinds: {stray}"
    inside = None
    if root.resolve().is_relative_to(work.resolve()):
        below = root.resolve().relative_to(work.resolve()).as_posix()
        inside = "" if below == "." else below + "/"  # a root that is the work folder itself holds everything under it
    outside = [rel for rel in changes(around, snapshot(work)) if inside is None or not rel.startswith(inside)]
    assert not outside, f"written outside the root: {outside}"
    for path in {Path(p) for p in need(backend, "files_touched")()}:
        if path.is_file() and not path.resolve().is_relative_to(work.resolve()) and "__pycache__" not in path.parts \
                and path.stat().st_mtime >= began and not path.resolve().is_relative_to(fx.folder.resolve()):
            raise AssertionError(f"written outside the root: {path}")


def test_LT12_dashboard_cookie_from_a_one_time_code(api, backend):
    """A code from O45 sets a session cookie the first time it is used and never again; one used 59 seconds on still works and one used 61 seconds on does not; and neither the cookie nor any page or file the dashboard serves holds the server's token."""
    pages = list(need(backend, "pages"))
    code = new_code(api)
    first = use_code(pages[0], code)
    cookie = cookie_of(first)
    assert cookie, "the code opened no session"
    assert cookie_of(use_code(pages[0], code)) is None, "the code opened a second session"
    in_time = new_code(api)
    backend.advance(59)
    assert cookie_of(use_code(pages[0], in_time)), "a code 59 seconds old opened no session"
    late = new_code(api)
    backend.advance(61)
    assert cookie_of(use_code(pages[0], late)) is None, "a code 61 seconds old opened a session"
    token = backend.token
    assert token not in cookie and token not in (first.header("set-cookie") or "")
    got, _ = crawl(pages, {"Cookie": cookie})
    for url, reply in list(got.items()) + [(pages[0], first)]:
        assert token.encode() not in reply.raw, f"{url} holds the token"
        assert all(token not in v for v in reply.headers.values()), f"{url}'s headers hold the token"


@pytest.mark.scene("setup_pending")
def test_LT13_part_history_is_this_machines_ten(api, fx, backend):
    """Every name under any part's `changes` in O18 is one of the fixture's 10 newest comparisons (of 12), and every record in every answer of the scripted session, O14 and O15 among them, carries this machine's own install."""
    newest = {c["name"] for c in fx.comparisons_newest_first[:10]}
    body = api.get(f"/systems/{q(fx.system)}/map").must_be(200).json
    named = [entry["name"] for group in fields(body, "changes") if isinstance(group, list)
             for entry in group if isinstance(entry, dict) and "name" in entry]
    assert named, "no part lists a change"
    assert set(named) <= newest, sorted(set(named) - newest)
    session = Session(api, fx, backend).run()
    assert session.left_out == [], f"the session left out {session.left_out}"
    other = api.with_(install=OTHER_INSTALL)
    for path in (f"/systems/{q(fx.system)}/plans", "/jobs", f"/systems/{q(fx.system)}/runs", "/systems"):
        session.made.append((calls.one("O6"), other.get(path)))
    for record in session_records(session):
        assert record["install"] == fx.install, record


def test_LT14_registration_read_where_stage_1_wrote_it(api, fx, backend):
    """The system whose folder holds `.poisson/lab/registration.json` has that record's `accepted_at` in O9 and its `here`, `repos` names and accept time in O19's envelope; the downstream command the backend ran for that O19 was passed the record's `here`, each of its `repos` with its folder, and its accept time; and after O12 the only files under the root holding a `poisson.lab.registration/1` record are `.poisson/lab/registration.json` files."""
    registration = fx.registration
    setup = api.get(f"/systems/{q(fx.system)}/setup").must_be(200).json
    assert setup["accepted_at"] == registration["accepted_at"]
    answer = api.post(f"/systems/{q(fx.system)}/downstream", fx.downstream("node")["request"]).must_be(200).json
    envelope = answer["downstream"]
    assert envelope["asked"]["home"] == registration["here"]
    said = [str(v) for _, v in walk(envelope) if isinstance(v, str)]
    assert registration["accepted_at"] in said
    for repo in registration["repos"]:
        assert repo in said, f"the envelope does not show the registered repo {repo}"
    command = downstream_commands(backend)[-1]
    assert passed(command, registration["here"]), f"the downstream command was not passed `here`: {command}"
    assert passed_instant(command, [registration["accepted_at"]]), f"the downstream command was not passed the accept time: {command}"
    for repo, folder in registration["repos"].items():
        assert passed(command, repo) and passed(command, folder), f"the downstream command was not passed the repo {repo} at {folder}: {command}"
    api.put(f"/systems/{q(fx.system)}/setup", {"text": setup["text"]}).must_be(200)
    root = Path(need(backend, "root"))
    for path in root.rglob("*"):
        if path.is_file() and "/.git/" not in path.as_posix() and b"poisson.lab.registration/1" in path.read_bytes():
            assert path.as_posix().endswith(".poisson/lab/registration.json"), f"a registration is written at {path}"


def test_LT15_runner_and_local_products_calls_not_served(api, fx):
    """Each of C21's seven calls and each of C22's calls with a path of its own, and O20 with `kind: "onboard"` (C22.31), answers 404 `not_in_this_version`; O45 and O46 (C22.38, C22.37) are served; and, the local server having no projects, every system of O6 and the system of O7 carries `project` as `null` (GAPS.md, C71). Amended at 1.2: the catalogue's sentence now says the last; the check is the one held since 1.1.3."""
    for call in calls.RUNNER:
        query = {"project": fx.project} if call.id == "C21.7" else None
        bare(api, call, fx, client="runner", query=query).must_be_error(404, "not_in_this_version")
    for call in calls.PRODUCT:
        bare(api, call, fx).must_be_error(404, "not_in_this_version")
    make_plan(api, fx, "onboard").must_be_error(404, "not_in_this_version")
    assert set(calls.PRODUCT_ALSO) == {"C22.31", "C22.37", "C22.38"}
    api.post("/session/code").must_be(CODE_STATUS)
    api.get("/results/format", token=None).must_be(200)
    systems = api.items("/systems")
    assert fx.system in [s["name"] for s in systems]
    for system in systems + [api.get(f"/systems/{q(fx.system)}").must_be(200).json]:
        assert "project" in system, f"system {system['name']} has no `project`: on the local server it is there, and `null`"
        assert system["project"] is None, f"system {system['name']} names a project, {system['project']!r}: the local server has none"


def test_LT16_cookie_call_without_a_client_word_is_the_dashboards(api, fx, backend):
    """A call carrying the session cookie a one-time code opened, with no `X-Poisson-Client` and no token, is answered as the dashboard's: O6 answers 200, and O45, which answers `chat` and `cli` a code, answers 403 `not_allowed` as it does the dashboard (OT88) and makes no code; without the cookie the same O6 answers 400 `bad_request`."""
    pages = list(need(backend, "pages"))
    cookie = cookie_of(use_code(pages[0], new_code(api)))
    assert cookie, "the one-time code opened no session"
    reply = api.get("/systems", client=None, token=None, headers={"Cookie": cookie})
    assert reply.status == 200, f"O6 with the dashboard's cookie and no client word answered {reply.status} {reply.raw[:200]!r}: not as the dashboard's"
    asked = api.post("/session/code", client=None, token=None, headers={"Cookie": cookie})
    assert asked.is_json and asked.is_error(403, "not_allowed"), \
        f"O45 with the dashboard's cookie and no client word answered {asked.status} {asked.raw[:200]!r}: not as the dashboard's"
    api.get("/systems", client=None, token=None).must_be_error(400, "bad_request")


# ---- a call made only at a cloud address ---------------------------------------------------------


def test_LT17_calls_made_only_at_a_cloud_address_not_served_at_home(api, fx, backend, contract_document):
    """C1, C2, C20, C22.1, C22.3 and C25 to C37 each answer 404 `not_in_this_version` on the local server, never 402, to a terminal's token and to the dashboard's session alike; and `GET /contract` lists each with `served: false`."""
    said = {(c["id"], c["method"], c["path"]): c["served"] for c in contract_document["calls"]}
    cookie, _ = need(backend, "session")("admin")
    browser = api.with_(token=None, install=None, client="dashboard", extra={"Cookie": cookie, "Origin": origin_of(api.address)})
    browser.get("/whoami").must_be(200)  # the session is a good one
    asked = [c for c in calls.AT_A_CLOUD_ADDRESS]
    assert {c.id for c in asked} == {"C1", "C2", "C20", "C22.1", "C22.3"} | {f"C{n}" for n in range(25, 38)}
    for call in asked:
        assert said.get((call.id, call.method, call.path)) is False, \
            f"GET /contract says {said.get((call.id, call.method, call.path), 'nothing')} of {call.id} {call.method} {call.path}"
        for who, sender in (("a terminal", api), ("the dashboard", browser)):
            reply = bare(sender, call, fx)
            assert reply.status != 402, f"{call.id} {call.method} {call.path} answered 402 to {who}"
            assert reply.is_json and reply.is_error(404, "not_in_this_version"), \
                f"{call.id} {call.method} {call.path} answered {who} {reply.status} {reply.raw[:200]!r}"
