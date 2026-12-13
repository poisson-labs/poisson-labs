"""The job's two sides, the salt and the pairing: DR.14 to DR.21.

Most tests here read one recording that passed every gate (the `recording` fixture: 3 scenarios,
30 a side, made once), from what the stand-in Prove was asked, what crossed the recorder's seam
and what the job's folder holds. The ends that are not `done` each run a job of their own.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from dr_checks import at_commit, checkout_untouched, same, seed_of, trees_gone

pytestmark = pytest.mark.server


def support() -> Any:
    import dr_support

    return dr_support


# ---------------------------------------------------------------- DR.14

def test_dr_14_the_base_sides_sweep(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    base = recording.side("base")
    argv = base["argv"]
    assert "sweep" in argv and "--yes" in argv and "--dry-run" not in argv
    assert dr.value_of(argv, "--salt") == [recording.plan_block["salt"]], f"the base side's salt is not the plan's: {argv}"
    assert f"--max-mde={dr.MAX_MDE}" in argv and "--max-mde" not in argv, argv
    assert dr.value_of(argv, "--replicates") == [str(dr.REPLICATES)]
    assert not any(a.startswith("--pair-with") for a in argv), "the base side pairs with a run"
    stores = dr.value_of(argv, "--store")
    assert len(stores) == 1 and same(stores[0], recording.folder / "store") and os.path.isabs(stores[0]), stores
    assert dr.value_of(argv, "--name") == [f"{recording.name}-base"]
    assert same(base["cwd"], recording.folder / "trees" / "base"), f"the base side ran in {base['cwd']}"
    assert same(base["setup"], recording.folder / "trees" / "base" / "poisson.toml")
    assert base["mode"] == "record" and base["scenarios"] == list(dr.SCENARIOS)
    assert base["tree"] == at_commit(recording.checkout, recording.commit), "trees/base is not the commit's files"


# ---------------------------------------------------------------- DR.15

def test_dr_15_the_change_sides_sweep(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    base, change = recording.side("base"), recording.side("change")
    argv = change["argv"]
    assert "sweep" in argv and "--yes" in argv
    assert dr.value_of(argv, "--pair-with") == [base["run_id"]], f"the change side is not paired with the base run's id: {argv}"
    assert not any(a.startswith("--salt") for a in argv), "the change side carries --salt, which Prove refuses beside --pair-with"
    assert f"--max-mde={dr.MAX_MDE}" in argv and "--max-mde" not in argv, f"the change side's sweep does not carry the gate's setting: {argv}"
    assert dr.value_of(argv, "--replicates") == [str(dr.REPLICATES)]
    stores = dr.value_of(argv, "--store")
    assert len(stores) == 1 and same(stores[0], recording.folder / "store")
    assert dr.value_of(argv, "--name") == [f"{recording.name}-change"]
    assert same(change["cwd"], recording.folder / "trees" / "change"), f"the change side ran in {change['cwd']}"
    assert same(change["setup"], recording.folder / "trees" / "change" / "poisson.toml")
    assert change["mode"] == "record" and change["scenarios"] == list(dr.SCENARIOS)
    assert change["began_ns"] > base["ended_ns"], "the change side's Prove started before the base side's ended"
    assert len(recording.sides) == 2, f"{len(recording.sides)} sweeps ran through a forwarding gateway, not the two sides"


# ---------------------------------------------------------------- DR.16

def test_dr_16_both_sides_are_on_the_plans_salt_and_the_change_on_the_bases_seeds(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    salt = recording.plan_block["salt"]
    for side in dr.SIDES:
        assert recording.manifest(side)["run_salt"] == salt, f"the {side} side manifest's run_salt is not the plan's salt"
    base_run, change_run = recording.side("base")["run_id"], recording.side("change")["run_id"]
    base = {(r["config_hash"], r["replicate_index"]): r["seed"] for r in recording.rows[base_run]}
    change = {(r["config_hash"], r["replicate_index"]): r["seed"] for r in recording.rows[change_run]}
    assert len(base) == len(dr.SCENARIOS) * dr.REPLICATES
    assert change == base, "a conversation of the change side is not on the base side's seed"
    for (config_hash, replicate), seed in base.items():
        assert seed == seed_of(salt, config_hash, replicate), "a base seed is not the plan's salt's seed for that scenario and replicate"
    heads = {side: sorted((h["scenario"], h["config_hash"], h["seed"]) for h in recording.heads(side)) for side in dr.SIDES}
    assert heads["base"] == heads["change"], "the change side's tapes are not named for the base side's seeds"
    assert sorted((c, s) for _, c, s in heads["base"]) == sorted((c, s) for (c, _), s in base.items())
    assert recording.block["salt"] == salt


def test_dr_16_a_base_run_on_another_salt_fails_the_job_before_the_change_side(world: Any) -> None:
    import dr_read

    world.how(ignore_salt=True)
    rec = dr_read.run_once(world)
    rec.ended("failed")
    assert rec.failed and rec.failed["reason"] == "salt_differs", rec.failed
    assert len(rec.sides) == 1, "the change side started on a baseline whose salt is not the plan's"
    assert {line["side"] for line in rec.ledger} == {"base"}
    assert not rec.demo_path.exists() and not (rec.folder / "diff_all.json").exists() and rec.replays == []
    trees_gone(rec)
    checkout_untouched(rec)


# ---------------------------------------------------------------- DR.17

def test_dr_17_the_tapes_are_under_base_and_change_and_nowhere_else(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    folder = recording.folder
    assert sorted(p.name for p in (folder / "tapes").iterdir()) == ["base", "change"], sorted(p.name for p in (folder / "tapes").iterdir())
    for side in dr.SIDES:
        assert len(recording.tapes(side)) == len(dr.SCENARIOS) * dr.REPLICATES, f"{side}: {len(recording.tapes(side))} tapes"
    everywhere = [p for root in (recording.home, recording.tools, recording.checkout) for p in root.rglob("*.jsonl.gz")]
    assert all(p.parent in (folder / "tapes" / "base", folder / "tapes" / "change") for p in everywhere), \
        f"tapes outside the two sides: {[str(p) for p in everywhere if p.parent.name not in dr.SIDES][:5]}"
    assert not [p for p in folder.rglob("*") if p.is_dir() and p.name in ("new", "old")], "a folder of the job is named new or old"
    assert {line["side"] for line in recording.ledger} == set(dr.SIDES), {line["side"] for line in recording.ledger}
    assert {s["side"] for s in recording.sessions} == {*dr.SIDES, *dr.REPLAY_SIDES}, sorted({s["side"] for s in recording.sessions})


def test_dr_17_tapes_json_lists_exactly_the_sealed_tapes_each_with_its_sides_run(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    kept = recording.tapes_json
    assert kept["schema"] == "poisson.lab.tapes/1"
    keys = {"side", "file", "sha256", "bytes", "scenario", "config_hash", "seed", "run"}
    assert all(set(e) == keys for e in kept["tapes"]), [sorted(e) for e in kept["tapes"]][:2]
    on_disk = {(side, p.name): p for side in dr.SIDES for p in recording.tapes(side)}
    assert sorted((e["side"], e["file"]) for e in kept["tapes"]) == sorted(on_disk), "tapes.json does not list exactly the job's tapes"
    runs = {side: recording.side(side)["run_id"] for side in dr.SIDES}
    for entry in kept["tapes"]:
        tape = on_disk[(entry["side"], entry["file"])]
        head = dr.tape_head(tape)
        assert entry["sha256"] == hashlib.sha256(tape.read_bytes()).hexdigest() and entry["bytes"] == tape.stat().st_size
        assert (entry["scenario"], entry["config_hash"], entry["seed"]) == (head["scenario"], head["config_hash"], head["seed"])
        assert entry["run"] == runs[entry["side"]], "a tape's run is not its side's Prove run"
        assert head["outcome"] is not None, "a sealed tape keeps no outcome"


# ---------------------------------------------------------------- DR.18

def test_dr_18_each_side_is_sealed_through_the_recorder_once_its_session_is_closed(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    salt = recording.plan_block["salt"]
    for side in dr.SIDES:
        tapes = recording.folder / "tapes" / side
        opened = [r for r in recording.records if same(r["tapes"], tapes)]
        assert len(opened) == 1, f"the {side} side was recorded through the seam {len(opened)} times"
        assert opened[0]["scenarios"] == list(dr.SCENARIOS) and opened[0]["commit"] == recording.commit
        sessions = [s for s in recording.sessions if s["mode"] == "record" and s["side"] == side]
        assert len(sessions) == 1 and sessions[0]["closed_ns"] is not None, f"the {side} side's gateway was left open"
        seals = [s for s in recording.seals if same(s["tapes"], tapes)]
        assert seals, f"the {side} side was not sealed through the recorder at the seam"
        assert all(s["at_ns"] > sessions[0]["closed_ns"] for s in seals), f"the {side} side was sealed before its session was closed"
        assert seals[0]["run"] == recording.side(side)["run_id"] and seals[0]["salt"] == salt
        assert seals[0]["rows"] == len(dr.SCENARIOS) * dr.REPLICATES, "the side was not sealed from its run's rows"
    assert recording.records[0]["pinned_date"] == recording.records[1]["pinned_date"] is not None, "the two sides ran on two pinned dates"


def test_dr_18_each_side_manifest_holds_the_eighteen_keys(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    for side in dr.SIDES:
        held = recording.manifest(side)
        assert set(held) == set(dr.MANIFEST_KEYS), sorted(set(held) ^ set(dr.MANIFEST_KEYS))
        assert held["app"] == dr.SYSTEM and held["fork_repo"] == dr.SYSTEM and held["fork_commit"] == recording.commit
        assert held["prove_run_ids"] == [recording.side(side)["run_id"]] and held["run"] == recording.name
        assert held["model"] == "gpt-4.1-mini" and held["user_model"] == "gpt-4.1-mini" and held["model_map"] == {}
        assert held["patches_sha256"] is None and held["template_constants"] is None
        on_disk = sorted((p.name, hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_size) for p in recording.tapes(side))
        assert [(t["file"], t["sha256"], t["bytes"]) for t in held["tapes"]] == on_disk
    assert recording.manifest("base")["pinned_date"] == recording.manifest("change")["pinned_date"]


# ---------------------------------------------------------------- DR.19

@pytest.mark.git
def test_dr_19_the_change_tree_differs_from_the_base_tree_in_the_one_file(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    base, change = recording.side("base")["tree"], recording.side("change")["tree"]
    moved = sorted(k for k in set(base) | set(change) if base.get(k) != change.get(k))
    assert moved == [dr.PATCH_FILE] == [recording.plan_block["file"]], f"trees/change differs from trees/base in {moved}"
    patched = subprocess.run(["git", "-C", str(recording.checkout), "show", f"{recording.commit}:{dr.PATCH_FILE}"], capture_output=True,
                             text=True).stdout.replace("- When the policy allows it, issue the refund in this conversation.",
                                                       "- Never issue a refund in this conversation. Send the customer to the airport desk.")
    assert change[dr.PATCH_FILE] == hashlib.sha256(patched.encode("utf-8")).hexdigest(), "the patch was not applied as the plan holds it"


@pytest.mark.git
def test_dr_19_the_patch_is_applied_by_git_in_the_change_tree_once_and_nowhere_else(recording: Any) -> None:
    recording.ended("done")
    applies = [one for one in recording.job_git() if one["verb"] == "apply"]
    assert len(applies) == 1, f"git apply ran {len(applies)} times in the job"
    assert same(applies[0]["where"], recording.folder / "trees" / "change"), f"git apply ran in {applies[0]['where']}"
    assert not any(a in ("--index", "--cached", "-3", "--3way") for a in applies[0]["argv"]), applies[0]["argv"]
    assert not (recording.folder / "trees" / "change" / ".git").exists()
    archives = [one for one in recording.job_git() if one["verb"] == "archive"]
    assert archives and all(recording.commit in one["argv"] for one in archives), "the trees are not git archive of the plan's commit"


@pytest.mark.git
def test_dr_19_trees_is_gone_after_the_job(recording: Any, pilot: Any) -> None:
    recording.ended("done")
    trees_gone(recording)
    pilot.ended("done")
    trees_gone(pilot)


@pytest.mark.git
def test_dr_19_trees_left_by_a_server_that_stopped_under_the_job_is_removed_at_the_next_start(world: Any) -> None:
    import json

    dr = support()
    plan = world.planned_pilot()
    name = world.started(plan)
    job = world.wait(name)
    assert job["status"] == "done", world.log(name)
    # the job's own files, put back as a server that stopped mid-job would have left them
    folder = world.job_folder(name)
    (folder / "trees" / "base").mkdir(parents=True)
    (folder / "trees" / "base" / "poisson.toml").write_text("left behind\n", encoding="utf-8")
    file = folder / "job.json"
    held = json.loads(file.read_text(encoding="utf-8"))
    held["job"].update(status="running", ended_at=None)
    file.write_text(json.dumps(held), encoding="utf-8")
    world.backend.restart()
    again = world.job(name)
    assert again["status"] == "failed" and again["kind"] == dr.KIND
    assert not (folder / "trees").exists(), "trees/ outlived the server that stopped under the job"


# ---------------------------------------------------------------- DR.20

@pytest.mark.git
def test_dr_20_the_registered_checkout_is_byte_for_byte_as_before(recording: Any, pilot: Any) -> None:
    recording.ended("done")
    checkout_untouched(recording)
    assert [one for one in recording.job_git() if support().inside(one["where"], recording.checkout)], "git was asked nothing in the checkout"
    pilot.ended("done")
    checkout_untouched(pilot)


@pytest.mark.git
def test_dr_20_the_plan_too_leaves_the_checkout_and_its_git_folder_alone(recording: Any) -> None:
    dr = support()
    assert recording.plan is not None, recording.error
    assert dr.kd.moved(recording.before_plan, recording.before_job) == [], "the plan changed the registered checkout"
    for one in recording.git[:recording.git_at_start]:
        if dr.inside(one["where"], recording.checkout):
            assert one["verb"] in dr.GIT_ALLOWED, f"git {one['verb']} was run in the registered checkout for the plan: {one['argv']}"


# ---------------------------------------------------------------- DR.21

def test_dr_21_every_prove_store_the_job_writes_is_its_own(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    store = recording.folder / "store"
    for sweep in recording.mine:
        given = dr.value_of(sweep["argv"], "--store")
        assert len(given) == 1 and same(given[0], store), f"a sweep of the job wrote to {given}"
    for command in recording.commands:
        if "diff" in command:
            assert [same(s, store) for s in dr.value_of(command, "--store")] == [True], f"a diff read another store: {command}"
    made = {p.parent for p in recording.home.rglob("manifest.json") if (p.parent / "rows.jsonl").is_file()}
    assert made and all(p.parent == store for p in made), f"Prove runs outside the job's store: {[str(p) for p in made if p.parent != store]}"
    assert len(made) == 6, f"the job's store holds {len(made)} runs, not the two sides and the four replays"
    for root, before in recording.outside_before.items():
        assert dr.kd.moved(before, recording.outside_after[root]) == [], "the job wrote in the system's own Prove store"
    assert not (recording.checkout / "prove-runs").exists()
    assert not [p for p in recording.checkout.rglob("rows.jsonl")], "the checkout holds a Prove store the job made"
