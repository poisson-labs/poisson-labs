"""Group F, the full contract: FT1 to FT15, FT76 to FT79 and FT96 (contract 1.1)."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import timedelta
from typing import Any

import pytest

from .. import calls
from ..loader import need
from ..plugin import OTHER_INSTALL
from ..fixture import parse_utc
from ..wire import ERROR_WORDS, MONEY, UTC, Api, Reply, documents, fields, holds, q, strings, walk
from . import result_files
from .support import Run, bare, make_plan, names, start, wait

# GAPS.md, B11: C3's `change`, in `{system, change}`: the contract does not say what it holds.
# Chosen: the change's label and the files it touched, as O33 names them.
def history_change(comparison: dict) -> dict:
    return {"label": comparison["label"], "files": comparison["files"]}

# GAPS.md, B12: the key of C9's time estimate ("a plan for hosted compute with a time and cost
# estimate"). Chosen: `estimate_s`, whole seconds, beside `estimate_usd`.
HOSTED_TIME_KEY = "estimate_s"
# GAPS.md, B13: the body of C20's `PUT /consent`. Chosen: the consent record's own
# `switch`, `value` and `by`.
def consent_body(switch: str, value: bool, by: str | None) -> dict:
    return {"switch": switch, "value": value, **({} if by is None else {"by": by})}

# GAPS.md, B14: the body of `POST /content` (the contract designs it when it goes live; it
# reuses O40's wrapping). Chosen: `{run, row, content: [{untrusted, text, truncated}]}`.
def content_body(run: str, row: str) -> dict:
    return {"run": run, "row": row, "content": [{"untrusted": True, "text": "made-up text", "truncated": False}]}

# The body of C22.15, `poisson.api.ci_run/1` (contract 1.2; it replaces 1.1's reading, GAPS.md,
# B15): `{schema, trigger, result_file, cost_usd}`, the trigger's `pr` in the one `pr` shape, the
# result file a zip of the fixture's `worse` comparison carried as base64 text (GAPS.md, D27).
def ci_run(fx: Any, pr: int, kind: str = "ci") -> dict:
    return result_files.bundle(fx, "worse", pr, kind=kind)

# GAPS.md, B16: C22.9's cron expression form. Chosen: five-field cron, every minute.
EVERY_MINUTE = "* * * * *"
# GAPS.md, C43: how long a schedule may take to start a slot's run once the slot has come. The
# contract names no beat for the scheduler. A schedule of every minute cannot be kept by a beat
# longer than a minute, so the test waits for the next slot and then two minutes more.
SLOT_LEAD_S = 5
SCHEDULER_WAIT_S = SLOT_LEAD_S + 120

SWITCHES = ("results_for_training", "content_for_training")
PERSON = "Sam Tester"


def preview(api: Api, name: str) -> bytes:
    """The result record O43 would send for a record, byte for byte."""
    return api.get(f"/results/{q(name)}/preview").must_be(200).raw


def record_of(raw: bytes) -> dict:
    return json.loads(raw)


def as_bytes(record: dict) -> bytes:
    return json.dumps(record).encode()


def store(api: Api, raw: bytes, **kw: Any) -> Reply:
    """C1."""
    return api.post("/results", body=raw, **kw)


def held(api: Api, ids: list[str]) -> set[str]:
    """C2: which of those ids the backend says it holds."""
    body = api.post("/results/have", {"ids": ids}).must_be(200).json
    return {s for s in strings(body) if s in ids}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def is_refusal(reply: Reply) -> bool:
    """The answer is the contract's error document, with a 4xx status and a word of the closed list."""
    if not (400 <= reply.status < 500) or not reply.is_json:
        return False
    body = reply.json
    return reply.first_key == "schema" and body.get("schema") == "poisson.api.error/1" \
        and ERROR_WORDS.get(body.get("error")) == reply.status


def check_paging(api: Api, path: str) -> None:
    """OT15 and OT16 for one list call."""
    whole = api.pages(path)
    all_items = [i for p in whole for i in p["items"]]
    assert len(all_items) >= 3, f"{path} lists {len(all_items)} records: too few to hold its paging and its order to anything"
    ids = [i["id"] for i in all_items]
    assert len(ids) == len(set(ids)), f"{path} shows a record twice"
    small = api.pages(path, limit=2)
    for page in small:
        assert page["limit"] == 2 and len(page["items"]) <= 2, page["limit"]
    assert small[-1]["next_cursor"] is None
    assert [i["id"] for p in small for i in p["items"]] == ids, f"{path} pages to other records than one walk gives"
    stamps = [(i["created_at"], i["id"]) for i in all_items]
    assert all(a[0] >= b[0] for a, b in zip(stamps, stamps[1:])), f"{path} is not newest first"
    for a, b, c in zip(stamps, stamps[1:], stamps[2:]):
        if a[0] == b[0] == c[0]:
            assert (a[1] < b[1]) == (b[1] < c[1]), f"{path} does not order by id within one instant"
    assert [i["id"] for i in api.items(path)] == ids, f"{path} changes order between walks"


