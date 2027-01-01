"""PR.19 to PR.24, PR.27, PR.28, PR.30 to PR.35 and PR.43 to PR.49, lanes N and G: when a check
runs, on what, and the status it posts.

`poisson github run` is a child process in a real git clone, with the variables GitHub Actions
sets for a step. GitHub and the local server are the stand-ins of `f10_support` and
`f10_backend`; a test lays its scene on them and reads what each received.
"""

from __future__ import annotations

import json
import re
import tomllib
from typing import Any

import pytest

import f10_backend as b
import f10_support as s
import f10_text as t

pytestmark = pytest.mark.run
LOOPBACK = {"127.0.0.1", "::1", "localhost"}
ALL = list(b.SCENARIOS)


def descriptions(done: s.Done) -> list[str]:
    return [one["description"] for one in done.statuses]


def final(done: s.Done, context: str = s.CONTEXT) -> dict[str, Any]:
    return done.last(context)


def is_note(done: s.Done, reason: str, /, **slots: Any) -> dict[str, Any]:
    """The run's last status is the lab's own line for this reason, in its state."""
    status = final(done)
    assert status["description"] == t.note(reason, **slots), f"not `{reason}`: {status['description']!r}\n{done.out[-800:]}"
    assert status["state"] == t.NOTES[reason][0]
    return status


def nothing_planned(scene: s.Scene) -> None:
    assert scene.planned == [] and scene.started == [], f"a plan was made or started: {scene.backend.asked}"


def nothing_started(scene: s.Scene) -> None:
    assert scene.started == [] and scene.backend.jobs == {}, "a plan was started"


def advance_main(scene: s.Scene, files: dict[str, str | None], message: str = "More on main") -> str:
    """A new commit on `main`, pushed; the pull request's branch is cut again from it."""
    r = scene.runner
    s.git(r.ws, "checkout", "-q", "main")
    r.main = s.commit(r.ws, message, files, at="2026-11-20T12:00:00Z")
    s.git(r.ws, "push", "-q", "origin", "main")
    return r.main


# ---------------------------------------------------------------- PR.19

@pytest.mark.parametrize("name", ["GITHUB_ACTIONS", "GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_EVENT_NAME", "GITHUB_EVENT_PATH",
                                  "GITHUB_API_URL", "GITHUB_TOKEN"])
def test_pr_19_with_a_variable_missing_it_calls_nothing_and_exits_2(scene: s.Scene, name: str) -> None:
    done = scene.run(env={name: None})
    assert done.code == 2, done.out
    assert t.NOT_A_RUN in done.out
    assert scene.github.requests == [], "GitHub was called"
    assert scene.backend.requests == [], "the local server was called"
    assert scene.runner.hosts() == []


@pytest.mark.parametrize("value", ["false", "", "1", "TRUE", "yes"])
def test_pr_19_github_actions_must_be_true(scene: s.Scene, value: str) -> None:
    done = scene.run(env={"GITHUB_ACTIONS": value})
    assert done.code == 2 and t.NOT_A_RUN in done.out
    assert scene.github.requests == [] and scene.backend.requests == []


def test_pr_19_it_writes_no_summary_and_no_result_when_it_refuses(scene: s.Scene) -> None:
    done = scene.run(env={"GITHUB_ACTIONS": None})
    assert done.summary == "" and not done.result.exists()


@pytest.mark.parametrize("flag", ["--yes", "-y", "--force"])
def test_pr_19_no_flag_stands_in_for_a_real_run(scene: s.Scene, flag: str) -> None:
    done = scene.run(env={"GITHUB_ACTIONS": None}, args=("github", "run", flag))
    assert done.code == 2 and scene.github.requests == [] and scene.backend.requests == []


# ---------------------------------------------------------------- PR.20

def refused(scene: s.Scene, done: s.Done) -> None:
    assert done.code == 2, done.out
    assert t.NOT_A_RUN in done.out
    assert done.statuses == [] and scene.github.calls("status") == [], "a status was posted"
    nothing_planned(scene)
    assert scene.backend.of("O8", "O19") == [], "the system was asked about before GitHub confirmed the run"


@pytest.mark.parametrize("status", ["completed", "queued", "requested", "waiting", "pending"])
def test_pr_20_a_run_that_is_not_in_progress_plans_nothing(scene: s.Scene, status: str) -> None:
    scene.github.run["status"] = status
    refused(scene, scene.run())


def test_pr_20_a_run_of_another_repository_plans_nothing(scene: s.Scene) -> None:
    scene.github.run["repository"] = {"full_name": "acme/other-repo"}
    refused(scene, scene.run())


def test_pr_20_a_run_that_names_another_commit_plans_nothing(scene: s.Scene) -> None:
    scene.github.run["head_sha"] = scene.runner.main
    refused(scene, scene.run())


def test_pr_20_a_pull_request_run_must_name_the_head_not_githubs_merge_commit(scene: s.Scene) -> None:
    """A `pull_request` run's `head_sha` is the pull request's head, never `GITHUB_SHA`."""
    scene.github.run["head_sha"] = scene.runner.sha
    refused(scene, scene.run())


def test_pr_20_a_run_for_another_event_plans_nothing(scene: s.Scene) -> None:
    scene.github.run["event"] = "workflow_dispatch"
    refused(scene, scene.run())


def test_pr_20_a_run_github_does_not_know_plans_nothing(scene: s.Scene) -> None:
    scene.github.run = None
    refused(scene, scene.run())


def test_pr_20_github_not_answering_plans_nothing(scene: s.Scene) -> None:
    done = scene.run(env={"GITHUB_API_URL": "http://127.0.0.1:9"})
    assert done.code == 2 and t.NOT_A_RUN in done.out
    nothing_planned(scene)


