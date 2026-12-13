"""The arms other than the plain run: `ref`, `local` and `replay`, and where a run goes.
F11.10 to F11.17.

`ref` is tested on real git in the served checkout: the lab may export a commit into the job's
own folder and may never change the person's folder to run old code.
"""

from __future__ import annotations

import re
import sys
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system
from f0_support import digests
from f11_hosts import LocalServer
from f11_world import GIT_ALLOWED, within

ONE = ["order-status"]
UNTRACKED_LINE = "This runs the files git holds at that commit. Files git does not track are not in it."
REPLAY_LINE = "It replays recorded replies: no key is used and no model is called."
OLD_PROMPT = system.PROMPT
NEW_PROMPT = "You are the support agent, as changed in the working tree."
SKIP = ("/.git/", "/.poisson/", "/prove-runs/")


def state_of(world: Any) -> dict:
    """Everything of the person's checkout a job may not move."""
    return {"status": world.git("status", "--porcelain"), "head": world.git("rev-parse", "HEAD"),
            "branch": world.git("rev-parse", "--abbrev-ref", "HEAD"), "refs": world.git("for-each-ref"),
            "stash": world.git("stash", "list"), "worktrees": world.git("worktree", "list"), "files": digests(world.folder, skip=SKIP)}


def changed_tree(world: Any) -> str:
    """Leave the working tree ahead of its last commit: a changed prompt, a changed cap in the
    setup file, and an untracked data file. Returns the commit the checkout still stands on."""
    old = world.git("rev-parse", "HEAD")
    world.relay(commit=False, cap=7.5, app={"prompt": NEW_PROMPT})
    (world.folder / "local-data.txt").write_text("a file git does not hold\n", encoding="utf-8")
    return old


def prompts(world: Any, since: int = 0) -> set[str]:
    return {g.json["messages"][0]["content"] for g in world.provider.got[since:]}


# ---------------------------------------------------------------- F11.10, F11.17

@pytest.mark.server
def test_f11_10_no_arm_kind_is_answered_arm_not_here(world: Any) -> None:
    """F11.10: `arm_not_here` is answered for none of the five kinds; an unknown kind is still
    `bad_request`, `unknown_arm`, and makes no plan."""
    world.baseline(scenarios=ONE)
    for arm in ({"kind": "working_tree"}, {"kind": "model", "model": system.CUSTOMER_MODEL}, {"kind": "ref", "ref": "HEAD"},
                {"kind": "local", "model": "llama3.2:latest"}, {"kind": "replay"}):
        plan = world.planned(kind="compare", arm=arm, scenarios=ONE)
        assert plan["arm"]["kind"] == arm["kind"]
        assert plan["not_ready"] is None or plan["not_ready"]["reason"] != "arm_not_here", (arm, plan["not_ready"])
    before = world.api.items(f"/systems/{world.sys}/plans")
    world.plan(kind="compare", arm={"kind": "sideways"}).must_be_error(400, "bad_request", "unknown_arm")
    assert world.api.items(f"/systems/{world.sys}/plans") == before


@pytest.mark.server
def test_f11_17_own_cloud_is_still_not_here_and_hosted_is_still_the_clouds(world: Any) -> None:
    """F11.17 (LT3): `own_cloud` is planned not ready, `where_not_here`; `hosted` and `cheapest`
    answer 402 and make no plan."""
    plan = world.planned(kind="baseline", where="own_cloud")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "where_not_here"
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    before = world.api.items(f"/systems/{world.sys}/plans")
    for where in ("hosted", "cheapest"):
        reply = world.plan(kind="baseline", where=where)
        assert reply.status == 402 and reply.json["cloud_feature"] is True, reply.raw
    assert world.api.items(f"/systems/{world.sys}/plans") == before


# ---------------------------------------------------------------- F11.11 to F11.14: `ref`

@pytest.mark.git
def test_f11_11_a_ref_plan_carries_the_ref_as_given_and_the_full_commit(world: Any) -> None:
    """F11.11, F11.14: a `ref` plan carries the ref as given and the full commit it resolved
    to, and the line that says what is not in it. A ref that does not resolve is not ready,
    `unknown_ref`."""
    world.baseline(scenarios=ONE)
    head = world.git("rev-parse", "HEAD")
    for given in ("main", "HEAD", head[:9]):
        plan = world.planned(kind="compare", arm={"kind": "ref", "ref": given}, scenarios=ONE)
        assert plan["ready"] is True, plan["not_ready"]
        assert (plan["arm"]["ref"], plan["arm"]["commit"]) == (given, head)
        assert fmt.holds(plan, UNTRACKED_LINE), "the plan does not say that untracked files are left out"
    missing = world.planned(kind="compare", arm={"kind": "ref", "ref": "no-such-branch"}, scenarios=ONE)
    assert missing["ready"] is False and missing["not_ready"]["reason"] == "unknown_ref"
    assert missing["arm"]["ref"] == "no-such-branch"
    world.start(missing["name"]).must_be_error(409, "refused", "not_ready")


