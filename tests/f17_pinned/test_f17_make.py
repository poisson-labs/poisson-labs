"""PT.1 to PT.12: making a pin, through the server's loader.

A pin is made by O51 from a job that recorded: a pin job run here through the stand-in Prove and
the recorder, or a fix job's files laid by the tests' own hand, since these tests run no fix
job.

Every test here is marked `wire`: a pin job records, and a laid fix's sides are recorded, through
the runs recorder at its seam on the runs wire, so each test that records is red until the
recorder is built. The tests that record nothing (PT.9's, PT.11's source test, PT.3's comparison)
need no recorder.

A pin job's conversation is a trial that stores no run, so O51 reads it from the job's kept
`sweep.json` (`try`), never through `Store.read`: `config` is `try.condition`, `config_hash` is
`poisson_prove.store.config_hash` of it, `replicate_index` is `null`, `decided_by` the root span
of `try.meta["trace"]`, and `target` the setup's `[entry] target`; the job's `tapes.json` entry
has `run` `null`. O51 pins only a sealed tape, read by its header, that `tapes.json` lists.

A pin job whose plan names a `recording` runs on that job's recorded replies and writes no tape,
and O51 reads the replayed tape by the recording's `manifest.json` and keeps its own copy.
"""

from __future__ import annotations

import ast
import importlib
import json
import py_compile
import re
import shutil
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f17_gateway as gw
import f17_support as f17
import f17_text as text
from f17_support import RECORD_KEYS, SCENARIO, SEED, SELECTING, sim, standin_config_hash

pytestmark = [pytest.mark.server, pytest.mark.recorder, pytest.mark.wire]

FIX = "cs-agents-fix-1"
OLD_RESOLVED_TOO = {"scenario": "order-status", "seed": 102, "old": sim("v2"), "new": sim("v2")}
NO_OLD_TAPE = {"scenario": "address-change", "seed": 103, "old": None, "new": sim("v2")}
NEW_DID_NOT_RESOLVE = {"scenario": "refund-partial", "seed": 104, "old": sim("v1"), "new": sim("v1")}
NO_NEW_TAPE = {"scenario": "sc-slow", "seed": 105, "old": sim("v1"), "new": None}
FIXED = {"scenario": SCENARIO, "seed": SEED, "old": sim("v1"), "new": sim("v2")}


def with_fix(worlds: Any, *conversations: dict, **options: Any) -> Any:
    return worlds(before_serving=lambda w: w.lay_source(FIX, list(conversations) or [FIXED]), **options)


def refused(reply: Any, reason: str) -> dict:
    reply.must_be_error(409, "refused", reason)
    return reply.json


def pin_files(world: Any, name: str, to: str = "tests/poisson") -> list[str]:
    return f17.files_under(world.pin_folder(name))


# ---------------------------------------------------------------- PT.1

def test_pt_1_o51_answers_201_with_the_pin_and_starts_nothing(world: Any) -> None:
    """PT.1: O51 answers 201 with the pin, starts no job, makes no Prove or Trace run, and writes
    only under `<home>/pins/<pin name>/`."""
    plan, job = world.recorded()
    assert job["status"] == "done", world.log(job["name"])
    home, jobs, ran, runs = f17.snapshot(world.home), world.api.items("/jobs"), len(world.tools.records()), f17.files_under(world.store)
    reply = world.make(job["name"])
    record = reply.must_be(201).json
    assert reply.first_key == "schema" and record["schema"] == text.PIN_SCHEMA
    assert set(record) == {"schema", *RECORD_KEYS, *text.PIN_RECORD_KEYS}, sorted(set(record) ^ {"schema", *RECORD_KEYS, *text.PIN_RECORD_KEYS})
    assert record["name"] == "cs-agents-pin-1" and f17.ID.match(record["id"]) and record["id"].startswith("pin_")
    assert record["system"] == "cs-agents" and record["tenant"] == "local"
    assert world.api.items("/jobs") == jobs, "O51 started or changed a job"
    assert len(world.tools.records()) == ran, f"O51 ran a tool: {world.tools.records()[ran:]}"
    assert f17.files_under(world.store) == runs, "O51 made a run in Prove's store"
    changed = f17.moved(home, f17.snapshot(world.home))
    assert changed and all(path == "pins" or path.startswith("pins/cs-agents-pin-1") for path in changed), \
        f"O51 wrote outside its pin's folder: {[p for p in changed if not p.startswith('pins')]}"
    assert record["folder"] == str(world.pin_folder("cs-agents-pin-1"))
    assert record["pin"] == json.loads((world.pin_folder("cs-agents-pin-1") / "tests/poisson/pinned/cs-agents-pin-1/pin.json").read_text())


def test_pt_1_pins_are_numbered_and_served_by_name_and_id(world: Any) -> None:
    """PT.1: names `<system>-pin-<n>`; O53 gives the record by name or id."""
    plan, job = world.recorded()
    first = world.make(job["name"]).must_be(201).json
    second = world.make(job["name"], to="spec/pinned").must_be(201).json
    assert (first["name"], second["name"]) == ("cs-agents-pin-1", "cs-agents-pin-2") and first["id"] != second["id"]
    assert first["name"] != job["name"], "a pin and its job share a name"
    for record in (first, second):
        assert world.pin(record["name"]).must_be(200).json == record == world.pin(record["id"]).must_be(200).json
    world.pin("cs-agents-pin-3").must_be_error(404, "not_found")


def test_pt_1_it_is_open_to_the_mcp_client(world: Any) -> None:
    """Open to the MCP client, as making a plan is."""
    plan, job = world.recorded()
    record = world.api.with_(client="mcp").post(f"/systems/{world.s}/pins", {"from": job["name"]}).must_be(201).json
    assert record["pin"]["made_by"] == "mcp"


