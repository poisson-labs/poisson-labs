"""Group O, the open part, as contract 1.2 adds to it: OT93 to OT114 and OT117 to OT119, and
OT125 to OT128, which 1.2.13 adds (the wording offer, tool hosts, the month cap and a changed setup).

OT115, OT116 and OT120 to OT124, the tests of the new open calls O47 to O67, are in
`test_group_o_new_calls.py`. A name or reading here that the contract leaves unsaid is a constant, listed
in GAPS.md (rows marked 1.2).
"""

from __future__ import annotations

import hashlib
import shutil
import urllib.parse
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from ..loader import need
from ..wire import MONEY, Api, documents, fields, holds, q, same_document, strings, walk
from . import support
from .support import (Session, baseline_for, job_of, make_plan, names, passed_as_sent, plan, run_to_end, start, wait)
from .test_group_o_2 import CAPTURE_SETTING_KEY, _content, _other, _preview, _rows

#: A name a client program declares, for `made_by_name`: no person's name.
CLIENT_NAME = "Contract Tests Client 7f3a"
#: The keys of a propose job's `result.proposal`.
PROPOSAL_KEYS = {"schema", "system", "text", "blocks", "recordable", "keys", "read"}
#: The most `timings_of` values one call takes.
TIMINGS_MOST = 20
#: Trace's rule for a span id as written (O39; `poisson_trace.steps.written_id`).
LONGEST_ID = 80
#: A ratio for `max_mde_hr`, as text: above 1, which is no change, and not 1.5, the example in Trace's own help.
HAZARD_RATIO = "1.7"
#: A scenario no setup of the fixture declares.
NO_SUCH_SCENARIO = "no-such-scenario"
#: An experiment plan's body: side `b` the model swap's model, side `a` the working tree.
#: O41's `offer`: the API wording model, its provider and about what one call costs.
OFFER_KEYS = {"model", "provider", "about_usd"}
#: The lab's own lines, word for word: the cap line of a plan with a tool host, a plain-http host's
#: problem line, and O24's `setup_changed` sentence.
CAP_LINE = "The cap counts model calls; your agent's own tool hosts are not counted."
PLAIN_HTTP_LINE = "[[hosts]] {name}: plain http goes only to this machine; use https."
SETUP_CHANGED_LINE = "poisson.toml changed after this plan was made, so it is not the plan you approved. Plan again."
EXPERIMENT = {"kind": "experiment", "arms": {"b": {"kind": "model", "model": "gpt-4.1-mini"}}, "max_mde": "0.1",
              "where": "this_machine", "cap_usd": "5.00"}


def written_id(span_id: str) -> str:
    """A span id as Trace writes it: as stored when printable and at most 80 characters, else `sha256:` and the
    first 16 hexadecimal characters of the digest of its UTF-8 bytes."""
    if len(span_id) <= LONGEST_ID and span_id.isprintable():
        return span_id
    return "sha256:" + hashlib.sha256(span_id.encode("utf-8")).hexdigest()[:16]


def one_line_or_null(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() != "" and "\n" not in value)


def commands(backend: Any) -> list[list[str]]:
    return [[str(a) for a in c] for c in need(backend, "tool_commands")()]


# ---------------------------------------------------------------- the rules every call follows


def test_OT93_checks_come_in_order(api, fx):
    """A path outside the contract's call table with no header at all, and with no client headers and a token, answers 404 `not_in_this_version`; a real path (O6) with no `X-Poisson-Client`, no `X-Poisson-Contract` or neither answers 400 `bad_request` with no token and with a bad one; a bad token with good headers answers 401 `bad_token`, also from a client word the call refuses; and a refused client word (O24 and O12 from `mcp`) answers 403 `not_allowed` with a body that would fail to parse, and starts nothing."""
    for token in (None, api.token):
        api.get("/no-such-call", client=None, contract=None, token=token).must_be_error(404, "not_in_this_version")
    for token in (None, "not-a-token-of-any-tenant"):
        for missing in ({"client": None}, {"contract": None}, {"client": None, "contract": None}):
            reply = api.get("/systems", token=token, **missing)
            assert reply.is_json and reply.is_error(400, "bad_request"), \
                f"GET /systems with no {' and no '.join(missing)} header and {'no token' if token is None else 'a bad token'} " \
                f"answered {reply.status} {reply.raw[:200]!r}: the headers are checked before the token"
    api.get("/systems", token="not-a-token-of-any-tenant").must_be_error(401, "bad_token")
    p = plan(api, fx)
    jobs = names(api, "/jobs")
    start_path = f"/plans/{q(p['name'])}/start"
    api.post(start_path, body=b"{this is not json", client="mcp", token="not-a-token-of-any-tenant").must_be_error(401, "bad_token")
    api.post(start_path, body=b"{this is not json", client="mcp").must_be_error(403, "not_allowed")
    api.put(f"/systems/{q(fx.system)}/setup", body=b"{this is not json", client="mcp").must_be_error(403, "not_allowed")
    assert names(api, "/jobs") == jobs


def test_OT94_replayed_key_answers_the_record_as_it_stands(api, fx):
    """O24 sent again with its first `Idempotency-Key` and body after the job it started has ended answers that job as it is now (its status, end, result and progress as O26 gives them), with `Idempotent-Replayed: true` and the first answer's HTTP status or 200, and the jobs list holds no second job; the same key on another call (O20) answers 409 `refused`, `key_reused`, and makes no plan. Since 1.2.3, its comparison is planned after a baseline of the `slow` plan's scenario has run (`baseline_for`), so it covers only scenarios its baseline ran."""
    key = "contract-tests-ot94-key"
    baseline_for(api, fx, "slow")
    p = plan(api, fx, "slow")
    first = start(api, p["name"], key=key).must_be(202)
    assert first.json["status"] in ("queued", "running"), first.json["status"]
    jobs = names(api, "/jobs")
    ended = wait(api, first.json["name"])
    again = start(api, p["name"], key=key).must_replay(first)
    now = job_of(api, first.json["name"])
    assert again.json["id"] == first.json["id"] and again.json["name"] == first.json["name"]
    for k in ("status", "ended_at", "stop_reason", "result", "progress"):
        assert again.json[k] == now[k], f"the replay's `{k}` is {again.json[k]!r}, and the job's now is {now[k]!r}: not the record as it stands"
    assert again.json["status"] == ended["status"] != first.json["status"]
    assert names(api, "/jobs") == jobs
    path = f"/systems/{q(fx.system)}/plans"
    plans = names(api, path)
    api.post(path, fx.plans["compare"], key=key).must_be_error(409, "refused", "key_reused")
    assert names(api, path) == plans


