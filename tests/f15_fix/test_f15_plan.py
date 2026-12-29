"""The plan: FP.1 to FP.17.

Each test makes its own world: the contract fixture served through the server's loader, with
the stand-ins for Prove and Trace (`f15_support.World`).
"""

from __future__ import annotations

import json
import re
import tomllib
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f15_support as f15
from f15_support import (BASELINE, BASELINE_RUN, FAILING, REASONS, SCENARIOS, SELECTING, SELECTING_PROVE_RUN, SELECTING_RUN,
                         git, loads_exact, moved, same_document, snapshot, value_of)

pytestmark = pytest.mark.server


def side(world: Any, which: str, dry_run: bool = True) -> list[dict]:
    return [s for s in world.sweeps(dry_run=dry_run) if s["side"] == which]


def held_back(plan: dict, reason: str) -> dict:
    """The plan is not ready for this reason, with the reason's fixed sentence."""
    assert plan["ready"] is False, "the plan is ready"
    assert plan["not_ready"]["reason"] == reason, plan["not_ready"]
    if reason in REASONS:
        assert plan["not_ready"]["sentence"] == REASONS[reason]
    assert plan["job"] is None
    return plan["not_ready"]


# ---------------------------------------------------------------- FP.1

def test_fp_1_a_fix_plan_is_made_and_nothing_starts(world: Any) -> None:
    before = {"home": snapshot(world.home), "folder": snapshot(world.folder), "store": snapshot(world.store)}
    jobs = [j["name"] for j in world.api.items("/jobs")]
    reply = world.plan()
    plan = reply.must_be(201).json
    assert reply.first_key == "schema" and plan["schema"] == "poisson.api.plan/1"
    assert plan["kind"] == "fix" and plan["ready"] is True and plan["job"] is None
    assert plan["name"] == "cs-agents-fix-1", "a fix plan is named <system>-fix-<n>"
    assert [j["name"] for j in world.api.items("/jobs")] == jobs, "a plan made a job"
    asked = world.sweeps()
    assert asked and all(s["dry_run"] for s in asked), "Prove was asked for a sweep that is not a dry run"
    assert all("--dry-run" in c["argv"] for c in world.proves("sweep"))
    assert world.fix_checks() == [], "Trace was run for a plan"
    assert world.commands("poisson-trace") == []
    assert moved(before["folder"], snapshot(world.folder)) == [], "the plan wrote in the developer's folder"
    assert moved(before["store"], snapshot(world.store)) == [], "the plan wrote in Prove's store"
    written = moved(before["home"], snapshot(world.home))
    assert written and all(path == "plans" or path.startswith("plans/") for path in written), written


def test_fp_1_the_plan_is_served_again_as_it_was_made(world: Any) -> None:
    plan = world.planned()
    again = world.api.get(f"/plans/{plan['name']}").must_be(200).json
    assert again == plan
    assert world.sweeps(dry_run=False) == []


# ---------------------------------------------------------------- FP.2

def test_fp_2_without_max_mde_no_plan_is_made(world: Any) -> None:
    """A request with no `max_mde` is refused, 400 `bad_request`, `missing_field`, with a
    sentence that names the field. No plan is made and Prove is asked nothing."""
    plans = [p["name"] for p in world.api.items(f"/systems/{world.s}/plans")]
    reply = world.plan(max_mde=None).must_be_error(400, "bad_request", "missing_field")
    assert "max_mde" in reply.json["sentence"], f"the sentence does not name the field: {reply.json['sentence']}"
    assert [p["name"] for p in world.api.items(f"/systems/{world.s}/plans")] == plans, "a refused request made a plan"
    assert world.proves("sweep") == [], "Prove was asked for a plan that was refused"
    assert world.sweeps() == []


def test_fp_2_proves_own_default_is_not_used(world: Any) -> None:
    """Prove's default is 0.20. No sweep is asked with it, and it is nowhere in the answer."""
    reply = world.plan(max_mde=None).must_be_error(400, "bad_request")
    text = reply.text
    for written in ('"0.2"', '"0.20"', '"0.200"', ": 0.2,", ": 0.2}", ": 0.20"):
        assert written not in text, f"{written} is in the answer to a request nobody gave a size"
    for command in world.proves("sweep"):
        assert value_of(command["argv"], "--max-mde") == [], f"Prove was given a size nobody asked for: {command['argv']}"
    assert world.sweeps() == []


# ---------------------------------------------------------------- FP.3

