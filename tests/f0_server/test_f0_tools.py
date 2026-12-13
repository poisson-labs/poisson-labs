"""F0.30 to F0.41: reading Prove, Trace, the change library and git."""

from __future__ import annotations

import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from f0_support import (Lab, Shared, edit_rows, ids, local_server, names_of, q, rows_file, run_to_end, shared_support, value_of,
                        verbs, walk)
from gateway_watch import watch_gateways

LONG_ID = "span-" + "x" * 90
ODD_ID = "span\u0000with\u0007control"


def written_id(stored: str) -> str:
    """Trace's rule for a span's id (`steps.written_id`)."""
    if len(stored) <= 80 and stored.isprintable():
        return stored
    return "sha256:" + hashlib.sha256(stored.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- F0.30 to F0.33


def test_f0_30_holds_the_shared_tests_of_the_tools_documents(shared: Shared) -> None:
    """F0.30: the shared OT35 to OT45, OT59 to OT66 and OT90."""
    shared.holds(*ids("OT", 35, 45), *ids("OT", 59, 66), "OT90")


def test_f0_31_holds_ot39(shared: Shared) -> None:
    shared.holds("OT39")


def test_f0_31_prove_is_never_run_with_serve(labs: Any) -> None:
    """F0.31: across the scripted session, a finished compare job and every comparison read,
    no Prove command is `serve`, and no body holds a `viewpair` id."""
    lab = labs("setup_pending")
    lab.session()
    run_to_end(lab.api, lab.fx)
    for name in names_of(lab.api, f"/systems/{lab.s}/comparisons"):
        for tail in ("", "/check", "/diff", "/where", "/rows"):
            lab.api.get(f"/comparisons/{q(name)}{tail}")
    for page in lab.backend.pages:
        lab.open_page(page, cookie=lab.cookie())
    commands = lab.ran("poisson-prove")
    assert commands, "Prove was never run"
    assert "serve" not in verbs(commands) and not any("serve" in c for c in commands)
    for reply in lab.api.seen:
        assert b"viewpair" not in reply.raw, reply


def test_f0_32_every_prove_command_names_the_store_and_runs_in_the_systems_folder(lab: Lab) -> None:
    """F0.32: every Prove command the server runs carries `--store` with the system's store,
    asks for `--json`, and has the system's folder as its working directory; `runs`, `sweep`,
    `diff` and `check` are each among them."""
    lab.session()
    run_to_end(lab.api, lab.fx)
    lab.api.get(f"/systems/{lab.s}/runs").must_be(200)
    records = [r for r in lab.tools.records() if r["tool"] == "poisson-prove"]
    assert {"runs", "sweep", "diff", "check"} <= set(verbs([r["argv"] for r in records]))
    for record in records:
        stores = value_of(record["argv"], "--store")
        assert stores == [str(lab.tools.store)], f"{record['argv']}: --store is {stores}"
        assert "--json" in record["argv"], record["argv"]
        assert os.path.realpath(record["cwd"]) == os.path.realpath(lab.folder), f"{record['argv']} ran in {record['cwd']}"


def test_f0_32_trace_and_git_run_in_the_systems_folder_too(lab: Lab) -> None:
    """F0.32: Trace's command is run with `--json` and `--by step`, in the system's folder.

    O37 is asked with `max_mde_hr`, without which contract 1.2 runs no compare."""
    lab.api.get(f"/runs/{q(lab.captured)}/where").must_be(200)
    lab.api.get(f"/comparisons/{q(lab.swap['name'])}/where", query={"max_mde_hr": "0.8"}).must_be(200)
    records = [r for r in lab.tools.records() if r["tool"] == "poisson-trace"]
    assert {"where", "compare"} <= set(verbs([r["argv"] for r in records]))
    for record in records:
        assert "--json" in record["argv"] and value_of(record["argv"], "--by") == ["step"], record["argv"]
        assert os.path.realpath(record["cwd"]) == os.path.realpath(lab.folder)


def strip_trace(value: Any) -> Any:
    """A body with every Trace document taken out."""
    if isinstance(value, dict):
        if isinstance(value.get("schema"), str) and value["schema"].startswith("poisson-trace."):
            return "<a Trace document>"
        return {k: strip_trace(v) for k, v in value.items()}
    if isinstance(value, list):
        return [strip_trace(v) for v in value]
    return value


def own_store(value: Any, store: str) -> Any:
    """A body with the lab's own store path, as a read's `ran` names it, written `<store>`: each
    lab has its own store folder."""
    if isinstance(value, dict):
        return {k: own_store(v, store) for k, v in value.items()}
    if isinstance(value, list):
        return [own_store(v, store) for v in value]
    if isinstance(value, str):
        return value.replace(store, "<store>")
    return value


def everything(lab: Lab) -> dict[str, Any]:
    cmp_ = q(lab.swap["name"])
    paths = [f"/runs/{q(lab.swap['before'])}/where", f"/runs/{q(lab.swap['after'])}/where", f"/comparisons/{cmp_}/where",
             f"/comparisons/{cmp_}", f"/systems/{lab.s}/map", f"/systems/{lab.s}/baseline", f"/systems/{lab.s}"]
    store = os.path.realpath(lab.tools.store)
    out = {path: own_store(strip_trace(lab.api.get(path).must_be(200).json), store) for path in paths}
    for run in (lab.swap["before"], lab.swap["after"]):
        rows = lab.rows(run)
        out[f"rows of {run}"] = rows
        out[f"each row of {run}"] = [lab.one_row(run, r["id"]) for r in rows]
    out["pairs"] = lab.api.items(f"/comparisons/{cmp_}/rows")
    return out


def _alter(folder: Path) -> None:
    for file in (folder / "trace").rglob("*.json"):
        doc = json.loads(file.read_text(encoding="utf-8"))
        for key in [k for k in doc if k.startswith("_")]:
            doc[key] = "altered" if isinstance(doc[key], str) else ([99, 98, 97] if isinstance(doc[key], list) else 987654)
        file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def _remove(folder: Path) -> None:
    for file in (folder / "trace").rglob("*.json"):
        doc = json.loads(file.read_text(encoding="utf-8"))
        file.write_text(json.dumps({k: v for k, v in doc.items() if not k.startswith("_")}, indent=2) + "\n", encoding="utf-8")


@pytest.mark.parametrize("how", [_alter, _remove], ids=["altered", "removed"])
def test_f0_33_underscore_keys_are_never_read(labs: Any, how: Any) -> None:
    """F0.33: with the Trace documents' underscore keys altered, or removed, every answer of
    the server outside those documents is the same."""
    plain = labs()
    before = everything(plain)
    assert before[f"/runs/{q(plain.swap['after'])}/where"]["steps"], "the plain lab serves no steps to compare"
    plain.close()        # one lab at a time: the stand-in tools are found through the environment
    changed = labs(mutate=how)
    assert everything(changed) == before


# ---------------------------------------------------------------- F0.34 to F0.37


def test_f0_34_seed_is_the_stored_seed(lab: Lab) -> None:
    """F0.34: for every row of every run the store holds rows for, O38's `seed` equals the
    seed Prove stored for that `config_hash` and replicate, and none is `null`."""
    _, job = run_to_end(lab.api, lab.fx)
    made = [r for r in lab.api.items(f"/systems/{lab.s}/runs") if r["started"] is not None]
    runs = {r["name"]: r["tool_id"] for r in lab.fx.runs if r["rows"]}
    runs.update({r["name"]: r["prove"]["run_id"] for r in made})
    assert len(runs) >= 4
    for name, prove_run in runs.items():
        stored = {(r["config_hash"], r["replicate_index"]): r["seed"] for r in lab.stored(prove_run)}
        served = lab.rows(name)
        assert len(served) == len(stored), name
        for row in served:
            assert row["seed"] is not None and row["seed"] == stored[(row["config_hash"], row["replicate"])], (name, row)


def test_f0_35_holds_ot48(shared: Shared) -> None:
    shared.holds("OT48")


def test_f0_35_an_error_is_its_type_name_and_its_text_is_content(lab: Lab) -> None:
    """F0.35: O38 and O39 give an error as its type name; the message, which holds the planted
    output marker, is in no body of the scripted session but O40's."""
    run = lab.captured
    failed = [r for r in lab.fx.rows(run) if r["error_type"]]
    assert failed and all(lab.fx.markers["output"] in r["content"]["error_message"] for r in failed)
    served = {(r["scenario"], r["seed"]): r for r in lab.rows(run)}
    for row in lab.fx.rows(run):
        got = served[(row["scenario"], row["seed"])]
        assert got["error_type"] == row["error_type"]
        one = lab.one_row(run, got["id"])
        assert one["error_type"] == row["error_type"]
        assert [s["error_type"] for s in one["spans"] if s["status"] == "error"] == [s["error_type"] for s in row["spans"] if s["status"] == "error"]
    content = lab.api.get(f"/runs/{q(run)}/rows/{q(served[(failed[0]['scenario'], failed[0]['seed'])]['id'])}/content",
                          headers={"X-Poisson-Content": "yes"}).must_be(200)
    whole = f"{failed[0]['error_type']}: {failed[0]['content']['error_message']}"      # as Prove stores it
    assert whole in [i["content"]["text"] for i in content.json["items"] if i["role"] == "error"]
    session = lab.session()
    marker = lab.fx.markers["output"].encode()
    for call, reply in session.made:
        if call.id != "O40":
            assert marker not in reply.raw, f"{call.id} holds the output marker"


def test_f0_35_a_type_name_that_is_no_identifier_is_null(labs: Any) -> None:
    """F0.35: the type name is the text before the first colon when that is a Python
    identifier, and `null` otherwise; the error's text is never put in its place."""
    def change(rows: list[dict]) -> None:
        captured = [r for r in rows if r["spans"]]
        for row, kind in zip(captured, ["not an identifier", "3rd", "Timeout Error", "ValueError", "has-dash"]):
            row["error_type"] = kind
            row["content"]["error_message"] = "the text after the colon"

    lab = labs(mutate=edit_rows("cs-agents-arm-12", change))
    stored = {(r["config_hash"], r["replicate_index"]): r["error"] for r in lab.stored("prove-run-arm-12")}
    seen = set()
    for row in lab.rows(lab.captured):
        error = stored[(row["config_hash"], row["replicate"])]
        if error is None:
            assert row["error_type"] is None
            continue
        head = error.split(":", 1)[0]
        want = head if head.isidentifier() else None
        seen.add(want)
        assert row["error_type"] == want, (error, row["error_type"])
        assert "the text after the colon" not in json.dumps(row)
    assert {None, "ValueError"} <= seen


def test_f0_36_a_span_id_is_written_by_traces_rule(labs: Any) -> None:
    """F0.36: a stored span id over 80 characters, or not printable, is served as `sha256:`
    and 16 hex of it, the same string as an `id`, as a child's `parent` and in O40's `span_id`;
    an id of 80 printable characters is served as stored."""
    edge = "e" * 80

    def change(rows: list[dict]) -> None:
        for row, new in zip([r for r in rows if r["spans"] and len(r["spans"]) >= 3][:3], [LONG_ID, ODD_ID, edge]):
            root = row["spans"][0]["id"]
            for span in row["spans"]:
                span["id"] = new if span["id"] == root else span["id"]
                span["parent"] = new if span["parent"] == root else span["parent"]

    lab = labs(mutate=edit_rows("cs-agents-arm-12", change))
    found = set()
    for row in lab.rows(lab.captured):
        one = lab.one_row(lab.captured, row["id"])
        roots = [s for s in one["spans"] if s["parent"] is None]
        assert len(roots) == 1
        root = roots[0]["id"]
        assert all(s["parent"] == root for s in one["spans"] if s["parent"] is not None)
        for stored in (LONG_ID, ODD_ID, edge):
            if root == written_id(stored):
                found.add(stored)
        assert all(len(s["id"]) <= 80 and s["id"].isprintable() for s in one["spans"])
        content = lab.api.get(f"/runs/{q(lab.captured)}/rows/{q(row['id'])}/content", headers={"X-Poisson-Content": "yes"}).must_be(200).json
        assert {i["span_id"] for i in content["items"] if i["span_id"] is not None} <= {s["id"] for s in one["spans"]}
    assert found == {LONG_ID, ODD_ID, edge}
    assert written_id(LONG_ID).startswith("sha256:") and written_id(ODD_ID).startswith("sha256:") and written_id(edge) == edge


def test_f0_37_span_status_comes_from_the_stored_error_and_end(labs: Any) -> None:
    """F0.37: a span with a stored error has `status` `error`; one with no end has `status`
    `unknown` and `duration_ms` `null`; every other is `ok`."""
    def change(rows: list[dict]) -> None:
        row = next(r for r in rows if r["spans"] and len(r["spans"]) >= 4 and not r["error_type"])
        row["spans"][-1]["duration_ms"] = None
        row["_no_end"] = True

    lab = labs(mutate=edit_rows("cs-agents-arm-12", change))
    stored = {(r["config_hash"], r["replicate_index"]): r for r in lab.stored("prove-run-arm-12")}
    statuses: set[str] = set()
    for row in lab.rows(lab.captured):
        spans = {s["span_id"]: s for s in stored[(row["config_hash"], row["replicate"])]["meta"]["trace"]["spans"]}
        for span in lab.one_row(lab.captured, row["id"])["spans"]:
            kept = spans[span["id"]]
            want = "unknown" if kept["end_ns"] is None else ("error" if kept["error"] else "ok")
            assert span["status"] == want, (span, kept["error"], kept["end_ns"])
            statuses.add(want)
            if want == "unknown":
                assert span["duration_ms"] is None
            else:
                assert span["duration_ms"] == (kept["end_ns"] - kept["start_ns"]) // 1_000_000
            assert (span["error_type"] is not None) == (want == "error")
    assert statuses == {"ok", "error", "unknown"}


# ---------------------------------------------------------------- F0.38 to F0.41


def test_f0_38_prove_missing(lab: Lab) -> None:
    """F0.38: with Prove's command missing, O29 answers 503 `unavailable`, `prove_missing`,
    never an empty list."""
    lab.tools.remove("poisson-prove")
    lab.api.get(f"/systems/{lab.s}/runs").must_be_error(503, "unavailable", "prove_missing")
    shared_support.make_plan(lab.api, lab.fx).must_be_error(503, "unavailable", "prove_missing")
    assert lab.api.get("/health", token=None).status == 200


def test_f0_38_trace_missing(lab: Lab) -> None:
    """F0.38: with Trace's command missing, O36 answers 503 `unavailable`, `trace_missing`,
    and O29 still answers."""
    lab.tools.remove("poisson-trace")
    lab.api.get(f"/runs/{q(lab.captured)}/where").must_be_error(503, "unavailable", "trace_missing")
    lab.api.get(f"/comparisons/{q(lab.swap['name'])}/where").must_be_error(503, "unavailable", "trace_missing")
    assert lab.api.items(f"/systems/{lab.s}/runs")
    tools = {t["name"]: t for t in lab.api.get("/doctor").must_be(200).json["tools"]}
    assert tools["trace"]["ok"] is False and tools["prove"]["ok"] is True


def test_f0_38_a_tool_that_exits_with_an_error(lab: Lab) -> None:
    """F0.38: a tool that exits with an error gives 503 `unavailable`, `tool_failed`."""
    lab.tools.command("poisson-trace", "prove_cli.py")      # a command that refuses `where`: exit 2
    lab.api.get(f"/runs/{q(lab.captured)}/where").must_be_error(503, "unavailable", "tool_failed")


def test_f0_39_a_run_the_lab_did_not_make_has_no_role_and_no_baseline(labs: Any) -> None:
    """F0.39: with no job filed for the store's runs, each run has `role: null` and
    `started: null`, O31 answers 404 `not_found`, `no_baseline`, and the system is `set_up`."""
    lab = labs(file_records=False)
    runs = lab.api.items(f"/systems/{lab.s}/runs")
    assert len(runs) == len(lab.fx.runs)
    for run in runs:
        assert run["role"] is None and run["started"] is None, run["name"]
        assert lab.api.get(f"/runs/{q(run['name'])}").must_be(200).json["role"] is None
    lab.api.get(f"/systems/{lab.s}/baseline").must_be_error(404, "not_found", "no_baseline")
    system = lab.api.get(f"/systems/{lab.s}").must_be(200).json
    assert system["state"] == "set_up" and system["baseline"] is None
    assert lab.api.items(f"/systems/{lab.s}/comparisons") == []


def test_f0_39_the_baseline_is_the_newest_done_baseline_jobs_run(lab: Lab) -> None:
    """F0.39: roles come from the jobs; the baseline is the run of the newest `done` baseline
    job, and a baseline job that was stopped does not become it."""
    roles = {r["name"]: r["role"] for r in lab.api.items(f"/systems/{lab.s}/runs")}
    assert roles == {r["name"]: r["role"] for r in lab.fx.runs}
    assert lab.api.get(f"/systems/{lab.s}/baseline").must_be(200).json["run"]["name"] == lab.fx.baseline["name"]
    slow = shared_support.plan(lab.api, lab.fx, "baseline", scenarios=["sc-slow"])
    job = shared_support.start(lab.api, slow["name"]).must_be(202).json["name"]
    shared_support.wait(lab.api, job, until=lambda j: j["status"] == "running" or j["status"] in shared_support.TERMINAL)
    lab.api.post(f"/jobs/{q(job)}/stop").must_be(200)
    assert shared_support.wait(lab.api, job)["status"] == "stopped"
    assert lab.api.get(f"/systems/{lab.s}/baseline").must_be(200).json["run"]["name"] == lab.fx.baseline["name"]
    lab.backend.advance(60)
    _, done = run_to_end(lab.api, lab.fx, "baseline")
    assert done["status"] == "done"
    baseline = lab.api.get(f"/systems/{lab.s}/baseline").must_be(200).json
    assert baseline["run"]["name"] != lab.fx.baseline["name"]
    assert baseline["run"]["role"] == "baseline" and baseline["run"]["started"]["plan"] == done["name"]
    assert lab.api.get(f"/systems/{lab.s}").must_be(200).json["baseline"] == {"name": baseline["run"]["name"]}


def test_f0_40_holds_lt4_and_lt13(shared: Shared) -> None:
    shared.holds("LT4", "LT13")


def test_f0_40_the_eleventh_newest_comparison_is_nowhere(lab: Lab) -> None:
    """F0.40: the two comparisons past the ten newest are in no list and in no part's
    `changes`, and fetched by name or by id they answer `not_found`; their job files stay."""
    old = [c["name"] for c in lab.fx.comparisons_newest_first[10:]]
    assert len(old) == 2
    listed = names_of(lab.api, f"/systems/{lab.s}/comparisons")
    assert len(listed) == 10 and not set(old) & set(listed)
    body = lab.api.get(f"/systems/{lab.s}/map").must_be(200).json
    named = {entry["name"] for _, v in walk(body) if isinstance(v, dict) for entry in (v.get("changes") or []) if isinstance(entry, dict)}
    assert named and not set(old) & named
    baseline = lab.api.get(f"/systems/{lab.s}/baseline").must_be(200).json
    assert not set(old) & set(baseline["comparisons"])
    tool_id = {r["name"]: r["tool_id"] for r in lab.fx.runs}
    for c in lab.fx.comparisons_newest_first[10:]:
        own = local_server.own_id_of_comparison(tool_id[c["before"]], tool_id[c["after"]])
        for key in (c["name"], local_server.derived_id(lab.fx.install, "cmp", own)):
            for tail in ("", "/check", "/diff", "/where", "/rows"):
                lab.api.get(f"/comparisons/{q(key)}{tail}").must_be_error(404, "not_found")
        assert (lab.home / "jobs" / c["name"] / "diff.json").is_file()


def test_f0_40_a_new_comparison_pushes_the_oldest_listed_one_out(lab: Lab) -> None:
    """F0.40: after one more comparison is made, the list still holds ten: the new one, and
    not the one that was tenth."""
    before = names_of(lab.api, f"/systems/{lab.s}/comparisons")
    _, job = run_to_end(lab.api, lab.fx)
    after = names_of(lab.api, f"/systems/{lab.s}/comparisons")
    assert after == [job["result"]["name"]] + before[:9]
    lab.api.get(f"/comparisons/{q(before[9])}").must_be_error(404, "not_found")


SWEEP = {
    "schema": "poisson-prove.sweep/1", "verdict": "plan", "sentence": "This plan can catch a change of 50 points or more.",
    "run_id": None, "run_name": None,
    "plan": {"rollouts": 6, "cells": 2, "replicates": 3, "backend": "local", "target": "agent/app.py:answer",
             "cost": "about $9.99 of your agent's own calls", "lines": ["6 rollouts", "about $9.99"]},
    "cost": {"compute_usd": 0.0, "agent_usd_per_rollout": 0.2075, "agent_usd": 1.245, "agent_basis": "spec",
             "total_usd": 1.245, "cap_usd": 5.0},
    "design_mde": 0.5, "next": [],
}


def test_f0_41_money_is_read_from_the_cost_object_never_the_plan_string(labs: Any) -> None:
    """F0.41: a plan's `estimate_usd` equals `sweep/1`'s `cost.total_usd`, and its `cap_usd`
    is the cap as sent; with the plan string changed in
    the stand-in's document, neither moves."""
    estimates = []
    for cost_text in ("about $9.99 of your agent's own calls", "$77.77", "$0"):
        doc = json.loads(json.dumps(SWEEP))
        doc["plan"]["cost"] = cost_text
        doc["plan"]["lines"] = [cost_text]
        lab = labs(sweep=json.dumps(doc, indent=2) + "\n")
        p = shared_support.plan(lab.api, lab.fx, cap_usd="3.50")
        assert Decimal(p["estimate_usd"]) == Decimal("1.245") and isinstance(p["estimate_usd"], str)
        assert p["cap_usd"] == "3.50"
        caps = [v for c in lab.ran("poisson-prove") if "sweep" in c for v in value_of(c, "--max-cost")]
        assert caps == [], "the cap as sent is the plan's own: no Prove command is given it"
        estimates.append(p["estimate_usd"])
        lab.close()
    assert len(set(estimates)) == 1


def test_f0_41_where_prove_gives_no_cost_the_estimate_is_null(labs: Any) -> None:
    """F0.41: where Prove's document has no `cost` object, or its `total_usd` is `null`,
    `estimate_usd` is `null`, never 0 and never a figure read from elsewhere in the document."""
    for cost in (None, {**SWEEP["cost"], "total_usd": None}):
        doc = {k: v for k, v in SWEEP.items() if k != "cost"}
        if cost is not None:
            doc["cost"] = cost
        doc["estimate_usd"] = 0.48
        lab = labs(sweep=json.dumps(doc, indent=2) + "\n")
        made = shared_support.make_plan(lab.api, lab.fx).must_be(201).json
        assert made["estimate_usd"] is None
        lab.close()


def test_f0_41_a_runs_cost_is_the_jobs_spend(lab: Lab, monkeypatch: Any) -> None:
    """F0.41: a finished run's `cost_usd` is what its job spent, the job's `progress.spent_usd`, as
    a money string: the tally of the job's own gateway, which the cap is held against, never the
    `cost.total_usd` Prove printed. The stand-in Prove here calls no model, so that tally is `"0"`
    whatever Prove's document says the run cost. No Prove command is given the cap: the job's
    gateway is."""
    gateways = watch_gateways(monkeypatch)
    p, job = run_to_end(lab.api, lab.fx)
    assert job["status"] == "done"
    assert job["progress"]["spent_usd"] == "0", "spent_usd is not the gateway's tally: Prove's reported spend was read for it"
    assert Decimal(job["progress"]["cap_usd"]) == Decimal(p["cap_usd"])
    caps = [v for c in lab.ran("poisson-prove") if "sweep" in c for v in value_of(c, "--max-cost")]
    assert caps == [], "a Prove command was given the cap"
    assert [g["cap_usd"] for g in gateways] == [p["cap_usd"]], "the job's gateway was not given the plan's cap"
    made = [r for r in lab.api.items(f"/systems/{lab.s}/runs") if (r["started"] or {}).get("plan") == p["name"]]
    assert made and all(isinstance(r["cost_usd"], str) and Decimal(r["cost_usd"]) == Decimal(job["progress"]["spent_usd"]) for r in made), \
        f"a run's cost is not what its job spent: {[r['cost_usd'] for r in made]} against {job['progress']['spent_usd']}"
