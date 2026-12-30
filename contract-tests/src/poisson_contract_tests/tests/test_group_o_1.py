"""Group O, the open part: OT1 to OT46 (contract 1.1)."""

from __future__ import annotations

import json
import re
import time
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from .. import calls
from ..fixture import Fixture, parse_utc
from ..loader import need
from ..wire import (CLIENT_WORDS, ERROR_KEYS, ERROR_WORDS, ID, JOB_STATUSES, MONEY, RECORD_KEYS, SCOPES, UTC,
                    VERDICT_WORDS, WORD, Api, Num, Reply, documents, fields, holds, q, same_document, walk)
from . import at_cloud, product
from .support import (RESULT_FILE, baseline_for, REVISE_BODY, TERMINAL, TOOL_PREFIXES, Session, bare, ident, is_tool, make_plan,
                      names, outside_tools, plan, run_to_end, start, wait)

# GAPS.md, B4: a done job's `result` holds the `kind` of the record it made, and the contract
# does not give the word for a comparison. The tests read the result record's own word.
COMPARISON_KIND = "comparison"

TOOL_IDS = ("poisson-prove.diff/1", "poisson-prove.sweep/1", "poisson-prove.runs/1", "poisson-prove.check/1",
            "poisson-trace.where/1", "poisson-trace.compare/1")
ID_KIND = {"O7": "sys", "O22": "pln", "O26": "job", "O30": "run", "O33": "cmp"}
SINGLE_RECORDS = ("O7", "O8", "O20", "O22", "O23", "O24", "O26", "O30", "O33")
LISTED_RECORDS = ("O6", "O21", "O25", "O29", "O32")


#: The calls `max_bytes` states a body limit for; every other call's is `null`.
LIMITED = ("C1", "C22.15")


def _swept(api: Api, fx: Fixture, backend: Any, document: dict) -> list[tuple[calls.Call, Reply]]:
    """One good request of every cloud call `GET /contract` says is served: C22's, and those 1.3 adds."""
    return product.sweep(api, fx, backend, document) + at_cloud.sweep(api, fx, backend, document)


def _made(api: Api, fx: Fixture, backend: Any, document: dict) -> Session | None:
    """One request of every open call; None on a backend with no checkout, which serves four of them."""
    return None if at_cloud.no_checkout(document) else Session(api, fx, backend).run()


def _sweepable(document: dict) -> list[calls.Call]:
    """The calls `GET /contract` says are served that `_made`, or `bare` where there is no checkout, and `_swept` ask."""
    have = at_cloud.served(document)
    cloud = [c for c in calls.CLOUD + calls.SIGN_IN if c.id in at_cloud.swept(document) and c.state == "address"]
    product_ = [c for c in calls.PRODUCT if c.id not in product.LEFT_OUT]
    return [c for c in [*calls.OPEN, *cloud, *product_] if c.id in have]


def _open_served(document: dict) -> tuple[list[calls.Call], list[calls.Call]]:
    """The open calls this backend serves, and those it does not (1.3: a backend with no checkout)."""
    have = at_cloud.served(document)
    return [c for c in calls.OPEN if c.id in have], [c for c in calls.OPEN if c.id not in have]


