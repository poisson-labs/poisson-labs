"""Group F, the tests contract 1.2 adds: FT101 to FT116.

Each holds one rule 1.2 adds for held keys and the cloud calls, or a rule of 1.1 that had no test.
A test is not run until `GET /contract` says each cloud call it names in `needs` is served.
"""

from __future__ import annotations

import io
import json
import time
import zipfile
import base64
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from ..fixture import same_money, utc
from ..loader import need
from ..wire import ID, UTC, Api, holds, q, strings
from . import at_cloud, result_files
from . import test_group_f_product as F
from .support import Run, names, plan

BY = F.BY
#: C1 takes a result record of at most 32 MB. A body one byte over 32 MiB is over it, whichever MB is meant.
C1_OVER = 32 * 1024 * 1024 + 1

#: The three refusal sentences of C22, as fixed text.
NO_TRIGGER_CAP = "Triggers not turned on: there's no spending cap for change runs yet. Set a change cap first, then turn triggers on."
INVALID_FIELD = "Trigger settings not saved: {field} can't be {value}. "
#: The contract's own example, word for word: the rule for a duration, copied from the change runner's own check.
QUIET_ZERO = "Trigger settings not saved: quiet_s can't be 0. It must be a whole number of seconds above 0."
WAIT_SHORTER = ("Trigger settings not saved: quiet_s of {quiet} is longer than longest_wait_s of {longest}. "
                "Raise the longest wait or shorten the quiet time.")


def change_rows(api: Api, fx: Any, cs: dict) -> list[dict]:
    return [row for row in api.items(f"{F.P(fx)}/audits/change") if holds(row, cs["id"])]


def slot(api: Api) -> Any:
    return api.get("/spending-slot").must_be(200).json


def ci_rows(api: Api, fx: Any) -> list[dict]:
    return api.items(f"{F.P(fx)}/audits/ci")


def report(api: Api, fx: Any, body: dict, **kw: Any):
    return api.post(f"{F.P(fx)}/ci-runs", body, client="action", **kw)


# ---- a held key before a moved trigger --------------------------------------------------------

@pytest.mark.needs("C21.1", "C21.2", "C22.16")
def test_FT101_held_key_with_another_trigger_is_key_reused(api, fx, backend):
    """C21.1 resent with the key its first call holds and a trigger block whose `started_at` differs answers 409 `refused`, `key_reused`, and the change audit is as it was and the first permit still answers again as it was; a first call of that try with that other block, C21.2 with a key no call holds yet, answers 409 `refused`, `trigger_differs`."""
    first = Run(api, fx, "ft101")
    held = first.permit().must_be(200).json
    assert held["answer"] == "permit", held
    rows = change_rows(api, fx, first.cs)
    moved = first.again(1, trigger={"started_at": utc(fx.now - timedelta(minutes=5))})
    assert moved.key("permit", "gate") == first.key("permit", "gate") and moved.trigger != first.trigger
    reused = moved.permit()
    assert reused.is_error(409, "refused", "key_reused"), \
        f"a held key with another trigger block answered {reused.status} {reused.error!r} {reused.reason!r}, not 409 `refused`, `key_reused`"
    reused.must_be_error(409, "refused", "key_reused")
    assert change_rows(api, fx, first.cs) == rows, "the refused call changed the change audit"
    again = first.permit().must_be(200)
    assert again.json == held and again.header("Idempotent-Replayed") == "true", "the held key no longer answers its first permit"
    moved.lease("all-before").must_be_error(409, "refused", "trigger_differs")


# ---- C21.7 for text no project has --------------------------------------------------------------

@pytest.mark.needs("C21.7")
def test_FT102_settings_read_for_a_malformed_project_is_not_found(api, fx):
    """C21.7 with `project` set to `no such project`, `a&b=c`, `x?y#z`, the fixture's project with a capital (`Cs-agents`) and `a+b` answers 404 `not_found` each time, never 400; the fixture's project by its name still answers 200."""
    capital = fx.project[:1].upper() + fx.project[1:]
    assert capital != fx.project
    for text in ("no such project", "a&b=c", "x?y#z", capital, "a+b"):
        reply = api.get("/runner/settings", query={"project": text}, client="runner")
        assert reply.is_error(404, "not_found"), f"C21.7 for {text!r} answered {reply.status} {reply.error!r}, not 404 `not_found`"
        reply.must_be_error(404, "not_found")
    api.get("/runner/settings", query={"project": fx.project}, client="runner").must_be(200)