def test_OT95_format_needs_no_client_headers(api):
    """Both forms of O46 answer 200 in their own type with neither `X-Poisson-Client` nor `X-Poisson-Contract` and no token; O1 and O2 with no `X-Poisson-Client`, no `X-Poisson-Contract` or neither still answer 400 `bad_request`."""
    for path, type_ in (("/results/format", "text/markdown"), ("/results/format.html", "text/html")):
        reply = api.get(path, client=None, contract=None, token=None)
        assert reply.status == 200, f"GET {path} with neither client header answered {reply.status} {reply.raw[:200]!r}: O46 needs no client header"
        assert reply.content_type == type_
    for path in ("/health", "/contract"):
        for missing in ({"client": None}, {"contract": None}, {"client": None, "contract": None}):
            api.get(path, token=None, **missing).must_be_error(400, "bad_request")


#: Each list call whose items are records fetched alone by another call: (list, the call that fetches one, its path).
ALONE = (("O6", "/systems/{}"), ("O21", "/plans/{}"), ("O25", "/jobs/{}"), ("O29", "/runs/{}"), ("O32", "/comparisons/{}"))


@pytest.mark.scene("setup_pending")
def test_OT96_list_items_carry_no_schema(api, fx, backend):
    """No item of any list answered in one request of every open call (O6, O13, O21, O25, O27, O29, O32, O38, O44) has a `schema` key; and a system, a plan, a job, a run and a comparison of those lists, and a row of O38, fetched alone (O7, O22, O26, O30, O33, O39) has `schema` as its first key."""
    session = Session(api, fx, backend).run()
    seen = 0
    for call, reply in session.made:
        if call.lists and reply.status == 200:
            for item in reply.json["items"]:
                seen += 1
                assert not (isinstance(item, dict) and "schema" in item), f"an item of {call.id}'s list carries `schema`: {item}"
    assert seen
    for id, one in ALONE:
        listed = [r for c, r in session.made if c.id == id and r.status == 200]
        assert listed and listed[0].json["items"], f"{id} listed nothing"
        for item in listed[0].json["items"][:3]:
            reply = api.get(one.format(q(item["name"]))).must_be(200)
            assert reply.first_key == "schema", f"{one.format(item['name'])}: first key is {reply.first_key!r}"
    rows = [r for c, r in session.made if c.id == "O38"][0].must_be(200).json["items"]
    assert rows
    reply = api.get(f"/runs/{q(session.names['run'])}/rows/{q(rows[0]['id'])}").must_be(200)
    assert reply.first_key == "schema"


def _branch_bodies(a: Api, system: str) -> list[dict]:
    listed = [s for s in a.items("/systems") if s["name"] == system]
    assert listed, f"O6 does not list {system}"
    return listed + [a.get(f"/systems/{q(system)}").must_be(200).json]


def test_OT97_systems_carry_their_branch(api, fx, backend, contract_loader, tmp_path, sink):
    """The system in O6 and in O7 carries `branch`, the fixture checkout's branch, and `branch: null` in the `not_git` scene; and no key of either answer holds the system's folder or the path marker."""
    folder = str(support.system_folder(backend))
    for body in _branch_bodies(api, fx.system):
        assert "branch" in body and body["branch"] == fx.branch, f"`branch` is {body.get('branch')!r}, not {fx.branch!r}"
        for text in strings(body):
            assert folder not in text and fx.markers["path"] not in text, f"a key holds the system's folder: {text!r}"
    with _other("not_git", contract_loader, tmp_path, sink) as (other, ofx, ob):
        ofolder = str(support.system_folder(ob))
        for body in _branch_bodies(other, ofx.system):
            assert "branch" in body and body["branch"] is None, f"in a folder that is no git checkout `branch` is {body.get('branch')!r}"
            assert not any(ofolder in text for text in strings(body))


def test_OT98_content_not_captured_is_said(api, fx):
    """O40, with `X-Poisson-Content: yes`, for a row of a run whose text was not captured answers 200 with `captured: false`, `items: []` and `setting`, the setup key that turns text capture on."""
    run = fx.uncaptured_run["name"]
    for row in _rows(api, run)[:2]:
        reply = _content(api, run, row["id"])
        assert reply.status == 200, f"O40 for text not captured answered {reply.status} {reply.raw[:200]!r}: it says `captured: false`"
        body = reply.json
        assert body["captured"] is False and body["items"] == []
        assert isinstance(body.get(CAPTURE_SETTING_KEY), str) and body[CAPTURE_SETTING_KEY]


