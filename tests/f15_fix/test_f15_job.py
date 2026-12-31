"""The job: FP.20 to FP.29.

Each test plans a fix, starts it as a person does (O24 from the `cli` client) and reads what the
stand-in tools were asked, what the job's folder holds and what the developer's folder looks like
afterwards.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f15_support as f15
from f15_support import (BASELINE, BASELINE_RUN, DID_NOT_RESOLVE, FAILING, GIT_ALLOWED, GIT_NEVER, SCENARIOS,
                         SELECTING_PROVE_RUN, git, loads_exact, moved, snapshot, until, value_of)

from gateway_watch import watch_gateways  # noqa: E402

pytestmark = pytest.mark.server

#: A refusal of Trace's, as it prints one: nothing on standard output, the sentence on standard error.
TRACE_REFUSAL = "no input is left to compare: 2 selected, left out: not re-run on the new version 2"
REFUSED = {"document": None, "exit": 1, "stderr": f"error: {TRACE_REFUSAL}\n  next: poisson-trace fix-check --help\n"}
#: Each conversation of one scenario costs far more than its estimate, so its side reaches the cap.
COSTLY_OLD = {"cost": {"default": "0.04", "scenarios": {"refund-simple": "3.00"}}, "total_usd": {"old": 0.24, "new": 0.96},
              "stops_for_cost_at": "5.00"}
COSTLY_NEW = {"cost": {"default": "0.04", "scenarios": {"sc-costly": "3.00"}}, "total_usd": {"old": 0.24, "new": 0.96},
              "stops_for_cost_at": "5.00"}
SLOW_OLD = {"delay_ms": {"default": 0, "scenarios": {"refund-simple": 400}}}
SLOW_NEW = {"delay_ms": {"default": 0, "scenarios": {"sc-slow": 400}}}


def inside(path: str | Path, folder: Path) -> bool:
    a, b = os.path.realpath(path), os.path.realpath(folder)
    return a == b or a.startswith(b + os.sep)


def started(world: Any, **body: Any) -> dict:
    plan = world.planned(**body)
    assert plan["ready"] is True, plan["not_ready"]
    return world.start(plan["name"]).must_be(202).json


def stop_when_running(world: Any, job: str, side: str) -> dict:
    """Stop a job as a person does, once the given side's sweep has finished a conversation."""
    def there() -> bool:
        made = [p for p in world.store.iterdir() if p.is_dir() and p.name.startswith(f"prove-run-f15-{side}-")]
        return any("progress" in (p / "events.jsonl").read_text(encoding="utf-8") for p in made if (p / "events.jsonl").is_file())

    until(there, 30)
    world.api.post(f"/jobs/{job}/stop", {}).must_be(200)
    return world.wait(job)


def no_fix_record(world: Any, name: str) -> None:
    world.fix(name).must_be_error(404, "not_found")
    assert name not in [f["name"] for f in world.fixes().must_be(200).json["items"]]


def comparison_of(world: Any, name: str) -> dict | None:
    """The comparison a fix job made: the one O32 lists whose after run is the job's new side."""
    for listed in world.comparisons():
        one = world.api.get(f"/comparisons/{listed['name']}").must_be(200).json
        if (one["started"] or {}).get("plan") == name:
            return one
    return None


# ---------------------------------------------------------------- FP.20

@pytest.mark.git
def test_fp_20_the_old_code_is_git_archive_of_the_old_commit(world: Any) -> None:
    log = world.watch_git()
    plan, job = world.run()
    assert job["status"] == "done", world.log(job["name"])
    old = world.runs_made()[0]
    export = world.job_folder(job["name"]) / "old"
    assert os.path.realpath(old["cwd"]) == os.path.realpath(export), "the old side did not run in <home>/jobs/<job>/old/"
    at_commit = {}
    for line in git(world.folder, "ls-tree", "-r", world.old_commit).splitlines():
        meta, path = line.split("\t", 1)
        blob = f15.subprocess.run(["git", "-C", str(world.folder), "cat-file", "blob", meta.split()[2]], capture_output=True).stdout
        at_commit[path] = hashlib.sha256(blob).hexdigest()
    assert old["tree"] == at_commit, "the export is not the old commit's files, all of them and nothing else"
    assert old["tree"]["agent/app.py"] != hashlib.sha256((world.folder / "agent" / "app.py").read_bytes()).hexdigest()
    archives = [c for c in world.git_commands(log, world.folder) if c["verb"] == "archive"]
    assert len(archives) >= 1 and any(world.old_commit in c["argv"] for c in archives), "no git archive of the old commit"
    for one in archives:
        assert not any(a in ("-o", "--remote", "--exec") or a.startswith(("--output", "--remote=", "--exec=")) for a in one["argv"]), one["argv"]


