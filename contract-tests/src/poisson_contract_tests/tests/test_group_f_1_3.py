"""Group F, the tests contract 1.3 adds: signing in, projects, the four switches, and results sent to a cloud address.

FT117 to FT136, and the halves of older tests that run on a backend which serves 1.3's calls and nothing of 1.1's
wider ones (the ids that end in `a`). What no call of the contract gives, a test has from the loader: a member's
session, a project with its switch set, the person at the sign-in page (LOADER.md; `at_cloud.py`).
"""

from __future__ import annotations

import re
import secrets
from typing import Any

import pytest

from .. import calls
from ..fixture import parse_utc
from ..loader import need
from ..plugin import OTHER_INSTALL
from ..wire import ID, PROJECT_NAME, RECORD_KEYS, UTC, Api, Reply, holds, q, strings
from . import at_cloud as C
from .test_group_f_product import NOT_SLUGS

USER_CODE = re.compile(r"^[A-Z0-9-]{4,20}$")
PAGE = re.compile(r"^https://[!-~]+$|^http://(127\.0\.0\.1|localhost|\[::1\])[:/][!-~]*$")
INVALID_NAME = ("Project not created: \"{name}\" isn't a valid project name. Use lowercase letters and numbers joined by single "
                "hyphens, such as cs-agents.")
CONSENT_KEYS = {"schema", "id", "switch", "project", "value", "old_value", "at", "by", "format", "terms", "text"}
OTHER_TENANT = {"tenant": "other_tenant"}
A_DAY_S = 24 * 3600


def loader_token(backend: Any, word: str) -> str:
    """One of the loader's other tokens, read when it is needed: `machine` is there once its project is."""
    held = need(backend, "tokens")
    assert word in held, f"the loader gives no `tokens[{word!r}]`: it has {sorted(held)}"
    return held[word]


def machine(api: Api, backend: Any, word: str = "machine") -> Api:
    """A machine, which sends with its own token under the word `action`."""
    return api.with_(token=loader_token(backend, word), client="action")


def moved_to(raw: bytes, system: str) -> bytes:
    """The same record, id and all, as another system of the customer's would have made it."""
    record = C.record_of(raw)
    record["system"]["id"] = system
    return C.as_bytes(record)


def with_other_bytes(raw: bytes) -> bytes:
    """A record of the same id whose bytes differ, as after an upgrade: one word of it is another."""
    record = C.record_of(raw)
    record["versions"]["lab"] = "9.9.9"
    other = C.as_bytes(record)
    assert other != raw and C.record_of(other)["id"] == C.record_of(raw)["id"]
    return other


def ended(api: Api, token: str, client: str = "cli") -> bool:
    reply = api.get("/whoami", token=token, client=client)
    if reply.status == 200:
        return False
    reply.must_be_error(401, "bad_token")
    return True


def slugs(admin: Api) -> list[str]:
    return [p["name"] for p in admin.items("/projects")]


# ---- one tenant's records are never another's ------------------------------------------------


@pytest.mark.needs("C1", "C2")
def test_FT6a_tenants_never_mix_in_what_is_sent(api, fx, backend):
    """An id one tenant holds is not in another tenant's `have`; the same id sent under the other tenant, with other bytes, is stored there as its own (201, never `held_differs`); and each tenant's copy still answers its own first receipt."""
    raw = C.preview(api, fx, fx.comparison("worse")["name"])
    record, theirs = C.record_of(raw)["id"], with_other_bytes(raw)
    C.taking(api, fx, backend)
    mine = C.store(api, raw).must_be(201).json
    other = api.with_(token=loader_token(backend, "other_tenant"), install=OTHER_INSTALL)
    assert other.get("/whoami").must_be(200).json["tenant"] != api.get("/whoami").must_be(200).json["tenant"]
    assert C.held(other, [record]) == set()
    C.store(other, raw).must_be_error(409, "refused", "project_unknown")  # the first tenant's project is not theirs
    C.taking(api, fx, backend, **OTHER_TENANT)
    kept = C.store(other, theirs).must_be(201).json
    assert kept["sha256"] == C.digest(theirs)
    assert C.store(api, raw).must_be(200).json == mine
    assert C.store(other, theirs).must_be(200).json == kept