@pytest.mark.scene("one_scenario")
def test_OT99_one_scenario_of_several_is_refused_not_guessed(api, fx):
    """With Prove unable to scope scenarios, a plan naming scenarios is made and ready, never `no_scenario_filter`, with `sweep`, `estimate_usd`, `estimate_source`, `episodes` and `ran` all given, its `scenarios` and `covers` the ones named; O24 on it starts a job that ends `done`, and the rows of the run that job made hold exactly those scenarios, never one more; O36 and O37 asked for one scenario of a run that holds several answer for that scenario and no more: Trace's document names the scenario and how many of the run's rows it read, and the backend's own `steps` count those rows alone, never 409 `no_scenario_filter` and never the whole run; and O36 asked for that scenario of a captured run that holds it alone answers the run whole, Trace's document as the fixture has it."""
    # The first half, since 1.2.1: the lab scopes a plan's scenarios itself, in the job's own Prove
    # spec, so a Prove with no scenario filter neither refuses the plan nor runs a scenario the plan
    # does not name.
    one = fx.added["scenes"]["one_scenario"]
    asked = fx.plans["compare"]["scenarios"]
    p = make_plan(api, fx, "compare").must_be(201).json
    assert p["ready"] is True and p["not_ready"] is None, p["not_ready"]
    for key in ("sweep", "estimate_usd", "estimate_source", "episodes", "ran"):
        assert key in p and p[key] is not None, f"a ready plan naming scenarios has no `{key}`"
    assert p["scenarios"] == asked and p["covers"] == asked
    jobs = names(api, "/jobs")
    job = wait(api, start(api, p["name"]).must_be(202).json["name"])
    assert job["status"] == "done", job
    assert set(names(api, "/jobs")) == set(jobs) | {job["name"]}
    after = api.get(f"/comparisons/{q(job['result']['name'])}").must_be(200).json["runs"]["after"]["name"]
    ran = {r["scenario"] for r in _rows(api, after)}
    assert ran == set(asked), f"the job's run holds the scenarios {sorted(ran)}, where the plan named {asked}"
    # The second half, since 1.2.10: Trace filters `where` and `compare` by scenario name since
    # poisson-trace 0.3.0 (`--scenario`), so a backend reads the one scenario asked instead of refusing the read.
    swap = fx.comparison("model_swap")
    several = fx.rows(swap["before"])
    mine = [r for r in several if r["scenario"] == one]
    assert 0 < len(mine) < len(several), "the fixture's baseline no longer holds that scenario beside others"

    def of_one_scenario(side: dict, what: str) -> None:
        assert side["captured"] is True and side["steps"], f"{what}: no step counts for the scenario asked"
        assert side["steps"][0]["reached"] == len(mine) == sum(s["ended_here"] for s in side["steps"]), \
            f"{what}: `steps` count {side['steps'][0]['reached']} rows, where the run holds {len(mine)} of `{one}` and {len(several)} in all"
        assert isinstance(side["where"], dict) and side["where"].get("schema") == "poisson-trace.where/1", f"{what}: no Trace document for the scenario asked"
        assert side["where"].get("scenario") == {"name": one, "rows": len(mine), "run_rows": len(several)}, \
            f"{what}: Trace's document does not say it read `{one}` alone: {side['where'].get('scenario')!r}"

    of_one_scenario(api.get(f"/runs/{q(swap['before'])}/where", query={"scenario": one}).must_be(200).json, "O36")
    pair = api.get(f"/comparisons/{q(swap['name'])}/where", query={"scenario": one}).must_be(200).json
    of_one_scenario(pair["before"], "O37's baseline")
    assert pair["after"]["captured"] is True and "scenario" not in pair["after"]["where"], "O37's changed run holds the scenario alone and is read whole"
    assert {r["scenario"] for r in fx.rows(swap["after"])} == {one}
    whole = api.get(f"/runs/{q(swap['after'])}/where", query={"scenario": one}).must_be(200)
    assert whole.json["captured"] is True
    assert any(same_document(d, fx.where(swap["after"])) for d in documents(whole.exact, schema="poisson-trace.where/1")), \
        "O36 for the one scenario of a run that holds it alone is not the run's where document whole"


def test_OT100_registering_needs_only_plan(api, fx, backend):
    """O8 from `mcp` registers the fixture's `second` folder (201, the system named as its setup file says); a folder with no `poisson.toml` is registered under its folder's name made a slug; O10 checks a text against a slug no system has yet, 200 with its `problems`; and O11 from `mcp` answers 403 `not_allowed` and starts no job."""
    root = Path(need(backend, "root"))
    mcp = api.with_(client="mcp")
    made = mcp.post("/systems", {"dir": str(root / "second")})
    assert made.status == 201, f"O8 from `mcp` answered {made.status} {made.raw[:200]!r}: O8 needs `plan`"
    assert made.json["name"] == "cs-returns"
    bare = fx.added["scenes"]["bare_folder"]
    assert not (root / bare / "poisson.toml").exists()
    slugged = mcp.post("/systems", {"dir": str(root / bare)}).must_be(201).json
    assert slugged["name"] == fx.added["scenes"]["bare_slug"], f"a folder with no setup file was registered as {slugged['name']!r}"
    listed = names(api, "/systems")
    assert {"cs-returns", slugged["name"]} <= set(listed)
    slug = fx.added["scenes"]["unregistered_slug"]
    assert slug not in listed
    checked = api.post("/setup/check", {"system": slug, "text": fx.setup_text})
    assert checked.status == 200 and isinstance(checked.json["problems"], list), \
        f"O10 for a slug not yet registered answered {checked.status} {checked.raw[:200]!r}: O10 checks a text for a slug no system has yet"
    jobs = names(api, "/jobs")
    mcp.post(f"/systems/{q(fx.system)}/setup/proposals").must_be_error(403, "not_allowed")
    assert names(api, "/jobs") == jobs


def test_OT101_plan_carries_who_planned_it(api, fx):
    """O20 with `made_by_name` gives a plan that answers it, and O22 the same; without it the plan's `made_by_name` is `null`; one of 101 characters answers 400 `bad_request` and makes no plan; and O43's previews of the comparison the plan's job made, and of its runs, hold the name nowhere."""
    path = f"/systems/{q(fx.system)}/plans"
    named = make_plan(api, fx, made_by_name=CLIENT_NAME).must_be(201).json
    assert named["made_by_name"] == CLIENT_NAME
    assert api.get(f"/plans/{q(named['name'])}").must_be(200).json["made_by_name"] == CLIENT_NAME
    plain = plan(api, fx)
    assert "made_by_name" in plain and plain["made_by_name"] is None
    before = names(api, path)
    make_plan(api, fx, made_by_name="x" * 101).must_be_error(400, "bad_request")
    assert names(api, path) == before
    job = wait(api, start(api, named["name"]).must_be(202).json["name"])
    assert job["status"] == "done", job
    first = _preview(api, job["result"]["name"]).must_be(200)
    for record in [job["result"]["name"]] + [r["name"] for r in first.json["runs"]]:
        assert not holds(_preview(api, record).must_be(200).raw, CLIENT_NAME), f"{record}'s preview holds `made_by_name`"


