"""`demo.json`, the change beside it and the packages file: DR.32 to DR.38.

The recording that passed every gate is read once (the `recording` fixture), and its `demo.json`
is held key by key, each value read back by the tests' own hand from the documents the
job left: the plan, the side manifests, `tapes.json` and the tapes' own bytes. The keyless demo's
own frozen checks of a demo's files (`tests/keyless_demo/kd_wheel.py`) are run on it too.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import platform
import re
import shutil
import socket
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from dr_checks import seed_of

pytestmark = pytest.mark.server

VERDICT_WORDS = ("worse", "safer", "better", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")
UTC_SECOND = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
#: The version the stand-in Prove of the shared recording prints (conftest.py).
PROVE_VERSION = "0.5.3"


def support() -> Any:
    import dr_support

    return dr_support


def run(world: Any, **how: Any) -> Any:
    import dr_read

    return dr_read.run_once(world, **how)


def outside_design(doc: dict) -> dict:
    return {k: v for k, v in doc.items() if k != "design"}


def leaves(value: Any) -> list[Any]:
    if isinstance(value, dict):
        return [x for held in value.values() for x in leaves(held)]
    if isinstance(value, list):
        return [x for held in value for x in leaves(held)]
    return [value]


def numbers(value: Any) -> list[Any]:
    return [x for x in leaves(value) if isinstance(x, (int, float)) and not isinstance(x, bool)]


def as_a_demo(rec: Any, tmp: Path) -> Path:
    """The files the wheel's build takes from the job's folder, laid as the wheel lays them."""
    root = tmp / "demo"
    root.mkdir()
    shutil.copy(rec.demo_path, root / "demo.json")
    shutil.copytree(rec.folder / "tapes", root / "tapes")
    shutil.copytree(rec.folder / "change", root / "change")
    return root


# ---------------------------------------------------------------- DR.32

def test_dr_32_demo_json_is_written_when_every_gate_passed(recording: Any) -> None:
    recording.ended("done")
    assert recording.demo_path.is_file(), "every gate passed and no demo.json was written"
    assert recording.block["demo_json"] == hashlib.sha256(recording.demo_path.read_bytes()).hexdigest(), \
        "job.json's demo_json is not the SHA-256 of demo.json"
    assert all(gate["passed"] is True for gate in recording.block["gates"].values())


def test_dr_32_a_pilot_never_writes_demo_json(pilot: Any) -> None:
    pilot.ended("done")
    assert not pilot.demo_path.exists(), "a pilot wrote demo.json"
    assert pilot.block["demo_json"] is None and pilot.block["pilot"] is True
    assert not list(pilot.home.rglob("demo.json")), "a pilot left a demo.json somewhere in the lab's home"
    assert pilot.plan_block["pilot"] is True and pilot.job["kind"] == support().KIND


# ---------------------------------------------------------------- DR.33

def test_dr_33_the_eleven_keys_and_their_values(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    doc, block = recording.demo, recording.plan_block
    assert list(doc) == list(dr.DEMO_KEYS) or set(doc) == set(dr.DEMO_KEYS), sorted(set(doc) ^ set(dr.DEMO_KEYS))
    assert doc["schema"] == "poisson.demo/1"
    assert doc["system"] == dr.SYSTEM
    assert doc["source"] == {"repo": dr.SOURCE_REPO, "commit": recording.commit}
    assert doc["scenarios"] == list(dr.SCENARIOS) and doc["replicates"] == dr.REPLICATES
    assert doc["change"] == {"label": dr.LABEL, "file": dr.PATCH_FILE, "patch_sha256": block["patch_sha256"]}
    assert doc["smoke"] == dr.SMOKE
    assert set(doc["sides"]) == {"base", "change"}
    assert set(doc["sides"]["base"]) == {"tree", "count", "tapes"} and set(doc["sides"]["change"]) == {"tree", "count", "tapes"}
    assert doc["sides"]["base"]["tree"] == {"commit": recording.commit}
    assert doc["sides"]["change"]["tree"] == {"commit": recording.commit, "patch_sha256": block["patch_sha256"]}
    assert set(doc["recorded"]) == {"at", "by", "prove_version", "models"}
    assert UTC_SECOND.fullmatch(doc["recorded"]["at"]), doc["recorded"]["at"]
    assert doc["recorded"]["by"] == f"poisson-labs {importlib.import_module('poisson_labs').__version__}"
    assert set(doc["recorded"]["models"]) == {"agent", "user"}
    assert set(doc["cost_when_recorded_usd"]) == {"base", "change"}


def test_dr_33_every_value_reads_back_from_the_documents_the_job_left(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    doc = recording.demo
    listed = recording.tapes_json["tapes"]
    for side in dr.SIDES:
        manifest = recording.manifest(side)
        assert doc["system"] == manifest["fork_repo"] and doc["source"]["commit"] == manifest["fork_commit"]
        on_disk = sorted((p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for p in recording.tapes(side))
        held = doc["sides"][side]
        assert all(set(t) == {"file", "sha256"} for t in held["tapes"]), held["tapes"][:1]
        assert sorted((t["file"], t["sha256"]) for t in held["tapes"]) == on_disk, f"{side}: a tape named does not match its bytes hashed again"
        assert held["count"] == len(on_disk) == len(dr.SCENARIOS) * dr.REPLICATES
        assert sorted((e["file"], e["sha256"]) for e in listed if e["side"] == side) == on_disk
        by_scenario: dict[str, int] = {}
        for entry in (e for e in listed if e["side"] == side):
            by_scenario[entry["scenario"]] = by_scenario.get(entry["scenario"], 0) + 1
        assert by_scenario == {scenario: doc["replicates"] for scenario in doc["scenarios"]}, f"{side}: {by_scenario}"
    patch = recording.folder / "change" / f"{Path(doc['change']['file']).stem}.patch"
    assert hashlib.sha256(patch.read_bytes()).hexdigest() == doc["change"]["patch_sha256"]
    salt = recording.manifest("base")["run_salt"]
    smoke = [h for h in recording.heads("base") if h["scenario"] == doc["smoke"]["scenario"]
             and h["seed"] == seed_of(salt, h["config_hash"], doc["smoke"]["replicate"])]
    assert len(smoke) == 1, "no base tape is named for the smoke conversation"


def test_dr_33_the_keyless_demos_own_checks_hold_of_the_jobs_files(recording: Any, tmp_path: Path) -> None:
    import kd_wheel

    recording.ended("done")
    root = as_a_demo(recording, tmp_path)
    kd_wheel.check_kd_3(root)
    kd_wheel.check_kd_4(root)
    kd_wheel.check_kd_5(root)
    kd_wheel.check_kd_6(root)
    kd_wheel.check_kd_7(root)


def test_dr_33_a_demo_json_that_disagrees_with_a_side_manifest_is_not_left_behind(world: Any) -> None:
    """The job reads `demo.json` back against the side manifests before it ends: with a side
    manifest's model changed under it once both sides are sealed, no `demo.json` stays."""
    def another_model(tapes: Any) -> None:
        if tapes.name != "change":
            return
        file = tapes.parent / "base" / "manifest.json"
        held = json.loads(file.read_text(encoding="utf-8"))
        held["model"] = "another-model"
        file.write_text(json.dumps(held), encoding="utf-8")

    rec = run(world, after_seal=another_model)
    assert rec.error is None, rec.error
    assert rec.job is not None and rec.job["status"] in ("done", "failed"), rec.job
    assert not rec.demo_path.exists(), "demo.json says a model its base side's manifest does not, and was left in the job's folder"
    assert rec.block["demo_json"] is None


