"""The look on a repo (KD.32 to KD.46).

`poisson look` is run as a child process, as a person's coding agent would run it, on the sample
repo (`kd_repo.py`) and on a machine made up for the test (`kd_look.Looker`). No model is
called, no key is read and nothing leaves loopback. Prove is this folder's stand-in.

Where a test has to see the look's temporary folder, which the look removes before it ends, the
stand-in Prove holds the dry run and the test looks while it waits.
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import kd_look as lk
import kd_repo
import kd_support as s

samples, lookers = lk.make_fixtures()


# ---------------------------------------------------------------- helpers

def before_and_after(sample: Any) -> tuple[dict, str]:
    return s.snapshot(sample.folder), kd_repo.status(sample.folder)


def same_repo(sample: Any, before: tuple[dict, str]) -> None:
    """KD.32: the repo and its whole `.git`, entry for entry (bytes, mode, mtime, ctime), and
    `git status --porcelain=v2`."""
    after = s.snapshot(sample.folder)
    assert s.moved(before[0], after) == [], f"the repo changed: {s.moved(before[0], after)[:12]}"
    assert kd_repo.status(sample.folder) == before[1]


def looked(out: str) -> dict[str, str]:
    parts = lk.parts(out)
    assert all(name in parts for name in lk.PARTS), f"the look's three parts: {sorted(parts)}\n{out[-1500:]}"
    return parts


def ends_with_the_handoff(out: str) -> None:
    assert out.endswith(lk.handoff()), out[-600:]
    assert out[: -len(lk.handoff())].rstrip("\n").endswith(s.REMOVED), out[-900:]


def held_look(looker: Any, sample: Any, *args: str, env: dict | None = None) -> tuple[Any, Path]:
    """The look started on the sample and held at Prove's dry run: its child, and its work folder."""
    work = looker.tmp / "work"
    looker.hold()
    child = looker.start("--work", str(work), *args, cwd=sample.folder, env=env)
    looker.arrived(1, child=child)
    return child, work


def f7_words(copy: Path, since: str) -> tuple[list[str], list[str]]:
    """The downstream layer's own answer for the working-tree ask in a copy: its sentences in
    order, and the first value of every item of its lists."""
    import dataclasses

    f7 = s.lab("poisson_labs.downstream")
    question = f7.Question(ask="working_tree", node=None, change_kind=None, files=(), since=since, base=None, head=None, repo=None)
    held = {k: os.environ.get(k) for k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")}
    os.environ.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
    try:
        answered = f7.answer(project=str(copy), setup=None, question=question, now=datetime.now(UTC))
    finally:
        for key, value in held.items():
            os.environ.pop(key, None) if value is None else os.environ.__setitem__(key, value)
    if isinstance(answered, f7.Refused):
        return [answered.sentence], []
    names = []
    for field in dataclasses.fields(answered.lists):
        for item in getattr(answered.lists, field.name).items:
            first = next(iter(item.values()), None)
            if isinstance(first, str):
                names.append(first)
    return [answered.words.headline, *[line.sentence for line in answered.words.lines]], names


def hand_copy(sample: Any, where: Path, *, exclude: bool) -> Path:
    """The same copy, set up by hand: a clone of the repo at its `HEAD`, the working tree's edits
    copied in, and setup's proposal for it written as its `poisson.toml`. `exclude` keeps that file
    out of what git lists as an edit of the copy."""
    import shutil

    copy = where / sample.folder.name          # the proposal names the system for the folder it reads
    where.mkdir(parents=True, exist_ok=True)
    kd_repo.git(where, "clone", "-q", "--no-hardlinks", str(sample.folder), str(copy))
    for rel in sample.tracked_and_untracked():
        if (copy / rel).is_file() and (copy / rel).read_bytes() == (sample.folder / rel).read_bytes():
            continue        # no edit: written again a second after the clone, git would list it as one
        (copy / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sample.folder / rel, copy / rel)
    for rel in sample.removed:
        (copy / rel).unlink(missing_ok=True)
    proposal = s.lab("poisson_labs.setup").propose(str(copy))
    (copy / "poisson.toml").write_text(proposal["text"], encoding="utf-8")
    if exclude:
        with open(copy / ".git" / "info" / "exclude", "a", encoding="utf-8") as f:
            f.write("\npoisson.toml\n.poisson/\nprove-runs/\n")
    return copy


def sentence_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def in_order(needles: list[str], lines: list[str]) -> bool:
    at = 0
    for needle in needles:
        try:
            at = lines.index(needle, at) + 1
        except ValueError:
            return False
    return True


# ================================================================ KD.32

@pytest.mark.git
def test_kd_32_the_repo_and_its_git_are_identical_after_a_look(samples: Any, lookers: Any) -> None:
    """KD.32: on the sample repo (three commits, a staged edit, an unstaged edit, a removed
    file, untracked files), every entry of the repo and of its `.git` has the same bytes, mode,
    mtime and ctime after `poisson look`, and `git status --porcelain=v2` is the same."""
    sample = samples()
    looker = lookers(home=sample.home)
    before = before_and_after(sample)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-2000:]
    looked(done.out)
    same_repo(sample, before)
    assert not (sample.folder / "poisson.toml").exists() and not (sample.folder / ".poisson").exists()


@pytest.mark.git
def test_kd_32_every_git_command_on_the_repo_is_one_of_the_tables_reads(samples: Any, lookers: Any) -> None:
    """KD.32: every git command that works in
    the person's repo is `rev-parse`, `config`, `diff-index`, `ls-files` or the one `clone` that
    reads it, runs with no optional locks and with fsmonitor off, and none is a command that
    writes (`status`, `worktree`, `add`, `checkout`, …). The clone is shared, and its copy is
    outside the repo."""
    sample = samples()
    looker = lookers(home=sample.home)
    assert looker.run(".", cwd=sample.folder).code == 0
    on_source = lk.git_on(sample.folder, looker.git_log())
    assert on_source, "the look asked git nothing about the repo"
    for entry in on_source:
        argv = entry["argv"]
        assert entry["verb"] in lk.SOURCE_VERBS, f"git {entry['verb']} ran on the person's repo: {argv}"
        assert entry["verb"] not in lk.WRITING_VERBS
        if entry["verb"] == "clone":
            assert "--shared" in argv and str(sample.folder) in [os.path.realpath(a) for a in argv if os.path.isabs(a)], argv
            target = os.path.realpath(argv[-1])
            assert not target.startswith(os.path.realpath(sample.folder) + os.sep), f"the copy is inside the repo: {target}"
            continue
        assert "--no-optional-locks" in argv or entry["optional_locks"] == "0", f"git {entry['verb']} may take an optional lock: {argv}"
        assert any(a == "core.fsmonitor=false" for a in argv), f"git {entry['verb']} leaves fsmonitor on: {argv}"
    clones = [e for e in on_source if e["verb"] == "clone"]
    assert len(clones) == 1, clones
    verbs = {e["verb"] for e in on_source}
    assert {"rev-parse", "diff-index", "ls-files"} <= verbs, verbs