def test_OT102_reads_carry_the_command_they_ran(api, fx):
    """O31, O38 (beside its `items`) and O44 (beside its `items`) each carry `ran`, one non-empty line or `null`."""
    run, swap = q(fx.captured_run["name"]), q(fx.comparison("model_swap")["name"])
    for path in (f"/systems/{q(fx.system)}/baseline", f"/runs/{run}/rows", f"/comparisons/{swap}/rows"):
        body = api.get(path).must_be(200).json
        assert "ran" in body, f"{path} carries no `ran`"
        assert one_line_or_null(body["ran"]), f"{path}'s `ran` is {body['ran']!r}"


def test_OT103_action_starts_only_its_own_plans(api, fx):
    """O24 from `action` starts a plan made by `action` (202, its `made_by` `action`), and answers 403 `not_allowed` for a plan made by `cli`, with no job made."""
    action = api.with_(client="action")
    mine = action.post(f"/systems/{q(fx.system)}/plans", fx.plans["compare"]).must_be(201).json
    assert mine["made_by"] == "action"
    start(action, mine["name"]).must_be(202)
    theirs = plan(api, fx)
    assert theirs["made_by"] == "cli"
    jobs = names(api, "/jobs")
    start(action, theirs["name"]).must_be_error(403, "not_allowed")
    assert names(api, "/jobs") == jobs
    assert api.get(f"/jobs/{q(theirs['name'])}").status == 404


def test_OT104_contract_names_waiting_tools(contract_document):
    """`GET /contract` carries `tools_waiting`, a list of tool schema ids, each of them also in `tools`."""
    waiting = contract_document.get("tools_waiting")
    assert isinstance(waiting, list), f"`tools_waiting` is {waiting!r}, not a list"
    assert all(isinstance(i, str) and i in contract_document["tools"] for i in waiting), (waiting, contract_document["tools"])


def test_OT105_trace_compare_only_when_asked(api, fx, backend):
    """O37 without `max_mde_hr` carries `compare: null` and runs no Trace compare; with `max_mde_hr` it carries a `poisson-trace.compare/1` document in `compare`, and a command the backend ran Trace with since holds that ratio as given. (1.2.14) `compare_not_read` follows `compare`: `{"reason": "not_asked", "found": null}` beside a `compare` that is null because no ratio was asked for, and null beside the document."""
    path = f"/comparisons/{q(fx.comparison('model_swap')['name'])}/where"
    before = len(commands(backend))
    without = api.get(path).must_be(200).json
    assert "compare" in without and without["compare"] is None, f"O37 with no `max_mde_hr` carries `compare`: {str(without.get('compare'))[:120]}"
    assert without.get("compare_not_read") == {"reason": "not_asked", "found": None}, f"O37 with no `max_mde_hr`: `compare_not_read` is {without.get('compare_not_read')!r}"
    keys = list(without)
    assert keys.index("compare_not_read") == keys.index("compare") + 1, f"`compare_not_read` does not follow `compare`: {keys}"
    before = len(commands(backend))
    asked = api.get(path, query={"max_mde_hr": HAZARD_RATIO}).must_be(200)
    compare = asked.exact["compare"]
    assert isinstance(compare, dict) and compare.get("schema") == "poisson-trace.compare/1", str(compare)[:200]
    assert "compare_not_read" in asked.exact and asked.exact["compare_not_read"] is None, f"`compare_not_read` beside Trace's document: {asked.exact.get('compare_not_read')!r}"
    ran = [c for c in commands(backend)[before:] if passed_as_sent(c, HAZARD_RATIO)]
    assert ran, f"no command run for O37 holds the ratio {HAZARD_RATIO}: {commands(backend)[before:]}"


def _where(api: Api, run: str, values: list[str]):
    query = urllib.parse.urlencode([("timings_of", v) for v in values])
    return api.get(f"/runs/{q(run)}/where?{query}")


def test_OT106_timings_of_is_passed_to_trace(api, fx, backend):
    """O36 with `timings_of` values `HASH:REPLICATE` made from O38's rows answers 200, and the command the backend ran Trace with holds each value as given; a value of another form answers 400 `bad_request`, `timings_of`; and twenty-one well-formed values answer 400 `bad_request`."""
    run = fx.captured_run["name"]
    rows = _rows(api, run)
    values = [f"{r['config_hash']}:{r['replicate']}" for r in rows[:3]]
    before = len(commands(backend))
    _where(api, run, values).must_be(200)
    ran = commands(backend)[before:]
    for value in values:
        assert any(passed_as_sent(c, value) for c in ran), f"no command run for O36 holds {value} as given: {ran}"
    _where(api, run, ["not a hash or a replicate"]).must_be_error(400, "bad_request", "timings_of")
    many = [f"{rows[0]['config_hash']}:{n}" for n in range(TIMINGS_MOST + 1)]
    _where(api, run, many).must_be_error(400, "bad_request")


def test_OT107_map_carries_its_checkout(api, fx, contract_loader, tmp_path, sink):
    """O18 carries `checkout` with `git` true, `shallow` false and `here` the declared repo the registration names; in the `not_git` scene `git` is false."""
    checkout = api.get(f"/systems/{q(fx.system)}/map").must_be(200).json.get("checkout")
    assert isinstance(checkout, dict), f"O18 carries no `checkout`: {checkout!r}"
    assert checkout["git"] is True and checkout["shallow"] is False and checkout["here"] == fx.registration["here"], checkout
    with _other("not_git", contract_loader, tmp_path, sink) as (other, ofx, _):
        assert other.get(f"/systems/{q(ofx.system)}/map").must_be(200).json["checkout"]["git"] is False