def test_pr_20_the_run_is_asked_with_the_workflows_token(scene: s.Scene) -> None:
    done = scene.run()
    asked = scene.github.calls("run")
    assert asked and asked[0] is scene.github.requests[0], "the first call was not GitHub's confirmation of the run"
    assert asked[0]["path"] == f"/repos/{s.REPOSITORY}/actions/runs/{scene.runner.run_id}"
    assert asked[0]["headers"]["authorization"] == f"Bearer {s.TOKEN}"
    assert done.code == 0


def test_pr_20_a_confirmed_run_goes_on(scene: s.Scene) -> None:
    done = scene.run()
    assert done.code == 0 and len(scene.planned) == 1 and len(scene.started) == 1, done.out


def test_pr_20_a_hand_started_check_is_a_run_of_the_commit_it_was_started_on(scene: s.Scene) -> None:
    """GitHub's run names `GITHUB_SHA`; the pull request's head comes from `GET /pulls/{n}`."""
    scene.runner.dispatch("check", pr=7)
    assert scene.github.run["head_sha"] == scene.runner.main != scene.head
    done = scene.run()
    assert done.code == 0 and final(done)["sha"] == scene.head, done.out
    assert len(scene.started) == 1


def test_pr_20_a_hand_started_check_whose_run_names_another_commit_plans_nothing(scene: s.Scene) -> None:
    scene.runner.dispatch("check", pr=7)
    scene.github.run["head_sha"] = "3" * 40
    refused(scene, scene.run())


# ---------------------------------------------------------------- PR.21

@pytest.mark.parametrize("environment", ["github-hosted", None, "", "hosted"])
def test_pr_21_off_the_teams_own_runner_the_status_is_hosted_runner_and_nothing_is_planned(scene: s.Scene, environment: str | None) -> None:
    scene.runner.runner_environment = environment
    done = scene.run()
    is_note(done, "hosted_runner")
    nothing_planned(scene)
    assert done.code == 0
    assert final(done)["sha"] == scene.head and final(done)["context"] == s.CONTEXT       # by slug


def test_pr_21_on_a_self_hosted_runner_it_goes_on(scene: s.Scene) -> None:
    scene.runner.runner_environment = "self-hosted"
    assert "hosted" not in final(scene.run())["description"]


# ---------------------------------------------------------------- PR.22

@pytest.mark.parametrize("event", ["issue_comment", "schedule", "pull_request_target", "release", "merge_group", "pull_request_review"])
def test_pr_22_an_event_that_is_none_of_3_1s_rows_exits_2_with_no_status(scene: s.Scene, event: str) -> None:
    scene.runner.other_event(event)
    done = scene.run()
    assert done.code == 2, done.out
    assert done.statuses == [] and scene.github.calls("status") == []
    nothing_planned(scene)
    assert len([line for line in done.out.splitlines() if line.strip()]) == 1, f"more than one line: {done.out!r}"


def test_pr_22_a_hand_started_check_with_no_pull_request_number_is_no_row(scene: s.Scene) -> None:
    scene.runner.dispatch("check", pr=None)
    done = scene.run()
    assert done.code == 2 and done.statuses == []
    nothing_planned(scene)


def test_pr_22_a_push_whose_file_says_no_plans_nothing(scene: s.Scene) -> None:
    scene.runner.push("main")
    done = scene.run(env={"POISSON_BASELINE_ON_PUSH": "yes"})          # the process says yes; the commit's file says no
    nothing_planned(scene)
    assert done.code == 2
    assert [one for one in done.statuses if one["state"] == "success"] == []


def test_pr_22_a_push_to_another_branch_plans_nothing(scenes: Any) -> None:
    scene = scenes(workflow=s.workflow_text(push=True))
    scene.runner.push(s.BRANCH)
    scene.run()
    nothing_planned(scene)


# ---------------------------------------------------------------- PR.23

def test_pr_23_a_pull_request_from_a_fork_gets_fork_and_no_plan(scene: s.Scene) -> None:
    scene.runner.pull_request(s.BRANCH, fork=True)
    done = scene.run()
    is_note(done, "fork")
    nothing_planned(scene)
    assert scene.backend.of("O19") == [], "what a fork's pull request reaches was asked before a maintainer started it"
    assert descriptions(done)[0] == t.note("starting") and done.code == 0


def test_pr_23_the_same_pull_request_started_by_hand_is_checked(scene: s.Scene) -> None:
    scene.runner.pull_request(s.BRANCH, fork=True)
    scene.run()
    scene.runner.dispatch("check", pr=7)
    done = scene.run()
    assert final(done)["description"] == t.status_line(b.plain(scene.backend.comparison(scene.backend.plans and list(scene.backend.plans)[0])), not_run=5)
    assert len(scene.planned) == 1 and len(scene.started) == 1
    assert "fork" not in " ".join(descriptions(done))


def test_pr_23_a_pull_request_from_the_same_repo_is_not_a_fork(scene: s.Scene) -> None:
    done = scene.run()
    assert t.note("fork") not in descriptions(done) and len(scene.started) == 1


# ---------------------------------------------------------------- PR.24

def wrong_commit(scene: s.Scene, done: s.Done) -> None:
    status = final(done)
    assert status["state"] == "error"
    assert status["description"] == (t.DID_NOT_FINISH + t.WRONG_COMMIT)[:t.LIMIT]
    nothing_planned(scene)
    assert done.code == 1


@pytest.mark.git
def test_pr_24_with_head_not_the_pull_requests_head_the_status_is_error(scene: s.Scene) -> None:
    scene.runner.checkout(scene.runner.main)
    wrong_commit(scene, scene.run())


@pytest.mark.git
def test_pr_24_with_one_untracked_file_the_status_is_error(scene: s.Scene) -> None:
    stray = scene.runner.ws / "notes-left-behind.txt"
    stray.write_text("left by an earlier job\n", encoding="utf-8")
    wrong_commit(scene, scene.run())
    assert stray.read_text(encoding="utf-8") == "left by an earlier job\n", "the check removed or changed the file"