@pytest.mark.git
@pytest.mark.parametrize("how", [{"edits": False}, {"commits": 1, "edits": False}, {"commits": 0, "edits": False}, {"commits": 1}],
                         ids=["three-commits-clean", "one-commit-clean", "no-commit", "one-commit-with-edits"])
def test_kd_32_holds_whatever_state_the_repo_is_in(samples: Any, lookers: Any, how: dict) -> None:
    """KD.32 on a clean tree, on a repo with one commit, and on one with no commit yet."""
    sample = samples(**how)
    looker = lookers(home=sample.home)
    before = before_and_after(sample)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-2000:]
    same_repo(sample, before)
    ends_with_the_handoff(done.out)


@pytest.mark.git
def test_kd_32_dir_names_the_folder_from_anywhere_and_a_subfolder_is_looked_at_itself(samples: Any, lookers: Any) -> None:
    """`DIR` defaults to the folder the command runs in, and the look tells which folder
    it used. Run from another folder with `DIR` given it looks at that one, and run inside a
    subfolder of the repo it looks at the subfolder. The repo is left as it was."""
    sample = samples()
    looker = lookers(home=sample.home)
    before = before_and_after(sample)
    elsewhere = looker.tmp / "elsewhere"
    elsewhere.mkdir()
    named = looker.run(str(sample.folder), cwd=elsewhere)
    inside = looker.run(cwd=sample.folder / "agent")
    for done, folder in ((named, sample.folder), (inside, sample.folder / "agent")):
        assert done.code == 0, done.text[-1500:]
        looked(done.out)
        assert f"  folder    {os.path.realpath(folder)}" in done.out.splitlines(), "the look does not say which folder it used"
    same_repo(sample, before)
    assert os.listdir(elsewhere) == []


# ================================================================ KD.33

@pytest.mark.git
@pytest.mark.parametrize("given", [True, False], ids=["work-given", "work-its-own"])
def test_kd_33_after_exit_0_nothing_is_left(samples: Any, lookers: Any, given: bool) -> None:
    """KD.33: after the look ends with 0, `<work>` does not exist (the one given, or the one it
    made under the temporary folder), no process it started runs, no port it opened listens, and
    the home folder is unchanged."""
    sample = samples()
    looker = lookers(home=sample.home)
    work = looker.tmp / "work"
    machine = lk.machine(looker)
    done = looker.run(*(["--work", str(work)] if given else []), ".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    assert lk.left_behind(looker, machine, work) == []
    assert looker.sweeps(dry=True), "the plan asked Prove for no dry run"


@pytest.mark.git
def test_kd_33_after_exit_1_nothing_is_left(samples: Any, lookers: Any) -> None:
    """KD.33 on exit 1: git refuses the clone, and nothing is left."""
    sample = samples()
    looker = lookers(home=sample.home)
    looker.script_git(fail="clone", line="fatal: the planted refusal 4f1c")
    work = looker.tmp / "work"
    machine, before = lk.machine(looker), before_and_after(sample)
    done = looker.run("--work", str(work), ".", cwd=sample.folder)
    assert done.code == 1, done.text[-1500:]
    assert lk.left_behind(looker, machine, work) == []
    same_repo(sample, before)


@pytest.mark.git
@pytest.mark.parametrize("on", [r"POST \S*/systems$", r"POST \S*/setup/proposals$", r"GET \S*/map$", r"POST \S*/plans$"],
                         ids=["registering-the-copy", "asking-the-proposer", "asking-the-map", "making-the-plan"])
def test_kd_33_after_exit_3_nothing_is_left(samples: Any, lookers: Any, on: str) -> None:
    """KD.33 on exit 3: a failure nobody expected, raised inside the look's own process at one of
    its calls to its own local server (O8, O11, O18, O20), ends it with 3 and one fixed line,
    and nothing is left."""
    sample = samples()
    looker = lookers(home=sample.home)
    work = looker.tmp / "work"
    machine, before = lk.machine(looker), before_and_after(sample)
    done = looker.run("--work", str(work), ".", cwd=sample.folder, env=looker.env(KD_LOOK_FAIL_ON=on))
    assert done.code == 3, (done.code, done.text[-1500:])
    assert "Traceback" not in done.text and "planted" not in done.text, "the failure's own words reached the person"
    assert lk.left_behind(looker, machine, work) == []
    same_repo(sample, before)


STEPS = [("git", "rev-parse"), ("git", "diff-index"), ("git", "clone"), ("git", "ls-files"), ("prove", "sweep")]


@pytest.mark.git
@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM], ids=["ctrl-c", "sigterm"])
@pytest.mark.parametrize("tool, verb", STEPS, ids=[f"during-{t}-{v}" for t, v in STEPS])
def test_kd_33_stopped_at_each_step_nothing_is_left(samples: Any, lookers: Any, tool: str, verb: str, number: int) -> None:
    """KD.33: stopped with Ctrl-C (exit 130) or SIGTERM while git
    reads the repo, while the copy is cloned, while the reader lists the copy, and during the
    plan's dry run: `<work>` is gone, nothing the look started runs, no port listens, the home
    folder and the repo are as they were."""
    sample = samples()
    looker = lookers(home=sample.home)
    work = looker.tmp / "work"
    machine, before = lk.machine(looker), before_and_after(sample)
    if tool == "git":
        looker.script_git(hold=verb)
        child = looker.start("--work", str(work), ".", cwd=sample.folder)
        looker.git_arrived()
    else:
        child, _ = held_look(looker, sample, ".")
        assert work.is_dir(), "the dry run is asked for with no work folder there"
    os.kill(child.pid, number)                 # this test's own child, by its id
    done = looker.finish(child, 60)
    looker.release()
    looker.release_git()
    assert done.code != 0, f"a look that was stopped says it finished: {done.out[-800:]}"
    if number == signal.SIGINT:
        assert done.code == 130, done.code
    assert lk.left_behind(looker, machine, work) == []
    same_repo(sample, before)
    assert looker.sweeps(dry=False) == []