def test_OT108_rows_carry_steps_and_pairing_keys(api, fx):
    """Each O38 row of the captured run carries `config_hash`, `replicate` (the fixture's), `steps` (how many steps it took) and `ended_at_step` (the step it ended at, counted from 1); each row of a run with no captured steps has both `null`; each side of an O44 item carries O38's `config_hash` and `replicate` for its row; and O44's items are still one per scenario and seed."""
    run = fx.captured_run["name"]
    planted = {(r["scenario"], r["seed"]): r for r in fx.rows(run)}
    served: dict[str, dict] = {}
    for row in _rows(api, run):
        p = planted[(row["scenario"], row["seed"])]
        names_ = [s["name"] for s in p["steps"]]
        assert isinstance(row.get("config_hash"), str) and row["config_hash"], row
        assert row["replicate"] == p["replicate"]
        assert row["steps"] == len(names_), f"`steps` is {row.get('steps')!r}; the conversation took {len(names_)}"
        assert row["ended_at_step"] == (names_.index(p["ended_at"]) + 1 if p["ended_at"] in names_ else None), row
        served[row["id"]] = row
    for row in _rows(api, fx.uncaptured_run["name"])[:5]:
        assert "steps" in row and row["steps"] is None and "ended_at_step" in row and row["ended_at_step"] is None, row
    swap = fx.comparison("model_swap")
    for r in _rows(api, swap["before"]):
        served[r["id"]] = r
    items = api.items(f"/comparisons/{q(swap['name'])}/rows")
    pairs = [(i["scenario"], i["seed"]) for i in items]
    assert len(pairs) == len(set(pairs)), "O44 holds a scenario and seed twice: its pairing is still by scenario and seed"
    checked = 0
    for item in items:
        for side in ("before", "after"):
            if item[side] is not None:
                row = served[item[side]["row"]]
                assert (item[side]["config_hash"], item[side]["replicate"]) == (row["config_hash"], row["replicate"]), item
                checked += 1
    assert checked


@pytest.mark.parametrize("unread", [pytest.param("tool_too_new", id="newer"),
                                    pytest.param("schema", id="no_family", marks=pytest.mark.scene("schema_other"))])
def test_OT109_wording_carries_the_fixed_lines_and_one_part(api, fx, unread):
    """With no wording model, O41 for a read comparison carries `lines`, a non-empty list of text, and `sentence: null`; for a comparison whose document is not read `lines` is `null`; and a `part` other than `verdict` answers 400 `bad_request`, `unknown_part`. Since 1.2.9, the comparison not read is `schema_2`, whose Prove `diff/2` is not read for `tool_too_new`, and in the `schema_other` scene the same comparison with `acme.diff/2`, not read for `schema`; `lines` is `null` for both."""
    body = api.post("/wording", {"record": fx.comparison("model_swap")["name"], "part": support.WORDING_PART}).must_be(200).json
    assert isinstance(body.get("lines"), list) and body["lines"] and all(isinstance(l, str) and l for l in body["lines"]), body.get("lines")
    assert body["sentence"] is None
    name = fx.comparison("schema_2")["name"]
    assert api.get(f"/comparisons/{q(name)}").must_be(200).json["not_read"]["reason"] == unread
    body = api.post("/wording", {"record": name, "part": support.WORDING_PART}).must_be(200).json
    assert "lines" in body and body["lines"] is None
    assert body["sentence"] is None
    for part in ("headline", "conversation"):
        api.post("/wording", {"record": fx.comparison("model_swap")["name"], "part": part}).must_be_error(400, "bad_request", "unknown_part")


def test_OT110_cap_stopped_comparison_says_what_was_planned(api, fx):
    """A comparison whose job stopped at its cap carries `tested.planned`, the conversations the job planned, a whole number, and `tested.cap_usd`, the plan's cap as a money string; and `tested.conversations` is less than `planned`. Since 1.2.3, the `reaches_cap` comparison is planned after a baseline of `sc-costly` has run (`baseline_for`), so it covers only scenarios its baseline ran."""
    baseline_for(api, fx, "reaches_cap")
    p, job = run_to_end(api, fx, "reaches_cap")
    assert job["status"] == "stopped" and job["stop_reason"] == "cap", (job["status"], job["stop_reason"])
    tested = api.get(f"/comparisons/{q(job['name'])}").must_be(200).json["tested"]
    assert isinstance(tested.get("planned"), int) and not isinstance(tested["planned"], bool), tested
    assert isinstance(tested.get("cap_usd"), str) and MONEY.match(tested["cap_usd"]) and \
        Decimal(tested["cap_usd"]) == Decimal(p["cap_usd"]), tested
    assert tested["conversations"] < tested["planned"], tested


@pytest.mark.scene("span_ids_long")
def test_OT111_span_ids_follow_traces_rule(api, fx):
    """Every span's `id` and `parent` in O39 for the rows of the captured run is the stored id when it is printable and at most 80 characters, else `sha256:` and the first 16 hexadecimal characters of its digest (one stored id of 100 characters and one holding a tab among them); and every `span_id` of O40 for those rows names one of the row's span ids."""
    run = fx.captured_run["name"]
    planted = {(r["scenario"], r["seed"]): r for r in fx.rows(run)}
    long_ids = fx.added["scenes"]["long_span_ids"]
    seen = set()
    for row in _rows(api, run):
        stored = planted[(row["scenario"], row["seed"])]["spans"]
        body = api.get(f"/runs/{q(run)}/rows/{q(row['id'])}").must_be(200).json
        served = {(s["kind"], s["name"], s["start_ms"]): s for s in body["spans"]}
        assert len(served) == len(stored)
        for span in stored:
            got = served[(span["kind"], span["name"], span["start_ms"])]
            assert got["id"] == written_id(span["id"]), f"span {span['id']!r} is served as {got['id']!r}, not {written_id(span['id'])!r}"
            assert got["parent"] == (written_id(span["parent"]) if span["parent"] is not None else None), got
            seen.add(span["id"])
        ids = {s["id"] for s in body["spans"]}
        content = _content(api, run, row["id"]).must_be(200).json
        for item in content["items"]:
            assert item["span_id"] in ids, f"O40's `span_id` {item['span_id']!r} names no span of O39"
    assert set(long_ids) <= seen


