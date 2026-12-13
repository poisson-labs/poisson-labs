"""Checks the demo recording's test files share: paths compared as the file system resolves
them, the fork's files at its commit, Prove's seed for a replicate, and what must hold of the
registered checkout and of `trees/` after a job of any end. It shares no code with any build.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path
from typing import Any


def support() -> Any:
    import dr_support

    return dr_support


def same(a: str | Path, b: str | Path) -> bool:
    return os.path.realpath(a) == os.path.realpath(b)


def at_commit(checkout: Path, commit: str) -> dict[str, str]:
    out = {}
    for line in support().kd.git(checkout, "ls-tree", "-r", commit).splitlines():
        meta, path = line.split("\t", 1)
        blob = subprocess.run(["git", "-C", str(checkout), "cat-file", "blob", meta.split()[2]], capture_output=True).stdout
        out[path] = hashlib.sha256(blob).hexdigest()
    return out


def seed_of(salt: str, config_hash: str, replicate: int) -> int:
    """Prove's seed for one replicate of one cell: the first four bytes, big-endian, of the
    SHA-256 of `salt:config_hash:replicate`."""
    return int.from_bytes(hashlib.sha256(f"{salt}:{config_hash}:{replicate}".encode()).digest()[:4], "big")


def checkout_untouched(rec: Any) -> None:
    """DR.20, held of a job of any end: the registered checkout, `.git` included, is byte for
    byte as before, and every git command run in it is one the job may run."""
    dr = support()
    assert rec.before_job, "the checkout was not read before the job"
    after = rec.after_job or dr.kd.tree(rec.checkout, skip=(".poisson",))
    assert dr.kd.moved(rec.before_job, after) == [], f"the job changed the registered checkout: {dr.kd.moved(rec.before_job, after)[:8]}"
    for one in rec.job_git():
        if not dr.inside(one["where"], rec.checkout):
            continue
        assert one["verb"] in dr.GIT_ALLOWED, f"git {one['verb']} was run in the registered checkout: {one['argv']}"
        if one["verb"] == "status":
            assert any(a.startswith("--porcelain") for a in one["argv"]), one["argv"]
        if one["verb"] == "archive":
            assert not any(a in ("-o", "--remote", "--exec") or a.startswith(("--output", "--remote=", "--exec=")) for a in one["argv"]), one["argv"]
    assert dr.kd.git(rec.checkout, "worktree", "list", "--porcelain").count("worktree ") == 1
    assert dr.kd.git(rec.checkout, "stash", "list") == ""
    assert not (rec.checkout / "prove-runs").exists(), "a Prove store was made in the registered checkout"
    assert not list(rec.checkout.rglob("*.jsonl.gz")), "a tape is under the registered checkout"


def trees_gone(rec: Any) -> None:
    assert not (rec.folder / "trees").exists(), "trees/ is still in the job's folder after its end"


# ---------------------------------------------------------------- a recording's folder, read on its own

def worse_scenarios(diff: dict) -> set[str]:
    """The scenarios with a cell that reads `worse` in one of Prove's `diff/1` documents."""
    return {cell["config"]["scenario"] for held in diff["by_event"].values() for cell in held["cells"] if cell.get("verdict") == "worse"}