@pytest.mark.git
def test_f11_11_with_no_checkout_a_ref_plan_is_not_ready(worlds: Any) -> None:
    """F11.11: with no git checkout the plan is not ready, `not_a_checkout`."""
    world = worlds(checkout=False)
    world.baseline(scenarios=ONE)
    plan = world.planned(kind="compare", arm={"kind": "ref", "ref": "main"}, scenarios=ONE)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_a_checkout"


@pytest.mark.git
def test_f11_13_the_ref_arm_runs_the_exported_commit_from_the_jobs_own_folder(world: Any) -> None:
    """F11.13, F11.14, F11.54: the export is made with `git archive`, holds exactly the files
    git holds at that commit, lies inside the job's folder, and is gone when the job ends. The
    code run is the export's; the setup is the person's file as it stood when the job started;
    the run's `commit` is the exported commit with `dirty: false`. The only git subcommands run
    are the five a job may run."""
    world.baseline(scenarios=ONE)
    old = changed_tree(world)
    setup_now = system.digest(world.folder / "poisson.toml")
    held_at_commit = set(world.git("ls-tree", "-r", "--name-only", old).splitlines())
    log = world.watch_git()
    since = world.provider.count()
    world.seen_file.write_text("", encoding="utf-8")
    plan, job = world.compare(arm={"kind": "ref", "ref": "main"}, scenarios=ONE)
    assert job["status"] == "done", world.log(job["name"])
    assert prompts(world, since) == {OLD_PROMPT}, "the ref arm ran the working tree's code"
    export = world.job_folder(job["name"]) / "ref"
    noted = world.seen()
    assert noted and all(within(n["cwd"], export) for n in noted), "the sweep did not run in the export"
    files = {f for f in noted[0]["files"]}
    assert files == held_at_commit, (sorted(files ^ held_at_commit))
    assert "local-data.txt" not in files and ".env" not in files
    assert not export.exists(), "the export was left behind"
    spec_setup = world.job_folder(job["name"]) / "spec" / "rollout.py"
    assert str(export) in spec_setup.read_text(encoding="utf-8")
    arm_run = world.stored(world.prove_runs(job["name"])[-1])
    assert {r["meta"]["lab"]["setup_sha256"] for r in arm_run} == {setup_now}, "the setup is not the person's file as it stood"
    run = world.job_file(job["name"])["runs"][-1]
    assert (run["commit"]["sha"], run["commit"]["dirty"]) == (old, False)
    commands = world.git_commands(log)
    assert {c["verb"] for c in commands} <= set(GIT_ALLOWED), sorted({c["verb"] for c in commands})
    archives = [c for c in commands if c["verb"] == "archive"]
    assert len(archives) == 1 and old in archives[0]["argv"]
    for c in commands:
        assert c["verb"] != "status" or "--porcelain" in c["argv"], c["argv"]
        assert c["verb"] != "diff" or "--name-only" in c["argv"], c["argv"]
    assert world.git("worktree", "list").count("\n") == 0


@pytest.mark.git
@pytest.mark.parametrize("end", ("done", "stopped", "failed"))
def test_f11_12_a_ref_job_leaves_the_persons_folder_as_it_was(worlds: Any, end: str) -> None:
    """F11.12, F11.13: across a `ref` job, done, stopped and failed
    alike, `git status --porcelain`, HEAD, the branch, the refs, the stash and the worktrees of
    the person's folder are the same before and after, every file has the same bytes, and the
    export is gone.

    A paid job whose setup names a `[capture] instrument` stops when its first conversation
    called the agent's model and captured no step of the agent. So the stopped case's scenario
    input opens with a tool step, `tool lookup_order`, and the agent's step is captured."""
    slow = [{"id": "order-status", "input": "tool lookup_order; ask One; sleep 1500; ask Two"}] if end == "stopped" else None
    world = worlds(system_options={"scenarios": slow} if slow else None)
    world.baseline(scenarios=ONE)
    changed_tree(world)
    before = state_of(world)
    plan = world.planned(kind="compare", arm={"kind": "ref", "ref": "main"}, scenarios=ONE)
    if end == "failed":
        world.how(exit={"sweep": 3}, stderr="stopped  every rollout errored")
    since = world.provider.count()
    name = world.start(plan["name"]).must_be(202).json["name"]
    if end == "stopped":
        s.until(lambda: world.provider.count() > since)
        world.stop(name)
    job = world.wait(name)
    assert job["status"] == end, world.log(name)
    assert state_of(world) == before
    assert not (world.job_folder(name) / "ref").exists(), "the export was left behind"


# ---------------------------------------------------------------- F11.15: `local`

def _starts() -> list[str]:
    """Every program this process starts from now on, by its file's name."""
    seen: list[str] = []

    def hook(event: str, args: tuple) -> None:
        if event == "subprocess.Popen":
            seen.append(str(args[0]).rsplit("/", 1)[-1])

    sys.addaudithook(hook)
    return seen


