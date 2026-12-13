"""Group O, the open calls contract 1.2 adds: OT115, OT116 and OT120 to OT124.

One shared test for each family of new calls; each module's own frozen tests hold the rest. A test
for a call a backend does not serve yet is not run there: each names the new calls it uses in
`needs`, read against `GET /contract`. OT116 runs everywhere: it holds what a backend
that serves none of them says.

The records these tests compare answers to are the fixture's 1.2 additions (`fixture_1_2/fixes.json`,
`experiments.json`, `production.json`, `versions.json`; FIXTURE.md, "Added at 1.2").
"""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
from typing import Any, Iterator

import pytest

from .. import calls
from .. import fixture as fixture_module
from ..fixture import Fixture
from ..loader import need
from ..plugin import TEST_INSTALL
from ..wire import ID, VERDICT_WORDS, Api, q, same_document
from .support import changes, snapshot, wait

NAME = "Sam Tester"
#: The two closed lists of a fix record.
FIX_VERDICTS = ("different", "no significant difference", "too small to tell")
FIX_DIRECTIONS = ("failed less in new", "failed more in new", "no direction")
#: The folders under a backend's root where the new calls' records are kept (`pins`, `production`,
#: `tags`), read in OT115 for "nothing is made". The fixture's own files of 1.2 are under `new_calls/`.
KEPT = ("pins/", "production/", "tags/")


def names_for(fx: Fixture) -> dict[str, str]:
    """A name for every braced part of a new call's path: the fixture's where it has one."""
    added = fx.added
    return {"system": fx.system, "fix": added["fixes"]["fixes"][-1]["name"], "experiment": added["experiments"]["experiments"][-1]["name"],
            "pin": f"{fx.system}-pin-1", "read": f"{fx.system}-read-1", "case": f"{fx.system}-case-1", "ref": "here",
            "tag": added["versions"]["tags"][0]["tag"], "board": added["versions"]["boards"][0]["name"]}


def newest(records: list[dict], n: int = 10) -> list[dict]:
    return sorted(records, key=lambda r: r["created_at"], reverse=True)[:n]


def kept(root: Path) -> dict[str, str]:
    """Every file under the root in the folders where the new calls keep what they make."""
    return {rel: d for rel, d in snapshot(root).items()
            if not rel.startswith("new_calls/") and any(k in "/" + rel for k in ("/" + k for k in KEPT))}