@pytest.mark.parametrize("value", ["0", "0.0", "0.000", "1.01", "1.000001", "2", "10", "-0.1", "abc", "", "1e-1", "0,10",
                                   "10%", " 0.1", "0.1 ", "+0.1", "NaN", "inf", 0.1, 1, True, ["0.1"], {"points": 10}],
                         ids=repr)
def test_fp_3_a_max_mde_that_is_no_fraction_is_refused(world: Any, value: Any) -> None:
    plans = [p["name"] for p in world.api.items(f"/systems/{world.s}/plans")]
    world.plan(max_mde=value).must_be_error(400, "bad_request")
    assert [p["name"] for p in world.api.items(f"/systems/{world.s}/plans")] == plans, "a refused request made a plan"
    assert world.sweeps() == []


@pytest.mark.parametrize("value", ["1", "1.0", "0.10", "0.1", "0.001", "0.999999", "0.5"])
def test_fp_3_a_fraction_above_zero_and_at_most_one_is_taken(world: Any, value: str) -> None:
    plan = world.planned(max_mde=value)
    assert plan["fix"]["max_mde"] == value, "the size is not carried as it was given"
    assert plan["ready"] is True, plan["not_ready"]
    for sweep in world.sweeps():
        assert value_of(sweep["argv"], "--max-mde") == [value]


# ---------------------------------------------------------------- FP.4

@pytest.mark.parametrize("arm", [{"kind": "working_tree"}, {"kind": "ref", "ref": "main"}, {"kind": "model", "model": "gpt-4.1-mini"}, {}])
def test_fp_4_arm_is_not_taken_for_a_fix(world: Any, arm: dict) -> None:
    plans = [p["name"] for p in world.api.items(f"/systems/{world.s}/plans")]
    world.plan(arm=arm).must_be_error(400, "bad_request", "wrong_field")
    assert [p["name"] for p in world.api.items(f"/systems/{world.s}/plans")] == plans
    assert world.sweeps() == []


# ---------------------------------------------------------------- FP.5

@pytest.mark.parametrize("name", ["cs-agents-compare-99", "cs-agents-arm-99", "no-such-thing", "cs-agents"])
def test_fp_5_an_unknown_failing_from_is_not_found(world: Any, name: str) -> None:
    world.plan(failing_from=name).must_be_error(404, "not_found")
    assert world.sweeps() == []


def test_fp_5_a_comparisons_name_selects_its_arm_run(world: Any) -> None:
    plan = world.planned(failing_from=SELECTING)
    assert plan["fix"]["failing_from"] == {"name": SELECTING, "run": SELECTING_RUN}
    assert plan["scenarios"] == list(FAILING)


def test_fp_5_a_runs_name_selects_that_run(world: Any) -> None:
    plan = world.planned(failing_from=SELECTING_RUN)
    assert plan["fix"]["failing_from"] == {"name": SELECTING_RUN, "run": SELECTING_RUN}
    assert plan["scenarios"] == list(FAILING)


def test_fp_5_the_arm_run_and_not_the_baseline_is_the_selecting_run(worlds: Any) -> None:
    """The comparison's before run, the baseline, holds other conversations that did not resolve."""
    world = worlds(failing=("address-change",))
    plan = world.planned(failing_from=SELECTING)
    assert plan["scenarios"] == ["address-change"]
    base = world.planned(failing_from=BASELINE)
    assert base["fix"]["failing_from"] == {"name": BASELINE, "run": BASELINE}
    assert base["scenarios"] == list(SCENARIOS[:4]), "the baseline's own rows were not read"


def test_fp_5_a_comparisons_id_and_a_runs_id_select_too(world: Any) -> None:
    comparison = next(c for c in world.comparisons() if c["name"] == SELECTING)
    run = world.api.get(f"/runs/{SELECTING_RUN}").must_be(200).json
    for key in (comparison["id"], run["id"]):
        assert world.planned(failing_from=key)["fix"]["failing_from"]["run"] == SELECTING_RUN


# ---------------------------------------------------------------- FP.6

@pytest.mark.parametrize("failing", [("refund-simple",), ("order-status", "refund-simple"), ("address-change", "refund-partial", "order-status"),
                                     SCENARIOS[:4]], ids=lambda f: "+".join(f))