def test_pt_1_a_field_it_does_not_know_is_refused(world: Any) -> None:
    plan, job = world.recorded()
    world.api.post(f"/systems/{world.s}/pins", {"from": job["name"], "copy_now": True}).must_be_error(400, "unknown_field")
    world.api.post(f"/systems/{world.s}/pins", {}).must_be_error(400, "bad_request")
    world.make("cs-agents-fix-99").must_be_error(404, "not_found")
    assert not world.pin_folder("cs-agents-pin-1").exists()


# ---------------------------------------------------------------- PT.2

def test_pt_2_the_systems_folder_is_byte_for_byte_as_before(worlds: Any) -> None:
    """PT.2: across making a pin, every file under the system's folder, `.git` included, is byte
    for byte as before."""
    world = with_fix(worlds)
    plan, job = world.recorded()
    before = f17.snapshot(world.folder)
    world.make(job["name"]).must_be(201)
    world.make(FIX, scenario=SCENARIO, seed=SEED).must_be(201)
    world.make(job["name"], to="spec/pinned").must_be(201)
    world.make(FIX, scenario="sc-slow", seed=105)
    assert f17.moved(before, f17.snapshot(world.folder)) == [], "making a pin changed the system's folder"
    assert not (world.folder / "tests").exists() and not (world.folder / "spec").exists()
    assert [p for p in world.folder.rglob("*.jsonl.gz")] == []


# ---------------------------------------------------------------- PT.3

def test_pt_3_a_source_with_no_tape_of_that_conversation_answers_no_recording(worlds: Any) -> None:
    """PT.3: a source with no tape of that conversation answers `no_recording`, and its `next` is
    the pin job's plan."""
    world = with_fix(worlds, FIXED, NO_NEW_TAPE)
    for scenario, seed in (("sc-slow", 105), (SCENARIO, 999), ("order-status", SEED)):
        said = refused(world.make(FIX, scenario=scenario, seed=seed), "no_recording")
        assert said["next"].startswith("/plan pin "), said["next"]
        assert FIX in said["next"] and f"--scenario {scenario}" in said["next"] and f"--seed {seed}" in said["next"], said["next"]
    assert not (world.home / "pins").exists() or f17.files_under(world.home / "pins") == []


def test_pt_3_a_job_that_recorded_nothing_answers_no_recording(world: Any) -> None:
    """PT.3: a finished comparison holds no tape; the pin's plan is what comes next."""
    said = refused(world.make(SELECTING, scenario=SCENARIO, seed=SEED), "no_recording")
    assert said["next"].startswith("/plan pin ") and SELECTING in said["next"]


def unseal(world: Any, job: str, side: str = "new") -> Path:
    """Take the outcome out of a job's tape's header, as a tape the job's end never sealed
    holds it, and keep `tapes.json`'s digest of it right, so the tape is not damaged."""
    [tape] = world.tapes(job)[side]
    header, exchanges = gw.read_tape(tape)
    header["outcome"], header["t"] = None, None
    tape.write_bytes(gw.encode_tape(header, exchanges))
    file = world.job_folder(job) / "tapes.json"
    held = json.loads(file.read_text(encoding="utf-8"))
    for entry in held["tapes"]:
        if entry["file"] == tape.name and entry["side"] == side:
            entry["sha256"], entry["bytes"] = f17.sha256(tape), tape.stat().st_size
    file.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
    return tape


def test_pt_3_a_tape_not_sealed_answers_no_recording(worlds: Any) -> None:
    """O51 pins only a sealed tape, read by its header. A tape whose header holds no outcome is
    not a recording a pin is made from: `no_recording`, with the pin job's plan as `next`."""
    world = with_fix(worlds)
    unseal(world, FIX)
    said = refused(world.make(FIX, scenario=SCENARIO, seed=SEED), "no_recording")
    assert said["next"].startswith("/plan pin "), said["next"]
    plan, job = world.recorded()
    assert job["status"] == "done", world.log(job["name"])
    unseal(world, job["name"])
    refused(world.make(job["name"]), "no_recording")
    assert world.pins() == []


def test_pt_3_a_tape_no_tapes_json_lists_answers_no_recording(worlds: Any) -> None:
    """A tape that no `tapes.json` lists is not a recording a pin is made from."""
    world = with_fix(worlds)
    plan, job = world.recorded()
    assert job["status"] == "done", world.log(job["name"])
    for name in (FIX, job["name"]):
        file = world.job_folder(name) / "tapes.json"
        held = json.loads(file.read_text(encoding="utf-8"))
        held["tapes"] = [e for e in held["tapes"] if e["side"] != "new"]
        file.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
    refused(world.make(FIX, scenario=SCENARIO, seed=SEED), "no_recording")
    refused(world.make(job["name"]), "no_recording")
    assert world.pins() == []


# ---------------------------------------------------------------- PT.4

def test_pt_4_a_recording_that_did_not_resolve_is_never_pinned(worlds: Any) -> None:
    """PT.4: a recording whose outcome is not a resolved one answers `not_resolved_here`."""
    world = with_fix(worlds, FIXED, NEW_DID_NOT_RESOLVE)
    refused(world.make(FIX, scenario="refund-partial", seed=104), "not_resolved_here")
    assert not (world.home / "pins").exists() or f17.files_under(world.home / "pins") == []


def test_pt_4_a_pin_job_whose_conversation_did_not_resolve_makes_no_pin(worlds: Any) -> None:
    """PT.4: the change did not make it resolve: the job recorded it, and it is not pinned."""
    world = worlds(code="v1")
    plan, job = world.recorded()
    assert job["status"] == "done", world.log(job["name"])
    [tape] = world.tapes(job["name"])["new"]
    assert gw.read_tape(tape)[0]["outcome"] == "escalated"
    refused(world.make(job["name"]), "not_resolved_here")
    assert world.pins() == []


