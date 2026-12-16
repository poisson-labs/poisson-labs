"""PT.37 to PT.44: reading a team's production traces and listing the conversations that did
not resolve, through the server's loader.

Trace is a stand-in (`standins/trace_cli.py`). It answers as Trace does today: there is no
conversation command, so no reader is taken and every test that needs a read is red on a right
build until Trace ships it (README, "What waits").
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

import pytest

import f17_documents as docs
import f17_support as f17
import f17_text as text
from f17_cases import READS_ON

pytestmark = [pytest.mark.server]

T4 = "Trace's conversation command, and the readers it takes"
READ = "cs-agents-read-1"


def reading(worlds: Any, tmp_path: Path, control: dict | None = None, reader: str = "langsmith", flags: list[str] | None = None,
            files: int = 2, **options: Any) -> tuple[Any, list[Path], dict]:
    """A world, trace files outside the system's folder, and a read job run to its end."""
    world = worlds(**options)
    world.trace(**(control if control is not None else docs.control(world.key)))
    paths = docs.trace_files(tmp_path / "exports", files)
    job = world.wait(world.read(reader, paths, docs.FLAGS if flags is None else flags).must_be(202).json["name"])
    return world, paths, job


def read_ok(worlds: Any, tmp_path: Path, **kw: Any) -> tuple[Any, list[Path], dict]:
    world, paths, job = reading(worlds, tmp_path, **kw)
    assert job["status"] == "done", f"waits on {T4}: {world.log(job['name'])}"
    return world, paths, job


def read_folder(world: Any, read: str = READ) -> Path:
    return world.home / "production" / "reads" / read


def jobs_of(world: Any, kind: str = "production_read") -> list[dict]:
    return [j for j in world.api.items("/jobs") if j["kind"] == kind]


# ---------------------------------------------------------------- PT.37

@pytest.mark.waits(READS_ON)
def test_pt_37_o55_from_the_mcp_client_is_not_allowed_before_the_body_is_read(world: Any, tmp_path: Path) -> None:
    """PT.37: O55 from the `mcp` client answers `not_allowed` before the body is read."""
    paths = docs.trace_files(tmp_path / "exports")
    as_mcp = world.api.with_(client="mcp")
    as_mcp.post(f"/systems/{world.s}/production", {"reader": "langsmith", "paths": [str(p) for p in paths], "flags": docs.FLAGS}) \
        .must_be_error(403, "not_allowed")
    as_mcp.post(f"/systems/{world.s}/production", body=b"{this is not JSON").must_be_error(403, "not_allowed")
    as_mcp.post(f"/systems/{world.s}/production", {"no_such_field": 1}).must_be_error(403, "not_allowed")
    assert jobs_of(world) == [] and world.trace_calls() == [], "a read started for the MCP client"
    assert not (world.home / "production").exists() or f17.files_under(world.home / "production") == []


@pytest.mark.parametrize("client", ["cli", "chat"])
@pytest.mark.waits(READS_ON)
def test_pt_37_from_cli_or_chat_it_starts_a_read_job_with_no_plan(world: Any, tmp_path: Path, client: str) -> None:
    """PT.37: from `cli` or `chat` it starts a `production_read` job, and needs no plan and no `y`."""
    paths = docs.trace_files(tmp_path / "exports")
    plans = world.api.items(f"/systems/{world.s}/plans")
    reply = world.api.with_(client=client).post(f"/systems/{world.s}/production",
                                                {"reader": "langsmith", "paths": [str(p) for p in paths], "flags": docs.FLAGS})
    job = reply.must_be(202).json
    assert job["kind"] == "production_read" and job["system"] == "cs-agents"
    world.wait(job["name"])
    assert world.api.items(f"/systems/{world.s}/plans") == plans, "reading made a plan"
    assert world.sweeps() == [], "reading ran Prove"