@pytest.mark.needs("C1", "C35")
def test_FT76a_sent_records_keep_the_senders_install(api, fx, backend):
    """A result sent through C1 with another install's `X-Poisson-Install` is in C35's list under that install and no other."""
    C.taking(api, fx, backend)
    raw = C.preview(api, fx, fx.comparison("worse")["name"])
    C.store(api.with_(install=OTHER_INSTALL), raw).must_be(201)
    listed = C.signed_in(api, backend).items("/results")
    (row,) = [r for r in listed if r["id"] == C.record_of(raw)["id"]]
    assert row["install"] == OTHER_INSTALL, row


# ---- the four switches -------------------------------------------------------------------------


@pytest.mark.needs("C20")
def test_FT14a_send_content_cannot_be_turned_on(api, fx, backend):
    """An admin's `PUT /consent` that turns `send_content` on answers 409 `refused`, `not_available_yet`, and the state is as it was; its entry says `available: false` and carries no words to agree to."""
    admin = C.signed_in(api, backend)
    before = C.state_of(admin)
    entry = C.entry(before, "send_content")
    assert entry["available"] is False and entry["value"] is False
    assert "text_on" not in entry and "text_off" not in entry, entry
    C.change(admin, before, "send_content", True).must_be_error(409, "refused", "not_available_yet")
    assert C.state_of(admin) == before


@pytest.mark.needs("C20")
def test_FT78a_four_switches_kept_apart(api, fx, backend):
    """Each switch that can be turned on, turned on or off alone, with every other off and with every other on, leaves every other as it was; and `send_records` turned on for one project leaves another project's off."""
    make = need(backend, "project")
    first, second = make(fx.system, fx.project, False)["name"], make(C.OTHER_SYSTEM, C.OTHER_SYSTEM, False)["name"]
    admin = C.signed_in(api, backend)
    stands = C.values(C.state_of(admin))
    assert not any(stands.values()), f"a switch nobody turned on is on: {stands}"
    assert ("send_records", second) in stands
    moved = (("send_records", first), *((switch, None) for switch in C.TEAM_SWITCHES))
    for others in (False, True):  # each turned on and off with every other off, and then with every other on
        for switch, project in moved:
            C.change(admin, C.state_of(admin), switch, others, project).must_be(200)
            stands[switch, project] = others
        for switch, project in moved:
            for value in (not others, others):
                C.change(admin, C.state_of(admin), switch, value, project).must_be(200)
                stands[switch, project] = value
                assert C.values(C.state_of(admin)) == stands, f"turning `{switch}` {'on' if value else 'off'} moved another switch"


# ---- projects ------------------------------------------------------------------------------------


@pytest.mark.needs("C22.1", "C22.3")
def test_FT47a_projects_listed_in_slug_order(api, fx, backend):
    """C22.1 lists projects, made in another order, by slug; each carries the six record keys, `install` `null`, `system` as `{id, customer_id}` with the customer's own system id, `team`, and `send_records` as its switch stands, `false` when made; and a page of one walks to the same list."""
    admin = C.signed_in(api, backend)
    made, there = {}, slugs(admin)
    for name, system in (("zebra-agents", "Zebra.Agents_1"), ("ape-agents", "ape-agents"), ("middle-agents", "middle")):
        reply = C.new_project(admin, name, system).must_be(201)
        assert reply.first_key == "schema" and reply.json["schema"] == "poisson.api.project/1"
        made[name] = system
        assert reply.json["send_records"] is False, f"{name}: a new project's switch is not off"
    C.change(admin, C.state_of(admin), "send_records", True, "middle-agents").must_be(200)
    whole = admin.items("/projects")
    assert [p["name"] for p in whole] == sorted([*made, *there]), "the projects are not in slug order"
    for p in (p for p in whole if p["name"] in made):
        assert set(RECORD_KEYS) <= set(p) and "schema" not in p, sorted(p)
        assert ID.match(p["id"]) and p["id"].startswith("prj_") and p["install"] is None and UTC.match(p["created_at"]), p
        assert p["by"]["id"] == admin.member
        assert set(p["system"]) == {"id", "customer_id"} and p["system"]["customer_id"] == made[p["name"]], p["system"]
        assert ID.match(p["system"]["id"]) and p["system"]["id"].startswith("sys_") and p["system"]["id"] != p["id"]
        assert PROJECT_NAME.match(p["team"]), p["team"]
        assert p["send_records"] is (p["name"] == "middle-agents"), p
    assert [i["name"] for page in admin.pages("/projects", limit=1) for i in page["items"]] == [p["name"] for p in whole]