# ---- every C22 creating POST needs a key -----------------------------------------------------

@pytest.mark.needs("C22.1", "C22.8", "C22.10", "C22.15", "C22.16", "C22.22", "C22.23")
def test_FT103b_c22_other_creating_posts_need_a_key(api, fx, backend):
    """C22.8, C22.10, C22.15 and C22.23, each a good request but for its missing `Idempotency-Key`, answer 400 `bad_request`, and afterwards the projects, the clones, the plans, the `ci` and `cron` audits and the prices are as they were; each of the four then answers 201 with a key."""
    p, admin = F.P(fx), at_cloud.signed_in(api, backend)
    sent = {
        "C22.8": (f"{p}/clones", {F.CLONE["id"]: "clone-ft103", F.CLONE["repo"]: "cs-agents", F.CLONE["oldest"]: utc(fx.now - timedelta(days=3))}, {}),
        "C22.10": (f"{p}/triggers/cron/run", {"at": utc(fx.now)}, {}),
        "C22.15": (f"{p}/ci-runs", F.ci_bundle(fx, "worse"), {"client": "action"}),
        "C22.23": ("/prices", {"row": {F.PRICE_ROW["name"]: "made-up-ft103", F.PRICE_ROW["provider"]: "made-up",
                                       F.PRICE_ROW["input"]: "1.25", F.PRICE_ROW["output"]: "5.00"}}, {}),
    }

    def state() -> list:
        return [admin.items("/projects"), api.get(f"{p}/clones").must_be(200).json, names(api, f"/systems/{q(fx.system)}/plans"),
                api.items(f"{p}/audits/ci"), api.items(f"{p}/audits/cron"), api.get("/prices").must_be(200).json]

    before = state()
    for id, (path, body, kw) in sent.items():
        reply = api.post(path, body, key=None, **kw)
        assert reply.is_error(400, "bad_request"), f"{id} with no Idempotency-Key answered {reply.status} {reply.raw[:200]!r}"
        reply.must_be_error(400, "bad_request")
    assert state() == before, "a C22 creating `POST` with no Idempotency-Key made or changed something"
    for id, (path, body, kw) in sent.items():
        made = api.post(path, body, **kw)
        assert made.status == 201, f"{id} with its key answered {made.status} {made.raw[:200]!r}: the refusal was not for the key"


# ---- C21.4 and another arm's lease; C21.5's outcome and its body -----------------------------

@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4", "C22.25")
def test_FT104_ended_for_another_arms_lease_is_not_found(api, fx, backend):
    """With arm `all-before`'s lease held, C21.4 for arm `all-after` naming that lease answers 404 `not_found` and the lease still holds the slot; the same with an `ended` word outside the four answers 400 `bad_request` (the body before the lease) and the slot is still held; the arm's own `ended` then frees it."""
    r = Run(api, fx, "ft104")
    assert r.permit().must_be(200).json["answer"] == "permit"
    lease = r.lease("all-before").must_be(200).json
    assert lease["answer"] == "lease", lease
    r.register("all-before", "ca-unended").must_be(201)
    held = slot(api)
    assert holds(held, lease["lease"]), f"C22.25 does not name the held lease: {held}"
    reply = r.end(lease["lease"], "all-after", "whole")
    assert reply.is_error(404, "not_found"), f"C21.4 for another arm's lease answered {reply.status} {reply.error!r}, not 404"
    assert slot(api) == held, "C21.4 for another arm's lease freed the slot"
    r.end(lease["lease"], "all-after", "finished").must_be_error(400, "bad_request")
    assert slot(api) == held, "C21.4 with a bad word and another arm's lease freed the slot"
    r.end(lease["lease"], "all-before", "whole").must_be(200)
    assert not holds(slot(api), lease["lease"]), "the arm's own `ended` did not free the slot"


