"""PT.26 to PT.30: verifying a pin and the pins' list, through the server's loader.

O54 starts a `pin_check` job, whose O26 record carries `check`. The job runs `check` on the
working tree and on the exported commit, each in a child Python started in that folder; the
tests' stand-ins behind `check` reach those children through the environment, and write down
each conversation they ran and where.

Every test here is marked `wire`: the pin is recorded through the runs recorder at its seam, and
`check` replays it through the runs replayer at the pinned tests' seam, on the runs wire; each
test is red until the recorder and replayer are built. `check` names the setup for the replayer
as the `poisson.toml` of the folder it runs in, which
`test_pt_28_check_names_the_setup_of_the_folder_it_runs_in` holds.

`check` runs the conversation in a child of its own through the runs rollout,
`build_rollout(<folder>/poisson.toml, repo=<folder>)`, in the working tree and in the export
alike. Each conversation a check ran is the stand-in rollout's note (`world.checks_run()`, which
leaves out the pin job's trial); the setup also reaches that child's rollout.
"""

from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

import f17_support as f17
import f17_text as text
from f17_support import SCENARIO, SEED, sim

pytestmark = [pytest.mark.server, pytest.mark.recorder, pytest.mark.git, pytest.mark.wire]

PIN = "cs-agents-pin-1"


def copied(world: Any, **kw: Any) -> dict:
    """A pin made and copied into the developer's folder by its own copy command."""
    record = world.pinned(**kw)
    done = world.copy_in(record)
    assert done.returncode == 0, done.stderr
    world.hosts.clear()
    return record


def jobs_of(world: Any, kind: str = "pin_check") -> list[dict]:
    return [j for j in world.api.items("/jobs") if j["kind"] == kind]


def exports_left(world: Any, job: str) -> list[str]:
    """Any code of the developer's left under the job's folder."""
    return [f for f in f17.files_under(world.job_folder(job)) if f.endswith(".py") or f.endswith("poisson.toml")]


def worded(check: dict) -> str:
    return f17.answer_text(importlib.import_module(text.WORDS).pin_check(check))


# ---------------------------------------------------------------- PT.26

def test_pt_26_o54_from_the_mcp_client_is_not_allowed_before_the_body_is_read(world: Any) -> None:
    """PT.26: O54 from the `mcp` client answers `not_allowed` before the body is read."""
    copied(world)
    as_mcp = world.api.with_(client="mcp")
    as_mcp.post(f"/pins/{PIN}/verify", {}).must_be_error(403, "not_allowed")
    as_mcp.post(f"/pins/{PIN}/verify", body=b"{this is not JSON").must_be_error(403, "not_allowed")
    as_mcp.post(f"/pins/{PIN}/verify", {"no_such_field": 1}).must_be_error(403, "not_allowed")
    as_mcp.post("/pins/cs-agents-pin-99/verify", body=b"{nor is this").must_be_error(403, "not_allowed")
    assert jobs_of(world) == [] and world.checks_run() == [], "a check started for the MCP client"


def test_pt_26_from_cli_it_starts_a_pin_check_job_and_needs_no_plan(world: Any) -> None:
    """PT.26: from `cli` it starts a `pin_check` job and needs no plan."""
    copied(world)
    plans = world.api.items(f"/systems/{world.s}/plans")
    reply = world.verify(PIN)
    job = reply.must_be(202).json
    assert job["kind"] == "pin_check" and job["system"] == "cs-agents"
    done = world.wait(job["name"])
    assert done["status"] == "done", world.log(job["name"])
    assert world.api.items(f"/systems/{world.s}/plans") == plans, "verifying made a plan"
    assert set(done["check"]) == set(text.CHECK_KEYS), sorted(set(done["check"]) ^ set(text.CHECK_KEYS))
    assert done["check"]["pin"] == PIN and done["check"]["lead"] in text.LEADS
    world.verify("cs-agents-pin-99").must_be_error(404, "not_found")
    world.api.post(f"/pins/{PIN}/verify", {"path": "tests/poisson", "tolerance": 1}).must_be_error(400, "unknown_field")


def test_pt_26_the_chat_client_may_start_it_too(world: Any) -> None:
    copied(world)
    world.api.with_(client="chat").post(f"/pins/{PIN}/verify", {}).must_be(202)


