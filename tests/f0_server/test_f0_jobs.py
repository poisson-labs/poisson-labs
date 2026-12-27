"""F0.56 to F0.67: jobs, plans under the cap, paging, ids and idempotency."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

from f0_cap import reach_cap
from f0_support import (ID, Lab, Shared, ids, loads_exact, local_server, names_of, q, run_to_end, same_document,
                        shared_support, wait)

TERMINAL = shared_support.TERMINAL


def slower(lab_fixture: Any, ms: int = 3000) -> dict:
    script = json.loads((Path(local_server.HERE).parents[1] / "contract-tests" / "src" / "poisson_contract_tests" / "fixture" / "script" / "upstream.json").read_text())
    script["scenarios"]["sc-slow"]["delay_ms"] = ms
    return script


def start_slow(lab: Lab) -> str:
    """A started `slow` comparison. It is planned after a baseline of its scenario has run
    (`baseline_for`), so it covers only scenarios its baseline ran."""
    shared_support.baseline_for(lab.api, lab.fx, "slow")
    p = shared_support.plan(lab.api, lab.fx, "slow")
    return shared_support.start(lab.api, p["name"]).must_be(202).json["name"]


def job_file(lab: Lab, name: str) -> dict:
    return json.loads((lab.home / "jobs" / name / "job.json").read_text(encoding="utf-8"))


def test_f0_56_holds_the_shared_tests_of_plans_and_jobs(shared: Shared) -> None:
    """F0.56: the shared OT19 to OT34 (OT23 skipped: one token), OT77, OT78 and OT79.

    OT31 is not held through the loader's stand-in for Prove, whose cost stop real Prove does not
    have. It is held below, on F11's fixture system, where the gateway makes the stop."""
    shared.holds(*[i for i in ids("OT", 19, 34) if i not in ("OT23", "OT31")], "OT77", "OT78", "OT79")
    assert shared.outcomes["OT23"] == "skipped"


def test_OT31_cap_stops_the_job_with_no_verdict(tmp_path: Path) -> None:
    """OT31, on F11's fixture system: a run whose conversations cost more than its cap ends
    `stopped` with `stop_reason` `cap`; the job's `result` is `null`, and the comparison of its
    name has `verdict` `null` and `stopped` `cap`. The stop is the gateway's: the stand-in
    provider receives no request after the tally reaches the cap."""
    world, job, since = reach_cap(tmp_path)
    try:
        assert job["status"] == "stopped" and job["stop_reason"] == "cap", (job["status"], job["stop_reason"])
        assert job["result"] is None
        comparison = world.api.get(f"/comparisons/{q(job['name'])}").must_be(200).json
        assert comparison["verdict"] is None and comparison["stopped"] == "cap"
        assert world.provider.count() == since + 2, "a call left after the cap was reached"
    finally:
        world.close()


def test_f0_57_a_second_job_is_queued_until_the_first_ends(lab: Lab) -> None:
    """F0.57: with one job running, a second started job is `queued`, starts nothing of
    Prove's, and runs when the first ends.
    The `slow` comparison is planned after a baseline of its scenario has run (`baseline_for`), so
    it covers only scenarios its baseline ran."""
    first = start_slow(lab)
    # Running, with its own sweep begun: a sweep seen after this is not the first job's.
    wait(lab.api, first, until=lambda j: any(f"/jobs/{first}/" in part for c in lab.ran("poisson-prove")
                                             if "sweep" in c and "--dry-run" not in c for part in c))
    second = shared_support.start(lab.api, shared_support.plan(lab.api, lab.fx)["name"]).must_be(202).json
    assert second["status"] == "queued"
    sweeps = len([c for c in lab.ran("poisson-prove") if "sweep" in c and "--dry-run" not in c])
    time.sleep(0.5)
    now = lab.api.get(f"/jobs/{q(second['name'])}").must_be(200).json
    assert now["status"] == "queued" and now["started_at"] is None
    assert len([c for c in lab.ran("poisson-prove") if "sweep" in c and "--dry-run" not in c]) == sweeps
    assert lab.api.get(f"/jobs/{q(first)}").must_be(200).json["status"] == "running"
    lab.api.post(f"/jobs/{q(first)}/stop").must_be(200)
    assert wait(lab.api, first)["status"] == "stopped"
    assert wait(lab.api, second["name"])["status"] == "done"


