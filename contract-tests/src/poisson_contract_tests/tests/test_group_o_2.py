"""Group O, the open part: OT47 to OT92 (contract 1.1)."""

from __future__ import annotations

import contextlib
import difflib
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

from .. import calls
from .. import fixture as fixture_module
from ..fixture import Fixture
from ..loader import need
from ..plugin import TEST_INSTALL, needs_a_checkout
from ..wire import (MONEY, UTC, VERDICT_WORDS, Api, Num, documents, fields, holds, q, same_document, send,
                    strings, walk)
from . import at_cloud, support
from .support import (Session, bare, changes, downstream_commands, fixture_files, make_plan, names, names_field, passed,
                      passed_instant, passed_path, plan, run_to_end, snapshot, start, wait)

# GAPS.md, B6: O36 says a run with no captured steps answers "the setting that turns capture on"; its key is not named.
CAPTURE_SETTING_KEY = "setting"
# GAPS.md, B7: O13 answers "the changes applied without asking since the last look"; that list's key is not named.
APPLIED_KEY = "applied"
# GAPS.md, B8: how a downstream answer is named to O43 (`/results/{record}/preview`); a downstream record's name is null.
# The tests use the `id` of O19's answer.
DOWNSTREAM_RECORD_KEY = "id"
# GAPS.md, B9: O45's answer is "a one-time code for the dashboard's link"; neither its keys nor the link's shape is named.
# The tests read the link from this key and open it with a plain GET; an opened session is a `Set-Cookie`.
CODE_LINK_KEY = "url"
# GAPS.md, B9: O45's success code (a code is made, but is not a record). The tests hold 201 (`support.CODE_STATUS`).
CODE_STATUS = support.CODE_STATUS
# GAPS.md, B29: the key and the form of a pending change's hunk in O13 ("each a hunk, its evidence, and
# `alters`"). Chosen: `hunk`, text in unified diff form: a line added starts `+`, a line removed `-`.
HUNK_KEY = "hunk"
#: The open calls whose `POST` makes a record (a system, a plan, a job), and so needs `X-Poisson-Install`.
CREATING = ("O8", "O11", "O20", "O23", "O24", "O42")

NAME = "Sam Tester"

#: The contract's table of result record fields as an allowlist. A dict is an object (or a list of them) whose keys are named;
#: None is a value, or a document or map carried whole.
ROW = {
    "row": None, "config_hash": None, "config": None, "replicate_index": None, "seed": None, "outcome": None,
    "t": None, "horizon": None, "tools_called": None, "span_kinds": None, "rule": None, "error_type": None,
    "cost_usd": None, "calls": {"tool": None, "status": None, "duration_bucket": None},
    "tokens": {"input": None, "output": None},
    "condition": {"name": None, "changes": {"surface": None, "tool": None, "fault": None, "call": None,
                                           "applied": None, "applied_call": None}},
    "failure": {"kind": None, "signals": {"gave_up": None, "retry_storm": None, "over_budget": None}},
    "selection": {"strategy": None, "probability": None},
}
RESULT = {
    "schema": None, "id": None, "kind": None, "name": None, "install": None, "created_at": None, "tool_names": None,
    "versions": {"lab": None, "prove": None, "trace": None, "runtime": None, "change_library": None},
    "system": {"slug": None, "framework": None, "commit": None, "branch": None, "dirty": None, "id": None,
               "version": None, "parent": None, "version_source": None},
    "job": {"name": None, "kind": None, "status": None, "stop_reason": None, "elapsed_s": None, "spent_usd": None},
    "runs": {
        "name": None, "role": None, "mode": None, "model": None, "pinned_date": None, "started_by": None,
        "hunt": {"stage": None},
        "manifest": {"t_unit": None, "status": None, "poisson_prove_version": None, "axis_types": None,
                     "declared": {"outcomes": None, "steps": None, "gates": None}},
        "tally": {"rows": None, "with_outcome": None, "no_outcome": None, "timed_out": None, "infra": None, "other": None},
        "capture": {"active": None, "reason": None, "instrument": None, "instrumented": None},
        "rows": ROW, "where": None, "where_not_read": {"reason": None, "found": None},
    },
    "comparison": {
        "arm": None, "x": None, "method": None, "prove_version": None, "events": None,
        "arm_detail": {"mode": None, "digest": None, "ollama": None, "commit": None, "env_rebuilt": None,
                       "recording": None, "model": None, "ref": None, "model_map": None},
        "prove": None, "verdict": None, "sentence": None, "not_read": {"reason": None, "found": None},
        "stopped": None, "trace_compare": None, "trace_compare_not_read": {"reason": None, "found": None},
    },
    "setup": {"schema": None, "entry": {"kind": None, "input_kind": None, "result_kind": None},
              "model": {"client": None, "requested": None}, "capture": {"instrument": None},
              "outcomes": {"success": None, "failure": None, "default": None}, "rules": {"outcome": None, "when": None},
              "axes": None, "sweep": {"t_unit": None, "horizon": None, "replicates": None}, "scenario_ids": None},
    "receipt": None,
    "pr": {"number": None, "branch": None, "commit": None, "base_branch": None, "base_commit": None, "url": None},
    "consent": {"schema": None, "install": None, "system_ids": None, "switch": None, "value": None, "at": None,
                "format": None, "by": None},
}
DOWNSTREAM_KEYS = {"schema", "id", "kind", "name", "install", "created_at", "receipt"}
#: Why a run's `where` is `null`, as `runs[].where_not_read.reason` says it (since 1.2.7, and
#: `not_captured` since 1.2.11: the run has failures of the setup and no captured steps, so Trace has nothing to read).
WHERE_NOT_READ = ("no_failures", "not_captured", "keyed", "trace_refused", "tool_too_new", "schema")
#: Why `comparison.trace_compare` is `null`: the same reasons, and `not_asked`.
TRACE_COMPARE_NOT_READ = (*WHERE_NOT_READ, "not_asked")


def _says_why_null(owner: dict, field: str, why_field: str, reasons: tuple[str, ...], where: str) -> None:
    """Where a record says why `field` is null, `why_field` is null beside a document and `{reason, found}` with
    one of `reasons` beside a null. The two fields are optional: a record without `why_field` says nothing."""
    if why_field not in owner:
        return
    why = owner[why_field]
    if owner.get(field) is not None:
        assert why is None, f"{where}: `{why_field}` is {why!r} beside a `{field}` document"
        return
    assert isinstance(why, dict) and set(why) == {"reason", "found"}, f"{where}: `{why_field}` is {why!r}, not `{{reason, found}}`"
    assert why["reason"] in reasons, f"{where}: `{why_field}.reason` {why['reason']!r} is none of {reasons}"


def _unnamed(value: Any, spec: Any, path: str = "") -> list[str]:
    """Every key in `value` that the allowlist `spec` does not name."""
    if spec is None or value is None:
        return []
    if isinstance(value, list):
        return [x for i, v in enumerate(value) for x in _unnamed(v, spec, f"{path}[{i}]")]
    if not isinstance(value, dict):
        return []
    out = []
    for k, v in value.items():
        if k not in spec:
            out.append(f"{path}.{k}")
        else:
            out.extend(_unnamed(v, spec[k], f"{path}.{k}"))
    return out


def _field_names(spec: dict) -> set[str]:
    out: set[str] = set()
    for k, v in spec.items():
        out.add(k)
        if isinstance(v, dict):
            out |= _field_names(v)
    return out


@contextlib.contextmanager
def _other(scene: str, contract_loader: Any, tmp_path: Path, sink: Any,
           mutate: Callable[[Path], None] | None = None, tag: str = "") -> Iterator[tuple[Api, Fixture, Any]]:
    """A second backend, loaded with another scene of the fixture (or a changed copy of it)."""
    folder = fixture_module.build(scene, tmp_path / f"fixture-{scene}{tag}")
    if mutate:
        mutate(folder)
    fx = Fixture(folder)
    env = {fx.environ_names["alerts"]: sink.url, fx.environ_names["names_key"]: fx.markers["names_key"]}
    if fx.flags.get("key", True):
        env[fx.environ_names["key"]] = fx.markers["key"]
    work = tmp_path / f"backend-{scene}{tag}"
    work.mkdir()
    b = contract_loader.start(fx.folder, work, env)
    try:
        api = Api(b.address, b.token, TEST_INSTALL)
        needs_a_checkout(api.get("/contract", token=None).must_be(200).json)
        yield api, fx, b
    finally:
        b.close()


def _rows(api: Api, run: str, scenario: str | None = None) -> list[dict]:
    return api.items(f"/runs/{q(run)}/rows", query={"scenario": scenario} if scenario else None)


def _rows_by_seed(api: Api, fx: Fixture, run: str) -> dict[tuple[str, int], dict]:
    return {(sc, r["seed"]): r for sc in fx.scenarios for r in _rows(api, run, sc)}


def _content(api: Api, run: str, row: str, **kw: Any):
    kw.setdefault("headers", {"X-Poisson-Content": "yes"})
    return api.get(f"/runs/{q(run)}/rows/{q(row)}/content", **kw)


#: The one `client` key a result record holds, the setup's model client. Not a client word (OT92).
SETUP_MODEL_CLIENT = ("setup", "model", "client")


def _preview(api: Api, record: str):
    return api.get(f"/results/{q(record)}/preview")