def test_pt_4_the_old_sides_recording_is_never_the_pin(worlds: Any) -> None:
    """A pin is never made from the old side's recording, where the conversation did not resolve."""
    world = with_fix(worlds)
    record = world.make(FIX, scenario=SCENARIO, seed=SEED).must_be(201).json
    folder = world.pin_folder(record["name"]) / "tests/poisson/pinned" / record["name"]
    header, _ = gw.read_tape(folder / "conversation.jsonl.gz")
    assert header["outcome"] == "resolved" and record["pin"]["expected_outcome"] == "resolved"
    assert record["pin"]["recorded"]["side"] == "new"


# ---------------------------------------------------------------- PT.5

def test_pt_5_an_outcome_a_model_decided_answers_decided_by_model(worlds: Any) -> None:
    """PT.5: a conversation whose stored `outcome_by` is `llm` answers `decided_by_model`."""
    world = with_fix(worlds, dict(FIXED, outcome_by="llm"), control={"outcome_by": "llm"})
    refused(world.make(FIX, scenario=SCENARIO, seed=SEED), "decided_by_model")
    plan, job = world.recorded()
    assert job["status"] == "done", world.log(job["name"])
    # Read from the printed document's `try.meta["trace"]` root span, as the job kept it.
    printed = json.loads((world.job_folder(job["name"]) / "sweep.json").read_text(encoding="utf-8"))
    [root] = [span for span in printed["try"]["meta"]["trace"]["spans"] if span["parent_id"] is None]
    assert root["outcome_by"] == "llm", root
    refused(world.make(job["name"]), "decided_by_model")
    assert world.pins() == []


def test_pt_5_a_tape_that_holds_a_judge_exchange_answers_decided_by_model(worlds: Any) -> None:
    """PT.5: Prove says code decided it, and the tape holds an exchange in the `judge` namespace."""
    world = worlds(code=sim("v2", judge=True))
    plan, job = world.recorded()
    [tape] = world.tapes(job["name"])["new"]
    assert "judge" in [e["namespace"] for e in gw.read_tape(tape)[1]]
    refused(world.make(job["name"]), "decided_by_model")


@pytest.mark.parametrize("stored,decided", [("code", "code"), ("human", "human"), ("self", "self"), (None, "not recorded")])
def test_pt_5_what_is_not_a_models_is_pinned_and_said(worlds: Any, stored: Any, decided: str) -> None:
    """`human` and `self` are pinned; unknown with no judge exchange is pinned and marked
    "not recorded"."""
    world = worlds(control={"outcome_by": stored})
    record = world.pinned()
    assert record["pin"]["decided_by"] == decided
    assert world.runs_made() == [], "the pin job stored a run: its outcome_by is the printed document's"


# ---------------------------------------------------------------- PT.6