# ---------------------------------------------------------------- PT.27

def test_pt_27_a_pin_not_at_dir_gives_the_not_found_line_and_runs_nothing(world: Any) -> None:
    """PT.27: a pin not at `DIR` gives the not-found line and runs nothing."""
    world.pinned()
    log = world.watch_git()
    job = world.verified(PIN)
    check = job["check"]
    assert job["status"] == "done" and check["lead"] is None and check["here"] is None and check["before"] is None
    assert check["not_run"] == {"reason": "not_there", "file": "tests/poisson"}, "not_run.file is the folder looked in"
    assert text.not_there(PIN) in worded(check)
    assert world.checks_run() == [], "a conversation ran"
    assert [c for c in world.git_commands(log) if c["verb"] == "archive"] == [], "the code before was exported"
    assert world.pin(PIN).json["verified"] is None


def test_pt_27_the_default_dir_is_the_to_it_was_made_for_and_path_names_another(world: Any) -> None:
    """It reads the pin at `DIR` (default: the `to` it was made for)."""
    plan, job = world.recorded()
    record = world.make(job["name"], to="spec/pinned").must_be(201).json
    assert world.copy_in(record).returncode == 0
    assert world.verified(record["name"])["check"]["not_run"] is None
    there = world.verified(record["name"], "tests/poisson")["check"]
    assert there["not_run"] == {"reason": "not_there", "file": "tests/poisson"}
    assert text.not_there(record["name"], "tests/poisson") in worded(there)
    assert world.verified(record["name"], "spec/pinned")["check"]["lead"] == "tells them apart"


