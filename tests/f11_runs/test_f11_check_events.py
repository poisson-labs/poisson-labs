"""The events a compare job names to Prove's `check`.

Prove's `diff` compares every outcome the runs declare a failure or a success, and its word is
read from all of them. `check` is asked about the same ones: every failure the setup declares, in
the setup's order, `app_error`, and the success, one `--event` each, whichever of them a
conversation ended with. An answer about other outcomes could pass beside a `diff` that says
`worse`, and fail beside one that says `no significant change`; two pairs of runs that did are
below, on the installed Prove. The stand-in Prove of the other tests takes any event, so each of
those reads the command the job ran.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import f11_support as s

SETUP = {"outcomes": {"success": "resolved", "failure": ["wrong_refund", "escalated"], "default": "escalated"}}
DECLARED = ["wrong_refund", "escalated", "app_error"]
COMPARED = [*DECLARED, "resolved"]


def events_of(argv: list[str]) -> list[str]:
    assert "--event" not in argv, "a name on its own is read as an option when it begins with a dash"
    return [word.removeprefix("--event=") for word in argv if word.startswith("--event=")]


@pytest.mark.unit
@pytest.mark.parametrize("outcomes, named", [
    (SETUP["outcomes"], COMPARED),
    ({"success": "resolved", "failure": "escalated"}, ["escalated", "app_error", "resolved"]),
    ({"success": "resolved"}, ["app_error", "resolved"]),
    ({"failure": ["escalated"]}, ["escalated", "app_error"]),
    ({}, ["app_error"]),
], ids=["two failures", "one failure", "no failure", "no success", "nothing declared"])
def test_f11_check_events_are_every_outcome_the_setup_declares(outcomes: dict[str, Any], named: list[str]) -> None:
    """Each declared failure once, in the setup's order, then `app_error`, then the success."""
    jobs = s.lab("poisson_labs.server._jobs")
    assert events_of(jobs.check_events({"outcomes": outcomes})) == named


@pytest.mark.server
@pytest.mark.parametrize("line", ["say hello", "tool issue_refund", "raise ValueError"])
def test_f11_a_compare_jobs_check_names_every_declared_outcome_whatever_its_runs_ended_with(worlds: Any, line: str) -> None:
    """Conversations that all ended one way are asked about in the same words: `diff` compared the
    other outcomes too, each at a rate of 0."""
    one = ["order-status"]
    world = worlds(system_options={**SETUP, "scenarios": [{"id": "order-status", "input": line}]})
    world.baseline(scenarios=one)
    _, job = world.compare(scenarios=one)
    assert job["status"] == "done", world.log(job["name"])
    [check] = world.commands("check")
    assert events_of(check) == COMPARED, check
    declare = world.spec(job["name"])["declare"]
    assert [*declare["failures"], *declare["successes"]] == COMPARED
    assert (world.job_folder(job["name"]) / "check.json").is_file()


# --- on the installed Prove ------------------------------------------------------------------------

#: A rollout that ends as the plan beside it says, by scenario and by the order its seeds were met.
ROLLOUT = '''
import fcntl, json, os
from pathlib import Path
from poisson_prove import Episode

HERE = Path(__file__).parent

def rollout(cfg, seed):
    with open(HERE / "lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        kept = HERE / "seeds.json"
        seeds = json.loads(kept.read_text()) if kept.exists() else {}
        mine = seeds.setdefault(cfg["scenario"], [])
        if seed not in mine:
            mine.append(seed)
            kept.write_text(json.dumps(seeds))
        at = mine.index(seed)
    return Episode(outcome=json.loads((HERE / "plan.json").read_text())[os.environ["SIDE"]][cfg["scenario"]][at], t=1.0, horizon=30.0)
'''


def ended(**counts: int) -> list[str]:
    return [outcome for outcome, n in counts.items() for _ in range(n)]


#: Four scenarios; the last one moves and the other three end as they did.
SCENARIOS = ["baggage", "cancel", "delay", "refund"]
#: `resolved` falls from 140 to 119 of 200, and the 21 are spread over three failures.
SPREAD = (["escalated", "refused", "unresolved"], ended(resolved=140, escalated=20, refused=20, unresolved=20),
          ended(resolved=119, escalated=7, refused=7, unresolved=7) + ended(escalated=20, refused=20, unresolved=20))
#: `resolved` falls from 17 to 9 of 31, all of it into one failure of the four the setup declares.
INTO_ONE = (["escalated", "refused", "timed_out", "unresolved"], ended(resolved=17, unresolved=14), ended(resolved=9, unresolved=22))


@pytest.mark.prove
@pytest.mark.parametrize("failures, before, after, word, passed", [(*SPREAD, "worse", False), (*INTO_ONE, "no significant change", True)],
                         ids=["a fall spread over three failures", "a fall into one failure"])
