"""Which agent a Break hunt's runs ran.

The lab starts no hunt. `poisson break hunt` becomes Break's own process, and Break calls the
agent itself and keeps its runs in a store of its own. So the lab hands Break the folder's agent
version as the command begins, Break writes it on each run it makes, and the lab reads it back
from there. These tests hold what is handed over and when, what is read back, and that nothing
else about a hunt changes.

Every hunt here is a real one of Break's scripted desk agent, made by the installed Break. It calls
no model. The desk and its world are those of `tests/f23_hunts`.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "f23_hunts"))

import f21_rules  # noqa: E402
import f23_desk as desk  # noqa: E402
import f23_rules as rules  # noqa: E402
from f23_world import World, read  # noqa: E402

VARIABLE = "POISSON_AGENT_VERSION"
NO_VERSION = "This hunt's runs will have no agent version."
NOT_NAMED = "This hunt's runs will have no agent version: poisson.toml does not name {file}, which holds the function the hunt calls."
#: The sentence of the reason a folder that is no git checkout has no version.
NOT_A_CHECKOUT = "This folder is not a git checkout, so its runs have no agent version."
DIGEST = re.compile(r"[0-9a-f]{64}")
#: A version someone else left in the environment. No folder here has it.
STALE = "b" * 64
#: A module beside the agent's own that `poisson.toml` does not name. Its functions are the desk's.
OTHER = '''from desk_agent import desk as _desk
from desk_agent import old as _old


def desk(cfg, seed):
    return _desk(cfg, seed)


def old(cfg, seed):
    return _old(cfg, seed)
'''


@pytest.fixture
def hunts(tmp_path: Path) -> Iterator[Callable[..., World]]:
    """Makes a desk with a server of its own, closed after the test."""
    made: list[World] = []

    def make(**options: Any) -> World:
        made.append(World(tmp_path / f"world{len(made)}", **options))
        return made[-1]

    yield make
    for world in made:
        world.close()


def here(world: World) -> str:
    """The digest of the agent version the folder holds now, as the server answers."""
    digest = world.here_now()["digest"]
    assert isinstance(digest, str) and DIGEST.fullmatch(digest), digest
    return digest


def written(run: rules.Run, field: str = "agent_version") -> list[Any]:
    """What Break wrote on each row of a run, in its own record of the row."""
    return [row["meta"]["poisson_break"].get(field) for row in run.rows]


def has(world: World, run: rules.Run, digest: str) -> None:
    """The run has this version: on its rows, in the server's answer for it, and in its result record."""
    assert run.rows and set(written(run)) == {digest}, f"{run.prove_id}: {set(written(run))}"
    answer = world.answer(run.name)
    assert answer["agent_version"] == {"id": f21_rules.id_of(digest), "short": digest[:len(answer["agent_version"]["short"])], "tags": []}
    assert answer["not_versioned"] is None and answer["not_versioned_files"] is None
    assert world.record(run.name)["runs"][0]["agent_version"] == digest


def has_none(world: World, run: rules.Run, reason: str) -> None:
    answer = world.answer(run.name)
    assert (answer["agent_version"], answer["not_versioned"]) == (None, reason), f"{run.prove_id}: {answer['agent_version']}, {answer['not_versioned']}"
    assert world.record(run.name)["runs"][0]["agent_version"] is None


def save_a_line(world: World) -> None:
    """Edit the agent's own file and commit it, as a person does between two commands."""
    with open(world.folder / "desk_agent.py", "a", encoding="utf-8") as out:
        out.write("\n# a line saved between two commands\n")
    desk.git(world.folder, "add", "-A")
    desk.git(world.folder, "commit", "-q", "-m", "an edit")


def steady(text: str) -> str:
    """What a command printed, without the times in it."""
    return re.sub(r"\d[\d.,]* ?(ms|s|min|h)\b", "T", text)


def lines_of_the_lab(with_lab: subprocess.CompletedProcess[str], alone: subprocess.CompletedProcess[str]) -> list[str]:
    """The lines on stderr that Break alone did not print."""
    left = list(alone.stderr.splitlines())
    out = []
    for line in with_lab.stderr.splitlines():
        if line in left:
            left.remove(line)
        else:
            out.append(line)
    assert not left, f"lines of Break's own are missing: {left}"
    return out


# ---- AV.107