def test_f0_57_queued_jobs_run_oldest_first(lab: Lab) -> None:
    """F0.57: the rest are queued, oldest first.
    The `slow` comparison is planned after a baseline of its scenario has run (`baseline_for`), so
    it covers only scenarios its baseline ran."""
    first = start_slow(lab)
    queued = [shared_support.start(lab.api, shared_support.plan(lab.api, lab.fx)["name"]).must_be(202).json["name"] for _ in range(2)]
    lab.api.post(f"/jobs/{q(first)}/stop").must_be(200)
    ended = [wait(lab.api, name) for name in queued]
    assert [j["status"] for j in ended] == ["done", "done"]
    assert ended[0]["started_at"] <= ended[0]["ended_at"] <= ended[1]["started_at"]


def test_f0_58_a_compare_job_keeps_proves_two_documents_as_printed(lab: Lab) -> None:
    """F0.58: a finished compare job's folder holds `diff.json` and `check.json` equal, as
    documents, to what Prove printed; O33 and O35 serve them after Prove's answer has changed,
    and run Prove for neither."""
    _, job = run_to_end(lab.api, lab.fx)
    name = job["result"]["name"]
    folder = lab.home / "jobs" / job["name"]
    printed = {v: loads_exact((lab.tools.data / f"{v}_default.json").read_bytes()) for v in ("diff", "check")}
    for verb in ("diff", "check"):
        assert same_document(loads_exact((folder / f"{verb}.json").read_bytes()), printed[verb]), verb
    worse = lab.fx.comparison("worse")
    (lab.tools.data / "diff_default.json").write_bytes(lab.fx.bytes(worse["diff"]))
    (lab.tools.data / "check_default.json").write_bytes(lab.fx.bytes(worse["check"]))
    ran = len(lab.ran("poisson-prove"))
    for _ in range(2):
        served = lab.api.get(f"/comparisons/{q(name)}").must_be(200)
        assert same_document(served.exact["prove"], printed["diff"])
        assert served.json["verdict"] == printed["diff"]["verdict"] != worse["verdict"]
        assert same_document(lab.api.get(f"/comparisons/{q(name)}/check").must_be(200).exact["check"], printed["check"])
    assert [c for c in lab.ran("poisson-prove")[ran:] if "diff" in c or "check" in c] == [], "Prove was run again on a read"
    lab.backend.restart()
    assert same_document(lab.api.get(f"/comparisons/{q(name)}").must_be(200).exact["prove"], printed["diff"])


def test_f0_58_the_job_ran_diff_and_check_once_against_the_baseline(lab: Lab) -> None:
    """F0.58: a compare job runs the arm's sweep, then `diff --json` and `check --json`
    once each, of the baseline's run and the arm's."""
    _, job = run_to_end(lab.api, lab.fx)
    arm = job_file(lab, job["name"])["runs"][0]["prove_run"]
    base = lab.fx.run(lab.fx.baseline["name"])["tool_id"]
    commands = lab.ran("poisson-prove")
    pairs = [c for c in commands if ("diff" in c or "check" in c)]
    assert sorted("diff" if "diff" in c else "check" for c in pairs) == ["check", "diff"]
    for c in pairs:
        assert base in c and arm in c and c.index(base) < c.index(arm), c