@pytest.mark.needs("C22.1", "C22.3")
def test_FT100a_project_name_outside_the_pattern_refused(api, fx, backend):
    """C22.3 with a `name` that is no slug (a capital, a space, a leading dash, a trailing dash, two dashes together, an underscore, a typed name) or of 81 characters answers 400 `bad_request`, `invalid_name`, and the list is unchanged; a slug of 80 is made; and every name C22.1 lists matches the pattern."""
    need(backend, "project")(fx.system, fx.project, False)
    admin = C.signed_in(api, backend)
    before = admin.items("/projects")
    for what, name in {**NOT_SLUGS, "81 characters": "a" * 81}.items():
        reply = C.new_project(admin, name, C.OTHER_SYSTEM)
        assert reply.is_error(400, "bad_request", "invalid_name"), f"{what} ({name!r}) answered {reply.status} {reply.reason!r}"
        assert admin.items("/projects") == before, f"the refused name {name!r} made something"
    C.new_project(admin, "a" * 80, C.OTHER_SYSTEM).must_be(201)
    assert sorted(slugs(admin)) == sorted([*(p["name"] for p in before), "a" * 80])
    assert all(PROJECT_NAME.match(name) for name in slugs(admin))


@pytest.mark.needs("C22.1", "C22.3")
def test_FT103a_new_project_needs_a_key(api, fx, backend):
    """C22.3, a good request but for its missing `Idempotency-Key`, answers 400 `bad_request` and makes nothing; with a key it is made, 201; and the same key and body again answers the same project, 201 or 200, with `Idempotent-Replayed: true`, and makes no second."""
    admin = C.signed_in(api, backend)
    before = slugs(admin)
    C.new_project(admin, C.OTHER_SYSTEM, C.OTHER_SYSTEM, key=None).must_be_error(400, "bad_request")
    assert slugs(admin) == before
    key = secrets.token_hex(16)
    made = C.new_project(admin, C.OTHER_SYSTEM, C.OTHER_SYSTEM, key=key).must_be(201)
    again = C.new_project(admin, C.OTHER_SYSTEM, C.OTHER_SYSTEM, key=key).must_replay(made)
    assert again.json["id"] == made.json["id"]
    assert sorted(slugs(admin)) == sorted([*before, C.OTHER_SYSTEM])


@pytest.mark.needs("C22.3")
def test_FT116a_invalid_name_sentence_is_fixed(api, fx, backend):
    """C22.3 with the name `cs-Returns` is refused with `invalid_name`'s fixed sentence holding that name."""
    name = "cs-Returns"
    refused = C.new_project(C.signed_in(api, backend), name, C.OTHER_SYSTEM).must_be_error(400, "bad_request", "invalid_name")
    assert refused.json["sentence"] == INVALID_NAME.format(name=name), refused.json["sentence"]


# ---- signing in and out ----------------------------------------------------------------------------


@pytest.mark.needs("C25")
def test_FT117_device_start_answers_a_code_and_no_filled_address(api, backend):
    """C25, with no token, no key and no install, answers 200 `poisson.api.device/1` with `poll`, `user_code` (4 to 20 of `A-Z`, `0-9` and `-`), `verification_uri` (an `https` address, or loopback, 200 characters at most), `expires_in` (300 at most) and `interval`; no other value of it holds the code; the answer for a team that exists and for one that does not differs in nothing but its two secrets; and a `team` that is no slug answers 400 `bad_request`."""
    team = C.connect(api, backend)["team"]
    answers = []
    for body in ({}, {"team": team}, {"team": "no-team-of-this-name"}):
        reply = api.post("/auth/device", body, token=None, key=None, install=None).must_be(200)
        got = reply.json
        assert reply.first_key == "schema" and got["schema"] == "poisson.api.device/1"
        assert {"poll", "user_code", "verification_uri", "expires_in", "interval"} <= set(got), sorted(got)
        assert isinstance(got["poll"], str) and got["poll"]
        assert USER_CODE.match(got["user_code"]), got["user_code"]
        assert PAGE.match(got["verification_uri"]) and len(got["verification_uri"]) <= 200, got["verification_uri"]
        assert type(got["expires_in"]) is int and 0 < got["expires_in"] <= 300 and type(got["interval"]) is int and got["interval"] > 0
        code = got["user_code"].replace("-", "").upper()
        for key, value in got.items():
            if key != "user_code":
                assert not any(code in s.replace("-", "").upper() for s in strings({key: value})), f"`{key}` holds the code"
        answers.append({k: v for k, v in got.items() if k not in ("poll", "user_code")})
    assert answers[0] == answers[1] == answers[2], "C25 says whether a team exists"
    api.post("/auth/device", {"team": "Not A Slug"}, token=None, key=None, install=None).must_be_error(400, "bad_request")