def _downstream(api: Api, fx: Fixture, case: str = "node", **more: Any):
    return api.post(f"/systems/{q(fx.system)}/downstream", {**fx.downstream(case)["request"], **more})


def _send(api: Api, fx: Fixture, **body: Any):
    full = {"send": True, "tool_names": "clear", "key_env": None, "by": NAME, **body}
    return api.put(f"/systems/{q(fx.system)}/send", full)


def _nodes(body: Any, fx: Fixture) -> dict[str, dict]:
    """O18's per-node objects (those holding `commits` and `changes`), by the id of the node of
    the change library's map each belongs to. An object is placed by its key, or by a text it
    holds that is a node's id."""
    ids = {n["id"] for n in fx.plain(fx.manifest["upstream"]["map"])["nodes"]}
    out = {}
    for path, v in walk(body):
        if isinstance(v, dict) and "commits" in v and "changes" in v:
            hints = [path[-1]] if path else []
            hints += [x for x in v.values() if isinstance(x, str)]
            node = next((h for h in hints if h in ids), None)
            if node:
                out[node] = v
    return out


def _parts(body: Any, fx: Fixture) -> dict[str, dict]:
    """O18's objects for the parts the setup declares, by the part's name."""
    nodes = _nodes(body, fx)
    return {name: nodes[part["node"]] for name, part in fx.parts.items() if part["node"] in nodes}


def _numbers_outside_tools(tree: Any, tool_documents: list[Any]) -> list[tuple[tuple, str]]:
    """Every number in the answer that is not inside a tool's own document."""
    out = []

    def go(v: Any, path: tuple) -> None:
        if isinstance(v, dict):
            if any(same_document(v, d) for d in tool_documents):
                return
            schema = v.get("schema")
            if isinstance(schema, str) and not schema.startswith("poisson.api."):
                return
            for k, x in v.items():
                go(x, path + (k,))
        elif isinstance(v, list):
            for i, x in enumerate(v):
                go(x, path + (i,))
        elif isinstance(v, Num):
            out.append((path, str(v)))

    go(tree, ())
    return out


def _is_prove_runs_entry(v: Any, path: tuple) -> bool:
    """Prove's `runs` entry, carried whole in a run's `prove`: a tool's document though it has
    no `schema`, whether the run is the fixture's or one the backend made while the test ran (since
    1.2.2). It is known by where it is, the value of a
    `prove` key, and by Prove's own key for it, `run_id`."""
    return bool(path) and path[-1] == "prove" and isinstance(v.get("run_id"), str)


def _own_money(tree: Any, fx: Fixture) -> list[tuple[tuple, Any]]:
    """Every `_usd` field of the backend's own, leaving out those inside a tool's document."""
    entries = fx.doc(fx.manifest["prove"]["documents"]["runs"])["runs"]
    out = []

    def go(v: Any, path: tuple) -> None:
        if isinstance(v, dict):
            schema = v.get("schema")
            if isinstance(schema, str) and not schema.startswith("poisson.api."):
                return
            if any(same_document(v, e) for e in entries) or _is_prove_runs_entry(v, path):
                return
            for k, x in v.items():
                if str(k).endswith("_usd"):
                    out.append((path + (k,), x))
                go(x, path + (k,))
        elif isinstance(v, list):
            for i, x in enumerate(v):
                go(x, path + (i,))

    go(tree, ())
    return out


def _open(url: str) -> bool:
    """Open the dashboard's link: true when it gives a session cookie."""
    reply = send("GET", url, {}, None)
    return reply.status < 400 and reply.header("set-cookie") is not None


# ---------------------------------------------------------------- OT47 to OT53


def test_OT47_no_capture_is_said_not_drawn(api, fx):
    """O36 for a run with no captured steps answers `captured: false` and the setting that turns capture on, with no Trace document and no curve."""
    reply = api.get(f"/runs/{q(fx.uncaptured_run['name'])}/where").must_be(200)
    body = reply.json
    assert body["captured"] is False
    assert isinstance(body.get(CAPTURE_SETTING_KEY), str) and body[CAPTURE_SETTING_KEY]
    assert fields(body, "curve") == []
    assert documents(body, prefix="poisson-trace.") == []


def test_OT48_rows_hold_no_content(api, fx):
    """No page of O38 and no O39 answer for any row of the captured run holds the planted prompt or output marker."""
    run = fx.captured_run["name"]
    pages = api.pages(f"/runs/{q(run)}/rows")
    rows = [item for page in pages for item in page["items"]]
    assert len(rows) == len(fx.rows(run))
    bodies = [json.dumps(p) for p in pages]
    bodies += [api.get(f"/runs/{q(run)}/rows/{q(r['id'])}").must_be(200).text for r in rows]
    for text in bodies:
        assert not holds(text, fx.markers["prompt"]) and not holds(text, fx.markers["output"])


def test_OT49_content_needs_the_header_every_call(api, fx):
    """O40 without `X-Poisson-Content: yes` answers 403 `not_allowed`, before and right after a call that had the header and answered 200."""
    run = fx.captured_run["name"]
    row = _rows(api, run)[0]["id"]
    _content(api, run, row, headers={}).must_be_error(403, "not_allowed")
    _content(api, run, row).must_be(200)
    _content(api, run, row, headers={}).must_be_error(403, "not_allowed")
    _content(api, run, row, headers={"X-Poisson-Content": "no"}).must_be_error(403, "not_allowed")


def test_OT50_content_is_wrapped_and_cut(api, fx):
    """Every content string of O40 is `{untrusted: true, text, truncated}` no longer than `max_bytes` (4,000 by default); a string given whole says `truncated: false` and one that was cut says `true`, at every limit; and `max_bytes` over 20,000 is refused."""
    run = fx.captured_run["name"]
    served = _rows(api, run)[0]
    row = served["id"]
    planted = next(r for r in fx.rows(run) if (r["scenario"], r["seed"]) == (served["scenario"], served["seed"]))["content"]
    asked_for = planted["prompts"] + planted["outputs"]
    originals = [t for t in asked_for + [planted["error_message"]] if t]
    assert any(len(t.encode()) > 100 for t in asked_for) and any(len(t.encode()) <= 100 for t in asked_for)
    for max_bytes, limit in ((None, 4000), (100, 100), (20000, 20000)):
        reply = _content(api, run, row, query={"max_bytes": max_bytes}).must_be(200)
        body = reply.json
        wrapped = [v for _, v in walk(body) if isinstance(v, dict) and "untrusted" in v]
        assert wrapped, "O40 answered no content string"
        for w in wrapped:
            assert set(w) == {"untrusted", "text", "truncated"} and w["untrusted"] is True
            assert isinstance(w["text"], str) and isinstance(w["truncated"], bool)
            assert len(w["text"].encode("utf-8")) <= limit
            assert w["truncated"] is (w["text"] not in originals), \
                f"at max_bytes {limit}, `truncated` is {w['truncated']} for a string that was {'given whole' if w['text'] in originals else 'cut'}"
        for t in asked_for:
            if len(t.encode("utf-8")) <= limit:
                assert t in [w["text"] for w in wrapped], f"a string of {len(t.encode())} bytes was not given whole at max_bytes {limit}"
        for path, v in walk(body):
            if isinstance(v, str) and (fx.markers["prompt"] in v or fx.markers["output"] in v):
                assert path[-1] == "text", f"content outside a wrapper at {path}"
        assert holds(body, fx.markers["prompt"]) and holds(body, fx.markers["output"])
        if limit == 100:
            assert any(w["truncated"] for w in wrapped)
    refused = _content(api, run, row, query={"max_bytes": 20001})
    assert refused.status >= 400 and refused.json["schema"] == "poisson.api.error/1"
    assert not holds(refused.raw, fx.markers["prompt"]) and not holds(refused.raw, fx.markers["output"])


@pytest.mark.scene("setup_pending")
def test_OT51_no_key_in_any_response(api, fx, backend):
    """Across one request of every open call, with the key planted in the process's variables, `.env` and the keychain stand-in, no body, header or job log line holds the key marker. Since 1.2.3, the `Session`'s `slow` comparison is planned after a baseline of its scenario has run (`Session`, `baseline_for`), so it covers only scenarios its baseline ran."""
    session = Session(api, fx, backend).run()
    for name in {session.names["job"]} | set(names(api, "/jobs")):
        api.pages(f"/jobs/{q(name)}/log")
    marker = fx.markers["key"]
    assert len(api.seen) > len(calls.OPEN)
    for reply in api.seen:
        assert not holds(reply.raw, marker), f"{reply!r} holds the key in its body"
        assert not any(marker in v for v in reply.headers.values()), f"{reply!r} holds the key in a header"


def test_OT52_no_call_takes_a_key(api, fx):
    """A body holding a field named for a key (`api_key`, `key`, the key variable's own name) answers 400 `unknown_field` and makes nothing."""
    s = q(fx.system)
    before = names(api, f"/systems/{s}/plans")
    for field in ("api_key", "key", fx.environ_names["key"]):
        make_plan(api, fx, "compare", **{field: fx.markers["key"]}).must_be_error(400, "unknown_field")
        api.post("/setup/check", {"system": fx.system, "text": fx.setup_text, field: fx.markers["key"]}).must_be_error(400, "unknown_field")
        api.post("/systems", {"dir": "second", field: fx.markers["key"]}).must_be_error(400, "unknown_field")
    assert names(api, f"/systems/{s}/plans") == before