def test_f0_59_a_cap_stopped_job_has_no_diff_and_no_verdict(tmp_path: Path) -> None:
    """F0.59: a cap-stopped compare job has no
    `diff.json`; its comparison exists with `verdict: null`, `sentence: null` and
    `stopped: "cap"`, and Prove's `diff` was never run. The stop is the gateway's: no document
    of Prove's names it, and no exit code of Prove's is read as it."""
    world, job, _ = reach_cap(tmp_path)
    try:
        assert (job["status"], job["stop_reason"], job["result"]) == ("stopped", "cap", None)
        folder = world.home / "jobs" / job["name"]
        assert (folder / "job.json").is_file() and not (folder / "diff.json").exists()
        comparison = world.api.get(f"/comparisons/{q(job['name'])}").must_be(200).json
        assert (comparison["verdict"], comparison["sentence"], comparison["stopped"]) == (None, None, "cap")
        assert comparison["prove"] is None
        assert not world.commands("diff")
        assert job["name"] in names_of(world.api, f"/systems/{world.sys}/comparisons")
        printed = sorted((world.tools.folder / "printed").glob("*-sweep.txt"))
        assert not any("stopped_by" in p.read_text(encoding="utf-8") for p in printed), "Prove named the stop"
    finally:
        world.close()


def test_f0_59_a_job_a_person_stopped_makes_no_comparison(lab: Lab) -> None:
    """F0.59: a compare job stopped by a person makes no comparison.
    The `slow` comparison is planned after a baseline of its scenario has run (`baseline_for`), so
    it covers only scenarios its baseline ran."""
    job = start_slow(lab)
    wait(lab.api, job, until=lambda j: j["status"] != "queued")
    lab.api.post(f"/jobs/{q(job)}/stop").must_be(200)
    assert wait(lab.api, job)["stop_reason"] == "person"
    lab.api.get(f"/comparisons/{q(job)}").must_be_error(404, "not_found")
    assert job not in names_of(lab.api, f"/systems/{lab.s}/comparisons")


def test_f0_60_progress_is_read_from_proves_event_log(labs: Any) -> None:
    """F0.60: progress equals the event log's figures: with a `progress` line appended to the
    running run's `events.jsonl` saying 3 done, `episodes_done` is 3 while Prove has finished 1.
    The `slow` comparison is planned after a baseline of its scenario has run (`baseline_for`), so
    it covers only scenarios its baseline ran."""
    lab = labs(script=slower(None, 4000))
    job = start_slow(lab)
    running = wait(lab.api, job, until=lambda j: j["status"] in TERMINAL or (j["progress"]["episodes_done"] or 0) >= 1)
    assert running["status"] == "running" and running["progress"]["episodes_done"] == 1
    assert running["progress"]["episodes_total"] == 3
    logs = sorted(lab.tools.store.glob("*/events.jsonl"), key=lambda p: p.stat().st_mtime_ns)
    with open(logs[-1], "a", encoding="utf-8") as f:
        f.write(json.dumps({"schema": "poisson.run-event/1", "at": "2026-11-16T12:00:09.000000Z", "kind": "progress",
                            "detail": {"done": 3, "kept": 3, "errored": 0, "total": 3}}) + "\n")
    seen = wait(lab.api, job, until=lambda j: j["status"] in TERMINAL or j["progress"]["episodes_done"] != 1, seconds=3)
    assert seen["status"] == "running" and seen["progress"]["episodes_done"] == 3, seen["progress"]
    lab.api.post(f"/jobs/{q(job)}/stop").must_be(200)
    wait(lab.api, job)


def test_f0_61_holds_ot65(shared: Shared) -> None:
    shared.holds("OT65")


def test_f0_61_the_run_layer_holds_the_run_after_a_job_ends(lab: Lab) -> None:
    """F0.61: after a job ends, `.poisson/upstream/layer.json` holds that run: its scenarios,
    in the change library's own format; before, there was no layer."""
    layer = lab.folder / ".poisson" / "upstream" / "layer.json"
    assert not layer.exists()
    _, job = run_to_end(lab.api, lab.fx)
    assert layer.is_file()
    doc = json.loads(layer.read_text(encoding="utf-8"))
    assert doc["schema"].startswith("poisson.run_layer/")
    for scenario in lab.fx.plans["compare"]["scenarios"]:
        assert scenario in layer.read_text(encoding="utf-8"), scenario