@pytest.mark.needs("C25", "C26")
def test_FT118_poll_is_pending_then_two_tokens(api, backend):
    """Before the person's yes C26 answers 200 `pending` and no token; after it, 201 with two different tokens, `expires_at` 30 days on at most, `team` and `by`; and each token answers O3 as that member under its own client word."""
    started = C.start_sign_in(api)
    waiting = C.poll(api, started["poll"]).must_be(200)
    assert waiting.first_key == "schema" and waiting.json["schema"] == "poisson.api.device_token/1"
    assert waiting.json["status"] == "pending" and not {"cli_token", "mcp_token"} & set(waiting.json)
    need(backend, "approve")(started["user_code"], "member")
    reply = C.poll(api, started["poll"]).must_be(201)
    made = reply.json
    assert reply.first_key == "schema" and made["schema"] == "poisson.api.device_token/1"
    assert made["cli_token"] and made["mcp_token"] and made["cli_token"] != made["mcp_token"]
    now = parse_utc(C.connect(api, backend)["expires_at"])
    assert UTC.match(made["expires_at"]) and abs((now - parse_utc(made["expires_at"])).total_seconds()) < 60
    assert PROJECT_NAME.match(made["team"]) and set(made["by"]) >= {"id", "name"}
    for token, words in ((made["cli_token"], ("cli", "chat")), (made["mcp_token"], ("mcp",))):
        for word in words:
            who = api.get("/whoami", token=token, client=word).must_be(200).json
            assert who["by"]["id"] == made["by"]["id"] and who["signed_in"] is True and sorted(who["scopes"]) == ["read", "send"], who
    backend.advance(30 * A_DAY_S + 60)
    assert ended(api, made["cli_token"]) and ended(api, made["mcp_token"], "mcp"), "a token outlives its 30 days"


@pytest.mark.needs("C25", "C26")
def test_FT119_second_poll_ends_both_tokens(api, backend):
    """A second C26 with a used value answers 409 `refused`, `replayed`, carries no token, and both tokens of that sign-in then answer 401."""
    made = C.connect(api, backend)
    assert not ended(api, made["cli_token"]) and not ended(api, made["mcp_token"], "mcp")
    again = C.poll(api, made["poll"]).must_be_error(409, "refused", "replayed")
    assert not {"cli_token", "mcp_token"} & set(again.json)
    assert ended(api, made["cli_token"]) and ended(api, made["mcp_token"], "mcp")


@pytest.mark.needs("C25", "C26")
def test_FT120_unknown_or_lapsed_poll_is_expired(api, backend):
    """C26 with an unknown value, and with one past its life, approved or not, answers 409 `refused`, `expired`; for a person in two teams who named none, `team_required` is answered once with their `teams`, and the next poll says `expired`; and a sign-in that names one of them gives that team's tokens."""
    C.poll(api, "a-value-nobody-was-given").must_be_error(409, "refused", "expired")
    left, late = C.start_sign_in(api), C.start_sign_in(api)
    need(backend, "approve")(late["user_code"], "member")
    backend.advance(max(left["expires_in"], late["expires_in"]) + 1)
    for started in (left, late):
        C.poll(api, started["poll"]).must_be_error(409, "refused", "expired")
    started = C.start_sign_in(api)
    need(backend, "approve")(started["user_code"], "two_teams")
    asked = C.poll(api, started["poll"]).must_be_error(409, "refused", "team_required")
    teams = asked.json["teams"]
    assert isinstance(teams, list) and len(teams) == 2 and all(PROJECT_NAME.match(t) for t in teams), teams
    C.poll(api, started["poll"]).must_be_error(409, "refused", "expired")
    for team in teams:
        named = C.start_sign_in(api, team=team)
        need(backend, "approve")(named["user_code"], "two_teams")
        assert C.poll(api, named["poll"]).must_be(201).json["team"] == team


@pytest.mark.needs("C25", "C26")
def test_FT121_token_bound_to_its_client_word(api, backend):
    """The terminal's token under `mcp`, and the MCP server's under `cli` and `chat`, each answer 403 `not_allowed`; and so does either under `action`, `runner` and `dashboard`."""
    made = C.connect(api, backend)
    for token, words in ((made["cli_token"], ("mcp", "action", "runner", "dashboard")),
                         (made["mcp_token"], ("cli", "chat", "action", "runner", "dashboard"))):
        for word in words:
            api.get("/whoami", token=token, client=word).must_be_error(403, "not_allowed")