@pytest.mark.git
def test_pr_24_with_one_tracked_file_changed_the_status_is_error(scene: s.Scene) -> None:
    file = scene.runner.ws / "agent" / "app.py"
    file.write_text(file.read_text(encoding="utf-8") + "\n# edited on the runner\n", encoding="utf-8")
    wrong_commit(scene, scene.run())
    assert file.read_text(encoding="utf-8").endswith("# edited on the runner\n")
    assert s.git(scene.runner.ws, "stash", "list") == ""


@pytest.mark.git
def test_pr_24_the_check_runs_no_git_command_that_writes_to_get_a_clean_tree(scene: s.Scene) -> None:
    (scene.runner.ws / "notes-left-behind.txt").write_text("x\n", encoding="utf-8")
    scene.run()
    verbs = [s.git_verb(argv) for argv in scene.runner.git_ran()]
    assert verbs and set(verbs) <= set(s.GIT_READS), f"git commands outside the read-only list: {sorted(set(verbs) - set(s.GIT_READS))}"


# ---------------------------------------------------------------- PR.27

@pytest.mark.git
def test_pr_27_every_status_is_posted_on_the_pull_requests_head_sha(scene: s.Scene) -> None:
    done = scene.run()
    assert len(done.statuses) == 3
    assert {one["sha"] for one in done.statuses} == {scene.head}
    assert scene.head not in (scene.runner.sha, scene.runner.main), "the scene no longer tells the head from the merge commit"


@pytest.mark.git
def test_pr_27_a_hand_started_checks_status_is_on_the_head_too(scene: s.Scene) -> None:
    scene.runner.dispatch("check", pr=7)
    done = scene.run()
    assert {one["sha"] for one in done.statuses} == {scene.head}


@pytest.mark.git
def test_pr_27_the_question_is_asked_from_the_merge_base_to_the_head(scene: s.Scene) -> None:
    advance_main(scene, {"README.md": "more\n"})          # main moves on after the branch was cut
    scene.runner.pull_request(s.BRANCH)
    scene.run()
    asked = scene.backend.bodies("O19")
    assert len(asked) == 1
    merge_base = s.git(scene.runner.ws, "merge-base", scene.runner.main, scene.head)
    assert merge_base != scene.runner.main
    assert (asked[0]["ask"], asked[0]["base"], asked[0]["head"]) == ("pull_request", merge_base, scene.head)


# ---------------------------------------------------------------- PR.28

@pytest.mark.git
def test_pr_28_no_baseline_gives_no_baseline_and_starts_no_plan(scene: s.Scene) -> None:
    scene.backend.baseline = None
    done = scene.run()
    is_note(done, "no_baseline")
    nothing_planned(scene)
    assert done.code == 0


@pytest.mark.git
@pytest.mark.parametrize("how", ["other_branch", "null", "dirty", "unknown_commit", "the_head_itself"])
def test_pr_28_a_baseline_this_branch_cannot_use_gives_baseline_not_on_branch(scene: s.Scene, how: str) -> None:
    r = scene.runner
    if how == "other_branch":
        scene.backend.baseline["sha"] = r.branch("release-9", {"README.md": "a release branch\n"})
    elif how == "null":
        scene.backend.baseline["sha"] = None
    elif how == "dirty":
        scene.backend.baseline["dirty"] = True
    elif how == "unknown_commit":
        scene.backend.baseline["sha"] = "4" * 40
    else:                                   # an ancestor of the head, but not of the merge base
        scene.backend.baseline["sha"] = scene.head
    done = scene.run()
    is_note(done, "baseline_not_on_branch")
    nothing_planned(scene)
    assert done.code == 0


@pytest.mark.git
def test_pr_28_a_pull_request_into_a_branch_that_does_not_hold_the_baseline(scene: s.Scene) -> None:
    r = scene.runner
    r.branch("release-9", {"README.md": "a release branch\n"})
    r.branch("fix-on-release", {"agent/tools.py": "# a fix\n"}, base="release-9")
    scene.backend.baseline["sha"] = advance_main(scene, {"NOTES.md": "main went on after the release was cut\n"})
    r.pull_request("fix-on-release", base_ref="release-9")
    done = scene.run()
    is_note(done, "baseline_not_on_branch")
    nothing_planned(scene)


# ---------------------------------------------------------------- PR.30

@pytest.mark.git
@pytest.mark.parametrize(("back", "said"), [(1, "1 commit"), (2, "2 commits")])
def test_pr_30_a_baseline_behind_the_merge_base_runs_and_the_summary_says_how_far(scene: s.Scene, back: int, said: str) -> None:
    r = scene.runner
    scene.backend.baseline["sha"] = s.git(r.ws, "rev-parse", f"{r.main}~{back}")
    assert s.git(r.ws, "rev-list", "--count", f"{scene.backend.baseline['sha']}..{r.main}") == str(back)
    done = scene.run()
    assert len(scene.started) == 1 and final(done)["description"].startswith("worse: ")
    assert t.BASELINE_BEHIND.replace("{n commits}", said) in done.summary


@pytest.mark.git
def test_pr_30_when_the_baseline_is_the_merge_base_the_line_is_absent(scene: s.Scene) -> None:
    done = scene.run()
    assert len(scene.started) == 1
    assert "what changed in them is counted here too" not in done.summary and "The baseline ran" not in done.summary


# ---------------------------------------------------------------- PR.31

@pytest.mark.parametrize("seeds", [False, None, "unknown", 0])
def test_pr_31_when_prove_does_not_say_the_seeds_match_the_status_is_not_paired(scene: s.Scene, seeds: Any) -> None:
    scene.backend.prove = b.diff("worse", seeds_match=seeds)
    done = scene.run()
    is_note(done, "not_paired")
    for line in descriptions(done):
        assert t.verdict_words_in(line) == [], f"a verdict word on a commit whose sides were not the same conversations: {line}"
    assert done.code == 0
    assert "worse" not in done.summary.split(t.PARTS[0])[0].lower(), "the summary's first block gives the verdict"