def consent_records(api: Api, switch: str) -> list[dict]:
    body = api.get("/consent").must_be(200).json
    return [d for d in documents(body, "poisson.api.consent/1") if d.get("switch") == switch]


def switch_is(api: Api, switch: str) -> Any:
    """Where a switch stands, read from what C20's `GET` is said to hold, its consent records: the
    value of the switch's newest record, or None where it has none (a switch never changed has no
    record). The contract names no key for a switch's own value."""
    records = consent_records(api, switch)
    if not records:
        return None
    newest = max(r["at"] for r in records)
    values = {r["value"] for r in records if r["at"] == newest}
    assert len(values) == 1, f"`{switch}` has two values at {newest}"
    return values.pop()


def test_FT1_every_live_cloud_call_is_served(api, fx, contract_document):
    """`GET /contract` says `served: true` for C7, C11, C13, C14, C15, C16 and C18, and none of their ten paths answers 402 or `not_in_this_version`."""
    served = {c["id"] for c in contract_document["calls"] if c["served"] is True}
    for call in calls.LIVE:
        assert call.id in served, f"GET /contract does not say {call.id} is served"
        reply = bare(api, call, fx)
        assert reply.status != 402, f"{call.id} {call.method} {call.path} answered 402"
        assert not (reply.is_json and reply.error == "not_in_this_version"), f"{call.id} {call.method} {call.path} is not served"


@pytest.mark.needs("C1")
def test_FT2_result_stored_unchanged(api, fx):
    """C1 given O43's preview bytes answers 201 with `schema`, the record's `id`, a `sha256` equal to the SHA-256 of the bytes sent, and `received_at` in UTC."""
    raw = preview(api, fx.comparison("worse")["name"])
    reply = store(api, raw).must_be(201)
    body = reply.json
    assert reply.first_key == "schema"
    assert body["id"] == record_of(raw)["id"]
    assert body["sha256"] == digest(raw)
    assert UTC.match(body["received_at"])


@pytest.mark.needs("C1", "C2")
def test_FT3_result_sent_twice_is_stored_once(api, fx):
    """The same record sent to C1 twice, under two keys, is answered with the same `id` and `sha256` both times and without an error, and C2 names that id once."""
    raw = preview(api, fx.comparison("worse")["name"])
    first = store(api, raw).must_be(201).json
    second = store(api, raw)
    assert second.status in (200, 201), second.status
    assert second.json["id"] == first["id"] and second.json["sha256"] == first["sha256"]
    body = api.post("/results/have", {"ids": [first["id"]]}).must_be(200).json
    assert [s for _, s in walk(body) if s == first["id"]] == [first["id"]]


@pytest.mark.needs("C1", "C2")
def test_FT4_result_with_an_unnamed_field_refused(api, fx, contract_document):
    """A record with a field the format does not name, at the top, in a run and in a row, answers 400 `unknown_field` each time; a record whose `schema` is not the format's answers 400 `bad_request`, reason `schema`; a body one byte over C1's stated `max_bytes` answers 413 `too_large`; and C2 says the record is not held."""
    good = record_of(preview(api, fx.comparison("model_swap")["name"]))
    variants = []
    top = json.loads(json.dumps(good)); top["hostname"] = "made-up-host"; variants.append(top)
    run = json.loads(json.dumps(good)); run["runs"][0]["operator"] = "made up"; variants.append(run)
    row = json.loads(json.dumps(good)); row["runs"][0]["rows"][0]["prompt"] = "made up"; variants.append(row)
    for record in variants:
        store(api, as_bytes(record)).must_be_error(400, "unknown_field")
    store(api, as_bytes({**good, "schema": "poisson.api.result/9"})).must_be_error(400, "bad_request", "schema")
    limit = next(c["max_bytes"] for c in contract_document["calls"] if c["id"] == "C1")
    assert isinstance(limit, int) and limit > 0, f"C1 is served and `GET /contract` states no `max_bytes` for it: {limit!r}"
    raw = as_bytes(good)
    assert len(raw) < limit <= 1 << 30, f"C1's stated `max_bytes` ({limit}) is no limit a record of {len(raw)} bytes can be one byte over in a test"
    store(api, raw + b" " * (limit + 1 - len(raw)), timeout=120.0).must_be_error(413, "too_large")
    assert held(api, [good["id"]]) == set()


