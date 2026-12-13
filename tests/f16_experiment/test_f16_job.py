"""EX.12 to EX.16: the experiment's job, through the server's loader, with real git for the `ref`
arm."""

from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f16_documents as documents
import f16_text as text
from f16_support import (MODEL_ARM, SCENARIOS, ExLab, git_verb, moved, pair_with, q, scenarios_in, shared_support, stamp,
                         value_of, wait)
from gateway_watch import watch_gateways


def job_folder(lab: ExLab, name: str) -> Path:
    return lab.home / "jobs" / name


def names(lab: ExLab) -> list[str]:
    return [item["name"] for item in lab.experiments().must_be(200).json["items"]]


# ---------------------------------------------------------------- EX.12

def test_ex_12_side_a_runs_first_and_fresh_then_side_b_paired_with_it(lab: ExLab) -> None:
    """EX.12: side `a` runs first, fresh, with no `--pair-with`; side `b` runs after it with
    `--pair-with <side a's run>`, the same replicates and the same scenarios, in the same job."""
    jobs = lab.jobs()
    plan, job = lab.run()
    assert job["status"] == "done" and job["kind"] == "experiment", job
    assert lab.jobs() == [job["name"], *jobs], "the two sides did not run in one job"
    first, second = lab.sweeps()
    assert not pair_with(first) and "--pair-with" not in first, "side a was paired with a run"
    a, b = lab.made()
    assert (a["side"], b["side"]) == ("a", "b")
    assert pair_with(second) and pair_with(second)[0] in (a["run_id"], a["run_name"]), second
    assert b["paired_with"] == a["run_id"]
    assert a["ended_ns"] <= b["began_ns"], "side b started before side a had ended"
    size = plan["experiment"]["replicates"]
    assert value_of(first, "--replicates") == value_of(second, "--replicates") == [str(size)]
    assert a["replicates"] == b["replicates"] == size
    wanted = set(plan["experiment"]["scenarios"])
    assert scenarios_in(first, lab.fx.scenarios) == scenarios_in(second, lab.fx.scenarios) == wanted == set(SCENARIOS)
    assert set(a["scenarios"]) == set(b["scenarios"]) == wanted
    for command in (first, second):
        assert value_of(command, "--max-mde") == ["0.10"], command
        assert "--yes" in command and "--json" in command
    for command in (first, second):
        assert value_of(command, "--max-cost") == [] and "--max-cost" not in command, f"a side's sweep was given Prove's own cap: {command}"


def test_ex_12_side_b_is_never_paired_with_the_baseline(lab: ExLab) -> None:
    """EX.12 and EX.8 (a planted mistake): side `b` is paired with side `a`'s run, which this job
    made, and with no run that was stored before it."""
    stored = lab.stored_runs()
    lab.run()
    for command in lab.sweeps():
        assert not set(pair_with(command)) & stored, f"a side was paired with a stored run: {command}"
    a, b = lab.made()
    assert b["paired_with"] == a["run_id"] and a["run_id"] not in stored


def test_ex_12_both_sides_run_at_the_plans_size_not_proves_own_for_side_b(lab: ExLab) -> None:
    """EX.12 (a planted mistake): with the setup's replicates other than Prove's own, both runs
    name the plan's replicates outright."""
    lab.replicates(4)
    plan, job = lab.run()
    assert job["status"] == "done"
    assert plan["experiment"]["replicates"] == 4
    assert [value_of(c, "--replicates") for c in lab.sweeps()] == [["4"], ["4"]]


def test_ex_12_every_scenario_runs_on_both_sides_when_none_is_named(lab: ExLab) -> None:
    """EX.12 with EX.5: with no scenario named, both sides run every scenario."""
    _, job = lab.run(scenarios=..., cap_usd="5.00")
    assert job["status"] == "done"
    a, b = lab.made()
    assert set(a["scenarios"]) == set(b["scenarios"]) == set(lab.fx.scenarios)


@pytest.mark.parametrize("arms, first_in_export", [({"a": {"kind": "ref", "ref": "release"}, "b": {"kind": "working_tree"}}, True),
                                                   ({"b": {"kind": "ref", "ref": "release"}}, False)], ids=["a-is-the-ref", "b-is-the-ref"])