def test_pr_31_when_it_says_they_match_the_verdict_is_posted_and_the_summary_says_so(scene: s.Scene) -> None:
    done = scene.run()
    assert final(done)["description"].startswith("worse: ")
    assert t.SAME_CONVERSATIONS.format(n=72) in done.summary


# ---------------------------------------------------------------- PR.32

@pytest.mark.git
def test_pr_32_a_pull_request_that_edits_the_setup_file_gets_setup_changed_and_no_plan(scene: s.Scene) -> None:
    r = scene.runner
    r.branch("raise-replicates", {"poisson.toml": (r.ws / "poisson.toml").read_text(encoding="utf-8").replace("replicates = 3", "replicates = 9")})
    r.pull_request("raise-replicates")
    done = scene.run()
    is_note(done, "setup_changed")
    nothing_planned(scene)
    assert done.code == 0


def declaring(setup: str, files: dict[str, list[str]]) -> str:
    """The setup's text with `files = [...]` on the `[[scenarios]]` tables named, each table kept
    as it is."""
    for scenario, patterns in files.items():
        table = f'[[scenarios]]\nid = "{scenario}"\n'
        assert setup.count(table) == 1, f"the fixture's setup has no one table for {scenario}"
        setup = setup.replace(table, table + f"files = {json.dumps(patterns)}\n", 1)
    return setup


@pytest.mark.git
def test_pr_32_a_pull_request_that_edits_a_declared_scenario_file_gets_setup_changed(scene: s.Scene) -> None:
    """On `main`, the setup's `[[scenarios]]` tables stay as they are. `refund-simple` carries
    `files = ["scenarios/refunds.toml"]` and `order-status` carries
    `files = ["scenarios/orders.toml"]`; `scenarios/unlisted.toml` is matched by no pattern. A pull
    request editing `scenarios/orders.toml` gets `setup_changed` and no plan. One editing
    `scenarios/unlisted.toml` and `agent/tools.py` is planned and started. Nothing is written under
    a `[scenarios]` table: a `[scenarios] files` list cannot stand in one TOML file beside the
    `[[scenarios]]` tables."""
    r = scene.runner
    before = (r.ws / "poisson.toml").read_text(encoding="utf-8")
    setup = declaring(before, {"refund-simple": ["scenarios/refunds.toml"], "order-status": ["scenarios/orders.toml"]})
    rows = tomllib.loads(setup)["scenarios"]
    assert isinstance(rows, list) and [row["id"] for row in rows] == ALL, "the setup's scenarios are not its tables, as they were"
    assert {row["id"]: row["files"] for row in rows if "files" in row} == {"refund-simple": ["scenarios/refunds.toml"],
                                                                         "order-status": ["scenarios/orders.toml"]}
    assert "[scenarios]\n" not in setup and setup.count("[[scenarios]]") == before.count("[[scenarios]]")
    advance_main(scene, {"poisson.toml": setup, "scenarios/refunds.toml": 'id = "refund-simple"\n', "scenarios/orders.toml": 'id = "order-status"\n',
                         "scenarios/unlisted.toml": 'id = "never-listed"\n'})
    scene.backend.baseline["sha"] = r.main
    r.branch("new-scenario", {"scenarios/orders.toml": 'id = "order-status"\npersona = "in a hurry"\n'})
    r.pull_request("new-scenario")
    done = scene.run()
    is_note(done, "setup_changed")
    nothing_planned(scene)
    r.branch("other-file", {"scenarios/unlisted.toml": 'id = "never-listed"\n# edited\n', "agent/tools.py": "# changed\n"})
    r.pull_request("other-file")
    scene.backend.ending["commit_sha"] = r.head
    done = scene.run()
    assert t.note("setup_changed") not in descriptions(done) and len(scene.started) == 1, "a file the setup does not declare stopped the check"


@pytest.mark.git
def test_pr_32_a_setup_file_changed_on_main_since_the_branch_was_cut_is_not_the_pull_requests_edit(scene: s.Scene) -> None:
    r = scene.runner
    advance_main(scene, {"poisson.toml": (r.ws / "poisson.toml").read_text(encoding="utf-8") + "\n# a comment added on main\n"})
    r.pull_request(s.BRANCH)
    done = scene.run()
    assert t.note("setup_changed") not in descriptions(done), "the diff was taken from the base branch's tip, not the merge base"


# ---------------------------------------------------------------- PR.33

def covered(body: dict[str, Any]) -> list[str]:
    """The scenarios a plan's request covers: the ones it names, or every one when it names none."""
    return sorted(body["scenarios"]) if body.get("scenarios") is not None else sorted(ALL)


@pytest.mark.parametrize("outcomes", [s.REACHED_3, {name: "not_seen" for name in ALL}, {name: "reached" for name in ALL}])
def test_pr_33_an_answer_that_is_not_whole_plans_every_scenario(scene: s.Scene, outcomes: dict[str, str]) -> None:
    scene.lay(outcomes, whole=False)
    done = scene.run()
    assert len(scene.planned) == 1 and covered(scene.planned[0]) == sorted(ALL), scene.planned
    assert len(scene.started) == 1 and "not run" not in final(done)["description"]