@pytest.mark.needs("C1", "C2")
def test_FT5_have_reports_what_is_held(api, fx):
    """After two records are stored, C2 asked about those two, a third real record not sent and a made-up id names exactly the two stored."""
    sent = [record_of(preview(api, fx.comparison(r)["name"])) for r in ("worse", "model_swap")]
    for name in (fx.comparison("worse")["name"], fx.comparison("model_swap")["name"]):
        store(api, preview(api, name)).must_be(201)
    unsent = record_of(preview(api, fx.comparisons[0]["name"]))["id"]
    asked = [r["id"] for r in sent] + [unsent, "res_00000000000000000000000000"]
    assert held(api, asked) == {r["id"] for r in sent}


@pytest.mark.needs("C1", "C2")
def test_FT6_tenants_never_mix(api, fx, backend):
    """A record stored under one tenant's token is not held for another tenant's token in C2, is `not_found` to it by name and by id, and appears in no list it is given; no answer to it carries the first tenant's id."""
    name = fx.comparison("worse")["name"]
    mine = api.get(f"/comparisons/{q(name)}").must_be(200).json
    stored = store(api, preview(api, name)).must_be(201).json
    other = api.with_(token=need(backend, "tokens")["other_tenant"])
    assert other.get("/whoami").must_be(200).json["tenant"] != mine["tenant"]
    assert held(other, [stored["id"]]) == set()
    for key in (name, mine["id"]):
        other.get(f"/comparisons/{q(key)}").must_be_error(404, "not_found")
        other.get(f"/results/{q(key)}/preview").must_be_error(404, "not_found")
    for call in calls.LISTS:
        if call.state in ("runner",) or "{job}" in call.path or "{run}" in call.path or "{comparison}" in call.path:
            continue
        reply = bare(other, call, fx)
        if reply.status != 200:
            continue
        body = reply.json
        assert not holds(body, mine["id"]) and not holds(body, stored["id"]), f"{call.id} shows another tenant's record"
        assert mine["tenant"] not in fields(body, "tenant"), f"{call.id} answers a record of another tenant"


@pytest.mark.needs("C1", "C3", "C4")
def test_FT7_history_answers_from_stored_results(api, fx):
    """After the results of two comparisons that touched the same file are stored, C3 asked about the later change, and C4 for the later comparison, each name the earlier comparison."""
    like = [c for c in fx.read_comparisons if c["files"] == ["agent/tools.py"] and c["arm"]["kind"] == "working_tree"]
    earlier, later = like[0], like[1]
    for c in (earlier, later):
        store(api, preview(api, c["name"])).must_be(201)
    asked = api.post("/history/query", {"system": fx.system, "change": history_change(later)}).must_be(200)
    assert asked.first_key == "schema" and holds(asked.json, earlier["name"])
    before = api.get(f"/comparisons/{q(later['name'])}/before").must_be(200)
    assert before.first_key == "schema" and holds(before.json, earlier["name"])


@pytest.mark.needs("C5")
def test_FT8_downstream_history_takes_the_receipt_alone(api, fx):
    """C5 given `{receipt}` with the walk receipt from O19's answer answers 200; the same body with a name, a path or a citation beside it answers 400 `unknown_field`."""
    answer = api.post(f"/systems/{q(fx.system)}/downstream", fx.downstream("node")["request"]).must_be(200).json
    receipt = documents(answer, "poisson.walk_receipt/1")[0]
    ok = api.post("/downstream/before", {"receipt": receipt}).must_be(200)
    assert ok.first_key == "schema"
    for extra in ({"node": "orders-api"}, {"path": "agent/tools.py"}, {"citations": [{"file": "agent/tools.py", "line": 21}]},
                  {"system": fx.system}):
        api.post("/downstream/before", {"receipt": receipt, **extra}).must_be_error(400, "unknown_field")