@pytest.mark.waits(READS_ON)
def test_pt_37_a_body_it_cannot_read_is_a_bad_request(world: Any, tmp_path: Path) -> None:
    [path] = docs.trace_files(tmp_path / "exports", 1)
    for body in ({"reader": "langsmith"}, {"paths": [str(path)]}, {"reader": "langsmith", "paths": str(path)},
                 {"reader": "langsmith", "paths": [str(path)], "flags": "--case-from input"},
                 {"reader": "langsmith", "paths": [], "flags": []}):
        assert world.api.post(f"/systems/{world.s}/production", body).status == 400, body
    world.api.post(f"/systems/{world.s}/production", {"reader": "langsmith", "paths": [str(path)], "flags": [], "pull": True}) \
        .must_be_error(400, "unknown_field")
    assert jobs_of(world) == [] and world.trace_calls() == []


# ---------------------------------------------------------------- PT.38

@pytest.mark.waits(T4)
def test_pt_38_the_job_runs_traces_import_with_the_persons_flags_unchanged_and_in_order(worlds: Any, tmp_path: Path) -> None:
    """PT.38: the read job runs `poisson-trace import READER PATH … --store
    <home>/production/reads/<read>/store --run <read> --json` with the person's flags unchanged
    and in order, and keeps its standard output byte for byte as `import.json`."""
    flags = [*docs.FLAGS, "--select", "attr:service.version=1.4.0", "--select", "attr:deployment=eu west"]
    world, paths, job = read_ok(worlds, tmp_path, flags=flags)
    assert job["result"]["name"] == READ, job["result"]
    [asked] = world.trace_calls("import")
    argv = asked["argv"]
    assert argv[:1 + len(paths)] == ["langsmith", *[str(p) for p in paths]], argv
    rest = argv[1 + len(paths):]
    assert f17.value_of(rest, "--store") == [str(read_folder(world) / "store")], rest
    assert f17.value_of(rest, "--run") == [READ] and "--json" in rest
    theirs = [a for i, a in enumerate(rest) if a not in ("--json",) and not (a in ("--store", "--run") or (i and rest[i - 1] in ("--store", "--run")))]
    assert theirs == flags, f"the person's flags were changed, dropped or put in another order: {theirs}"
    assert (read_folder(world) / "import.json").read_bytes() == (world.f17 / "import.stdout").read_bytes(), \
        "import.json is not Trace's standard output byte for byte"
    assert (read_folder(world) / "store" / READ / "rows.jsonl").is_file(), "Trace was not given the read's own store"


@pytest.mark.waits(T4)
def test_pt_38_the_read_keeps_each_files_digest_and_size(worlds: Any, tmp_path: Path) -> None:
    """PT.38: for every file Trace read, a digest and a size equal to the file's own bytes (the
    lab measures the size); the paths as given."""
    world, paths, job = read_ok(worlds, tmp_path, files=3)
    held = json.loads((read_folder(world) / "read.json").read_text(encoding="utf-8"))
    found = json.dumps(held)
    for path in paths:
        assert f17.sha256(path) in found and str(path) in found, f"the read does not hold {path.name}'s digest and path"
    record = world.api.get(f"/production/{READ}").must_be(200).json
    assert record["schema"] == text.READ_SCHEMA and record["name"] == READ and record["id"].startswith("read_")
    assert {(f["sha256"], f["bytes"]) for f in walk_files(held)} >= {(f17.sha256(p), p.stat().st_size) for p in paths}


def walk_files(value: Any) -> list[dict]:
    out = []
    if isinstance(value, dict):
        if "sha256" in value and "bytes" in value:
            out.append(value)
        for v in value.values():
            out += walk_files(v)
    elif isinstance(value, list):
        for v in value:
            out += walk_files(v)
    return out