# ---------------------------------------------------------------- DR.34

def test_dr_34_no_result_outside_the_design(recording: Any) -> None:
    from poisson_contract_tests.wire import Num, loads_exact

    dr = support()
    recording.ended("done")
    doc = recording.demo
    outside = outside_design(doc)
    text = json.dumps(outside).lower()
    for word in VERDICT_WORDS:
        assert not re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text), f"demo.json holds the verdict word {word!r} outside its design"
    outcomes = {h["outcome"] for side in dr.SIDES for h in recording.heads(side)}
    assert not [v for v in leaves(outside) if v in outcomes], "demo.json holds an outcome word outside its design"
    allowed = {("replicates",), ("sides", "base", "count"), ("sides", "change", "count"), ("smoke", "replicate")}

    def walk(value: Any, path: tuple = ()) -> list[tuple]:
        if isinstance(value, dict):
            return [x for k, v in value.items() for x in walk(v, path + (k,))]
        if isinstance(value, list):
            return [x for v in value for x in walk(v, path)]
        return [path] if isinstance(value, (int, float)) and not isinstance(value, bool) else []

    assert set(walk(outside)) <= allowed, f"numbers outside the design that are no count: {sorted(set(walk(outside)) - allowed)}"
    figures: set[str] = set()

    def collect(value: Any) -> None:
        if isinstance(value, dict):
            for held in value.values():
                collect(held)
        elif isinstance(value, list):
            for held in value:
                collect(held)
        elif isinstance(value, Num) and "." in str(value) and len(str(value)) >= 5:
            figures.add(str(value))

    for name in ("diff_all.json", "diff_first.json"):
        collect(loads_exact(recording.kept(name).decode("utf-8")))
    assert figures, "Prove's diff printed no figure to look for"
    raw = recording.demo_path.read_text(encoding="utf-8")
    cut = json.dumps(outside)
    for figure in figures:
        assert not re.search(rf"(?<![0-9.]){re.escape(figure)}(?![0-9])", cut), f"demo.json holds a figure of Prove's diff, {figure}"
    assert recording.plan_block["salt"] not in raw, "demo.json holds the salt"
    for shape in importlib.import_module("kd_wheel").MACHINE_PATHS:
        assert not shape.search(raw.encode("utf-8")), "demo.json holds a path from a machine"
    assert str(recording.home) not in raw and socket.gethostname() not in raw, "demo.json holds a path or this machine's name"