@pytest.mark.needs("C7", "C14", "C22.15")
def test_FT9_timeline_and_pull_requests_page(api, fx):
    """After three pull requests' checks are reported, C7 and C14 each list three records or more, honour `limit`, reach every record once by `next_cursor`, end with a `null` cursor, and are newest first by `created_at` then `id`, the same on every walk."""
    for pr in (51, 52, 53):
        api.post(f"/projects/{q(fx.project)}/ci-runs", ci_run(fx, pr), client="action").must_be(201)
    check_paging(api, f"/systems/{q(fx.system)}/timeline")
    check_paging(api, f"/systems/{q(fx.system)}/pull-requests")


def test_FT10_same_name_from_two_installs_is_ambiguous(api, fx):
    """Two plans of one name made by two installs answer 409 `ambiguous_name` when fetched by that name, with both ids in `candidates`, and each is fetched by its id."""
    one = make_plan(api, fx, "compare").must_be(201).json
    two = make_plan(api.with_(install=OTHER_INSTALL), fx, "compare").must_be(201).json
    assert one["install"] != two["install"]
    assert one["name"] == two["name"], \
        "a full backend numbers plan names for each sender install (GAPS.md, C19), so two installs' first plans share one"
    clash = api.get(f"/plans/{q(one['name'])}").must_be_error(409, "ambiguous_name").json
    assert {one["id"], two["id"]} <= set(strings(clash["candidates"]))
    for made in (one, two):
        assert api.get(f"/plans/{q(made['id'])}").must_be(200).json["id"] == made["id"]


@pytest.mark.needs("C9")
def test_FT11_hosted_plan_served_with_estimate(api, fx):
    """O20 with `where: "hosted"` answers 201 with a plan carrying that `where`, a money-string `estimate_usd` and a time estimate, and makes no job; started with `by`, it answers 202 with a job whose `by` and `started.by` name who started it."""
    jobs = names(api, "/jobs")
    made = make_plan(api, fx, "hosted").must_be(201).json
    assert made["where"] == "hosted"
    assert MONEY.match(made["estimate_usd"])
    assert isinstance(made[HOSTED_TIME_KEY], int) and made[HOSTED_TIME_KEY] > 0
    assert names(api, "/jobs") == jobs
    job = start(api, made["name"], PERSON).must_be(202).json
    assert set(job["by"]) == {"id", "name"} and job["by"]["id"]
    assert job["by"]["name"] == PERSON or api.get("/whoami").json["by"]["name"] == job["by"]["name"]
    assert job["started"]["by"] == job["by"] and job["started"]["plan"] == made["name"]
    api.post(f"/jobs/{q(job['name'])}/stop")


@pytest.mark.needs("C9")
def test_FT12_mcp_client_cannot_start_hosted_either(api, fx):
    """For a hosted plan, O24 from the `mcp` client with a body that does not parse answers 403 `not_allowed` and no job exists after; once it is started by a terminal client, O28 from the `mcp` client answers `not_allowed` and the job is not stopped."""
    for which in ("hosted", "cheapest"):
        made = make_plan(api, fx, which).must_be(201).json
        jobs = names(api, "/jobs")
        api.post(f"/plans/{q(made['name'])}/start", body=b'{"by": ', client="mcp").must_be_error(403, "not_allowed")
        assert names(api, "/jobs") == jobs
    job = start(api, made["name"], PERSON).must_be(202).json
    api.post(f"/jobs/{q(job['name'])}/stop", client="mcp").must_be_error(403, "not_allowed")
    now = api.get(f"/jobs/{q(job['name'])}").must_be(200).json
    assert now["stop_reason"] is None
    api.post(f"/jobs/{q(job['name'])}/stop")


@pytest.mark.needs("C20")
def test_FT13_consent_change_names_who(api, fx):
    """For each of the two switches, C20's `PUT` without `by` answers 400 `bad_request` and writes no consent record; with `by` it answers 200 and a `poisson.api.consent/1` record exists with that `switch`, the `value`, an `at`, a `format` and that `by`."""
    for switch in SWITCHES:
        before = consent_records(api, switch)
        api.put("/consent", consent_body(switch, True, None)).must_be_error(400, "bad_request")
        assert consent_records(api, switch) == before
        api.put("/consent", consent_body(switch, True, PERSON)).must_be(200)
        new = [r for r in consent_records(api, switch) if r not in before]
        assert len(new) == 1, new
        record = new[0]
        assert record["switch"] == switch and record["value"] is True
        assert UTC.match(record["at"]) and record["format"]
        assert holds(record["by"], PERSON)