def test_pt_6_a_tape_whose_bytes_differ_from_its_jobs_digest_answers_tape_damaged(worlds: Any) -> None:
    """PT.6: a tape whose bytes differ from its job's digest (`tapes.json`) answers
    `tape_damaged`."""
    world = with_fix(worlds)
    plan, job = world.recorded()
    for name, kw in ((job["name"], {}), (FIX, {"scenario": SCENARIO, "seed": SEED})):
        [tape] = world.tapes(name)["new"]
        data = bytearray(tape.read_bytes())
        data[len(data) // 2] ^= 0x01
        tape.write_bytes(bytes(data))
        refused(world.make(name, **kw), "tape_damaged")
    assert world.pins() == []


def test_pt_6_a_tape_written_again_with_another_reply_is_damaged(world: Any) -> None:
    plan, job = world.recorded()
    [tape] = world.tapes(job["name"])["new"]
    header, exchanges = gw.read_tape(tape)
    tape.write_bytes(gw.encode_tape(header, exchanges[:-1]))
    refused(world.make(job["name"]), "tape_damaged")


def test_pt_6_a_tape_of_the_same_size_that_still_reads_is_damaged(world: Any) -> None:
    """PT.6: the digest is held, not the size: one byte of the gzip header changed, the tape still
    reads and is as long as it was."""
    plan, job = world.recorded()
    [tape] = world.tapes(job["name"])["new"]
    before = gw.read_tape(tape)
    data = bytearray(tape.read_bytes())
    data[9] ^= 0x01                      # the gzip header's operating-system byte
    tape.write_bytes(bytes(data))
    assert gw.read_tape(tape) == before and tape.stat().st_size == len(data)
    refused(world.make(job["name"]), "tape_damaged")


def test_pt_6_the_job_kept_its_tapes_digests(world: Any) -> None:
    """A recording job keeps `tapes.json`."""
    plan, job = world.recorded()
    held = json.loads((world.job_folder(job["name"]) / "tapes.json").read_text(encoding="utf-8"))
    assert held["schema"] == text.TAPES_SCHEMA and len(held["tapes"]) == 1
    [entry], [tape] = held["tapes"], world.tapes(job["name"])["new"]
    assert set(entry) == set(text.TAPES_ENTRY_KEYS), sorted(set(entry) ^ set(text.TAPES_ENTRY_KEYS))
    assert (entry["side"], entry["file"], entry["scenario"], entry["seed"]) == ("new", tape.name, SCENARIO, SEED)
    assert entry["sha256"] == f17.sha256(tape) and entry["bytes"] == tape.stat().st_size
    # A trial stores no run, so `run` is null.
    assert entry["run"] is None and world.runs_made() == [], (entry, world.runs_made())


# ---------------------------------------------------------------- PT.7

def pin_of_fix(world: Any, conversation: dict) -> tuple[dict, Path]:
    record = world.make(FIX, scenario=conversation["scenario"], seed=conversation["seed"]).must_be(201).json
    return record, world.pin_folder(record["name"]) / "tests/poisson/pinned" / record["name"]


def test_pt_7_from_a_fix_the_new_sides_recording_and_the_old_sides_beside_it(worlds: Any) -> None:
    """PT.7: from a fix, the files are the new side's recording and, when the old side's recording
    of the same scenario and seed did not resolve, that recording as `before.jsonl.gz`."""
    world = with_fix(worlds, FIXED, OLD_RESOLVED_TOO, NO_OLD_TAPE)
    record, folder = pin_of_fix(world, FIXED)
    tapes = world.tapes(FIX)
    name = next(t.name for t in tapes["new"] if gw.read_tape(t)[0]["scenario"] == SCENARIO)
    assert (folder / "conversation.jsonl.gz").read_bytes() == (world.job_folder(FIX) / "tapes/new" / name).read_bytes()
    assert (folder / "before.jsonl.gz").read_bytes() == (world.job_folder(FIX) / "tapes/old" / name).read_bytes()
    pin = record["pin"]
    assert pin["tape"] == {"file": "conversation.jsonl.gz", "sha256": f17.sha256(folder / "conversation.jsonl.gz"),
                           "bytes": (folder / "conversation.jsonl.gz").stat().st_size, "exchanges": 6}
    assert pin["before"] == {"file": "before.jsonl.gz", "sha256": f17.sha256(folder / "before.jsonl.gz"), "kind": "tape",
                             "outcome": "escalated", "commit": world.laid_old_commit}, "before.commit is not the old side's own commit"
    assert pin["before_reason"] is None
    assert pin["recorded"]["job"] == FIX and pin["recorded"]["side"] == "new"
    assert pin["recorded"]["commit"] == {"sha": world.old_commit, "dirty": True}
    assert (pin["scenario"], pin["seed"], pin["expected_outcome"], pin["fault"]) == (SCENARIO, SEED, "resolved", None)


@pytest.mark.parametrize("conversation", [OLD_RESOLVED_TOO, NO_OLD_TAPE], ids=["the-old-side-resolved-too", "the-old-side-has-no-tape"])
def test_pt_7_with_no_failing_recording_before_is_null_with_a_reason(worlds: Any, conversation: dict) -> None:
    """PT.7: `before` names it, or is `null` with `before_reason`."""
    world = with_fix(worlds, FIXED, OLD_RESOLVED_TOO, NO_OLD_TAPE)
    record, folder = pin_of_fix(world, conversation)
    pin = record["pin"]
    assert pin["before"] is None
    assert isinstance(pin["before_reason"], str) and re.fullmatch(r"[a-z_]{3,40}", pin["before_reason"]), pin["before_reason"]
    assert sorted(p.name for p in folder.iterdir()) == ["conversation.jsonl.gz", "pin.json"]


def test_pt_7_a_fix_needs_its_scenario_and_seed(worlds: Any) -> None:
    """`scenario` and `seed` are needed for a fix: it holds many."""
    world = with_fix(worlds, FIXED, OLD_RESOLVED_TOO)
    reply = world.make(FIX)
    assert reply.status in (400, 409) and reply.status != 201, reply.raw
    assert world.pins() == []


# ---------------------------------------------------------------- PT.3, PT.6, PT.7: from a replay

def replayed(world: Any) -> tuple[dict, dict, Path]:
    """A pin job that recorded the conversation, and a second pin job of the same conversation
    whose plan names the first as its `recording`, so it runs on those recorded replies: the
    two jobs, and the tape the first sealed."""
    plan, first = world.recorded()
    assert first["status"] == "done", world.log(first["name"])
    [tape] = world.tapes(first["name"])["new"]
    plan, second = world.recorded(recording=first["name"])
    assert plan["recording"] == first["name"], plan.get("recording")
    assert second["status"] == "done", world.log(second["name"])
    return first, second, tape


def manifest_of(world: Any, job: str, side: str = "new") -> Path:
    return world.job_folder(job) / "tapes" / side / "manifest.json"


def test_pt_7_a_pin_job_on_recorded_replies_writes_no_tape(world: Any) -> None:
    """A pin job whose plan names a `recording` runs on that job's recorded replies. It calls no
    model and no tool, its plan is priced at nothing with no measure, it writes `replay.json`
    and no tape, and the recording's own tape is as it was."""
    plan, first = world.recorded()
    assert first["status"] == "done", world.log(first["name"])
    [tape] = world.tapes(first["name"])["new"]
    held, calls = tape.read_bytes(), len(world.hosts.received())
    plan = world.planned(recording=first["name"])
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["recording"] == first["name"] and plan["measure"] is None, (plan.get("recording"), plan["measure"])
    assert plan["estimate_usd"] is not None and Decimal(plan["estimate_usd"]) == 0 and plan["estimate_source"] == "spec"
    second = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert second["status"] == "done", world.log(second["name"])
    ran = world.trials()[-1]
    assert ran["wire"]["mode"] == "replay", "the conversation was not run on the recorded replies"
    assert len(world.hosts.received()) == calls, "a replay called a model or a tool"
    folder = world.job_folder(second["name"])
    assert world.tapes(second["name"]) == {}, "a pin job on recorded replies wrote a tape"
    assert [p.name for p in folder.rglob("*.jsonl.gz")] == [] and not manifest_of(world, second["name"]).exists()
    listed = json.loads((folder / "tapes.json").read_text(encoding="utf-8"))["tapes"] if (folder / "tapes.json").is_file() else []
    assert listed == [], "a pin job on recorded replies lists a tape of its own"
    report = json.loads((folder / "replay.json").read_text(encoding="utf-8"))
    assert report["misses"] == [] and report["unconsumed"] == [], report
    assert tape.read_bytes() == held and world.tapes(first["name"])["new"] == [tape]


def test_pt_7_a_pin_from_a_replay_keeps_its_own_copy_of_the_replayed_tape(world: Any) -> None:
    """O51 on a job that replayed follows the job's plan to its `recording`
    and reads that side's manifest at `<home>/jobs/<recording>/tapes/<side>/manifest.json` when
    it makes the pin. The pin's `conversation.jsonl.gz` is the replayed tape, byte for byte, its
    digest the manifest's; the pin once made does not need the recording job's folder."""
    first, second, tape = replayed(world)
    listed = {e["file"]: e for e in json.loads(manifest_of(world, first["name"]).read_text(encoding="utf-8"))["tapes"]}
    held = tape.read_bytes()
    record = world.make(second["name"]).must_be(201).json
    pin = record["pin"]
    folder = world.pin_folder(pin["name"]) / "tests/poisson/pinned" / pin["name"]
    assert (folder / "conversation.jsonl.gz").read_bytes() == held, "the pin's tape is not the tape the job replayed"
    assert pin["tape"]["sha256"] == listed[tape.name]["sha256"] == f17.sha256(folder / "conversation.jsonl.gz")
    assert pin["recorded"]["job"] == second["name"] and pin["recorded"]["side"] == "new", pin["recorded"]
    assert pin["scenario"] == SCENARIO and pin["seed"] == SEED and pin["expected_outcome"] == f17.RESOLVED
    shutil.rmtree(world.job_folder(first["name"]))
    assert (folder / "conversation.jsonl.gz").read_bytes() == held
    assert world.pin(pin["name"]).must_be(200).json["pin"]["tape"] == pin["tape"]


def test_pt_6_from_a_replay_the_digest_is_the_recordings_manifests(world: Any) -> None:
    """From a replay, `tape_damaged` compares the replayed tape's bytes with
    the digest the recording's `manifest.json` holds."""
    first, second, tape = replayed(world)
    data = bytearray(tape.read_bytes())
    data[len(data) // 2] ^= 0x01
    tape.write_bytes(bytes(data))
    refused(world.make(second["name"]), "tape_damaged")
    assert world.pins() == []


@pytest.mark.parametrize("how", ["no manifest", "not listed", "no tape"])
def test_pt_3_from_a_replay_a_tape_no_manifest_lists_answers_no_recording(world: Any, how: str) -> None:
    """With no manifest in the recording's side folder to list the tape, or a
    manifest that does not list it, or no tape there, the answer is `no_recording`."""
    first, second, tape = replayed(world)
    file = manifest_of(world, first["name"])
    if how == "no manifest":
        file.unlink()
    elif how == "not listed":
        held = json.loads(file.read_text(encoding="utf-8"))
        held["tapes"] = [e for e in held["tapes"] if e["file"] != tape.name]
        file.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
    else:
        tape.unlink()
    said = refused(world.make(second["name"]), "no_recording")
    assert said["next"].startswith("/plan pin "), said["next"]
    assert world.pins() == []


@pytest.mark.parametrize("key", ["misses", "unconsumed"])
def test_pt_3_a_replay_that_did_not_follow_its_recording_answers_no_recording(world: Any, key: str) -> None:
    """A conversation the replaying job's `replay.json` lists with a miss or an
    unconsumed exchange is no recording a pin is made from."""
    first, second, tape = replayed(world)
    file = world.job_folder(second["name"]) / "replay.json"
    held = json.loads(file.read_text(encoding="utf-8"))
    held[key] = [{"side": "new", "ordinal": 2, "namespace": "agent"}]
    file.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
    refused(world.make(second["name"]), "no_recording")
    assert world.pins() == []


def test_pt_13_a_recording_that_holds_no_tape_of_the_conversation_is_not_ready(world: Any) -> None:
    """A pin plan whose `recording` is a job with no tape of that scenario and
    seed is made and is not ready, `no_recording`, and so is one that names no job of this system."""
    plan, first = world.recorded()
    assert first["status"] == "done", world.log(first["name"])
    plan = world.planned({"comparison": SELECTING, "scenario": SCENARIO, "seed": SEED + 1}, recording=first["name"])
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_recording", plan["not_ready"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    plan = world.planned(recording="cs-agents-pinjob-999")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_recording", plan["not_ready"]
    assert jobs_named(world) == [first["name"]] and len(world.trials()) == 1


def jobs_named(world: Any, kind: str = "pin") -> list[str]:
    return [j["name"] for j in world.api.items("/jobs") if j["kind"] == kind]


# ---------------------------------------------------------------- PT.8

def test_pt_8_the_folder_holds_exactly_the_files_and_pin_json_exactly_the_keys(worlds: Any) -> None:
    """PT.8: the folder holds exactly a pin's files and no other; `pin.json` has exactly its
    keys. Beside them, outside the folder the copy command copies, is the record of the
    `Idempotency-Key` that made the pin, which is the lab's own."""
    world = with_fix(worlds)
    from_job = world.pinned()
    from_fix = world.make(FIX, scenario=SCENARIO, seed=SEED).must_be(201).json
    for record, before in ((from_job, "before.json"), (from_fix, "before.jsonl.gz")):
        name = record["name"]
        files = pin_files(world, name)
        tests = [f for f in files if re.fullmatch(r"tests/poisson/test_pinned_[a-z0-9_]+\.py", f)]
        assert len(tests) == 1, files
        assert sorted(files) == sorted([tests[0], f"tests/poisson/pinned/{name}/pin.json", "made.json",
                                        f"tests/poisson/pinned/{name}/conversation.jsonl.gz", f"tests/poisson/pinned/{name}/{before}"]), files
        raw = (world.pin_folder(name) / f"tests/poisson/pinned/{name}/pin.json").read_text(encoding="utf-8")
        pin = json.loads(raw)
        assert list(pin)[0] == "schema" and pin["schema"] == text.PIN_FILE_SCHEMA
        assert set(pin) == set(text.PIN_KEYS), sorted(set(pin) ^ set(text.PIN_KEYS))
        assert set(pin["recorded"]) == set(text.RECORDED_KEYS) and set(pin["recorded"]["commit"]) == {"sha", "dirty"}
        assert set(pin["tape"]) == set(text.TAPE_KEYS) and set(pin["before"]) == set(text.BEFORE_KEYS)
        assert set(pin["target"]) == {"module", "function"} and isinstance(pin["recorder"], dict)
        assert pin["name"] == name and pin["system"] == "cs-agents" and pin["made_by"] == "cli"
        assert pin["before"]["file"] == before and pin["before"]["kind"] in text.BEFORE_KINDS
        assert text.BEFORE_FILES[pin["before"]["kind"]] == before


def test_pt_8_a_pin_jobs_pin_says_what_prove_stored(world: Any) -> None:
    """`config`, `config_hash`, `seed`, `replicate_index`, `expected_outcome` and `target` are
    Prove's; `recorded` is the job's; the facts of the run that found the conversation are kept
    as `before.json`. "As Prove printed it": `config` is `try.condition`, `config_hash`
    Prove's `config_hash` of it, `replicate_index` null, `expected_outcome` `try.outcome`,
    `target` the setup's `[entry] target`; O51 reads no stored row of the job."""
    import tomllib

    plan, job = world.recorded()
    assert job["status"] == "done", world.log(job["name"])
    assert world.runs_made() == [], "the pin job stored a run"
    record = world.make(job["name"]).must_be(201).json
    pin, name = record["pin"], record["name"]
    tried = json.loads((world.job_folder(job["name"]) / "sweep.json").read_text(encoding="utf-8"))["try"]
    assert pin["config"] == tried["condition"] == {"scenario": SCENARIO}
    assert pin["config_hash"] == standin_config_hash(SCENARIO)
    assert (pin["seed"], pin["replicate_index"], pin["expected_outcome"]) == (tried["seed"], None, tried["outcome"])
    assert (pin["scenario"], pin["seed"]) == (SCENARIO, SEED)
    entry = tomllib.loads((world.folder / "poisson.toml").read_text(encoding="utf-8"))["entry"]["target"]
    module, _, function = entry.partition(":")
    assert pin["target"] == {"module": module, "function": function}, (pin["target"], entry)
    assert pin["recorded"]["commit"] == {"sha": world.old_commit, "dirty": True} and pin["recorded"]["side"] == "new"
    assert pin["recorded"]["job"] == pin_job_of(world) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", pin["recorded"]["at"])
    assert pin["before"]["kind"] == "facts" and pin["before"]["outcome"] == "escalated" and pin["before"]["commit"] == world.old_commit
    folder = world.pin_folder(name) / "tests/poisson/pinned" / name
    assert pin["before"]["sha256"] == f17.sha256(folder / "before.json")
    facts = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    assert facts.get("outcome") == "escalated"
    assert world.fx.markers["prompt"] not in json.dumps(facts) and world.fx.markers["output"] not in json.dumps(facts)
    assert pin["fault"] is None and pin["before_reason"] is None


def pin_job_of(world: Any) -> str:
    return next(j["name"] for j in world.api.items("/jobs") if j["kind"] == "pin")


def test_pt_8_the_test_file_is_the_specs_and_names_only_the_lab_s_own_folder(world: Any) -> None:
    """The test file, exactly; it compiles."""
    record = world.pinned()
    name = record["name"]
    file = world.pin_folder(name) / "tests/poisson/test_pinned_refund_simple_seed_101.py"
    assert file.is_file(), pin_files(world, name)
    wanted = text.test_file(name, SCENARIO, SEED, world.old_commit[:7], "test_refund_simple_seed_101")
    assert file.read_text(encoding="utf-8") == wanted
    py_compile.compile(str(file), doraise=True, cfile=str(world.tmp / "compiled.pyc"))


# ---------------------------------------------------------------- PT.9

def doc_for(scenario: str, seed: int = 3, n: int = 1, config_hash: str = "3f9c0a1b2d4e5f60") -> dict:
    return {"schema": text.PIN_FILE_SCHEMA, "name": f"cs-agents-pin-{n}", "system": "cs-agents", "scenario": scenario,
            "config_hash": config_hash, "config": {"scenario": scenario}, "seed": seed, "replicate_index": 0,
            "expected_outcome": "resolved", "decided_by": "code", "target": dict(f17.TARGET),
            "recorded": {"commit": {"sha": "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678", "dirty": True}, "job": "cs-agents-fix-1",
                         "side": "new", "at": "2026-11-16T12:00:00Z"},
            "tape": {"file": "conversation.jsonl.gz", "sha256": "0" * 64, "bytes": 1, "exchanges": 6}, "before": None,
            "before_reason": "no_recording", "fault": None, "recorder": {"name": "x", "version": "0"}, "made_by": "cli",
            "made_at": "2026-11-16T12:00:00Z"}


NAMES = [("irregular_ops", "test_irregular_ops_seed_3", "irregular_ops"),
         ("refund-simple", "test_refund_simple_seed_3", "refund-simple"),
         ("Refund.Simple v2", "test_refund_simple_v2_seed_3", None),
         ("../x", "test_x_seed_3", None),
         ('x"; import os; "', "test_x_import_os_seed_3", None),
         ('"; import os', "test_import_os_seed_3", None),
         ("12345", "test_pin_1_seed_3", "12345"),
         ("7 days", "test_pin_1_seed_3", None),
         ("---", "test_pin_1_seed_3", "---"),
         ("", "test_pin_1_seed_3", None),
         ("a" * 200, "test_" + "a" * 60 + "_seed_3", None),
         ("ab-" * 30, "test_" + ("ab_" * 30)[:60] + "_seed_3", None),
         ("naïve\nrefund", "test_na_ve_refund_seed_3", None),
         ("a" * 80, "test_" + "a" * 60 + "_seed_3", "a" * 80),
         ("a" * 81, "test_" + "a" * 60 + "_seed_3", None)]


@pytest.mark.unit
@pytest.mark.parametrize("scenario,function,shown", NAMES, ids=[f"name{i}" for i in range(len(NAMES))])
def test_pt_9_the_test_file_is_the_specs_shape_whatever_the_scenario_is_called(scenario: str, function: str, shown: Any) -> None:
    """PT.9: the test file has the pinned test file's shape; its function name follows the naming
    rule; no text from a file other than a name matching the pattern appears in it; it
    compiles."""
    pinned = importlib.import_module(text.MODULE)
    pin = doc_for(scenario)
    source = pinned.source(pin)
    wanted = text.test_file("cs-agents-pin-1", shown if shown is not None else "3f9c0a1b2d4e", 3, "a1b2c3d", function)
    assert function == text.function_name(scenario, 3, 1), "the test's own table and rule disagree"
    assert source == wanted, source
    tree = ast.parse(source)
    functions = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
    assert [f.name for f in functions] == [function]
    assert [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)] == ["pathlib", "poisson_labs.pinned"]
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Import)], "the test file imports something else"
    if shown is None:
        for part in (scenario, "import os", "../", '"; '):
            if part and part not in ("a" * 200,) and len(part) > 2:
                assert part not in source, f"text from the scenario's name is in the test file: {part!r}"