def test_ex_12_the_side_that_runs_first_and_fresh_is_side_a(lab: ExLab, arms: dict, first_in_export: bool) -> None:
    """EX.12: it is side `a` that runs first and fresh, and side `b` that is paired with it. A
    `ref` side runs in its export, so which side a sweep was is seen by where it ran."""
    made = lab.checkout()
    _, job = lab.run(arms=arms)
    assert job["status"] == "done", job
    first, second = lab.made()
    assert first["paired_with"] is None and second["paired_with"] == first["run_id"]
    here = os.path.realpath(lab.folder)
    old, tree = made["old_sha256"], made["tree_sha256"]
    assert (first["marker_sha256"], second["marker_sha256"]) == ((old, tree) if first_in_export else (tree, old)), \
        "the side that ran first, with no --pair-with, is not side a"
    assert (os.path.realpath(first["cwd"]) != here) is first_in_export
    record = lab.experiment(job["name"]).must_be(200).json
    runs = {side: lab.api.get(f"/runs/{q(record['runs'][side]['run'])}").must_be(200).json["prove"]["run_id"] for side in "ab"}
    assert (runs["a"], runs["b"]) == (first["run_id"], second["run_id"])
    assert record["runs"]["a" if first_in_export else "b"]["commit"]["sha"] == made["old"]


# ---------------------------------------------------------------- EX.13

@pytest.mark.parametrize("counted, cap, left", [("0.42", "2.50", "2.08"), ("0.60", "1.50", "0.90"), ("0.07", "1.00", "0.93"),
                                                ("0.30", "0.70", "0.40")])
def test_ex_13_side_bs_cap_is_the_cap_less_what_side_as_gateway_counted(lab: ExLab, monkeypatch: Any, counted: str, cap: str,
                                                                        left: str) -> None:
    """EX.13: neither side's sweep carries `--max-cost`: each side's gateway holds its cap. Side
    `a`'s gateway is given the plan's cap, and side `b`'s the cap less what side `a`'s gateway
    counted as spent, in decimal. The stand-in Prove reports another spend for side `a`, and
    that figure is never the one subtracted."""
    lab.prove(each="0.01", run={"a": {"cost_each": "0.01"}, "b": {"cost_each": "0.01"}})
    gateways = watch_gateways(monkeypatch, spent=[counted])
    _, job = lab.run(cap_usd=cap)
    assert job["status"] == "done", job
    for command in lab.sweeps():
        assert value_of(command, "--max-cost") == [] and "--max-cost" not in command, f"a side's sweep was given Prove's own cap: {command}"
    reported = Decimal("0.01") * len(SCENARIOS) * 3
    assert reported != Decimal(counted)
    assert len(gateways) == 2, f"each side has one gateway of its own: {gateways}"
    assert all(g["cap_usd"] is not None and text.MONEY.match(g["cap_usd"]) for g in gateways), f"a side's cap is not a money string: {gateways}"
    assert Decimal(gateways[0]["cap_usd"]) == Decimal(cap), "side a's gateway was not given the plan's cap"
    assert Decimal(gateways[1]["cap_usd"]) == Decimal(cap) - Decimal(counted) == Decimal(left)


# ---------------------------------------------------------------- EX.14

def test_ex_14_a_ref_side_is_made_by_git_archive_and_run_in_the_export(lab: ExLab) -> None:
    """EX.14: a `ref` side is made by `git archive` only; Prove runs that side in the export,
    which holds the code at that commit and is no checkout; the export is in the job's folder
    and is gone when the job ends."""
    made = lab.checkout()
    plan, job = lab.run(arms={"b": {"kind": "ref", "ref": "release"}})
    assert job["status"] == "done", job
    a, b = lab.made()
    inside = os.path.realpath(job_folder(lab, job["name"]))
    assert os.path.realpath(a["cwd"]) == os.path.realpath(lab.folder), "the working tree's side did not run in the system's folder"
    assert os.path.realpath(b["cwd"]).startswith(inside + os.sep), f"the ref side ran in {b['cwd']}, not in the job's folder"
    assert b["marker_sha256"] == made["old_sha256"], "the ref side did not run the code at that commit"
    assert a["marker_sha256"] == made["tree_sha256"]
    assert b["cwd_has_git"] is False, "the export is a checkout"
    assert not os.path.exists(b["cwd"]), "the export was left behind when the job ended"
    archives = [g for g in lab.git_ran() if git_verb(g["argv"]) == "archive"]
    assert archives, "git archive was never run"
    assert all(made["old"] in g["argv"] or "release" in g["argv"] for g in archives), archives


@pytest.mark.parametrize("arms", [{"b": {"kind": "ref", "ref": "release"}},
                                  {"a": {"kind": "ref", "ref": "release"}, "b": {"kind": "working_tree"}}], ids=["b", "a"])