@pytest.mark.parametrize("file", ["pin.json", "conversation.jsonl.gz", "before.json"])
def test_pt_27_a_repo_copy_differing_from_the_labs_names_the_file_and_runs_nothing(world: Any, file: str) -> None:
    """PT.27: a repo copy differing from the lab's copy names the file and runs nothing."""
    copied(world)
    path = world.folder / "tests/poisson/pinned" / PIN / file
    data = bytearray(path.read_bytes())
    data[len(data) // 2] ^= 0x01
    path.write_bytes(bytes(data))
    job = world.verified(PIN)
    check = job["check"]
    assert check["lead"] is None and check["not_run"]["reason"] == "differs", check
    assert check["not_run"]["file"].endswith(file), check["not_run"]
    assert file in worded(check)
    assert world.checks_run() == [], "check ran on a copy that differs from the lab's"


def test_pt_27_a_path_outside_the_systems_folder_is_refused(world: Any) -> None:
    copied(world)
    for path in ("/tmp", "../elsewhere", "tests/../.."):
        world.verify(PIN, path).must_be_error(400, "bad_request")
    assert jobs_of(world) == []


# ---------------------------------------------------------------- PT.28

def test_pt_28_it_tells_them_apart(world: Any) -> None:
    """PT.28: the job runs `check` on the working tree and on `before.commit` exported by
    `git archive`, removes the export, and leads with "tells them apart": holds, does not hold."""
    record = copied(world)
    log = world.watch_git()
    job = world.verified(PIN)
    assert job["status"] == "done", world.log(job["name"])
    check = job["check"]
    assert check["lead"] == "tells them apart" and check["not_run"] is None
    assert check["here"] == {"holds": True, "message": None}
    assert check["before"]["commit"] == world.old_commit and check["before"]["holds"] is False
    assert text.miss(2, "agent", PIN).fullmatch(check["before"]["message"]), check["before"]["message"]
    ran = world.checks_run()
    assert len(ran) == 2, f"check ran {len(ran)} conversations"
    assert Path(ran[0]["cwd"]).resolve() == world.folder.resolve(), "the first check did not run in the working tree"
    there = Path(ran[1]["cwd"]).resolve()
    assert str(there).startswith(str(world.job_folder(job["name"]).resolve())), "the code before did not run in the job's own folder"
    assert not there.exists() and exports_left(world, job["name"]) == [], "the export was not removed"
    archives = [c for c in world.git_commands(log, inside=world.folder) if c["verb"] == "archive"]
    assert len(archives) == 1 and world.old_commit in archives[0]["argv"], archives
    said = worded(check)
    assert said.startswith(f"tells them apart {PIN}"), said
    assert f"on your code {text.RESOLVED_HERE}" in said and f"on {world.old_commit[:7]}" in said
    assert world.pin(PIN).json["verified"] == "tells them apart"


#: What the finding pin's code-before test waits on. Break 0.3.2 and 0.3.3 write no commit into
#: a hunt's folder: `hunt.json` holds `schema`, `name`, `created`, `settings`, `cases`, `stages`
#: and `arms`.
BREAK_COMMIT = "a Break release whose hunt folder records the commit the hunt ran on"


@pytest.mark.waits(BREAK_COMMIT)
def test_pt_28_a_finding_pins_code_before_runs_under_the_folders_break_toml(world: Any) -> None:
    """A finding pin's `before.commit` is the hunt's
    commit, read from Break's hunt folder, so the code-before row runs for a finding pin; and
    it runs under the folder's own `break.toml`, placed in the export, never the export's own
    when the two differ.
    Waits: with no commit in the hunt's folder, `before.commit` is `null` and verify answers
    `no code before`. When Break records it, `f17_documents.lay_hunt` lays it as Break writes
    it, at the commit before the change."""
    finding = world.lay_hunt()
    plan, job = world.recorded({"finding": str(finding)})
    assert job["status"] == "done", world.log(job["name"])
    record = world.make(job["name"]).must_be(201).json
    before = record["pin"]["before"]
    assert before["kind"] == "finding" and before["file"] == "finding.toml", before
    assert before["commit"] == world.old_commit, f"waits on {BREAK_COMMIT}: before.commit is {before['commit']!r}"
    done = world.copy_in(record)
    assert done.returncode == 0, done.stderr
    # The folder's settings are no longer the commit's: one more line, which changes nothing.
    settings = world.folder / "break.toml"
    committed = f17.sha256(settings)
    settings.write_text(settings.read_text(encoding="utf-8") + "\n# the folder's own settings\n", encoding="utf-8")
    job = world.verified(record["pin"]["name"])
    assert job["status"] == "done", world.log(job["name"])
    check = job["check"]
    assert check["not_run"] is None and check["before"]["commit"] == world.old_commit, check
    ran = world.checks_run()
    assert len(ran) == 2, f"check ran {len(ran)} conversations"
    assert ran[1]["break_toml"] == f17.sha256(settings) != committed, "the code before ran under the export's own break.toml"


def test_pt_28_it_does_not_tell_them_apart(worlds: Any) -> None:
    """PT.28: holds on both: "does not tell them apart", with its sentence."""
    world = worlds(before=sim("v2"), code=sim("v2") + "\n# a change that changes nothing a conversation asks\n")
    copied(world)
    check = world.verified(PIN)["check"]
    assert check["lead"] == "does not tell them apart"
    assert check["here"] == {"holds": True, "message": None} and check["before"]["holds"] is True and check["before"]["message"] is None
    assert text.SAME_BEFORE in worded(check)
    assert world.pin(PIN).json["verified"] == "does not tell them apart"


@pytest.mark.parametrize("before_too", [False, True], ids=["with-another-outcome", "with-the-code-before"])
def test_pt_28_it_does_not_hold_here(world: Any, before_too: bool) -> None:
    """PT.28: does not hold on the developer's code, whatever the code before does: "does not
    hold here", with `check`'s message."""
    copied(world)
    f17.write_sim(world.folder, sim("v2", force="escalated") if not before_too else sim("v1"))
    check = world.verified(PIN)["check"]
    assert check["lead"] == "does not hold here" and check["here"]["holds"] is False
    wanted = text.outcome("escalated") if not before_too else None
    if wanted:
        assert check["here"]["message"] == wanted
    else:
        assert text.miss(2, "agent", PIN).fullmatch(check["here"]["message"])
    assert check["here"]["message"][1:60] in worded(check), "check's message is not in the answer"


def test_pt_28_check_names_the_setup_of_the_folder_it_runs_in(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """`check` names the setup the replayer keys requests by as `POISSON_LABS_SETUP`, the
    `poisson.toml` of the folder it runs in, for the run: the working tree's on the developer's
    code, the export's own copy on the code before; never one the environment it was started in
    already named. The setup also reaches the child's environment and its rollout, built from
    that folder's `poisson.toml` with the folder as its code."""
    copied(world)
    elsewhere = world.tmp / "elsewhere" / "poisson.toml"
    monkeypatch.setenv("POISSON_LABS_SETUP", str(elsewhere))      # the server's environment, which the job's children inherit
    job = world.verified(PIN)
    assert job["check"]["lead"] == "tells them apart", world.log(job["name"])
    ran = world.checks_run()
    assert len(ran) == 2 and all(r["wire"] for r in ran), ran
    assert Path(ran[0]["setup"]).resolve() == (world.folder / "poisson.toml").resolve(), ran[0]["setup"]
    assert Path(ran[1]["setup"]) == Path(ran[1]["cwd"]) / "poisson.toml", "the code before was not given its export's own setup"
    assert str(elsewhere) not in (ran[0]["setup"], ran[1]["setup"])
    pids = [r["pid"] for r in ran]
    built = [r for r in world.rollouts() if r["what"] == "rollout" and r["pid"] in pids]
    assert len(built) == 2, f"the checks built {len(built)} rollouts in their children: {built}"
    for one, conversation in zip(sorted(built, key=lambda r: pids.index(r["pid"])), ran):
        assert Path(one["setup"]).resolve() == (Path(conversation["cwd"]) / "poisson.toml").resolve(), one
        assert Path(one["repo"]).resolve() == Path(conversation["cwd"]).resolve(), one


def test_pt_28_no_code_before(worlds: Any) -> None:
    """PT.28: no `before.commit`: "no code before", the first line only."""
    world = worlds(selecting={"commit": None})
    record = copied(world)
    assert record["pin"]["before"]["commit"] is None
    log = world.watch_git()
    check = world.verified(PIN)["check"]
    assert check["lead"] == "no code before" and check["before"] is None and check["here"]["holds"] is True
    assert len(world.checks_run()) == 1
    assert [c for c in world.git_commands(log) if c["verb"] == "archive"] == []
    said = worded(check)
    assert said.startswith(f"no code before {PIN}") and world.old_commit[:7] not in said


def test_pt_28_no_code_before_when_the_developers_code_does_not_hold(worlds: Any) -> None:
    """"Does not hold here" comes before "no code before"."""
    world = worlds(selecting={"commit": None})
    copied(world)
    f17.write_sim(world.folder, sim("v2", force="escalated"))
    assert world.verified(PIN)["check"]["lead"] == "does not hold here"


# ---------------------------------------------------------------- PT.29

def test_pt_29_the_folder_and_git_are_unchanged_nothing_leaves_and_nothing_is_spent(world: Any) -> None:
    """PT.29: across a `pin_check` job, the system's folder and `.git` are unchanged, no
    connection leaves the machine, and nothing is spent."""
    copied(world)
    status = git_status(world)          # git's own status may refresh its index: taken before the picture
    before = f17.snapshot(world.folder)
    ran, spent = len(world.sweeps()), len(world.commands("poisson-prove"))
    log = world.watch_git()
    job = world.verified(PIN)
    assert job["check"]["lead"] == "tells them apart"
    assert f17.moved(before, f17.snapshot(world.folder)) == [], "verifying changed the developer's folder or its .git"
    assert world.hosts.received() == [] and world.hosts.stranger.connections == 0, "a call left the replay"
    assert all(f17.loopback(host) for host in world.backend.outbound()), world.backend.outbound()
    assert len(world.sweeps()) == ran and len(world.commands("poisson-prove")) == spent, "verifying ran Prove"
    assert job["progress"]["spent_usd"] in (None, "0", "0.00")
    verbs = {c["verb"] for c in world.git_commands(log, inside=world.folder)}
    assert verbs <= set(f17.GIT_ALLOWED), f"git ran {sorted(verbs - set(f17.GIT_ALLOWED))} in the developer's folder"
    assert git_status(world) == status, "git's own view of the folder changed"


def git_status(world: Any) -> str:
    return f17.git(world.folder, "status", "--porcelain")


def test_pt_29_head_the_branch_and_the_index_are_as_they_were(world: Any) -> None:
    """Verify never checks out the old commit in the developer's folder."""
    copied(world)
    head, branch, status = f17.git(world.folder, "rev-parse", "HEAD"), f17.git(world.folder, "rev-parse", "--abbrev-ref", "HEAD"), git_status(world)
    code = (world.folder / "agent/sim.py").read_bytes()
    world.verified(PIN)
    assert f17.git(world.folder, "rev-parse", "HEAD") == head and f17.git(world.folder, "rev-parse", "--abbrev-ref", "HEAD") == branch
    assert git_status(world) == status and (world.folder / "agent/sim.py").read_bytes() == code
    assert f17.git(world.folder, "stash", "list") == "" and f17.git(world.folder, "worktree", "list").count("\n") == 0


def test_pt_29_the_key_is_not_needed_and_not_given(worlds: Any) -> None:
    """Through the job: with the system's key in the server's environment, no replayed
    request carries it anywhere, and with none it still tells them apart."""
    world = worlds()
    copied(world)
    os.environ.pop(world.fx.environ_names["key"], None)
    assert world.verified(PIN)["check"]["lead"] == "tells them apart"
    assert world.hosts.received() == []


# ---------------------------------------------------------------- PT.30

def test_pt_30_the_list_holds_every_pin_with_its_keys(world: Any) -> None:
    """PT.30: O52 lists every pin made on this machine with the list's keys; `in_repo` is true,
    false or null."""
    assert world.pins() == []
    plan, job = world.recorded()
    first = world.make(job["name"]).must_be(201).json
    second = world.make(job["name"], to="spec/pinned").must_be(201).json
    listed = {item["name"]: item for item in world.pins()}
    assert set(listed) == {first["name"], second["name"]}
    for item in listed.values():
        assert set(item) == set(text.PIN_ITEM_KEYS), sorted(set(item) ^ set(text.PIN_ITEM_KEYS))
        assert (item["scenario"], item["seed"], item["source"], item["verified"]) == (SCENARIO, SEED, job["name"], None)
        assert item["in_repo"] is False, "a pin nobody copied in is said to be in the repo"
    assert listed[first["name"]]["to"] == "tests/poisson" and listed[second["name"]]["to"] == "spec/pinned"
    assert listed[first["name"]]["made_at"] == first["pin"]["made_at"]

    assert world.copy_in(first).returncode == 0
    listed = {item["name"]: item for item in world.pins()}
    assert listed[first["name"]]["in_repo"] is True and listed[second["name"]]["in_repo"] is False
    assert world.pin(first["name"]).json["in_repo"] is True

    path = world.folder / "tests/poisson/pinned" / first["name"] / "pin.json"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert {i["name"]: i["in_repo"] for i in world.pins()}[first["name"]] is False, "a pin.json that differs from the lab's copy"


def test_pt_30_in_repo_is_null_when_the_systems_folder_cannot_be_read(world: Any) -> None:
    """PT.30: `null` when the system's folder cannot be read."""
    record = copied(world)
    if os.geteuid() == 0:
        pytest.fail("this test cannot run as root: no folder is unreadable to root")
    os.chmod(world.folder, 0)
    try:
        assert [i["in_repo"] for i in world.pins()] == [None]
        assert world.pin(record["name"]).json["in_repo"] is None
    finally:
        os.chmod(world.folder, 0o755)
    assert [i["in_repo"] for i in world.pins()] == [True]


def test_pt_30_the_last_checks_lead_word_and_more_than_ten_pins(world: Any) -> None:
    """PT.30: the last `pin_check`'s lead word; the list is not held to 10."""
    record = copied(world)
    world.verified(PIN)
    assert world.pins()[0]["verified"] == "tells them apart"
    f17.write_sim(world.folder, sim("v2", force="escalated"))
    world.verified(PIN)
    assert world.pins()[0]["verified"] == "does not hold here"
    source = record["pin"]["recorded"]["job"]
    for _ in range(11):
        world.make(source).must_be(201)
    names = [item["name"] for item in world.pins()]
    assert len(names) == 12 and len(set(names)) == 12 and "cs-agents-pin-12" in names
    assert world.pin("cs-agents-pin-1").status == 200