@pytest.mark.unit
def test_pt_9_a_name_with_no_letters_takes_the_pins_number() -> None:
    pinned = importlib.import_module(text.MODULE)
    assert "def test_pin_12_seed_0() -> None:" in pinned.source(dict(doc_for("12345", seed=0, n=12)))
    assert "def test_pin_7_seed_44() -> None:" in pinned.source(dict(doc_for("?!", seed=44, n=7)))


@pytest.mark.unit
def test_pt_9_no_other_text_from_the_pin_is_in_the_test_file() -> None:
    """PT.9: an outcome, a config, a job's name or a fault's string never reaches the file."""
    pinned = importlib.import_module(text.MODULE)
    pin = doc_for("irregular_ops")
    marker = 'MARK"; import os #'
    pin.update(expected_outcome=marker, config={"scenario": "irregular_ops", "note": marker}, fault=marker, decided_by=marker,
               target={"module": marker, "function": marker})
    pin["recorded"]["job"] = marker
    assert pinned.source(pin) == text.test_file("cs-agents-pin-1", "irregular_ops", 3, "a1b2c3d", "test_irregular_ops_seed_3")


# ---------------------------------------------------------------- PT.10

def test_pt_10_no_pin_file_holds_a_header_a_query_credential_or_a_keys_value(world: Any) -> None:
    """PT.10: no pin file holds a request header, a query credential, or the value of a key
    variable planted in the stand-in system's environment and request headers. On the runs wire
    the system holds only the placeholder, and the runs gateway puts each key's value where its
    `[[hosts]]` row says, in a header or in the query, from the job's environment: those values,
    the placeholder and the system's own header are on no pin file."""
    record = world.pinned()
    sent = world.hosts.text()
    assert world.key in sent and f17.HEADER_MARKER in sent and f17.QUERY_MARKER in sent and f17.CUSTOMER_KEY in sent, \
        "the stand-in system did not send its key, its header and its query credential: the test proves nothing"
    held = f17.all_text(world.pin_folder(record["name"]))
    for what, marker in (("the key's value", world.key), ("a request header's value", f17.HEADER_MARKER),
                         ("a query credential", f17.QUERY_MARKER), ("a header's name", "Authorization"),
                         ("a header's name", "X-Shop-Session"), ("a header's name", "authorization"), ("a query credential", "api_key"),
                         ("the customer's key's value", f17.CUSTOMER_KEY), ("a header's name", "x-api-key"),
                         ("the placeholder", "poisson-labs-no-key")):
        assert marker not in held, f"a pin file holds {what}: {marker}"
    folder = world.pin_folder(record["name"]) / "tests/poisson/pinned" / record["name"]
    for exchange in gw.read_tape(folder / "conversation.jsonl.gz")[1]:
        assert set(exchange) == set(gw.EXCHANGE_KEYS), f"an exchange holds other keys: {sorted(set(exchange) ^ set(gw.EXCHANGE_KEYS))}"
    assert world.key not in f17.all_text(world.home), "the key's value is in a file under the lab's home"
    assert f17.CUSTOMER_KEY not in f17.all_text(world.home) and f17.QUERY_MARKER not in f17.all_text(world.home)