def test_OT112_propose_job_serves_its_proposal(api, fx):
    """A propose job (O11) that ends `done` has `result.proposal` holding exactly the seven keys (`schema` `poisson.lab.proposal/1`, `system` the system's name, `text`, `blocks`, `recordable`, `keys`, `read`), and no answer of the job holds the key marker."""
    started = api.post(f"/systems/{q(fx.system)}/setup/proposals").must_be(202).json
    job = wait(api, started["name"])
    assert job["status"] == "done", job
    proposal = job["result"]["proposal"]
    assert set(proposal) == PROPOSAL_KEYS, f"the proposal's keys are {sorted(proposal)}, not {sorted(PROPOSAL_KEYS)} as a propose job's `result.proposal` holds"
    assert proposal["schema"] == "poisson.lab.proposal/1" and proposal["system"] == fx.system
    for path in (f"/jobs/{q(started['name'])}", "/jobs"):
        assert not holds(api.get(path).must_be(200).raw, fx.markers["key"])


def _not_ready(a: Api, fx: Any, reason: str) -> dict:
    made = make_plan(a, fx, "compare").must_be(201)
    p = made.json
    p["_exact_sweep"] = made.exact["sweep"]
    assert p["ready"] is False and isinstance(p["not_ready"], dict), p.get("not_ready")
    assert set(p["not_ready"]) >= {"reason", "sentence", "next"} and p["not_ready"]["reason"] == reason, p["not_ready"]
    jobs = names(a, "/jobs")
    refused = start(a, p["name"])
    assert refused.status >= 400 and refused.is_json, refused.raw[:200]
    assert names(a, "/jobs") == jobs and a.get(f"/jobs/{q(p['name'])}").status == 404
    return p


@pytest.mark.scene("setup_unaccepted")
def test_OT113_unaccepted_setup_is_not_ready_and_says_next(api, fx, contract_loader, tmp_path, sink):
    """On a setup file changed since it was accepted, O20 gives a plan that is not ready, `setup_unaccepted`, whose `next` is `poisson approve <the plan>`, and that still carries Prove's dry-run `sweep` document whole, `estimate_usd` and `episodes`; on a file with a problem the reason is `setup_invalid`; and O24 on either starts no job."""
    p = _not_ready(api, fx, "setup_unaccepted")
    assert p["not_ready"]["next"] == f"poisson approve {p['name']}", p["not_ready"]
    assert p["sweep"] is not None and same_document(p["_exact_sweep"], fx.sweep), "the plan does not carry Prove's dry-run document whole"
    assert p["estimate_usd"] is not None and p["episodes"] is not None, (p["estimate_usd"], p["episodes"])
    with _other("setup_invalid", contract_loader, tmp_path, sink) as (other, ofx, _):
        _not_ready(other, ofx, "setup_invalid")


def test_OT114_result_file_is_read_and_its_records_stand_apart(api, fx, backend):
    """O42 on each of the fixture's two `poisson.result_file/1` files starts an `import` job that ends `done` with its `result` naming the file's comparison; that comparison (O33) and its two runs (O30) carry `imported` (`sha256` the file's digest, `at`, `pr` the manifest's, `started_by`) and `started: null`; neither the comparison nor its runs are in O32, O29 or any part's `changes` in O18; and O40 for a row of the file that holds no text answers 404 `not_found`, `content_not_in_file`."""
    root, s = Path(need(backend, "root")), q(fx.system)
    files = fx.added["results"]
    made: dict[str, dict] = {}
    for which in ("with_text", "no_text"):
        entry = files[which]
        started = api.post("/imports", {"path": str(root / entry["path"])}).must_be(202).json
        assert started["kind"] == "import", started["kind"]
        job = wait(api, started["name"])
        assert job["status"] == "done", job
        assert job["result"] is not None and job["result"]["name"] == entry["comparison"], job["result"]
        comparison = api.get(f"/comparisons/{q(entry['comparison'])}").must_be(200).json
        records = [comparison] + [api.get(f"/runs/{q(entry['runs'][side])}").must_be(200).json for side in ("before", "after")]
        for record in records:
            imported = record.get("imported")
            assert isinstance(imported, dict) and set(imported) == {"sha256", "at", "pr", "started_by"}, \
                f"{record['name']} carries `imported` {imported!r}, not an object of exactly `sha256`, `at`, `pr` and `started_by`"
            assert imported["sha256"] == entry["sha256"] and imported["pr"] == entry["pr"], imported
            assert "started" in record and record["started"] is None, record.get("started")
        made[which] = entry
    listed = set(names(api, f"/systems/{s}/comparisons")) | set(names(api, f"/systems/{s}/runs"))
    changes = {c["name"] for group in fields(api.get(f"/systems/{s}/map").must_be(200).json, "changes") if isinstance(group, list)
               for c in group if isinstance(c, dict) and "name" in c}
    for entry in made.values():
        for name in [entry["comparison"], *entry["runs"].values()]:
            assert name not in listed, f"{name}, read from a result file, is listed by O32 or O29"
            assert name not in changes, f"{name}, read from a result file, is among O18's changes"
    bare = made["no_text"]
    row = bare["rows"]["after"][0]
    _content(api, bare["runs"]["after"], row).must_be_error(404, "not_found", "content_not_in_file")