def test_f11_the_check_and_the_word_answer_one_question(tmp_path: Path, failures: list[str], before: list[str], after: list[str], word: str,
                                                        passed: bool) -> None:
    """Prove's `check`, asked as a compare job asks it, passes or fails as `diff`'s word says."""
    (tmp_path / "planned.py").write_text(ROLLOUT, encoding="utf-8")
    (tmp_path / "plan.json").write_text(json.dumps(
        {"before": dict.fromkeys(SCENARIOS, before), "after": {**dict.fromkeys(SCENARIOS, before), "refund": after}}), encoding="utf-8")
    declared = [*failures, "app_error"]
    (tmp_path / "prove.toml").write_text(
        f'target = "planned:rollout"\ntarget_id = "desk"\nt_unit = "turns"\nreplicates = {len(before)}\n\n'
        f'[axes.scenario]\ntype = "categorical"\nvalues = {json.dumps(SCENARIOS)}\n\n'
        f'[declare]\noutcomes = {json.dumps(["resolved", *declared])}\nfailures = {json.dumps(declared)}\nsuccesses = ["resolved"]\n', encoding="utf-8")

    def prove(*words: str, side: str = "before", fine: tuple[int, ...] = (0,)) -> str:
        env = {**s.clean_env(), "PYTHONPATH": str(tmp_path), "SIDE": side}
        ran = subprocess.run([str(Path(sys.executable).parent / "poisson-prove"), *words, "--store", str(tmp_path / "prove-runs")],
                             cwd=tmp_path, env=env, capture_output=True, text=True, timeout=300, check=False)
        assert ran.returncode in fine, f"poisson-prove {words[0]} ended {ran.returncode}: {ran.stdout[-600:]}{ran.stderr[-600:]}"
        return ran.stdout

    prove("sweep", "prove.toml", "--yes", "--name", "before", "--max-mde", "1")
    prove("sweep", "prove.toml", "--yes", "--name", "after", "--max-mde", "1", "--pair-with", "before", side="after")
    diff = json.loads(prove("diff", "before", "after", "--json"))
    assert diff["verdict"] == word
    asked = s.lab("poisson_labs.server._jobs").check_events({"outcomes": {"success": "resolved", "failure": failures}})
    check = json.loads(prove("check", "before", "after", *asked, "--json", fine=(0, 4)))
    assert check["passed"] is passed and sorted(check["events"]) == sorted(diff["events"]), check["sentence"]


# --- the rule a repo lists -------------------------------------------------------------------------


def rule_of(argv: list[str]) -> list[str]:
    return [argv[at + 1] for at, word in enumerate(argv) if word == "--fail-on"]


@pytest.mark.server
@pytest.mark.parametrize("listed, handed", [('["any"]', ["any"]), ('["higher"]', ["higher"]), ("[]", []), (None, [])],
                         ids=["any", "higher", "an empty list", "no table"])
def test_f11_a_compare_jobs_check_runs_under_the_rule_the_setup_lists(worlds: Any, listed: str | None, handed: list[str]) -> None:
    one = ["order-status"]
    world = worlds(system_options={**SETUP, **({} if listed is None else {"extra": f"[check]\nfail_on = {listed}\n"})})
    world.baseline(scenarios=one)
    _, job = world.compare(scenarios=one)
    assert job["status"] == "done", world.log(job["name"])
    [check] = world.commands("check")
    assert rule_of(check) == handed and events_of(check) == COMPARED, check


@pytest.mark.prove
@pytest.mark.parametrize("fail_on, passed", [(None, True), ("worse", True), ("any", False), ("higher", False), ("lower", False)])
def test_f11_proves_check_reads_the_rule_as_the_lab_hands_it(tmp_path: Path, fail_on: str | None, passed: bool) -> None:
    """`resolved` rises: nothing got worse, so only a rule that asks for more than Prove's default fails."""
    (tmp_path / "planned.py").write_text(ROLLOUT, encoding="utf-8")
    (tmp_path / "plan.json").write_text(json.dumps({"before": {"refund": ended(resolved=5, unresolved=35)},
                                                    "after": {"refund": ended(resolved=35, unresolved=5)}}), encoding="utf-8")
    (tmp_path / "prove.toml").write_text(
        'target = "planned:rollout"\ntarget_id = "desk"\nt_unit = "turns"\nreplicates = 40\n\n[axes.scenario]\ntype = "categorical"\n'
        'values = ["refund"]\n\n[declare]\noutcomes = ["resolved", "unresolved", "app_error"]\nfailures = ["unresolved", "app_error"]\n'
        'successes = ["resolved"]\n', encoding="utf-8")

    def prove(*words: str, side: str = "before") -> str:
        env = {**s.clean_env(), "PYTHONPATH": str(tmp_path), "SIDE": side}
        ran = subprocess.run([str(Path(sys.executable).parent / "poisson-prove"), *words, "--store", str(tmp_path / "prove-runs")],
                             cwd=tmp_path, env=env, capture_output=True, text=True, timeout=300, check=False)
        assert ran.returncode in (0, 4), f"poisson-prove {words[0]} ended {ran.returncode}: {ran.stdout[-600:]}{ran.stderr[-600:]}"
        return ran.stdout

    prove("sweep", "prove.toml", "--yes", "--name", "before", "--max-mde", "1")
    prove("sweep", "prove.toml", "--yes", "--name", "after", "--max-mde", "1", "--pair-with", "before", side="after")
    jobs = s.lab("poisson_labs.server._jobs")
    doc = {"outcomes": {"success": "resolved", "failure": "unresolved"}, **({} if fail_on is None else {"check": {"fail_on": [fail_on]}})}
    check = json.loads(prove("check", "before", "after", *jobs.check_events(doc), *jobs.check_rule(doc), "--json"))
    assert (check["passed"], check["fail_on"]) == (passed, fail_on or "worse"), check["sentence"]