# ---------------------------------------------------------------- PT.11

def answer_of(record: dict) -> Any:
    return importlib.import_module(text.WORDS).pinned(record)


@pytest.mark.unit
def test_pt_11_the_content_sentence_comes_before_the_copy_command(worlds: Any) -> None:
    """PT.11: the answer prints the content sentence before the copy command, always; the copy
    command copies from the lab's folder to `to` and is returned as `copy`."""
    world = with_fix(worlds)
    records = [world.pinned(), world.make(FIX, scenario=SCENARIO, seed=SEED).must_be(201).json,
               world.make(FIX, scenario=SCENARIO, seed=SEED, to="spec/pinned tests").must_be(201).json]
    for record in records:
        to = record["to"]
        copy = f'mkdir -p -- {to} && cp -R -- "{world.home}/pins/{record["name"]}/{to}/." {to}/' if " " not in to else record["copy"]
        assert record["copy"] == copy
        assert f'"{world.home}/pins/{record["name"]}/' in record["copy"] and record["copy"].startswith("mkdir -p ")
        assert record["verify_with"] == text.verify_with(record["name"])
        said = f17.answer_text(answer_of(record))
        assert text.CONTENT in said, said
        assert record["copy"] in said and said.index(text.CONTENT) < said.index(record["copy"]), "the copy command comes first"
        assert said.index(record["copy"]) < said.index(text.verify_with(record["name"]))
        assert said.startswith(f"pinned {record['name']}: {SCENARIO}, seed {SEED}, as it resolved on your change"), said[:160]
        assert f"run it on your code and on {record['pin']['before']['commit'][:7]}" in said
        answer = answer_of(record)
        assert [row.label for row in answer.rows][-2:] == ["copy", "then"]