def test_OT117_what_is_absent_is_not_found(api, fx, backend, contract_loader):
    """O31 for a system registered with no baseline, O9 for a system whose folder holds no `poisson.toml` (reason `no_setup`), and O36 asked for a scenario its run did not run each answer 404 `not_found`; and on the local server O33 for a comparison beyond the ten newest, by name, answers 404 `not_found`."""
    root = Path(need(backend, "root"))
    second = api.post("/systems", {"dir": str(root / "second")}).must_be(201).json["name"]
    api.get(f"/systems/{q(second)}/baseline").must_be_error(404, "not_found")
    bare = api.post("/systems", {"dir": str(root / fx.added["scenes"]["bare_folder"])}).must_be(201).json["name"]
    api.get(f"/systems/{q(bare)}/setup").must_be_error(404, "not_found", "no_setup")
    api.get(f"/runs/{q(fx.captured_run['name'])}/where", query={"scenario": NO_SUCH_SCENARIO}).must_be_error(404, "not_found")
    if contract_loader.kind == "local":
        older = fx.comparisons_newest_first[10:]
        assert older
        for c in older:
            api.get(f"/comparisons/{q(c['name'])}").must_be_error(404, "not_found")


@pytest.mark.scene("foreign_run")
def test_OT118_what_is_not_known_is_null(api, fx, tmp_path):
    """A run Prove's store holds that no plan of the lab made is listed in O29 with `role: null`, and O30 gives its `cost_usd` as `null`, Prove giving none; a system just registered, before any baseline, has `changed_parts: null`; and once its folder is gone it is listed in O6, and answered by O7, with `state: null` and `problem: "folder_missing"`."""
    foreign = fx.added["scenes"]["foreign_run"]
    runs = [r for r in api.items(f"/systems/{q(fx.system)}/runs") if foreign in [str(v) for v in walk_values(r.get("prove"))]]
    assert len(runs) == 1, f"O29 does not list the run Prove holds as {foreign}"
    assert "role" in runs[0] and runs[0]["role"] is None, f"a run the lab did not make has `role` {runs[0].get('role')!r}, not null"
    assert api.get(f"/runs/{q(runs[0]['name'])}").must_be(200).json["cost_usd"] is None
    folder = tmp_path / "gone"
    shutil.copytree(fx.folder / "second", folder)
    name = api.post("/systems", {"dir": str(folder)}).must_be(201).json["name"]
    made = api.get(f"/systems/{q(name)}").must_be(200).json
    assert "changed_parts" in made and made["changed_parts"] is None, f"`changed_parts` before a baseline is {made.get('changed_parts')!r}"
    shutil.rmtree(folder)
    listed = [s for s in api.items("/systems") if s["name"] == name]
    assert len(listed) == 1, f"a system whose folder is gone is not listed"
    for body in (listed[0], api.get(f"/systems/{q(name)}").must_be(200).json):
        assert body["state"] is None and body["problem"] == "folder_missing", (body.get("state"), body.get("problem"))


def walk_values(value: Any) -> list[Any]:
    return [v for _, v in walk(value)]


def test_OT119_unknown_scenario_answers_by_kind(api, fx):
    """A plan naming a scenario the setup does not declare answers 400 `bad_request`, `unknown_scenario`, and makes no plan: a `compare` plan and an `experiment` plan alike. (Named for the two answers it held until 1.2.7.)"""
    path = f"/systems/{q(fx.system)}/plans"
    before = names(api, path)
    make_plan(api, fx, "compare", scenarios=[NO_SUCH_SCENARIO]).must_be_error(400, "bad_request", "unknown_scenario")
    assert names(api, path) == before
    api.post(path, {**EXPERIMENT, "scenarios": [NO_SUCH_SCENARIO]}).must_be_error(400, "bad_request", "unknown_scenario")
    assert names(api, path) == before, "an experiment plan naming an unknown scenario was made"


# ---------------------------------------------------------------- OT125 to OT128, added at 1.2.13


@pytest.mark.scene("wording_api")
def test_OT125_api_wording_only_when_asked_and_kept(api, fx, backend):
    """With an API wording model, O41 without `ask` calls no model: `sentence` `null`, `offer` `{model, provider, about_usd}` (the scene's model, a money string for its priced row), `kept` false, and the tool's `lines`; from `mcp` it answers the lines alone, `sentence` and `offer` `null`, and `ask: true` from `mcp` calls no model; with `ask: true` the model is called once and its sentence answered, `kept` false; asked again, and asked without `ask`, the same sentence comes back `kept` with no further call, and `offer` `null`; `mcp` still gets the lines alone."""
    record = fx.comparison("model_swap")["name"]
    model = fx.added["scenes"]["wording_api"]
    said = " ".join(fx.plain(fx.manifest["script"]["wording"])[fx.flags["wording"]])

    def word(a: Api, **more: Any) -> dict:
        body = a.post("/wording", {"record": record, "part": support.WORDING_PART, **more}).must_be(200).json
        assert isinstance(body.get("lines"), list) and body["lines"], f"O41 carries no tool's lines: {body.get('lines')!r}"
        return body

    def calls() -> int:
        return len(need(backend, "wording_calls")())

    first = word(api)
    offer = first.get("offer")
    assert isinstance(offer, dict) and set(offer) == OFFER_KEYS, f"O41 without `ask` carries `offer` {offer!r}, not {sorted(OFFER_KEYS)}"
    assert first["sentence"] is None, f"O41 without `ask` answered a worded sentence: {first['sentence']!r}"
    assert first.get("kept") is False, first.get("kept")
    assert (offer["model"], offer["provider"]) == (model["model"], model["provider"]), offer
    assert isinstance(offer["about_usd"], str) and MONEY.match(offer["about_usd"]), f"`about_usd` is {offer['about_usd']!r}"
    assert calls() == 0, "O41 without `ask` called the wording model"
    mcp = api.with_(client="mcp")
    for more in ({}, {"ask": True}):
        body = word(mcp, **more)
        assert body["sentence"] is None and body.get("offer", "absent") is None, \
            f"O41 from `mcp` {more} answered `sentence` {body['sentence']!r}, `offer` {body.get('offer', 'absent')!r}"
    assert calls() == 0, "O41 from `mcp` with `ask` called the wording model"
    asked = word(api, ask=True)
    assert calls() == 1, f"O41 with `ask` made {calls()} calls of the wording model, not one"
    assert asked["sentence"] == said and asked["kept"] is False and asked["offer"] is None, \
        (asked["sentence"], asked["kept"], asked["offer"])
    for more in ({"ask": True}, {}):
        again = word(api, **more)
        assert (again["sentence"], again["kept"], again["offer"]) == (said, True, None), \
            f"O41 {more or 'without `ask`'} after a kept answer: {(again['sentence'], again['kept'], again['offer'])}"
    assert calls() == 1, "a kept answer was asked of the wording model again"
    body = word(mcp, ask=True)
    assert body["sentence"] is None and body["offer"] is None, "O41 from `mcp` answered the kept sentence"
    assert calls() == 1


