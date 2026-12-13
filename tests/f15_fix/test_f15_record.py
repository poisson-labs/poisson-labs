"""The fix record: FP.30 to FP.33."""

from __future__ import annotations

import json
import shlex
from typing import Any

import pytest

import f15_documents as docs
import f15_support as f15
from f15_support import FIX_SCHEMA, RECORD_KEYS, SELECTING_RUN, TRACE_DIRECTIONS, TRACE_VERDICTS, loads_exact, same_document

pytestmark = pytest.mark.server

#: The fix record's keys, after the contract's record keys.
KEYS = ["system", "plan", "started", "failing_from", "scenarios", "old", "new", "baseline", "max_mde", "same_seeds",
        "left_out_by_choice", "verdict", "direction", "trace", "comparison", "recorded", "stopped", "ran", "not_read"]
ANSWERS = [name for name, doc in docs.TRACE.items() if doc["schema"] == f15.FIX_CHECK_SCHEMA and doc["verdict"] in TRACE_VERDICTS]


def made(worlds: Any, document: str, **options: Any) -> tuple[Any, dict, Any]:
    world = worlds(trace={"document": f"trace/{document}", "exit": 0}, **options)
    plan, job = world.run()
    assert job["status"] == "done", world.log(job["name"])
    return world, job, world.fix(job["name"]).must_be(200)


# ---------------------------------------------------------------- FP.30

@pytest.mark.parametrize("document", ANSWERS)
def test_fp_30_the_record_carries_traces_document_whole(worlds: Any, document: str) -> None:
    world, job, reply = made(worlds, document)
    record = reply.exact
    printed = loads_exact(world.document(f"trace/{document}"))
    assert same_document(record["trace"], printed), "trace is not fix_check.json whole and unchanged"
    assert record["verdict"] == printed["verdict"] and record["direction"] == printed["direction"]
    assert record["verdict"] in TRACE_VERDICTS and record["direction"] in TRACE_DIRECTIONS
    assert record["not_read"] is None


def test_fp_30_the_verdict_is_traces_and_not_the_comparisons(worlds: Any) -> None:
    world, job, reply = made(worlds, "different_less.json")
    record = reply.json
    comparison = world.api.get(f"/comparisons/{record['comparison']}").must_be(200).json
    assert comparison["verdict"] not in ("different", None), "the fixture's comparison does not say something else"
    assert record["verdict"] == "different" and record["direction"] == "failed less in new"


def test_fp_30_the_record_is_section_6_1s(worlds: Any) -> None:
    world, job, reply = made(worlds, "left_out.json")
    record = reply.json
    assert reply.first_key == "schema" and record["schema"] == FIX_SCHEMA
    assert list(record)[1:7] == RECORD_KEYS or set(RECORD_KEYS) <= set(record)
    assert set(record) == {"schema", *RECORD_KEYS, *KEYS}, sorted(set(record) ^ {"schema", *RECORD_KEYS, *KEYS})
    assert record["name"] == job["name"] and f15.ID.match(record["id"]) and record["id"].startswith("fix_")
    assert record["tenant"] == "local" and record["system"] == "cs-agents" and record["plan"] == job["name"]
    assert record["started"] == job["started"]
    assert record["failing_from"] == {"name": f15.SELECTING, "run": SELECTING_RUN}
    assert record["scenarios"] == list(f15.FAILING)
    assert record["old"]["commit"]["sha"] == world.old_commit and record["new"]["commit"]["dirty"] is True
    assert record["baseline"]["name"] == f15.BASELINE and record["baseline"]["commit"]["sha"] == world.baseline_commit
    assert record["max_mde"] == "0.10" and record["same_seeds"] is True
    assert record["left_out_by_choice"] == 3, "Trace's own count under 'not re-run on the old version' is not copied"
    assert record["stopped"] is None and record["recorded"] == []
    assert "fix-check" in json.dumps(record["ran"]) and "diff" in json.dumps(record["ran"])
    # Each line names the store it read with `--store`, so it runs as printed
    # (test_f15_ran_store.py); that is the one path on this machine a line may name.
    for line in record["ran"]:
        words = shlex.split(line)
        assert words.count("--store") == 1, line
        rest = words[: words.index("--store")] + words[words.index("--store") + 2 :]
        assert str(world.store) not in " ".join(rest) and str(world.home) not in line, "ran names a path on this machine"
    assert world.fix(record["id"]).must_be(200).json == record, "the record is not served by its id"


# ---------------------------------------------------------------- FP.31

@pytest.mark.parametrize("document,reason,found", [("other_schema.json", "tool_too_new", "poisson-trace.fix-check/3"),
                                                   ("verdict_word.json", "verdict_word", "fixed")])
def test_fp_31_a_document_the_lab_does_not_read(worlds: Any, document: str, reason: str, found: str) -> None:
    """A document of Trace's own family at a higher number is newer than the lab reads:
    `tool_too_new`. A word outside Trace's three is `verdict_word`."""
    world, job, reply = made(worlds, document)
    record = reply.exact
    assert record["verdict"] is None and record["direction"] is None
    assert record["not_read"] == {"reason": reason, "found": found}
    assert same_document(record["trace"], loads_exact(world.document(f"trace/{document}"))), "the document is not carried all the same"
    listed = next(f for f in world.fixes().must_be(200).json["items"] if f["name"] == job["name"])
    assert listed["verdict"] is None