@pytest.mark.git
@pytest.mark.parametrize("trace", [None, REFUSED], ids=["done", "trace refused"])
def test_fp_20_every_git_command_in_the_developers_folder_is_in_the_list(worlds: Any, trace: Any) -> None:
    world = worlds(trace=trace) if trace else worlds()
    log = world.watch_git()
    world.run()
    ran = world.git_commands(log, world.folder)
    assert ran, "git was never asked anything"
    for one in ran:
        assert one["verb"] in GIT_ALLOWED, f"git {one['verb']} was run in the developer's folder: {one['argv']}"
        assert one["verb"] not in GIT_NEVER
        if one["verb"] == "diff":
            assert "--name-only" in one["argv"], one["argv"]
        if one["verb"] == "status":
            assert "--porcelain" in one["argv"] or any(a.startswith("--porcelain") for a in one["argv"]), one["argv"]
    # Nothing made a second copy of the repo's history: one work tree, no stash, the same refs.
    assert git(world.folder, "worktree", "list", "--porcelain").count("worktree ") == 1
    assert git(world.folder, "stash", "list") == ""


@pytest.mark.git
def test_fp_20_a_base_is_exported_and_not_the_selecting_runs_commit(world: Any) -> None:
    sha = git(world.folder, "rev-parse", "HEAD~2")
    plan, job = world.run(base="HEAD~2")
    assert job["status"] == "done", world.log(job["name"])
    tree = world.runs_made()[0]["tree"]
    listed = {line.split("\t", 1)[1] for line in git(world.folder, "ls-tree", "-r", sha).splitlines()}
    assert set(tree) == listed
    record = world.fix(job["name"]).must_be(200).json
    assert record["old"]["commit"]["sha"] == sha


# ---------------------------------------------------------------- FP.21 (waits on Prove's `target_file`)

@pytest.mark.git
@pytest.mark.waits
def test_fp_21_an_old_side_that_loaded_the_working_trees_code(worlds: Any) -> None:
    world = worlds(control={"old_target_outside": True})
    plan, job = world.run()
    assert job["status"] == "failed", "the job did not fail though the old side loaded its target from outside the export"
    assert job["result"] is None
    no_fix_record(world, job["name"])
    assert comparison_of(world, job["name"]) is None, "a comparison was made"
    assert world.fix_checks() == [], "Trace was run on a side that did not run the old code"
    assert world.proves("diff") == []
    assert not (world.job_folder(job["name"]) / "old").exists()
    assert len(world.log(job["name"])[-1]) > 0


@pytest.mark.git
@pytest.mark.waits
def test_fp_21_an_old_side_that_loaded_from_inside_the_export_goes_on(world: Any) -> None:
    extra = json.loads(world.document("prove/run_extra.json").decode().replace("@TARGET@", '"x"'))
    assert "target_file" in extra, "waits on Prove: its run document names no file its target was loaded from"
    plan, job = world.run()
    assert job["status"] == "done", world.log(job["name"])
    printed = loads_exact(world.runs_made()[0]["printed"])
    assert inside(printed["target_file"], world.job_folder(job["name"]) / "old") or not Path(printed["target_file"]).exists()
    world.fix(job["name"]).must_be(200)


# ---------------------------------------------------------------- FP.22