@pytest.mark.needs("C25", "C26", "C27")
def test_FT122_logout_ends_the_terminals_token_and_its_pair(api, backend):
    """One C27 with the terminal's token answers 200 `poisson.api.logout/1`, `ended: true`, and both tokens of that sign-in then answer 401; a second sign-in of the same member keeps both of its tokens; and C27 with the MCP server's token ends that token alone, the terminal's still answering O3."""
    first, second = C.connect(api, backend), C.connect(api, backend)
    assert first["by"]["id"] == second["by"]["id"]
    reply = api.post("/auth/logout", body=b"", token=first["cli_token"], key=None).must_be(200)
    assert reply.first_key == "schema" and reply.json == {"schema": "poisson.api.logout/1", "ended": True}
    assert ended(api, first["cli_token"]) and ended(api, first["mcp_token"], "mcp")
    assert not ended(api, second["cli_token"]) and not ended(api, second["mcp_token"], "mcp")
    api.post("/auth/logout", body=b"", token=second["mcp_token"], client="mcp", key=None).must_be(200)
    assert ended(api, second["mcp_token"], "mcp") and not ended(api, second["cli_token"])
    api.post("/auth/logout", body=b"", token=first["cli_token"], key=None).must_be_error(401, "bad_token")


@pytest.mark.needs("C25", "C26")
def test_FT135_device_poll_refuses_the_guest_seat_and_a_password(api, backend):
    """C26 answers 409 `refused`, `read_only` where the read-only seat said yes, and `password_not_allowed` where a member who signed in there with a password did, with no token in either answer; and the next poll of either says `expired`."""
    for person, reason in (("viewer", "read_only"), ("password", "password_not_allowed")):
        started = C.start_sign_in(api)
        need(backend, "approve")(started["user_code"], person)
        reply = C.poll(api, started["poll"]).must_be_error(409, "refused", reason)
        assert not {"cli_token", "mcp_token"} & set(reply.json), sorted(reply.json)
        C.poll(api, started["poll"]).must_be_error(409, "refused", "expired")


# ---- who is asking ---------------------------------------------------------------------------------


@pytest.mark.needs("C1")
def test_FT123_whoami_answers_a_send_only_token(api, fx, backend):
    """O3 with a token whose one scope is `send`, a machine's, answers 200 with its tenant, `by: null` and `scopes: ["send"]`."""
    C.taking(api, fx, backend)
    for word in ("machine", "send_only"):
        who = machine(api, backend, word).get("/whoami").must_be(200).json
        assert who["tenant"] == api.get("/whoami").must_be(200).json["tenant"]
        assert who["scopes"] == ["send"] and "by" in who and who["by"] is None, (word, who)


@pytest.mark.needs("C1", "C20", "C22.1", "C22.3", "C25", "C26")
def test_FT124_no_token_makes_a_session_only_call(api, fx, backend, contract_document):
    """Every session-only call the backend serves answers 403 `not_allowed` to a member's token, the MCP server's, a machine's and a bad one alike, under the token's own client word and under `dashboard`, with a signed-in member's cookie beside it and without; and no project, switch or consent record has changed."""
    C.taking(api, fx, backend)
    admin = C.signed_in(api, backend)
    state = lambda: (admin.items("/projects"), C.state_of(admin))  # noqa: E731
    before = state()
    pooled = {"switch": "pooled_statistics", "value": True, "by": admin.member, "basis": before[1]["basis"],
              "text": C.entry(before[1], "pooled_statistics")["text_on"]["id"]}
    bodies = {("C20", "PUT"): pooled, ("C22.3", "POST"): {"name": C.OTHER_SYSTEM, "system": C.OTHER_SYSTEM, "by": admin.member}}
    pair = C.connect(api, backend)
    asked = [c for c in calls.SESSION_ONLY if c.id in C.served(contract_document)]
    assert {("C20", "GET"), ("C20", "PUT"), ("C22.1", "GET"), ("C22.3", "POST")} <= {(c.id, c.method) for c in asked}
    for token, word in ((pair["cli_token"], "cli"), (pair["mcp_token"], "mcp"), (loader_token(backend, "machine"), "action"),
                        ("not-a-token-of-any-tenant", "cli")):
        for client in (word, "dashboard"):
            for extra in ({}, admin.extra):
                for call in asked:
                    reply = made_up(api.with_(token=token, client=client, extra=extra, install=None), call, bodies.get((call.id, call.method)))
                    assert reply.is_json and reply.is_error(403, "not_allowed"), \
                        f"{call.id} {call.method} with a token under `{client}` answered {reply.status}: {reply.raw[:200]!r}"
    assert state() == before, "a call made with a token changed something"