@pytest.mark.parametrize("schema", ["acme.fix-report/1", "poisson-trace.where/1", "poisson-trace.fix-check", "fix-check/3"])
def test_fp_31_an_id_of_no_family_the_lab_reads_is_schema_and_not_too_new(worlds: Any, schema: str) -> None:
    """Only the fix-check family at a higher number is `tool_too_new`. Any other id the lab does
    not know is `schema`, as it was: nothing says a newer lab would read it."""
    world = worlds()
    printed = json.loads(world.document("trace/other_schema.json"))
    printed["schema"] = schema
    (world.f15 / "documents" / "trace" / "other_family.json").write_text(json.dumps(printed), encoding="utf-8")
    world.trace(document="trace/other_family.json", exit=0)
    plan, job = world.run()
    assert job["status"] == "done", world.log(job["name"])
    record = world.fix(job["name"]).must_be(200).json
    assert record["verdict"] is None and record["direction"] is None
    assert record["not_read"] == {"reason": "schema", "found": schema}


# ---------------------------------------------------------------- FP.32

#: The keys outside `trace` that may hold a number: counts of records. A cost is a money string
#: and a time a UTC string, so neither is written as a number.
COUNTS = ("left_out_by_choice", "seed")


@pytest.mark.parametrize("document", ["different_less.json", "too_small.json", "left_out.json", "thousands.json", "underscores.json"])
def test_fp_32_no_number_outside_trace_but_a_count(worlds: Any, document: str) -> None:
    """The recordings the record lists are made by the lab's own recorder at the seam
    (`World(recorder="build")`), as FP.29's are."""
    world, job, reply = made(worlds, document, recorder="build")
    record = reply.exact
    assert record["recorded"], "the record holds no recording to look at"
    found = f15.numbers_outside({k: v for k, v in record.items() if k != "trace"}, lambda path, value: path[-1] in COUNTS)
    assert found == [], f"numbers outside trace that are not counts of records: {found}"
    printed = json.loads(world.document(f"trace/{document}"))
    outside = json.dumps({k: v for k, v in reply.json.items() if k != "trace"})
    for figure in (printed["limits"]["drop"], printed["difference"]["lo"], printed["test"]["p"], printed["consistency"]["kappa"],
                   printed["gap_seconds"]):
        assert figure is None or str(figure) not in outside, f"Trace's figure {figure} is outside trace"


def test_fp_32_no_key_that_starts_with_an_underscore_is_read(worlds: Any) -> None:
    """The job runs with the lab's own recorder at the seam (`World(recorder="build")`), as FP.32's
    other five do."""
    world, job, reply = made(worlds, "underscores.json", recorder="build")
    record = reply.exact
    printed = loads_exact(world.document("trace/underscores.json"))
    assert printed["_direction"] == "failed more in new" and "fixed" in printed["_verdict_line"]
    assert same_document(record["trace"], printed), "the underscore keys are not carried"
    assert record["verdict"] == "different" and record["direction"] == "failed less in new", "an underscore key was read"
    assert reply.json["left_out_by_choice"] == 0
    outside = json.dumps({k: v for k, v in reply.json.items() if k != "trace"})
    assert "verified" not in outside and "fixed:" not in outside


# ---------------------------------------------------------------- FP.33

def test_fp_33_the_ten_newest_and_the_eleventh_is_not_found(world: Any) -> None:
    empty = world.fixes().must_be(200).json
    assert empty["items"] == [] and empty["more_on_cloud"] is None and empty["schema"] == "poisson.api.list/1"
    names, ids = [], []
    for n in range(11):
        plan, job = world.run(failing_from=SELECTING_RUN)
        assert job["status"] == "done", world.log(job["name"])
        names.append(job["name"])
        ids.append(world.fix(job["name"]).must_be(200).json["id"])
        listed = world.fixes().must_be(200).json
        assert [f["name"] for f in listed["items"]] == list(reversed(names))[:10], "the list is not the newest first"
    assert len(listed["items"]) == 10
    assert listed["more_on_cloud"] is None, "an older fix check is named as Poisson Cloud's before a cloud call serves it"
    assert listed["next_cursor"] is None and listed["kind"] == "fix"
    assert names[0] not in [f["name"] for f in listed["items"]]
    world.fix(names[0]).must_be_error(404, "not_found")
    world.fix(ids[0]).must_be_error(404, "not_found")
    for name, id in zip(names[1:], ids[1:]):
        assert world.fix(name).must_be(200).json["id"] == id
        assert world.fix(id).must_be(200).json["name"] == name
    page = world.api.get(f"/systems/{world.s}/fixes", query={"limit": 4}).must_be(200).json
    assert [f["name"] for f in page["items"]] == list(reversed(names))[:4] and page["next_cursor"]


def test_fp_33_a_fix_that_is_not_there(world: Any) -> None:
    world.fix("cs-agents-fix-99").must_be_error(404, "not_found")
    world.api.get("/systems/no-such-system/fixes").must_be_error(404, "not_found")