@pytest.mark.parametrize("outcomes", [
    s.REACHED_3,
    {name: ("unknown" if i in (1, 6) else "not_seen") for i, name in enumerate(ALL)},
    {name: ("reached" if i == 7 else "unknown" if i == 0 else "not_seen") for i, name in enumerate(ALL)},
    {name: "reached" for name in ALL},
])
def test_pr_33_a_whole_answer_plans_exactly_the_scenarios_reached_or_not_known(scene: s.Scene, outcomes: dict[str, str]) -> None:
    scene.lay(outcomes)
    done = scene.run()
    wanted = sorted(name for name, outcome in outcomes.items() if outcome in ("reached", "unknown"))
    assert len(scene.planned) == 1 and scene.planned[0].get("scenarios") is not None
    assert sorted(scene.planned[0]["scenarios"]) == wanted
    left = len(ALL) - len(wanted)
    assert final(done)["description"].endswith(f"; {left} not run") is bool(left)


@pytest.mark.parametrize("how", [{"outcomes": {name: "not_seen" for name in ALL}}, {"outcomes": {name: "not_seen" for name in ALL}, "changes": False}])
def test_pr_33_a_whole_answer_that_reaches_none_plans_nothing_and_is_green(scene: s.Scene, how: dict[str, Any]) -> None:
    scene.lay(how["outcomes"], changes=how.get("changes", True))
    done = scene.run()
    status = final(done)
    assert (status["state"], status["description"]) == ("success", t.none_seen(312, "2026-11-03", "2026-11-15")), done.out[-800:]
    nothing_planned(scene)
    assert done.code == 0 and [one["state"] for one in done.statuses] == ["pending", "success"]


def test_pr_33_the_question_is_asked_once_before_any_plan(scene: s.Scene) -> None:
    scene.run()
    asked = scene.backend.asked
    assert asked.count("O19") == 1 and asked.index("O19") < asked.index("O20")


# ---------------------------------------------------------------- PR.34

@pytest.mark.parametrize(("outcomes", "whole"), [(s.REACHED_3, True), ({name: "not_seen" for name in ALL}, True), (s.REACHED_3, False)])
def test_pr_34_with_all_every_scenario_is_planned_and_the_question_is_still_asked(scenes: Any, outcomes: dict[str, str], whole: bool) -> None:
    scene = scenes(workflow=s.workflow_text(scenarios="all"))
    scene.lay(outcomes, whole=whole)
    done = scene.run()
    assert scene.backend.asked.count("O19") == 1
    assert len(scene.planned) == 1 and covered(scene.planned[0]) == sorted(ALL)
    assert "not run" not in final(done)["description"]
    assert t.note("reaches_none") not in descriptions(done) and not any("no scenario was seen" in one for one in descriptions(done))


def test_pr_34_all_is_read_from_the_base_branchs_copy_not_the_process(scene: s.Scene) -> None:
    done = scene.run(env={"POISSON_SCENARIOS": "all"})
    assert sorted(scene.planned[0]["scenarios"]) == sorted(ALL[:3])
    assert final(done)["description"].endswith("; 5 not run")


# ---------------------------------------------------------------- PR.35

@pytest.mark.parametrize("how", ["pull_request", "dispatch", "not_whole", "all"])
def test_pr_35_the_plan_is_a_comparison_of_the_working_tree_on_this_machine_under_the_files_cap(scenes: Any, how: str) -> None:
    scene = scenes(workflow=s.workflow_text(scenarios="all", cap="1.75") if how == "all" else s.workflow_text(cap="1.75"))
    if how == "dispatch":
        scene.runner.dispatch("check", pr=7)
    if how == "not_whole":
        scene.lay(s.REACHED_3, whole=False)
    scene.run()
    assert len(scene.planned) == 1
    body = scene.planned[0]
    assert body["kind"] == "compare"
    assert body["arm"]["kind"] == "working_tree" and not body["arm"].get("ref") and not body["arm"].get("model")
    assert body["where"] == "this_machine"
    assert body["cap_usd"] == "1.75"
    assert set(body) <= {"kind", "arm", "scenarios", "all", "where", "cap_usd", "from_node"} and body.get("from_node") is None
    # Where it names no scenario it asks for every one, so one its baseline never ran is not left out.
    assert body.get("all") is (True if body.get("scenarios") is None else None)
    assert scene.backend.of("O23") == []


def test_pr_35_every_call_to_the_server_is_the_action_clients(scene: s.Scene) -> None:
    scene.run()
    assert scene.backend.clients() == {"action"}
    for seen in scene.backend.of("O8", "O20", "O24"):
        assert seen.headers.get("idempotency-key"), f"{seen.call.id} carried no Idempotency-Key"
        assert seen.headers.get("x-poisson-install")
    assert all(seen.headers.get("authorization") == f"Bearer {scene.backend.token}" for seen in scene.backend.requests if seen.call and seen.call.token)


# ---------------------------------------------------------------- PR.43

def link(scene: s.Scene) -> str:
    r = scene.runner
    return f"{s.SERVER_URL}/{s.REPOSITORY}/actions/runs/{r.run_id}/attempts/{r.attempt}"


def test_pr_43_the_context_and_the_link(scene: s.Scene) -> None:
    done = scene.run()
    assert {one["context"] for one in done.statuses} == {"poisson / cs-agents"}
    assert {one["target_url"] for one in done.statuses} == {link(scene)}


def test_pr_43_the_link_is_built_from_the_environment_and_names_the_attempt(scene: s.Scene) -> None:
    scene.runner.attempt = 3
    scene.github.run["run_attempt"] = 3
    done = scene.run(env={"GITHUB_SERVER_URL": "https://git.acme.example"})
    assert {one["target_url"] for one in done.statuses} == {f"https://git.acme.example/{s.REPOSITORY}/actions/runs/{scene.runner.run_id}/attempts/3"}