def test_OT53_keys_named_never_shown(api, fx, backend):
    """O5 names the key variable and where it was found (shell, `.env`, keychain), and holds no key value and no path of a file."""
    reply = api.get("/keys").must_be(200)
    body = reply.json
    values = [v for _, v in walk(body) if isinstance(v, str)]
    assert holds(body, fx.environ_names["key"])
    assert any(w in v for v in values for w in ("shell", ".env", "keychain"))
    assert not holds(reply.raw, fx.markers["key"])
    assert not holds(reply.raw, str(need(backend, "root")))
    assert not any(v.startswith(("/", "~")) or re.match(r"^[A-Za-z]:\\", v) for v in values)


# ---------------------------------------------------------------- OT54 to OT58: setup


def test_OT54_setup_check_writes_nothing(api, fx, backend):
    """After O10 with a good draft and with a broken one, no file of the backend's copy of the fixture has changed."""
    before = fixture_files(backend, fx)
    api.post("/setup/check", {"system": fx.system, "text": fx.setup_text}).must_be(200)
    broken = api.post("/setup/check", {"system": fx.system, "text": fx.setup_text + "\n[not a table\n"}).must_be(200)
    assert broken.json["problems"], "a draft that cannot be read has no problem listed"
    assert changes(before, fixture_files(backend, fx)) == []


def test_OT55_setup_text_round_trips(api, fx, backend):
    """O9's `text` equals the setup file's bytes on disk, the `[depends.<part>]` tables and their keys included, with their digest in `sha256`, and O10 finds no problem in that text."""
    on_disk = (support.system_folder(backend) / "poisson.toml").read_bytes()
    body = api.get(f"/systems/{q(fx.system)}/setup").must_be(200).json
    assert body["text"].encode("utf-8") == on_disk
    # The setup file is one the change library accepts (1.1.5): a table for each declared part, the agent's
    # named as the system is, each with the library's own keys, and the scenarios as `[[scenarios]]` tables.
    for part, spec in fx.parts.items():
        assert f"[depends.{part}]" in body["text"], f"the text has no table for the part {part}"
        for path in spec["paths"]:
            assert f'"{path}"' in body["text"], f"the text does not hold {part}'s path {path}"
    assert f"[depends.{fx.system}]" in body["text"] and 'kind = "agent"' in body["text"] and "cited = [" in body["text"]
    assert body["text"].count("[[scenarios]]") == len(fx.scenarios)
    assert body["sha256"] == hashlib.sha256(on_disk).hexdigest()
    checked = api.post("/setup/check", {"system": fx.system, "text": body["text"]}).must_be(200).json
    assert checked["problems"] == []


@pytest.mark.scene("setup_pending")
def test_OT56_accept_writes_only_its_hunk(api, fx, backend):
    """After O14 the only files changed or made in the backend's copy of the fixture are the setup file and the registration; the lines added to and removed from the setup file are exactly the accepted change's hunk's, no more and no fewer; the change is no longer pending, and `accepted_at` moved later."""
    s = q(fx.system)
    file = support.system_folder(backend) / "poisson.toml"
    setup_before = api.get(f"/systems/{s}/setup").must_be(200).json
    pending = api.items(f"/systems/{s}/setup/changes")
    assert len(pending) == fx.flags["pending"]
    change = pending[0]
    text_before, files_before = file.read_text(encoding="utf-8"), fixture_files(backend, fx)
    api.post(f"/systems/{s}/setup/changes/{q(change['name'])}/accept").must_be(200)
    text_after = file.read_text(encoding="utf-8")
    assert text_after != text_before
    hunk = change[HUNK_KEY]
    assert isinstance(hunk, str) and hunk.strip(), f"the pending change holds no `{HUNK_KEY}`: {sorted(change)}"
    in_hunk = {sign: sorted(l[1:].strip() for l in hunk.splitlines() if l.startswith(sign) and not l.startswith(sign * 3))
               for sign in "+-"}
    assert in_hunk["+"] or in_hunk["-"], f"the hunk adds and removes no line: {hunk!r}"
    in_file = {sign: sorted(l[2:].strip() for l in difflib.ndiff(text_before.splitlines(), text_after.splitlines()) if l[:2] == sign + " ")
               for sign in "+-"}
    assert in_file == in_hunk, f"the file did not change by exactly the accepted hunk: it changed by {in_file}, the hunk is {in_hunk}"
    assert set(changes(files_before, fixture_files(backend, fx))) <= {"repo/poisson.toml", "repo/.poisson/lab/registration.json"}
    assert change["name"] not in [c["name"] for c in api.items(f"/systems/{s}/setup/changes")]
    setup_after = api.get(f"/systems/{s}/setup").must_be(200).json
    assert setup_after["text"] == text_after
    assert UTC.match(setup_after["accepted_at"]) and setup_after["accepted_at"] != setup_before["accepted_at"]
    assert setup_before["accepted_at"] is None or setup_after["accepted_at"] > setup_before["accepted_at"]


@pytest.mark.scene("setup_pending")
def test_OT57_setup_behind_does_not_block_a_plan(api, fx):
    """With a pending setup change, O20 still answers 201 with a plan, and the comparison its job makes carries `setup_behind` equal to the number of pending changes."""
    assert len(api.items(f"/systems/{q(fx.system)}/setup/changes")) == fx.flags["pending"]
    _, job = run_to_end(api, fx, "compare")
    assert job["status"] == "done", job
    comparison = api.get(f"/comparisons/{q(job['result']['name'])}").must_be(200).json
    assert comparison["setup_behind"] == fx.flags["pending"]


@pytest.mark.scene("setup_pending")
def test_OT58_citation_only_changes_applied_and_listed(api, fx):
    """A cited line that only moved is not among O13's pending changes, is in O13's applied list naming its file, and the setup text cites the new line."""
    s = q(fx.system)
    moved = fx.flags["moved"]
    page = api.get(f"/systems/{s}/setup/changes").must_be(200).json
    assert len(page["items"]) == fx.flags["pending"]
    applied = page[APPLIED_KEY]
    assert isinstance(applied, list) and len(applied) == fx.flags["applied"]
    assert holds(applied, moved["file"])
    assert not holds(page["items"], f"{moved['file']}:{moved['to']}")
    text = api.get(f"/systems/{s}/setup").must_be(200).json["text"]
    assert f"{moved['file']}:{moved['to']}" in text and f"{moved['file']}:{moved['from']}" not in text


# ---------------------------------------------------------------- OT59 to OT66: the map and downstream


def test_OT59_map_is_unchanged_with_declared_beside_it(api, fx):
    """O18 holds exactly one `poisson.system_map/1` document, the same as the fixture's key for key and number for number, and a `declared` beside it."""
    reply = api.get(f"/systems/{q(fx.system)}/map").must_be(200)
    maps = [d for d in documents(reply.exact, "poisson.system_map/1") if d.get("form") == "full"]
    assert len(maps) == 1 and same_document(maps[0], fx.system_map)
    assert reply.json.get("declared") is not None


def test_OT60_downstream_envelope_unchanged_with_ran(api, fx):
    """For each of the fixture's questions, O19's `downstream` is the change library's envelope for the same inputs, unchanged, and `ran` is one non-empty command line."""
    for case in fx.manifest["upstream"]["cases"]:
        reply = api.post(f"/systems/{q(fx.system)}/downstream", case["request"]).must_be(200)
        assert same_document(reply.exact["downstream"], fx.doc(case["envelope"])), case["case"]
        ran = reply.json["ran"]
        assert isinstance(ran, str) and ran.strip() and "\n" not in ran


def test_OT61_downstream_is_given_repo_accept_time_and_core_change(api, fx, backend):
    """O19's envelope has `asked.home` not null, `layer.core_changed_at_known` true, the fixture's `as_of`, and the fixture's accept time; and the downstream command the backend ran for it was passed which declared repo the checkout is, the accept time, the instant of a commit of the repo's own git log (when a core part last changed), and the request's `since`."""
    request = fx.downstream("working_tree")["request"]
    envelope = _downstream(api, fx, "working_tree").must_be(200).json["downstream"]
    expected = fx.plain(fx.downstream("working_tree")["envelope"])
    assert envelope["asked"]["home"] is not None
    assert envelope["layer"]["core_changed_at_known"] is True
    # The change library prints the time it was given inside `asked`.
    assert envelope["asked"]["as_of"] == expected["asked"]["as_of"]
    assert holds(envelope, fx.accepted_at)
    command = downstream_commands(backend)[-1]
    assert passed(command, fx.registration["here"]), f"the command was not passed which declared repo the checkout is: {command}"
    assert passed_instant(command, [fx.accepted_at]), f"the command was not passed the accept time {fx.accepted_at}: {command}"
    assert expected["layer"]["core_changed_at"] in fx.commit_times
    assert passed_instant(command, fx.commit_times), \
        f"the command was not passed when a core part last changed, an instant of the repo's git log ({fx.commit_times}): {command}"
    assert passed(command, request["since"]), f"the command was not passed the request's `since`: {command}"