def test_ex_14_every_git_command_is_in_f15s_list(lab: ExLab, arms: dict) -> None:
    """EX.14: every git command, from the plan to the job's end, is in the list the lab may run in
    the developer's folder: `archive`, `rev-parse`, `diff --name-only`, `status --porcelain` and the
    local server's `log`."""
    lab.checkout()
    before = len(lab.git_ran())
    _, job = lab.run(arms=arms)
    assert job["status"] == "done", job
    ran = lab.git_ran()[before:]
    assert ran, "git was never run"
    for g in ran:
        verb = git_verb(g["argv"])
        assert verb in text.GIT_ALLOWED, f"git {' '.join(g['argv'])}"
        if verb == "diff":
            assert "--name-only" in g["argv"], g["argv"]
        if verb == "status":
            assert "--porcelain" in g["argv"], g["argv"]
    assert sum(1 for g in ran if git_verb(g["argv"]) == "archive") >= 1


def ends() -> list[tuple[str, dict, str]]:
    return [("done", {}, "done"), ("cap", {"run": {"a": {"cost_each": "0.50"}}}, "stopped"),
            ("failed", {"run": {"a": {"fail": True}}}, "failed"), ("person", {"run": {"a": {"delay_ms": 1500}}}, "stopped")]


@pytest.mark.parametrize("config, status", [(c, s) for _, c, s in ends()], ids=[i for i, _, _ in ends()])
def test_ex_14_the_developers_folder_is_unchanged_and_the_export_is_gone(lab: ExLab, config: dict, status: str) -> None:
    """EX.14: whatever the job's end, the developer's folder, its `.git` included, is byte for
    byte as it was but for `.poisson/` (Prove's store is the stand-in's own folder), and the
    export is gone when the job ends."""
    lab.checkout()
    lab.prove(**config)
    def state() -> tuple[str, ...]:
        return (lab.git("for-each-ref"), lab.git("status", "--porcelain", "--", ".", ":!.poisson"), lab.git("stash", "list"),
                lab.git("worktree", "list"), lab.git("rev-parse", "HEAD"), lab.git("rev-parse", "--abbrev-ref", "HEAD"))

    refs = state()
    before = stamp(lab.folder, skip=("/.poisson/",))
    plan = lab.plan(arms={"a": {"kind": "ref", "ref": "release"}, "b": {"kind": "working_tree"}}, cap_usd="1.00")
    job = shared_support.start(lab.api, plan["name"]).must_be(202).json
    if config.get("run", {}).get("a", {}).get("delay_ms"):
        wait(lab.api, job["name"], until=lambda j: j["status"] in ("done", "stopped", "failed") or (j["progress"]["episodes_done"] or 0) >= 1)
        lab.api.post(f"/jobs/{q(job['name'])}/stop", {}).must_be(200)
    ended = wait(lab.api, job["name"])
    assert ended["status"] == status, ended
    after = stamp(lab.folder, skip=("/.poisson/",))
    assert moved(before, after) == [], "the job changed the developer's folder"
    assert refs == state(), "the job changed the checkout's refs, status, stash or worktrees"
    elsewhere = [r["cwd"] for r in lab.tools.records() if r["tool"] == "poisson-prove" and "sweep" in r["argv"]
                 and "--dry-run" not in r["argv"] and os.path.realpath(r["cwd"]) != os.path.realpath(lab.folder)]
    assert elsewhere, "the ref side's sweep was not run in an export"
    for cwd in elsewhere:
        assert os.path.realpath(cwd).startswith(os.path.realpath(job_folder(lab, job["name"])) + os.sep), cwd
        assert not os.path.exists(cwd), "the export was left behind"


# ---------------------------------------------------------------- EX.15

def test_ex_15_proves_diff_and_check_are_kept_byte_for_byte(lab: ExLab) -> None:
    """EX.15: after both sides, Prove's `diff --json` of side `a` against side `b` and
    `check --json` are kept byte for byte in the job's folder."""
    diff, check = lab.diff(documents.diff("trade"), documents.check("trade"))
    _, job = lab.run()
    assert job["status"] == "done", job
    folder = job_folder(lab, job["name"])
    assert (folder / "diff.json").read_bytes() == diff, "diff.json is not what Prove printed, byte for byte"
    assert (folder / "check.json").read_bytes() == check, "check.json is not what Prove printed, byte for byte"
    a, b = lab.made()
    pairs = [c for c in lab.ran("poisson-prove") if "diff" in c or "check" in c]
    assert sorted("diff" if "diff" in c else "check" for c in pairs) == ["check", "diff"], pairs
    for command in pairs:
        assert "--json" in command
        assert a["run_id"] in command and b["run_id"] in command and command.index(a["run_id"]) < command.index(b["run_id"]), command
    order = [c for c in lab.ran("poisson-prove") if {"sweep", "diff", "check"} & set(c) and "--dry-run" not in c]
    assert ["sweep" in c for c in order] == [True, True, False, False], "diff and check did not come after both sides"