def made_up(api: Api, call: calls.Call, body: Any = None, **kw: Any) -> Reply:
    """One call by its method and path, each name in the path made up."""
    path = re.sub(r"\{(\w+)\}", r"no-such-\1", call.path)
    if call.method in ("POST", "PUT"):
        kw["json_body"] = body or {}
    return api.call(call.method, path, **kw)


@pytest.mark.needs("C20")
def test_FT132_whoami_for_a_session_names_role_and_team(api, fx, backend):
    """O3 with a member's session answers `scopes` empty, that member's `role` and `team`, and `by`; with the session's cookie under another client word, 403 `not_allowed`; and with an `Authorization` header beside the cookie, the token's own answer."""
    for role in ("admin", "member", "viewer"):
        who = C.signed_in(api, backend, role)
        reply = who.get("/whoami").must_be(200)
        body = reply.json
        assert reply.first_key == "schema" and body["scopes"] == [] and body["role"] == role and body["by"]["id"] == who.member, body
        assert PROJECT_NAME.match(body["team"]) and body["signed_in"] is True
        for word in ("cli", "chat", "mcp", "action"):
            who.get("/whoami", client=word, install=None).must_be_error(403, "not_allowed")
        both = api.with_(extra=who.extra).get("/whoami").must_be(200).json
        assert both == api.get("/whoami").must_be(200).json and "role" not in both, both


@pytest.mark.needs("C20", "C22.1", "C22.3")
def test_FT134_viewer_reads_projects_and_changes_nothing(api, fx, backend):
    """A viewer's session is answered C22.1's list and O3, and 403 `not_allowed` on C20's `GET` and `PUT` and on C22.3; and nothing has changed."""
    need(backend, "project")(fx.system, fx.project, False)
    admin, viewer = C.signed_in(api, backend), C.signed_in(api, backend, "viewer")
    before = (admin.items("/projects"), C.state_of(admin))
    assert viewer.items("/projects") == before[0]
    assert viewer.get("/whoami").must_be(200).json["role"] == "viewer"
    viewer.get("/consent").must_be_error(403, "not_allowed")
    C.change(viewer, before[1], "pooled_statistics", True).must_be_error(403, "not_allowed")
    C.new_project(viewer, C.OTHER_SYSTEM, C.OTHER_SYSTEM).must_be_error(403, "not_allowed")
    member = C.signed_in(api, backend, "member")
    assert C.state_of(member)["switches"] == before[1]["switches"]
    C.change(member, before[1], "pooled_statistics", True).must_be_error(403, "not_allowed")
    C.new_project(member, C.OTHER_SYSTEM, C.OTHER_SYSTEM).must_be_error(403, "not_allowed")
    assert (admin.items("/projects"), C.state_of(admin)) == before


# ---- results sent ----------------------------------------------------------------------------------


@pytest.mark.needs("C1", "C2")
def test_FT125_result_refused_without_its_project(api, fx, backend):
    """C1 for a `system.id` no project has answers 409 `refused`, `project_unknown`, and with the project made and its switch off, `sending_off`, each with its fixed sentence and `next` `null`; C2 holds neither afterwards; and with the switch on the same bytes are stored."""
    raw = moved_to(C.preview(api, fx, fx.comparison("worse")["name"]), C.OTHER_SYSTEM)
    record, make = C.record_of(raw)["id"], need(backend, "project")
    unknown = C.store(api, raw).must_be_error(409, "refused", "project_unknown").json
    assert (unknown["sentence"], unknown["next"]) == (C.PROJECT_UNKNOWN, None)
    make(C.OTHER_SYSTEM, C.OTHER_SYSTEM, False)
    off = C.store(api, raw).must_be_error(409, "refused", "sending_off").json
    assert (off["sentence"], off["next"]) == (C.SENDING_OFF, None)
    assert C.held(api, [record]) == set()
    make(C.OTHER_SYSTEM, C.OTHER_SYSTEM, True)
    C.store(api, raw).must_be(201)
    assert C.held(api, [record]) == {record}