@pytest.mark.parametrize("how", ["verdict", "no_baseline", "wrong_commit", "reaches_none"])
def test_pr_43_the_link_is_never_localhost_or_a_poisson_host(scene: s.Scene, how: str) -> None:
    if how == "no_baseline":
        scene.backend.baseline = None
    elif how == "wrong_commit":
        scene.runner.checkout(scene.runner.main)
    elif how == "reaches_none":
        scene.lay({name: "not_seen" for name in ALL})
    done = scene.run()
    assert done.statuses
    for one in done.statuses:
        url = one["target_url"]
        assert url == link(scene)
        assert not re.search(r"localhost|127\.0\.0\.1|\[::1\]|poisson", url, re.I), url
        assert str(scene.backend.host) not in url and "/runs/" + str(scene.runner.run_id) in url


def test_pr_43_a_baselines_context(scene: s.Scene) -> None:
    scene.runner.dispatch("baseline")
    done = scene.run()
    assert {one["context"] for one in done.statuses} == {"poisson / cs-agents / baseline"}
    assert {one["sha"] for one in done.statuses} == {scene.runner.main}
    assert {one["target_url"] for one in done.statuses} == {link(scene)}


def test_pr_43_the_context_takes_the_systems_slug_from_its_setup_file(scene: s.Scene) -> None:
    r = scene.runner
    advance_main(scene, {"poisson.toml": (r.ws / "poisson.toml").read_text(encoding="utf-8").replace('name = "cs-agents"', 'name = "returns-desk"')})
    scene.backend.baseline.update(sha=r.main, name="returns-desk-base-7")
    r.branch("on-returns", {"agent/tools.py": "# changed\n"})
    r.pull_request("on-returns")
    done = scene.run()
    assert {one["context"] for one in done.statuses} == {"poisson / returns-desk"}


# ---------------------------------------------------------------- PR.44

@pytest.mark.parametrize("word", [w for w in t.VERDICT_WORDS if w != "too small to tell"])
def test_pr_44_failure_only_when_proves_check_says_it_did_not_pass(scene: s.Scene, word: str) -> None:
    scene.verdict(word, False)
    done = scene.run()
    assert final(done)["state"] == "failure" and final(done)["description"].startswith(word + ": ")
    assert done.code == 0


@pytest.mark.parametrize("word", [w for w in t.VERDICT_WORDS if w != "too small to tell"])
def test_pr_44_success_when_proves_check_passes_whatever_the_word(scene: s.Scene, word: str) -> None:
    """`worse` under a repo whose `fail_on` does not name it is green: the lab compares nothing."""
    scene.verdict(word, True)
    done = scene.run()
    assert final(done)["state"] == "success" and final(done)["description"].startswith(word + ": ")


def test_pr_44_too_small_to_tell_is_pending_even_when_the_check_passes(scene: s.Scene) -> None:
    scene.verdict("too small to tell", True)
    done = scene.run()
    assert final(done)["state"] == "pending"
    assert final(done)["description"] == "too small to tell: 3 scenarios; catches 16.9 pts 4 times in 5; 5 not run"
    assert done.code == 0


def test_pr_44_a_verdict_with_no_check_document_is_pending(scene: s.Scene) -> None:
    scene.verdict("higher", None)
    done = scene.run()
    assert final(done)["state"] == "pending" and final(done)["description"].startswith("higher: ")


def test_pr_44_the_state_is_proves_passed_and_not_the_labs_reading_of_the_word(scene: s.Scene) -> None:
    """A check document that says `passed: true` beside the word `worse`, and one that says
    `passed: false` beside `safer`: the state follows `passed` in both."""
    scene.verdict("worse", True)
    assert final(scene.run())["state"] == "success"
    scene.verdict("safer", False)
    scene.runner.attempt = 2
    scene.github.run["run_attempt"] = 2
    scene.backend.plans.clear(), scene.backend.jobs.clear(), scene.backend.keys_seen.clear()
    assert final(scene.run())["state"] == "failure"


REFUSALS = {
    "no_baseline": lambda sc: setattr(sc.backend, "baseline", None),
    "baseline_not_on_branch": lambda sc: sc.backend.baseline.update(sha=None),
    "no_estimate": lambda sc: setattr(sc.backend, "estimate", None),
    "over_cap": lambda sc: setattr(sc.backend, "estimate", "2.01"),
    "over_month_cap": lambda sc: sc.backend.jobs_before.extend(s.month_job("19.90", n=i, at=s.this_month(i)) for i in (1, 2)),
    "fork": lambda sc: sc.runner.pull_request(s.BRANCH, fork=True),
    "not_paired": lambda sc: setattr(sc.backend, "prove", b.diff("worse", seeds_match=False)),
    "no_key": lambda sc: setattr(sc.backend, "keys", [{"name": s.KEY_NAME, "needed_for": "model", "found": False, "where": None}]),
    "hosted_runner": lambda sc: setattr(sc.runner, "runner_environment", "github-hosted"),
    "stopped_cap": lambda sc: (setattr(sc.backend, "statuses", ["stopped"]),
                               sc.backend.ending.update(stop_reason="cap", progress={"episodes_done": 41, "spent_usd": "2.00"})),
}
SLOTS = {"over_cap": dict(estimate="2.01", cap="2.00"), "over_month_cap": dict(estimate="0.61", left="0.20", month_cap="40.00"),
         "no_key": dict(variable=s.KEY_NAME), "stopped_cap": dict(done=41, conversations=72, spent="2.00", cap="2.00")}


@pytest.mark.parametrize("reason", sorted(REFUSALS))
def test_pr_44_no_reason_of_4_3_is_ever_failure_and_all_but_reaches_none_are_pending(scene: s.Scene, reason: str) -> None:
    REFUSALS[reason](scene)
    done = scene.run()
    status = is_note(done, reason, **SLOTS.get(reason, {}))
    assert status["state"] == "pending"
    if reason == "over_month_cap":      # the figures are in the log and the summary, not the line
        figures = [t.money(SLOTS[reason][k]) for k in ("estimate", "left", "month_cap")]
        for text in (done.out, done.summary):
            assert any(all(f in line for f in figures) for line in text.splitlines()), f"{figures} not on one line:\n{text[-1500:]}"
    assert [one["state"] for one in done.statuses if one["state"] in ("failure", "success")] == []
    assert done.code == 0


