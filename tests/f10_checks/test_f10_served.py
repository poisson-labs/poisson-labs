"""PR.25, PR.26, PR.29, PR.36, PR.55 and PR.57, and the halves of PR.27 and PR.73 the server
holds, lanes S and G: the check against the lab's own local server, through its loader, with the
action loop's shared stand-in Prove.

Four of these stand on what F10 asks of other modules (README, "Tests that stand on other parts
of the lab"): PR.25 and PR.26 on F0 keeping a runner's store outside the checkout, PR.29 on F0
pairing a compare job with the baseline's run.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f10_support as s
import f10_text as t
from f0_support import q

pytestmark = pytest.mark.server


def verdict_of(done: s.Done) -> dict[str, Any]:
    status = done.last(s.CONTEXT)
    assert status["description"].startswith("worse: "), f"the check did not reach its verdict: {status['description']!r}\n{done.out[-1500:]}"
    return status


def based(world: Any) -> s.Done:
    done = world.baseline()
    assert done.last(s.BASELINE_CONTEXT)["state"] == "success", f"the baseline did not finish:\n{done.out[-1500:]}"
    return done


# ---------------------------------------------------------------- PR.25

@pytest.mark.git
def test_pr_25_after_the_checkout_is_cleaned_a_second_run_still_finds_the_baseline(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    world = worlds(register=False)
    monkeypatch.delenv("POISSON_PROVE_STORE", raising=False)      # the store is wherever the server keeps it
    based(world)
    world.branch()
    s.git(world.folder, "clean", "-q", "-ffdx")
    done = world.check()
    verdict_of(done)
    assert [j["status"] for j in world.made("baseline")] == ["done"] and [j["status"] for j in world.made("compare")] == ["done"]


@pytest.mark.git
def test_pr_25_the_store_of_a_system_the_action_registered_is_under_the_home_folder(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    world = worlds(register=False)
    monkeypatch.delenv("POISSON_PROVE_STORE", raising=False)
    based(world)
    store = world.lab.home / "stores" / world.system
    assert store.is_dir() and [p for p in store.iterdir() if (p / "manifest.json").is_file()], f"no run under {store}"
    assert [one["store"] for one in world.sweeps()] == [str(store)] or [os.path.realpath(one["store"]) for one in world.sweeps()] == [os.path.realpath(store)]
    inside = [p for p in world.folder.rglob("manifest.json") if ".git" not in p.parts]
    assert inside == [] and not (world.folder / "prove-runs").exists(), "Prove's store is inside the checkout"
    assert s.porcelain(world.folder) == ""


@pytest.mark.git
def test_pr_25_the_months_count_outlasts_a_cleaned_checkout(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A month cap that the baseline's spend and one check's fill: the second check finds the count.
    (The agent names no output limit and the month leaves cents: its model is one with no known
    maximum output, so no call holds the cost of the model's whole maximum output.)"""
    import importlib

    prices = importlib.import_module("poisson_labs.tape._prices")
    rows = [{key: value for key, value in row.items() if not key.startswith("max_output")} for row in prices.table()]
    monkeypatch.setattr(prices, "table", lambda: [dict(row) for row in rows])
    world = worlds(register=False, workflow=s.workflow_text(cap="2.00", month="0.40"))
    monkeypatch.delenv("POISSON_PROVE_STORE", raising=False)
    world.prove(each="0.01", cost_each="0.01")
    based(world)                                    # 24 conversations, $0.24
    world.branch()
    verdict_of(world.check())                       # 9 more, $0.09: $0.33 of $0.40
    s.git(world.folder, "clean", "-q", "-ffdx")
    world.runner.attempt = 2
    world.github.run["run_attempt"] = 2
    done = world.check()
    status = done.last(s.CONTEXT)
    assert status["description"] == t.note("over_month_cap"), status["description"]
    for text in (done.out, done.summary):
        assert any(all(f in line for f in ("$0.09", "$0.07", "$0.40")) for line in text.splitlines()), text[-1500:]


# ---------------------------------------------------------------- PR.26