@pytest.mark.needs("C21.5", "C22.16")
def test_FT105_record_must_agree_with_its_body(api, fx, backend):
    """C21.5 whose `outcome.change_set` differs from the body's change set, and one whose `outcome.try` differs from the body's `try`, each answer 400 `bad_request` and file nothing: the change audit holds no row for the set, and the agreeing outcome is then filed, 201."""
    r = Run(api, fx, "ft105")
    other = Run(api, fx, "ft105-other")
    for wrong in ({"change_set": other.cs["id"]}, {"try": 2}):
        reply = r.record(r.outcome(**wrong))
        assert reply.is_error(400, "bad_request"), f"an outcome with {wrong} answered {reply.status} {reply.error!r}"
        reply.must_be_error(400, "bad_request")
    assert change_rows(api, fx, r.cs) == [], "a refused outcome filed a row"
    r.record(r.outcome()).must_be(201)
    assert change_rows(api, fx, r.cs), "the agreeing outcome was not filed either"


# ---- a field outside a runner body -------------------------------------------------------------

@pytest.mark.needs("C21.1", "C21.2", "C21.3", "C21.4", "C21.5", "C21.6", "C22.16", "C22.25")
def test_FT106_runner_body_unknown_field_refused(api, fx, backend):
    """Each of the six runner `POST`s, sent with a field outside its body (`surprise`) and otherwise good, answers 400 `unknown_field`, and after each the change audit and the spending slot are as they were; the same call without the field is then taken."""
    r = Run(api, fx, "ft106")
    refusal = Run(api, fx, "ft106-refused")
    extra = {"surprise": 1}

    def refused(reply) -> None:
        assert reply.is_error(400, "unknown_field"), f"{reply.method} {reply.url} with `surprise` answered {reply.status} {reply.error!r}"

    def state() -> list:
        return [change_rows(api, fx, r.cs), change_rows(api, fx, refusal.cs), slot(api)]

    before = state()
    refused(r.permit(more=extra))
    assert state() == before
    assert r.permit().must_be(200).json["answer"] == "permit"
    before = state()
    refused(r.lease("all-before", more=extra))
    assert state() == before
    lease = r.lease("all-before").must_be(200).json["lease"]
    before = state()
    refused(r.register("all-before", "ca-unended", more=extra))
    refused(r.end(lease, "all-before", "whole", more=extra))
    assert state() == before
    r.register("all-before", "ca-unended").must_be(201)
    r.end(lease, "all-before", "whole").must_be(200)
    before = state()
    refused(r.record(r.outcome(), more=extra))
    refused(refusal.refuse("no_scenarios", more=extra))
    assert state() == before
    r.record(r.outcome()).must_be(201)
    refusal.refuse("no_scenarios").must_be(201)


# ---- C22.6 and C22.21 -------------------------------------------------------------------------

@pytest.mark.needs("C22.5", "C22.6", "C22.20", "C22.21")
def test_FT107_caps_refuse_manual_and_zero(api, fx):
    """C22.6 for the `manual` trigger answers 409 `refused`, `no_cap_on_manual`; C22.21 with `0`, `0.00` and `-1.00` answers 400 `bad_request`; afterwards C22.5's triggers and C22.20's cap are as they were."""
    def state() -> list:
        return [api.get(f"{F.P(fx)}/triggers").must_be(200).json, api.get("/cap").must_be(200).json]

    before = state()
    api.put(f"{F.P(fx)}/triggers/manual/cap", {"usd": "5.00", "by": BY}).must_be_error(409, "refused", "no_cap_on_manual")
    for usd in ("0", "0.00", "-1.00"):
        api.put("/cap", {"usd": usd, "by": BY}).must_be_error(400, "bad_request")
    assert state() == before, "a refused cap changed a cap"


# ---- C1's limits -------------------------------------------------------------------------------