@pytest.mark.waits(T4)
def test_pt_38_one_folder_is_given_to_trace_as_one_folder(worlds: Any, tmp_path: Path) -> None:
    """PT.38: `PATH` is a file or a folder; a folder's files are each digested."""
    world = worlds()
    world.trace(**docs.control(world.key))
    paths = docs.trace_files(tmp_path / "rotated", 3)
    job = world.wait(world.read("langsmith", [tmp_path / "rotated"], docs.FLAGS).must_be(202).json["name"])
    assert job["status"] == "done", f"waits on {T4}: {world.log(job['name'])}"
    assert world.trace_calls("import")[0]["argv"][:2] == ["langsmith", str(tmp_path / "rotated")]
    held = json.loads((read_folder(world) / "read.json").read_text(encoding="utf-8"))
    assert {f["sha256"] for f in walk_files(held)} >= {f17.sha256(p) for p in paths}


@pytest.mark.waits(T4)
@pytest.mark.parametrize("rows,missed,line", [(7, 3, "7 conversations from your traces, 3 did not resolve"),
                                              (1204, 37, "1,204 conversations from your traces, 37 did not resolve")])
def test_pt_38_the_reads_line_takes_traces_two_counts(worlds: Any, tmp_path: Path, rows: int, missed: int, line: str) -> None:
    """PT.38: the read's line takes Trace's two counts from `import.json`, `rows` and
    `outcomes.missed`, with every other count in the document a different number."""
    world = worlds()
    control = docs.control(world.key)
    control["import"]["document"] = docs.import_document(rows=rows, outcomes={"met": rows - missed - 5, "missed": missed}, no_outcome=5,
                                                         counts={"conversations": rows + 41, "selected": rows + 17, "no_episode": 3,
                                                                 "several_roots": 2, "never_ended": 6})
    world.trace(**control)
    job = world.wait(world.read("langsmith", docs.trace_files(tmp_path / "exports"), docs.FLAGS).must_be(202).json["name"])
    assert job["status"] == "done", f"waits on {T4}: {world.log(job['name'])}"
    record = world.api.get(f"/production/{READ}").must_be(200).json
    assert (record["conversations"], record["did_not_resolve"]) == (rows, missed)
    said = f17.answer_text(importlib.import_module(text.WORDS).production_read(record))
    assert said.startswith(f"read {READ}: {line}"), said
    assert "read by Trace's langsmith reader; " + text.READ_SECOND_LINE in said
    assert said.endswith(f"/production {READ}") or f"next /production {READ}" in said


# ---------------------------------------------------------------- PT.39

@pytest.mark.waits(T4)
def test_pt_39_nothing_is_changed_nothing_leaves_and_nothing_is_spent(worlds: Any, tmp_path: Path) -> None:
    """PT.39: across a read job, every file under the system's folder and every given trace file
    is byte for byte as before; every file the job writes is under
    `<home>/production/reads/<read>/`; no connection leaves loopback; no model is called and
    nothing is spent."""
    world = worlds()
    world.trace(**docs.control(world.key))
    paths = docs.trace_files(tmp_path / "exports")
    folder, exports, home, store = (f17.snapshot(world.folder), f17.snapshot(tmp_path / "exports"), f17.snapshot(world.home),
                                    f17.snapshot(world.store))
    job = world.wait(world.read("langsmith", paths, docs.FLAGS).must_be(202).json["name"])
    assert job["status"] == "done", f"waits on {T4}: {world.log(job['name'])}"
    assert f17.moved(folder, f17.snapshot(world.folder)) == [], "the read changed the system's folder"
    assert f17.moved(exports, f17.snapshot(tmp_path / "exports")) == [], "the read changed a trace file or wrote beside one"
    assert f17.moved(store, f17.snapshot(world.store)) == [], "the read wrote into the system's Prove store"
    written = [p for p in f17.moved(home, f17.snapshot(world.home)) if (world.home / p).is_file()]
    stray = [p for p in written if not p.startswith(f"production/reads/{READ}/") and not p.startswith(f"jobs/{job['name']}/")]
    assert stray == [], f"the read wrote outside its own folder: {stray}"
    assert all(f17.loopback(host) for host in world.backend.outbound()), world.backend.outbound()
    assert world.hosts.received() == [] and world.sweeps() == [] and world.commands("poisson-prove") == []
    assert job["progress"]["spent_usd"] in (None, "0", "0.00")