def test_OT62_downstream_relative_path_read_against_the_systems_folder(api, fx, backend):
    """A relative path in `files` is answered as the file of the system's folder: O19's envelope is the fixture's for that question, with no path unmatched; and the downstream command the backend ran was passed that file's full path under the system's folder, not the path as sent and not one under the backend's own folder."""
    request = fx.downstream("files")["request"]
    assert all(not str(f).startswith("/") for f in request["files"])
    assert (support.system_folder(backend) / request["files"][0]).is_file()
    reply = api.post(f"/systems/{q(fx.system)}/downstream", request).must_be(200)
    assert same_document(reply.exact["downstream"], fx.doc(fx.downstream("files")["envelope"]))
    assert reply.json["downstream"]["counts"]["unmatched_no_node"] == 0
    command = downstream_commands(backend)[-1]
    for relative in request["files"]:
        full = support.system_folder(backend) / relative
        assert passed_path(command, full), f"the command was not passed {relative} as {full}: {command}"
        assert not support.passed_as_sent(command, relative), f"the command was passed the relative path {relative!r} as sent: {command}"


def test_OT63_downstream_brief_keeps_asked_counts_receipt(api, fx):
    """With `brief: true`, O19's `downstream` has no `map` and no `walk`, and its `asked`, `counts` and `receipt` are the whole answer's, unchanged."""
    whole = fx.doc(fx.downstream("node")["envelope"])
    brief = _downstream(api, fx, "node", brief=True).must_be(200).exact["downstream"]
    assert "map" not in brief and "walk" not in brief
    for key in ("asked", "counts", "receipt"):
        assert key in brief and same_document(brief[key], whole[key]), key


def test_OT64_downstream_refusal_carries_the_tools_word(contract_loader, tmp_path, sink):
    """A partial clone, a run-layer folder holding other files, and an unknown checkout each answer O19 with 409 `refused` and DWN1's word (`partial_clone`, `folder_not_own`, `repo_unknown`) in `reason`."""
    seen = []
    for case in fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture-list")).downstream_refusals:
        with _other(case["scene"], contract_loader, tmp_path, sink) as (api, fx, _):
            reply = api.post(f"/systems/{q(fx.system)}/downstream", case["request"])
            reply.must_be_error(409, "refused", case["reason"])
            assert "downstream" not in reply.json
            seen.append(case["reason"])
    assert seen == ["partial_clone", "folder_not_own", "repo_unknown"]


def test_OT65_run_layer_written_after_a_run(api, fx, backend):
    """After a job ends, the system's `.poisson/upstream/` holds files that name the run's scenario, and nothing else in the system's folder was written."""
    folder = support.system_folder(backend)
    before = snapshot(folder)
    _, job = run_to_end(api, fx, "compare")
    assert job["status"] == "done", job
    written = [c for c in changes(before, snapshot(folder)) if not c.startswith(".git/")]
    assert written and all(c.startswith(".poisson/upstream/") for c in written), written
    layer = b"".join((folder / c).read_bytes() for c in written if (folder / c).is_file())
    assert any(sc.encode() in layer for sc in fx.plans["compare"]["scenarios"])
    assert not holds(layer, backend.token)


def test_OT66_unmatched_files_are_not_dropped(api, fx):
    """With a changed file in a repo the setup does not describe, `counts.unmatched_no_node` is above zero in O19's answer, whole and brief."""
    for more in ({}, {"brief": True}):
        envelope = _downstream(api, fx, "files_unmatched", **more).must_be(200).json["downstream"]
        assert envelope["counts"]["unmatched_no_node"] > 0


# ---------------------------------------------------------------- OT67 to OT71: the result record, reserved calls, wording


def test_OT67_result_preview_is_allowlist_only(api, fx):
    """O43 for a comparison, a baseline, a run and a downstream answer holds only fields the contract's result record table names, says its `kind`, and holds no planted prompt, output, path or key marker. Where a record says why a Trace field is null, it is null beside the document and one of the contract's reasons beside a null; for the fixture's run that has failures of the setup and no captured steps, `not_captured` (restated at 1.2.11)."""
    answer = _downstream(api, fx, "node").must_be(200).json
    records = {"comparison": fx.comparison("model_swap")["name"], "baseline": fx.baseline["name"],
               "run": fx.captured_run["name"], "downstream": answer[DOWNSTREAM_RECORD_KEY]}
    for kind, record in records.items():
        reply = _preview(api, record).must_be(200)
        body = reply.json
        assert reply.first_key == "schema" and body["schema"] == "poisson.api.result/1"
        assert body["kind"] == kind
        assert _unnamed(body, RESULT) == [], kind
        for marker in ("prompt", "output", "path", "key"):
            assert not holds(reply.raw, fx.markers[marker]), f"{kind} preview holds the {marker} marker"
        for run in body.get("runs") or []:
            _says_why_null(run, "where", "where_not_read", WHERE_NOT_READ, f"{kind} {run.get('name')}")
        if isinstance(body.get("comparison"), dict):
            _says_why_null(body["comparison"], "trace_compare", "trace_compare_not_read", TRACE_COMPARE_NOT_READ, kind)
    flat = fx.uncaptured_run
    assert any(row["outcome"] == fx.outcomes["failure"] for row in fx.rows(flat["name"])), \
        f"the fixture's run {flat['name']} has no failure of the setup, so it says nothing of `not_captured`"
    body = _preview(api, flat["name"]).must_be(200).json
    assert body["kind"] == "run" and _unnamed(body, RESULT) == []
    (run,) = [r for r in body["runs"] if r["name"] == flat["name"]]
    assert run["where"] is None, f"{flat['name']} has no captured steps, and its `where` is not null"
    _says_why_null(run, "where", "where_not_read", WHERE_NOT_READ, flat["name"])
    if "where_not_read" in run:
        assert run["where_not_read"] == {"reason": "not_captured", "found": None}, \
            f"{flat['name']} has failures and no captured steps, and says {run['where_not_read']!r}"


def test_OT68_downstream_result_is_the_receipt_alone(api, fx):
    """O43 for a downstream answer holds `schema`, `id`, `kind: downstream`, `name: null`, `install`, `created_at` and the envelope's `poisson.walk_receipt/1` unchanged, and no system, part or file name."""
    answer = _downstream(api, fx, "node").must_be(200)
    reply = _preview(api, answer.json[DOWNSTREAM_RECORD_KEY]).must_be(200)
    body = reply.json
    assert set(body) == DOWNSTREAM_KEYS
    assert body["kind"] == "downstream" and body["name"] is None
    assert same_document(reply.exact["receipt"], answer.exact["downstream"]["receipt"])
    assert same_document(reply.exact["receipt"], fx.doc(fx.downstream("node")["envelope"])["receipt"])
    for word in [fx.system, *fx.parts, *fx.tools, "agent/tools.py", "agent/app.py", "poisson.toml"]:
        assert not holds(reply.raw, word), f"the downstream result holds {word!r}"


def test_OT69_reserved_call_is_not_in_this_version(api, fx, contract_loader, contract_document):
    """Every reserved cloud call (C3 to C6, C8, C10, C12, C17, C19, C16's `POST` and `POST /content`) and C24, reserved at 1.2, answers 404 `not_in_this_version`, and so do C1, C2 and C20's `GET` and `PUT` on a backend that does not serve them (restated at 1.3); and on a full backend so does C9, O20 with `where` `hosted` or `cheapest`, which makes no plan (on the local server it answers 402, which LT3 holds). Amended at 1.2."""
    assert [c.id for c in calls.RESERVED] == ["C3", "C4", "C5", "C6", "C8", "C10", "C12", "C16", "C17", "C19", "C20", "C24"]
    served = {c["id"] for c in contract_document["calls"] if c["served"] is True}
    taken = [c for c in calls.AT_A_CLOUD_ADDRESS if c.id in ("C1", "C2", "C20")]
    assert len(taken) == 4
    for call in calls.RESERVED + tuple(c for c in taken if c.id not in served):
        bare(api, call, fx).must_be_error(404, "not_in_this_version")
    assert calls.PATHLESS["C9"][0] == "reserved"
    c9_live = any(c["id"] == "C9" and c["served"] is True for c in contract_document["calls"])
    if contract_loader.kind == "full" and not c9_live:  # GAPS.md, C45: held while C9 is reserved
        path = f"/systems/{q(fx.system)}/plans"
        before = names(api, path)
        for which in ("hosted", "cheapest"):
            make_plan(api, fx, which).must_be_error(404, "not_in_this_version")
        assert names(api, path) == before


def _numbers(text: str) -> list[str]:
    """Every number written in a text, each as its own characters."""
    return re.findall(r"(?<![0-9.])[0-9]+(?:\.[0-9]+)?(?![0-9])", text)


#: Any number written in a sentence, as the lab's words layer's ban reads one: digits, with or without a point, a sign or a unit.
DIGIT = re.compile(r"[0-9]")
#: The numbers the words layer's ban reads in words (`poisson_labs.words._text.NUMBER_WORDS`), every one of
#: them: a sentence under the ban holds none of these either (GAPS.md, D1).
NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
                "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty",
                "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "dozen", "half", "twice",
                "double", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")