def test_av_107_each_run_of_a_hunt_has_the_version_the_folder_had_as_the_command_began(hunts: Any) -> None:
    """A line is saved in the agent's file while the hunt goes on. The version is the one from before."""
    world = hunts(settings={"repeats": 6, "candidates": 1})
    before = here(world)
    world.hunt("first", saves=world.folder / "desk_agent.py")
    after = here(world)
    assert after != before, "the save was to move the folder's version"
    runs = world.runs_of("first")
    assert {run.stage for run in runs} == {"control", "search"}
    for run in runs:
        has(world, run, before)
        assert set(written(run, "target")) == {desk.TARGET}
        assert world.answer(run.name)["hunt_target"] == desk.TARGET
    # The identity document of what was handed over is kept once in the lab's home.
    kept = json.loads((world.home / "versions" / f"{before}.json").read_text(encoding="utf-8"))
    assert f21_rules.digest(kept) == before
    assert not (world.home / "versions" / f"{after}.json").exists()


def test_av_107_an_option_of_breaks_before_the_verb_changes_nothing(hunts: Any) -> None:
    """`poisson break --plain hunt` is a hunt, and its runs have the folder's version."""
    world = hunts()
    digest = here(world)
    done = world.poisson("break", "--plain", "hunt", "--name", "plain", "--yes")
    assert done.returncode == 0, done.stderr
    runs = world.runs_of("plain")
    assert {run.stage for run in runs} == {"control", "search"}
    for run in runs:
        has(world, run, digest)


def test_av_107_the_old_side_of_a_recheck_names_the_old_function(hunts: Any) -> None:
    world = hunts(settings={"repeats": 6, "candidates": 1})
    digest = here(world)
    world.hunt("pair")
    world.confirm("pair")
    world.recheck("pair", "--old", desk.OLD_TARGET)
    rechecked = world.runs_at("pair", "recheck")
    sides = {run.prove_id.endswith("-old"): run for run in rechecked}
    assert len(rechecked) == 2 and set(sides) == {True, False}
    for old, run in sides.items():
        target = desk.OLD_TARGET if old else desk.TARGET
        assert run.rows and set(written(run, "target")) == {target}
        assert world.answer(run.name)["hunt_target"] == target
        assert world.record(run.name)["runs"][0]["hunt"]["target"] == target
        # What the lab handed over, on both sides: it is read beside the target.
        has(world, run, digest)
    for run in world.runs_of("pair"):
        has(world, run, digest)


# ---- AV.108


def test_av_108_a_hunt_started_with_break_itself_has_no_version_recorded(hunts: Any) -> None:
    world = hunts()
    world.hunt("alone", lab=False)
    runs = world.runs_of("alone")
    assert {run.stage for run in runs} == {"control", "search"} and all(run.rows for run in runs)
    for run in runs:
        assert set(written(run)) == {None}
        has_none(world, run, "not_recorded")


def test_av_108_a_run_that_gained_rows_with_break_itself_has_none_for_good(hunts: Any) -> None:
    world = hunts(settings={"runs": 150})
    digest = here(world)
    world.hunt("mixed", stop_at=6)
    control, search = world.run_of("mixed", "control"), world.run_of("mixed", "search")
    has(world, control, digest)
    has(world, search, digest)
    world.go_on("mixed", lab=False, stop_at=5)
    search = world.run_of("mixed", "search")
    assert set(written(search)) == {digest, None}, "the search was to hold rows made both ways"
    has_none(world, search, "not_recorded")
    has(world, world.run_of("mixed", "control"), digest)
    # Through the lab again, to its end: the run has rows with none, and that does not change.
    world.go_on("mixed")
    more = world.run_of("mixed", "search")
    assert len(more.rows) > len(search.rows) and written(more).count(None) == written(search).count(None) > 0
    assert written(more).count(digest) > written(search).count(digest)
    has_none(world, more, "not_recorded")