@pytest.mark.needs("C1", "C2")
def test_FT126_held_id_with_other_bytes_is_refused(api, fx, backend):
    """The same `id` with other bytes answers 409 `refused`, `held_differs`, with the `sha256` of the copy held; and the first bytes sent again still answer 200 with the first receipt, its `sha256` and `received_at` unchanged."""
    C.taking(api, fx, backend)
    raw = C.preview(api, fx, fx.comparison("worse")["name"])
    first = C.store(api, raw).must_be(201).json
    backend.advance(90)
    refused = C.store(api, with_other_bytes(raw)).must_be_error(409, "refused", "held_differs")
    assert refused.json["sha256"] == C.digest(raw), "the refusal does not name the copy held"
    assert C.store(api, raw).must_be(200).json == first
    assert C.held(api, [first["id"]]) == {first["id"]}


@pytest.mark.needs("C1")
def test_FT127_machine_token_sends_for_its_project_alone(api, fx, backend):
    """A machine's token stores its own project's record; its C1 for another project's system, for an unknown one and for a record with no system answers 403 `not_allowed`, the same answer each time."""
    C.taking(api, fx, backend)
    need(backend, "project")(C.OTHER_SYSTEM, C.OTHER_SYSTEM, True)
    sender, raw = machine(api, backend), C.preview(api, fx, fx.comparison("worse")["name"])
    none = C.record_of(raw)
    none["system"] = None
    refused = [C.store(sender, body).must_be_error(403, "not_allowed").json
               for body in (moved_to(raw, C.OTHER_SYSTEM), moved_to(raw, "no-such-system"), C.as_bytes(none))]
    assert refused[0] == refused[1] == refused[2], "a machine is told which systems have a project"
    C.store(sender, raw).must_be(201)


@pytest.mark.needs("C1", "C2")
def test_FT131_c1_says_nothing_of_another_project(api, fx, backend):
    """A machine's token, sending a record with another project's system id, is answered the same 403 whether that project does not exist, is on or is off; its own project's record under an id the other project holds is stored (201), its C2 names its own project's records alone, and the other project's copy still answers its own receipt; and a key the other project's send used, sent with other bytes, is answered as a key nobody used."""
    C.taking(api, fx, backend)
    make, sender = need(backend, "project"), machine(api, backend)
    raw = C.preview(api, fx, fx.comparison("worse")["name"])
    theirs = moved_to(raw, C.OTHER_SYSTEM)
    said = [C.store(sender, theirs)]
    for on in (True, False):
        make(C.OTHER_SYSTEM, C.OTHER_SYSTEM, on)
        said.append(C.store(sender, theirs))
    for reply in said:
        reply.must_be_error(403, "not_allowed")
    assert said[0].json == said[1].json == said[2].json, "a machine is told how another project stands"
    make(C.OTHER_SYSTEM, C.OTHER_SYSTEM, True)
    kept = C.store(api, theirs).must_be(201).json
    assert C.held(sender, [kept["id"]]) == set(), "a machine is told what another project holds"
    assert C.store(sender, raw).must_be(201).json["sha256"] == C.digest(raw)
    assert C.held(sender, [kept["id"]]) == {kept["id"]}
    assert C.store(api, theirs).must_be(200).json == kept
    one, two = (C.preview(api, fx, name) for name in C.others(fx)[:2])
    used, unused = C.store(sender, one, key=C.digest(theirs)), C.store(sender, two, key=secrets.token_hex(32))
    answered = [(r.status, r.json.get("error"), r.json.get("reason")) for r in (used, unused)]
    assert answered[0] == answered[1], f"another project's key is seen: {answered}"


@pytest.mark.needs("C1", "C2")
def test_FT133_replay_after_the_switch_is_off_is_refused(api, fx, backend):
    """A record sent and receipted, its project's switch then turned off: the same bytes and key answer 409 `refused`, `sending_off`, and so does a new record, which is not stored; with the switch on again the first receipt is answered."""
    C.taking(api, fx, backend)
    raw, new = (C.preview(api, fx, name) for name in C.others(fx)[:2])
    first = C.store(api, raw).must_be(201).json
    C.taking(api, fx, backend, send=False)
    C.store(api, raw).must_be_error(409, "refused", "sending_off")
    C.store(api, new).must_be_error(409, "refused", "sending_off")
    assert C.held(api, [C.record_of(new)["id"]]) == set()
    C.taking(api, fx, backend)
    assert C.store(api, raw).must_be(200).json == first


