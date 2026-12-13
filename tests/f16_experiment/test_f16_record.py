"""EX.17 to EX.20: the experiment's record, through the server's loader."""

from __future__ import annotations

import json
from typing import Any

import pytest

import f16_documents as documents
import f16_text as text
from f16_support import ExLab, loads_exact, numbers_outside, q, same_document, strings

QUESTION = "would the smaller model be worse on refunds by 10 points or more?"


# ---------------------------------------------------------------- EX.17

def test_ex_17_the_record_carries_proves_document_whole(lab: ExLab) -> None:
    """EX.17: O50 carries Prove's document whole as `prove`, and `verdict` and `sentence` equal
    its own."""
    doc = documents.diff("worse", sentence="Prove's sentence, with 13 of 48 and a limit of 9.6 points.")
    printed, _ = lab.diff(doc, documents.check("worse"))
    plan, job = lab.run(question=QUESTION)
    reply = lab.experiment(job["name"]).must_be(200)
    record = reply.json
    assert reply.first_key == "schema" and record["schema"] == "poisson.api.experiment/1"
    assert same_document(reply.exact["prove"], loads_exact(printed)), "`prove` is not Prove's document, whole and unchanged"
    assert record["verdict"] == "worse" and record["sentence"] == doc["sentence"]
    assert record["not_read"] is None and record["stopped"] is None
    assert job["result"]["name"] == record["name"] == job["name"] and job["result"]["id"] == record["id"]
    assert record["id"].startswith("exp_")
    assert lab.experiment(record["id"]).must_be(200).json == record


def test_ex_17_the_record_has_section_6s_keys(lab: ExLab) -> None:
    """EX.17: the contract's record keys, then the experiment's own."""
    plan, job = lab.run(question=QUESTION)
    record = lab.experiment(job["name"]).must_be(200).json
    for key in (*text.RECORD_KEYS, *text.EXPERIMENT_KEYS):
        assert key in record, key
    assert record["system"] == lab.fx.system and record["plan"] == plan["name"]
    assert record["question"] == QUESTION and record["max_mde"] == "0.10"
    assert record["arms"] == plan["experiment"]["arms"]
    assert sorted(record["scenarios"]) == sorted(plan["experiment"]["scenarios"])
    assert record["replicates"] == plan["experiment"]["replicates"]
    assert set(record["runs"]) == {"a", "b"}
    a, b = lab.made()
    for side, made in (("a", a), ("b", b)):
        assert set(record["runs"][side]) >= {"run", "commit"}
        run = lab.api.get(f"/runs/{q(record['runs'][side]['run'])}").must_be(200).json
        assert run["prove"]["run_id"] == made["run_id"], f"runs.{side} is not side {side}'s run"
    assert set(text.TESTED_KEYS) <= set(record["tested"])
    assert record["tested"]["conversations"] == 2 * len(record["scenarios"]) * record["replicates"]
    assert record["started"]["plan"] == plan["name"] and record["started"]["client"] == "cli"
    assert a["run_id"] in record["ran"] and b["run_id"] in record["ran"] and "diff" in record["ran"]


@pytest.mark.parametrize("word", text.EIGHT)
def test_ex_17_each_of_the_eight_words_is_read_out(lab: ExLab, word: str) -> None:
    """EX.17: `verdict` and `sentence` are Prove's own, for each of the eight words."""
    doc = documents.diff(word)
    lab.diff(doc, documents.check(word))
    _, job = lab.run()
    record = lab.experiment(job["name"]).must_be(200).json
    assert (record["verdict"], record["sentence"], record["not_read"]) == (word, doc["sentence"], None)
    assert job["result"]["verdict"] == word and job["result"]["sentence"] == doc["sentence"]