@contextlib.contextmanager
def other_install(contract_loader: Any, tmp_path: Path, sink: Any) -> Iterator[tuple[Api, Fixture]]:
    """A second backend over the same fixture, on another install (another `install` file and manifest id)."""
    folder = fixture_module.build("base", tmp_path / "fixture-other-install")
    other = "ins_" + "1" * 26
    (folder / "install").write_text(other + "\n", encoding="utf-8")
    manifest = json.loads((folder / "fixture.json").read_text(encoding="utf-8"))
    manifest["install"] = other
    (folder / "fixture.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    fx = Fixture(folder)
    env = {fx.environ_names["alerts"]: sink.url, fx.environ_names["names_key"]: fx.markers["names_key"],
           fx.environ_names["key"]: fx.markers["key"]}
    work = tmp_path / "backend-other-install"
    work.mkdir()
    b = contract_loader.start(fx.folder, work, env)
    try:
        yield Api(b.address, b.token, TEST_INSTALL), fx
    finally:
        b.close()


def read_of(api: Api, fx: Fixture, backend: Any, which: str) -> str:
    """A production read of one of the fixture's exports, made by O55 and waited for: its name."""
    spec = fx.added["production"]
    path = str(Path(need(backend, "root")) / spec["reads"][which])
    started = api.post(f"/systems/{q(fx.system)}/production", {"reader": spec["reader"], "paths": [path], "flags": spec["flags"]})
    assert started.must_be(202).json["kind"] == "production_read", f"O55 started a job of kind {started.json['kind']!r}"
    job = wait(api, started.json["name"])
    assert job["status"] == "done" and job["kind"] == "production_read", job
    assert job["result"]["kind"] == "production_read", job["result"]
    return job["result"]["name"]


# ---------------------------------------------------------------- OT115, OT116


@pytest.mark.needs("O52", "O54", "O55", "O56", "O58", "O63", "O64", "O65")
def test_OT115_mcp_client_refused_the_new_writes(api, fx, backend):
    """O54, O55, O64 and O65 from `mcp`, each with a body that would fail to parse, answer 403 `not_allowed`; O58 with `keep_customer_text: true` from `mcp` answers 403 `not_allowed` on a read a `cli` call made; after them the pins, the reads, the tags and the jobs are as before, and no file under the root's pins, production or tags folders was made or changed."""
    s = q(fx.system)
    read = read_of(api, fx, backend, "with_failures")
    conversation = api.get(f"/production/{q(read)}").must_be(200).json["failures"][0]["n"]
    root = Path(need(backend, "root"))
    state = lambda: (api.items(f"/systems/{s}/pins"), api.items(f"/systems/{s}/production"), api.items(f"/systems/{s}/tags"),
                     [j["name"] for j in api.items("/jobs")])
    before, files = state(), kept(root)
    tag = fx.added["versions"]["tags"][0]["tag"]
    for method, path in (("POST", f"/pins/{q(fx.system)}-pin-1/verify"), ("POST", f"/systems/{s}/production"),
                         ("PUT", f"/systems/{s}/tags/pct-mcp-tag"), ("DELETE", f"/systems/{s}/tags/{q(tag)}")):
        reply = api.call(method, path, body=b"{this is not json", client="mcp")
        assert reply.is_error(403, "not_allowed"), f"{method} {path} from mcp answered {reply.status}: {reply.raw[:200]!r}"
        reply.must_be_error(403, "not_allowed")
    api.post(f"/production/{q(read)}/cases", {"conversation": conversation, "keep_customer_text": True},
             client="mcp").must_be_error(403, "not_allowed")
    assert state() == before, "a call refused to the mcp client made or changed a pin, a read, a tag or a job"
    assert changes(files, kept(root)) == [], f"a call refused to the mcp client wrote {changes(files, kept(root))}"


def test_OT116_new_calls_listed_and_unserved_ones_not_in_this_version(api, fx, contract_document):
    """`GET /contract` lists each of O47 to O67 by its method and path, `kind` `open` and `served` true or false; and each one it says is not served answers 404 `not_in_this_version`."""
    listed: dict[str, list[dict]] = {}
    for entry in contract_document["calls"]:
        listed.setdefault(entry["id"], []).append(entry)
    names = {k: q(v) for k, v in names_for(fx).items()}
    for call in calls.NEW_OPEN:
        entries = [e for e in listed.get(call.id, []) if e.get("method") == call.method and e.get("path") == call.path]
        assert entries, f"GET /contract does not list {call.id} {call.method} {call.path}"
        for entry in entries:
            assert entry["kind"] == "open" and isinstance(entry["served"], bool), entry
        if not entries[0]["served"]:
            kw = {"json_body": {}} if call.method in ("POST", "PUT") else {}
            reply = api.call(call.method, call.fill(names), **kw)
            assert reply.is_error(404, "not_in_this_version"), \
                f"{call.id}, said not served, answered {reply.status}: {reply.raw[:200]!r}"
            reply.must_be_error(404, "not_in_this_version")


# ---------------------------------------------------------------- OT120: fixes


@pytest.mark.needs("O47", "O48")
def test_OT120_fixes_listed_and_read(api, fx):
    """O47 lists the fixture's 10 newest fix records of 11, newest first; O48 for each answers `poisson.api.fix/1` whose `trace` is the fixture's Trace document byte for byte; for a `poisson-trace.fix-check/2` document `verdict` and `direction` equal that document's, and for a `/1` document they are `null` and `not_read` is `{reason: schema, found}`."""
    fixes = fx.added["fixes"]["fixes"]
    assert len(fixes) == 11
    want = newest(fixes)
    listed = api.items(f"/systems/{q(fx.system)}/fixes")
    assert [i["name"] for i in listed] == [f["name"] for f in want], "O47 is not the 10 newest fixes, newest first"
    seen = set()
    for f in want:
        reply = api.get(f"/fixes/{q(f['name'])}").must_be(200)
        body, doc = reply.json, fx.doc(f["trace"])
        assert reply.first_key == "schema" and body["schema"] == "poisson.api.fix/1" and body["name"] == f["name"]
        assert ID.match(body["id"]) and body["id"].startswith("fix_"), body["id"]
        assert same_document(reply.exact["trace"], doc), f"{f['name']}: `trace` is not the fixture's Trace document unchanged"
        if doc["schema"] == "poisson-trace.fix-check/2":
            assert doc["verdict"] in FIX_VERDICTS and doc["direction"] in FIX_DIRECTIONS
            assert (body["verdict"], body["direction"]) == (doc["verdict"], doc["direction"]), f["name"]
            assert body["not_read"] is None, f["name"]
            seen.add("read")
        else:
            assert body["verdict"] is None and body["direction"] is None, f["name"]
            assert body["not_read"] == {"reason": "schema", "found": doc["schema"]}, body["not_read"]
            seen.add("not_read")
        assert api.get(f"/fixes/{q(body['id'])}").must_be(200).json == body
    assert seen == {"read", "not_read"}


# ---------------------------------------------------------------- OT121: experiments


@pytest.mark.needs("O49", "O50")
def test_OT121_experiments_listed_and_read(api, fx):
    """O49 lists the fixture's experiments newest first; O50 for each answers `poisson.api.experiment/1` whose `prove` is the fixture's Prove `diff/1` byte for byte, and whose `verdict` is that document's when it is one of the eight words and `null` when it is not; and no experiment's name is among O32's comparisons."""
    experiments = fx.added["experiments"]["experiments"]
    listed = api.items(f"/systems/{q(fx.system)}/experiments")
    assert [i["name"] for i in listed] == [e["name"] for e in newest(experiments)]
    words = set()
    for e in experiments:
        reply = api.get(f"/experiments/{q(e['name'])}").must_be(200)
        body, doc = reply.json, fx.doc(e["diff"])
        assert reply.first_key == "schema" and body["schema"] == "poisson.api.experiment/1" and body["name"] == e["name"]
        assert body["id"].startswith("exp_"), body["id"]
        assert same_document(reply.exact["prove"], doc), f"{e['name']}: `prove` is not the fixture's diff document unchanged"
        assert body["verdict"] is None or body["verdict"] in VERDICT_WORDS, body["verdict"]
        expected = doc["verdict"] if doc["verdict"] in VERDICT_WORDS else None
        assert body["verdict"] == expected, f"{e['name']}: `verdict` is {body['verdict']!r}, the document says {doc['verdict']!r}"
        words.add(expected is None)
    assert words == {True, False}, "the fixture's experiments hold a read word and one outside the eight"
    compared = {c["name"] for c in api.items(f"/systems/{q(fx.system)}/comparisons")}
    assert not compared & {e["name"] for e in experiments}, "an experiment is listed among the comparisons"


# ---------------------------------------------------------------- OT122: pins


@pytest.mark.needs("O51", "O52", "O53", "O54")
def test_OT122_pins_made_listed_read_and_verified(api, fx, backend):
    """O51 from a fix's recording answers 201 with `poisson.api.pin/1` and writes only under that pin's folder in the lab's pins folder, nothing in the system's folder; each of its four refusals answers 409 `refused` with its word (`no_recording`, `not_resolved_here`, `decided_by_model`, `tape_damaged`) and writes nothing; O52 lists the pin with its scenario, seed and source; O53 by name and by id answers it; O54 answers 202 with a `pin_check` job whose record, once ended, carries `check` naming the pin."""
    spec, s = fx.added["fixes"]["pins"], q(fx.system)
    root = Path(need(backend, "root"))
    path = f"/systems/{s}/pins"
    before = snapshot(root)
    for reason, which in spec["refusals"].items():
        api.post(path, {"from": spec["from"], **which, "to": spec["to"]}).must_be_error(409, "refused", reason)
    assert changes(before, snapshot(root)) == [], f"a refused pin wrote {changes(before, snapshot(root))}"
    reply = api.post(path, {"from": spec["from"], **spec["good"], "to": spec["to"]}).must_be(201)
    pin = reply.json
    assert reply.first_key == "schema" and pin["schema"] == "poisson.api.pin/1" and pin["id"].startswith("pin_")
    for key in ("system", "pin", "folder", "to", "copy", "verify_with", "in_repo", "verified"):
        assert key in pin, f"the pin record lacks `{key}`"
    name = pin["name"]
    assert pin["pin"]["scenario"] == spec["good"]["scenario"] and pin["pin"]["seed"] == spec["good"]["seed"], pin["pin"]
    assert pin["in_repo"] in (True, False, None)
    written = changes(before, snapshot(root))
    assert written, "O51 wrote no file"
    stray = [rel for rel in written if f"/pins/{name}/" not in "/" + rel or rel.startswith("repo/")]
    assert not stray, f"O51 wrote outside the pin's folder: {stray}"
    assert f"pins/{name}" in pin["folder"]
    listed = {i["name"]: i for i in api.items(path)}
    assert name in listed, "O52 does not list the pin"
    item = listed[name]
    for key in ("name", "scenario", "seed", "source", "made_at", "to", "in_repo", "verified"):
        assert key in item, f"O52's item lacks `{key}`"
    assert (item["scenario"], item["seed"], item["source"]) == (spec["good"]["scenario"], spec["good"]["seed"], spec["from"])
    assert api.get(f"/pins/{q(name)}").must_be(200).json == pin
    assert api.get(f"/pins/{q(pin['id'])}").must_be(200).json == pin
    started = api.post(f"/pins/{q(name)}/verify", {"path": spec["to"]}).must_be(202).json
    assert started["kind"] == "pin_check", started["kind"]
    ended = wait(api, started["name"])
    check = ended.get("check")
    assert isinstance(check, dict), f"the pin_check job's record carries no `check`: {sorted(ended)}"
    assert set(check) == {"pin", "lead", "here", "before", "not_run"}, sorted(check)
    assert check["pin"] == name


# ---------------------------------------------------------------- OT123: production reads and cases


@pytest.mark.needs("O55", "O56", "O57", "O58", "O59")
def test_OT123_production_reads_and_cases(api, fx, backend):
    """O55 answers 202 with a `production_read` job whose result names the read; O56 lists it with `reader`, `conversations` and `did_not_resolve`; O57 answers `poisson.api.production_read/1` whose `failures` are the export's conversations that did not resolve, each `{n, started, ended, steps, tool_calls, kind, case}`; a read whose conversations all resolved answers O57 409 `refused`, `no_failures`; O58 answers 201 with `poisson.api.production_case/1` and O59 reads it; and no body or job log line of any of them holds the planted customer text or email address."""
    spec, s = fx.added["production"], q(fx.system)
    read = read_of(api, fx, backend, "with_failures")
    listed = {i["name"]: i for i in api.items(f"/systems/{s}/production")}
    assert read in listed, "O56 does not list the read"
    for key in ("name", "reader", "made_at", "conversations", "did_not_resolve"):
        assert key in listed[read], f"O56's item lacks `{key}`"
    assert listed[read]["did_not_resolve"] == len(spec["missed"])
    reply = api.get(f"/production/{q(read)}").must_be(200)
    body = reply.json
    assert reply.first_key == "schema" and body["schema"] == "poisson.api.production_read/1" and body["id"].startswith("prd_")
    failures = body["failures"]
    assert sorted(f["n"] for f in failures) == sorted(spec["missed"]), [f["n"] for f in failures]
    for f in failures:
        assert set(f) == {"n", "started", "ended", "steps", "tool_calls", "kind", "case"}, sorted(f)
    none = read_of(api, fx, backend, "none")
    api.get(f"/production/{q(none)}").must_be_error(409, "refused", "no_failures")
    made = api.post(f"/production/{q(read)}/cases", {"conversation": failures[0]["n"], "keep_customer_text": False}).must_be(201)
    case = made.json
    assert made.first_key == "schema" and case["schema"] == "poisson.api.production_case/1" and case["id"].startswith("pcs_")
    for key in ("case", "script", "removed"):
        assert key in case, f"the case record lacks `{key}`"
    assert api.get(f"/production-cases/{q(case['name'])}").must_be(200).json == case
    for job in api.items("/jobs"):
        api.pages(f"/jobs/{q(job['name'])}/log")
    for reply in api.seen:
        for marker in spec["customer_text"]:
            assert marker.encode() not in reply.raw, f"{reply} holds the planted customer text {marker!r}"


# ---------------------------------------------------------------- OT124: agent versions, tags, boards


@pytest.mark.needs("O60", "O61", "O62", "O63", "O64", "O65", "O66", "O67")
def test_OT124_agent_versions_tags_and_boards(api, fx, contract_loader, tmp_path, sink):
    """O60 lists the fixture's agent versions; O61 answers `poisson.api.agent_version_here/1` for the folder as it stands; O62 answers `poisson.api.agent_version/1` by short, by tag and by id, with the fixture's digest, and the same id from a backend of another install; O63 lists the tags; O64 makes a tag (201), leaves it (200), refuses moving it without `move` (409 `tag_taken`) and moves it with `move` (200, `moved_at` set); O65 removes it (200) and O63 no longer lists it; an eleventh tag answers 409 `refused`, `too_many_tags`; O66 lists the fixture's board and O67 answers it by name and by id."""
    s, spec = q(fx.system), fx.added["versions"]
    versions = spec["versions"]
    listed = api.items(f"/systems/{s}/agent-versions")
    assert {i["digest"] for i in listed} == {v["digest"] for v in versions}
    here = api.get(f"/systems/{s}/agent-version").must_be(200)
    assert here.first_key == "schema" and here.json["schema"] == "poisson.api.agent_version_here/1"
    for key in ("system", "identity", "digest", "short", "commit", "agent_version", "not_versioned"):
        assert key in here.json, f"O61 lacks `{key}`"
    assert here.json["digest"] == versions[spec["here"]]["digest"]
    ids = []
    for v in versions:
        reply = api.get(f"/systems/{s}/agent-versions/{v['digest'][:8]}").must_be(200)
        record = reply.json
        assert reply.first_key == "schema" and record["schema"] == "poisson.api.agent_version/1"
        assert record["digest"] == v["digest"] and record["id"].startswith("agv_") and ID.match(record["id"])
        assert api.get(f"/systems/{s}/agent-versions/{q(record['id'])}").must_be(200).json["digest"] == v["digest"]
        ids.append(record["id"])
    first_tag = spec["tags"][0]
    assert api.get(f"/systems/{s}/agent-versions/{q(first_tag['tag'])}").must_be(200).json["id"] == ids[first_tag["version"]]
    with other_install(contract_loader, tmp_path, sink) as (other, ofx):
        assert other.get("/whoami").must_be(200)
        for v, id in zip(versions, ids):
            theirs = other.get(f"/systems/{q(ofx.system)}/agent-versions/{v['digest'][:8]}").must_be(200).json
            assert theirs["id"] == id, f"the agent version {v['digest'][:8]} has id {theirs['id']} on another install, {id} here"
    tags = lambda: {t["tag"]: t for t in api.items(f"/systems/{s}/tags")}
    assert first_tag["tag"] in tags()
    path = f"/systems/{s}/tags/pct-new"
    short = [v["digest"][:8] for v in versions]
    made = api.put(path, {"agent_version": short[0], "move": False, "by": NAME}).must_be(201).json
    assert made["schema"] == "poisson.api.tag/1" and made["agent_version"]["id"] == ids[0]
    again = api.put(path, {"agent_version": short[0], "move": False, "by": NAME}).must_be(200).json
    assert again["id"] == made["id"] and again["agent_version"]["id"] == ids[0]
    api.put(path, {"agent_version": short[1], "move": False, "by": NAME}).must_be_error(409, "refused", "tag_taken")
    assert tags()["pct-new"]["agent_version"]["id"] == ids[0], "a tag refused its move was moved"
    moved = api.put(path, {"agent_version": short[1], "move": True, "by": NAME}).must_be(200).json
    assert moved["agent_version"]["id"] == ids[1] and moved["moved_at"] is not None and moved["id"] == made["id"]
    api.delete(path).must_be(200)
    assert "pct-new" not in tags(), "O65 answered and O63 still lists the tag"
    n = len(tags())
    for i in range(n, spec["most_tags"]):
        api.put(f"/systems/{s}/tags/pct-{i}", {"agent_version": short[0], "move": False, "by": NAME}).must_be(201)
    assert len(tags()) == spec["most_tags"]
    api.put(f"/systems/{s}/tags/pct-eleventh", {"agent_version": short[0], "move": False, "by": NAME}).must_be_error(409, "refused", "too_many_tags")
    assert "pct-eleventh" not in tags()
    board = spec["boards"][0]["name"]
    assert board in [b["name"] for b in api.items(f"/systems/{s}/boards")]
    reply = api.get(f"/boards/{q(board)}").must_be(200)
    assert reply.first_key == "schema" and reply.json["schema"] == "poisson.api.board/1" and reply.json["id"].startswith("brd_")
    assert api.get(f"/boards/{q(reply.json['id'])}").must_be(200).json == reply.json