def _exact_items(api: Api, path: str) -> list:
    out, cursor = [], None
    while True:
        page = api.get(path, query={"limit": 200, "cursor": cursor}).must_be(200).exact
        out.extend(page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            return out


def _carries(tree: Any, doc: Any) -> bool:
    return any(same_document(d, doc) for d in documents(tree, schema=doc["schema"]))


def _lists(api: Api, fx: Fixture, backend: Any, document: dict) -> dict[str, tuple[Api, str]]:
    """Every open list call, as who asks it and its path, after making three plans and one finished job; and
    every C22 list call that `GET /contract` says is served (C22.1, a signed-in member's, and C22.16's four audits)."""
    for _ in range(2):
        plan(api, fx)
    _, job = run_to_end(api, fx)
    s = q(fx.system)
    paths = {"O6": "/systems", "O13": f"/systems/{s}/setup/changes", "O21": f"/systems/{s}/plans", "O25": "/jobs",
            "O27": f"/jobs/{q(job['name'])}/log", "O29": f"/systems/{s}/runs", "O32": f"/systems/{s}/comparisons",
            "O38": f"/runs/{q(fx.captured_run['name'])}/rows",
            "O44": f"/comparisons/{q(fx.comparison('model_swap')['name'])}/rows",
            **product.lists(fx, document)}
    return {id: (at_cloud.signed_in(api, backend) if id == "C22.1" else api, path) for id, path in paths.items()}


def _product_errors(api: Api, fx: Fixture, backend: Any, document: dict) -> list[Reply]:
    """One wrong request of every served cloud call that takes one: a field no version knows; and a
    project that does not exist. Empty where no cloud call is served."""
    out = [asked.send(api, surprise=True) for asked in product.requests(api, fx, backend, document)]
    out += [reply for _, reply in at_cloud.sweep(api, fx, backend, document, surprise=True)]
    if "C20" in at_cloud.served(document):
        out.append(api.get("/consent"))             # a session's call, made with a token
    if "C22.2" in product.served(document):
        out.append(api.get("/projects/no-such-project"))
    return out


def _errors(api: Api, fx: Fixture, document: dict) -> list[Reply]:
    """One of each kind of wrong request the open part can be sent."""
    here, _ = _open_served(document)
    out = [bare(api, c, fx, token=None) for c in here if c.token]
    out += [bare(api, c, fx, token="not-a-token-of-any-tenant") for c in here if c.token]
    out.append(api.get("/no-such-call"))
    if at_cloud.no_checkout(document):
        return out + [api.get("/whoami", query={"surprise": "1"})]
    out.append(api.get("/systems", query={"surprise": "1"}))
    out.append(api.get("/runs/no-such-run"))
    out.append(api.get("/systems", query={"limit": 201}))
    p = plan(api, fx)
    out.append(start(api, p["name"], client="mcp"))
    return out


def _check_error(reply: Reply) -> None:
    assert reply.status >= 400, reply
    assert reply.is_json, f"{reply} is not JSON"
    body = reply.json
    assert reply.first_key == "schema" and body["schema"] == "poisson.api.error/1", body
    for key in ERROR_KEYS:  # the five keys; only `schema`'s place is fixed (GAPS.md, C42)
        assert key in body, f"{reply}: the error document lacks `{key}`: {list(body)}"
    assert body["error"] in ERROR_WORDS, body["error"]
    assert reply.status == ERROR_WORDS[body["error"]], (reply.status, body["error"])
    assert body["reason"] is None or isinstance(body["reason"], str)
    assert isinstance(body["sentence"], str) and body["sentence"]
    assert body["next"] is None or isinstance(body["next"], str)


def _check_record(record: dict, by_a_session: bool = False) -> None:
    """The six keys. A record a signed-in member's session made was sent by no install, and says `null` (1.3)."""
    for key in RECORD_KEYS:
        assert key in record, f"a record lacks `{key}`: {sorted(record)}"
    assert ID.match(record["id"]), record["id"]
    assert isinstance(record["tenant"], str) and record["tenant"]
    if not (by_a_session and record["install"] is None):
        assert ID.match(record["install"]) and record["install"].startswith("ins_"), record["install"]
    assert isinstance(record["by"], dict) and set(record["by"]) == {"id", "name"}, record["by"]
    assert UTC.match(record["created_at"]), record["created_at"]


def _plans_runs(api: Api, fx: Fixture, plan_name: str) -> list[dict]:
    return [r for r in api.items(f"/systems/{q(fx.system)}/runs") if (r.get("started") or {}).get("plan") == plan_name]


def test_OT1_health_contract_and_format_need_no_token(api, fx, contract_document):
    """With no token, O1, O2 and both forms of O46 answer 200, and every other open call the backend serves answers 401 `no_token`; one it does not serve answers 404 `not_in_this_version` first (restated at 1.3)."""
    here, elsewhere = _open_served(contract_document)
    assert {"O1", "O2", "O46"} <= {c.id for c in here}
    for call in here:
        reply = bare(api, call, fx, token=None)
        if call.token:
            reply.must_be_error(401, "no_token")
        else:
            reply.must_be(200)
    for call in elsewhere:
        bare(api, call, fx, token=None).must_be_error(404, "not_in_this_version")


def test_OT2_bad_token_refused(api, fx, contract_document):
    """With a token that maps to no tenant, every call served that takes a token answers 401 `bad_token`: the open calls that need one, and C1, C2 and C27 at a cloud address. Restated at 1.3: not asked of a call that takes none, nor of one a signed-in member's session alone makes, where FT124 holds the 403."""
    here, _ = _open_served(contract_document)
    for call in here + at_cloud.token_calls(contract_document):
        if call.token:
            bare(api, call, fx, token="not-a-token-of-any-tenant").must_be_error(401, "bad_token")


def test_OT3_contract_document_lists_every_call(api):
    """`GET /contract` is `poisson.api.contract/1` with `contract` `1.<n>` (n at least 1: no test holds a backend to one minor), `backend`, an entry with `served` and `max_bytes` for every call id of the contract (O1 to O67, C1 to C20 and C24, C21, C22, and C25 to C41; `max_bytes` a whole number above zero for C1 and C22.15 where served, `null` for every other call), `features`, `tools` holding the six tool schema ids, `tools_waiting` a list of ids also in `tools`, and `limits` of exactly `tenants`, `tokens` and `checkout` (true or false: whether the backend runs where the repository and the tools are). Amended at 1.2; restated at 1.3."""
    reply = api.get("/contract", token=None).must_be(200)
    body = reply.json
    assert reply.first_key == "schema" and body["schema"] == "poisson.api.contract/1"
    version = re.fullmatch(r"1\.(0|[1-9][0-9]*)", str(body["contract"]))
    assert version and int(version.group(1)) >= 1, f"`contract` is {body['contract']!r}: a backend says `1.<n>`, 1.1 or a later minor"
    assert isinstance(body["backend"]["name"], str) and isinstance(body["backend"]["version"], str)
    listed: dict[str, list[dict]] = {}
    for entry in body["calls"]:
        for key in ("id", "method", "path", "kind", "served", "max_bytes"):
            assert key in entry, f"a call's entry lacks `{key}`: {entry}"
        assert entry["kind"] in ("open", "cloud"), entry
        assert isinstance(entry["served"], bool), entry
        size = entry["max_bytes"]
        stated = isinstance(size, int) and not isinstance(size, bool) and size > 0
        if entry["id"] not in LIMITED:
            assert size is None, f"{entry['id']} has no body limit of its own, and `max_bytes` is {size!r}"
        elif entry["served"]:
            assert stated, f"{entry['id']} is served and states no body limit: `max_bytes` is {size!r}"
        else:
            assert size is None or stated, entry
        listed.setdefault(entry["id"], []).append(entry)
    missing = [i for i in calls.IDS if i not in listed]
    assert not missing, f"GET /contract lists no entry for {missing}"
    for id, entries in listed.items():
        if id in calls.IDS:
            want = "open" if id.startswith("O") else "cloud"
            assert all(e["kind"] == want for e in entries), (id, entries)
    assert isinstance(body["features"], list) and all(isinstance(w, str) and WORD.match(w) for w in body["features"])
    assert isinstance(body["tools"], list)
    for tool in TOOL_IDS:
        assert tool in body["tools"], f"`tools` lacks {tool}"
    waiting = body.get("tools_waiting")
    assert isinstance(waiting, list), f"`GET /contract` carries no `tools_waiting` list: {waiting!r}"
    assert all(isinstance(i, str) and i in body["tools"] for i in waiting), f"`tools_waiting` names an id `tools` does not: {waiting}"
    for id in calls.IDS_1_2:
        assert id in listed, f"GET /contract does not list {id}, which 1.2 adds"
    for id in calls.IDS_1_3:
        assert id in listed, f"GET /contract does not list {id}, which 1.3 adds"
        paths = {(e["method"], e["path"]) for e in listed[id]}
        for call in calls.by_id(id):  # an id's calls are served one by one, so each has its own entry
            assert (call.method, call.path) in paths, f"GET /contract does not list {id}'s {call.method} {call.path}"
    assert set(body["limits"]) == {"tenants", "tokens", "checkout"}, body["limits"]
    assert isinstance(body["limits"]["checkout"], bool), body["limits"]
    for value in (body["limits"]["tenants"], body["limits"]["tokens"]):
        assert value is None or (isinstance(value, int) and not isinstance(value, bool) and value >= 1), body["limits"]


@pytest.mark.scene("setup_pending")
def test_OT4_every_body_has_schema_first(api, fx, backend, contract_document):
    """Across one request of every open call, one of every cloud call `GET /contract` says is served, and one of each kind of error, every JSON body has `schema` as its first key; O46 answers `text/markdown` and `text/html`, a served C22 call its named type, and their errors are the JSON error document."""
    session = _made(api, fx, backend, contract_document)
    for call, reply in (session.made if session else []) + _swept(api, fx, backend, contract_document):
        if call.type != "application/json" and (call.state == "open" or reply.status < 400):
            reply.must_be(200)
            assert reply.content_type == call.type, f"{call.id} answered {reply.content_type}, not {call.type}"
        else:
            assert reply.is_json, f"{call.id} {reply} is not JSON"
            assert reply.first_key == "schema", f"{call.id} {reply}: first key is {reply.first_key!r}"
    for reply in _errors(api, fx, contract_document) + _product_errors(api, fx, backend, contract_document):
        assert reply.is_json and reply.first_key == "schema", reply
    for path in ("/results/format", "/results/format.html"):
        api.get(path, query={"surprise": "1"}, token=None).must_be_error(400, "unknown_field")


def outside_the_table(s: str) -> tuple[tuple[str, str], ...]:
    """What OT5 asks for, by method and path, `s` the system's name as a path holds it. None may be a call the
    contract lists, whether or not a backend serves it: a cloud backend answers a token on a listed session's call
    403 `not_allowed`, not 404."""
    return (("GET", "/no-such-call"), ("DELETE", "/no-such-call"), ("GET", "/index"), ("POST", "/sync"), ("GET", "/events"),
            ("GET", f"/systems/{s}/no-such-part"), ("POST", f"/systems/{s}/no-such-part"), ("DELETE", f"/systems/{s}/no-such-part"),
            ("GET", "/task-runs"), ("POST", "/task-runs/format"), ("GET", f"/systems/{s}/task-runs"),
            ("PUT", f"/systems/{s}/task-sets/no-such-set"))


def test_OT5_unknown_path_is_not_in_this_version(api, fx):
    """A path outside the contract's call table, by any method, answers 404 `not_in_this_version`."""
    for method, path in outside_the_table(q(fx.system)):
        kw = {"json_body": {}} if method == "POST" else {}
        api.call(method, path, **kw).must_be_error(404, "not_in_this_version")


def test_OT6_unknown_field_refused(api, fx, backend, contract_document):
    """A body field or a query field the version does not know answers 400 `unknown_field`, on the open calls and on every cloud call `GET /contract` says is served, and no plan, job, setup text, project, switch, cap, price, clone or setting has changed after."""
    s = q(fx.system)
    if "C1" in at_cloud.served(contract_document):
        at_cloud.taking(api, fx, backend)  # what the sweep sets up first, so that nothing it is refused is hidden by it
    state = product.project_state(api, fx, backend, contract_document)
    for asked in product.requests(api, fx, backend, contract_document):
        asked.send(api, surprise=True).must_be_error(400, "unknown_field")
    for _, reply in at_cloud.sweep(api, fx, backend, contract_document, surprise=True):
        reply.must_be_error(400, "unknown_field")
    assert product.project_state(api, fx, backend, contract_document) == state
    if at_cloud.no_checkout(contract_document):
        api.get("/whoami", query={"surprise": "1"}).must_be_error(400, "unknown_field")
        return
    plans, jobs = names(api, f"/systems/{s}/plans"), names(api, "/jobs")
    setup = api.get(f"/systems/{s}/setup").must_be(200).json
    make_plan(api, fx, surprise=1).must_be_error(400, "unknown_field")
    api.post("/setup/check", {"system": fx.system, "text": fx.setup_text, "surprise": True}).must_be_error(400, "unknown_field")
    api.put(f"/systems/{s}/setup", {"text": fx.setup_text + "\n# changed\n", "surprise": 1}).must_be_error(400, "unknown_field")
    api.get("/systems", query={"surprise": "1"}).must_be_error(400, "unknown_field")
    api.get(f"/systems/{s}/comparisons", query={"surprise": "1"}).must_be_error(400, "unknown_field")
    assert names(api, f"/systems/{s}/plans") == plans
    assert names(api, "/jobs") == jobs
    after = api.get(f"/systems/{s}/setup").must_be(200).json
    assert (after["text"], after["sha256"], after["accepted_at"]) == (setup["text"], setup["sha256"], setup["accepted_at"])


@pytest.mark.scene("setup_pending")
def test_OT7_error_document_shape(api, fx, backend, contract_document):
    """Every error answer (no token, a bad token, an unknown path, an unknown field, a missing record, a limit over 200, a refused client, a call with no client word, no contract version or neither (`GET /systems`, and `GET /health` and `GET /contract`, which need no token: each 400 `bad_request`; not O46, which answers without them, OT95), any error among one request of every open call, and one wrong request of every cloud call `GET /contract` says is served) is `poisson.api.error/1` with `schema` first and `error`, `reason`, `sentence` and `next`, an `error` word of the closed list, `too_many_tries` among them since 1.3, and that word's status."""
    replies = _errors(api, fx, contract_document)
    bare_ = at_cloud.no_checkout(contract_document)
    # Since 1.2 both forms of O46 answer with neither header (OT95), so they are not asked here.
    for path, token in (("/whoami" if bare_ else "/systems", api.token), ("/health", None), ("/contract", None)):
        for missing in ({"client": None}, {"contract": None}, {"client": None, "contract": None}):
            reply = api.get(path, token=token, **missing)
            assert reply.is_json and reply.is_error(400, "bad_request"), \
                f"GET {path} with no {' and no '.join(missing)} header answered {reply.status}: {reply.raw[:200]!r}"
            replies.append(reply.must_be_error(400, "bad_request"))
        api.get(path, token=token).must_be(200)
    session = _made(api, fx, backend, contract_document)
    replies += [r for _, r in (session.made if session else []) if r.status >= 400]
    replies += _product_errors(api, fx, backend, contract_document)
    for reply in replies:
        _check_error(reply)
    found = {r.error for r in replies}
    for word in ("no_token", "bad_token", "not_in_this_version", "unknown_field", "bad_request", "not_allowed", *(() if bare_ else ("not_found",))):
        assert word in found, f"no answer carried `{word}`"


@pytest.mark.scene("setup_pending")
def test_OT8_response_names_contract_version(api, fx, backend, contract_document):
    """Every response, success or error, carries `X-Poisson-Contract` with the version `GET /contract` gives. Among them is at least one answer for each open call of 1.1 and each cloud call the sweep has a request for that `GET /contract` says is served (C2 where C1 is served too, C26 and C27 where C25 is); on a backend with a checkout there are more than 100."""
    session = _made(api, fx, backend, contract_document)
    made = session.made if session else [(c, bare(api, c, fx, **({} if c.token else {"token": None})))
                                         for c in _open_served(contract_document)[0]]
    answered = {call.key for call, _ in made + _swept(api, fx, backend, contract_document)}
    _errors(api, fx, contract_document)
    missing = [" ".join(call.key) for call in _sweepable(contract_document) if call.key not in answered]
    assert not missing, f"`GET /contract` says these are served, and the sweep has no answer of them: {missing}"
    assert not session or len(api.seen) > 100
    for reply in api.seen:
        assert reply.header("X-Poisson-Contract") == contract_document["contract"], \
            f"{reply}: X-Poisson-Contract is {reply.header('X-Poisson-Contract')!r}"


@pytest.mark.scene("setup_pending")
def test_OT9_every_record_carries_the_six_keys(api, fx, backend, contract_document):
    """Every system, plan, job, run and comparison, answered alone or in a list, carries `id`, `name`, `tenant`, `install`, `by` (`{id, name}`) and `created_at`, and alone has `schema` first; so does every project and reported check of the C22 calls `GET /contract` says are served. `install` is an id or, on a record a signed-in member's session made, `null` (restated at 1.3). Since 1.2.3, the `Session`'s `slow` comparison is planned after a baseline of its scenario has run (`Session`, `baseline_for`), so it covers only scenarios its baseline ran."""
    session = _made(api, fx, backend, contract_document)
    for id in SINGLE_RECORDS if session else ():
        for reply in session.replies(id):
            assert reply.status in (200, 201, 202), f"{id} {reply}: {reply.raw[:300]!r}"
            assert reply.first_key == "schema", f"{id}: first key is {reply.first_key!r}"
            _check_record(reply.json)
    for call, reply in product.sweep(api, fx, backend, contract_document):
        if call.id in ("C22.2", "C22.3", "C22.15"):
            assert reply.status in (200, 201), f"{call.id} {reply}: {reply.raw[:300]!r}"
            assert reply.first_key == "schema", f"{call.id}: first key is {reply.first_key!r}"
            _check_record(reply.json, by_a_session=call.id == "C22.3")
        if call.id == "C22.1":
            items = reply.must_be(200).json["items"]
            assert items or session is None, "C22.1 listed nothing"
            for item in items:
                _check_record(item, by_a_session=True)
    for id in LISTED_RECORDS if session else ():
        for reply in session.replies(id):
            items = reply.must_be(200).json["items"]
            assert items, f"{id} listed nothing"
            for item in items:
                _check_record(item)


@pytest.mark.scene("setup_pending")
def test_OT10_tenant_is_the_tokens(api, fx, backend):
    """A body or a query that names a tenant answers 400 `unknown_field` and makes nothing; every `tenant` in every answer of one request of every open call is the tenant O3 gives; and where the loader gives a second tenant's token, the first tenant's records are `not_found` to it by id and no answer to it carries the first tenant or one of its records."""
    s = q(fx.system)
    plans = names(api, f"/systems/{s}/plans")
    make_plan(api, fx, tenant="someone-else").must_be_error(400, "unknown_field")
    api.post("/setup/check", {"system": fx.system, "text": fx.setup_text, "tenant": "someone-else"}).must_be_error(400, "unknown_field")
    api.get("/systems", query={"tenant": "someone-else"}).must_be_error(400, "unknown_field")
    api.get(f"/systems/{s}/runs", query={"tenant": "someone-else"}).must_be_error(400, "unknown_field")
    assert names(api, f"/systems/{s}/plans") == plans
    mine = api.get("/whoami").must_be(200).json["tenant"]
    seen = 0
    session = Session(api, fx, backend).run()
    for call, reply in session.made:
        if reply.is_json:
            for _, value in outside_tools(reply.json):
                if isinstance(value, dict) and "tenant" in value:
                    seen += 1
                    assert value["tenant"] == mine, f"{call.id} answered tenant {value['tenant']!r}, not {mine!r}"
    assert seen
    token = getattr(backend, "tokens", {}).get("other_tenant")
    if token:  # where the backend has a second tenant (LOADER.md, `tokens`): nothing of the first is answered to it
        other = api.with_(token=token)
        theirs = other.get("/whoami").must_be(200).json["tenant"]
        assert theirs != mine, "the loader's `other_tenant` token is this tenant's"
        ids = {r.json["id"] for id in ("O7", "O22", "O26", "O30", "O33") for r in session.replies(id) if r.status == 200}
        assert ids
        for path, key in (("/systems/{}", "O7"), ("/plans/{}", "O22"), ("/jobs/{}", "O26"), ("/runs/{}", "O30"), ("/comparisons/{}", "O33")):
            for reply in session.replies(key):
                if reply.status == 200:
                    other.get(path.format(q(reply.json["id"]))).must_be_error(404, "not_found")
        for call in calls.OPEN:
            if call.method != "GET" or "{" in call.path.replace("{system}", ""):
                continue
            reply = other.get(call.fill({"system": q(fx.system)}))
            if reply.status == 200 and reply.is_json:
                for _, value in outside_tools(reply.json):
                    if isinstance(value, dict):
                        assert value.get("tenant", theirs) == theirs, f"{call.id} answered tenant {value['tenant']!r} to another tenant's token"
                        assert value.get("id") not in ids, f"{call.id} answered the record {value['id']} to another tenant's token"


def test_OT11_whoami_names_tenant_and_scopes(api, contract_document):
    """O3 gives `tenant`, `signed_in`, `by` as `{id, name}`, a list of the token's scopes (every scope, for a token that holds them all; `read` and `send` for a member's token at a cloud address that holds no checkout) and a list of the feature words `GET /contract` gives. Restated at 1.3: this is a person's token; a machine's is FT123's and a session's FT132's."""
    reply = api.get("/whoami").must_be(200)
    body = reply.json
    assert reply.first_key == "schema"
    assert isinstance(body["tenant"], str) and body["tenant"]
    assert isinstance(body["signed_in"], bool)
    assert isinstance(body["by"], dict) and set(body["by"]) == {"id", "name"}
    lists = [v for v in body.values() if isinstance(v, list)]
    scopes = ["read", "send"] if at_cloud.no_checkout(contract_document) else SCOPES
    assert any(sorted(v) == sorted(scopes) for v in lists), f"no list of O3 is the scopes {scopes}: {body}"
    features = sorted(contract_document["features"])
    assert any(sorted(v) == features for v in lists), \
        f"no list of O3 is the feature words {features}: {body}"


@pytest.mark.scene("setup_pending")
def test_OT12_ids_match_the_pattern(api, fx, backend, contract_document):
    """Across one request of every open call and of every C22 call `GET /contract` says is served, every record's `id` and `install`, and every row's `id`, is `<kind>_` and 26 characters of lowercase Crockford base 32 or, since 1.3, 32 lowercase hexadecimal digits, and a system, plan, job, run and comparison carry the kinds `sys`, `pln`, `job`, `run`, `cmp`, and a project `prj`. Since 1.2.3, the `Session`'s `slow` comparison is planned after a baseline of its scenario has run (`Session`, `baseline_for`), so it covers only scenarios its baseline ran."""
    session = _made(api, fx, backend, contract_document)
    swept = _swept(api, fx, backend, contract_document)
    for call, reply in swept:
        if call.id in ("C22.2", "C22.3"):
            assert reply.json["id"].startswith("prj_"), f"{call.id}: {reply.json.get('id')}"
    seen = 0
    for call, reply in (session.made if session else []) + swept:
        if call.id == "O2" or not reply.is_json:
            continue
        for _, value in outside_tools(reply.json):
            if isinstance(value, dict) and "id" in value and "tenant" in value:
                seen += 1
                assert isinstance(value["id"], str) and ID.match(value["id"]), f"{call.id}: id {value['id']!r}"
                if value["install"] is not None or call.id not in ("C22.1", "C22.2", "C22.3"):
                    assert ID.match(value["install"]) and value["install"].startswith("ins_"), f"{call.id}: {value['install']!r}"
    assert seen
    if session is None:
        return
    for id, kind in ID_KIND.items():
        for reply in session.replies(id):
            assert reply.must_be(200).json["id"].startswith(kind + "_"), f"{id}: {reply.json['id']}"
    rows = session.replies("O38")[0].must_be(200).json["items"]
    assert rows
    for row in rows:
        assert ID.match(row["id"]) and row["id"].startswith("row_"), row["id"]


def test_OT13_ids_survive_a_restart(api, fx, backend):
    """A run's id and a comparison's id are the same before and after `restart()` over the same files."""
    run, cmp_ = q(fx.captured_run["name"]), q(fx.comparison("model_swap")["name"])
    before = (api.get(f"/runs/{run}").must_be(200).json["id"], api.get(f"/comparisons/{cmp_}").must_be(200).json["id"])
    backend.restart()
    after = (api.get(f"/runs/{run}").must_be(200).json["id"], api.get(f"/comparisons/{cmp_}").must_be(200).json["id"])
    assert after == before


def test_OT14_name_and_id_fetch_the_same_record(api, fx, contract_document):
    """A system, a run, a comparison, a plan and a finished job, and a project where `GET /contract` says C22.2 is served, each answer the same body fetched by name and fetched by id."""
    p, job = run_to_end(api, fx)
    project = [("/projects/{}", fx.project)] if "C22.2" in product.served(contract_document) else []
    for path, name in [("/systems/{}", fx.system), ("/runs/{}", fx.captured_run["name"]),
                       ("/comparisons/{}", fx.comparison("model_swap")["name"]), ("/plans/{}", p["name"]),
                       ("/jobs/{}", job["name"])] + project:
        by_name = api.get(path.format(q(name))).must_be(200).json
        by_id = api.get(path.format(q(by_name["id"]))).must_be(200).json
        assert by_name["name"] == name
        assert by_id == by_name, path


def test_OT15_every_list_pages_to_the_end(api, fx, backend, contract_document):
    """For every open list call, and every C22 list call `GET /contract` says is served, a page holds no more than `limit` and says the limit (50 when none is asked), following `next_cursor` at limits 1, 2 and 200 reaches the same records once each, and the last page's `next_cursor` is `null`; and a plan made in the middle of a walk is never shown twice, nor is any plan that was there left out."""
    for id, (who, path) in _lists(api, fx, backend, contract_document).items():
        first = who.get(path).must_be(200).json
        assert first["schema"] == "poisson.api.list/1" and first["limit"] == 50, f"{id}: {first.get('limit')}"
        whole = [ident(i) for page in who.pages(path, limit=200) for i in page["items"]]
        assert len(set(whole)) == len(whole), f"{id} showed a record twice"
        for limit in (1, 2):
            pages = who.pages(path, limit=limit)
            for page in pages:
                assert page["limit"] == limit and len(page["items"]) <= limit, f"{id}: a page of {len(page['items'])} at limit {limit}"
            assert pages[-1]["next_cursor"] is None
            walked = [ident(i) for page in pages for i in page["items"]]
            assert len(set(walked)) == len(walked), f"{id} showed a record twice at limit {limit}"
            assert walked == whole, f"{id} at limit {limit} did not reach the same records in the same order"
    path = f"/systems/{q(fx.system)}/plans"  # a record made while a client pages
    there = [i["id"] for i in api.items(path, limit=200)]
    assert len(there) >= 3
    page = api.get(path, query={"limit": 1}).must_be(200).json
    walked, cursor = [i["id"] for i in page["items"]], page["next_cursor"]
    made = plan(api, fx)
    while cursor is not None:
        page = api.get(path, query={"limit": 1, "cursor": cursor}).must_be(200).json
        walked += [i["id"] for i in page["items"]]
        cursor = page["next_cursor"]
        assert len(walked) <= len(there) + 2, "the walk does not end"
    assert len(set(walked)) == len(walked), f"a plan was shown twice in a walk another plan ({made['name']}) was made during"
    assert set(there) <= set(walked), "a plan that was there before the walk was left out of it"


def test_OT16_list_order_is_newest_first_and_stable(api, fx, backend, contract_document):
    """Every open list of records is ordered newest first by `created_at`, records of one instant in one direction of `id`, and is the same on walks at limits 1, 3 and 200. Restated at 1.3: not asked of the projects' list, which is in slug order (FT47a)."""
    paths = {id: path for id, (_, path) in _lists(api, fx, backend, contract_document).items()}
    for id in LISTED_RECORDS:
        whole = api.items(paths[id], limit=200)
        assert whole, id
        times = [i["created_at"] for i in whole]
        assert times == sorted(times, reverse=True), f"{id} is not newest first"
        ties = [[i["id"] for i in whole if i["created_at"] == t] for t in sorted(set(times))]
        ties = [t for t in ties if len(t) > 1]
        assert all(t == sorted(t) for t in ties) or all(t == sorted(t, reverse=True) for t in ties), f"{id}: ids of one instant are in no order"
        for limit in (1, 3, 200):
            assert [i["id"] for i in api.items(paths[id], limit=limit)] == [i["id"] for i in whole], f"{id} changed order at limit {limit}"


def test_OT17_limit_over_200_refused(api, fx, backend, contract_document):
    """Every open list call, and every C22 list call `GET /contract` says is served, answers 400 `bad_request` for `limit=201`, and 200 for `limit=200`."""
    for id, (who, path) in _lists(api, fx, backend, contract_document).items():
        who.get(path, query={"limit": 201}).must_be_error(400, "bad_request")
        who.get(path, query={"limit": 200}).must_be(200)


def test_OT18_bad_cursor_refused(api, fx, backend, contract_document):
    """Every open list call, and every C22 list call `GET /contract` says is served, answers 400 `bad_request` for a cursor the backend did not give."""
    for id, (who, path) in _lists(api, fx, backend, contract_document).items():
        who.get(path, query={"cursor": "not-a-cursor-this-backend-gave"}).must_be_error(400, "bad_request")


def test_OT19_plan_makes_no_job(api, fx):
    """After O20 answers a plan and O23 answers a revised plan, the jobs list holds the same jobs as before."""
    before = names(api, "/jobs")
    p = plan(api, fx)
    revised = api.post(f"/plans/{q(p['name'])}/revise", REVISE_BODY).must_be(201).json
    assert revised["name"] != p["name"]
    assert api.get(f"/plans/{q(p['name'])}").must_be(200).json["replaced_by"] == revised["name"]
    assert names(api, "/jobs") == before
    assert api.get(f"/jobs/{q(p['name'])}").status == 404 and api.get(f"/jobs/{q(revised['name'])}").status == 404


def test_OT20_plan_names_how_to_approve(api, fx):
    """A plan carries `approve_with.command` equal to `poisson approve <its name>`, `approve_with.url`, `expires_at` exactly 24 hours after `created_at`, `estimate_usd` and `cap_usd` as money strings (the estimate equal to the `cost.total_usd` of the fixture's `sweep` document, the cap as sent), and that `sweep` document unchanged. Amended at 1.2: the catalogue's sentence now says the estimate is the sweep's `cost.total_usd`; the check is the one held since 1.1.2."""
    reply = make_plan(api, fx).must_be(201)
    body = reply.json
    assert body["approve_with"]["command"] == f"poisson approve {body['name']}"
    assert isinstance(body["approve_with"]["url"], str) and re.match(r"^https?://", body["approve_with"]["url"])
    assert parse_utc(body["expires_at"]) - parse_utc(body["created_at"]) == timedelta(hours=24)
    assert abs(parse_utc(body["created_at"]) - fx.now) < timedelta(minutes=10)
    assert isinstance(body["estimate_usd"], str) and MONEY.match(body["estimate_usd"])
    total = fx.plain(fx.manifest["prove"]["documents"]["sweep"])["cost"]["total_usd"]
    assert Decimal(body["estimate_usd"]) == Decimal(str(total)), \
        f"`estimate_usd` is {body['estimate_usd']}, and the sweep document's `cost.total_usd` is {total}"
    assert isinstance(body["cap_usd"], str) and Decimal(body["cap_usd"]) == Decimal(fx.plans["compare"]["cap_usd"])
    assert _carries(reply.exact, fx.sweep), "the plan does not hold Prove's sweep document unchanged"


def test_OT21_mcp_client_cannot_start(api, fx):
    """O24 from `X-Poisson-Client: mcp` with a valid token and a body that is not JSON answers 403 `not_allowed`, and no job exists after."""
    p = plan(api, fx)
    before = names(api, "/jobs")
    api.post(f"/plans/{q(p['name'])}/start", body=b"{this is not json", client="mcp").must_be_error(403, "not_allowed")
    start(api, p["name"], client="mcp").must_be_error(403, "not_allowed")
    assert names(api, "/jobs") == before
    assert api.get(f"/jobs/{q(p['name'])}").status == 404


@pytest.mark.scene("setup_pending")
def test_OT22_mcp_client_cannot_write_or_stop(api, fx, backend):
    """O12, O14, O15, O17, O28 and O42 each answer 403 `not_allowed` for the `mcp` client, and O8 is not among the calls refused (O8 for the system's own folder answers the same system, 200); after them the setup text as it stood once O13 had been read, the pending changes, the send setting, the running job and the jobs list are as before. Amended at 1.2. Since 1.2.3, its comparison is planned after a baseline of the `slow` plan's scenario has run (`baseline_for`), so it covers only scenarios its baseline ran."""
    s = q(fx.system)
    baseline_for(api, fx, "slow")
    job = start(api, plan(api, fx, "slow")["name"]).must_be(202).json["name"]
    # O13 first: the first read of the pending changes may apply a citation-only change, which writes the
    # setup file, as the local server does. The setup "as before" is the setup after that read.
    pending = api.items(f"/systems/{s}/setup/changes")
    assert pending, "the scene has a pending change"
    setup = api.get(f"/systems/{s}/setup").must_be(200).json
    send = api.get(f"/systems/{s}/send").must_be(200).json
    jobs = names(api, "/jobs")
    change = q(pending[0]["name"])
    mcp = api.with_(client="mcp")
    mcp.put(f"/systems/{s}/setup", {"text": setup["text"] + "\n# changed\n"}).must_be_error(403, "not_allowed")
    mcp.post(f"/systems/{s}/setup/changes/{change}/accept").must_be_error(403, "not_allowed")
    mcp.post(f"/systems/{s}/setup/changes/{change}/skip").must_be_error(403, "not_allowed")
    mcp.put(f"/systems/{s}/send", {"send": not send["send"], "tool_names": "keyed", "key_env": "X", "by": "Sam Tester"}).must_be_error(403, "not_allowed")
    mcp.post(f"/jobs/{q(job)}/stop").must_be_error(403, "not_allowed")
    mcp.post("/imports", {"path": str(Path(need(backend, "root")) / RESULT_FILE)}).must_be_error(403, "not_allowed")
    again = mcp.post("/systems", {"dir": str(Path(need(backend, "root")) / "repo")})
    assert again.status == 200 and again.json["name"] == fx.system, \
        f"O8 from `mcp` for the system's own folder answered {again.status}: O8 needs `plan` and is open to `mcp`: {again.raw[:200]!r}"
    after = api.get(f"/systems/{s}/setup").must_be(200).json
    assert (after["text"], after["sha256"], after["accepted_at"]) == (setup["text"], setup["sha256"], setup["accepted_at"])
    assert api.items(f"/systems/{s}/setup/changes") == pending
    assert api.get(f"/systems/{s}/send").must_be(200).json == send
    assert names(api, "/jobs") == jobs
    now = api.get(f"/jobs/{q(job)}").must_be(200).json
    assert now["stop_reason"] is None and now["status"] != "stopped"


def test_OT23_token_without_approve_cannot_start(api, fx, backend):
    """With a token that lacks `approve`, O24 and O28 answer 403 `not_allowed` under every client word; no job is started and the running job is not stopped. Since 1.2.3, its comparison is planned after a baseline of the `slow` plan's scenario has run (`baseline_for`), so it covers only scenarios its baseline ran."""
    tokens = need(backend, "tokens")
    assert "without_approve" in tokens, "the limits allow a second token, and the loader gives none `without_approve`"
    weak = api.with_(token=tokens["without_approve"])
    p = plan(api, fx)
    baseline_for(api, fx, "slow")
    job = start(api, plan(api, fx, "slow")["name"]).must_be(202).json["name"]
    jobs = names(api, "/jobs")
    for word in CLIENT_WORDS:
        start(weak, p["name"], client=word).must_be_error(403, "not_allowed")
        weak.post(f"/jobs/{q(job)}/stop", client=word).must_be_error(403, "not_allowed")
    assert names(api, "/jobs") == jobs
    now = api.get(f"/jobs/{q(job)}").must_be(200).json
    assert now["stop_reason"] is None and now["status"] != "stopped"


def test_OT24_expired_plan_refused(api, fx, backend):
    """A plan started one second past its `expires_at` (the clock moved on 24 hours and a second) answers 409 `refused`, reason `expired`, and no job exists."""
    p = plan(api, fx)
    before = names(api, "/jobs")
    backend.advance(24 * 3600 + 1)
    start(api, p["name"]).must_be_error(409, "refused", "expired")
    assert names(api, "/jobs") == before


def test_OT25_estimate_over_cap_refused(api, fx):
    """A plan whose `estimate_usd` is more than its `cap_usd` answers 409 `refused`, reason `over_cap`, at O24, and no job exists."""
    p = plan(api, fx, "over_cap")
    assert p["estimate_usd"] is not None, "the plan has no estimate: the fixture's sweep document gives one, in `cost.total_usd`"
    assert Decimal(p["estimate_usd"]) > Decimal(p["cap_usd"])
    before = names(api, "/jobs")
    start(api, p["name"]).must_be_error(409, "refused", "over_cap")
    assert names(api, "/jobs") == before


@pytest.mark.scene("no_key")
def test_OT26_not_ready_plan_refused(api, fx):
    """With the model key's variable unset, and its value in the folder's `.env` only inside a commented-out line, a plan started answers 409 `refused`, reason `not_ready`; the answer names the variable, neither the plan nor the answer holds the key's value, and no job exists."""
    assert fx.markers["key"] in fx.text("repo/.env"), "the scene plants the key's value where the backend reads"
    made = make_plan(api, fx).must_be(201)
    before = names(api, "/jobs")
    refused = start(api, made.json["name"]).must_be_error(409, "refused", "not_ready")
    assert holds(refused.raw, fx.environ_names["key"]), "the answer does not name the variable"
    for reply in (made, refused):
        assert not holds(reply.raw, fx.markers["key"])
    assert names(api, "/jobs") == before


def test_OT27_start_answers_at_once_with_a_job(api, fx):
    """O24 on a run that takes seconds answers 202 with a job in under one second, and the job is `queued` or `running`, not ended. Since 1.2.3, its comparison is planned after a baseline of the `slow` plan's scenario has run (`baseline_for`), so it covers only scenarios its baseline ran."""
    baseline_for(api, fx, "slow")
    p = plan(api, fx, "slow")
    began = time.monotonic()
    reply = start(api, p["name"])
    took = time.monotonic() - began
    job = reply.must_be(202).json
    assert took < 1.0, f"O24 took {took:.2f} seconds"
    assert reply.first_key == "schema" and all(key in job for key in RECORD_KEYS), list(job)
    assert job["status"] in ("queued", "running"), job["status"]
    assert job["ended_at"] is None and job["result"] is None


def test_OT28_start_twice_is_one_job(api, fx):
    """O24 sent twice with one `Idempotency-Key` answers the same job, and the jobs list has grown by one."""
    p = plan(api, fx)
    before = names(api, "/jobs")
    first = start(api, p["name"], key="contract-tests-ot28").must_be(202).json
    second = start(api, p["name"], key="contract-tests-ot28").json
    assert (second["id"], second["name"]) == (first["id"], first["name"])
    assert len(names(api, "/jobs")) == len(before) + 1


def test_OT29_job_status_is_one_of_five(api, fx):
    """Every `status` a job shows from O24's answer to its end is one of `queued`, `running`, `done`, `stopped`, `failed`, and the last is `done`, `stopped` or `failed`."""
    job = start(api, plan(api, fx)["name"]).must_be(202).json
    seen = [job["status"]]
    last = wait(api, job["name"], seen=seen)
    assert all(s in JOB_STATUSES for s in seen), seen
    assert last["status"] in TERMINAL and seen[-1] in TERMINAL


def test_OT30_done_job_names_its_record(api, fx):
    """A `done` compare job's `result` holds `kind`, `id`, `name`, `verdict` and `sentence`, and its id, name, verdict and sentence equal those of O33 for that comparison."""
    _, job = run_to_end(api, fx)
    assert job["status"] == "done", job
    result = job["result"]
    for key in ("kind", "id", "name", "verdict", "sentence"):
        assert key in result, f"`result` lacks `{key}`"
    assert result["kind"] == COMPARISON_KIND
    comparison = api.get(f"/comparisons/{q(result['name'])}").must_be(200).json
    assert comparison["id"] == result["id"] and comparison["id"].startswith("cmp_")
    assert comparison["name"] == result["name"]
    assert (comparison["verdict"], comparison["sentence"]) == (result["verdict"], result["sentence"])
    assert api.get(f"/comparisons/{q(result['id'])}").must_be(200).json["name"] == result["name"]


def test_OT31_cap_stops_the_job_with_no_verdict(api, fx):
    """A run whose conversations cost more than its cap ends `stopped` with `stop_reason` `cap`; the job's `result` is `null`, and the comparison of its name has `verdict` `null` and `stopped` `cap`. Since 1.2.3, the `reaches_cap` comparison is planned after a baseline of `sc-costly` has run (`baseline_for`), so it covers only scenarios its baseline ran."""
    baseline_for(api, fx, "reaches_cap")
    p, job = run_to_end(api, fx, "reaches_cap")
    assert job["status"] == "stopped" and job["stop_reason"] == "cap", (job["status"], job["stop_reason"])
    assert job["result"] is None
    comparison = api.get(f"/comparisons/{q(job['name'])}").must_be(200).json
    assert comparison["verdict"] is None and comparison["stopped"] == "cap"


def test_OT32_stop_keeps_what_finished(api, fx):
    """O28 on a running job answers 200 and the job ends `stopped` with `stop_reason` `person`; the conversations that had finished are still counted in `progress.episodes_done` and their rows are read through O38. Since 1.2.3, its comparison is planned after a baseline of the `slow` plan's scenario has run (`baseline_for`), so it covers only scenarios its baseline ran."""
    baseline_for(api, fx, "slow")
    p = plan(api, fx, "slow")
    job = start(api, p["name"]).must_be(202).json["name"]
    running = wait(api, job, until=lambda j: j["status"] in TERMINAL or (j["progress"]["episodes_done"] or 0) >= 1)
    assert running["status"] == "running", running["status"]
    api.post(f"/jobs/{q(job)}/stop").must_be(200)
    ended = wait(api, job)
    assert ended["status"] == "stopped" and ended["stop_reason"] == "person", (ended["status"], ended["stop_reason"])
    done = ended["progress"]["episodes_done"]
    assert done >= running["progress"]["episodes_done"] >= 1
    runs = _plans_runs(api, fx, p["name"])
    assert runs, "no run of the stopped job is listed"
    rows = sum(len(api.items(f"/runs/{q(r['name'])}/rows")) for r in runs)
    assert rows >= done, f"{done} conversations finished and {rows} rows are readable"


def test_OT33_job_log_pages_by_cursor(api, fx):
    """O27 gives a finished job's lines the same, in the same order, on walks at limits 1, 2 and 200, with no line of one walk missing or repeated in another; and oldest first: the lines read while the job ran are the first lines of the finished log, and a time each line carries never runs back. Since 1.2.3, its comparison is planned after a baseline of the `slow` plan's scenario has run (`baseline_for`), so it covers only scenarios its baseline ran."""
    baseline_for(api, fx, "slow")
    name = start(api, plan(api, fx, "slow")["name"]).must_be(202).json["name"]
    path = f"/jobs/{q(name)}/log"
    running = wait(api, name, until=lambda j: j["status"] in TERMINAL or (j["progress"]["episodes_done"] or 0) >= 1)
    early = api.items(path, limit=200) if running["status"] == "running" else []
    wait(api, name)
    whole = api.items(path, limit=200)
    assert whole, "the job has no log line"
    for limit in (1, 2):
        pages = api.pages(path, limit=limit)
        assert all(len(page["items"]) <= limit for page in pages)
        assert [i for page in pages for i in page["items"]] == whole
    assert api.items(path, limit=200) == whole
    assert whole[:len(early)] == early, "the lines read while the job ran are not the first lines of its finished log: not oldest first"
    timed = [k for k in (whole[0] if isinstance(whole[0], dict) else {})
             if all(isinstance(line, dict) and isinstance(line.get(k), str) and UTC.match(line[k]) for line in whole)]
    for key in timed:
        times = [line[key] for line in whole]
        assert times == sorted(times), f"the log's `{key}` runs back: not oldest first"
    assert timed or (early and len(whole) > len(early)), \
        "nothing shows this log's order: no line was there while the job ran and more after, and no line carries a time"


def test_OT34_failures_not_the_agents_counted_apart(api, fx):
    """A run whose model stand-in fails every third conversation with a rate limit or a network failure counts exactly those in `progress.failed_not_agent`, a third of `episodes_total` and at least two, and no row of its runs gives them an outcome: every row's outcome is a declared one or `null`, and rows with an outcome plus `failed_not_agent` are no more than `episodes_total`. Since 1.2.3, the `flaky` comparison is planned after a baseline of its two scenarios has run (`baseline_for`), so it covers only scenarios its baseline ran."""
    baseline_for(api, fx, "flaky")
    p, job = run_to_end(api, fx, "flaky")
    progress = job["progress"]
    every = fx.plain(fx.manifest["script"]["upstream"])["scenarios"]["sc-flaky"]["failure"]["every"]
    total = progress["episodes_total"]
    assert isinstance(total, int) and total // every >= 2, f"the `flaky` plan runs {total} conversations, too few for two failures"
    assert progress["failed_not_agent"] == total // every, \
        f"every {every}th of {total} conversations failed for a reason not the agent's, and `failed_not_agent` is {progress['failed_not_agent']}"
    rows = [row for r in _plans_runs(api, fx, p["name"]) for row in api.items(f"/runs/{q(r['name'])}/rows")]
    declared = set(fx.outcomes.values())
    assert all(row["outcome"] is None or row["outcome"] in declared for row in rows), sorted({str(r["outcome"]) for r in rows})
    with_outcome = sum(1 for row in rows if row["outcome"] is not None)
    assert with_outcome + progress["failed_not_agent"] <= progress["episodes_total"], (with_outcome, progress)


def test_OT35_comparison_carries_prove_diff_unchanged(api, fx):
    """For every listed comparison whose document is read, O33's `prove` is the fixture's `diff` document with the same keys in the same order and every number written the same, and `verdict` and `sentence` equal that document's."""
    listed = set(names(api, f"/systems/{q(fx.system)}/comparisons"))
    checked = 0
    for c in fx.read_comparisons:
        if c["name"] not in listed:
            continue
        reply = api.get(f"/comparisons/{q(c['name'])}").must_be(200)
        doc = fx.doc(c["diff"])
        assert same_document(reply.exact["prove"], doc), f"{c['name']}: `prove` is not the fixture's diff document"
        assert reply.json["verdict"] == doc["verdict"] and reply.json["sentence"] == doc["sentence"], c["name"]
        checked += 1
    assert checked >= 8


def test_OT36_verdict_is_one_of_eight_or_null(api, fx):
    """Every comparison's `verdict`, in O32's list and in O33, is one of the eight verdict words or `null`."""
    listed = api.items(f"/systems/{q(fx.system)}/comparisons")
    assert listed
    for item in listed:
        assert item["verdict"] is None or item["verdict"] in VERDICT_WORDS, item["verdict"]
        one = api.get(f"/comparisons/{q(item['name'])}").must_be(200).json["verdict"]
        assert one is None or one in VERDICT_WORDS, one
        assert one == item["verdict"]


def TOO_NEW_SENTENCE(found: str, reads: str = "poisson-prove.diff/1") -> re.Pattern[str]:
    """The sentence a backend carries as `not_read.sentence` for Prove's `diff` at a higher major."""
    return re.compile(r"poisson-prove \S+ printed " + re.escape(found) + ", and this poisson-labs reads " + re.escape(reads)
                      + r'; a newer poisson-labs may read it\. run: pip install "poisson-prove==\d+(?:\.\d+)+"')


@pytest.mark.parametrize("reason", [pytest.param("tool_too_new", id="newer"),
                                    pytest.param("schema", id="no_family", marks=pytest.mark.scene("schema_other"))])
def test_OT37_unknown_prove_schema_is_not_read(api, fx, reason):
    """The comparison whose `diff` document is not one the backend reads is listed in O32 with `verdict` and `sentence` `null`, and O33 gives it `verdict` `null`, `sentence` `null` and `not_read` with the id found. Since 1.2.9, Prove's `diff/2`, the family the backend reads at a higher major, is `{reason: tool_too_new, found: poisson-prove.diff/2}`; in the `schema_other` scene the same comparison's document says `acme.diff/2`, an id of no family the backend reads, which is `{reason: schema, found: acme.diff/2}`. Since 1.2.12, with `tool_too_new`, `not_read` holds a third key, `sentence`, the one sentence the backend builds: the Prove installed where it ran, the id found, the id it reads (`poisson-prove.diff/1`), that a newer poisson-labs may read it, and one command pinning Prove back to a version. With `schema` it holds exactly `reason` and `found`."""
    c = fx.comparison("schema_2")
    found = fx.added["scenes"]["schema_other"] if reason == "schema" else c["schema"]
    assert fx.doc(c["diff"])["schema"] == found
    item = next((i for i in api.items(f"/systems/{q(fx.system)}/comparisons") if i["name"] == c["name"]), None)
    assert item is not None, f"{c['name']} is not listed"
    assert item["verdict"] is None and item["sentence"] is None
    body = api.get(f"/comparisons/{q(c['name'])}").must_be(200).json
    assert body["verdict"] is None and body["sentence"] is None
    held = dict(body["not_read"])
    if reason == "tool_too_new":
        said = held.pop("sentence", None)
        assert isinstance(said, str) and TOO_NEW_SENTENCE(found).fullmatch(said), body["not_read"]
    assert held == {"reason": reason, "found": found}, body["not_read"]


def test_OT38_unknown_verdict_word_is_not_read(api, fx):
    """The comparison whose verdict word is outside the eight is listed in O32 with `verdict` `null`, and O33 gives it `verdict` `null`, `sentence` `null` and `not_read.reason` `verdict_word`; the word is in no `verdict` field."""
    c = fx.comparison("bad_word")
    item = next((i for i in api.items(f"/systems/{q(fx.system)}/comparisons") if i["name"] == c["name"]), None)
    assert item is not None, f"{c['name']} is not listed"
    assert item["verdict"] is None and item["sentence"] is None
    body = api.get(f"/comparisons/{q(c['name'])}").must_be(200).json
    assert body["verdict"] is None and body["sentence"] is None
    assert body["not_read"]["reason"] == "verdict_word", body["not_read"]


@pytest.mark.scene("setup_pending")
def test_OT39_viewpair_is_never_served(api, fx, backend):
    """Across one request of every open call, O33 for every listed comparison and one of each kind of error, no body holds a `poisson-prove.viewpair` schema id."""
    Session(api, fx, backend).run()
    for name in names(api, f"/systems/{q(fx.system)}/comparisons"):
        api.get(f"/comparisons/{q(name)}")
    _errors(api, fx, api.get("/contract", token=None).must_be(200).json)
    for reply in api.seen:
        assert b"poisson-prove.viewpair" not in reply.raw, reply


@pytest.mark.scene("setup_pending")
def test_OT40_sweep_verdict_never_a_comparison_verdict(api, fx, backend):
    """Across one request of every open call (a plan with its `sweep` document and the baseline among them) and a finished compare job, no `verdict` field outside a tool's own document is `plan` or `ok`."""
    Session(api, fx, backend).run()
    run_to_end(api, fx)
    api.get("/jobs")
    seen = 0
    for reply in api.seen:
        if not reply.is_json:
            continue
        for path, value in outside_tools(reply.json):
            if isinstance(value, dict) and "verdict" in value:
                seen += 1
                assert value["verdict"] not in ("plan", "ok"), f"{reply}: `verdict` at {path} is {value['verdict']!r}"
    assert seen


def test_OT41_runs_carry_prove_runs_entry_unchanged(api, fx):
    """Every run of the fixture is listed in O29, and each holds Prove's own `runs` entry for it with the same keys in the same order and every number written the same; O30 holds it too."""
    listed = {str(i["name"]): i for i in _exact_items(api, f"/systems/{q(fx.system)}/runs")}
    for run in fx.runs:
        assert run["name"] in listed, f"{run['name']} is not listed"
        entry = fx.prove_runs_entry(run["name"])
        holds_entry = lambda tree: any(same_document(v, entry) for _, v in walk(tree) if isinstance(v, dict))
        assert holds_entry(listed[run["name"]]), f"{run['name']}: O29 does not hold Prove's entry unchanged"
        assert holds_entry(api.get(f"/runs/{q(run['name'])}").must_be(200).exact), f"{run['name']}: O30 does not hold Prove's entry unchanged"


def test_OT42_check_carries_prove_check_unchanged(api, fx):
    """For every listed comparison whose document is read, O35 holds the fixture's `poisson-prove.check/1` document with the same keys in the same order and every number written the same."""
    listed = set(names(api, f"/systems/{q(fx.system)}/comparisons"))
    checked = 0
    for c in fx.read_comparisons:
        if c["name"] in listed:
            reply = api.get(f"/comparisons/{q(c['name'])}/check").must_be(200)
            assert _carries(reply.exact, fx.doc(c["check"])), f"{c['name']}: O35 does not hold the check document unchanged"
            checked += 1
    assert checked >= 8


def test_OT43_baseline_carries_prove_document_and_commit(api, fx):
    """O31 holds the baseline run by its name, the fixture's `commit` (`sha`, `branch`, `dirty`) for it, and Prove's document for the baseline with the same keys in the same order and every number written the same."""
    reply = api.get(f"/systems/{q(fx.system)}/baseline").must_be(200)
    body = reply.json
    assert fx.baseline["name"] in fields(body, "name"), "O31 does not name the baseline run"
    assert fx.baseline["commit"] in fields(body, "commit"), fields(body, "commit")
    assert _carries(reply.exact, fx.doc(fx.baseline["document"])), "O31 does not hold Prove's document unchanged"


def test_OT44_backend_adds_no_statistic(api, fx):
    """In O33 for every listed comparison, O31, O36 and O37, every number outside a tool's own document is a whole number written with digits alone (a count of records or a time), and every `_usd` field is a money string: no rate, interval, bound or other figure of the backend's own. Prove's `runs` entry, carried whole in a run's `prove`, is a tool's document though it has no `schema` (read so since 1.2)."""
    s, run, cmp_ = q(fx.system), q(fx.captured_run["name"]), q(fx.comparison("model_swap")["name"])
    entries = fx.doc(fx.manifest["prove"]["documents"]["runs"])["runs"]

    def outside(tree: Any, where: tuple = ()):
        if isinstance(tree, dict) and any(same_document(tree, e) for e in entries):
            return
        if is_tool(tree):
            return
        yield where, tree
        if isinstance(tree, dict):
            for k, v in tree.items():
                if k != "for_the_record":
                    yield from outside(v, where + (k,))
        elif isinstance(tree, list):
            for i, v in enumerate(tree):
                yield from outside(v, where + (i,))

    paths = [f"/comparisons/{q(n)}" for n in names(api, f"/systems/{s}/comparisons")]
    paths += [f"/systems/{s}/baseline", f"/runs/{run}/where", f"/comparisons/{cmp_}/where"]
    for path in paths:
        tree = api.get(path).must_be(200).exact
        for where, value in outside(tree):
            if isinstance(value, Num):
                assert re.fullmatch(r"[0-9]+", value), f"{path}: the number {value} at {where} is not a count or a time"
                assert not str(where[-1]).endswith("_usd"), f"{path}: {where} is a number, not a money string"
            if isinstance(value, dict):
                for key, held in value.items():
                    if str(key).endswith("_usd") and held is not None:
                        assert isinstance(held, str) and not isinstance(held, Num) and MONEY.match(held), f"{path}: {key} is {held!r}"


@pytest.mark.scene("setup_pending")
def test_OT45_tool_schema_ids_are_the_listed_ones(api, fx, backend, contract_document):
    """Across one request of every open call and O33, O35 and O37 for every listed comparison, every tool document's `schema` in any body is in `GET /contract`'s `tools`."""
    Session(api, fx, backend).run()
    for name in names(api, f"/systems/{q(fx.system)}/comparisons"):
        for tail in ("", "/check", "/where"):
            api.get(f"/comparisons/{q(name)}{tail}")
    tools, seen = set(contract_document["tools"]), set()
    for reply in api.seen:
        if not reply.is_json:
            continue
        for doc in documents(reply.json):
            if doc["schema"].startswith(TOOL_PREFIXES):
                seen.add(doc["schema"])
                assert doc["schema"] in tools, f"{reply} holds {doc['schema']}, which `tools` does not list"
    assert {"poisson-prove.diff/1", "poisson-trace.where/1", "poisson.system_map/1"} <= seen, seen


@pytest.mark.waits_on_tools("poisson-trace.where/1", "poisson-trace.compare/1")
def test_OT46_where_carries_trace_document_unchanged(api, fx):
    """O36 holds the run's `poisson-trace.where/1` document, and O37 holds each side's under `before` and `after` and the `poisson-trace.compare/1` document, each with the same keys in the same order and every number written the same, the underscore keys and the `cannot_say` lines among them; O37 is asked with `max_mde_hr`, without which it carries no compare. Not run while `GET /contract`'s `tools_waiting` names either Trace id (amended at 1.2)."""
    cmp_ = fx.comparison("model_swap")
    for doc in (fx.where(cmp_["before"]), fx.where(cmp_["after"]), fx.trace_compare(cmp_["name"])):
        assert any(str(k).startswith("_") for k in doc) and doc["cannot_say"]
    for run in (cmp_["before"], cmp_["after"]):
        reply = api.get(f"/runs/{q(run)}/where").must_be(200)
        found = documents(reply.exact, schema="poisson-trace.where/1")
        assert any(same_document(d, fx.where(run)) for d in found), f"O36 does not hold {run}'s where document unchanged"
        assert any(d["cannot_say"] == fx.where(run)["cannot_say"] and [k for k in d if str(k).startswith("_")] for d in found)
    # O37 carries Trace's compare only when asked with `max_mde_hr`.
    both = api.get(f"/comparisons/{q(cmp_['name'])}/where", query={"max_mde_hr": "0.8"}).must_be(200).exact
    assert _carries(both["before"], fx.where(cmp_["before"])), "O37's `before` does not hold the where document unchanged"
    assert _carries(both["after"], fx.where(cmp_["after"])), "O37's `after` does not hold the where document unchanged"
    assert _carries(both, fx.trace_compare(cmp_["name"])), "O37 does not hold the compare document unchanged"