def test_f0_61_a_stopped_job_writes_the_layer_too(lab: Lab) -> None:
    """F0.61: when a job ends, however it ends, the run layer is written.
    The `slow` comparison is planned after a baseline of its scenario has run (`baseline_for`), so
    it covers only scenarios its baseline ran. The
    baseline's own job writes the layer first, so the layer is taken away before the comparison
    starts, and the stopped job must write it again."""
    layer = lab.folder / ".poisson" / "upstream" / "layer.json"
    shared_support.baseline_for(lab.api, lab.fx, "slow")
    layer.unlink(missing_ok=True)
    job = shared_support.start(lab.api, shared_support.plan(lab.api, lab.fx, "slow")["name"]).must_be(202).json["name"]
    wait(lab.api, job, until=lambda j: j["status"] in TERMINAL or (j["progress"]["episodes_done"] or 0) >= 1)
    lab.api.post(f"/jobs/{q(job)}/stop").must_be(200)
    wait(lab.api, job)
    assert b"sc-slow" in layer.read_bytes()


def plant_running_job(lab: Lab, n: int = 13) -> str:
    """A job file that says `running`, with no process behind it, as a server that was killed
    would leave it. Written in the layout the README freezes."""
    name = f"{lab.fx.system}-compare-{n}"
    source = lab.home / "jobs" / f"{lab.fx.system}-compare-12"
    doc = json.loads((source / "job.json").read_text(encoding="utf-8"))
    plan = json.loads((lab.home / "plans" / f"{lab.fx.system}-compare-12.json").read_text(encoding="utf-8"))
    at = "2026-11-16T11:00:00Z"
    when = local_server.datetime.strptime(at, local_server.UTC_FORMAT).replace(tzinfo=local_server.timezone.utc)
    plan["plan"].update(id=local_server.made_id("pln", when, name), name=name, created_at=at, job=name, expires_at="2026-11-17T11:00:00Z")
    doc["job"].update(id=local_server.made_id("job", when, name), name=name, created_at=at, status="running", started_at=at,
                      ended_at=None, result=None,
                      progress={"episodes_done": 2, "episodes_total": 6, "spent_usd": None, "cap_usd": "5.00", "failed_not_agent": 0, "eta_s": None})
    doc.update(plan=name, runs=[], comparison=None)
    folder = lab.home / "jobs" / name
    folder.mkdir()
    (folder / "job.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    (folder / "log.jsonl").write_text(json.dumps({"n": 1, "at": at, "line": "Started."}) + "\n", encoding="utf-8")
    (lab.home / "plans" / f"{name}.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    return name


def test_f0_62_a_job_found_running_at_start_with_no_process_is_failed(lab: Lab) -> None:
    """F0.62: a job found `running` at the next start with no process behind it is marked
    `failed`, with one more log line saying the server stopped under it; the file says so too."""
    name = plant_running_job(lab)
    lab.backend.restart()
    job = lab.api.get(f"/jobs/{q(name)}").must_be(200).json
    assert job["status"] == "failed" and job["stop_reason"] is None and job["ended_at"] is not None
    lines = [l["line"] for l in lab.api.items(f"/jobs/{q(name)}/log")]
    assert len(lines) == 2 and lines[0] == "Started." and "server stopped" in lines[1].lower(), lines
    assert job_file(lab, name)["job"]["status"] == "failed"
    lab.backend.restart()
    assert len(lab.api.items(f"/jobs/{q(name)}/log")) == 2, "the line was written again at the next start"
    assert lab.api.get(f"/jobs/{q(lab.fx.system + '-compare-12')}").must_be(200).json["status"] == "done"
    fresh = shared_support.start(lab.api, shared_support.plan(lab.api, lab.fx)["name"]).must_be(202).json
    assert wait(lab.api, fresh["name"])["status"] == "done", "the dead job still holds the one place"


@pytest.mark.parametrize("arm", [{"kind": "ref", "ref": "main"}, {"kind": "local", "model": "llama3.2"}, {"kind": "replay"}],
                         ids=["ref", "local", "replay"])
def test_f0_63_an_arm_kind_that_waits_for_stage_6_is_planned_and_not_ready(lab: Lab, arm: dict) -> None:
    """F0.63: a plan with `arm.kind` `ref`, `local` or `replay` is made and carries `arm` as
    given. By F11.10 `arm_not_here` is answered for none of the five kinds; each is what the
    runs layer makes of it. A `ref` plan on this checkout is ready, carries the full commit
    (F11.11), and O24 starts a job that ends `done` with its export gone (F11.13). A `local`
    plan with no model server is not ready, `local_model_missing`, naming the model and the
    pull command (F11.15). A `replay` plan with no recording is not ready,
    `no_recording`, with the count (F11.16). Neither of those two can be started, and no job
    exists. The test keeps an older name, so its id stays."""
    made = shared_support.make_plan(lab.api, lab.fx, arm=arm).must_be(201).json
    assert (made["arm"]["kind"], made["arm"].get("ref"), made["arm"].get("model")) == (arm["kind"], arm.get("ref"), arm.get("model"))
    assert lab.api.get(f"/plans/{q(made['name'])}").must_be(200).json["arm"] == made["arm"]
    assert (made["not_ready"] or {}).get("reason") != "arm_not_here", made["not_ready"]
    before = names_of(lab.api, "/jobs")
    if arm["kind"] == "ref":
        commit = subprocess.run(["git", "rev-parse", "main^{commit}"], cwd=lab.folder, capture_output=True, text=True, check=True).stdout.strip()
        assert made["ready"] is True and made["not_ready"] is None, made["not_ready"]
        assert made["arm"]["commit"] == commit, made["arm"]
        job = wait(lab.api, shared_support.start(lab.api, made["name"]).must_be(202).json["name"])
        assert job["status"] == "done", job
        assert set(names_of(lab.api, "/jobs")) == set(before) | {job["name"]}
        assert not (lab.home / "jobs" / job["name"] / "ref").exists(), "the export outlived its job"
        assert [c for c in lab.ran("poisson-prove") if "sweep" in c and "--dry-run" not in c], "the ref job ran no sweep"
        return
    assert made["ready"] is False
    if arm["kind"] == "local":
        assert made["not_ready"]["reason"] == "local_model_missing", made["not_ready"]
        assert made["not_ready"]["names"] == ["llama3.2"] and made["not_ready"]["command"] == "ollama pull llama3.2", made["not_ready"]
        assert "llama3.2" in made["not_ready"]["sentence"]
    else:
        assert made["not_ready"]["reason"] == "no_recording", made["not_ready"]
        count = made["not_ready"]["count"]
        assert isinstance(count, int) and count > 0 and str(count) in made["not_ready"]["sentence"], made["not_ready"]
    shared_support.start(lab.api, made["name"]).must_be_error(409, "refused", "not_ready")
    assert names_of(lab.api, "/jobs") == before
    assert lab.api.get(f"/jobs/{q(made['name'])}").status == 404
    assert not (lab.home / "jobs" / made["name"]).exists()
    assert not [c for c in lab.ran("poisson-prove") if "sweep" in c and "--dry-run" not in c]


def test_f0_63_the_two_arm_kinds_of_stage_3_are_ready(lab: Lab) -> None:
    """F0.63: `working_tree` and `model` plans are ready; an unknown kind is refused."""
    assert shared_support.plan(lab.api, lab.fx)["ready"] is True
    assert shared_support.plan(lab.api, lab.fx, "model_swap")["ready"] is True
    shared_support.make_plan(lab.api, lab.fx, arm={"kind": "moon_phase"}).must_be_error(400, "bad_request", "unknown_arm")


def test_f0_64_own_cloud_is_planned_and_not_ready(lab: Lab) -> None:
    """F0.64: a plan with `where: "own_cloud"` is made with `ready: false`, `where_not_here`,
    and cannot be started."""
    made = shared_support.make_plan(lab.api, lab.fx, where="own_cloud").must_be(201).json
    assert made["where"] == "own_cloud" and made["ready"] is False
    assert made["not_ready"]["reason"] == "where_not_here" and isinstance(made["not_ready"]["sentence"], str)
    shared_support.start(lab.api, made["name"]).must_be_error(409, "refused", "not_ready")
    assert lab.api.get(f"/jobs/{q(made['name'])}").status == 404


def test_f0_65_holds_ot15_to_ot18(shared: Shared) -> None:
    shared.holds("OT15", "OT16", "OT17", "OT18")


def test_f0_65_a_cursor_with_one_character_changed_is_refused(lab: Lab) -> None:
    """F0.65: a cursor the server gave, with any one character changed, answers
    `bad_request`; unchanged, it still answers the next page."""
    for path in (f"/systems/{lab.s}/plans", "/jobs", f"/systems/{lab.s}/runs", f"/runs/{q(lab.captured)}/rows"):
        cursor = lab.api.get(path, query={"limit": 2}).must_be(200).json["next_cursor"]
        assert isinstance(cursor, str) and cursor
        for i in sorted({0, len(cursor) // 3, len(cursor) // 2}):
            swap = "A" if cursor[i] != "A" else "B"
            changed = cursor[:i] + swap + cursor[i + 1:]
            lab.api.get(path, query={"limit": 2, "cursor": changed}).must_be_error(400, "bad_request")
        lab.api.get(path, query={"limit": 2, "cursor": cursor}).must_be(200)


def test_f0_65_a_cursor_outlives_a_restart_and_a_made_up_one_is_refused(lab: Lab) -> None:
    """F0.65: a cursor is good across a restart (it is signed with the session key, which
    is made from the token file), and a made-up one never is."""
    path = f"/systems/{lab.s}/plans"
    first = lab.api.get(path, query={"limit": 2}).must_be(200).json
    lab.backend.restart()
    second = lab.api.get(path, query={"limit": 2, "cursor": first["next_cursor"]}).must_be(200).json
    assert not {i["id"] for i in first["items"]} & {i["id"] for i in second["items"]}
    import base64

    forged = base64.urlsafe_b64encode(json.dumps([first["items"][-1]["created_at"], first["items"][-1]["id"]]).encode()).decode()
    lab.api.get(path, query={"limit": 2, "cursor": forged}).must_be_error(400, "bad_request")


def test_f0_66_names_count_up_and_are_not_reused_after_a_restart(lab: Lab) -> None:
    """F0.66: the third compare plan of a system is `…-compare-3`; after `restart()` the next
    is `…-compare-4`; each kind counts on its own."""
    second = lab.api.post("/systems", {"dir": str(lab.root / "second")}).must_be(201).json["name"]
    made = [shared_support.plan(lab.api, lab.fx, "compare", system=second)["name"] for _ in range(3)]
    assert made == [f"{second}-compare-{n}" for n in (1, 2, 3)]
    assert shared_support.plan(lab.api, lab.fx, "baseline", system=second)["name"] == f"{second}-base-1"
    assert shared_support.plan(lab.api, lab.fx, "smoke", system=second)["name"] == f"{second}-smoke-1"
    lab.backend.restart()
    assert shared_support.plan(lab.api, lab.fx, "compare", system=second)["name"] == f"{second}-compare-4"
    assert shared_support.plan(lab.api, lab.fx)["name"] == f"{lab.fx.system}-compare-13"
    revised = lab.api.post(f"/plans/{q(made[0])}/revise", {"cap_usd": "4.00"}).must_be(201).json
    assert revised["name"] == f"{second}-compare-5"


def test_f0_66_ids_are_made_as_section_8_says(lab: Lab) -> None:
    """F0.66: a plan's and a job's id is new each time and ordered by time; a run's, a
    comparison's and a row's is derived from the install, the kind and the tool's own id."""
    first = shared_support.plan(lab.api, lab.fx)
    lab.backend.advance(2)
    second = shared_support.plan(lab.api, lab.fx)
    assert ID.match(first["id"]) and first["id"] != second["id"] and first["id"] < second["id"]
    tool_id = {r["name"]: r["tool_id"] for r in lab.fx.runs}
    for run in lab.fx.runs:
        assert lab.api.get(f"/runs/{q(run['name'])}").must_be(200).json["id"] == local_server.derived_id(lab.fx.install, "run", run["tool_id"])
    for c in lab.fx.comparisons_newest_first[:10]:
        own = local_server.own_id_of_comparison(tool_id[c["before"]], tool_id[c["after"]])
        assert lab.api.get(f"/comparisons/{q(c['name'])}").must_be(200).json["id"] == local_server.derived_id(lab.fx.install, "cmp", own)
    for row in lab.rows(lab.captured):
        own = local_server.own_id_of_row(tool_id[lab.captured], row["config_hash"], row["replicate"])
        assert row["id"] == local_server.derived_id(lab.fx.install, "row", own)


def test_f0_67_an_idempotency_key_is_honoured_after_a_restart(lab: Lab) -> None:
    """F0.67: the same key and body after `restart()` answer the same plan with
    `Idempotent-Replayed: true`, and a different body with that key is still refused."""
    path = f"/systems/{lab.s}/plans"
    first = lab.api.post(path, lab.fx.plans["compare"], key="f0-67-key").must_be(201)
    before = names_of(lab.api, path)
    lab.backend.restart()
    again = lab.api.post(path, lab.fx.plans["compare"], key="f0-67-key").must_be(201)
    assert again.header("Idempotent-Replayed") == "true" and again.json == first.json
    lab.api.post(path, {**lab.fx.plans["compare"], "cap_usd": "4.00"}, key="f0-67-key").must_be_error(409, "refused", "key_reused")
    assert names_of(lab.api, path) == before
    file = json.loads((lab.home / "plans" / f"{first.json['name']}.json").read_text(encoding="utf-8"))
    assert file["idempotency_key"] == "f0-67-key" and len(file["body_sha256"]) == 64


def test_f0_67_a_key_is_forgotten_after_24_hours(lab: Lab) -> None:
    """F0.67: a key is honoured one minute before 24 hours from the record's `created_at`, and
    not one second after: then the same key and body make a new plan."""
    path = f"/systems/{lab.s}/plans"
    first = lab.api.post(path, lab.fx.plans["compare"], key="f0-67-day").must_be(201)
    lab.backend.advance(24 * 3600 - 60)
    assert lab.api.post(path, lab.fx.plans["compare"], key="f0-67-day").must_be(201).header("Idempotent-Replayed") == "true"
    lab.backend.advance(61)
    later = lab.api.post(path, lab.fx.plans["compare"], key="f0-67-day").must_be(201)
    assert later.header("Idempotent-Replayed") in (None, "false")
    assert later.json["name"] != first.json["name"]


def test_f0_67_a_started_jobs_key_is_honoured_after_a_restart_too(lab: Lab) -> None:
    """F0.67: the key is kept on the record it made: O24's on the job."""
    p = shared_support.plan(lab.api, lab.fx)
    first = shared_support.start(lab.api, p["name"], key="f0-67-start").must_be(202).json
    wait(lab.api, first["name"])
    jobs = names_of(lab.api, "/jobs")
    lab.backend.restart()
    again = shared_support.start(lab.api, p["name"], key="f0-67-start")
    assert again.header("Idempotent-Replayed") == "true" and again.json["id"] == first["id"]
    assert names_of(lab.api, "/jobs") == jobs
