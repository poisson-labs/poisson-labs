"""A fix plan and the measured price of a conversation (PP.28, PP.31).

A fix plan has two sides, and each is priced from finished conversations of its own scenarios.
These tests hold the half that needs no measured conversation: a plan with none on record is
made, carries both sides' dry runs and one measure block for each side, and is not ready until
a smoke has measured them; and a plan with no cap is made and is not ready for that reason.

Each test makes its own world: the contract fixture served through the server's loader, with
this folder's stand-ins for Prove and Trace (`f15_support.World`).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

import f15_support
from f15_support import FAILING, SCENARIOS, SELECTING, value_of

pytestmark = pytest.mark.server

NOT_MEASURED = re.compile(r"Not priced: (?P<u>\d+) of its (?P<k>\d+) scenarios have no measured conversation on these models\. "
                          r"A smoke of (?P<n>\d+) conversations measures them first\.")
NO_CAP = "No cap is set: setup asks you for one."


def no_conversation_on_record(world: Any) -> None:
    """Take away every finished conversation's line, so no scenario of this system is measured."""
    for file in (world.home / "jobs").glob("*/conversations.jsonl"):
        file.unlink()


def no_cap_in_the_file(built: Path) -> None:
    """Take the `[cap]` table out of the fixture's setup file, committed and accepted as the
    fixture's own text was, with every run of the fixture on the new commit as it was on the
    one before. A fix's cap is the one sent, else the file's, so a fix plan has no cap only
    when neither names one."""
    setup = built / "repo" / "poisson.toml"
    before = f15_support.head(built / "repo")
    text = setup.read_text(encoding="utf-8")
    found = re.search(r"(?ms)^\[cap\]\n.*?(?=^\[|\Z)", text)
    assert found, "the fixture's setup has no [cap] table"
    setup.write_text(text[:found.start()] + text[found.end():], encoding="utf-8")
    f15_support.git(built / "repo", "add", "--", "poisson.toml")
    f15_support.git(built / "repo", "-c", "user.name=Fixture Author", "-c", "user.email=fixture@example.invalid", "commit", "-q", "-m",
                    "take the cap out of the setup")
    f15_support._accept(built, setup)
    after = f15_support.head(built / "repo")

    def moved(m: dict) -> None:
        for held in [run.get("commit") for run in m["prove"]["runs"]] + [m["prove"]["baseline"].get("commit")]:
            if isinstance(held, dict) and held.get("sha") == before:
                held["sha"] = after

    f15_support.edit_manifest(built, moved)


def nothing_started(world: Any, plan: dict, jobs: list[str]) -> None:
    assert world.sweeps(dry_run=False) == [], "a sweep ran"
    assert [j["name"] for j in world.api.items("/jobs")] == jobs, "a job was made"
    assert world.api.get(f"/plans/{plan['name']}").must_be(200).json["job"] is None
    assert not (world.home / "jobs" / plan["name"]).exists()


# ---------------------------------------------------------------- PP.28

def test_pp_28_a_fix_plan_with_no_measured_conversation_is_not_ready(world: Any) -> None:
    no_conversation_on_record(world)
    jobs = [j["name"] for j in world.api.items("/jobs")]
    plan = world.planned()
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_measured", plan["not_ready"]
    assert plan["estimate_usd"] is None and plan["estimate_source"] is None, (plan["estimate_usd"], plan["estimate_source"])
    assert plan["cap_usd"] == "5.00", "the cap is not carried beside the missing estimate"
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    nothing_started(world, plan, jobs)


def test_pp_28_each_side_of_a_fix_plan_has_its_own_measure_block(world: Any) -> None:
    """One block for each side, in the order of the sides, each over that side's own scenarios:
    the old side runs the scenarios that did not resolve, the new side runs every scenario."""
    no_conversation_on_record(world)
    plan = world.planned()
    assert list(plan["measure"]) == ["old", "new"], plan["measure"]
    for which, scenarios in (("old", list(FAILING)), ("new", list(SCENARIOS))):
        block = plan["measure"][which]
        assert block["usd_per_rollout"] is None and block["costliest"] is None, block
        assert block["conversations"] == 0 and block["oldest_at"] is None, block
        assert [one["scenario"] for one in block["scenarios"]] == scenarios, block["scenarios"]
        assert all(one["conversations"] == 0 and one["costliest_usd"] is None for one in block["scenarios"]), block["scenarios"]
        assert block["unmeasured"] == scenarios, block["unmeasured"]


def test_pp_28_the_plan_names_every_unmeasured_scenario_and_the_first_sides_smoke(world: Any) -> None:
    no_conversation_on_record(world)
    not_ready = world.planned()["not_ready"]
    assert not_ready["names"] == list(SCENARIOS), "names is not every unmeasured scenario of every side, in the setup's order"
    assert not_ready["next"] == {"kind": "smoke", "scenarios": list(FAILING)}, "next is not the smoke of the first unmeasured side"
    said = NOT_MEASURED.fullmatch(not_ready["sentence"])
    assert said, not_ready["sentence"]
    assert int(said["u"]) == int(said["n"]) == len(SCENARIOS) and int(said["k"]) >= int(said["u"])
    for name in SCENARIOS:
        assert name not in not_ready["sentence"], f"the sentence names the scenario {name}"