def test_fp_6_the_scenarios_are_those_with_a_conversation_that_did_not_resolve(worlds: Any, failing: tuple) -> None:
    world = worlds(failing=failing)
    plan = world.planned()
    assert sorted(plan["scenarios"]) == sorted(failing)
    assert plan["fix"]["scenarios"] == plan["scenarios"]
    old = side(world, "old") if len(failing) < len(SCENARIOS) else world.sweeps()
    assert any(sorted(s["scenarios"]) == sorted(failing) for s in old), "no dry run was of exactly those scenarios"


def test_fp_6_each_declared_outcome_but_the_resolved_one_counts(worlds: Any) -> None:
    """One conversation `wrong_refund` in one scenario and one `escalated` in another: both count."""
    def rows(folder: Path) -> None:
        def change(held: list[dict]) -> None:
            for row in held:
                row["outcome"] = "resolved"
            next(r for r in held if r["scenario"] == "refund-partial" and r["replicate"] == 2)["outcome"] = "wrong_refund"
            next(r for r in held if r["scenario"] == "address-change" and r["replicate"] == 1)["outcome"] = "escalated"
        f15.edit_rows(folder, SELECTING_RUN, change)

    world = worlds(mutate=rows)
    assert world.planned()["scenarios"] == ["refund-partial", "address-change"]


def test_fp_6_a_conversation_with_no_outcome_is_not_counted(worlds: Any) -> None:
    """A conversation that failed for a reason that is not the system's has no outcome."""
    def rows(folder: Path) -> None:
        def change(held: list[dict]) -> None:
            for row in held:
                row["outcome"] = "resolved"
            one = next(r for r in held if r["scenario"] == "refund-partial" and r["replicate"] == 0)
            one.update(outcome=None, error_type="RateLimitError")
            next(r for r in held if r["scenario"] == "order-status" and r["replicate"] == 0)["outcome"] = "escalated"
        f15.edit_rows(folder, SELECTING_RUN, change)

    world = worlds(mutate=rows)
    assert world.planned()["scenarios"] == ["order-status"]


@pytest.mark.parametrize("given", [["refund-simple"], ["order-status"], ["order-status", "refund-simple"]], ids="+".join)
def test_fp_6_with_scenarios_given_exactly_those(world: Any, given: list[str]) -> None:
    plan = world.planned(scenarios=given)
    assert plan["ready"] is True, plan["not_ready"]
    assert sorted(plan["scenarios"]) == sorted(given) and plan["fix"]["scenarios"] == plan["scenarios"]
    assert any(sorted(s["scenarios"]) == sorted(given) for s in world.sweeps()), "no dry run was of exactly those scenarios"


# ---------------------------------------------------------------- FP.7

def test_fp_7_every_conversation_resolved(worlds: Any) -> None:
    world = worlds(failing=())
    held_back(world.planned(), "none_did_not_resolve")
    assert world.sweeps(dry_run=False) == []


@pytest.mark.parametrize("given", [["refund-partial"], ["refund-simple", "address-change"], ["address-change", "refund-partial"]], ids="+".join)
def test_fp_7_a_named_scenario_with_none_that_did_not_resolve(world: Any, given: list[str]) -> None:
    plan = world.planned(scenarios=given)
    not_ready = held_back(plan, "not_a_failing_scenario")
    wrong = [s for s in given if s not in FAILING]
    assert sorted(not_ready["names"]) == sorted(wrong), "the names are not in not_ready.names"
    for name in SCENARIOS:
        assert name not in not_ready["sentence"], "a scenario's name is in the sentence"


# ---------------------------------------------------------------- FP.8

def test_fp_8_with_no_baseline(worlds: Any) -> None:
    world = worlds(baseline=False)
    world.api.get(f"/systems/{world.s}/baseline").must_be_error(404, "not_found")
    plan = world.planned(failing_from=SELECTING_RUN)
    not_ready = held_back(plan, "no_baseline")
    assert isinstance(not_ready["next"], str) and "baseline" in not_ready["next"], "next is not a baseline plan"
    assert "fix" not in not_ready["next"]
    assert world.sweeps(dry_run=False) == []


# ---------------------------------------------------------------- FP.9

@pytest.mark.git
def test_fp_9_the_old_commit_is_the_selecting_runs(world: Any) -> None:
    plan = world.planned()
    assert plan["fix"]["old_commit"] == {"sha": world.head, "from": "selecting_run"}