@pytest.mark.needs("C1", "C2")
def test_FT108_result_limits_held(api, fx, backend):
    """C1 with a body one byte over 32 MiB answers 413 `too_large`; a result record whose `schema` is not `poisson.api.result/1` answers 400 `bad_request` with the reason `schema`; C2 then says neither is held, and the same record with its own schema is stored, 201."""
    at_cloud.taking(api, fx, backend)
    record = at_cloud.record_of(at_cloud.preview(api, fx, fx.comparison("worse")["name"]))
    head = json.dumps({**record, "id": "res_ft108big"}).encode()
    big = head[:-1] + b', "pad": "' + b"x" * (C1_OVER - len(head) - 11) + b'"}'
    assert len(big) > C1_OVER - 1
    api.call("POST", "/results", body=big).must_be_error(413, "too_large")
    other = {**record, "schema": "poisson.api.result/9", "id": record["id"]}
    api.post("/results", other).must_be_error(400, "bad_request", "schema")
    have = api.post("/results/have", {"ids": [record["id"], "res_ft108big"]}).must_be(200).json["have"]
    assert have == [], f"C2 says {have} is held after C1 refused it"
    at_cloud.store(api, at_cloud.as_bytes(record)).must_be(201)


# ---- what alerts -------------------------------------------------------------------------------

@pytest.mark.needs("C21.5", "C21.6", "C22.2", "C22.12")
def test_FT109_only_red_and_blocking_alert(api, fx, backend, sink):
    """With `change` in the alerts' `on_triggers`, an attribution that is not red and a refusal that does not block (`nothing_to_test`) send no alert, and a red one sends one; with `on_triggers` of `ci` alone a red attribution sends none; and after an attribution is filed C22.2's `result_kinds` holds `attribution`."""
    F.alerts_on(api, fx, ["change"]).must_be(200)
    calm, quiet = Run(api, fx, "ft109-calm"), Run(api, fx, "ft109-quiet")
    calm.record(calm.outcome(gate="no significant change")).must_be(201)
    quiet.refuse("nothing_to_test").must_be(201)
    assert not F.until(lambda: len(sink.received) > 0, 2.0), f"{len(sink.received)} alerts for a calm attribution and a refusal that does not block"
    red = Run(api, fx, "ft109-red")
    red.record(red.outcome(gate="worse")).must_be(201)
    assert F.until(lambda: len(sink.received) >= 1), "a red attribution sent no alert: nothing here shows the others were held back"
    assert not F.until(lambda: len(sink.received) > 1, 2.0), f"{len(sink.received)} alerts for one red attribution"
    F.alerts_on(api, fx, ["ci"]).must_be(200)
    off = Run(api, fx, "ft109-off")
    off.record(off.outcome(gate="worse")).must_be(201)
    assert not F.until(lambda: len(sink.received) > 1, 2.0), "a red attribution alerted while `change` is not in `on_triggers`"
    kinds = api.get(F.P(fx)).must_be(200).json["result_kinds"]
    assert "attribution" in kinds, f"the project's `result_kinds` is {kinds} after an attribution was filed"


# ---- a reported check --------------------------------------------------------------------------