def test_pp_28_an_unmeasured_fix_plan_still_carries_both_dry_runs(world: Any) -> None:
    no_conversation_on_record(world)
    plan = world.planned()
    asked = world.sweeps(dry_run=True)
    assert [s["side"] for s in asked] == ["old", "new"], "each side's dry run is not asked exactly once"
    for one in asked:
        assert value_of(one["argv"], "--max-cost") == [] and "--max-cost" not in one["argv"], one["argv"]
    assert set(plan["sides"]) == {"old", "new"} and all(plan["sides"][which]["schema"] == "poisson-prove.sweep/1" for which in plan["sides"])
    assert isinstance(plan["episodes"], int) and plan["episodes"] > 0, plan["episodes"]


# ---------------------------------------------------------------- PP.31

@pytest.mark.parametrize("sent", ["left out", "null"])
def test_pp_31_a_fix_plan_with_no_cap_is_made_and_is_not_ready(worlds: Any, sent: str) -> None:
    """A cap left out, or sent as null, is no bad request: with none in the setup file either,
    the plan is made with no cap and is not ready for that reason, whatever else holds it back.
    It starts nothing."""
    world = worlds(mutate=no_cap_in_the_file)
    jobs = [j["name"] for j in world.api.items("/jobs")]
    body = {"kind": "fix", "failing_from": SELECTING, "max_mde": "0.10"}
    if sent == "null":
        body["cap_usd"] = None
    plan = world.api.post(f"/systems/{world.s}/plans", body).must_be(201).json
    assert plan["cap_usd"] is None and plan["ready"] is False, (plan["cap_usd"], plan["ready"])
    assert plan["not_ready"]["reason"] == "no_cap", plan["not_ready"]
    assert plan["not_ready"]["sentence"] == NO_CAP
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']}"
    assert "$0" not in plan["not_ready"]["sentence"]
    assert isinstance(plan["episodes"], int) and set(plan["sides"]) == {"old", "new"}, "the plan's figures are not carried"
    assert list(plan["measure"]) == ["old", "new"], "the measure blocks are not carried"
    for one in world.sweeps(dry_run=True):
        assert "--max-cost" not in one["argv"], one["argv"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    nothing_started(world, plan, jobs)


def test_pp_31_no_cap_is_said_before_not_measured(worlds: Any) -> None:
    world = worlds(mutate=no_cap_in_the_file)
    no_conversation_on_record(world)
    plan = world.api.post(f"/systems/{world.s}/plans", {"kind": "fix", "failing_from": SELECTING, "max_mde": "0.10"}).must_be(201).json
    assert plan["not_ready"]["reason"] == "no_cap", plan["not_ready"]
    assert plan["estimate_usd"] is None and plan["measure"]["old"]["unmeasured"] == list(FAILING)


@pytest.mark.parametrize("value", ["", "abc", "1,000", "-1", "1.", "$5", 5, 5.0, True, [], {}])
def test_pp_31_a_fix_cap_that_is_not_a_money_string_is_a_bad_request(world: Any, value: Any) -> None:
    world.api.post(f"/systems/{world.s}/plans", {"kind": "fix", "failing_from": SELECTING, "max_mde": "0.10",
                                                 "cap_usd": value}).must_be_error(400, "bad_request")
    assert world.sweeps() == [], "a dry run was made for a cap that is no money string"


# ---------------------------------------------------------------- the file's cap, lowered

def lower_the_files_cap(folder: Path, usd: str) -> None:
    """Set the served setup file's `[cap] usd`, committed and accepted as the file before it was:
    its digest is the registration's, so a plan made on it is not held back as unaccepted."""
    import hashlib
    import json

    setup = folder / "poisson.toml"
    text = setup.read_text(encoding="utf-8")
    found = re.search(r"(?m)^(\[cap\]\n(?:[^\[\n].*\n)*?)usd = [^\n]*$", text)
    assert found, "the served setup has no [cap] usd"
    setup.write_text(text[:found.start()] + found.group(1) + f"usd = {usd}" + text[found.end():], encoding="utf-8")
    f15_support.git(folder, "add", "--", "poisson.toml")
    f15_support.git(folder, "-c", "user.name=Fixture Author", "-c", "user.email=fixture@example.invalid", "commit", "-q", "-m",
                    "lower the cap")
    registration = folder / ".poisson" / "lab" / "registration.json"
    held = json.loads(registration.read_text(encoding="utf-8"))
    held["setup_sha256"] = hashlib.sha256(setup.read_bytes()).hexdigest()
    registration.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")


def test_a_fix_plan_revised_after_the_files_cap_is_lowered_takes_the_lowered_cap(world: Any) -> None:
    """A fix plan whose cap came from the setup file, revised after the file's `[cap] usd` was
    lowered, carries the lowered cap: a revise never keeps a cap the file no longer says. A cap
    the request sent is kept."""
    plan = world.planned(cap_usd=None)
    from_file = plan["cap_usd"]
    assert from_file is not None, "the fixture's setup names no cap"
    lowered = f"{float(from_file) / 2:.2f}"
    sent = world.planned(cap_usd="7.00")
    lower_the_files_cap(world.folder, lowered)
    revised = world.api.post(f"/plans/{plan['name']}/revise", {}).must_be(201).json
    assert revised["cap_usd"] is not None and float(revised["cap_usd"]) == float(lowered), (from_file, revised["cap_usd"])
    kept = world.api.post(f"/plans/{sent['name']}/revise", {}).must_be(201).json
    assert kept["cap_usd"] == "7.00", kept["cap_usd"]