@pytest.mark.needs("C1", "C2")
def test_FT136_deleted_record_same_bytes_gone_other_bytes_stored(api, fx, backend):
    """A record sent, then deleted by an admin: the same bytes answer 409 `refused`, `record_gone`, also once the key's 24 hours are past, and under another key are not stored either, and C2 does not hold the id; the same id with other bytes answers 201 with a `received_at` of its own."""
    C.taking(api, fx, backend)
    raw = C.preview(api, fx, fx.comparison("worse")["name"])
    first = C.store(api, raw).must_be(201).json
    need(backend, "delete_record")(first["id"])
    for wait in (0, A_DAY_S + 60):
        backend.advance(wait)
        C.store(api, raw).must_be_error(409, "refused", "record_gone")
        assert C.store(api, raw, key=secrets.token_hex(32)).status >= 400, "a deleted record sent under another key is taken"
        assert C.held(api, [first["id"]]) == set()
    other = with_other_bytes(raw)
    second = C.store(api, other).must_be(201).json
    assert second["id"] == first["id"] and second["sha256"] == C.digest(other)
    assert parse_utc(second["received_at"]) > parse_utc(first["received_at"])
    assert C.held(api, [first["id"]]) == {first["id"]}


# ---- the web app's calls ---------------------------------------------------------------------------


def test_FT128_listed_calls_are_served_or_not_in_this_version(api, contract_document):
    """Each call of C28 to C41, made with the two client headers and nothing else, answers 404 `not_in_this_version` where `GET /contract` says it is not served, and anything but that where it says it is; and both forms of C41, where served, answer 200 in their own type with neither client header."""
    asked = [c for c in calls.AT_A_CLOUD_ADDRESS if c.id in {f"C{n}" for n in range(28, 42)}]
    assert len({c.id for c in asked}) == 14
    said = {(c["id"], c["method"], c["path"]): c["served"] for c in contract_document["calls"]}
    bare = api.with_(token=None, install=None, client="dashboard")
    for call in asked:
        reply = made_up(bare, call, key=None)
        absent = reply.status == 404 and reply.is_json and reply.error == "not_in_this_version"
        served = said[call.id, call.method, call.path]
        assert absent is (not served), f"{call.id} {call.method} {call.path}: `served` is {served}, and it answers {reply.status}"
        if served and not call.headers:
            reply = made_up(bare, call, client=None, contract=None, key=None)
            assert reply.status == 200, f"GET {call.path} with neither client header answered {reply.status} {reply.raw[:200]!r}"
            assert reply.content_type == call.type, f"{call.id} {call.path} answered {reply.content_type}, not {call.type}"


@pytest.mark.needs("C22.3", "C36")
def test_FT129_replay_of_a_removed_record_is_record_gone(api, fx, backend):
    """C22.3's key replayed after its project's system was deleted (C36) answers 409 `refused`, `record_gone`, and makes nothing."""
    admin, key = C.signed_in(api, backend), secrets.token_hex(16)
    made = C.new_project(admin, C.OTHER_SYSTEM, C.OTHER_SYSTEM, key=key).must_be(201).json
    assert admin.delete(f"/systems/{q(made['system']['id'])}", json_body={"by": admin.member}).status in (200, 202)
    C.new_project(admin, C.OTHER_SYSTEM, C.OTHER_SYSTEM, key=key).must_be_error(409, "refused", "record_gone")
    assert made["id"] not in [p["id"] for p in admin.items("/projects")]


@pytest.mark.needs("C22.3", "C33")
def test_FT130_replayed_token_post_shows_no_token(api, fx, backend):
    """`POST /tokens` answers a machine's token once; the same key and body again answer that record, 201 or 200, with `Idempotent-Replayed: true` and `token: null`, and the token's text is nowhere in it."""
    admin, key = C.signed_in(api, backend), secrets.token_hex(16)
    project = C.new_project(admin, C.OTHER_SYSTEM, C.OTHER_SYSTEM).must_be(201).json
    body = {"project": project["id"], "days": 30, "by": admin.member}
    made = admin.post("/tokens", body, key=key).must_be(201)
    first = made.json
    assert isinstance(first["token"], str) and first["token"]
    again = admin.post("/tokens", body, key=key).must_replay(made)
    assert again.json["id"] == first["id"] and again.json["token"] is None and not holds(again.raw, first["token"])