@pytest.mark.git
@pytest.mark.parametrize("base", ["HEAD~2", "sha", "short", "main~1"])
def test_fp_9_base_when_given(world: Any, base: str) -> None:
    sha = git(world.folder, "rev-parse", "HEAD~2" if base in ("HEAD~2", "sha", "short") else "main~1")
    given = {"sha": sha, "short": sha[:10]}.get(base, base)
    plan = world.planned(base=given)
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["fix"]["old_commit"] == {"sha": sha, "from": "base"}


@pytest.mark.git
@pytest.mark.parametrize("selecting", [{"commit": None}, {"dirty": True}], ids=["no commit", "dirty"])
def test_fp_9_a_selecting_run_that_ran_on_no_clean_commit(worlds: Any, selecting: dict) -> None:
    """Of a run that read an edit which was never committed the plan says that, and what to do."""
    world = worlds(selecting=selecting)
    if "dirty" in selecting:
        held = world.planned()["not_ready"]
        assert held["reason"] == "old_commit_unknown" and held["next"] == "/plan compare"
        assert held["sentence"].startswith("That edit was never committed, so the lab has no copy of the old code to run beside your fix.")
        assert held["sentence"].endswith("name that commit with --base.")
    else:
        held_back(world.planned(), "old_commit_unknown")
    with_base = world.planned(base=world.head)
    assert with_base["ready"] is True, with_base["not_ready"]
    assert with_base["fix"]["old_commit"] == {"sha": world.head, "from": "base"}


@pytest.mark.git
@pytest.mark.parametrize("base", ["no-such-branch", "0123456789abcdef0123456789abcdef01234567", "HEAD~99", "--all"])
def test_fp_9_a_base_git_cannot_resolve(world: Any, base: str) -> None:
    held_back(world.planned(base=base), "old_commit_unknown")
    assert world.sweeps(dry_run=False) == []


# ---------------------------------------------------------------- FP.10

SETUP_EDIT = "\n# a line the change adds\n"