@pytest.mark.parametrize("schema", ["poisson-prove.diff/2", "poisson-prove.diff/9"])
def test_ex_17_a_newer_document_is_not_read_and_is_too_new(lab: ExLab, schema: str) -> None:
    """EX.17: a diff document at a higher number than the lab reads gives `verdict: null` and
    `not_read`, `tool_too_new`, with the id it found. `not_read` also carries the server's
    `sentence` for `tool_too_new` (contract 1.2.12), so it holds three keys, not two."""
    lab.diff(documents.diff("worse", schema=schema), documents.check("worse"))
    _, job = lab.run()
    record = lab.experiment(job["name"]).must_be(200).json
    assert (record["verdict"], record["sentence"]) == (None, None)
    assert sorted(record["not_read"]) == ["found", "reason", "sentence"], record["not_read"]
    assert (record["not_read"]["reason"], record["not_read"]["found"]) == ("tool_too_new", schema)
    assert isinstance(record["not_read"]["sentence"], str) and schema in record["not_read"]["sentence"], record["not_read"]
    assert job["result"]["verdict"] is None
    listed = next(i for i in lab.experiments().must_be(200).json["items"] if i["name"] == job["name"])
    assert listed["verdict"] is None


@pytest.mark.parametrize("schema", ["acme.diff/1", "poisson-prove.check/1", "poisson-prove.diff", "diff/2"])
def test_ex_17_a_document_of_another_family_is_schema_and_not_too_new(lab: ExLab, schema: str) -> None:
    """EX.17: only the diff family at a higher number is `tool_too_new`. Any other id the lab
    does not know is `schema`, as it was."""
    lab.diff(documents.diff("worse", schema=schema), documents.check("worse"))
    _, job = lab.run()
    record = lab.experiment(job["name"]).must_be(200).json
    assert (record["verdict"], record["sentence"]) == (None, None)
    assert record["not_read"] == {"reason": "schema", "found": schema}
    assert job["result"]["verdict"] is None
    listed = next(i for i in lab.experiments().must_be(200).json["items"] if i["name"] == job["name"])
    assert listed["verdict"] is None


def test_ex_17_a_word_outside_the_eight_is_not_read(lab: ExLab) -> None:
    """EX.17: a document with a word outside the eight gives `verdict: null` and `not_read`."""
    lab.diff(documents.diff("better"), documents.check("better"))
    _, job = lab.run()
    record = lab.experiment(job["name"]).must_be(200).json
    assert (record["verdict"], record["sentence"]) == (None, None)
    assert record["not_read"]["reason"] == "verdict_word"
    outside = {k: v for k, v in record.items() if k not in ("prove", "not_read")}
    assert "better" not in set(strings(outside)), "a word that is not Prove's eight is in the record"


# ---------------------------------------------------------------- EX.18

def test_ex_18_the_list_holds_the_ten_newest_and_the_eleventh_is_not_found(lab: ExLab) -> None:
    """EX.18: O49 lists at most the 10 newest experiments with `more_on_cloud: null`; the
    eleventh answers 404."""
    made = []
    for n in range(11):
        _, job = lab.run(scenarios=["refund-simple"], question=f"question number {n}")
        assert job["status"] == "done", job
        made.append(job["name"])
        lab.backend.advance(60)
        if n == 2:
            listed = lab.experiments().must_be(200).json
            assert [i["name"] for i in listed["items"]] == made[::-1] and listed["more_on_cloud"] is None
    listed = lab.experiments().must_be(200).json
    assert listed["schema"] == "poisson.api.list/1" and listed["more_on_cloud"] is None
    assert [i["name"] for i in listed["items"]] == made[:0:-1], "the list is not the 10 newest, newest first"
    for item in listed["items"]:
        assert {"id", "name", "verdict", "sentence", "created_at"} <= set(item), item
        assert lab.experiment(item["name"]).must_be(200).json["id"] == item["id"]
    lab.experiment(made[0]).must_be_error(404, "not_found")
    lab.backend.restart()
    assert [i["name"] for i in lab.experiments().must_be(200).json["items"]] == made[:0:-1]
    lab.experiment(made[0]).must_be_error(404, "not_found")


def test_ex_18_with_none_the_list_is_empty(lab: ExLab) -> None:
    """EX.18: before any experiment the list is there, and empty."""
    listed = lab.experiments().must_be(200).json
    assert listed["items"] == [] and listed["more_on_cloud"] is None and listed["next_cursor"] is None
    lab.experiment(f"{lab.fx.system}-experiment-1").must_be_error(404, "not_found")


# ---------------------------------------------------------------- EX.19