@pytest.mark.needs("C20")
def test_FT14_content_refused_without_consent(api, fx):
    """With `content_for_training` off, `POST /content` answers a 4xx error document, twice alike, and no consent record or switch has changed."""
    api.put("/consent", consent_body("content_for_training", False, PERSON)).must_be(200)
    before = api.get("/consent").must_be(200).raw
    run = fx.captured_run["name"]
    row = api.get(f"/runs/{q(run)}/rows").must_be(200).json["items"][0]["id"]
    refusals = []
    for _ in range(2):
        reply = api.post("/content", content_body(run, row))
        assert is_refusal(reply), (reply.status, reply.raw[:300])
        assert reply.error != "not_in_this_version"
        refusals.append((reply.status, reply.json))
    assert refusals[0] == refusals[1], f"the same upload was refused two ways: {refusals}"
    assert api.get("/consent").must_be(200).raw == before


@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4", "C21.5", "C21.6", "C21.7")
def test_FT15_runner_calls_refuse_other_clients(api, fx):
    """Each of the seven calls under `/runner/` answers 403 `not_allowed` for `chat`, `cli`, `mcp`, `dashboard` and `action`, with a token that holds every scope."""
    for call in calls.RUNNER:
        query = {"project": fx.project} if call.id == "C21.7" else None
        for word in ("chat", "cli", "mcp", "dashboard", "action"):
            bare(api, call, fx, client=word, query=query).must_be_error(403, "not_allowed")


@pytest.mark.needs("C1", "C7", "C22.15")
def test_FT76_senders_install_is_kept(api, fx):
    """A check reported through C22.15 with another install's `X-Poisson-Install` answers a record whose `install` is that install; a result sent through C1 with it is listed in C7 under that install; neither carries the backend's own."""
    sender = api.with_(install=OTHER_INSTALL)
    check = sender.post(f"/projects/{q(fx.project)}/ci-runs", ci_run(fx, 41)).must_be(201).json
    assert check["install"] == OTHER_INSTALL
    assert api.get(f"/comparisons/{q(check['id'])}").must_be(200).json["install"] == OTHER_INSTALL
    record = record_of(preview(api, fx.comparison("worse")["name"]))
    store(sender, as_bytes(record)).must_be(201)
    timeline = api.items(f"/systems/{q(fx.system)}/timeline")
    assert any(item["install"] == OTHER_INSTALL and holds(item, record["name"]) for item in timeline), \
        "the timeline lists no record of the sent result under the sender's install"


@pytest.mark.needs("C22.9", "C22.15", "C21.1", "C21.2", "C21.3", "C21.4")
def test_FT77_machine_made_records_name_their_maker(api, fx, backend):
    """A job the schedule started, at the first slot to come after the schedule was turned on, carries `by` `{"id": "scheduler", "name": null}`, a run registered by the runner `{"id": "runner", "name": null}`, and a check reported by the `action` client `{"id": "action", "name": null}`."""
    check = api.post(f"/projects/{q(fx.project)}/ci-runs", ci_run(fx, 42), client="action").must_be(201).json
    assert check["by"] == {"id": "action", "name": None}
    run = Run(api, fx, "ft77")
    assert run.permit().must_be(200).json["answer"] == "permit"
    lease = run.lease("all-before").must_be(200).json
    assert lease["answer"] == "lease"
    registered = run.register("all-before", "ca-unended").must_be(201).json
    assert registered["by"] == {"id": "runner", "name": None}
    run.end(lease["lease"], "all-before", "whole").must_be(200)
    api.put(f"/projects/{q(fx.project)}/schedule",
            {"enabled": True, "cron": EVERY_MINUTE, "label": "every minute", "by": PERSON}).must_be(200)
    # A slot the clock is moved past is recorded as missed and never run (GAPS.md, C43), so the
    # clock is moved to a few seconds before the next slot, and the test waits for that slot to come.
    stamp = api.post(f"/projects/{q(fx.project)}/ci-runs", ci_run(fx, 44), client="action").must_be(201).json["created_at"]
    backend.advance(max(0, 59 - parse_utc(stamp).second - SLOT_LEAD_S))
    deadline, scheduled = time.monotonic() + SCHEDULER_WAIT_S, []
    while not scheduled and time.monotonic() < deadline:
        scheduled = [j for j in api.items("/jobs") if j["started"] and j["started"]["trigger"] == "cron"]
        time.sleep(0.2)
    assert scheduled, f"the schedule started no job within {SCHEDULER_WAIT_S} seconds of its next slot coming"
    for job in scheduled:
        assert job["by"] == {"id": "scheduler", "name": None}
        assert job["started"]["by"] == job["by"] and job["started"]["client"] is None
        wait(api, job["name"])
    for item in api.items(f"/systems/{q(fx.system)}/runs"):
        if item["started"] and item["started"]["trigger"] == "cron":
            assert item["by"] == {"id": "scheduler", "name": None}