# ---------------------------------------------------------------- PT.40

@pytest.mark.waits(T4)
@pytest.mark.parametrize("reader", ["braintrust", "deepeval", "junit", "no-such-reader"])
def test_pt_40_a_reader_trace_does_not_list_is_not_a_conversation_reader(worlds: Any, tmp_path: Path, reader: str) -> None:
    """PT.40 (waits on Trace's conversation command): a reader not in the conversation
    command's `readers` answers `not_a_conversation_reader` with Trace's list, and runs no import.
    The word may come from O55 itself or end the job `failed`."""
    world = worlds()
    world.trace(**docs.control(world.key))
    reply = world.read(reader, docs.trace_files(tmp_path / "exports"), docs.FLAGS)
    wanted = text.REASONS["not_a_conversation_reader"].format(list="langsmith, otel")
    if reply.status == 202:
        job = world.wait(reply.json["name"])
        assert job["status"] == "failed", f"a read by {reader} went on"
        assert wanted in " ".join(world.log(job["name"])), f"waits on {T4}: {world.log(job['name'])}"
    else:
        reply.must_be_error(409, "refused", "not_a_conversation_reader")
        assert reply.json["sentence"] == wanted, f"waits on {T4}: {reply.json['sentence']}"
    assert world.trace_calls("import") == [], "an import ran"
    assert world.api.items(f"/systems/{world.s}/production") == []
    asked = world.trace_calls("conversation")
    assert asked and "--readers" in asked[0]["argv"], "Trace was not asked which readers it takes"


@pytest.mark.waits(T4)
def test_pt_40_a_reader_trace_lists_is_taken(worlds: Any, tmp_path: Path) -> None:
    """PT.40: the lab holds no list of its own; a reader is taken when Trace's command lists
    it."""
    world = worlds()
    control = docs.control(world.key)
    control["readers"] = ["langsmith", "otel", "langfuse"]
    world.trace(**control)
    job = world.wait(world.read("langfuse", docs.trace_files(tmp_path / "exports"), docs.FLAGS).must_be(202).json["name"])
    assert job["status"] == "done", f"waits on {T4}: {world.log(job['name'])}"
    assert world.trace_calls("import")[0]["reader"] == "langfuse"


# ---------------------------------------------------------------- PT.41

@pytest.mark.waits(T4)
@pytest.mark.parametrize("code,stderr", [
    (1, "error: several service.version values in the files: 1.4.0, 1.4.1\n  next: poisson-trace import otel traces --store trace-store "
        "--run NAME --select attr:service.version=1.4.0\n  next: poisson-trace import otel traces --store trace-store --run NAME "
        "--select attr:service.version=1.4.1\n"),
    (2, "usage: poisson-trace import langsmith FILE [FILE ...]\npoisson-trace import langsmith: error: the following arguments are "
        "required: --outcome-from\n"),
    (1, "error: --case-from input needs each conversation's input, and none holds one\n")])
def test_pt_41_traces_refusal_ends_the_job_failed_with_traces_own_lines(worlds: Any, tmp_path: Path, code: int, stderr: str) -> None:
    """PT.41: Trace's exit 1 or 2 ends the job `failed` with Trace's own line as the last log
    line, and leaves no read record. The log ends with every line Trace wrote to standard
    error, in order, and nothing after. A line with no personal value and no key in it, as
    these are, is logged as Trace wrote it; one that quotes a trace file is logged with those
    values masked, since every client reads a job's log."""
    world = worlds()
    control = docs.control(world.key)
    control["import"] = {"exit": code, "stderr": stderr}
    world, paths, job = reading(lambda **kw: world, tmp_path, control=control)
    assert world.trace_calls("import"), f"waits on {T4}: no import was run: {world.log(job['name'])}"
    assert job["status"] == "failed"
    lines = [line.rstrip() for line in stderr.splitlines() if line.strip()]
    logged = [line.rstrip() for line in world.log(job["name"])]
    assert logged[-len(lines):] == lines, f"the log does not end with Trace's own lines: {logged[-len(lines) - 1:]}"
    assert world.api.items(f"/systems/{world.s}/production") == [], "a refused read left a record"
    world.api.get(f"/production/{READ}").must_be_error(404, "not_found")
    assert not (read_folder(world) / "read.json").exists()