def test_av_108_two_hunts_at_once_in_one_output_folder_each_have_their_own(hunts: Any) -> None:
    world = hunts()
    digest = here(world)
    done: dict[str, subprocess.CompletedProcess[str]] = {}

    def start(name: str, lab: bool) -> None:
        done[name] = world.hunt(name, lab=lab, check=False, environ={"F23_SLOW": "0.05"})

    threads = [threading.Thread(target=start, args=("through-the-lab", True)), threading.Thread(target=start, args=("with-break-itself", False))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(300)
    assert {name: one.returncode for name, one in done.items()} == {"through-the-lab": 0, "with-break-itself": 0}, done
    ours, theirs = world.runs_of("through-the-lab"), world.runs_of("with-break-itself")
    assert {run.stage for run in ours} == {run.stage for run in theirs} == {"control", "search"}
    for run in ours:
        has(world, run, digest)
    for run in theirs:
        assert run.rows and set(written(run)) == {None}
        has_none(world, run, "not_recorded")


# ---- AV.109


def test_av_109_a_confirm_after_an_edit_has_the_new_version_and_the_earlier_runs_keep_theirs(hunts: Any) -> None:
    world = hunts(settings={"repeats": 6, "candidates": 1})
    first = here(world)
    world.hunt("edited")
    save_a_line(world)
    second = here(world)
    assert second != first
    world.confirm("edited")
    runs = world.runs_of("edited")
    assert {run.stage for run in runs} >= {"control", "search", "confirm"}
    for run in runs:
        has(world, run, first if run.stage in ("control", "search", "shrink") else second)


def test_av_109_a_run_given_more_rows_on_changed_files_has_no_one_version(hunts: Any) -> None:
    world = hunts(settings={"runs": 150})
    first = here(world)
    world.hunt("grown", stop_at=6)
    save_a_line(world)
    second = here(world)
    world.go_on("grown")
    control, search = world.run_of("grown", "control"), world.run_of("grown", "search")
    assert set(written(search)) == {first, second}, "the search was to hold rows of both versions"
    has_none(world, search, "version_changed")
    has(world, control, first)
    assert second != first


# ---- AV.110


def ended_by(world: World, name: str, sent: int, *, lab: bool) -> tuple[subprocess.Popen[bytes], int, int]:
    """Start a hunt that takes a while, end it with a signal once its search has stored three runs,
    and count the search's stored runs as it ended and two seconds later."""
    argv = [sys.executable, "-m", "poisson_labs", "break"] if lab else [sys.executable, "-m", "poisson_break"]
    child = subprocess.Popen([*argv, "hunt", "--name", name, "--yes"], cwd=world.folder, env={**world.env, "F23_SLOW": "0.25"},  # noqa: S603
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
    stored = world.hunt_folder(name) / "store" / f"{name}-search" / "episodes"
    try:
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline and child.poll() is None and not (stored.is_dir() and len(list(stored.glob("*.parquet"))) >= 3):
            time.sleep(0.05)
        assert child.poll() is None, "the hunt ended before it could be stopped"
        child.send_signal(sent)
        child.wait(120)
        at_the_end = len(list(stored.glob("*.parquet")))
        time.sleep(2.0)
        return child, at_the_end, len(list(stored.glob("*.parquet")))
    finally:
        if child.poll() is None:
            child.kill()


@pytest.mark.parametrize("sent", [signal.SIGINT, signal.SIGKILL], ids=["ctrl-c", "killed"])
def test_av_110_a_hunt_ended_early_has_its_version_on_every_run_it_stored(hunts: Any, sent: int) -> None:
    world = hunts(settings={"runs": 150})
    digest = here(world)
    child, at_the_end, later = ended_by(world, "ended", sent, lab=True)
    alone, _, _ = ended_by(world, "ended-alone", sent, lab=False)
    # The lab's process became Break's: one process, which the signal ended, and Break's own exit code.
    assert child.returncode == alone.returncode
    assert later == at_the_end >= 3, "runs were stored after the command had ended"
    mine = [one["argv"] for one in world.processes() if one["pid"] == child.pid]
    assert len(mine) == 2 and mine[0][1:4] == ["-m", "poisson_labs", "break"] and Path(mine[1][1]).name == "poisson-break", mine
    runs = world.runs_of("ended")
    assert {run.stage for run in runs} == {"control", "search"}
    for run in runs:
        has(world, run, digest)


# ---- AV.111


def no_version_handed(world: World, done: subprocess.CompletedProcess[str], alone: subprocess.CompletedProcess[str], file: str) -> None:
    assert done.returncode == alone.returncode == 0, done.stderr
    assert lines_of_the_lab(done, alone) == [NOT_NAMED.format(file=file)]
    handed = [one["version"] for one in world.processes() if len(one["argv"]) > 1 and Path(one["argv"][1]).name == "poisson-break"]
    assert handed and handed[-1] is None, "Break was started with a version in its environment"


def test_av_111_a_target_the_version_does_not_cover_is_handed_no_version(hunts: Any) -> None:
    world = hunts(files={"desk_other.py": OTHER}, settings={"target": "desk_other:desk"})
    assert DIGEST.fullmatch(here(world)), "the folder itself has a version"
    alone = world.hunt("alone", lab=False)
    done = world.hunt("not-covered", environ={VARIABLE: STALE})
    no_version_handed(world, done, alone, "desk_other.py")
    for run in world.runs_of("not-covered"):
        assert set(written(run)) == {None} and set(written(run, "target")) == {"desk_other:desk"}
        has_none(world, run, "not_recorded")
    assert not (world.home / "versions").exists() or not list((world.home / "versions").iterdir())
    # With the file named, the same hunt is handed the folder's version.
    world.write_setup(paths=("desk_agent.py", "desk_other.py"))
    digest = here(world)
    world.hunt("covered", environ={VARIABLE: STALE})
    for run in world.runs_of("covered"):
        has(world, run, digest)


def test_av_111_an_old_target_the_version_does_not_cover_is_handed_no_version(hunts: Any) -> None:
    world = hunts(files={"desk_other.py": OTHER}, settings={"repeats": 6, "candidates": 1})
    digest = here(world)
    world.hunt("pair")
    world.confirm("pair")
    before = {run.prove_id for run in world.runs_of("pair")}
    alone = hunts(files={"desk_other.py": OTHER}, settings={"repeats": 6, "candidates": 1}, up=False)
    alone.hunt("pair", lab=False)
    alone.confirm("pair", lab=False)
    said_alone = alone.recheck("pair", "--old", "desk_other:old", lab=False)
    done = world.recheck("pair", "--old", "desk_other:old", environ={VARIABLE: STALE})
    no_version_handed(world, done, said_alone, "desk_other.py")
    new = [run for run in world.runs_of("pair") if run.prove_id not in before]
    assert {run.stage for run in new} == {"recheck"} and len(new) == 2
    for run in new:
        assert run.rows and set(written(run)) == {None}
        has_none(world, run, "not_recorded")
    for run in world.runs_of("pair"):
        if run.prove_id in before:
            has(world, run, digest)


# ---- AV.112


def no_git(tmp: Path, world: World) -> dict[str, str]:
    """A PATH on which git is there and fails."""
    folder = tmp / "a-git-that-fails"
    folder.mkdir()
    (folder / "git").write_text("#!/bin/sh\nexit 128\n", encoding="utf-8")
    (folder / "git").chmod(0o755)
    return {"PATH": os.pathsep.join([str(folder), world.env["PATH"]])}


def no_home(tmp: Path, world: World) -> dict[str, str]:
    """The folder the lab keeps versions in, there and not to be written."""
    versions = world.home / "versions"
    versions.mkdir(exist_ok=True)
    for kept in versions.iterdir():
        kept.unlink()
    versions.chmod(0o500)
    return {}


def a_home_not_to_be_written(tmp: Path, world: World) -> dict[str, str]:
    """The lab's home itself, there and not to be written, with no folder of versions in it yet."""
    world.home.mkdir(parents=True, exist_ok=True)
    assert not (world.home / "versions").exists()
    world.home.chmod(0o500)
    return {}


def a_file_for_a_home(tmp: Path, world: World) -> dict[str, str]:
    """The lab's home named as a place that is a file: nothing of the lab's can be read or kept."""
    (tmp / "a-file").write_text("held", encoding="utf-8")
    return {"POISSON_LAB_HOME": str(tmp / "a-file")}


@pytest.mark.parametrize("trouble", [no_git, no_home, a_home_not_to_be_written, a_file_for_a_home],
                         ids=["git-fails", "versions-not-writable", "home-not-writable", "home-is-a-file"])
def test_av_112_trouble_of_the_labs_own_does_not_stop_the_hunt(hunts: Any, tmp_path: Path, trouble: Any) -> None:
    # No server where the home is not to be written: a server keeps its own files there.
    world = hunts(up=trouble is not a_home_not_to_be_written)
    environ = trouble(tmp_path, world)
    try:
        done = world.hunt("troubled", environ={**environ, VARIABLE: STALE}, check=False)
        handed = brakes_last(world)["version"]
        alone = world.hunt("troubled-alone", lab=False, environ=environ, check=False)
    finally:
        for folder in (world.home / "versions", world.home):
            if folder.is_dir():
                folder.chmod(0o700)
    assert done.returncode == alone.returncode == 0, done.stderr
    assert steady(done.stdout).replace("troubled", "NAME") == steady(alone.stdout).replace("troubled-alone", "NAME")
    lines = lines_of_the_lab(done, alone)
    assert len(lines) == 1 and lines[0].startswith(NO_VERSION), f"the lab's own lines on stderr: {lines}"
    # After the first sentence: nothing, or one sentence more. No path of this machine, and no trace.
    assert re.fullmatch(r"( [A-Z][^\n/\\]*\.)?", lines[0][len(NO_VERSION):]), lines[0]
    assert "Traceback" not in done.stderr and str(world.tmp) not in lines[0]
    assert handed is None, "Break was started with a version in its environment"
    runs = world.runs_of("troubled")
    assert {run.stage for run in runs} == {"control", "search"}
    assert [(run.stage, len(run.rows)) for run in runs] == [(run.stage, len(run.rows)) for run in world.runs_of("troubled-alone")]
    for run in runs:
        assert set(written(run)) == {None}


def test_av_112_a_folder_that_is_no_git_checkout_is_told_so_in_that_reasons_own_sentence(hunts: Any) -> None:
    world = hunts(up=False)
    shutil.rmtree(world.folder / ".git")
    done = world.hunt("no-checkout", environ={VARIABLE: STALE}, check=False)
    assert brakes_last(world)["version"] is None, "Break was started with a version in its environment"
    alone = world.hunt("no-checkout-alone", lab=False, check=False)
    assert done.returncode == alone.returncode == 0, done.stderr
    assert steady(done.stdout).replace("no-checkout", "NAME") == steady(alone.stdout).replace("no-checkout-alone", "NAME")
    assert lines_of_the_lab(done, alone) == [f"{NO_VERSION} {NOT_A_CHECKOUT}"]
    runs = world.runs_of("no-checkout")
    assert {run.stage for run in runs} == {"control", "search"}
    for run in runs:
        assert run.rows and set(written(run)) == {None}


# ---- AV.113


def tree(folder: Path) -> dict[str, bytes]:
    """Every file under a folder, but git's own."""
    if not folder.is_dir():
        return {}
    return {str(path.relative_to(folder)): path.read_bytes() for path in sorted(folder.rglob("*"))
            if path.is_file() and ".git" not in path.relative_to(folder).parts}


def brakes_last(world: World) -> dict[str, Any]:
    """The last Python this world started as Break's own command."""
    started = [one for one in world.processes() if len(one["argv"]) > 1 and (Path(one["argv"][1]).name == "poisson-break" or one["argv"][1:3] == ["-m", "poisson_break"])]
    assert started, "Break was not started"
    return dict(started[-1])


OTHER_WORDS = {
    "findings": ["findings"],
    "one-finding": ["findings", "1", "--hunt", "kept"],
    "replay": ["replay", "1", "--hunt", "kept"],
    "doctor": ["doctor"],
    "catalog": ["catalog"],
    "help": ["--help"],
    "version": ["--version"],
    "no-word": [],
    "a-word-break-has-not": ["hunts", "--name", "kept"],
    "an-option-first": ["--plain", "findings"],
}


@pytest.fixture(scope="module")
def confirmed(tmp_path_factory: pytest.TempPathFactory) -> Iterator[World]:
    """A desk with one hunt, confirmed, for the commands that read a hunt and store nothing."""
    world = World(tmp_path_factory.mktemp("confirmed"), settings={"repeats": 6, "candidates": 1})
    try:
        world.hunt("kept")
        world.confirm("kept")
        yield world
    finally:
        world.close()


@pytest.mark.parametrize("words", list(OTHER_WORDS))
def test_av_113_any_other_word_goes_through_as_it_is(confirmed: World, words: str) -> None:
    world, given = confirmed, OTHER_WORDS[words]
    home, hunt = tree(world.home), tree(world.output())
    alone = world.breaks(*given, environ={VARIABLE: STALE})
    # What Break alone leaves in the system's folder is all the lab's command may leave there.
    left = tree(world.folder)
    done = world.poisson("break", *given, environ={VARIABLE: STALE})
    assert (done.returncode, done.stderr) == (alone.returncode, alone.stderr)
    # A replay runs the agent again, so the times it prints are its own.
    assert (steady(done.stdout) if words == "replay" else done.stdout) == (steady(alone.stdout) if words == "replay" else alone.stdout)
    started = brakes_last(world)
    assert started["argv"][2:] == given and started["version"] == STALE, started
    assert tree(world.home) == home and tree(world.output()) == hunt and tree(world.folder) == left


def test_av_113_a_dry_run_writes_the_identity_document_at_most(hunts: Any) -> None:
    world = hunts()
    digest = here(world)
    home, folder = tree(world.home), tree(world.folder)
    done = world.poisson("break", "hunt", "--name", "dry", "--dry-run", environ={VARIABLE: STALE})
    alone = world.breaks("hunt", "--name", "dry", "--dry-run")
    assert (done.returncode, done.stdout, done.stderr) == (alone.returncode, alone.stdout, alone.stderr)
    assert tree(world.folder) == folder and not world.hunt_folder("dry").exists()
    new = {path: data for path, data in tree(world.home).items() if home.get(path) != data}
    assert set(new) <= {f"versions/{digest}.json"}, sorted(new)
    assert {path for path in home if path not in tree(world.home)} == set()


def test_av_113_in_a_folder_with_no_setup_file_a_hunt_goes_through_as_it_is(hunts: Any) -> None:
    world = hunts(up=False)
    (world.folder / "poisson.toml").unlink()
    done = world.poisson("break", "hunt", "--name", "no-setup", "--yes", environ={VARIABLE: STALE})
    other = hunts(up=False)
    (other.folder / "poisson.toml").unlink()
    alone = other.breaks("hunt", "--name", "no-setup", "--yes", environ={VARIABLE: STALE})
    assert (done.returncode, steady(done.stdout), done.stderr) == (alone.returncode, steady(alone.stdout), alone.stderr) and done.returncode == 0
    assert brakes_last(world)["version"] == STALE
    assert not world.home.exists() or not (world.home / "versions").exists()


# ---- AV.114


def flat(value: Any, at: str = "") -> dict[str, Any]:
    """Every value of a document by its place in it."""
    if isinstance(value, dict):
        return {key: inner for name, one in value.items() for key, inner in flat(one, f"{at}/{name}").items()} or {at: {}}
    if isinstance(value, list):
        return {key: inner for index, one in enumerate(value) for key, inner in flat(one, f"{at}/{index}").items()} or {at: []}
    return {at: value}


def held(world: World, name: str) -> dict[str, Any]:
    """Everything Break's folder for a hunt holds, by place: each file's document, and each stored row."""
    folder = world.hunt_folder(name)
    out: dict[str, Any] = {}
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.suffix == ".parquet":
            continue
        text = path.read_text(encoding="utf-8")
        place = str(path.relative_to(folder))
        if path.suffix == ".jsonl":
            out.update(flat([json.loads(line) for line in text.splitlines() if line.strip()], place))
        elif path.suffix == ".json":
            out.update(flat(json.loads(text), place))
        else:
            out[place] = text
    for run in rules.runs_of(folder, world.sys, ""):
        out[f"store/{run.prove_id}/files"] = sorted(path.name for path in (folder / "store" / run.prove_id / "episodes").iterdir())
        out.update(flat(run.rows, f"store/{run.prove_id}/rows"))
    return out


def test_av_114_breaks_folder_holds_what_break_alone_leaves_but_for_the_version(hunts: Any) -> None:
    """Two hunts with Break alone, in two folders, differ only in times and in what is made from them.
    A third through the lab differs from the first in those places and in the version, and nowhere else."""
    first, second, through = hunts(up=False), hunts(up=False), hunts()
    digest = here(through)
    said = [first.hunt("same", lab=False), second.hunt("same", lab=False), through.hunt("same")]
    alone, again, with_lab = held(first, "same"), held(second, "same"), held(through, "same")
    assert set(alone) == set(again), "two hunts with Break alone were to hold the same places"
    # A key that moves between two hunts of Break alone is a time, or is made from one, wherever it is.
    times = {place.rpartition("/")[2] for place in alone if alone[place] != again[place]}
    assert not times & {"agent_version", "target", "outcome", "files", "config_hash", "seed", "kind", "strategy", "probability", "tool", "fault"}, sorted(times)
    assert set(with_lab) == set(alone), sorted(set(with_lab) ^ set(alone))[:10]
    differs = {place for place in alone if with_lab[place] != alone[place] and place.rpartition("/")[2] not in times}
    versions = {place for place in alone if place.endswith("/meta/poisson_break/agent_version")}
    assert versions and differs == versions, sorted(differs ^ versions)[:10]
    assert {with_lab[place] for place in versions} == {digest} and {alone[place] for place in versions} == {None}
    # What the two commands printed is the same too, but for a time.
    printed = [steady(one.stdout).splitlines() for one in said]
    assert len(printed[0]) == len(printed[2])
    moving = {index for index, (one, other) in enumerate(zip(printed[0], printed[1], strict=True)) if one != other}
    assert not [index for index, (one, other) in enumerate(zip(printed[0], printed[2], strict=True)) if one != other and index not in moving], \
        "\n".join(difflib.unified_diff(printed[0], printed[2], lineterm=""))
    assert said[2].stderr == said[0].stderr


def test_av_114_no_line_of_the_labs_names_a_model_for_a_hunts_run(hunts: Any) -> None:
    world = hunts()
    done = world.hunt("no-model")
    assert desk.MODEL not in done.stdout + done.stderr
    for run in world.runs_of("no-model"):
        answer, record = world.answer(run.name), world.record(run.name)
        assert answer.get("answered_by") is None and desk.MODEL not in json.dumps(answer)
        one = record["runs"][0]
        assert (one["model"], one["mode"], one["role"], one["started_by"]) == (None, None, None, None)
        assert desk.MODEL not in json.dumps(one)
        # No job of the lab's made it, so nothing says what it was measured with or from which commit.
        assert (answer["commit"], answer["started"], answer["cost_usd"], answer["tree"], answer["setup_sha256"], answer["repeats"]) == (None,) * 6


# ---- AV.117


def test_av_117_two_hunts_of_one_name_made_apart_share_no_name_and_no_id(hunts: Any) -> None:
    """Two folders under one server, the same desk, the same settings, the same name for the hunt.
    Each system's store is pointed at its hunt's, so its runs are listed."""
    world = hunts(settings={"runs": 150, "repeats": 6, "candidates": 1})
    other = world.second("the-desk-again", setup={"name": "desk-again"}, settings={"runs": 150, "repeats": 6, "candidates": 1})
    world.hunt("same", stop_at=8)
    other.hunt("same")
    world.restart({"POISSON_PROVE_STORE": "break-runs/same/store"})

    def listed(one: World) -> dict[str, tuple[str, str]]:
        return {run["prove"]["run_id"]: (run["name"], run["id"]) for run in one.listed()}

    first, second = listed(world), listed(other)
    assert set(first) == set(second) == {"same-control", "same-search"}, "Prove's ids for the runs were to be the same in both"
    for run in first:
        assert re.fullmatch(r"order-desk-hunt-[0-9a-f]{12}", first[run][0]) and re.fullmatch(r"desk-again-hunt-[0-9a-f]{12}", second[run][0])
        assert first[run][0].rpartition("-")[2] != second[run][0].rpartition("-")[2] and first[run][1] != second[run][1]
        # Each is found by its own name and id, and by neither of the other's.
        assert world.answer(first[run][0])["id"] == world.answer(first[run][1])["id"] == first[run][1]
        assert other.answer(second[run][0])["id"] == second[run][1]
    by_the_files = {run.prove_id: (run.name, run.id) for run in world.runs_of("same")}
    assert by_the_files == first
    # Opened again, and then confirmed: the store holds more runs, and the first two keep their names and ids.
    world.go_on("same")
    assert listed(world) == first
    world.confirm("same")
    after = listed(world)
    assert len(after) > len(first) and {run: after[run] for run in first} == first
    assert listed(other) == second
    assert len({name for name, _ in after.values()}) == len(after) == len({id for _, id in after.values()})
    assert read(world.preview(first["same-control"][0]).raw)["name"] == first["same-control"][0]