def _commit_setup(folder: Path) -> None:
    file = folder / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8") + SETUP_EDIT, encoding="utf-8")
    git(folder, "add", "--", "poisson.toml")
    git(folder, "-c", "user.name=A Test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "edit the setup")


def _stage_setup(folder: Path) -> None:
    file = folder / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8") + SETUP_EDIT, encoding="utf-8")
    git(folder, "add", "--", "poisson.toml")


def _edit_setup(folder: Path) -> None:
    file = folder / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8") + SETUP_EDIT, encoding="utf-8")


@pytest.mark.git
@pytest.mark.parametrize("how", [_edit_setup, _stage_setup, _commit_setup], ids=["unstaged", "staged", "committed since"])
def test_fp_10_a_change_that_edits_the_setup_file(worlds: Any, how: Any) -> None:
    world = worlds(after_load=how)
    plan = world.planned()
    held_back(plan, "setup_changed")
    assert plan["fix"]["old_commit"]["sha"] == world.head
    assert world.sweeps(dry_run=False) == []
    assert world.start(plan["name"]).is_error(409, "refused", "not_ready")


SCENARIO_FILES = {"scenarios/refunds.toml": "# refunds\n[refund-simple]\nasks = \"a refund\"\n",
                  "scenarios/orders.toml": "# orders\n[order-status]\nasks = \"where is it\"\n"}


def _declared(folder: Path) -> dict[str, list[str]]:
    """What the working tree's setup declares: each scenario that carries `files`, and its patterns.
    A `[scenarios]` table (an older form) is not a setup's scenarios, and fails here."""
    rows = tomllib.loads((folder / "poisson.toml").read_text(encoding="utf-8"))["scenarios"]
    assert isinstance(rows, list) and [row["id"] for row in rows] == list(SCENARIOS), "the setup's scenarios are not its eight tables"
    return {row["id"]: row["files"] for row in rows if "files" in row}


def _edit(path: str, stage: bool = False, commit: bool = False) -> Any:
    def change(folder: Path) -> None:
        file = folder / path
        file.write_text(file.read_text(encoding="utf-8") + "\n# a line the change adds\n", encoding="utf-8")
        if stage or commit:
            git(folder, "add", "--", path)
        if commit:
            git(folder, "-c", "user.name=A Test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "edit a scenario")
    return change


@pytest.mark.git
@pytest.mark.parametrize("path", list(SCENARIO_FILES))
@pytest.mark.parametrize("how", ["unstaged", "staged", "committed since"])
def test_fp_10_a_change_that_edits_a_declared_scenario_file(worlds: Any, path: str, how: str) -> None:
    """A scenario file is one a `[[scenarios]]` table's `files` pattern matches. The setup declares
    `files = ["scenarios/refunds.toml"]` on the `refund-simple` table and
    `files = ["scenarios/orders.toml"]` on `order-status`. Both are committed with their files at
    the old commit; nothing is written under a `[scenarios]` table, which a `poisson.setup/2` file
    cannot hold beside its tables. An edit to either file, whether unstaged, staged or committed
    since the old commit, gives `ready: false`, `setup_changed`, and no sweep that is not a dry
    run."""
    world = worlds(scenario_files=SCENARIO_FILES, after_load=_edit(path, stage=how != "unstaged", commit=how == "committed since"))
    assert _declared(world.folder) == {"refund-simple": ["scenarios/refunds.toml"], "order-status": ["scenarios/orders.toml"]}
    plan = world.planned()
    held_back(plan, "setup_changed")
    assert world.sweeps(dry_run=False) == []


@pytest.mark.git
def test_fp_10_declared_scenario_files_left_alone_are_planned(worlds: Any) -> None:
    """With both files left alone, the plan is ready: the two declared each on its own scenario's
    `files` and nothing under a `[scenarios]` table. The test first checks that the files are
    declared, so it cannot pass on a setup that declares none."""
    world = worlds(scenario_files=SCENARIO_FILES)
    assert _declared(world.folder) == {"refund-simple": ["scenarios/refunds.toml"], "order-status": ["scenarios/orders.toml"]}
    assert git(world.folder, "status", "--porcelain", "--untracked-files=no").split() == ["M", "agent/app.py"]
    plan = world.planned()
    assert plan["ready"] is True, plan["not_ready"]


@pytest.mark.git
def test_fp_10_a_file_the_setup_does_not_declare_is_not_a_scenario_file(worlds: Any) -> None:
    """A file beside the declared ones, and one that was a scenario file's neighbour by name.

    A file no pattern matches is not a scenario file, and the plan is ready. The cases are
    `scenarios/notes.toml` beside the declared files and `policies/refunds.md`, the declared files
    each on its own scenario's `files`."""
    def change(folder: Path) -> None:
        (folder / "scenarios" / "notes.toml").write_text("# not declared\n", encoding="utf-8")
        (folder / "policies" / "refunds.md").write_text("changed\n", encoding="utf-8")

    world = worlds(scenario_files=SCENARIO_FILES, after_load=change)
    assert _declared(world.folder) == {"refund-simple": ["scenarios/refunds.toml"], "order-status": ["scenarios/orders.toml"]}
    assert "policies/refunds.md" in git(world.folder, "diff", "--name-only", world.head).split(), "the change did not reach the policy file"
    plan = world.planned()
    assert plan["ready"] is True, plan["not_ready"]


@pytest.mark.git
def test_fp_10_a_change_that_leaves_the_setup_file_alone_is_planned(world: Any) -> None:
    """The working tree differs from the old commit in `agent/app.py` only. Every file of the
    fixture's checkout was copied, so each has a new time and the same bytes: a file whose bytes
    did not change is not a change."""
    assert git(world.folder, "status", "--porcelain", "--untracked-files=no").split() == ["M", "agent/app.py"]
    plan = world.planned()
    assert plan["ready"] is True, plan["not_ready"]


@pytest.mark.git
def test_fp_10_the_setup_file_is_compared_with_the_old_commit_not_with_head(world: Any) -> None:
    """With `base` an older commit that holds the same setup file, the plan is ready; the setup
    file is the same at every commit of the fixture."""
    plan = world.planned(base="HEAD~4")
    assert plan["ready"] is True, plan["not_ready"]


# ---------------------------------------------------------------- FP.11

def test_fp_11_the_two_sides_are_proves_dry_run_documents(world: Any) -> None:
    plan = world.api.post(f"/systems/{world.s}/plans", {"kind": "fix", "failing_from": SELECTING, "max_mde": "0.10",
                                                         "cap_usd": "5.00"}).must_be(201).exact
    old, new = side(world, "old"), side(world, "new")
    assert len(old) == 1 and len(new) == 1, "each side is asked once when Prove refuses nothing"
    for which, asked in (("old", old[0]), ("new", new[0])):
        assert asked["exit"] == 0
        assert same_document(plan["sides"][which], loads_exact(asked["printed"])), f"sides.{which} is not Prove's document as printed"
        assert plan["sides"][which]["schema"] == "poisson-prove.sweep/1"
    assert same_document(plan["sweep"], plan["sides"]["new"]), "the plan's own sweep key is not the new side's"
    assert set(plan["sides"]) == {"old", "new"}


def test_fp_11_what_each_sides_command_holds(world: Any) -> None:
    world.planned()
    old, new = side(world, "old")[0], side(world, "new")[0]
    assert old["scenarios"] == list(FAILING), "the old side is not the plan's scenarios only"
    assert new["scenarios"] == list(SCENARIOS), "the new side is not every scenario"
    for asked in (old, new):
        assert value_of(asked["argv"], "--pair-with") == [BASELINE_RUN], asked["argv"]
        assert value_of(asked["argv"], "--max-mde") == ["0.10"], asked["argv"]
        assert value_of(asked["argv"], "--max-cost") == [] and "--max-cost" not in asked["argv"], \
            f"a dry run was asked under the cap: {asked['argv']}"
        assert "--dry-run" in asked["argv"] and "--json" in asked["argv"] and "--yes" not in asked["argv"]
        assert value_of(asked["argv"], "--store") == [str(world.store)], "the store is not given outright"


def test_fp_11_the_documents_numbers_are_carried_as_written(worlds: Any) -> None:
    """A figure a binary float cannot hold is still the figure Prove printed."""
    world = worlds(control={"design_mde": {"old": 0.30000000000000004, "new": 0.1}, "total_usd": {"old": 0.1, "new": 0.7}})
    plan = world.planned(cap_usd="9.00")
    reply = world.api.get(f"/plans/{plan['name']}").must_be(200)
    assert '"mde": 0.30000000000000004' in reply.text
    assert same_document(reply.exact["sides"]["old"], loads_exact(side(world, "old")[0]["printed"]))


# ---------------------------------------------------------------- FP.12 (waits on Prove's refusal as JSON)

@pytest.mark.parametrize("which,needed", [("old", 24), ("new", 16), ("old", 4)])
def test_fp_12_a_refused_side_takes_proves_replicates_needed(worlds: Any, which: str, needed: int) -> None:
    """Planned with a cap above the estimate at Prove's number, since a plan whose estimate is over
    its cap is not ready. The shared refusal is Prove 0.7.0's, with `replicates_needed`, so this
    test does not wait."""
    world = worlds(control={"gate": {which: {"needed": needed, "document": "refusal_underpowered.json"}}})
    plan = world.planned(cap_usd="50.00")
    assert plan["ready"] is True, f"the plan is not ready: {plan['not_ready']}"
    asked = side(world, which)
    assert [value_of(s["argv"], "--replicates") for s in asked] in ([["3"], [str(needed)]], [[], [str(needed)]]), \
        "the dry run was not asked again at Prove's number, once"
    assert [s["exit"] for s in asked] == [1, 0]
    assert same_document(world.api.get(f"/plans/{plan['name']}").exact["sides"][which], loads_exact(asked[-1]["printed"]))
    other = "new" if which == "old" else "old"
    assert len(side(world, other)) == 1 and value_of(side(world, other)[0]["argv"], "--replicates") in ([], ["3"]), \
        "the other side's size moved with it"
    assert plan["episodes"] == sum(int(loads_exact(side(world, w)[-1]["printed"])["plan"]["rollouts"]) for w in ("old", "new"))


@pytest.mark.waits
def test_fp_12_both_sides_refused_each_takes_its_own_number(worlds: Any) -> None:
    world = worlds(control={"gate": {"old": {"needed": 40}, "new": {"needed": 7}}})
    plan = world.planned(cap_usd="50.00")
    assert plan["ready"] is True, f"the plan is not ready: {plan['not_ready']}"
    assert value_of(side(world, "old")[-1]["argv"], "--replicates") == ["40"]
    assert value_of(side(world, "new")[-1]["argv"], "--replicates") == ["7"]
    assert plan["episodes"] == 2 * 40 + 8 * 7


def figure_in(text: str, figure: str) -> bool:
    """Whether a document holds `figure` where a figure could have been carried into it: a value
    that is the figure itself (a number, or a string of it), or the figure as a whole word of a
    string that is prose. A string with no space in it (a digest, a key, a URL, a port) is
    never prose, so a figure that happens to be part of one is not a figure carried into the
    document. Text that is not JSON is read as prose."""
    try:
        doc = json.loads(text)
    except ValueError:
        doc = text
    word = re.compile(rf"(?<![0-9A-Za-z.]){re.escape(figure)}(?![0-9A-Za-z]|\.[0-9])")

    def holds(value: object) -> bool:
        if isinstance(value, dict):
            return any(holds(k) or holds(v) for k, v in value.items())
        if isinstance(value, list):
            return any(holds(v) for v in value)
        if isinstance(value, bool) or value is None:
            return False
        if isinstance(value, (int, float)):
            return str(value) == figure
        held = str(value)
        return held == figure or (" " in held and word.search(held) is not None)

    return holds(doc)


# ---------------------------------------------------------------- FP.13

@pytest.mark.parametrize("which", ["old", "new"])
def test_fp_13_a_number_only_in_a_commands_text_is_not_read(worlds: Any, which: str) -> None:
    world = worlds(control={"gate": {which: {"needed": 137, "document": "refusal_text_only.json"}}})
    refusal = json.loads(world.document("prove/refusal_text_only.json"))
    assert refusal["stdout"] == "" and "--replicates @NEEDED@" in refusal["stderr"], "the fixture is not a text-only refusal"
    plan = world.planned()
    held_back(plan, "size_not_worked_out")
    assert not figure_in(world.api.get(f"/plans/{plan['name']}").text, "137"), "the number in the command's text is in the plan"
    for sweep in world.sweeps():
        assert value_of(sweep["argv"], "--replicates") != ["137"], "the dry run was asked again at the number in the text"
    assert world.start(plan["name"]).is_error(409, "refused", "not_ready")
    assert world.sweeps(dry_run=False) == []


# ---------------------------------------------------------------- FP.14 (waits on Prove's refusal as JSON)

def proves_sentence(world: Any, file: str, **values: Any) -> str:
    """The sentence of a refusal as the fixture file holds it: the document's, or, for Prove as
    it is today, the `error:` line."""
    text = world.document(file).decode("utf-8")
    for key, value in values.items():
        text = text.replace(f"@{key.upper()}@", str(value))
    held = json.loads(text)
    if isinstance(held["stdout"], dict):
        return held["stdout"]["sentence"]
    return next(line for line in held["stderr"].splitlines() if line.startswith("error: ")).removeprefix("error: ")


@pytest.mark.waits
def test_fp_14_a_baseline_too_short_to_pair_with(worlds: Any) -> None:
    world = worlds(control={"pairing_refusal": {"needed": 194, "earlier_replicates": 3}})
    plan = world.planned()
    not_ready = held_back(plan, "baseline_too_small")
    said = proves_sentence(world, "prove/refusal_baseline.json", needed=194, run=BASELINE_RUN, earlier_replicates=3,
                           offered="null", max_mde="0.10")
    assert not_ready["sentence"] == said, "the sentence is not Prove's own, verbatim"
    assert isinstance(not_ready["next"], str) and "baseline" in not_ready["next"] and "194" in not_ready["next"], \
        "next is not a baseline plan at Prove's number"
    assert world.start(plan["name"]).is_error(409, "refused", "not_ready")
    assert world.sweeps(dry_run=False) == []


# ---------------------------------------------------------------- FP.15

def totals(world: Any) -> list[Any]:
    return [loads_exact(side(world, which)[-1]["printed"])["cost"]["total_usd"] for which in ("old", "new")]


@pytest.mark.parametrize("old,new", [(0.1, 0.2), (0.24, 0.96), (1.1, 2.2), (0.07, 0.000001), (3, 0.3)])
def test_fp_15_the_estimate_is_the_two_sides_added_in_decimal(worlds: Any, old: float, new: float) -> None:
    world = worlds(control={"total_usd": {"old": old, "new": new}})
    plan = world.planned(cap_usd="50.00")
    written = totals(world)
    assert plan["estimate_usd"] is not None
    assert f15.MONEY.match(plan["estimate_usd"]), plan["estimate_usd"]
    assert Decimal(plan["estimate_usd"]) == Decimal(str(written[0])) + Decimal(str(written[1])), \
        f"{plan['estimate_usd']} is not {written[0]} + {written[1]}"


@pytest.mark.parametrize("unpriced,null_side", [("refund-simple", "both"), ("sc-costly", "new"), ("order-status", "both")])
def test_fp_15_with_either_side_not_priced_the_estimate_is_null(worlds: Any, unpriced: str, null_side: str) -> None:
    world = worlds(control={"cost": {"default": "0.04", "scenarios": {unpriced: None}}})
    plan = world.planned()
    old, new = totals(world)
    assert new is None and (old is None) == (null_side == "both"), "the stand-in did not leave that side unpriced"
    assert plan["estimate_usd"] is None, f"the estimate is {plan['estimate_usd']!r} when a side has no cost"
    assert plan["ready"] is True, plan["not_ready"]


def test_fp_15_only_the_old_side_not_priced(worlds: Any) -> None:
    """The old side alone has no cost: the estimate is still null, never the new side's alone."""
    world = worlds(failing=("refund-simple",), control={"cost": {"default": "0.04", "scenarios": {"refund-simple": None}},
                                                         "total_usd": {"new": 0.96}})
    plan = world.planned()
    assert totals(world)[0] is None
    assert plan["estimate_usd"] is None


# ---------------------------------------------------------------- FP.16

OVER_CAP = re.compile(r"The estimate ~?\$(?P<estimate>\d[\d,]*(?:\.\d+)?) is above the cap \$(?P<cap>\d[\d,]*(?:\.\d+)?)\. Nothing was started\.")


def test_fp_16_an_estimate_above_the_cap_is_refused_at_start(world: Any) -> None:
    """The plan itself already says so: it is made, holds its figures, and is not ready for
    `over_cap`, with the line that names the estimate and the cap and a `next` that names the
    flag raising the cap for this run. The start is still refused, with nothing started."""
    plan = world.planned(cap_usd="0.50")
    assert Decimal(plan["estimate_usd"]) > Decimal("0.50")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "over_cap", plan["not_ready"]
    said = OVER_CAP.fullmatch(plan["not_ready"]["sentence"])
    assert said, plan["not_ready"]["sentence"]
    assert Decimal(said["estimate"].replace(",", "")) == Decimal(plan["estimate_usd"]) and Decimal(said["cap"]) == Decimal("0.50")
    assert "--cap" in (plan["not_ready"]["next"] or ""), plan["not_ready"]
    jobs = [j["name"] for j in world.api.items("/jobs")]
    world.start(plan["name"]).must_be_error(409, "refused", "over_cap")
    assert world.sweeps(dry_run=False) == [], "a sweep ran for a plan over its cap"
    assert [j["name"] for j in world.api.items("/jobs")] == jobs
    assert world.api.get(f"/plans/{plan['name']}").json["job"] is None
    assert not (world.home / "jobs" / plan["name"]).exists()


def test_fp_16_an_estimate_equal_to_the_cap_is_ready(world: Any) -> None:
    first = world.planned()
    plan = world.planned(cap_usd=first["estimate_usd"])
    assert Decimal(plan["estimate_usd"]) == Decimal(plan["cap_usd"])
    assert plan["ready"] is True, plan["not_ready"]


def test_fp_16_an_estimate_at_the_cap_starts(worlds: Any) -> None:
    # The cap is one that holds one call's worst case, its request counted: under $0.33 for this model.
    world = worlds(control={"total_usd": {"old": 0.2, "new": 0.3}})
    plan = world.planned(cap_usd="0.50")
    assert plan["estimate_usd"] in ("0.5", "0.50")
    job = world.start(plan["name"]).must_be(202).json
    world.wait(job["name"])


# ---------------------------------------------------------------- FP.17

@pytest.mark.parametrize("same", [True, False])
def test_fp_17_same_seeds_is_whether_the_two_salts_are_equal(worlds: Any, same: bool) -> None:
    world = worlds(same_salt=same)
    plan = world.planned()
    assert plan["fix"]["same_seeds"] is same
    assert {SELECTING_PROVE_RUN, BASELINE_RUN} <= set(world.manifests_read), "the salts were not read through Prove's reader"


def test_fp_17_the_baseline_selects_its_own_seeds(world: Any) -> None:
    assert world.planned(failing_from=BASELINE)["fix"]["same_seeds"] is True


def test_fp_17_the_plan_carries_what_section_4_3_lists(world: Any) -> None:
    fix = world.planned()["fix"]
    assert {"failing_from", "scenarios", "old_commit", "baseline", "max_mde", "same_seeds", "records", "records_reason"} <= set(fix)
    assert fix["baseline"]["name"] == BASELINE and fix["baseline"]["commit"]["sha"] == world.baseline_commit
    assert fix["max_mde"] == "0.10"
    assert fix["records"] is False and isinstance(fix["records_reason"], str), "with no recorder the plan says it records nothing"