# ---------------------------------------------------------------- PT.42

@pytest.mark.parametrize("address", ["langsmith:my-project", "braintrust:proj/exp", "weave:entity/project", "langsmith:"])
@pytest.mark.waits(READS_ON)
def test_pt_42_a_services_address_is_not_a_file(world: Any, tmp_path: Path, address: str) -> None:
    """PT.42: a path given as a service's address answers `bad_request`, `not_a_file`, with
    its fixed sentence; no Trace pull runs and no request leaves the machine."""
    [path] = docs.trace_files(tmp_path / "exports", 1)
    for paths in ([address], [str(path), address]):
        reply = world.read(address.split(":")[0], paths, docs.FLAGS)
        reply.must_be_error(400, "bad_request", "not_a_file")
        assert reply.json["sentence"] == text.REASONS["not_a_file"]
    assert world.commands("poisson-trace") == [], "Trace was run"
    assert jobs_of(world) == []
    assert all(f17.loopback(host) for host in world.backend.outbound()), world.backend.outbound()
    assert text.banned_in(text.REASONS["not_a_file"]) == []


# ---------------------------------------------------------------- PT.43

def listed(world: Any, read: str = READ) -> list[dict]:
    return world.api.get(f"/production/{read}").must_be(200).json["failures"]


@pytest.mark.waits(T4)
def test_pt_43_exactly_the_missed_conversations_newest_first(worlds: Any, tmp_path: Path) -> None:
    """PT.43: O57 lists exactly the read's conversations whose outcome Trace wrote as `missed`,
    newest first, each with the listed facts and no other field. A conversation that never
    ended and has no outcome is not listed."""
    world, paths, job = read_ok(worlds, tmp_path)
    failures = listed(world)
    assert len(failures) == 3, f"{len(failures)} listed: the fixture holds 3 missed of 7"
    for got, wanted in zip(failures, docs.FAILURES):
        assert set(got) == set(text.FAILURE_KEYS), sorted(set(got) ^ set(text.FAILURE_KEYS))
        assert got["started"].replace("T", " ").startswith(wanted["started"]), (got["started"], wanted["started"])
        assert {k: got[k] for k in ("ended", "steps", "tool_calls", "kind", "case")} == \
            {k: wanted[k] for k in ("ended", "steps", "tool_calls", "kind", "case")}
        assert isinstance(got["n"], int) and got["n"] >= 1
    assert len({f["n"] for f in failures}) == 3
    record = world.api.get(f"/production/{READ}").json
    assert (record["conversations"], record["did_not_resolve"], record["reader"]) == (7, 3, "langsmith")
    [item] = world.api.items(f"/systems/{world.s}/production")
    assert set(item) == set(text.READ_ITEM_KEYS) and item["name"] == READ and item["did_not_resolve"] == 3


@pytest.mark.waits(T4)
def test_pt_43_a_read_with_none_answers_no_failures(worlds: Any, tmp_path: Path) -> None:
    """PT.43: a read with none answers `no_failures`."""
    world = worlds()
    control = docs.control(world.key)
    control["import"]["rows"] = [r for r in docs.rows() if r["outcome"] != "missed"]
    control["import"]["document"] = docs.import_document(rows=4, outcomes={"met": 3, "missed": 0})
    world, paths, job = reading(lambda **kw: world, tmp_path, control=control)
    assert job["status"] == "done", f"waits on {T4}: {world.log(job['name'])}"
    reply = world.api.get(f"/production/{READ}")
    reply.must_be_error(409, "refused", "no_failures")
    assert reply.json["sentence"] == text.REASONS["no_failures"]
    world.pick(READ, 1).must_be_error(409, "refused", "no_failures")