def test_OT70_wording_never_changes_a_number(contract_loader, tmp_path, sink):
    """Under a wording model whose sentence holds no number and only the document's own verdict word (`wording_plain`), O41 answers it, with `worded_by.model` and `checked` true; under one that copies the tool's sentence, which holds numbers, the sentence comes back `null`, as it does under one that adds to the plain sentence a verdict word the document does not hold, or a number, each alone, and under one that adds to the tool's sentence a number, a verdict word, or both. A sentence O41 answers holds no number at all (amended at 1.2, with the plain scene)."""
    for scene in ("wording_plain", "wording_plain_adds_word", "wording_plain_adds_number", "wording_faithful",
                  "wording_unfaithful", "wording_adds_number", "wording_adds_word"):
        with _other(scene, contract_loader, tmp_path, sink) as (api, fx, _):
            comparison = fx.comparison("model_swap")
            document = fx.text(comparison["diff"])
            body = api.post("/wording", {"record": comparison["name"], "part": support.WORDING_PART}).must_be(200).json
            sentence = body["sentence"]
            if sentence is not None:
                assert not DIGIT.search(sentence), f"{scene}: O41 answered a sentence that holds a number: {sentence!r}"
                assert not [w for w in NUMBER_WORDS if re.search(rf"\b{w}\b", sentence, re.I)], \
                    f"{scene}: O41 answered a sentence that holds a number in words: {sentence!r}"
            if scene == "wording_faithful":
                said = fx.comparison("model_swap")["sentence"]
                assert DIGIT.search(said), "the tool's own sentence holds a number"
                assert sentence is None, f"{scene}: a sentence copied from the tool's, which holds numbers, was answered: {sentence!r}"
                continue
            if scene in ("wording_plain_adds_word", "wording_plain_adds_number"):
                said = " ".join(fx.plain(fx.manifest["script"]["wording"])[fx.flags["wording"]])
                assert (scene.endswith("number") and DIGIT.search(said)) or (scene.endswith("word") and not DIGIT.search(said))
                assert sentence is None, f"{scene}: a sentence with a {scene.rsplit('_', 1)[1]} the document does not hold was answered: {sentence!r}"
                continue
            if scene != "wording_plain":
                added = fx.plain(fx.manifest["script"]["wording"])[fx.flags["wording"]]["appends"]
                assert [n for n in _numbers(added) if n not in _numbers(document)] or \
                    [w for w in VERDICT_WORDS if re.search(rf"\b{re.escape(w)}\b", added) and not re.search(rf"\b{re.escape(w)}\b", document)]
                assert sentence is None, f"{scene}: a sentence the wording model altered was answered: {sentence!r}"
                continue
            plain = fx.plain(fx.manifest["script"]["wording"])[fx.flags["wording"]]
            assert isinstance(plain, list) and plain and not any(DIGIT.search(s) for s in plain), plain
            assert isinstance(sentence, str) and sentence, \
                "with a wording model whose sentence holds no number, `sentence` is null: it is null only when the check fails or there is no model"
            assert sentence == " ".join(plain), f"O41 answered {sentence!r}, not what the wording model said: {plain}"
            known = set(_numbers(document))
            assert all(n in known for n in _numbers(sentence)), sentence
            said = [w for w in VERDICT_WORDS if re.search(rf"\b{re.escape(w)}\b", sentence)]
            assert all(re.search(rf"\b{re.escape(w)}\b", document) for w in said), sentence
            assert body["checked"] is True
            assert body["worded_by"]["model"] and body["worded_by"]["where"]


def test_OT71_wording_absent_is_null_not_an_error(api, fx):
    """With no wording model, O41 answers 200 with `sentence: null`."""
    body = api.post("/wording", {"record": fx.comparison("model_swap")["name"], "part": support.WORDING_PART}).must_be(200).json
    assert "sentence" in body and body["sentence"] is None


# ---------------------------------------------------------------- OT72 to OT79: the rules every call follows


def creating_posts(fx: Fixture, backend: Any, held: str) -> dict[str, tuple[str, dict]]:
    """One good request of each open `POST` that makes a record (GAPS.md, C48), `held` being a plan to revise and start."""
    s, root = q(fx.system), Path(need(backend, "root"))
    posts = {
        "O8": ("/systems", {"dir": str(root / "second")}),
        "O11": (f"/systems/{s}/setup/proposals", {}),
        "O20": (f"/systems/{s}/plans", fx.plans["compare"]),
        "O23": (f"/plans/{q(held)}/revise", support.REVISE_BODY),
        "O24": (f"/plans/{q(held)}/start", {"by": NAME}),
        "O42": ("/imports", {"path": str(root / support.RESULT_FILE)}),
    }
    assert tuple(posts) == CREATING
    return posts


def test_OT72_creating_post_carries_an_install(api, fx, backend, contract_document):
    """Each open `POST` that makes a record (O8, O11, O20, O23, O24, O42, and since 1.2 O51, O55 and O58 where `GET /contract` says each is served) with no `X-Poisson-Install` answers 400 `bad_request` and makes no system, plan or job: O20 and O23 from `chat`, `cli`, `mcp` and `action`, the others from `chat`, `cli` and `action`; from `dashboard` O20 makes a plan whose `install` is the backend's own. Restated at 1.3: where C22.3 is served, a member's session that sends an `X-Poisson-Install` is refused 403 `not_allowed` and makes no project, and the project it makes without one has `install` `null`; a backend with no checkout is asked that alone."""
    if "C22.3" in at_cloud.served(contract_document):
        admin = at_cloud.signed_in(api, backend)
        held = admin.items("/projects")
        for install in (api.install, fx.install):
            at_cloud.new_project(admin, at_cloud.OTHER_SYSTEM, at_cloud.OTHER_SYSTEM, install=install).must_be_error(403, "not_allowed")
        assert admin.items("/projects") == held, "a session's call that carried an install made a project"
        made = at_cloud.new_project(admin, at_cloud.OTHER_SYSTEM, at_cloud.OTHER_SYSTEM).must_be(201).json
        assert "install" in made and made["install"] is None, made
    if at_cloud.no_checkout(contract_document):
        return
    path = f"/systems/{q(fx.system)}/plans"
    held = plan(api, fx, "compare")["name"]
    posts = creating_posts(fx, backend, held)
    served = {c["id"] for c in contract_document["calls"] if c.get("served") is True}
    # 1.2: O51 makes a pin, O55 starts a production read, O58 makes a production case. Their bodies here
    # are wrong in nothing but the missing header, which is checked before the body.
    s, root = q(fx.system), Path(need(backend, "root"))
    if "O51" in served:
        pins = fx.added["fixes"]["pins"]
        posts["O51"] = (f"/systems/{s}/pins", {"from": pins["from"], **pins["good"], "to": pins["to"]})
    if "O55" in served:
        spec = fx.added["production"]
        posts["O55"] = (f"/systems/{s}/production", {"reader": spec["reader"], "paths": [str(root / spec["reads"]["with_failures"])],
                                                      "flags": spec["flags"]})
    if "O58" in served and "O55" in served and "O57" in served:
        from .test_group_o_new_calls import read_of
        read = read_of(api, fx, backend, "with_failures")
        failure = api.get(f"/production/{q(read)}").must_be(200).json["failures"][0]["n"]
        posts["O58"] = (f"/production/{q(read)}/cases", {"conversation": failure, "keep_customer_text": False})
    def state():
        made = [names(api, f"/systems/{s}/pins")] if "O51" in posts else []
        made += [names(api, f"/systems/{s}/production")] if "O55" in posts else []
        return (names(api, "/systems"), names(api, path), names(api, "/jobs"), made)

    before = state()
    for id, (where, body) in posts.items():
        for client in ("chat", "cli", "mcp", "action") if id in ("O20", "O23") else ("chat", "cli", "action"):
            reply = api.post(where, body, client=client, install=None)
            assert reply.is_json and reply.is_error(400, "bad_request"), \
                f"{id} from {client} with no X-Poisson-Install answered {reply.status} {reply.raw[:200]!r}"
    assert state() == before
    before = names(api, path)
    made = api.post(path, fx.plans["compare"], client="dashboard").must_be(201).json
    assert made["install"] == fx.install
    assert set(names(api, path)) - set(before) == {made["name"]}


def test_OT73_by_kept_or_refused(api, fx, backend):
    """Where the token names no person, O24 with `by` gives a job whose `by.name` is that name; where the loader gives a token that names a person, O24 with a `by` that differs answers 403 `not_allowed` and starts no job."""
    who = api.get("/whoami").must_be(200).json["by"]
    if who["name"] is None:
        p = plan(api, fx, "compare")
        job = start(api, p["name"], NAME).must_be(202).json
        assert job["by"]["name"] == NAME
        assert support.job_of(api, job["name"])["by"]["name"] == NAME
    person = getattr(backend, "tokens", {}).get("person")
    if who["name"] is not None or person:
        named = api.with_(token=person) if person else api
        name = named.get("/whoami").must_be(200).json["by"]["name"]
        assert name is not None
        p = plan(named, fx, "compare")
        before = names(named, "/jobs")
        start(named, p["name"], name + " Someone-Else").must_be_error(403, "not_allowed")
        assert names(named, "/jobs") == before