@pytest.mark.needs("C22.15", "C22.16", "C22.17")
def test_FT110_reported_check_is_a_trigger_and_a_result_file(api, fx):
    """C22.15 takes `{schema, trigger, result_file, cost_usd}`, the trigger's `pr` in the contract's one shape and the result file a zip (as base64 text) holding the fixture's `worse` comparison at its root or in one top-level folder: each answers 201 with that `diff/1`'s verdict word and sentence, read from inside the file, and no `viewpair` is asked for or answered; a bundle with a `viewpair` beside its keys answers 400 `unknown_field`; a `pr` without `number`, `branch` or `commit` answers 400 `bad_request`, `missing_ci_metadata`, and the `ci` audit is as it was after each refusal."""
    c = fx.comparison("worse")
    root = report(api, fx, result_files.bundle(fx, "worse", 71)).must_be(201)
    found = result_files.files(fx, "worse", number=72)
    folder = {**result_files.bundle(fx, "worse", 72), "result_file": result_files.as_text(result_files.zipped(found, "poisson-result"))}
    nested = report(api, fx, folder).must_be(201)
    for made in (root, nested):
        assert (made.json["verdict"], made.json["sentence"]) == (c["verdict"], c["sentence"]), \
            f"the reported check's words are not the `diff/1` inside its result file: {made.json.get('verdict')!r}"
        assert b"viewpair" not in made.raw
        report_ = api.get(f"{F.P(fx)}/reports/{q(made.json['name'])}").must_be(200)
        assert c["sentence"] in list(strings(report_.json))
    rows = ci_rows(api, fx)
    with_viewpair = {**result_files.bundle(fx, "worse", 73), "viewpair": {"schema": "poisson-prove.viewpair/1"}}
    report(api, fx, with_viewpair).must_be_error(400, "unknown_field")
    assert ci_rows(api, fx) == rows
    for key in ("number", "branch", "commit"):
        body = result_files.bundle(fx, "worse", 74)
        body["trigger"]["pr"] = {k: v for k, v in body["trigger"]["pr"].items() if k != key}
        reply = report(api, fx, body)
        assert reply.is_error(400, "bad_request", "missing_ci_metadata"), \
            f"a `pr` without `{key}` answered {reply.status} {reply.error!r} {reply.reason!r}, not `missing_ci_metadata`"
        assert ci_rows(api, fx) == rows, f"the refused bundle without `{key}` made a row"


@pytest.mark.needs("C22.15", "C22.16")
def test_FT111_rerun_adds_a_row_and_the_newest_is_the_checks(api, fx, backend):
    """A second bundle for the same pull request and commit (the run's second attempt) answers a second record, whose row is listed first in the `ci` audit, above the first's; the same second bundle sent again, with an `Idempotency-Key` of its own, answers that record again (the same `id`) and the audit holds no third row for that pull request."""
    first = report(api, fx, result_files.bundle(fx, "worse", 81, attempt=1)).must_be(201).json
    backend.advance(2)
    again = result_files.bundle(fx, "worse", 81, attempt=2)
    second = report(api, fx, again).must_be(201).json
    assert second["id"] != first["id"], "a re-run of the same pull request and commit made no row of its own"
    rows = [row for row in ci_rows(api, fx) if holds(row, first["id"]) or holds(row, first["name"])
            or holds(row, second["id"]) or holds(row, second["name"])]
    assert len(rows) == 2, f"the `ci` audit holds {len(rows)} rows for the two runs of one pull request and commit"
    assert holds(rows[0], second["id"]) or holds(rows[0], second["name"]), "the newest row for the pull request and commit is not listed first"
    resent = report(api, fx, again)
    assert resent.status in (200, 201) and resent.json["id"] == second["id"], \
        f"the same bundle sent twice answered {resent.status} {resent.json.get('id')!r}, not the first record {second['id']}"
    after = [row for row in ci_rows(api, fx) if holds(row, first["id"]) or holds(row, first["name"])
             or holds(row, second["id"]) or holds(row, second["name"])]
    assert len(after) == 2, "the same bundle sent twice was stored twice"


@pytest.mark.scene("ci_refused")
@pytest.mark.needs("C22.5", "C22.15", "C22.24")
def test_FT112_reported_cost_counted_once(api, fx):
    """With nothing left of the `ci` cap, C22.15 for a check that cost $0.10 answers 201, never a refusal for the cap; C22.5's `ci` `reported_usd` grows by exactly $0.10, C22.24's `total_usd` and `lines` do not move, and the same bundle sent again leaves `reported_usd` where it is."""
    def reported() -> Decimal:
        entry = F.trigger_entry(api.get(f"{F.P(fx)}/triggers").must_be(200).json, "ci")
        return Decimal(entry["reported_usd"] or "0")

    left = F.trigger_entry(api.get(f"{F.P(fx)}/triggers").must_be(200).json, "ci")["remaining_usd"]
    assert left is not None and Decimal(left) == 0, f"the scene leaves {left} of the `ci` cap"
    before, ledger = reported(), api.get("/ledger").must_be(200).json
    body = result_files.bundle(fx, "worse", 91, cost_usd="0.10")
    report(api, fx, body).must_be(201)
    assert reported() == before + Decimal("0.10"), f"`reported_usd` moved from {before} to {reported()}, not by $0.10"
    now = api.get("/ledger").must_be(200).json
    assert (now["total_usd"], now["lines"]) == (ledger["total_usd"], ledger["lines"]), "a reported cost entered the ledger's total"
    again = report(api, fx, body)
    assert again.status in (200, 201), again.status
    assert reported() == before + Decimal("0.10"), "the same bundle sent twice counted its cost twice"