@pytest.mark.waits(T4)
@pytest.mark.unit
def test_pt_43_the_list_is_worded_with_its_facts_and_all_goes_past_twenty(worlds: Any, tmp_path: Path) -> None:
    """PT.43: the list's lines; `--all` lists past the first 20."""
    world = worlds()
    control = docs.control(world.key)
    control["import"]["rows"] = [docs.row(i, "missed", source_id=f"sess-PLANTED-{100 + i}", started_at=f"2026-11-24T10:{i:02d}:00Z",
                                          kind="tool_error", steps=3 + i) for i in range(25)]
    world, paths, job = reading(lambda **kw: world, tmp_path, control=control)
    assert job["status"] == "done", f"waits on {T4}: {world.log(job['name'])}"
    record = world.api.get(f"/production/{READ}").must_be(200).json
    assert len(record["failures"]) == 25
    words = importlib.import_module(text.WORDS)
    short, whole = words.production_list(record), words.production_list(record, all=True)
    assert f17.answer_text(short).startswith(f"did not resolve {READ}, newest first")
    assert len(short.rows) == 20 and len(whole.rows) == 25, (len(short.rows), len(whole.rows))
    assert "2026-11-24 10:24" in f17.answer_text(short) and "2026-11-24 10:00" not in f17.answer_text(short)
    assert "--all" in f17.answer_text(short) and f"/production pick {READ} " in f17.answer_text(short)


# ---------------------------------------------------------------- PT.44

@pytest.mark.waits(T4)
@pytest.mark.unit
def test_pt_44_no_id_and_no_text_is_in_a_list_and_an_unsafe_case_is_a_digest(worlds: Any, tmp_path: Path) -> None:
    """PT.44: with markers planted as trace, span, session and user ids, and in customer text, no
    list line holds one; a case value outside `^[A-Za-z0-9_.-]{1,80}$` is shown as `sha256:` and
    12 hex. (The MCP result and the chat's lines are held in their own files.)"""
    world, paths, job = read_ok(worlds, tmp_path)
    record = world.api.get(f"/production/{READ}").must_be(200)
    reads = world.api.get(f"/systems/{world.s}/production").must_be(200)
    words = importlib.import_module(text.WORDS)
    said = [record.raw.decode(), reads.raw.decode(), f17.answer_text(words.production_list(record.json)),
            f17.answer_text(words.production_read(record.json)), json.dumps(world.job(job["name"])), "\n".join(world.log(job["name"]))]
    for what, marker in [*docs.NEVER_KEPT.items(), *[(f"a planted {k}", v) for k, values in docs.PLANTED.items() for v in values],
                         ("a source id", "sess-PLANTED"), ("a customer's name", docs.NAME)]:
        for one in said:
            assert marker not in one, f"{what} is in a list, a record or a log line: {marker}"
    cases = [f["case"] for f in record.json["failures"]]
    assert cases == [f["case"] for f in docs.FAILURES], cases
    assert "input:9f2c5a7714de" not in record.raw.decode() and "a case with spaces" not in record.raw.decode()
    held = f17.all_text(read_folder(world))
    assert docs.SESSION_ID in held, "the read's own folder does not hold the source ids a pick needs"
    assert docs.SESSION_ID not in f17.all_text(world.home / "jobs"), "a source id is in a job's files"


@pytest.mark.waits(T4)
@pytest.mark.unit
def test_pt_44_a_session_id_is_never_shown_as_the_case(worlds: Any, tmp_path: Path) -> None:
    """A planted mistake: a session id is shown as the case in the list."""
    world, paths, job = read_ok(worlds, tmp_path)
    for failure, wanted in zip(listed(world), docs.FAILURES):
        assert failure["case"] != wanted["source_id"] and "sess-" not in str(failure["case"])
        assert text.SAFE_NAME.match(failure["case"]) or failure["case"].startswith("sha256:")
