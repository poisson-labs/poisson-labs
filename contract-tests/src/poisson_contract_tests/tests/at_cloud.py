"""What the tests of 1.3's cloud calls share: a signed-in member, a project that takes records, the records to
send, and one good request of every call made at a cloud address that a backend serves.

Three things of the backend's come from its loader and from nowhere else, since no call of the contract gives them
(LOADER.md): a member's session (`session`), a project with its switch set (`project`) and the person at the
sign-in page (`approve`).
"""

from __future__ import annotations

import hashlib
import json
import urllib.parse
from typing import Any

from .. import calls
from ..fixture import Fixture
from ..loader import need
from ..wire import Api, Reply, q

#: The four switches, `send_records` for each project and the other three for the whole team.
SWITCHES = ("send_records", "send_content", "pooled_statistics", "training")
#: The two of the team's that can be turned on.
TEAM_SWITCHES = ("pooled_statistics", "training")

#: A second system of the customer's, and a project's name for it.
OTHER_SYSTEM = "cs-returns"

PROJECT_UNKNOWN = ("Not sent: Poisson Cloud has no project for this system yet. An admin adds it in Poisson Cloud, "
                   "using the system id and name the lab prints.")
SENDING_OFF = "Not sent: sending is off for this project in Poisson Cloud. An admin can turn it on there."


def served(document: dict) -> set[str]:
    return {c["id"] for c in document.get("calls", []) if c.get("served") is True}


def served_calls(document: dict) -> set[tuple[str, str, str]]:
    """Each call `GET /contract` says is served, as `Call.key` names it. An id can have several calls and a backend
    may serve some of them, so a test that makes every call of an id asks this and not `served`."""
    return {(c["id"], c["method"], c["path"]) for c in document.get("calls", []) if c.get("served") is True}


def no_checkout(document: dict) -> bool:
    """The backend holds result records and no repository (`limits.checkout` false); one that does not say has a checkout."""
    return (document.get("limits") or {}).get("checkout", True) is False


# ---- a signed-in member


def origin_of(api: Api) -> str:
    u = urllib.parse.urlsplit(api.address)
    return f"{u.scheme}://{u.netloc}"


def signed_in(api: Api, backend: Any, role: str = "admin", **more: Any) -> Api:
    """The same address as a signed-in member's browser asks it: the session's cookie, the page's own origin, the
    client word `dashboard`, and neither a token nor an install. `member` is the id a change's `by` names."""
    cookie, member = need(backend, "session")(role, **more)
    assert isinstance(cookie, str) and "=" in cookie and isinstance(member, str) and member
    return api.with_(token=None, client="dashboard", member=member, extra={"Cookie": cookie, "Origin": origin_of(api)})


def new_project(admin: Api, name: str, system: str, **kw: Any) -> Reply:
    """C22.3."""
    return admin.post("/projects", {"name": name, "system": system, "by": admin.member}, **kw)


# ---- the switches


def state_of(who: Api) -> dict:
    return who.get("/consent").must_be(200).json


def entry(state: dict, switch: str, project: str | None = None) -> dict:
    """A switch's entry in C20's state, for `send_records` that of one project, by its name."""
    (found,) = [s for s in state["switches"] if s["switch"] == switch]
    if project is None:
        return found
    (one,) = [p for p in found["projects"] if p["project"]["name"] == project]
    return one


def change(admin: Api, state: dict, switch: str, value: bool, project: str | None = None, **more: Any) -> Reply:
    """C20's `PUT`, as the page sends it: with the words the state shows and, for a project's switch, that project's id."""
    words = entry(state, switch).get("text_on" if value else "text_off") or {"id": "no-words-shown"}
    body = {"switch": switch, "value": value, "by": admin.member, "text": words["id"], "basis": state["basis"], **more}
    if project is not None:
        body["project"] = entry(state, switch, project)["project"]["id"]
    return admin.put("/consent", body)


def values(state: dict) -> dict[tuple[str, str | None], bool]:
    """Every switch as it stands, each project's `send_records` by the project's name."""
    out: dict[tuple[str, str | None], bool] = {(s, None): entry(state, s)["value"] for s in SWITCHES if s != "send_records"}
    out.update({("send_records", p["project"]["name"]): p["value"] for p in entry(state, "send_records")["projects"]})
    return out


# ---- the records to send


def preview(api: Api, fx: Fixture, name: str) -> bytes:
    """The record of one of the fixture's comparisons, byte for byte: O43's answer, or, on a backend with no
    checkout, which serves no O43, the fixture's kept file."""
    if no_checkout(api.get("/contract", token=None).must_be(200).json):
        return fx.bytes(fx.added["records"]["files"][name])
    return api.get(f"/results/{q(name)}/preview").must_be(200).raw