@pytest.mark.unit
@pytest.mark.parametrize("why", ("unreachable", "unlisted"))
def test_f11_15_a_local_plan_with_no_such_model_is_not_ready_and_nothing_is_started(worlds: Any, why: str) -> None:
    """F11.15: a `local` plan with the model server unreachable or the model
    unlisted is not ready, `local_model_missing`, naming the model as data and the command that
    would pull it. The lab starts no model server and pulls nothing."""
    local = LocalServer("llama3.2:latest")
    port = local.port
    if why == "unreachable":
        local.close()
    try:
        world = worlds(environ={"OLLAMA_HOST": f"127.0.0.1:{port}"})
        world.baseline(scenarios=ONE)
        started = _starts()
        plan = world.planned(kind="compare", arm={"kind": "local", "model": "qwen-not-here:7b"}, scenarios=ONE)
        assert plan["ready"] is False and plan["not_ready"]["reason"] == "local_model_missing", plan["not_ready"]
        assert fmt.holds(plan["not_ready"], "qwen-not-here:7b") and fmt.holds(plan["not_ready"], "pull")
        assert not [name for name in started if name not in ("poisson-prove", "git")], started
        if why == "unlisted":
            assert local.models == ["llama3.2:latest"], "something was pulled"
            assert [g.route for g in local.got] == ["/api/tags"], "the local server's list was not asked once"
    finally:
        if why != "unreachable":
            local.close()


@pytest.mark.server
def test_f11_10_a_local_arm_runs_the_agent_on_the_local_server(worlds: Any) -> None:
    """F11.10: a `local` plan whose model the local server lists is ready and runs: the
    agent's calls go to the local server's loopback address, with no key of the person's; its
    rows are another model's, so they are not in the runs file (F11.20)."""
    local = LocalServer("llama3.2:latest")
    try:
        world = worlds(environ={"OLLAMA_HOST": f"127.0.0.1:{local.port}"})
        world.baseline(scenarios=ONE)
        since = world.provider.count()
        plan, job = world.compare(arm={"kind": "local", "model": "llama3.2:latest"}, scenarios=ONE)
        assert job["status"] == "done", world.log(job["name"])
        asked = [g for g in local.got if g.method == "POST"]
        assert len(asked) == 2 and {g.json["model"] for g in asked} == {"llama3.2:latest"}
        assert world.provider.count() == since, "the agent's calls went to the provider"
        for got in asked:
            for key in world.keys.values():
                assert key.encode() not in got.everything()
        assert plan["calls"]["model"] == "llama3.2:latest"
        assert sum(run.get("count", 1) for run in world.layer()["runs"]) == 2, "a local arm's rows are in the runs file"
    finally:
        local.close()


# ---------------------------------------------------------------- F11.16: `replay`

@pytest.mark.server
def test_f11_10_a_replay_arm_runs_from_a_recorded_jobs_tapes_at_no_cost(world: Any) -> None:
    """F11.10, F11.16: a `replay` plan covered by a recorded job's tapes is ready, lists
    no key as needed and says so; its job runs with no call leaving, on a spec that declares a
    rollout costs nothing, and its tally is `"0"`."""
    world.baseline(scenarios=ONE)
    _, recorded = world.compare(scenarios=ONE, record=True)
    assert recorded["status"] == "done" and len(world.tapes(recorded["name"])["new"]) == 2
    since = world.provider.count()
    plan = world.planned(kind="compare", arm={"kind": "replay"}, recording=recorded["name"], scenarios=ONE)
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["keys"] == [] or not [k for k in plan["keys"] if not k["found"]]
    assert plan["keys"] == [], "a replay lists a key as needed"
    assert (plan["arm"]["kind"], plan["arm"]["ref"]) == ("replay", None)
    assert fmt.holds(plan, REPLAY_LINE)
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "done", world.log(job["name"])
    assert world.provider.count() == since, "a replay called the provider"
    assert world.spec(job["name"])["cost"]["usd_per_rollout"] == 0
    assert job["progress"]["spent_usd"] in ("0", "0.0", "0.00") and world.ledger(job["name"]) == []
    report = world.file(job["name"], "replay.json")
    assert tuple(report) == fmt.REPLAY_KEYS and report["schema"] == fmt.REPLAY_SCHEMA
    assert (report["misses"], report["unconsumed"], report["judge_served"], report["unfaithful"]) == ([], [], False, 0)


@pytest.mark.server
def test_f11_16_tapes_that_do_not_cover_the_plan_are_no_recording(world: Any) -> None:
    """F11.16: a `replay` plan whose tapes do not cover it is not ready, `no_recording`, naming
    how many conversations have no tape."""
    world.baseline(scenarios=["order-status", "refund-simple"])
    _, recorded = world.compare(scenarios=ONE, record=True)
    plan = world.planned(kind="compare", arm={"kind": "replay"}, recording=recorded["name"], scenarios=["order-status", "refund-simple"])
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_recording", plan["not_ready"]
    assert re.search(r"\b2\b", plan["not_ready"]["sentence"]), plan["not_ready"]["sentence"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    none = world.planned(kind="compare", arm={"kind": "replay"}, scenarios=ONE)
    assert none["ready"] is False and none["not_ready"]["reason"] == "no_recording"