@pytest.mark.git
def test_pr_26_on_a_cleaned_checkout_the_registration_and_the_run_layer_are_there_before_the_question(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    import poisson_graph.downstream as dwn1

    world = worlds(register=False)
    monkeypatch.delenv("POISSON_PROVE_STORE", raising=False)
    based(world)
    world.branch()
    record, layer = world.folder / ".poisson" / "lab" / "registration.json", world.folder / ".poisson" / "upstream" / "layer.json"
    seen: list[tuple[bool, bool]] = []
    asked = dwn1.downstream

    def spy(**call: Any) -> Any:
        if type(call.get("ask")).__name__ == "AskPullRequest":
            seen.append((record.is_file(), layer.is_file()))
        return asked(**call)

    monkeypatch.setattr(dwn1, "downstream", spy)
    s.git(world.folder, "clean", "-q", "-ffdx")
    verdict_of(world.check())
    assert seen and seen[0] == (True, True), f"when the pull request's question was asked, (registration, run layer) were there: {seen}"


@pytest.mark.git
def test_pr_26_a_runners_accepted_at_is_the_commit_time_of_the_setup_files_last_change(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    world = worlds(register=False)
    monkeypatch.delenv("POISSON_PROVE_STORE", raising=False)
    committed = s.git(world.folder, "log", "-1", "--format=%cI", "--", "poisson.toml")
    wanted = datetime.fromisoformat(committed).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert s.git(world.folder, "log", "-1", "--format=%cI") != committed, "the setup file's last change is no longer an older commit"
    based(world)
    assert world.api.get(f"/systems/{q(world.system)}/setup").must_be(200).json["accepted_at"] == wanted
    world.branch()
    s.git(world.folder, "clean", "-q", "-ffdx")
    verdict_of(world.check())
    assert world.api.get(f"/systems/{q(world.system)}/setup").must_be(200).json["accepted_at"] == wanted


# ---------------------------------------------------------------- PR.27, the server's half

@pytest.mark.git
def test_pr_27_the_runs_commit_is_the_head_sha_and_not_dirty(world: Any) -> None:
    based(world)
    head = world.branch()
    verdict_of(world.check())
    job = world.made("compare")[-1]
    served = world.comparison(job["name"])
    commit = served["runs"]["after"]["commit"]
    assert commit["sha"] == head and commit["dirty"] is False
    assert served["runs"]["before"]["commit"]["sha"] == world.runner.main


# ---------------------------------------------------------------- PR.29

def test_pr_29_the_arm_is_paired_with_the_baseline_run_at_the_baselines_size(world: Any) -> None:
    world.prove(replicates=5)
    based(world)
    world.prove(replicates=3)                     # what Prove would plan with no size asked for
    world.branch()
    verdict_of(world.check())
    ran = world.sweeps()
    assert len(ran) == 2
    base, arm = ran
    assert arm["pair_with"] is not None and arm["paired"] == base["run_id"], f"the arm's sweep was not paired with the baseline's run: {arm['argv']}"
    assert (base["replicates"], arm["replicates"]) == (5, 5), "the arm's replicates for each scenario are not the baseline's"
    assert sorted(arm["scenarios"]) == sorted(world.scenarios[:3])


def test_pr_29_every_conversation_of_the_arm_has_its_baseline_twin_by_scenario_and_seed(world: Any) -> None:
    world.prove(replicates=5)
    based(world)
    world.prove(replicates=3)
    world.branch()
    verdict_of(world.check())
    pairs = world.pairs(world.made("compare")[-1]["name"])
    arm = [pair for pair in pairs if pair["after"] is not None]
    assert len(arm) == 15 and {pair["scenario"] for pair in arm} == set(world.scenarios[:3])
    assert [pair for pair in arm if pair["before"] is None] == [], "a conversation of the arm has no twin in the baseline"
    assert not [pair for pair in pairs if pair["scenario"] in world.scenarios[:3] and pair["after"] is None], "a baseline conversation of a scenario that was run has no twin"


def test_pr_29_the_summary_counts_the_conversations_that_were_the_same(world: Any) -> None:
    world.prove(replicates=5)
    based(world)
    world.branch()
    done = world.check()
    verdict_of(done)
    assert t.SAME_CONVERSATIONS.format(n=15) in done.summary


# ---------------------------------------------------------------- PR.36

def test_pr_36_a_design_proves_dry_run_refuses_is_not_run(world: Any) -> None:
    import f10_prove

    based(world)
    world.branch()
    world.prove(gate={"needs": 9})
    before = len(world.sweeps())
    done = world.check()
    status = done.last(s.CONTEXT)
    assert status["state"] == "error"
    assert status["description"] == (t.DID_NOT_FINISH + f10_prove.gate_sentence(9))[:t.LIMIT], status["description"]
    assert len(world.sweeps()) == before, "a sweep ran on a design Prove refused"
    assert world.made("compare") == []
    assert done.code == 1 and t.verdict_words_in(status["description"]) == []


# ---------------------------------------------------------------- PR.55

def test_pr_55_stopped_at_the_cap_there_is_no_verdict(world: Any) -> None:
    based(world)
    world.branch()
    world.prove(each="0.01", cost_each="0.50")           # estimated at $0.09; the fourth conversation reaches the $2.00 cap
    done = world.check()
    job = world.made("compare")[-1]
    assert (job["status"], job["stop_reason"]) == ("stopped", "cap")
    progress = job["progress"]
    assert progress["episodes_done"] == 4 and progress["episodes_total"] == 9
    status = done.last(s.CONTEXT)
    assert status["description"] == t.note("stopped_cap", done=4, conversations=9, spent=progress["spent_usd"], cap="2.00")
    assert status["state"] == "pending" and done.code == 0
    for one in done.statuses:
        assert t.verdict_words_in(one["description"]) == [], f"a verdict word after a cap stop: {one['description']}"
    assert "worse" not in done.summary.lower() and "There is no verdict." in done.summary


def test_pr_55_the_job_ran_under_the_plans_cap(world: Any) -> None:
    based(world)
    world.branch()
    world.prove(each="0.01", cost_each="0.50")
    world.check()
    arm = world.sweeps()[-1]
    assert arm["cap"] is None, "the sweep was given a cap of its own: the cap is the gateway's to hold"
    job = world.made("compare")[-1]
    progress = job["progress"]
    assert (job["status"], job["stop_reason"]) == ("stopped", "cap")
    assert Decimal(progress["cap_usd"]) == Decimal("2.00") and Decimal(progress["spent_usd"]) == Decimal("2.00"), progress


# ---------------------------------------------------------------- PR.57

def test_pr_57_the_job_its_runs_and_its_comparison_say_the_action_started_them(world: Any) -> None:
    based(world)
    world.branch()
    verdict_of(world.check())
    job = world.made("compare")[-1]
    served = world.comparison(job["name"])
    for what, started in (("the job", job["started"]), ("the comparison", served["started"]), ("the arm's run", served["runs"]["after"]["started"])):
        assert started["by"] == {"id": "action", "name": None}, f"{what}: {started['by']}"
        assert (started["client"], started["trigger"], started["plan"]) == ("action", "ci", job["name"]), what
        assert sorted(started) == ["at", "by", "client", "plan", "pr", "trigger"]
        assert sorted(started["pr"]) == ["base_branch", "base_commit", "branch", "commit", "number", "url"], what
    assert job["by"] == {"id": "action", "name": None}


def test_pr_57_a_baseline_the_workflow_made_says_so_too(world: Any) -> None:
    based(world)
    job = world.made("baseline")[-1]
    assert job["started"]["by"] == {"id": "action", "name": None}
    assert (job["started"]["client"], job["started"]["trigger"]) == ("action", "ci")


def test_pr_57_the_server_starts_for_the_action_only_a_plan_the_action_made(world: Any) -> None:
    """O24 from `action` on a person's plan is refused, whatever its estimate."""
    based(world)
    made = world.api.post(f"/systems/{q(world.system)}/plans", {"kind": "compare", "scenarios": world.scenarios[:1]}).must_be(201).json
    assert made["made_by"] == "cli" and made["ready"] is True
    refused = world.api.with_(client="action").post(f"/plans/{q(made['name'])}/start", {})
    assert refused.status == 403 and refused.json["error"] == "not_allowed"
    assert world.api.get(f"/jobs/{q(made['name'])}").status == 404


# ---------------------------------------------------------------- PR.73, the server's half

def test_pr_73_with_no_server_running_the_command_serves_the_home_itself_on_loopback_and_writes_no_address_file(tmp_path: Path) -> None:
    github = s.GitHub()
    try:
        runner = s.Runner(tmp_path / "solo", github=github)
        runner.branch(s.BRANCH, {"agent/tools.py": "# changed\n"})
        runner.pull_request(s.BRANCH)
        done = runner.run(timeout=120)
        assert t.note("starting") in [one["description"] for one in done.statuses], f"the system was not registered on a server of its own:\n{done.out[-1500:]}"
        assert done.code in (0, 1) and done.last()["state"] in ("pending", "error", "success")
        assert not (runner.home / "service.address").exists(), "the command wrote an address file for a server that ends with it"
        assert set(runner.hosts()) <= {"127.0.0.1", "::1", "localhost"}
        assert github.other() == []
    finally:
        github.close()