def test_dr_34_every_number_in_the_design_is_a_count(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    design = recording.demo["design"]
    found = numbers(design)
    assert found == [dr.REPLICATES], f"the design's numbers are {found}: every figure is a decimal string, and the one count is replicates"
    for key, value in design["sized_to_catch"].items():
        assert isinstance(value, (str, bool)) or value is None, f"sized_to_catch.{key} is {value!r}"
    assert isinstance(design["max_mde"], str)
    assert Decimal(design["sized_to_catch"]["mde"]) > 0


# ---------------------------------------------------------------- DR.35

def test_dr_35_the_design_is_the_plans_byte_for_byte(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    design = recording.demo["design"]
    planned = recording.plan_block["design"]
    assert design == planned and list(design) == list(planned), "demo.json's design is not the plan's"
    assert dr.canonical(design) == dr.canonical(planned)
    assert dr.sha(design) == recording.plan_block["design_sha256"] == recording.block["design_sha256"]
    assert recording.plan_file["plan"][dr.KIND]["design"] == design, "the design is not the one the plan kept before the job started"
    raw = recording.demo_path.read_text(encoding="utf-8")
    for figure in (v for v in recording.plan_block["design"]["sized_to_catch"].values() if isinstance(v, str)):
        assert f'"{figure}"' in raw, f"the design's figure {figure} is not written as the plan holds it"


# ---------------------------------------------------------------- DR.36

def test_dr_36_the_costs_are_the_sums_of_each_sides_tapes(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    held = recording.demo["cost_when_recorded_usd"]
    for side in dr.SIDES:
        total = sum((dr.tape_cost(p) for p in recording.tapes(side)), Decimal(0))
        assert total > 0
        assert dr.fmt.is_money(held[side]), f"{side}: {held[side]!r} is no money string"
        assert Decimal(held[side]) == total, f"{side}: demo.json says {held[side]}, and the tapes' cost_usd add to {total}"


def test_dr_36_the_costs_follow_the_tapes_and_not_the_gateways_tally(world: Any) -> None:
    """One base tape's exchange is given another `cost_usd` once the side is sealed, with the
    tape's digest and size put right in `tapes.json` and the side manifest: the tapes then add to
    another amount than the gateway tallied, and `demo.json` must say the tapes'."""
    dr = support()
    changed: dict[str, Decimal] = {}

    def another_cost(tapes: Any) -> None:
        if tapes.name != "base" or changed:
            return
        tape = dr.fmt.tapes_in(tapes)[0]
        head, exchanges = dr.fmt.read_tape(tape)
        priced = next(e for e in exchanges if e["cost_usd"] is not None)
        changed["by"] = Decimal("0.5") - Decimal(priced["cost_usd"])
        priced["cost_usd"] = "0.5"
        dr.fmt.write_tape(tape, head, exchanges)
        digest, size = hashlib.sha256(tape.read_bytes()).hexdigest(), tape.stat().st_size
        for file, key in ((tapes / "manifest.json", "tapes"), (tapes.parent.parent / "tapes.json", "tapes")):
            held = json.loads(file.read_text(encoding="utf-8"))
            for entry in held[key]:
                if entry["file"] == tape.name and entry.get("side", "base") == "base":
                    entry.update(sha256=digest, bytes=size)
            file.write_text(json.dumps(held), encoding="utf-8")

    rec = run(world, after_seal=another_cost)
    rec.ended("done")
    held = rec.demo["cost_when_recorded_usd"]
    tally = rec.spent("base")
    total = sum((dr.tape_cost(p) for p in rec.tapes("base")), Decimal(0))
    assert total == tally + changed["by"] and total != tally
    assert Decimal(held["base"]) == total, f"demo.json says {held['base']}: the gateway's tally is {tally}, the tapes add to {total}"
    assert Decimal(held["change"]) == sum((dr.tape_cost(p) for p in rec.tapes("change")), Decimal(0))


# ---------------------------------------------------------------- DR.37

def test_dr_37_the_models_are_each_side_manifests_and_the_prove_version_is_the_one_printed(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    held = recording.demo["recorded"]
    for side in dr.SIDES:
        manifest = recording.manifest(side)
        assert held["models"] == {"agent": manifest["model"], "user": manifest["user_model"]}, side
        assert manifest["model_map"] == {}
    assert held["models"] == {"agent": "gpt-4.1-mini", "user": "gpt-4.1-mini"}
    assert held["prove_version"] == PROVE_VERSION, f"prove_version is {held['prove_version']!r}; the job's Prove printed {PROVE_VERSION}"
    assert [c for c in recording.commands if "--version" in c], "the job never asked Prove its version"


# ---------------------------------------------------------------- DR.38

def test_dr_38_change_holds_the_plans_patch_and_its_label_and_nothing_else(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    folder = recording.folder / "change"
    stem = Path(dr.PATCH_FILE).stem
    assert sorted(p.name for p in folder.iterdir()) == ["LABEL", f"{stem}.patch"], sorted(p.name for p in folder.iterdir())
    assert (folder / f"{stem}.patch").read_bytes() == dr.PATCH.encode("utf-8"), "change/'s patch is not the plan's, byte for byte"
    assert hashlib.sha256((folder / f"{stem}.patch").read_bytes()).hexdigest() == recording.plan_block["patch_sha256"]
    assert (folder / "LABEL").read_text(encoding="utf-8").rstrip("\n") == dr.LABEL


def test_dr_38_packages_json_names_the_interpreters_distributions(recording: Any) -> None:
    recording.ended("done")
    held = json.loads(recording.kept("packages.json"))
    assert set(held) == {"schema", "python", "packages"} and held["schema"] == "poisson.lab.demo_packages/1", sorted(held)
    assert platform.python_version() in str(held["python"]), held["python"]

    def by_name(packages: dict) -> dict:
        return {re.sub(r"[-_.]+", "-", name).lower(): version for name, version in packages.items()}

    assert by_name(held["packages"]) == by_name(recording.packages), \
        sorted(set(by_name(held["packages"]).items()) ^ set(by_name(recording.packages).items()))[:6]
    # The test world's conversations run with the stand-in capture package installed, as every test world's do.
    assert "standin-openai-capture" in by_name(held["packages"]), "the interpreter the conversations ran in had no capture package"
    assert "packages" not in recording.demo and "python" not in recording.demo