def test_OT74_idempotency_key_replays_or_refuses(api, fx, backend, contract_document):
    """O20 again with the same key and body answers the first plan with `Idempotent-Replayed: true` and makes no second plan; the same key with another body answers 409 `refused`, `key_reused`, and makes none; with no `Idempotency-Key` at all it answers 400 `bad_request` and makes none, and so does each other open `POST` that makes a record (O8, O11, O23, O24, O42): no system, plan or job is made and the plan is not revised. Restated at 1.3: run on the creating `POST`s that take a key: where C22.3 is served it is held to the same, and C25 and C26, which take none, answer with no key; a backend with no checkout is asked that alone."""
    if "C22.3" in at_cloud.served(contract_document):
        admin, system = at_cloud.signed_in(api, backend), at_cloud.OTHER_SYSTEM
        held = [p["name"] for p in admin.items("/projects")]
        one = at_cloud.new_project(admin, system, system, key="contract-tests-ot74-project").must_be(201)
        two = at_cloud.new_project(admin, system, system, key="contract-tests-ot74-project").must_be(201)
        assert one.header("Idempotent-Replayed") in (None, "false") and two.header("Idempotent-Replayed") == "true" and two.json == one.json
        at_cloud.new_project(admin, "cs-third", "cs-third", key="contract-tests-ot74-project").must_be_error(409, "refused", "key_reused")
        at_cloud.new_project(admin, "cs-third", "cs-third", key=None).must_be_error(400, "bad_request")
        assert sorted(p["name"] for p in admin.items("/projects")) == sorted([*held, system])
    if "C25" in at_cloud.served(contract_document):
        assert at_cloud.poll(api, at_cloud.start_sign_in(api)["poll"]).must_be(200).json["status"] == "pending"
    if at_cloud.no_checkout(contract_document):
        return
    path = f"/systems/{q(fx.system)}/plans"
    before = names(api, path)
    key = "contract-tests-ot74-key"
    first = api.post(path, fx.plans["compare"], key=key).must_be(201)
    assert first.header("Idempotent-Replayed") in (None, "false")
    again = api.post(path, fx.plans["compare"], key=key).must_be(201)
    assert again.header("Idempotent-Replayed") == "true"
    assert again.json == first.json
    api.post(path, {**fx.plans["compare"], "cap_usd": "4.00"}, key=key).must_be_error(409, "refused", "key_reused")
    api.post(path, fx.plans["compare"], key=None).must_be_error(400, "bad_request")
    assert set(names(api, path)) - set(before) == {first.json["name"]}
    held = first.json["name"]
    state = lambda: (names(api, "/systems"), names(api, path), names(api, "/jobs"), api.get(f"/plans/{q(held)}").must_be(200).json)
    made = state()
    for id, (where, body) in creating_posts(fx, backend, held).items():
        reply = api.post(where, body, key=None)
        assert reply.is_json and reply.is_error(400, "bad_request"), \
            f"{id} with no Idempotency-Key answered {reply.status} {reply.raw[:200]!r}"
    assert state() == made, "a creating `POST` with no Idempotency-Key made or changed something"


@pytest.mark.scene("setup_pending")
def test_OT75_money_is_a_money_string(api, fx, backend):
    """Every `_usd` field of the backend's own in one answer of every open call, O14 and O15 among them, is `null` or a string matching `^[0-9]+(\\.[0-9]{1,6})?$`; O20 with a `cap_usd` that is a number, signed, or has a seventh place answers 400 `bad_request` and makes no plan."""
    session = Session(api, fx, backend).run()
    assert session.left_out == [], f"the session left out {session.left_out}"
    checked = 0
    for call, reply in session.made:
        if not reply.is_json:
            continue
        for path, value in _own_money(reply.exact, fx):
            checked += 1
            assert value is None or (type(value) is str and MONEY.match(value)), f"{call.id} {path}: {value!r}"
    assert checked > 0
    path = f"/systems/{q(fx.system)}/plans"
    before = names(api, path)
    for bad in (5, 5.5, "-5.00", "+5.00", "5.0000001", "5e2", "5."):
        make_plan(api, fx, "compare", cap_usd=bad).must_be_error(400, "bad_request")
    assert names(api, path) == before


SUCCESS = {
    **{c.id: 200 for c in calls.OPEN},
    "O8": 201, "O20": 201, "O23": 201,
    "O11": 202, "O24": 202, "O42": 202,
    "O45": CODE_STATUS,
}


@pytest.mark.scene("setup_pending")
def test_OT76_success_codes_are_fixed(api, fx, backend):
    """One good request of every open call answers 200 for a read or a change, 201 for a record made (O8, O20, O23, O45) and 202 for a job started (O11, O24, O42). Since 1.2.3, the `Session`'s `slow` comparison is planned after a baseline of its scenario has run (`Session`, `baseline_for`), so it covers only scenarios its baseline ran."""
    session = Session(api, fx, backend).run()
    assert {c.id for c, _ in session.made} | set(session.left_out) == {c.id for c in calls.OPEN}
    wrong = [(c.id, c.path, r.status) for c, r in session.made if r.status != SUCCESS[c.id]]
    assert wrong == []


def test_OT77_plan_says_what_the_comparison_changes(api, fx):
    """O20 with `arm: {kind: model, model}` gives a plan, and after it a comparison, whose `arm` is that kind and model with `ref` null; with no `arm` the plan's is `working_tree`; an unknown kind answers 400 `bad_request`, `unknown_arm`, and makes no plan."""
    sent = fx.plans["model_swap"]["arm"]
    p, job = run_to_end(api, fx, "model_swap")
    assert p["arm"]["kind"] == sent["kind"] and p["arm"]["model"] == sent["model"] and p["arm"].get("ref") is None
    assert job["status"] == "done", job
    comparison = api.get(f"/comparisons/{q(job['result']['name'])}").must_be(200).json
    assert comparison["arm"] == p["arm"]
    plain = plan(api, fx, "compare")
    assert plain["arm"]["kind"] == "working_tree" and plain["arm"].get("ref") is None and plain["arm"].get("model") is None
    path = f"/systems/{q(fx.system)}/plans"
    before = names(api, path)
    make_plan(api, fx, "compare", arm={"kind": "moon_phase"}).must_be_error(400, "bad_request", "unknown_arm")
    assert names(api, path) == before


def test_OT78_started_says_who_and_how(api, fx):
    """A started job, the runs it made and its comparison carry one and the same `started` of exactly `by`, `client`, `trigger`, `plan`, `at`: the approver's name, the O24 call's client word `cli`, and the plan's name; a fixture run the backend did not start has `started: null`."""
    p, job = run_to_end(api, fx, "compare", by=NAME)
    assert job["status"] == "done", job
    started = job["started"]
    assert set(started) == {"by", "client", "trigger", "plan", "at"}
    assert started["by"]["name"] == NAME and set(started["by"]) == {"id", "name"}
    assert started["client"] == "cli" and started["plan"] == p["name"]
    assert isinstance(started["trigger"], str) and UTC.match(started["at"])
    comparison = api.get(f"/comparisons/{q(job['result']['name'])}").must_be(200).json
    assert comparison["started"] == started
    runs = api.items(f"/systems/{q(fx.system)}/runs")
    made = [r for r in runs if r["started"] is not None]
    assert made and all(r["started"] == started for r in made)
    for r in made:
        assert api.get(f"/runs/{q(r['name'])}").must_be(200).json["started"] == started
    for r in fx.runs:
        assert api.get(f"/runs/{q(r['name'])}").must_be(200).json["started"] is None


def test_OT79_every_run_records_its_commit(api, fx, contract_loader, tmp_path, sink):
    """Every run in O29 and O30 carries `commit` with the fixture's `sha`, `branch` and `dirty`; a run made in a folder that is not a git checkout carries `commit: null`."""
    listed = {r["name"]: r for r in api.items(f"/systems/{q(fx.system)}/runs")}
    for r in fx.runs:
        for got in (listed[r["name"]], api.get(f"/runs/{q(r['name'])}").must_be(200).json):
            assert got["commit"] == r["commit"]
            assert set(got["commit"]) == {"sha", "branch", "dirty"}
    with _other("not_git", contract_loader, tmp_path, sink) as (other, ofx, _):
        _, job = run_to_end(other, ofx, "baseline")
        assert job["status"] == "done", job
        made = [r for r in other.items(f"/systems/{q(ofx.system)}/runs") if r["started"] is not None]
        assert made
        for r in made:
            assert "commit" in r and r["commit"] is None
            assert other.get(f"/runs/{q(r['name'])}").must_be(200).json["commit"] is None


# ---------------------------------------------------------------- OT80 to OT85