def test_ex_19_an_experiment_is_not_a_change(lab: ExLab) -> None:
    """EX.19: no experiment is listed by O32, and none is counted in any part's `changes` on O18."""
    comparisons = lab.api.get(f"/systems/{lab.s}/comparisons").must_be(200).json
    nodes = lab.api.get(f"/systems/{lab.s}/map").must_be(200).json["nodes"]
    system = lab.api.get(f"/systems/{lab.s}").must_be(200).json
    measured = lab.api.get(f"/systems/{lab.s}/baseline").must_be(200).json["comparisons"]
    _, job = lab.run()
    assert job["status"] == "done", job
    after = lab.api.get(f"/systems/{lab.s}/comparisons").must_be(200).json
    assert [i["name"] for i in after["items"]] == [i["name"] for i in comparisons["items"]]
    assert job["name"] not in json.dumps(after)
    lab.api.get(f"/comparisons/{q(job['name'])}").must_be_error(404, "not_found")
    after_nodes = lab.api.get(f"/systems/{lab.s}/map").must_be(200).json["nodes"]
    assert {k: v["changes"] for k, v in after_nodes.items()} == {k: v["changes"] for k, v in nodes.items()}
    assert job["name"] not in json.dumps(after_nodes)
    assert lab.api.get(f"/systems/{lab.s}").must_be(200).json["latest"] == system["latest"]
    assert lab.api.get(f"/systems/{lab.s}/baseline").must_be(200).json["comparisons"] == measured


def test_ex_19_an_experiment_the_cap_stopped_is_not_a_change_either(lab: ExLab) -> None:
    """EX.19: nor is one the cap stopped on side `b`, which has a record."""
    before = [i["name"] for i in lab.api.get(f"/systems/{lab.s}/comparisons").must_be(200).json["items"]]
    lab.prove(run={"b": {"cost_each": "0.50"}})
    _, job = lab.run(cap_usd="1.00")
    assert job["stop_reason"] == "cap"
    assert [i["name"] for i in lab.api.get(f"/systems/{lab.s}/comparisons").must_be(200).json["items"]] == before
    lab.api.get(f"/comparisons/{q(job['name'])}").must_be_error(404, "not_found")


# ---------------------------------------------------------------- EX.20

#: Where a number of the lab's own may stand in the record: each is a count of records.
COUNTS = {("replicates",), ("tested", "scenarios"), ("tested", "conversations")}


def check_numbers(record: dict[str, Any]) -> None:
    for path, value in numbers_outside(record):
        assert path in COUNTS, f"{'.'.join(map(str, path))} holds the number {value}"
        assert isinstance(value, int), f"{'.'.join(map(str, path))} is {value!r}: a count is a whole number"
    for key in ("cost_usd",):
        cost = record["tested"][key]
        assert cost is None or (isinstance(cost, str) and text.MONEY.match(cost)), cost
    outside = json.dumps({k: v for k, v in record.items() if k not in ("prove", "sentence", "question")})
    for figure in documents.STATISTICS:
        assert figure not in outside, f"Prove's figure {figure} is in the record outside `prove`"


def test_ex_20_no_number_outside_prove_is_a_statistic(lab: ExLab) -> None:
    """EX.20: no key of the record outside `prove` holds a number that is not a count of records,
    a cost or a time."""
    lab.diff(documents.diff("worse"), documents.check("worse"))
    _, job = lab.run(question="would it be worse by 0.0961 or by 0.0951?")
    record = lab.experiment(job["name"]).must_be(200).json
    assert record["max_mde"] == "0.10", "the size of change is the person's own string, kept as given"
    check_numbers(record)
    assert record["tested"]["cost_usd"] is not None
    for item in lab.experiments().must_be(200).json["items"]:
        check_numbers({**item, "tested": {"cost_usd": None}})


def test_ex_20_nor_in_a_record_the_cap_stopped(lab: ExLab) -> None:
    """EX.20: the same holds for a record with no verdict."""
    lab.prove(run={"b": {"cost_each": "0.50"}})
    _, job = lab.run(cap_usd="1.00")
    check_numbers(lab.experiment(job["name"]).must_be(200).json)