def test_pr_44_the_check_is_read_once_after_the_job_and_not_worked_out(scene: s.Scene) -> None:
    scene.run()
    asked = scene.backend.asked
    assert asked.count("O35") >= 1 and asked.index("O35") > asked.index("O24")


# ---------------------------------------------------------------- PR.45

@pytest.mark.parametrize("how", ["verdict", "no_baseline", "wrong_commit", "reaches_none", "baseline"])
def test_pr_45_the_body_of_every_status_call_has_exactly_the_four_keys(scene: s.Scene, how: str) -> None:
    if how == "no_baseline":
        scene.backend.baseline = None
    elif how == "wrong_commit":
        scene.runner.checkout(scene.runner.main)
    elif how == "reaches_none":
        scene.lay({name: "not_seen" for name in ALL})
    elif how == "baseline":
        scene.runner.dispatch("baseline")
    scene.run()
    posts = scene.github.calls("status")
    assert posts
    for post in posts:
        assert isinstance(post["body"], dict) and sorted(post["body"]) == ["context", "description", "state", "target_url"], post["body"]
        assert all(isinstance(value, str) for value in post["body"].values())
        assert post["body"]["state"] in t.STATES and len(post["body"]["description"]) <= t.LIMIT
        assert post["headers"]["authorization"] == f"Bearer {s.TOKEN}"


# ---------------------------------------------------------------- PR.46

def test_pr_46_over_a_check_that_runs_to_a_verdict_starting_running_then_one_final_status(scene: s.Scene) -> None:
    done = scene.run()
    assert descriptions(done) == [t.note("starting"), t.note("running", conversations=72, scenarios=3, cap="2.00"),
                                  "worse: 1 of 3 scenarios (refund-simple 23 → 13 of 24); 5 not run"]
    assert [one["state"] for one in done.statuses] == ["pending", "pending", "failure"]
    assert len({(one["context"], one["sha"]) for one in done.statuses}) == 1
    assert len(scene.github.calls("status")) == 3


def test_pr_46_running_is_posted_before_the_plan_is_started(scene: s.Scene) -> None:
    order: list[str] = []
    scene.github.on_status = lambda seen: order.append(f"{seen['body']['description']}|started={len(scene.backend.of('O24'))}|planned={len(scene.backend.of('O20'))}")
    scene.run()
    assert order[0].startswith(t.note("starting")) and order[0].endswith("started=0|planned=0")
    assert order[1].endswith("started=0|planned=1"), order
    assert order[2].endswith("started=1|planned=1")


def test_pr_46_the_final_status_comes_after_the_result_is_read(scene: s.Scene) -> None:
    seen_at: list[int] = []
    scene.github.on_status = lambda seen: seen_at.append(len(scene.backend.requests))
    scene.run()
    asked = scene.backend.asked
    assert asked.index("O33") < seen_at[-1] and asked.index("O35") < seen_at[-1]


# ---------------------------------------------------------------- PR.47

def test_pr_47_a_status_call_that_fails_twice_succeeds_on_the_third(scene: s.Scene) -> None:
    scene.github.fail_statuses = 2
    done = scene.run()
    posts = scene.github.calls("status")
    assert [post["status"] for post in posts[:3]] == [500, 500, 201]
    assert posts[0]["body"] == posts[1]["body"] == posts[2]["body"]
    assert 1.5 <= posts[1]["at"] - posts[0]["at"] <= 4.0 and 1.5 <= posts[2]["at"] - posts[1]["at"] <= 4.0, "the tries are not 2 seconds apart"
    assert descriptions(done)[0] == t.note("starting") and final(done)["description"].startswith("worse: ") and done.code == 0


def test_pr_47_failed_three_times_the_command_exits_1_and_the_summary_says_so_first(scene: s.Scene) -> None:
    def after_running(seen: dict[str, Any]) -> None:
        if seen["body"]["description"].startswith("simulating "):
            scene.github.fail_statuses = 99

    scene.github.on_status = after_running
    done = scene.run()
    posts = scene.github.calls("status")
    assert [post["status"] for post in posts] == [201, 201, 500, 500, 500], "the final status was not tried three times and no more"
    assert done.code == 1
    first = next(line for line in done.summary.splitlines() if line.strip())
    assert re.search(r"status", first) and re.search(r"could not be posted", first), f"the summary's first line: {first!r}"
    assert len(scene.started) == 1


# ---------------------------------------------------------------- PR.48

def test_pr_48_exit_0_for_worse(scene: s.Scene) -> None:
    done = scene.run()
    assert final(done)["state"] == "failure" and done.code == 0


@pytest.mark.parametrize("how", ["no_baseline", "over_cap", "fork", "not_paired", "reaches_none", "too_small"])
def test_pr_48_exit_0_for_pending_endings_and_reaches_none(scene: s.Scene, how: str) -> None:
    if how == "reaches_none":
        scene.lay({name: "not_seen" for name in ALL})
    elif how == "too_small":
        scene.verdict("too small to tell", True)
    else:
        REFUSALS[how](scene)
    done = scene.run()
    assert final(done)["state"] in ("pending", "success") and done.code == 0, done.out