def others(fx: Fixture) -> list[str]:
    """The comparisons with a kept record that are neither `worse` nor `model_swap`, oldest first."""
    named = {fx.comparison("worse")["name"], fx.comparison("model_swap")["name"]}
    return [name for name in fx.added["records"]["files"] if name not in named]


def record_of(raw: bytes) -> dict:
    return json.loads(raw)


def as_bytes(record: dict) -> bytes:
    return json.dumps(record).encode()


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def store(api: Api, raw: bytes, **kw: Any) -> Reply:
    """C1, as a client sends it: the key is the body's own digest."""
    kw.setdefault("key", digest(raw))
    return api.post("/results", body=raw, **kw)


def held(api: Api, ids: list[str]) -> set[str]:
    """C2: which of those ids the backend says it holds."""
    reply = api.post("/results/have", {"ids": ids}).must_be(200)
    assert reply.first_key == "schema" and reply.json["schema"] == "poisson.api.results_have/1", reply.raw[:200]
    have = reply.json["have"]
    assert isinstance(have, list) and set(have) <= set(ids) and len(have) == len(set(have)), have
    return set(have)


def taking(api: Api, fx: Fixture, backend: Any, send: bool = True, **more: Any) -> str:
    """The project of the fixture's system, with its switch on: what C1 needs before it takes a record. Its name."""
    return need(backend, "project")(fx.system, fx.project, send, **more)["name"]


# ---- signing in


def start_sign_in(api: Api, **body: Any) -> dict:
    """C25, which carries no token, no key and no install."""
    return api.post("/auth/device", body, token=None, key=None, install=None).must_be(200).json


def poll(api: Api, value: str) -> Reply:
    """C26."""
    return api.post("/auth/device/token", {"poll": value}, token=None, key=None, install=None)


def connect(api: Api, backend: Any, member: str = "member") -> dict:
    """A whole sign-in: the code, the person's yes, and the poll that answers the token."""
    started = start_sign_in(api)
    need(backend, "approve")(started["user_code"], member)
    return {**poll(api, started["poll"]).must_be(201).json, "poll": started["poll"]}


# ---- one good request of every call served, for the group O tests


def token_calls(document: dict) -> list[calls.Call]:
    """The calls made at a cloud address with a bearer token that this backend serves: C1, C2 and C27."""
    have = served(document)
    return [c for c in calls.AT_A_CLOUD_ADDRESS if c.id in ("C1", "C2", "C27") and c.id in have]


#: The calls `sweep` makes, by the one it waits for: it asks C2 where C1 is served, and C26 and C27 where C25 is,
#: since it signs in to sign out.
SWEPT = {"C1": ("C1", "C2"), "C20": ("C20",), "C25": ("C25", "C26", "C27")}


def swept(document: dict) -> set[str]:
    """The ids of the served calls that `sweep` asks. One served without the call `sweep` waits for is not among them."""
    have = served(document)
    return {id for first, ids in SWEPT.items() if first in have for id in ids} & have


def sweep(api: Api, fx: Fixture, backend: Any, document: dict, surprise: bool = False) -> list[tuple[calls.Call, Reply]]:
    """One good request of each of C1, C2, C20, C25, C26, C27 and a session's O3 that `GET /contract` says is
    served, and what each answered; with `surprise`, the same requests each with a field no version knows. Empty on
    the local server, which serves none of them. (C22.1 and C22.3 are in `product.requests`.)"""
    have, out = served(document), []
    more: dict[str, Any] = {"surprise": 1} if surprise else {}
    query = {"surprise": "1"} if surprise else None

    def add(id: str, reply: Reply, method: str | None = None) -> None:
        out.append((calls.one(id, method), reply))

    if "C1" in have:
        taking(api, fx, backend)
        record = record_of(preview(api, fx, fx.comparison("worse")["name"]))
        add("C1", store(api, as_bytes({**record, **more})))
        add("C2", api.post("/results/have", {"ids": [record["id"]], **more}))
    if "C20" in have:
        admin = signed_in(api, backend)
        add("C20", admin.get("/consent", query=query), "GET")
        add("C20", change(admin, state_of(admin), "pooled_statistics", True, **more), "PUT")
        if not surprise:
            add("O3", admin.get("/whoami"))
    if "C25" in have:
        add("C25", api.post("/auth/device", more, token=None, key=None, install=None))
        started = start_sign_in(api)
        add("C26", api.post("/auth/device/token", {"poll": started["poll"], **more}, token=None, key=None, install=None))
        token = connect(api, backend)["cli_token"]
        add("C27", api.post("/auth/logout", more, token=token, key=None))
    return out