def test_ex_15_the_kept_documents_are_what_is_served_after_proves_answer_changes(lab: ExLab) -> None:
    """EX.15: the experiment is read from the documents the job kept: Prove is not asked again."""
    lab.diff(documents.diff("safer"), documents.check("safer"))
    _, job = lab.run()
    lab.diff(documents.diff("worse"), documents.check("worse"))
    ran = len(lab.ran("poisson-prove"))
    for _ in range(2):
        assert lab.experiment(job["name"]).must_be(200).json["verdict"] == "safer"
    assert not [c for c in lab.ran("poisson-prove")[ran:] if "diff" in c or "check" in c], "Prove was run again on a read"
    lab.backend.restart()
    assert lab.experiment(job["name"]).must_be(200).json["verdict"] == "safer"


# ---------------------------------------------------------------- EX.16

def test_ex_16_the_cap_on_side_a_makes_no_record(lab: ExLab) -> None:
    """EX.16: the cap on side `a` makes no experiment record, and side `b` does not run."""
    before = names(lab)
    lab.prove(run={"a": {"cost_each": "0.50"}})
    _, job = lab.run(cap_usd="1.00")
    assert (job["status"], job["stop_reason"], job["result"]) == ("stopped", "cap", None), job
    assert len(lab.sweeps()) == 1, "side b ran after side a was stopped at the cap"
    assert names(lab) == before
    lab.experiment(job["name"]).must_be_error(404, "not_found")
    assert not [c for c in lab.ran("poisson-prove") if "diff" in c]


def test_ex_16_the_cap_on_side_b_makes_a_record_with_no_verdict(lab: ExLab) -> None:
    """EX.16: the cap on side `b` makes one with `verdict: null`, `stopped: "cap"`."""
    lab.prove(run={"b": {"cost_each": "0.50"}})
    _, job = lab.run(cap_usd="1.00")
    assert (job["status"], job["stop_reason"]) == ("stopped", "cap"), job
    assert len(lab.sweeps()) == 2
    assert names(lab)[0] == job["name"]
    record = lab.experiment(job["name"]).must_be(200).json
    assert (record["verdict"], record["sentence"], record["stopped"]) == (None, None, "cap")
    assert record["prove"] is None
    assert not [c for c in lab.ran("poisson-prove") if "diff" in c], "Prove's diff was run on a side the cap cut short"
    assert not (job_folder(lab, job["name"]) / "diff.json").exists()
    assert not any(word in json.dumps({k: v for k, v in record.items() if k != "question"}) for word in ('"worse"', '"safer"'))


def test_ex_16_a_persons_stop_makes_no_record(lab: ExLab) -> None:
    """EX.16: a person's stop makes none, on either side."""
    before = names(lab)
    lab.prove(run={"a": {"delay_ms": 1500}})
    plan = lab.plan()
    job = shared_support.start(lab.api, plan["name"]).must_be(202).json["name"]
    wait(lab.api, job, until=lambda j: j["status"] != "queued")
    lab.api.post(f"/jobs/{q(job)}/stop", {}).must_be(200)
    assert wait(lab.api, job)["stop_reason"] == "person"
    assert names(lab) == before
    lab.experiment(job).must_be_error(404, "not_found")


def test_ex_16_a_persons_stop_on_side_b_makes_no_record_either(lab: ExLab) -> None:
    """EX.16: a person's stop while side `b` runs makes none."""
    before = names(lab)
    lab.prove(run={"b": {"delay_ms": 1500}})
    plan = lab.plan()
    job = shared_support.start(lab.api, plan["name"]).must_be(202).json["name"]
    wait(lab.api, job, until=lambda j: j["status"] in ("done", "stopped", "failed") or len(lab.sweeps()) == 2)
    lab.api.post(f"/jobs/{q(job)}/stop", {}).must_be(200)
    ended = wait(lab.api, job)
    assert (ended["status"], ended["stop_reason"]) == ("stopped", "person"), ended
    assert names(lab) == before
    lab.experiment(job).must_be_error(404, "not_found")