def run_to(world: Any, end: str) -> dict:
    job = started(world)
    if end == "person, old side":
        return stop_when_running(world, job["name"], "old")
    if end == "person, new side":
        return stop_when_running(world, job["name"], "new")
    return world.wait(job["name"])


ENDS = {
    "done": ({}, "done", None),
    "cap, old side": ({"control": COSTLY_OLD}, "stopped", "cap"),
    "cap, new side": ({"control": COSTLY_NEW}, "stopped", "cap"),
    "person, old side": ({"control": SLOW_OLD}, "stopped", "person"),
    "person, new side": ({"control": SLOW_NEW}, "stopped", "person"),
    "failed": ({"trace": REFUSED}, "failed", None),
}


@pytest.mark.git
@pytest.mark.parametrize("end", list(ENDS))
def test_fp_22_the_developers_folder_is_as_it_was_and_the_export_is_gone(worlds: Any, end: str) -> None:
    options, status, reason = ENDS[end]
    world = worlds(**options)
    leave_out = (".poisson", "prove-runs")
    before = snapshot(world.folder, leave_out)
    refs = git(world.folder, "for-each-ref")
    job = run_to(world, end)
    assert (job["status"], job["stop_reason"]) == (status, reason), world.log(job["name"])
    assert world.runs_made() or end.startswith("person"), "no sweep ran"
    assert moved(before, snapshot(world.folder, leave_out)) == [], "the developer's folder, its .git included, is not byte for byte as it was"
    assert git(world.folder, "for-each-ref") == refs
    assert git(world.folder, "rev-parse", "HEAD") == world.head
    assert git(world.folder, "status", "--porcelain", "--untracked-files=no").split() == ["M", "agent/app.py"]
    assert not (world.job_folder(job["name"]) / "old").exists(), "the export was left behind"


@pytest.mark.git
def test_fp_22_the_export_is_there_only_while_the_job_runs(worlds: Any) -> None:
    world = worlds(control=SLOW_OLD)
    job = started(world)
    export = world.job_folder(job["name"]) / "old"
    until((export / "agent" / "app.py").is_file, 30)      # its folder is there before the files are unpacked in it
    assert (export / "agent" / "app.py").is_file() and not (export / ".git").exists()
    stop_when_running(world, job["name"], "old")
    assert not export.exists()


# ---------------------------------------------------------------- FP.23