@pytest.mark.needs("C20")
def test_FT78_two_consent_switches_kept_apart(api, fx):
    """After `results_for_training` is turned on, `content_for_training` is still off in C20's `GET`, no consent record for it was written, and `POST /content` still answers a 4xx error document."""
    api.put("/consent", consent_body("content_for_training", False, PERSON)).must_be(200)
    content_before = consent_records(api, "content_for_training")
    api.put("/consent", consent_body("results_for_training", True, PERSON)).must_be(200)
    assert switch_is(api, "results_for_training") is True
    assert switch_is(api, "content_for_training") in (False, None), "`content_for_training` was turned on"
    assert consent_records(api, "content_for_training") == content_before
    run = fx.captured_run["name"]
    row = api.get(f"/runs/{q(run)}/rows").must_be(200).json["items"][0]["id"]
    reply = api.post("/content", content_body(run, row))
    assert is_refusal(reply) and reply.error != "not_in_this_version", (reply.status, reply.raw[:300])


@pytest.mark.needs("C16", "C22.15", "C22.19")
def test_FT79_comment_text_served_posting_reserved(api, fx):
    """For a reported pull-request check, C16's `GET` answers 200 `text/markdown` whose bytes equal C22.19's for that check's report; C16's `POST` answers 404 `not_in_this_version`."""
    check = api.post(f"/projects/{q(fx.project)}/ci-runs", ci_run(fx, 43), client="action").must_be(201).json
    comment = api.get("/pull-requests/43/comment").must_be(200)
    assert comment.content_type == "text/markdown" and comment.raw
    own = api.get(f"/projects/{q(fx.project)}/ci-comment/{q(check['name'])}").must_be(200)
    assert own.content_type == "text/markdown"
    assert comment.raw == own.raw
    api.post("/pull-requests/43/comment", {}).must_be_error(404, "not_in_this_version")


@pytest.mark.needs("C1", "C2")
def test_FT96_result_stored_with_or_without_seed_and_starter(api, fx):
    """C1 answers 201 with a matching digest for a record whose runs carry `started_by` and rows `seed`, and for one that carries neither; a record whose `started_by` is a fifth word, or the planted person's name, answers 400 and C2 says it is not held."""
    def shaped(name: str, started_by: Any = "person", keep: bool = True) -> dict:
        record = record_of(preview(api, name))
        assert record["runs"] and all(r["rows"] for r in record["runs"]), \
            f"{name}: a run of the preview has no rows (every run of the fixture's comparisons has)"
        for n, run in enumerate(record["runs"]):
            if keep:
                run["started_by"] = started_by if n == 0 else None
            else:
                run.pop("started_by", None)
            for k, row in enumerate(run["rows"]):
                if keep:
                    row["seed"] = 101 + k if k % 2 == 0 else None
                else:
                    row.pop("seed", None)
        return record

    with_both = shaped(fx.comparison("model_swap")["name"])
    without = shaped(fx.comparison("worse")["name"], keep=False)
    assert "started_by" in with_both["runs"][0] and all("seed" in row for r in with_both["runs"] for row in r["rows"])
    assert all("started_by" not in r and all("seed" not in row for row in r["rows"]) for r in without["runs"])
    for record in (with_both, without):
        raw = as_bytes(record)
        body = store(api, raw).must_be(201).json
        assert body["id"] == record["id"] and body["sha256"] == digest(raw)
    maker = as_bytes(shaped(fx.comparisons[0]["name"], "scheduler"))
    assert store(api, maker).must_be(201).json["sha256"] == digest(maker)
    refused = []
    for n, bad in enumerate(("owner", fx.markers["person"], "Person", "")):
        record = shaped(fx.comparisons[1 + n]["name"], bad)
        reply = store(api, as_bytes(record))
        assert reply.status == 400 and is_refusal(reply), (bad, reply.status, reply.raw[:300])
        refused.append(record["id"])
    assert held(api, refused) == set()
    assert held(api, [with_both["id"], without["id"]]) == {with_both["id"], without["id"]}