def check_job_folder(folder: Path) -> dict:
    """What holds of a recording that passed every gate, read from its job's folder alone, with
    no world and no server: the documents the job left, each held to the others. Gives the facts
    it read (`spent`, `cap`, `salt`, `scenarios`, `replicates`)."""
    import json
    import re
    from decimal import Decimal

    dr = support()
    fmt = dr.fmt

    def read(name: str) -> Any:
        return json.loads((folder / name).read_text(encoding="utf-8"))

    job_doc = read("job.json")
    job = job_doc["job"]
    block = job_doc.get(dr.KIND) if isinstance(job_doc.get(dr.KIND), dict) else job.get(dr.KIND)
    assert job["kind"] == dr.KIND and job["status"] == "done", (job["kind"], job["status"])
    assert block["pilot"] is False, "this job is a pilot"
    assert [block["gates"][n]["passed"] for n in ("1", "2", "3", "4")] == [True, True, True, True], block["gates"]
    assert not (folder / "trees").exists(), "trees/ is still in the job's folder"
    demo_bytes = (folder / "demo.json").read_bytes()
    demo = json.loads(demo_bytes)
    assert block["demo_json"] == hashlib.sha256(demo_bytes).hexdigest()
    assert set(demo) == set(dr.DEMO_KEYS), sorted(set(demo) ^ set(dr.DEMO_KEYS))
    scenarios, replicates = demo["scenarios"], demo["replicates"]
    # the sides, the salt and the seeds
    assert sorted(p.name for p in (folder / "tapes").iterdir()) == ["base", "change"]
    manifests = {side: read(f"tapes/{side}/manifest.json") for side in dr.SIDES}
    salt = manifests["base"]["run_salt"]
    assert re.fullmatch(r"[0-9a-f]{16}", salt or ""), salt
    assert manifests["change"]["run_salt"] == salt == block["salt"], "the two sides are not on one salt"
    runs = {side: json.loads((folder / f"sweep_{side}.json").read_text(encoding="utf-8"))["run_id"] for side in dr.SIDES}
    heads: dict[str, list[dict]] = {}
    for side in dr.SIDES:
        held = manifests[side]
        assert set(held) == set(dr.MANIFEST_KEYS), sorted(set(held) ^ set(dr.MANIFEST_KEYS))
        assert held["prove_run_ids"] == [runs[side]] == [block["sides"][side]["run"]]
        assert held["fork_repo"] == demo["system"] and held["fork_commit"] == demo["source"]["commit"]
        assert held["model_map"] == {} and {"agent": held["model"], "user": held["user_model"]} == demo["recorded"]["models"]
        tapes = fmt.tapes_in(folder / "tapes" / side)
        heads[side] = [dr.tape_head(p) for p in tapes]
        on_disk = sorted((p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for p in tapes)
        assert sorted((t["file"], t["sha256"]) for t in demo["sides"][side]["tapes"]) == on_disk
        assert sorted((t["file"], t["sha256"]) for t in held["tapes"]) == on_disk
        assert demo["sides"][side]["count"] == len(tapes) == len(scenarios) * replicates
        counts: dict[str, int] = {}
        for head in heads[side]:
            assert head["outcome"] is not None
            counts[head["scenario"]] = counts.get(head["scenario"], 0) + 1
        assert counts == {scenario: replicates for scenario in scenarios}, counts
        total = sum((dr.tape_cost(p) for p in tapes), Decimal(0))
        assert Decimal(demo["cost_when_recorded_usd"][side]) == total
    assert sorted((h["config_hash"], h["seed"]) for h in heads["base"]) == sorted((h["config_hash"], h["seed"]) for h in heads["change"]), \
        "the change side is not on the base side's seeds"
    listed = read("tapes.json")["tapes"]
    assert sorted((e["side"], e["file"]) for e in listed) == sorted((side, p.name) for side in dr.SIDES for p in fmt.tapes_in(folder / "tapes" / side))
    assert all(e["run"] == runs[e["side"]] for e in listed)
    # the cap, and what the replays may spend
    ledger = [json.loads(line) for line in (folder / "ledger.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert {line["side"] for line in ledger} == set(dr.SIDES), "a ledger line is not one of the two sides'"
    spent = sum((Decimal(line["cost_usd"]) for line in ledger), Decimal(0))
    cap = Decimal(job["progress"]["cap_usd"])
    assert spent <= cap, f"the recording spent {spent}, over its cap of {cap}"
    assert Decimal(job["progress"]["spent_usd"]) == spent
    # the replays and the two comparisons
    replay = read("replay.json")
    assert replay["misses"] == [] and replay["unconsumed"] == [] and replay["judge_served"] is False, replay
    every, first = read("diff_all.json"), read("diff_first.json")
    for doc in (every, first):
        assert doc["verdict"] == "worse" and doc["seed_identity_match"] is True, (doc["verdict"], doc["seed_identity_match"])
    assert worse_scenarios(every) & worse_scenarios(first), "no scenario is worse in both comparisons"
    assert every["runs"] == {"a": runs["base"], "b": runs["change"]} if "runs" in every else True
    # demo.json, the change and the packages
    design = demo["design"]
    assert set(design) == set(dr.DESIGN_KEYS) and dr.sha(design) == block["design_sha256"]
    assert [x for x in _numbers(design)] == [replicates], "a figure in the design is a number"
    for doc in (every, first):
        if "threshold_source" in doc:
            assert doc["threshold_source"] == "recorded" and Decimal(str(doc["threshold"])) == Decimal(design["max_mde"]), \
                (doc["threshold_source"], doc["threshold"], design["max_mde"])
    patch = folder / "change" / f"{Path(demo['change']['file']).stem}.patch"
    assert sorted(p.name for p in (folder / "change").iterdir()) == ["LABEL", patch.name]
    assert hashlib.sha256(patch.read_bytes()).hexdigest() == demo["change"]["patch_sha256"] == demo["sides"]["change"]["tree"]["patch_sha256"]
    assert (folder / "change" / "LABEL").read_text(encoding="utf-8").rstrip("\n") == demo["change"]["label"] == design["change"]["label"]
    assert demo["smoke"]["replicate"] == 0 and demo["smoke"]["scenario"] in scenarios
    assert block["salt"] not in demo_bytes.decode("utf-8")
    packages = read("packages.json")
    assert set(packages) == {"schema", "python", "packages"} and packages["schema"] == "poisson.lab.demo_packages/1"
    return {"spent": spent, "cap": cap, "salt": salt, "scenarios": scenarios, "replicates": replicates, "runs": runs}


def _numbers(value: Any) -> list[Any]:
    if isinstance(value, dict):
        return [x for held in value.values() for x in _numbers(held)]
    if isinstance(value, list):
        return [x for held in value for x in _numbers(held)]
    return [value] if isinstance(value, (int, float)) and not isinstance(value, bool) else []