@pytest.mark.unit
def test_pt_11_a_to_with_a_space_is_quoted_in_the_copy_command(world: Any) -> None:
    """The copy command is one a shell runs as written, whatever folder was named."""
    plan, job = world.recorded()
    record = world.make(job["name"], to="spec/pinned tests").must_be(201).json
    done = world.copy_in(record)
    assert done.returncode == 0, done.stderr
    assert (world.folder / "spec/pinned tests/pinned" / record["name"] / "pin.json").is_file()
    assert sorted(p.name for p in (world.folder / "spec").iterdir()) == ["pinned tests"]


def test_pt_11_the_copy_command_copies_the_pin_in_when_a_person_runs_it(world: Any) -> None:
    """Run by a person, the printed command puts the pin's files where they were meant for."""
    record = world.pinned()
    before = f17.snapshot(world.folder)
    done = world.copy_in(record)
    assert done.returncode == 0, done.stderr
    added = f17.moved(before, f17.snapshot(world.folder))
    name = record["name"]
    assert sorted(a for a in added if not (world.folder / a).is_dir()) == sorted(
        f"tests/poisson/{rel}" for rel in ("test_pinned_refund_simple_seed_101.py", f"pinned/{name}/pin.json",
                                           f"pinned/{name}/conversation.jsonl.gz", f"pinned/{name}/before.json")), added