@pytest.mark.git
def test_kd_33_killed_with_sigkill_the_prompts_command_removes_its_folder(samples: Any, lookers: Any) -> None:
    """KD.33: the prompt's own command, run as the prompt writes it (a stand-in for `uvx` runs
    the lab's `poisson`), with the look killed by SIGKILL in mid-plan: once the shell exits, its
    `trap` has removed the temporary folder, and the repo is as it was."""
    sample = samples()
    looker = lookers(home=sample.home)
    command = lk.prompt_commands()[0]
    machine, before = lk.machine(looker), before_and_after(sample)
    looker.hold()
    shell = looker.start(cwd=sample.folder, shell=command)
    looker.arrived(1, child=shell)
    ran = looker.uvx_log()
    assert len(ran) == 1, ran
    argv = ran[0]["argv"]
    work = Path(argv[argv.index("--work") + 1])
    made = work.parent                                   # the prompt's `$T`, wherever `mktemp -d` made it
    try:
        assert made.is_dir() and work.is_dir() and not str(os.path.realpath(made)).startswith(os.path.realpath(sample.folder) + os.sep)
        for name in ("UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR"):
            assert ran[0][name] and Path(ran[0][name]).parent == made, f"{name} is not in the command's temporary folder: {ran[0][name]}"
        os.kill(int(ran[0]["pid"]), signal.SIGKILL)      # the look itself: the stand-in uvx became it
        looker.release()
        looker.finish(shell, 60)
        s.until(lambda: not any(lk.alive(p) for p in looker.pids()), 20)
        assert not os.path.lexists(made), "the trap left the temporary folder behind"
    finally:
        if os.path.lexists(made) and made.name.startswith("tmp."):
            import shutil
            shutil.rmtree(made, ignore_errors=True)       # this test's own folder, by its own name
    same_repo(sample, before)
    assert s.moved(machine["home"], s.snapshot(looker.home)) == []


# ================================================================ KD.34, KD.35

@pytest.mark.network
def test_kd_34_with_the_network_made_to_raise_the_look_runs_to_its_end(samples: Any, lookers: Any) -> None:
    """KD.34: with a connection or a name lookup for every address but loopback made to raise, in
    the look and in every Python it starts, `poisson look` prints its three parts and ends with
    0, and nothing was even tried beyond this machine."""
    sample = samples()
    looker = lookers(home=sample.home)
    done = looker.run(".", cwd=sample.folder, env=looker.env(netoff=True))
    assert done.code == 0, done.text[-1500:]
    looked(done.out)
    ends_with_the_handoff(done.out)
    assert s.left(looker.netoff_log) == []
    hosts = {r["host"] for r in looker.requests()}
    assert hosts and hosts <= {"127.0.0.1", "localhost", "::1"}, hosts
    assert sample.index.connections == 0, "the planted index was contacted"


@pytest.mark.network
def test_kd_35_no_key_marker_is_in_any_output_file_or_request(samples: Any, lookers: Any) -> None:
    """KD.35: with key-shaped markers in the environment, in an ignored
    `.env` and in an untracked key file git ignores, no marker is in what the look prints, in any
    file under `<work>` while it runs, in any request to the look's own server, or in anything
    the tools it ran were given or kept."""
    sample = samples()
    looker = lookers(home=sample.home)
    env = looker.env(netoff=True, **kd_repo.ENVIRON_MARKERS)
    child, work = held_look(looker, sample, ".", env=env)
    try:
        under_work = s.holding([work], kd_repo.ALL_MARKERS)
        names = {p.name for p in work.rglob("*")}
    finally:
        looker.release()
    done = looker.finish(child)
    assert done.code == 0, done.text[-1500:]
    assert under_work == [], under_work
    assert ".env" not in names and "local.key" not in names, "an ignored file is under <work>"
    for marker in kd_repo.ALL_MARKERS:
        assert marker not in done.text, "a key-shaped marker was printed"
        assert marker not in json.dumps(looker.requests()), "a key-shaped marker was sent to the look's server"
        assert marker not in json.dumps(looker.prove_log()) and marker not in json.dumps(looker.git_log())
    assert s.holding([looker.standin, looker.temp, looker.home], kd_repo.ALL_MARKERS) == []
    assert looker.requests(), "the spy saw no request: the test holds nothing about them"


# ================================================================ KD.36, KD.37

@pytest.mark.server
def test_kd_36_no_module_of_the_repo_is_imported_or_run(samples: Any, lookers: Any) -> None:
    """KD.36: every module of the sample repo writes a marker and opens a
    socket if it is ever imported. After a look (the reader, the change library, Prove's dry
    run), no marker is written and no socket was opened."""
    sample = samples()
    looker = lookers(home=sample.home)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    looked(done.out)
    assert [m for m in sample.marks() if m.startswith("imported-")] == [], sample.marks()
    assert sample.listener.connections == 0, "a module of the repo opened its socket"
    assert looker.sweeps(dry=True), "Prove's dry run was not asked for"
    # the trap is live: importing a module of the repo does leave the marker and open the socket
    trapped = subprocess.run([sys.executable, "-S", "-c", "import agent"], cwd=str(sample.folder), capture_output=True, text=True,
                             env=s.clean_env())
    assert trapped.returncode == 0, trapped.stderr
    assert "imported-agent" in sample.marks() and sample.listener.connections >= 1


@pytest.mark.server
def test_kd_36_a_dry_run_that_imports_its_target_as_proves_own_does_runs_no_module_of_the_repo(samples: Any, lookers: Any) -> None:
    """KD.36, checked against Prove's source: Prove's `sweep --dry-run` imports the
    sweep's target, in a process of its own, before it prints the plan (Prove at 00daf79,
    `core/_ops.py`, `_checked_import`; the rollout is never called). The stand-in does the same
    here. The plan's target is the lab's own rollout for the copy: importing it imports no module
    of the repo, and the plan is still made."""
    sample = samples()
    looker = lookers(home=sample.home)
    looker.script(check_import=True)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    assert lk.PLAN_MADE in looked(done.out)["dry-run plan"], f"the dry run was refused:\n{looked(done.out)['dry-run plan']}"
    assert (looker.control / "checked-import").is_file(), "the stand-in's dry run did not import the target"
    assert [m for m in sample.marks() if m.startswith("imported-")] == [], sample.marks()
    assert sample.listener.connections == 0, "a module of the repo opened its socket"