@pytest.mark.scene("tool_hosts")
def test_OT126_plan_names_its_hosts_and_what_the_cap_counts(api, fx, contract_loader, tmp_path, sink):
    """A plan of a live run carries `hosts`, every `[[hosts]]` row of the setup file in its order as `{name, url, for}`, the address with no credential and no query, `for` `model` for the model's provider and `tool` for the agent's own hosts (one on this machine over plain http among them), in O20 and O22 alike; such a plan says "The cap counts model calls; your agent's own tool hosts are not counted.", and a plan with no tool host does not; and a row over plain http to a host that is not this machine is O10's problem "[[hosts]] {name}: plain http goes only to this machine; use https.", and a plan on that file is not ready, `setup_invalid`, and starts no job."""
    hosts = fx.added["scenes"]["tool_hosts"]
    made = plan(api, fx)
    assert made.get("hosts") == hosts, f"the plan's `hosts` is {made.get('hosts', 'absent')!r}, not {hosts!r}"
    assert api.get(f"/plans/{q(made['name'])}").must_be(200).json.get("hosts") == hosts
    assert holds(made, CAP_LINE), "a plan with a tool host does not say that the cap counts model calls alone"
    with _other("base", contract_loader, tmp_path, sink) as (base, bfx, _):
        alone = plan(base, bfx)
        assert alone.get("hosts") == [h for h in hosts if h["for"] == "model"], alone.get("hosts", "absent")
        assert not holds(alone, CAP_LINE), "a plan with no tool host says the tool hosts are not counted"
    with _other("plain_http_host", contract_loader, tmp_path, sink) as (other, ofx, _):
        line = PLAIN_HTTP_LINE.format(name=ofx.added["scenes"]["plain_http_host"])
        problems = other.post("/setup/check", {"system": ofx.system, "text": ofx.setup_text}).must_be(200).json["problems"]
        assert line in [p.get("sentence") for p in problems], f"O10 finds no plain-http problem: {problems}"
        _not_ready(other, ofx, "setup_invalid")


def test_OT127_action_holds_the_month_cap_and_starts_one_sweep(api, fx):
    """O24 from `action` with `month_cap_usd` below the plan's `cap_usd`, and with `"0"`, answers 409 `refused`, `over_month_cap`, and no job exists; with `month_cap_usd` equal to it, it starts (202); and while that job is queued or running, O24 from `action` for a second plan of the same system and commit answers 409 `refused`, `running`, with room under the month, and no job exists. The `slow` comparison is planned after a baseline of its scenario has run (`baseline_for`)."""
    baseline_for(api, fx, "slow")
    action = api.with_(client="action")
    path = f"/systems/{q(fx.system)}/plans"
    first = action.post(path, fx.plans["slow"]).must_be(201).json
    cap = Decimal(first["cap_usd"])
    jobs = names(api, "/jobs")
    for month in (f"{cap - Decimal('0.01'):.2f}", "0"):
        action.post(f"/plans/{q(first['name'])}/start", {"month_cap_usd": month}).must_be_error(409, "refused", "over_month_cap")
        assert names(api, "/jobs") == jobs, f"O24 over the month's cap ({month}) made a job"
    started = action.post(f"/plans/{q(first['name'])}/start", {"month_cap_usd": first["cap_usd"]}).must_be(202).json
    try:
        assert job_of(api, started["name"])["status"] in ("queued", "running")
        second = action.post(path, fx.plans["slow"]).must_be(201).json
        jobs = names(api, "/jobs")
        action.post(f"/plans/{q(second['name'])}/start", {"month_cap_usd": f"{cap * 3:.2f}"}).must_be_error(409, "refused", "running")
        assert names(api, "/jobs") == jobs and api.get(f"/jobs/{q(second['name'])}").status == 404, "a second sweep was started"
    finally:
        wait(api, started["name"])


def test_OT128_setup_changed_since_the_plan_starts_nothing(api, fx, backend):
    """A ready plan whose `poisson.toml` changed after it was made answers O24 with 409 `refused`, `setup_changed`, and the sentence "poisson.toml changed after this plan was made, so it is not the plan you approved. Plan again.", and no job exists."""
    made = plan(api, fx)
    assert made["ready"] is True, made.get("not_ready")
    with open(support.system_folder(backend) / "poisson.toml", "a", encoding="utf-8") as handle:
        handle.write("\n# a line added after the plan was made\n")
    jobs = names(api, "/jobs")
    refused = start(api, made["name"]).must_be_error(409, "refused", "setup_changed")
    assert refused.json["sentence"] == SETUP_CHANGED_LINE, refused.json["sentence"]
    assert names(api, "/jobs") == jobs and api.get(f"/jobs/{q(made['name'])}").status == 404