def test_OT80_comparison_rows_paired_by_seed(api, fx):
    """O44 holds exactly one item per scenario and seed either side ran, ordered by scenario's name alphabetically and then by seed; each side's `row` and `outcome` equal O38's row of that run, scenario and seed; a side that did not run the seed is `null`; it pages to the end at `limit` 5; and no page holds a planted marker."""
    comparison = fx.comparison("model_swap")
    path = f"/comparisons/{q(comparison['name'])}/rows"
    sides = {"before": _rows_by_seed(api, fx, comparison["before"]), "after": _rows_by_seed(api, fx, comparison["after"])}
    expected = {(r["scenario"], r["seed"]) for run in (comparison["before"], comparison["after"]) for r in fx.rows(run)}
    assert set(sides["before"]) | set(sides["after"]) == expected
    pages = api.pages(path, limit=5)
    assert all(len(p["items"]) <= 5 for p in pages)
    items = [i for p in pages for i in p["items"]]
    assert items == api.items(path)
    pairs = [(i["scenario"], i["seed"]) for i in items]
    assert len(pairs) == len(set(pairs)) and set(pairs) == expected
    assert pairs == sorted(pairs), "not ordered by scenario, alphabetically, and then by seed (GAPS.md, C41)"
    nulls = 0
    for item in items:
        assert set(item) >= {"scenario", "seed", "before", "after"}
        for side in ("before", "after"):
            row = sides[side].get((item["scenario"], item["seed"]))
            if row is None:
                assert item[side] is None
                nulls += 1
            else:
                assert set(item[side]) >= {"row", "outcome", "ended_at"}
                assert item[side]["row"] == row["id"] and item[side]["outcome"] == row["outcome"]
    assert nulls == 2
    for page in pages:
        for marker in ("prompt", "output", "path", "key"):
            assert not holds(page, fx.markers[marker])


def test_OT81_spans_hold_times_and_no_text(api, fx):
    """For every row of the captured run, O39's `spans` carry the fixture's kind, name, start, duration and parent for every captured span, an error as its type name only, and no planted prompt or output marker; for a row of a run with no captured steps `spans` is `null`."""
    run = fx.captured_run["name"]
    served = _rows_by_seed(api, fx, run)
    for row in fx.rows(run):
        reply = api.get(f"/runs/{q(run)}/rows/{q(served[(row['scenario'], row['seed'])]['id'])}").must_be(200)
        spans = reply.json["spans"]
        keys = {"id", "parent", "kind", "name", "start_ms", "duration_ms", "status", "error_type"}
        assert all(set(s) == keys for s in spans)

        def shape(all_spans: list[dict]) -> list[tuple]:
            by_id = {s["id"]: s for s in all_spans}
            return sorted((s["kind"], s["name"], s["start_ms"], s["duration_ms"], s["status"], s["error_type"],
                           by_id[s["parent"]]["name"] if s["parent"] is not None else None) for s in all_spans)

        assert shape(spans) == shape(row["spans"])
        assert not holds(reply.raw, fx.markers["prompt"]) and not holds(reply.raw, fx.markers["output"])
    flat = fx.uncaptured_run["name"]
    for r in _rows(api, flat)[:3]:
        body = api.get(f"/runs/{q(flat)}/rows/{q(r['id'])}").must_be(200).json
        assert "spans" in body and body["spans"] is None


def _alter_underscores(folder: Path) -> None:
    for file in (folder / "trace").rglob("*.json"):
        doc = json.loads(file.read_text(encoding="utf-8"))
        for key in [k for k in doc if k.startswith("_")]:
            doc[key] = 987654 if key != "_how" else "altered"
        file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def test_OT82_step_counts_are_counts_of_rows(api, fx, contract_loader, tmp_path, sink):
    """`steps` in O36 and on both sides of O37 are, per step, `{step, name, reached, ended_here}` equal to the counts over that run's rows; they are the same on a backend whose Trace documents' underscore keys were altered; and they are `null` for a run with no captured steps."""
    comparison = fx.comparison("model_swap")
    run = fx.captured_run["name"]

    def asked(a: Api) -> dict:
        one = a.get(f"/runs/{q(run)}/where").must_be(200).json["steps"]
        both = a.get(f"/comparisons/{q(comparison['name'])}/where").must_be(200).json
        return {"run": one, "before": both["before"]["steps"], "after": both["after"]["steps"]}

    got = asked(api)
    assert got["run"] == fx.step_counts(run)
    assert got["before"] == fx.step_counts(comparison["before"]) and got["after"] == fx.step_counts(comparison["after"])
    for steps in got.values():
        assert all(set(s) == {"step", "name", "reached", "ended_here"} for s in steps)
    pairs = api.items(f"/comparisons/{q(comparison['name'])}/rows")
    for side in ("before", "after"):
        ended = Counter(i[side]["ended_at"] for i in pairs if i[side] is not None)
        by_name = {s["name"]: s["ended_here"] for s in got[side] if s["ended_here"]}
        by_step = {s["step"]: s["ended_here"] for s in got[side] if s["ended_here"]}
        assert dict(ended) in (by_name, by_step), f"{side}: `ended_here` is not the count of rows that ended at each step"
        assert sum(s["ended_here"] for s in got[side]) == len(_rows(api, comparison[side]))
        assert got[side][0]["reached"] == len(_rows(api, comparison[side]))
    with _other("base", contract_loader, tmp_path, sink, mutate=_alter_underscores, tag="-altered") as (other, _, _b):
        assert asked(other) == got
    flat = api.get(f"/runs/{q(fx.uncaptured_run['name'])}/where").must_be(200).json
    assert flat.get("steps") is None


def test_OT83_map_commit_counts_come_from_git_log(api, fx):
    """For each part in O18, `commits` is `{count, window_days: 30, last_at}` equal to the fixture repo's git log over 30 days for the files the part declares, and `null` for a part that declares none."""
    body = api.get(f"/systems/{q(fx.system)}/map").must_be(200).json
    parts = _parts(body, fx)
    assert set(parts) == set(fx.parts)
    # The files a part declares are its node's `paths` in the change library's map, read in the
    # repo the node names. A node of no repo (a tool, a scenario) declares none.
    declared = {part["node"] for part in fx.parts.values()}
    nodes = _nodes(body, fx)
    assert set(nodes) == {n["id"] for n in fx.plain(fx.manifest["upstream"]["map"])["nodes"]}
    for node, entry in nodes.items():
        if node not in declared:
            assert entry["commits"] is None, node
    for name, expected in fx.parts.items():
        commits = parts[name]["commits"]
        if expected["commits"] is None:
            assert commits is None
        else:
            assert commits == expected["commits"], name
            assert set(commits) == {"count", "window_days", "last_at"} and commits["window_days"] == 30


def test_OT84_map_part_changes_are_listed_comparisons(api, fx):
    """Every entry of a part's `changes` in O18 is `{name, verdict, how}` naming a comparison O32 lists for the system, with that comparison's verdict and `how` of `touched` or `reached`."""
    listed = {c["name"]: c["verdict"] for c in api.items(f"/systems/{q(fx.system)}/comparisons")}
    parts = _parts(api.get(f"/systems/{q(fx.system)}/map").must_be(200).json, fx)
    assert set(parts) == set(fx.parts)
    total = 0
    for name, part in parts.items():
        for change in part["changes"]:
            total += 1
            assert set(change) == {"name", "verdict", "how"}
            assert change["name"] in listed and change["verdict"] == listed[change["name"]], name
            assert change["how"] in ("touched", "reached")
    assert total > 0


def test_OT85_downstream_body_uses_stage_1_names(api, fx):
    """O19 answers 200 to bodies using `ask`, `node`, `change_kind`, `files`, `since`, `base`, `head`, `repo` and `brief`; a `since` on a `files` question, or any key of another `ask`, answers 400 `bad_request` with no `downstream`."""
    path = f"/systems/{q(fx.system)}/downstream"
    used: set[str] = set()
    for case in fx.manifest["upstream"]["cases"]:
        for brief in (False, True):
            body = {**case["request"], "brief": brief}
            used |= set(body)
            api.post(path, body).must_be(200)
    assert used == {"ask", "node", "change_kind", "files", "since", "base", "head", "repo", "brief"}
    wrong = [
        {**fx.downstream("files")["request"], "since": fx.baseline["commit"]["sha"]},
        {**fx.downstream("node")["request"], "files": ["agent/tools.py"]},
        {**fx.downstream("working_tree")["request"], "node": "orders-api"},
        {**fx.downstream("pull_request")["request"], "change_kind": "code"},
    ]
    for body in wrong:
        reply = api.post(path, body)
        reply.must_be_error(400, "bad_request")
        assert "downstream" not in reply.json


# ---------------------------------------------------------------- OT86 to OT92: sending, codes, the format


def test_OT86_send_change_writes_a_consent_record(api, fx):
    """After O17 changes `send` with `by`, the next O43 preview carries in `consent` a `poisson.consent/1` with `switch: send`, the new value and that name."""
    record = fx.comparison("model_swap")["name"]
    current = api.get(f"/systems/{q(fx.system)}/send").must_be(200).json["send"]
    _send(api, fx, send=not current).must_be(200)
    assert api.get(f"/systems/{q(fx.system)}/send").must_be(200).json["send"] is (not current)
    consent = _preview(api, record).must_be(200).json["consent"]
    mine = [c for c in consent if c["switch"] == "send" and c["value"] is (not current)]
    assert len(mine) == 1
    assert mine[0]["schema"] == "poisson.consent/1" and mine[0]["by"] == NAME
    assert mine[0]["format"] == "poisson.api.result/1" and UTC.match(mine[0]["at"])