@pytest.mark.server
@pytest.mark.waits("Prove on PyPI at the version the lab requires: its own dry run, which imports the sweep's target")
def test_kd_36_under_real_prove_the_dry_run_imports_no_module_of_the_repo(samples: Any, lookers: Any) -> None:
    """KD.36 against real Prove: with the real
    `poisson-prove` on PATH in the stand-in's place, a look's plan is made and no module of the
    sample repo is imported. Waits on Prove's release."""
    import shutil
    from importlib import metadata

    try:
        metadata.version("poisson-prove")
    except metadata.PackageNotFoundError:
        raise AssertionError("Prove is not installed in this environment: this test waits on Prove's release") from None
    prove = shutil.which("poisson-prove")
    assert prove is not None, "real Prove is not on PATH: this test waits on Prove's release"
    sample = samples()
    looker = lookers(home=sample.home)
    looker._shim("poisson-prove", f'exec "{prove}" "$@"')
    env = looker.env()
    env["PYTHONPATH"] = os.pathsep.join([str(lk.SPY), s.lab_src()])
    done = looker.run(".", cwd=sample.folder, env=env)
    assert done.code == 0, done.text[-1500:]
    assert lk.PLAN_MADE in looked(done.out)["dry-run plan"], looked(done.out)["dry-run plan"]
    assert [m for m in sample.marks() if m.startswith("imported-")] == [] and sample.listener.connections == 0


@pytest.mark.git
def test_kd_37_no_hook_filter_monitor_or_signing_program_of_the_persons_runs(samples: Any, lookers: Any) -> None:
    """KD.37: with a global hooks path, a template with hooks,
    commit signing, a clean and a smudge filter driver and an fsmonitor program in the person's
    git settings, each writing a marker, a look leaves no marker, and KD.32 holds."""
    sample = samples()
    looker = lookers(home=sample.home)
    before = before_and_after(sample)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    looked(done.out)
    assert sample.marks() == [], f"something of the person's git settings ran: {sample.marks()}"
    same_repo(sample, before)
    # the settings are live: a plain clone of the repo under the person's settings does run them
    scratch = looker.tmp / "plain-clone"
    env = {**s.clean_env(), "HOME": str(sample.home)}
    subprocess.run([looker.real_git, "clone", "-q", str(sample.folder), str(scratch)], capture_output=True, env=env)
    subprocess.run([looker.real_git, "-C", str(sample.folder), "status"], capture_output=True, env={**env, "GIT_OPTIONAL_LOCKS": "0"})
    fired = sample.marks()
    assert any(m.startswith(("hook-", "template-hook-")) for m in fired) and "filter-smudge" in fired, fired
    assert "filter-clean" in fired or "fsmonitor" in fired, fired


# ================================================================ KD.38

@pytest.mark.git
def test_kd_38_the_copy_is_the_working_tree_and_holds_no_ignored_file(samples: Any, lookers: Any) -> None:
    """KD.38: while the look runs, `<work>/copy` holds every tracked
    file and every untracked file git does not ignore with the source's own bytes and mode, the
    removed file is absent, and no ignored file is there. Beyond them it holds only the proposed
    `poisson.toml` and what the lab and the tools keep of their own."""
    sample = samples()
    looker = lookers(home=sample.home)
    child, work = held_look(looker, sample, ".")
    try:
        copy = work / "copy"
        there = {p.relative_to(copy).as_posix() for p in copy.rglob("*") if (p.is_file() or p.is_symlink())
                 and not p.relative_to(copy).as_posix().startswith((".git/", ".poisson/", "prove-runs/"))}
        wrong = [rel for rel in sample.tracked_and_untracked()
                 if not (copy / rel).is_file() or (copy / rel).read_bytes() != (sample.folder / rel).read_bytes()
                 or (copy / rel).stat().st_mode & 0o777 != (sample.folder / rel).stat().st_mode & 0o777]
        proposed = (copy / "poisson.toml").is_file()
    finally:
        looker.release()
    assert looker.finish(child).code == 0
    assert wrong == [], f"the copy differs from the working tree at {wrong}"
    assert there - {"poisson.toml"} == set(sample.tracked_and_untracked()), sorted(there ^ set(sample.tracked_and_untracked()))
    assert all(rel not in there for rel in sample.removed), "a removed file is in the copy"
    assert all(rel not in there for rel in sample.ignored), "an ignored file is in the copy"
    assert proposed, "the proposed poisson.toml is not in the copy"


# ================================================================ KD.39

@pytest.mark.server
def test_kd_39_with_edits_the_answer_is_for_the_working_tree_since_head(samples: Any, lookers: Any, tmp_path: Path) -> None:
    """KD.39: the tree has edits, so the ask is `working_tree` with `since`
    `HEAD`: the part opens with "Your last change: {n} files edited since the last commit.", and
    what it prints is the downstream layer's own answer for that ask on the same copy set up by
    hand, sentence for sentence, and not its answer for the last commit."""
    sample = samples()
    looker = lookers(home=sample.home)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    part = sentence_lines(looked(done.out)["downstream of your last change"])
    assert part[0] == lk.EDITS.format(n=len(sample.edits)), part[:2]
    matched = False
    for exclude in (True, False):       # whether the proposed file counts as an edit of the copy is not said (README.md)
        copy = hand_copy(sample, tmp_path / f"hand-{exclude}", exclude=exclude)
        wanted, names = f7_words(copy, "HEAD")
        other, _ = f7_words(copy, "HEAD~1")
        assert wanted != other, "the sample repo's two answers are the same: the test tells nothing"
        if in_order(wanted, part) and all(any(name in line for line in part) for name in names) \
                and not [x for x in other if x not in wanted and x in part]:
            matched = True
    assert matched, f"the part is not F7's answer for the working tree since HEAD:\n" + "\n".join(part)