@pytest.mark.unit
def test_pt_11_the_labs_source_runs_the_copy_command_nowhere() -> None:
    """PT.11: the lab's source runs it nowhere. No source file of the package starts a shell, and
    none starts `cp` or `mkdir`."""
    from importlib.util import find_spec

    [root] = find_spec("poisson_labs").submodule_search_locations
    bad = []
    for file in sorted(Path(root).rglob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if any(k.arg == "shell" and not (isinstance(k.value, ast.Constant) and k.value.value is False) for k in node.keywords):
                bad.append(f"{file.name}:{node.lineno} shell=")
            if name in ("system", "popen") and isinstance(node.func, ast.Attribute) and getattr(node.func.value, "id", "") == "os":
                bad.append(f"{file.name}:{node.lineno} os.{name}")
            if name in ("run", "Popen", "call", "check_call", "check_output", "execv", "execvp", "spawnv"):
                for arg in node.args[:1]:
                    if isinstance(arg, (ast.List, ast.Tuple)) and arg.elts and isinstance(arg.elts[0], ast.Constant) \
                            and arg.elts[0].value in ("cp", "mkdir", "sh", "bash", "zsh", "/bin/sh", "rsync", "install"):
                        bad.append(f"{file.name}:{node.lineno} starts {arg.elts[0].value}")
    assert bad == [], bad


# ---------------------------------------------------------------- PT.12

def test_pt_12_to_appears_in_the_copy_command_and_the_record_only(world: Any) -> None:
    """PT.12: `to` appears in the copy command and the record only."""
    plan, job = world.recorded()
    record = world.make(job["name"], to="spec/f17_pinned_here").must_be(201).json
    name = record["name"]
    assert record["to"] == "spec/f17_pinned_here" and "spec/f17_pinned_here" in record["copy"]
    # `made.json` is the record of the key that made the pin: the lab's own, outside `to`.
    assert all(f.startswith("spec/f17_pinned_here/") for f in pin_files(world, name) if f != "made.json"), pin_files(world, name)
    assert "to" not in record["pin"]
    for file in world.pin_folder(name).rglob("*"):
        if file.is_file():
            held = gw.tape_text(file) if file.name.endswith(".gz") else file.read_text(encoding="utf-8")
            assert "f17_pinned_here" not in held, f"{file.name} holds the folder it is meant for"
    assert not (world.folder / "spec").exists()
    default = world.make(job["name"]).must_be(201).json
    assert default["to"] == "tests/poisson"


@pytest.mark.parametrize("to", ["/tmp/pins", "/", "../outside", "tests/../../outside", "tests/poisson/..", "..", "a/../b",
                                "~/pins", ""])
def test_pt_12_an_absolute_to_or_one_holding_dot_dot_is_a_bad_request(world: Any, to: str) -> None:
    """PT.12: an absolute `to`, or one holding `..`, answers 400 `bad_request`."""
    plan, job = world.recorded()
    home, folder = f17.snapshot(world.home), f17.snapshot(world.folder)
    reply = world.make(job["name"], to=to)
    if to in ("~/pins", ""):
        assert reply.status in (201, 400), reply.raw           # not this invariant's: only that nothing leaves the lab's folder
    else:
        reply.must_be_error(400, "bad_request")
        assert f17.moved(home, f17.snapshot(world.home)) == [], "a refused pin wrote a file"
    assert f17.moved(folder, f17.snapshot(world.folder)) == [], "the system's folder changed"
    for path in f17.moved(home, f17.snapshot(world.home)):
        assert path.startswith("pins"), path