@pytest.mark.needs("C22.24")
def test_FT113_ledger_total_is_the_months(api, fx):
    """C22.24's `total_usd` equals the sum of the fixture ledger's lines timed in the clock's calendar month, in UTC, and so leaves out the line of the month before; `lines` is how many those are."""
    body = api.get("/ledger").must_be(200).json
    month = fx.ledger_total()
    assert fx.ledger_all_time() != month, "the fixture's ledger has no line of another month"
    assert same_money(body["total_usd"], month), f"C22.24's `total_usd` is {body['total_usd']}, the month's lines are {month}"
    assert body["lines"] == sum(1 for line in fx.ledger if fx.in_month(line))


@pytest.mark.scene("ci_refused")
@pytest.mark.needs("C21.5", "C22.9", "C22.15", "C22.16", "C22.19")
def test_FT114_audit_rows_carry_their_keys_and_a_missed_slot_is_a_row(api, fx, backend):
    """After a comparison is run, a check reported, an attribution filed and the clock moved past a slot of a daily schedule, every row of each of the four audits carries `id` (an id), `name` (text or `null`) and `created_at` (UTC); the `cron` audit holds a row with `status: "missed"` and its `slot`; and C22.19 answers the check the scene planted as refused by the cap, asked by its row's name or id, with the refusal's sentence."""
    assert F.run_to_end(api, fx, "compare")[1]["status"] == "done"
    F.report_check(api, fx, "worse").must_be(201)
    filed = Run(api, fx, "ft114")
    filed.record(filed.outcome()).must_be(201)
    api.put(f"{F.P(fx)}/triggers/cron/cap", {"usd": "5.00", "by": BY}).must_be(200)
    api.put(f"{F.P(fx)}/schedule", {"enabled": True, "cron": F.CRON, "label": "nightly", "by": BY}).must_be(200)
    backend.advance(24 * 3600)
    for kind in F.KINDS:
        rows = api.items(f"{F.P(fx)}/audits/{kind}")
        assert rows, f"the `{kind}` audit holds no row"
        for row in rows:
            for key in ("id", "name", "created_at"):
                assert key in row, f"a row of the `{kind}` audit lacks `{key}`: {sorted(row)}"
            assert isinstance(row["id"], str) and ID.match(row["id"]), f"`{kind}`: the row's id is {row['id']!r}"
            assert row["name"] is None or (isinstance(row["name"], str) and row["name"]), row["name"]
            assert isinstance(row["created_at"], str) and UTC.match(row["created_at"]), row["created_at"]
    missed = [row for row in api.items(f"{F.P(fx)}/audits/cron") if row.get("status") == "missed"]
    assert missed, "the clock passed a slot and the `cron` audit holds no row with `status: \"missed\"`"
    assert all(isinstance(row.get("slot"), str) and UTC.match(row["slot"]) for row in missed), missed
    (planted,) = fx.planted_audit["ci"]
    row = next(r for r in api.items(f"{F.P(fx)}/audits/ci") if holds(r, planted["sentence"]))
    comment = api.get(f"{F.P(fx)}/ci-comment/{q(row['name'] or row['id'])}").must_be(200)
    assert planted["sentence"] in comment.text


# ---- GET /consent ------------------------------------------------------------------------------