@pytest.mark.server
def test_kd_39_with_no_edits_the_answer_is_for_the_last_commit(samples: Any, lookers: Any, tmp_path: Path) -> None:
    """KD.39: a clean tree with an earlier commit: `since` is `HEAD~1`, after "Your last change:
    the last commit, {n} files.", and the part is the downstream layer's answer for that ask."""
    sample = samples(edits=False)
    looker = lookers(home=sample.home)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    part = sentence_lines(looked(done.out)["downstream of your last change"])
    files = [x for x in kd_repo.git(sample.folder, "diff", "--name-only", "HEAD~1", "HEAD").splitlines() if x]
    assert part[0] == lk.LAST_COMMIT.format(n=len(files)), part[:2]
    matched = False
    for exclude in (True, False):
        copy = hand_copy(sample, tmp_path / f"hand-{exclude}", exclude=exclude)
        wanted, names = f7_words(copy, "HEAD~1")
        if in_order(wanted, part) and all(any(name in line for line in part) for name in names):
            matched = True
    assert matched, "the part is not F7's answer for the last commit:\n" + "\n".join(part)


@pytest.mark.server
@pytest.mark.parametrize("commits, sentence", [(0, lk.NO_COMMIT), (1, lk.ONE_COMMIT)], ids=["no-commit", "one-clean-commit"])
def test_kd_39_no_commit_and_one_clean_commit_print_their_sentences(samples: Any, lookers: Any, commits: int, sentence: str) -> None:
    """KD.39: with no commit yet, and with one commit and no edits, the part is the look's fixed
    sentence for it and no answer; parts 1 and 3 are still printed."""
    sample = samples(commits=commits, edits=False)
    looker = lookers(home=sample.home)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    parts = looked(done.out)
    assert sentence_lines(parts["downstream of your last change"]) == [sentence]
    assert sentence_lines(parts["system map"]) and lk.PLAN_MADE in parts["dry-run plan"]


# ================================================================ KD.40

@pytest.mark.server
def test_kd_40_every_citation_on_the_map_is_a_line_of_the_persons_repo(samples: Any, lookers: Any) -> None:
    """KD.40: every `path:line` on the map part exists in the person's repo
    as it stands, that line holds what the copy's line holds, and the lines the sample planted
    (the entry, the client) are the ones cited. The unstaged edit moved them, so a copy that
    missed the edit would cite lines the person's repo does not hold them at."""
    sample = samples()
    looker = lookers(home=sample.home)
    child, work = held_look(looker, sample, ".")
    try:
        copy_lines = {}
        for path in (work / "copy").rglob("*.py"):
            rel = path.relative_to(work / "copy").as_posix()
            copy_lines[rel] = path.read_text(encoding="utf-8").splitlines()
    finally:
        looker.release()
    done = looker.finish(child)
    assert done.code == 0, done.text[-1500:]
    cited = lk.citations(looked(done.out)["system map"])
    assert cited, "the map part cites nothing"
    held = []
    for cite in cited:
        mine = kd_repo.line(sample.folder, cite)
        assert mine is not None, f"{cite} is no line of the person's repo"
        rel, _, number = cite.rpartition(":")
        assert copy_lines[rel][int(number) - 1] == mine, f"{cite}: the copy's line is not the repo's"
        held.append(mine)
    for what in ("entry", "client"):
        assert any(sample.planted[what] in text for text in held), f"no citation is the {what}'s line: {cited}"
    names = sentence_lines(looked(done.out)["system map"])
    for scenario in (*kd_repo.SCENARIOS, "late-parcel"):
        assert any(scenario in line for line in names), f"the scenario {scenario} is not on the map part"


# ================================================================ KD.41

@pytest.mark.server
@pytest.mark.parametrize("how", [{}, {"price_per_rollout": 0.04}, {"no_limit": True}, {"price_per_rollout": 0.5, "no_limit": True}],
                         ids=["not-priced", "priced", "no-limit", "priced-no-limit"])