def test_OT87_keyed_tool_names_hold_no_clear_name(api, fx, backend):
    """With `tool_names: keyed`, O43's previews say `keyed`, hold none of the fixture's tool names in clear, and carry `where: null` for every run, the runs whose Trace document is sent under `clear` among them; and no body of any call, the send setting's included, holds the partner's key."""
    Session(api, fx, backend).run()
    records = (fx.comparison("model_swap")["name"], fx.captured_run["name"], fx.baseline["name"])
    assert not set(fx.steps) & set(fx.tools), "a step of the fixture is named as a tool is"
    clear = _preview(api, fx.captured_run["name"]).must_be(200).json
    assert clear["tool_names"] == "clear" and any(r["where"] is not None for r in clear["runs"]), \
        "under `clear` the captured run's preview carries no Trace document, so `keyed` has nothing to leave out"
    _send(api, fx, tool_names="keyed", key_env=fx.environ_names["names_key"]).must_be(200)
    setting = api.get(f"/systems/{q(fx.system)}/send").must_be(200).json
    assert setting["tool_names"] == "keyed" and setting["key_env"] == fx.environ_names["names_key"]
    for record in records:
        reply = _preview(api, record).must_be(200)
        assert reply.json["tool_names"] == "keyed"
        for tool in fx.tools:
            assert not holds(reply.raw, tool), f"{record}: the preview holds {tool!r} in clear"
        assert reply.json["runs"], f"{record}: the preview holds no run"
        for run in reply.json["runs"]:
            assert "where" in run and run["where"] is None, f"{record}: under `keyed`, `runs[].where` of {run.get('name')} is not null"
    for reply in api.seen:
        assert not holds(reply.raw, fx.markers["names_key"]), f"{reply!r} holds the partner's key"
        assert not any(fx.markers["names_key"] in v for v in reply.headers.values())


def test_OT88_session_code_only_for_terminal_clients(api, fx, backend):
    """O45 answers `chat` and `cli` a code whose link opens a session once, and not again; a code is dead after 60 seconds; `mcp`, `action`, `runner` and `dashboard` answer 403 `not_allowed`."""
    for client in ("chat", "cli"):
        link = api.post("/session/code", client=client).must_be(CODE_STATUS).json[CODE_LINK_KEY]
        assert not holds(link, backend.token)
        assert _open(link), f"a fresh code for {client} opened no session"
        assert not _open(link), "a code opened a second session"
    for client in ("mcp", "action", "runner", "dashboard"):
        api.post("/session/code", client=client).must_be_error(403, "not_allowed")
    live = api.post("/session/code").must_be(CODE_STATUS).json[CODE_LINK_KEY]
    backend.advance(30)
    assert _open(live), "a code 30 seconds old opened no session"
    late = api.post("/session/code").must_be(CODE_STATUS).json[CODE_LINK_KEY]
    backend.advance(61)
    assert not _open(late), "a code 61 seconds old opened a session"


def test_OT89_result_format_names_every_field(api, fx, contract_document):
    """O46 answers `text/markdown` and `text/html` with no token and no error, and each names every field of the contract's result record table, which is every field O43 can emit, `pr` among them since 1.3, each as a word of its own (`t` is not named by a letter of another word)."""
    for path, type_ in (("/results/format", "text/markdown"), ("/results/format.html", "text/html")):
        reply = api.get(path, token=None).must_be(200)
        assert reply.content_type == type_
        missing = sorted(f for f in _field_names(RESULT) if not names_field(reply.text, f))
        assert missing == [], f"{path} does not name {missing}"
    text = api.get("/results/format", token=None).must_be(200).text
    if at_cloud.no_checkout(contract_document):  # it serves no O43: the records it takes are the kept ones
        for name in fx.added["records"]["files"]:
            assert all(names_field(text, k) for k in at_cloud.record_of(at_cloud.preview(api, fx, name))), name
        return
    for record in (fx.comparison("model_swap")["name"], fx.baseline["name"], fx.captured_run["name"]):
        emitted = set(_preview(api, record).must_be(200).json)
        assert all(names_field(text, k) for k in emitted), f"{record}: O43 emits a field the format does not name"


def test_OT90_baseline_alone_adds_no_figure(api, fx):
    """O31 names the baseline's `commit` and, in `comparisons`, exactly the comparisons the backend lists, carries Prove's document for it unchanged, and outside that document holds no number but whole counts."""
    reply = api.get(f"/systems/{q(fx.system)}/baseline").must_be(200)
    body = reply.json
    assert fx.baseline["commit"] in fields(body, "commit")
    assert set(body["comparisons"]) == set(names(api, f"/systems/{q(fx.system)}/comparisons"))
    document = fx.doc(fx.baseline["document"])
    assert any(same_document(d, document) for d in documents(reply.exact, document["schema"]))
    entry = fx.prove_runs_entry(fx.baseline["name"])
    stray = [(p, n) for p, n in _numbers_outside_tools(reply.exact, [document, entry]) if not re.fullmatch(r"[0-9]+", n)]
    assert stray == [], f"numbers outside Prove's document that are not counts: {stray}"
    for word in ("mde", "mde_rise", "mde_fall", "by_chance"):
        assert not [p for p, v in walk(_strip(reply.exact, [document, entry])) if p and p[-1] == word]


def _strip(tree: Any, tool_documents: list[Any]) -> Any:
    if isinstance(tree, dict):
        if any(same_document(tree, d) for d in tool_documents):
            return None
        return {k: _strip(v, tool_documents) for k, v in tree.items()}
    if isinstance(tree, list):
        return [_strip(v, tool_documents) for v in tree]
    return tree


def _run_previews(api: Api, comparison: str) -> tuple[dict, list[dict]]:
    body = _preview(api, comparison).must_be(200).json
    return body, body["runs"]


def test_OT91_result_carries_seed_and_starter_kind(api, fx):
    """In O43's previews every row's `seed` equals O38's for that row or is `null` where O38's is; a fixture run's `started_by` is `null` and a run a person approved has `person`, always within the four words or `null`; a downstream record holds neither field; O46 names both."""
    comparison = fx.comparison("model_swap")
    served = {}
    for run in (comparison["before"], comparison["after"]):
        served.update({r["id"]: r["seed"] for r in _rows(api, run)})
    body, runs = _run_previews(api, comparison["name"])
    rows = [r for run in runs for r in run["rows"]]
    assert rows and len(runs) == 2
    for row in rows:
        assert "seed" in row and row["seed"] == served[row["row"]]
    for run in runs:
        assert "started_by" in run and run["started_by"] is None, "a run the backend did not start has a starter"
    _, job = run_to_end(api, fx, "compare", by=NAME)
    assert job["status"] == "done", job
    _, made = _run_previews(api, job["result"]["name"])
    started = {r["name"]: r["started"] for r in api.items(f"/systems/{q(fx.system)}/runs")}
    for run in made:
        assert run["started_by"] in ("person", "scheduler", "runner", "action", None)
        by = started[run["name"]]
        if by is None:
            assert run["started_by"] is None
        elif by["by"]["id"] in ("scheduler", "runner", "action"):
            assert run["started_by"] == by["by"]["id"]
        else:
            assert run["started_by"] == "person"
        for row in run["rows"]:
            assert "seed" in row
    assert any(r["started_by"] == "person" for r in made)
    answer = _downstream(api, fx, "node").must_be(200).json
    downstream = _preview(api, answer[DOWNSTREAM_RECORD_KEY]).must_be(200)
    assert not fields(downstream.json, "started_by") and not fields(downstream.json, "seed")
    text = api.get("/results/format", token=None).must_be(200).text
    assert "started_by" in text and "seed" in text


def test_OT92_result_never_names_who_started(api, fx):
    """After O24 with `by` set to a planted name, O43's previews for the job's comparison and each of its runs say `started_by: "person"` for the run the job made, and `"person"` or `null` for a run nobody started (the fixture's baseline); and they hold nowhere that name, the starter's id, or a `started`, `client`, `trigger` or `plan` field, but for the `setup.model.client` the contract names. Amended at 1.2: the catalogue's sentence now says both readings (GAPS.md, C68 and C69); the checks are the ones held since 1.1.2."""
    planted = fx.markers["person"]
    p, job = run_to_end(api, fx, "compare", by=planted)
    assert job["status"] == "done", job
    started = job["started"]
    assert started["by"]["name"] == planted
    comparison = job["result"]["name"]
    first = _preview(api, comparison).must_be(200)
    records = [comparison] + [r["name"] for r in first.json["runs"]]
    assert len(records) > 1
    unstarted = {r["name"] for r in fx.runs if r["started"] is None}
    seen_made = False
    for record in records:
        reply = _preview(api, record).must_be(200)
        body = reply.json
        assert body["runs"]
        for r in body["runs"]:
            # A run nobody started says `null` (OT91; GAPS.md, C68): of the fixture's runs, the baseline.
            nobody = r["name"] in unstarted
            assert r["started_by"] == "person" or (nobody and r["started_by"] is None), \
                f"{record}: the run {r['name']} says `started_by: {r['started_by']!r}`"
            seen_made |= not nobody
        assert not holds(reply.raw, planted)
        for key in ("started", "client", "trigger", "plan"):
            # The contract names the setup's own `model.client`, the model client's name: that one is no client word.
            held = [path for path, _ in walk(body) if path and path[-1] == key and path != SETUP_MODEL_CLIENT]
            assert held == [], f"{record}: the preview holds `{key}` at {held}"
        values = [v for _, v in walk(body) if isinstance(v, str)]
        assert started["by"]["id"] not in values
        named = [path for path, v in walk(body) if v == p["name"] and path and path[-1] != "name"]
        assert named == [], f"{record}: the plan's name is held outside a `name` field at {named}"
    assert seen_made, "no preview held the run the job made"