@pytest.mark.needs("C20")
def test_FT115_consent_state_names_the_four_switches(api, fx, backend):
    """C20's `GET` answers `poisson.api.consent_state/1` with `locked`, `format`, `terms`, `basis` and one entry for each of `send_records` (by project), `send_content`, `pooled_statistics` and `training`, each `false` with no record; after three changes a few seconds apart the switches stand as they were last set, and `records` holds the three, newest first, and pages with `limit` and `next_cursor` to the same three."""
    project = need(backend, "project")(fx.system, fx.project, False)["name"]
    admin = at_cloud.signed_in(api, backend)
    reply = admin.get("/consent").must_be(200)
    state = reply.json
    assert reply.first_key == "schema" and state["schema"] == "poisson.api.consent_state/1"
    assert {"locked", "format", "terms", "basis", "switches", "records", "limit", "next_cursor"} <= set(state), sorted(state)
    assert sorted(s["switch"] for s in state["switches"]) == sorted(at_cloud.SWITCHES)
    for entry in state["switches"]:
        per = "project" if entry["switch"] == "send_records" else "tenant"
        assert entry["per"] == per and entry["available"] is (entry["switch"] != "send_content"), entry
        if entry["available"]:
            assert all(set(entry[k]) == {"id", "text"} and entry[k]["text"] for k in ("text_on", "text_off")), entry
        for one in entry["projects"] if per == "project" else [entry]:
            assert one["value"] is False and one["in_effect"] is False and one["changed_at"] is None and one["record"] is None, one
    assert state["records"] == [] and state["next_cursor"] is None
    asked = [("send_records", True, project), ("training", True, None), ("send_records", False, project)]
    for switch, value, named in asked:
        backend.advance(5)
        at_cloud.change(admin, at_cloud.state_of(admin), switch, value, named).must_be(200)
    state = at_cloud.state_of(admin)
    assert at_cloud.values(state) == {("send_records", project): False, ("send_content", None): False,
                                      ("pooled_statistics", None): False, ("training", None): True}
    records = state["records"]
    assert [(r["switch"], r["value"]) for r in records] == [a[:2] for a in reversed(asked)], f"`records` is not the three, newest first: {records}"
    times = [r["at"] for r in records]
    assert times == sorted(times, reverse=True), times
    walked, cursor = [], None
    for _ in range(len(asked)):
        page = admin.get("/consent", query={"limit": 1, **({"cursor": cursor} if cursor else {})}).must_be(200).json
        walked, cursor = walked + page["records"], page["next_cursor"]
    assert walked == records and cursor is None


# ---- C22's three sentences -----------------------------------------------------------------------

@pytest.mark.scene("no_change_cap")
@pytest.mark.needs("C22.7")
def test_FT116b_c22_7_refusal_sentences_are_fixed(api, fx):
    """C22.7's `invalid_<field>` sentence is "Trigger settings not saved: {field} can't be {value}. {rule}", word for word for `quiet_s` at 0 (the contract's own example), and with that start and a rule after it for `pairs` at 0 and `q` as `five`; a wait shorter than the quiet time is "Trigger settings not saved: quiet_s of 600 is longer than longest_wait_s of 300. Raise the longest wait or shorten the quiet time."; and with no change cap, `enabled: true` is refused with `no_trigger_cap`'s sentence."""
    def said(body: dict, reason: str) -> str:
        reply = api.put(F.settings_path(fx), {**body, "by": BY})
        assert reply.reason == reason, f"a `PUT` of {body} answered {reply.status} {reply.reason!r}, not `{reason}`"
        return reply.json["sentence"]

    assert said({"quiet_s": 0}, "invalid_quiet_s") == QUIET_ZERO
    for body, field, value in (({"pairs": 0}, "pairs", "0"), ({"q": "five"}, "q", "five")):
        sentence = said(body, f"invalid_{field}")
        start = INVALID_FIELD.format(field=field, value=value)
        assert sentence.startswith(start) and len(sentence) > len(start) and sentence.endswith("."), \
            f"the `invalid_{field}` sentence is {sentence!r}; it starts {start!r} and gives the rule"
    assert said({"quiet_s": 600, "longest_wait_s": 300}, "invalid_longest_wait_s") == WAIT_SHORTER.format(quiet=600, longest=300)
    assert said({"enabled": True}, "no_trigger_cap") == NO_TRIGGER_CAP