def test_kd_41_the_plans_figures_are_proves_dry_run_and_no_arithmetic_of_the_labs(samples: Any, lookers: Any, how: dict) -> None:
    """KD.41: the dry-run part's size, its estimate (or "Not priced") and its
    limit (or "not known before it runs") are the figures of the document Prove's dry run printed
    for the plan; the comparison line's `n` is the plan's conversations; no money figure in the
    part is anything but Prove's estimate; the cap clause is the no-cap sentence; and nothing was
    started (no sweep but the dry run, no call that starts a plan)."""
    words = s.lab("poisson_labs.words")
    sample = samples()
    looker = lookers(home=sample.home)
    looker.script(**how)
    done = looker.run(".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    part = looked(done.out)["dry-run plan"]
    lines = sentence_lines(part)
    documents = looker.dry_documents()
    assert len(documents) == 1, f"Prove's dry run was asked for {len(documents)} times"
    doc = documents[0]
    n = doc["plan"]["rollouts"]
    assert lines[0] == lk.PLAN_MADE
    assert any(re.match(rf"^{n} conversations\b", line) for line in lines), f"the size is not Prove's {n}: {lines}"
    assert lk.THEN_A_COMPARISON.format(n=n) in lines and lines[-1] == lk.NOTHING_RUNS, lines
    assert lk.NO_CAP in part and "capped at" not in part.lower(), part
    total = (doc.get("cost") or {}).get("total_usd")
    if total is None:
        assert lk.NOT_PRICED in part and lk.MONEY.findall(part) == [], part
    else:
        figures = {Decimal(m.strip("$ ").replace(",", "")) for m in lk.MONEY.findall(part)}
        assert "Estimated at $" in part and figures == {Decimal(str(total))}, f"a money figure that is not Prove's estimate: {lk.MONEY.findall(part)}"
        assert lk.NOT_PRICED not in part
    mde = (doc.get("design_mde") or {}).get("mde")
    if mde is None:
        assert lk.NO_LIMIT in lines and "It could catch" not in part
    else:
        assert lk.LIMIT.format(points=words.points_up(mde)) in lines, lines
    assert "?" not in part and s.RUN_IT not in done.out, "the look asks a question"
    assert looker.sweeps(dry=False) == [], "a sweep that is no dry run was started"
    posts = [(r["method"], r["path"]) for r in looker.requests() if r["look"]]
    assert not [p for p in posts if re.search(r"/plans/[^/]+/start$", p[1])], "the look asked for a plan to be started"
    assert len([p for p in posts if p[0] == "POST" and re.search(r"/systems/[^/]+/plans$", p[1])]) == 1


@pytest.mark.server
def test_kd_41_no_run_job_exists_in_the_looks_home(samples: Any, lookers: Any) -> None:
    """KD.41: while the plan's dry run is under way, `<work>/home` holds no job of a run (a
    conversation, a baseline or a comparison), and Prove's store in the copy holds no run."""
    sample = samples()
    looker = lookers(home=sample.home)
    child, work = held_look(looker, sample, ".")
    try:
        kinds = []
        for file in (work / "home" / "jobs").glob("*/job.json"):
            kinds.append(json.loads(file.read_text(encoding="utf-8"))["job"]["kind"])
        runs = [p.name for p in (work / "copy" / "prove-runs").iterdir()] if (work / "copy" / "prove-runs").is_dir() else []
    finally:
        looker.release()
    assert looker.finish(child).code == 0
    assert not [k for k in kinds if k in ("smoke", "baseline", "compare")], kinds
    assert runs == [], runs


# ================================================================ KD.42

@pytest.mark.chat
def test_kd_42_the_look_asks_nothing_and_reads_no_input_at_a_terminal(samples: Any, lookers: Any) -> None:
    """KD.42: at a terminal, with `y` typed ahead and typed again while it
    works, `poisson look` asks no question, reads nothing from standard input, starts nothing,
    and ends as it does with nobody there."""
    sample = samples()
    looker = lookers(home=sample.home)
    looker.hold()
    term = looker.terminal(".", cwd=sample.folder)
    term.type("y")
    lk.drain_until(term, lambda: (looker.control / "arrived-1").exists())
    term.type("y")
    term.type("yes")
    looker.release()
    assert term.until(s.REMOVED, 120), term.text[-1500:]
    code = term.end(60)
    assert code == 0, (code, term.text[-1500:])
    printed = term.text
    assert s.RUN_IT not in printed and "[y/N]" not in printed and "[Y/n]" not in printed, "the look asked a question"
    assert [r for r in looker.stdin_reads()] == [], f"the look read standard input: {looker.stdin_reads()}"
    assert looker.sweeps(dry=False) == []
    assert not [r for r in looker.requests() if re.search(r"/plans/[^/]+/start$|/setup$", r["path"]) and r["method"] in ("POST", "PUT")]


@pytest.mark.chat
def test_kd_42_piped_input_is_ignored(samples: Any, lookers: Any) -> None:
    """KD.42: with `y` lines piped in, the look prints what it prints with no input and starts
    nothing."""
    sample = samples()
    looker = lookers(home=sample.home)
    plain = looker.run(".", cwd=sample.folder)
    piped = looker.run(".", cwd=sample.folder, stdin="y\ny\nyes\n")
    assert plain.code == piped.code == 0
    assert piped.out == plain.out, "typed input changed what the look printed"
    assert looker.stdin_reads() == [] and looker.sweeps(dry=False) == []


@pytest.mark.chat
@pytest.mark.parametrize("flag", ["--yes", "-y", "--start", "--run", "--accept", "--approve", "--write", "--apply", "--force"])
def test_kd_42_there_is_no_flag_that_starts_accepts_or_approves(samples: Any, lookers: Any, flag: str) -> None:
    """KD.42: a flag that would start, accept or approve is no flag of `poisson look`, with or
    without `--demo`: exit 2, a usage error, nothing written, nothing asked of the server."""
    sample = samples()
    looker = lookers(home=sample.home, with_demo=True)
    before, machine = before_and_after(sample), lk.machine(looker)
    for args in ((flag, "."), ("--demo", flag)):
        done = looker.run("--work", str(looker.tmp / "work"), *args, cwd=sample.folder)
        assert done.code == 2, (args, done.code, done.text[-600:])
        assert not (looker.tmp / "work").exists()
    assert looker.requests() == [] and looker.sweeps() == []
    same_repo(sample, before)
    assert lk.left_behind(looker, machine) == []
    assert flag not in s.lab(s.LOOK).__dict__.get("HELP", ""), "the flag is named in the look's help"


@pytest.mark.chat
def test_kd_42_the_only_poisson_toml_written_is_the_copys(samples: Any, lookers: Any) -> None:
    """KD.42: while the look runs, the one `poisson.toml` anywhere
    under the person's repo, home, temporary folder and the work folder is `<work>/copy/
    poisson.toml`; its registration says nobody accepted it; and no skill, rules or agent config
    file is written anywhere."""
    sample = samples()
    looker = lookers(home=sample.home)
    child, work = held_look(looker, sample, ".")
    try:
        found = sorted(str(p) for root in (sample.folder, looker.home, looker.temp, work) for p in root.rglob("poisson.toml"))
        skills = sorted(str(p) for root in (sample.folder, looker.home, looker.temp, work) for p in root.rglob("*")
                        if p.name in ("SKILL.md", ".mcp.json", "AGENTS.md", "CLAUDE.md", ".cursorrules") or ".claude" in p.parts
                        or ".cursor" in p.parts or ".agents" in p.parts)
        registration = work / "copy" / ".poisson" / "lab" / "registration.json"
        accepted = json.loads(registration.read_text(encoding="utf-8")).get("accepted_at") if registration.is_file() else None
        text = (work / "copy" / "poisson.toml").read_text(encoding="utf-8")
    finally:
        looker.release()
    assert looker.finish(child).code == 0
    assert found == [str(work / "copy" / "poisson.toml")], found
    assert skills == [], skills
    assert accepted is None, "the copy's file reads as accepted"
    assert re.search(r"^\[cap\][ \t]*$", text, flags=re.M) and not re.search(r"^\s*usd\s*=", text, flags=re.M), "the proposal's cap is not empty"


# ================================================================ KD.43

@pytest.mark.git
def test_kd_43_a_folder_that_is_no_checkout(samples: Any, lookers: Any) -> None:
    """KD.43: on a folder that is not a git checkout the copy is setup's walk of the
    folder (every file under it but its skipped folders), part 2 is the not-a-checkout
    sentence, parts 1 and 3 are printed, no git command touches the folder, and KD.32 and
    KD.33 hold."""
    sample = samples(checkout=False)
    for rel, text in ((".venv/lib/site.py", "x = 1\n"), ("node_modules/pkg/index.js", "x\n"), ("agent/__pycache__/app.cpython-312.pyc", "x")):
        sample.write(rel, text)
    looker = lookers(home=sample.home)
    before, machine = s.snapshot(sample.folder), lk.machine(looker)
    child, work = held_look(looker, sample, ".")
    try:
        copy = work / "copy"
        there = {p.relative_to(copy).as_posix() for p in copy.rglob("*") if p.is_file()
                 and not p.relative_to(copy).as_posix().startswith((".poisson/", "prove-runs/"))}
        same = all((copy / rel).read_bytes() == (sample.folder / rel).read_bytes() for rel in there - {"poisson.toml"})
    finally:
        looker.release()
    done = looker.finish(child)
    assert done.code == 0, done.text[-1500:]
    parts = looked(done.out)
    assert sentence_lines(parts["downstream of your last change"]) == [lk.NOT_A_CHECKOUT]
    assert sentence_lines(parts["system map"]) and lk.PLAN_MADE in parts["dry-run plan"]
    skipped = (".venv/", "node_modules/", "__pycache__/")
    walked = {p.relative_to(sample.folder).as_posix() for p in sample.folder.rglob("*") if p.is_file()}
    wanted = {rel for rel in walked if not any(part in rel for part in skipped)}
    held_loosely = {rel for rel in wanted if rel in sample.ignored}      # with no git nothing says what is ignored (README.md)
    assert there - {"poisson.toml"} - held_loosely == wanted - held_loosely, sorted((there - {"poisson.toml"}) ^ wanted)
    assert same and not any(any(part in rel for part in skipped) for rel in there)
    assert s.moved(before, s.snapshot(sample.folder)) == []
    assert lk.left_behind(looker, machine, work) == []
    assert lk.git_on(sample.folder, [e for e in looker.git_log() if e["verb"] in lk.WRITING_VERBS or e["verb"] == "clone"]) == []


# ================================================================ KD.44

@pytest.mark.server
def test_kd_44_a_repo_the_reader_cannot_read(samples: Any, lookers: Any) -> None:
    """KD.44: a shape setup does not recognise: the look prints setup's not-found line for how
    the agent is called (what was looked for, as setup gives it), then its own not-found
    sentence, no part, the hand-off, and exits 0. KD.32 and KD.33 hold."""
    sample = samples(shape="unknown")
    looker = lookers(home=sample.home)
    before, machine = before_and_after(sample), lk.machine(looker)
    work = looker.tmp / "work"
    done = looker.run("--work", str(work), ".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    missing = [m for b in s.lab("poisson_labs.setup").propose(str(sample.folder))["blocks"] if b["block"] == "system"
               for m in b["not_found"] if m["what"] == "entry"]
    assert missing, "the sample's shape is one the reader recognises: the test tells nothing"
    lines = sentence_lines(done.out)
    found = [i for i, line in enumerate(lines) if "not found" in line and missing[0]["looked_for"] in line]
    assert found, f"F9's not-found line is not printed:\n{done.out[-1200:]}"
    assert lk.NOT_FOUND in lines[found[0]:], lines
    assert not [name for name in lk.PARTS if name in lines], "a part is printed with no entry found"
    ends_with_the_handoff(done.out)
    assert looker.sweeps() == []
    same_repo(sample, before)
    assert lk.left_behind(looker, machine, work) == []


@pytest.mark.server
def test_kd_44_a_proposed_file_the_change_library_refuses(samples: Any, lookers: Any, tmp_path: Path) -> None:
    """KD.44: the change library refuses to answer on the copy: the part prints the downstream
    layer's own refusal sentence as it gives it, the look goes on to the next part, and exits 0.
    KD.32 and KD.33 hold.
    (The repo holds a tracked file of recorded runs the library cannot read. No repo was found
    whose proposal the real library refuses as a file: README.md.)"""
    sample = samples(edits=False)
    sample.write(".poisson/upstream/layer.json", "this is no file of recorded runs\n")
    kd_repo.git(sample.folder, "add", "-A")
    kd_repo.git(sample.folder, "commit", "-q", "-m", "a file of recorded runs nobody can read")
    looker = lookers(home=sample.home)
    before, machine = before_and_after(sample), lk.machine(looker)
    work = looker.tmp / "work"
    done = looker.run("--work", str(work), ".", cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    parts = looked(done.out)
    refused, _ = f7_words(hand_copy(sample, tmp_path / "hand", exclude=True), "HEAD~1")
    assert len(refused) == 1, f"the change library answered: the test tells nothing: {refused}"
    assert refused[0] in sentence_lines(parts["downstream of your last change"]), parts["downstream of your last change"]
    assert sentence_lines(parts["dry-run plan"]), "the look did not go on to the next part"
    ends_with_the_handoff(done.out)
    same_repo(sample, before)
    assert lk.left_behind(looker, machine, work) == []


@pytest.mark.server
def test_kd_44_a_repo_over_the_readers_limit(samples: Any, lookers: Any) -> None:
    """KD.44: over setup's limit of 20,000 files, the look says the read stopped at the limit
    (setup's `too_many_files`), the parts are built from what was read, and KD.32 and KD.33 hold."""
    sample = samples()
    limit = s.lab("poisson_labs.setup").propose(str(sample.folder))["read"]["limit"]
    for i in range(limit + 5):
        folder = sample.folder / "zz-data" / f"{i // 500:03d}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{i:05d}.txt").write_text("x\n", encoding="utf-8")
    looker = lookers(home=sample.home)
    before, machine = before_and_after(sample), lk.machine(looker)
    work = looker.tmp / "work"
    done = looker.run("--work", str(work), ".", cwd=sample.folder, timeout=600)
    assert done.code == 0, done.text[-1500:]
    head = lk.parts(done.out)["head"]
    assert "too_many_files" in head or f"{limit:,}" in head or str(limit) in head, f"the look does not say the read stopped:\n{head}"
    looked(done.out)
    same_repo(sample, before)
    assert lk.left_behind(looker, machine, work) == []


@pytest.mark.server
def test_kd_44_a_clone_git_refuses(samples: Any, lookers: Any) -> None:
    """KD.44: git refuses the clone: "The look could not make its copy of this folder, so it read
    nothing.", git's last line as data, exit 1, no part, nothing left, and KD.32 holds."""
    sample = samples()
    looker = lookers(home=sample.home)
    last = "fatal: the planted refusal 9c2e of the clone"
    looker.script_git(fail="clone", line="warning: an earlier line\n" + last)
    before, machine = before_and_after(sample), lk.machine(looker)
    work = looker.tmp / "work"
    done = looker.run("--work", str(work), ".", cwd=sample.folder)
    assert done.code == 1, (done.code, done.text[-1500:])
    lines = sentence_lines(done.text)
    assert lk.NO_COPY in lines, lines
    assert any(last in line and line != lk.NO_COPY for line in lines), "git's last line is not given as data"
    assert not any("an earlier line" in line for line in lines)
    assert not [name for name in lk.PARTS if name in lines]
    assert looker.sweeps() == []
    same_repo(sample, before)
    assert lk.left_behind(looker, machine, work) == []


# ================================================================ KD.45

@pytest.mark.git
@pytest.mark.parametrize("where", ["inside", "inside-new", "the-repo", "inside-git", "not-empty", "a-file"])
def test_kd_45_a_work_folder_inside_the_repo_or_not_empty_is_refused(samples: Any, lookers: Any, where: str) -> None:
    """KD.45: `--work` inside the repo (there or not, the repo itself, inside its `.git`), or
    there and not empty, or a file, is refused with exit 1 before anything is written: the repo,
    the folder named and the machine are as they were, no copy was cloned and nothing was asked
    of any server."""
    sample = samples()
    looker = lookers(home=sample.home)
    outside = looker.tmp / "taken"
    outside.mkdir()
    (outside / "theirs.txt").write_text("somebody's file\n", encoding="utf-8")
    a_file = looker.tmp / "a-file"
    a_file.write_text("a file\n", encoding="utf-8")
    (sample.folder / "agent" / "scratch").mkdir()
    work = {"inside": sample.folder / "agent" / "scratch", "inside-new": sample.folder / "not-there-yet", "the-repo": sample.folder,
            "inside-git": sample.folder / ".git" / "look", "not-empty": outside, "a-file": a_file}[where]
    before, machine, taken = before_and_after(sample), lk.machine(looker), s.snapshot(looker.tmp / "taken")
    done = looker.run("--work", str(work), ".", cwd=sample.folder)
    assert done.code == 1, (done.code, done.text[-800:])
    same_repo(sample, before)
    assert s.moved(taken, s.snapshot(looker.tmp / "taken")) == [] and a_file.read_text(encoding="utf-8") == "a file\n"
    assert lk.left_behind(looker, machine) == []
    assert looker.requests() == [] and looker.sweeps() == []
    assert not [e for e in looker.git_log() if e["verb"] == "clone"]
    assert not [name for name in lk.PARTS if name in sentence_lines(done.out)]


@pytest.mark.git
def test_kd_45_an_empty_work_folder_outside_the_repo_is_taken(samples: Any, lookers: Any) -> None:
    """KD.45's other side: a work folder that is there and empty, outside the
    repo, is used, and removed at the end."""
    sample = samples()
    looker = lookers(home=sample.home)
    work = looker.tmp / "empty-work"
    work.mkdir()
    done = looker.run("--work", str(work), ".", cwd=sample.folder)
    assert done.code == 0, done.text[-1000:]
    looked(done.out)
    assert not work.exists()


@pytest.mark.git
def test_kd_45_in_a_folder_that_is_no_checkout_a_work_folder_inside_it_is_refused(samples: Any, lookers: Any) -> None:
    """KD.45: when `DIR` is no checkout the work folder must be outside it: one inside it is
    refused, and nothing is written."""
    sample = samples(checkout=False)
    looker = lookers(home=sample.home)
    before = s.snapshot(sample.folder)
    done = looker.run("--work", str(sample.folder / "work"), ".", cwd=sample.folder)
    assert done.code == 1, (done.code, done.text[-800:])
    assert s.moved(before, s.snapshot(sample.folder)) == [] and looker.requests() == []


# ================================================================ KD.46

@pytest.mark.git
def test_kd_46_the_persons_real_lab_home_is_neither_read_nor_written(samples: Any, lookers: Any) -> None:
    """KD.46: with `POISSON_LAB_HOME` set to a real lab home that holds a
    system, a token and a server's address, the look does not write it, lists none of its
    systems, never calls its address, and keeps every file of its own under `<work>`."""
    sample = samples()
    looker = lookers(home=sample.home)
    real = looker.tmp / "real-lab-home"
    theirs = looker.tmp / "their-system"
    theirs.mkdir()
    (theirs / "poisson.toml").write_text('schema = "poisson.setup/2"\n[system]\nname = "payroll-agent-kd46"\nid = "payroll-agent-kd46"\n', encoding="utf-8")
    (real / "systems").mkdir(parents=True)
    (real / "systems" / "payroll-agent-kd46.json").write_text(json.dumps(
        {"schema": "poisson.lab.system_pointer/1", "name": "payroll-agent-kd46", "folder": str(theirs), "registered_at": "2026-11-01T00:00:00Z"}), encoding="utf-8")
    listener = kd_repo.Listener()
    try:
        (real / "service.address").write_text(f"http://127.0.0.1:{listener.port}/api/v1\n", encoding="utf-8")
        (real / "service.token").write_text("their-token-KD46-0f3a9c\n", encoding="utf-8")
        (real / "install").write_text("inst_kd46theirinstall\n", encoding="utf-8")
        default = looker.home / ".poisson" / "lab"
        default.mkdir(parents=True)
        (default / "install").write_text("inst_kd46defaulthome\n", encoding="utf-8")
        before = (s.snapshot(real), s.snapshot(theirs), lk.machine(looker))
        child, work = held_look(looker, sample, ".", env=looker.env(POISSON_LAB_HOME=str(real)))
        try:
            mine = sorted(p.name for p in (work / "home").iterdir()) if (work / "home").is_dir() else []
            pointers = sorted(p.stem for p in (work / "home" / "systems").glob("*.json")) if (work / "home" / "systems").is_dir() else []
        finally:
            looker.release()
        done = looker.finish(child)
        assert done.code == 0, done.text[-1500:]
        assert s.moved(before[0], s.snapshot(real)) == [] and s.moved(before[1], s.snapshot(theirs)) == []
        assert "payroll-agent-kd46" not in done.text and "their-token-KD46" not in done.text
        assert "payroll-agent-kd46" not in json.dumps(looker.requests())
        assert listener.connections == 0, "the look called the real lab home's server"
        assert not [r for r in looker.requests() if int(r["port"]) == listener.port]
        assert mine, "the look's own home is not under <work>"
        assert "payroll-agent-kd46" not in pointers and len(pointers) == 1, pointers
        assert lk.left_behind(looker, before[2], work) == []
    finally:
        listener.close()