def test_fp_23_the_old_side_runs_before_the_new_side_in_one_job(world: Any) -> None:
    plan, job = world.run()
    made = world.runs_made()
    assert [m["side"] for m in made] == ["old", "new"], "the two sweeps did not run old first, then new"
    old, new = made

    def at(run_id: str, kinds: tuple[str, ...]) -> str:
        events = [json.loads(line) for line in (world.store / run_id / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        return [e["at"] for e in events if e["kind"] in kinds][-1 if kinds != ("started",) else 0]

    assert at(new["run_id"], ("started",)) > at(old["run_id"], ("finished", "interrupted")), \
        "Prove's start time for the new side is not after the old side's end"
    assert new["started_at"] > old["ended_at"]
    record = world.fix(job["name"]).must_be(200).json
    runs = {r["name"]: r for r in world.api.items(f"/systems/{world.s}/runs")}
    assert runs[record["old"]["run"]]["prove"]["run_id"] == old["run_id"]
    assert runs[record["new"]["run"]]["prove"]["run_id"] == new["run_id"]
    for name in (record["old"]["run"], record["new"]["run"]):
        assert runs[name]["started"]["plan"] == plan["name"], "the two runs are not one job's"


# ---------------------------------------------------------------- FP.24

def test_fp_24_how_the_old_sides_sweep_is_run(world: Any) -> None:
    before_home = set(snapshot(world.home))
    plan, job = world.run(cap_usd="5.00")
    old = world.runs_made()[0]
    folder = world.job_folder(job["name"])
    assert os.path.realpath(old["cwd"]) == os.path.realpath(folder / "old"), "the export is not its working folder"
    store = value_of(old["argv"], "--store")
    assert len(store) == 1 and os.path.isabs(store[0]) and os.path.realpath(store[0]) == os.path.realpath(world.store), store
    assert value_of(old["argv"], "--pair-with") == [BASELINE_RUN]
    assert value_of(old["argv"], "--max-mde") == ["0.10"]
    assert value_of(old["argv"], "--max-cost") == [] and "--max-cost" not in old["argv"], "the old side's sweep was given Prove's own cap"
    assert value_of(old["argv"], "--replicates") == ["3"], "the old side's size is not the plan's"
    assert "--yes" in old["argv"] and "--json" in old["argv"] and "--dry-run" not in old["argv"]
    assert old["scenarios"] == list(FAILING), "the old side did not run exactly the plan's scenarios"
    assert len(world.stored(old["run_id"])) == len(FAILING) * 3


def test_fp_24_the_sweep_file_is_in_the_jobs_folder_and_nowhere_else(world: Any) -> None:
    plan, job = world.run()
    old = world.runs_made()[0]
    folder = world.job_folder(job["name"])
    files = [path for path, text in old["files"].items() if any(f'"{s}"' in text or f"'{s}'" in text for s in FAILING)]
    assert len(files) == 1, f"the old side's command names {len(files)} files holding the plan's scenarios"
    assert inside(files[0], folder), f"the sweep file {files[0]} is not in the job's folder"
    text = old["files"][files[0]]
    for scenario in SCENARIOS:
        assert (f'"{scenario}"' in text or f"'{scenario}'" in text) == (scenario in FAILING), "the sweep file does not hold exactly the plan's scenarios"
    name = Path(files[0]).name
    elsewhere = [p for root in (world.folder, world.home, world.store) for p in root.rglob(name) if not inside(p, folder)]
    assert elsewhere == [], f"the sweep file is also at {elsewhere}"
    assert not list(world.folder.rglob("*.sweep*")), "a sweep file was written in the developer's folder"


# ---------------------------------------------------------------- FP.25

@pytest.mark.parametrize("cap,price,counted", [("5.00", "0.04", "0.37"), ("4.3", "0.1", "0.25"), ("4.10", "0.07", "0.5"),
                                               ("3", "0.000001", "0.000002")])
def test_fp_25_the_new_sides_cap_is_the_cap_less_what_the_old_sides_gateway_counted(worlds: Any, monkeypatch: Any, cap: str, price: str,
                                                                                    counted: str) -> None:
    """Neither side's sweep carries `--max-cost`: each side's gateway holds its cap. The old
    side's gateway is given the plan's cap, and the new side's the cap less what the old side's
    gateway counted as spent, in decimal. The stand-in Prove reports another spend for the old
    side, and that figure is never the one subtracted."""
    world = worlds(recorder="build", control={"cost": {"default": "0.000001", "scenarios": {"refund-simple": price, "order-status": price}},
                                              "total_usd": {"old": 0.01, "new": 0.01}})
    gateways = watch_gateways(monkeypatch, spent={"old": counted})
    plan, job = world.run(cap_usd=cap)
    assert job["status"] == "done", world.log(job["name"])
    old, new = world.runs_made()
    for made in (old, new):
        assert value_of(made["argv"], "--max-cost") == [] and "--max-cost" not in made["argv"], f"a sweep was given Prove's own cap: {made['argv']}"
    reported = Decimal(str(loads_exact(old["printed"])["cost"]["total_usd"]))
    assert reported == Decimal(price) * 6 and reported != Decimal(counted), "Prove's reported spend and the gateway's are the same figure"
    assert [g["side"] for g in gateways] == ["old", "new"], gateways
    assert all(g["cap_usd"] is not None and f15.MONEY.match(g["cap_usd"]) for g in gateways), gateways
    assert Decimal(gateways[0]["cap_usd"]) == Decimal(cap), "the old side's gateway was not given the plan's cap"
    assert Decimal(gateways[1]["cap_usd"]) == Decimal(cap) - Decimal(counted), \
        f"the new side's cap {gateways[1]['cap_usd']} is not {cap} less the {counted} the old side's gateway counted"


def test_fp_25_how_the_new_sides_sweep_is_run(world: Any) -> None:
    plan, job = world.run()
    old, new = world.runs_made()
    assert os.path.realpath(new["cwd"]) == os.path.realpath(world.folder), "the new side did not run in the system's folder"
    assert new["scenarios"] == list(SCENARIOS), "the new side did not run every scenario"
    assert value_of(new["argv"], "--pair-with") == [BASELINE_RUN]
    assert value_of(new["argv"], "--max-mde") == ["0.10"]
    assert value_of(new["argv"], "--replicates") in (["3"], [])
    assert new["tree"]["agent/app.py"] == hashlib.sha256((world.folder / "agent" / "app.py").read_bytes()).hexdigest(), \
        "the new side did not run the change"
    assert len(world.stored(new["run_id"])) == len(SCENARIOS) * 3
    # Both sides are counted against the plan's conversations, and Prove's two spends are added.
    assert job["progress"]["episodes_done"] == plan["episodes"] == 30
    assert Decimal(job["progress"]["spent_usd"]) == sum(Decimal(str(loads_exact(m["printed"])["cost"]["total_usd"])) for m in (old, new))


# ---------------------------------------------------------------- FP.26

@pytest.mark.parametrize("document", ["different_less.json", "no_difference.json", "too_small.json", "too_small_no_number.json"])
def test_fp_26_traces_fix_check_runs_after_both_sides_and_is_kept(worlds: Any, document: str) -> None:
    world = worlds(trace={"document": f"trace/{document}", "exit": 0})
    plan, job = world.run()
    assert job["status"] == "done", f"Trace's answer in {document} did not end the job done: {world.log(job['name'])}"
    old, new = world.runs_made()
    checks = world.fix_checks()
    assert len(checks) == 1, "Trace's fix-check did not run once"
    argv = checks[0]["argv"]
    words = [a for i, a in enumerate(argv[1:], 1) if not a.startswith("--") and not argv[i - 1] in
             ("--store", "--event", "--failing-from", "--max-mde")]
    assert words == [old["run_id"], new["run_id"]], f"Trace was given {words}, not the two fresh sides, old then new"
    assert value_of(argv, "--failing-from") == [SELECTING_PROVE_RUN], "the selecting run is not --failing-from"
    assert SELECTING_PROVE_RUN not in words
    assert value_of(argv, "--max-mde") == ["0.10"]
    assert sorted(value_of(argv, "--event")) == sorted(DID_NOT_RESOLVE), "the events are not the outcomes that did not resolve"
    assert "--json" in argv and "--inputs" not in argv
    assert [os.path.realpath(s) for s in value_of(argv, "--store")] == [os.path.realpath(world.store)]
    kept = world.job_folder(job["name"]) / "fix_check.json"
    assert kept.read_bytes() == world.document(f"trace/{document}"), "fix_check.json is not Trace's standard output byte for byte"
    order = [(r["tool"], r["argv"]) for r in world.tools.records()]
    last_sweep = max(i for i, (tool, a) in enumerate(order) if tool == "poisson-prove" and "sweep" in a and "--dry-run" not in a)
    assert order.index(("poisson-trace", argv)) > last_sweep, "Trace ran before both sides had run"


def test_fp_26_a_larger_size_asked_is_the_size_trace_is_given(world: Any) -> None:
    world.run(max_mde="0.25")
    assert value_of(world.fix_checks()[0]["argv"], "--max-mde") == ["0.25"]


@pytest.mark.parametrize("code", [1, 2, 3])
def test_fp_26_an_exit_that_is_not_zero_is_a_failure(worlds: Any, code: int) -> None:
    """Trace at 7ce655c exits 0 with every answer; 1 is a refusal and 2 a wrong command line."""
    world = worlds(trace={**REFUSED, "exit": code})
    plan, job = world.run()
    assert job["status"] == "failed"
    assert not (world.job_folder(job["name"]) / "fix_check.json").exists()


# ---------------------------------------------------------------- FP.27

def test_fp_27_proves_diff_and_check_are_kept_and_the_comparison_is_listed(world: Any) -> None:
    before = [c["name"] for c in world.comparisons()]
    plan, job = world.run()
    old, new = world.runs_made()
    folder = world.job_folder(job["name"])
    for verb in ("diff", "check"):
        ran = world.proves(verb)
        assert len(ran) == 1, f"Prove's {verb} did not run once"
        argv = ran[0]["argv"]
        words = [a for a in argv if a.startswith("prove-run-")]
        assert words == [BASELINE_RUN, new["run_id"]], f"{verb} is not the baseline against the new side: {words}"
        assert "--json" in argv
        assert (folder / f"{verb}.json").read_bytes() == (world.tools.data / f"{verb}_default.json").read_bytes(), \
            f"{verb}.json is not Prove's document as printed"
    record = world.fix(job["name"]).must_be(200).json
    listed = world.comparisons()
    assert [c["name"] for c in listed if c["name"] not in before] == [record["comparison"]], "one comparison more is not listed by O32"
    one = world.api.get(f"/comparisons/{record['comparison']}").must_be(200).json
    assert one["arm"]["kind"] == "working_tree"
    assert one["started"] == job["started"], "the comparison's started is not the job's"
    assert one["runs"]["before"]["name"] == BASELINE and one["runs"]["after"]["name"] == record["new"]["run"]
    assert one["verdict"] == json.loads((folder / "diff.json").read_text())["verdict"]
    assert "agent/app.py" in one["files"]
    order = [r["argv"] for r in world.tools.records()]
    assert order.index(world.proves("diff")[0]["argv"]) > order.index(world.fix_checks()[0]["argv"]), "the comparison was made before Trace ran"


def test_fp_27_the_comparison_is_counted_in_the_maps_changes(world: Any) -> None:
    plan, job = world.run()
    name = world.fix(job["name"]).json["comparison"]
    nodes = world.api.get(f"/systems/{world.s}/map").must_be(200).json["nodes"]
    assert any(name in [c["name"] for c in node["changes"] or []] for node in nodes.values()), \
        "the fix's comparison is in no part's changes (O18)"


# ---------------------------------------------------------------- FP.28: each way a job ends, row by row

def test_fp_28_row_1_both_sides_done_and_trace_answered(world: Any) -> None:
    plan, job = world.run()
    assert job["status"] == "done" and job["stop_reason"] is None
    record = world.fix(job["name"]).must_be(200).json
    assert (record["verdict"], record["direction"]) == ("different", "failed less in new")
    assert record["stopped"] is None
    assert record["comparison"] is not None and comparison_of(world, job["name"])["name"] == record["comparison"]
    assert job["result"]["kind"] == "fix" and job["result"]["name"] == record["name"] and job["result"]["id"] == record["id"]


def test_fp_28_row_2_the_cap_on_the_old_side(worlds: Any) -> None:
    world = worlds(control=COSTLY_OLD)
    plan, job = world.run()
    assert (job["status"], job["stop_reason"]) == ("stopped", "cap")
    assert [m["side"] for m in world.runs_made()] == ["old"], "the new side ran after the old side reached the cap"
    record = world.fix(job["name"]).must_be(200).json
    assert record["stopped"] == "cap" and record["verdict"] is None and record["direction"] is None
    assert record["trace"] is None
    assert world.fix_checks() == [], "Trace ran after a cap stop"
    assert record["comparison"] is None and comparison_of(world, job["name"]) is None, "a comparison was made"
    assert world.proves("diff") == [] and world.proves("check") == []


def test_fp_28_row_3_the_cap_on_the_new_side(worlds: Any) -> None:
    world = worlds(control=COSTLY_NEW)
    plan, job = world.run()
    assert (job["status"], job["stop_reason"]) == ("stopped", "cap")
    assert [m["side"] for m in world.runs_made()] == ["old", "new"]
    record = world.fix(job["name"]).must_be(200).json
    assert record["stopped"] == "cap" and record["verdict"] is None and record["direction"] is None
    assert world.fix_checks() == [], "Trace ran after a cap stop"
    made = comparison_of(world, job["name"])
    assert made is not None and made["name"] == record["comparison"], "the comparison was not made"
    assert made["verdict"] is None and made["sentence"] is None and made["stopped"] == "cap"
    assert not (world.job_folder(job["name"]) / "diff.json").exists()


@pytest.mark.parametrize("which,control", [("old", SLOW_OLD), ("new", SLOW_NEW)])
def test_fp_28_row_4_a_persons_stop(worlds: Any, which: str, control: dict) -> None:
    world = worlds(control=control)
    job = stop_when_running(world, started(world)["name"], which)
    assert (job["status"], job["stop_reason"]) == ("stopped", "person")
    no_fix_record(world, job["name"])
    assert comparison_of(world, job["name"]) is None, "a stopped job made a comparison"
    assert world.fix_checks() == [] and world.proves("diff") == []
    assert job["result"] is None


def test_fp_28_row_5_trace_refused(worlds: Any) -> None:
    world = worlds(trace=REFUSED)
    plan, job = world.run()
    assert job["status"] == "failed" and job["stop_reason"] is None
    no_fix_record(world, job["name"])
    assert TRACE_REFUSAL in world.log(job["name"])[-1], "Trace's sentence is not the job's last log line"
    made = comparison_of(world, job["name"])
    assert made is not None, "the comparison was not made though the new side ran"
    assert made["verdict"] is not None and (world.job_folder(job["name"]) / "diff.json").is_file()
    assert len(world.proves("diff")) == 1 and len(world.proves("check")) == 1


@pytest.mark.waits
def test_fp_28_row_6_the_old_side_loaded_the_working_trees_code(worlds: Any) -> None:
    world = worlds(control={"old_target_outside": True})
    plan, job = world.run()
    assert job["status"] == "failed"
    no_fix_record(world, job["name"])
    assert comparison_of(world, job["name"]) is None


# ---------------------------------------------------------------- FP.29 (the recorder's seam)
#
# Held against the lab's own recorder at the seam: the first two tests take the lab's recorder
# from `World(recorder="build")`, every call across the seam written down.

def tapes(folder: Path) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for tape in sorted((folder / "tapes").rglob("*.jsonl.gz")) if (folder / "tapes").is_dir() else []:
        with gzip.open(tape, "rt", encoding="utf-8") as f:
            head = json.loads(f.readline())
        assert tape.name == f"{head['config_hash']}-{head['seed']}.jsonl.gz"
        out.setdefault(tape.parent.name, []).append(head)
    return out


def test_fp_29_each_conversation_on_the_plans_scenarios_has_one_tape(worlds: Any) -> None:
    world = worlds(recorder="build")
    recorder = world.recorder          # the lab's own recorder at the seam, every call across it written down
    before = snapshot(world.folder, (".poisson",))
    plan = world.planned()
    assert plan["fix"]["records"] is True and plan["fix"]["records_reason"] is None
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "done", world.log(job["name"])
    old, new = world.runs_made()
    held = tapes(world.job_folder(job["name"]))
    assert set(held) == {"old", "new"}, f"the tapes are not under tapes/old and tapes/new: {sorted(held)}"
    for which, made in (("old", old), ("new", new)):
        want = sorted((r["config_hash"], r["seed"]) for r in world.stored(made["run_id"]) if r["config"]["scenario"] in FAILING)
        assert len(want) == len(FAILING) * 3
        assert sorted((t["config_hash"], t["seed"]) for t in held[which]) == want, \
            f"the {which} side's tapes are not one for each conversation on the plan's scenarios, and no other"
        assert all(t["scenario"] in FAILING for t in held[which]), "a conversation on another scenario was recorded"
    # The job keeps `tapes.json`, one entry for each of its
    # tapes with the tape's digest and size and the Prove run it is a conversation of.
    folder = world.job_folder(job["name"])
    kept = json.loads((folder / "tapes.json").read_text(encoding="utf-8"))
    assert kept["schema"] == f15.TAPES_SCHEMA, kept.get("schema")
    assert all(set(e) == set(f15.TAPES_ENTRY_KEYS) for e in kept["tapes"]), [sorted(e) for e in kept["tapes"]]
    on_disk = {(p.parent.name, p.name): p for p in (folder / "tapes").rglob("*.jsonl.gz")}
    assert sorted((e["side"], e["file"]) for e in kept["tapes"]) == sorted(on_disk), "tapes.json does not list exactly the job's tapes"
    for entry in kept["tapes"]:
        tape = on_disk[(entry["side"], entry["file"])]
        with gzip.open(tape, "rt", encoding="utf-8") as f:
            head = json.loads(f.readline())
        assert entry["sha256"] == hashlib.sha256(tape.read_bytes()).hexdigest() and entry["bytes"] == tape.stat().st_size
        assert (entry["scenario"], entry["config_hash"], entry["seed"]) == (head["scenario"], head["config_hash"], head["seed"])
        assert entry["run"] == {"old": old, "new": new}[entry["side"]]["run_id"], "a tape's run is not its side's Prove run"
    assert [s["scenarios"] for s in recorder.sessions] == [list(FAILING), list(FAILING)]
    assert sorted(Path(s["tapes"]).name for s in recorder.sessions) == ["new", "old"]
    assert len(recorder.closed) == 2, "a recording was left open"
    # The gateway holds the plan's cap on the old side, and on the new side the cap
    # less what the old side's gateway spent, in decimal; so no recording runs past the cap.
    assert all(s["cap_usd"] is not None for s in recorder.sessions), "a side's recording was held to no cap"
    spent = [Decimal(s) for s in recorder.spent]
    assert spent[0] > 0, "the old side's gateway tallied no spend: the cap's subtraction cannot be seen"
    assert [Decimal(s["cap_usd"]) for s in recorder.sessions] == [Decimal(plan["cap_usd"]), Decimal(plan["cap_usd"]) - spent[0]], \
        "a side's recording was not held to the cap the plan left it"
    assert moved(before, snapshot(world.folder, (".poisson",))) == [], "something was written in the developer's folder"
    assert not [p for p in world.folder.rglob("*.jsonl.gz")], "a tape is under the developer's folder"
    record = world.fix(job["name"]).must_be(200).json
    want = sorted((t["scenario"], t["seed"], which, t["outcome"]) for which in ("old", "new") for t in held[which])
    assert sorted((r["scenario"], r["seed"], r["side"], r["outcome"]) for r in record["recorded"]) == want
    assert all(set(r) == {"scenario", "seed", "side", "outcome"} for r in record["recorded"])


def a_client_on_a_fixed_address(folder: Path) -> None:
    """The developer's code builds a model client on a fixed address: the one thing that makes the
    lab's recorder say the system cannot be recorded."""
    app = folder / "agent" / "app.py"
    app.write_text(app.read_text(encoding="utf-8") + '\n\nfrom openai import OpenAI\n\nclient = OpenAI(base_url="https://llm.fixed.example/v1")\n',
                   encoding="utf-8")


def test_fp_29_a_system_that_cannot_be_recorded_is_held_back(worlds: Any) -> None:
    """A model client on an address written in the code would call that address, not the lab's
    gateway, so nothing would hold its calls to the cap: the fix is not planned ready, and does
    not fall back to a run that is not recorded."""
    world = worlds(recorder="build", after_load=a_client_on_a_fixed_address)
    recorder = world.recorder
    plan = world.planned()
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "cannot_record", plan["not_ready"]
    assert plan["not_ready"].get("why") == "fixed_address" and plan["not_ready"].get("cite"), plan["not_ready"]
    assert plan["fix"]["records"] is False and plan["fix"]["records_reason"] == "cannot_record"
    assert recorder.sessions == [], "a recording was started for a system that cannot be recorded"


def test_fp_29_with_no_recorder_nothing_is_recorded(world: Any) -> None:
    plan, job = world.run()
    assert job["status"] == "done"
    assert tapes(world.job_folder(job["name"])) == {} and world.fix(job["name"]).json["recorded"] == []