@pytest.mark.parametrize("how", ["wrong_commit", "failed_job", "downstream_refused", "server_error"])
def test_pr_48_exit_1_for_error(scene: s.Scene, how: str) -> None:
    sentence = None
    if how == "wrong_commit":
        scene.runner.checkout(scene.runner.main)
        sentence = t.WRONG_COMMIT
    elif how == "failed_job":
        scene.backend.statuses = ["failed"]
        scene.backend.ending["log"] = ["Queued.", "Prove's sweep stopped with an error. Its error line: error: the target could not be loaded"]
    elif how == "downstream_refused":
        sentence = "This checkout is a partial clone, so what changed could not be read. Fetch the full history."
        scene.backend.refuse_downstream = (409, "refused", "partial_clone", sentence, None)
    else:
        sentence = "poisson-prove was not found on this machine."
        scene.backend.fail["O20"] = (503, "unavailable", "prove_missing", sentence, None)
    done = scene.run()
    status = final(done)
    assert status["state"] == "error" and status["description"].startswith(t.DID_NOT_FINISH)
    if sentence:
        assert status["description"] == (t.DID_NOT_FINISH + sentence)[:t.LIMIT]
    else:
        assert status["description"] == t.NO_LOG_SENTENCE
    assert done.code == 1
    assert t.verdict_words_in(status["description"]) == []


def test_pr_48_a_plan_that_is_not_ready_is_an_error_with_the_plans_sentence(scene: s.Scene) -> None:
    sentence = "Prove cannot run chosen scenarios yet: it has no scenario filter. Plan with no scenarios to run every one."
    scene.backend.not_ready = {"reason": "no_scenario_filter", "sentence": sentence}
    done = scene.run()
    assert final(done)["state"] == "error" and final(done)["description"] == (t.DID_NOT_FINISH + sentence)[:t.LIMIT]
    nothing_started(scene)
    assert done.code == 1


@pytest.mark.parametrize("length", [124, 125, 126, 300])
def test_pr_38_a_sentence_too_long_for_the_status_is_cut_at_140_with_nothing_appended(scene: s.Scene, length: int) -> None:
    """The sentence is verbatim and fixed, cut at 140 with nothing appended."""
    sentence = ("This checkout could not be read by the change library for a reason that takes a long sentence to say. " * 4)[:length - 1] + "."
    scene.backend.refuse_downstream = (409, "refused", "repo_error", sentence, None)
    done = scene.run()
    status = final(done)
    assert status["state"] == "error" and status["description"] == (t.DID_NOT_FINISH + sentence)[:t.LIMIT]
    assert len(status["description"]) == min(t.LIMIT, len(t.DID_NOT_FINISH) + length)


@pytest.mark.parametrize(("reason", "slots", "lay"), [
    ("running", dict(conversations=99_984, scenarios=4_166, cap="999999.99"), "big"),
    ("no_key", dict(variable="A_MODEL_KEY_VARIABLE_WITH_A_NAME_OF_SIXTY_CHARACTERS_IN_ALL_"), "key"),
])
def test_pr_38_a_slotted_line_with_the_largest_figures_is_within_140(scenes: Any, reason: str, slots: dict[str, Any], lay: str) -> None:
    scene = scenes(workflow=s.workflow_text(cap="999999.99", month="999999.99", scenarios="all"))
    if lay == "big":
        scene.backend.scenarios = [f"scenario-{i:04d}" for i in range(4_166)]
        scene.backend.estimate = "999999.99"
        scene.verdict("worse", False, scenarios=scene.backend.scenarios[:3])
    else:
        scene.backend.keys = [{"name": slots["variable"], "needed_for": "model", "found": False, "where": None}]
    done = scene.run(timeout=180)
    wanted = t.note(reason, **slots)
    assert wanted in descriptions(done), descriptions(done)
    assert all(len(line) <= t.LIMIT and "\n" not in line for line in descriptions(done))


def test_pr_48_exit_2_for_a_refusal_to_run(scene: s.Scene) -> None:
    scene.github.run["status"] = "completed"
    assert scene.run().code == 2


# ---------------------------------------------------------------- PR.49

@pytest.mark.parametrize("how", ["verdict", "no_baseline", "wrong_commit", "reaches_none", "fork", "baseline"])
def test_pr_49_github_receives_no_call_but_the_three(scene: s.Scene, how: str) -> None:
    if how == "no_baseline":
        scene.backend.baseline = None
    elif how == "wrong_commit":
        scene.runner.checkout(scene.runner.main)
    elif how == "reaches_none":
        scene.lay({name: "not_seen" for name in ALL})
    elif how == "fork":
        scene.runner.pull_request(s.BRANCH, fork=True)
    elif how == "baseline":
        scene.runner.dispatch("baseline")
    scene.run()
    assert scene.github.other() == []
    assert {r["call"] for r in scene.github.requests} == {"run", "status"}, "a pull request was asked for outside a hand-started check"
    assert all(r["method"] == ("POST" if r["call"] == "status" else "GET") for r in scene.github.requests)
    assert set(scene.runner.hosts()) <= LOOPBACK


def test_pr_49_the_pull_request_is_asked_for_only_by_a_hand_started_check(scene: s.Scene) -> None:
    scene.runner.dispatch("check", pr=7)
    scene.run()
    pulls = scene.github.calls("pull")
    assert len(pulls) >= 1 and pulls[0]["path"] == f"/repos/{s.REPOSITORY}/pulls/7"
    assert pulls[0]["headers"]["authorization"] == f"Bearer {s.TOKEN}"
    assert scene.github.other() == []


def test_pr_49_the_api_address_is_used_whole_with_its_path(scenes: Any) -> None:
    scene = scenes(prefix="/api/v3")
    done = scene.run()
    assert final(done)["description"].startswith("worse: ")
    assert scene.github.other() == [] and all(r["path"].startswith("/api/v3/repos/") for r in scene.github.requests)


def test_pr_49_the_pull_requests_files_are_read_from_git_not_from_github(scene: s.Scene) -> None:
    scene.run()
    assert not [r for r in scene.github.requests if "/files" in r["path"] or "/compare/" in r["path"] or "/commits" in r["path"]]
    verbs = {s.git_verb(argv) for argv in scene.runner.git_ran()}
    assert {"merge-base", "diff", "rev-parse", "status", "show"} <= verbs and verbs <= set(s.GIT_READS), verbs
