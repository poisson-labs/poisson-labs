"""git, started by the lab, stays on this machine and in the system's folder.

Two things are held here.

- No git the lab starts fetches. A partial clone holds less than its history names, and git can
  fetch what is missing by itself in the middle of a read. Every git of the lab's is told not
  to, and a run on a commit whose files the clone does not hold is refused in one sentence.
- A tool the lab starts reads the system's folder with its own git. The variables that point
  git at another repository are not handed on to it.

The remote of each partial clone here is a folder on this machine whose upload program writes a
line each time it is started, so a fetch can be counted. Nothing reaches the network.
"""

from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.test", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
#: The variables that say where a repository is, other than the folder git is run in.
ELSEWHERE = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
             "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX")
NOT_HELD = "This clone does not hold that commit's files, and the lab does not fetch them."


def _git(folder: Path, *args: str) -> str:
    env = {**{k: v for k, v in os.environ.items() if k not in ELSEWHERE}, **GIT_ENV}
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, env=env)
    assert done.returncode == 0, f"git {' '.join(args)}: {done.stderr.strip()}"
    return done.stdout.strip()


class Counted:
    """A remote on this machine that counts each time a git connects to it."""

    def __init__(self, tmp: Path, source: Path) -> None:
        self.folder = tmp / "origin.git"
        self.file = tmp / "connections.txt"
        self.file.write_text("", encoding="utf-8")
        _git(tmp, "clone", "-q", "--bare", str(source), str(self.folder))
        _git(self.folder, "config", "uploadpack.allowFilter", "true")
        _git(self.folder, "config", "uploadpack.allowAnySHA1InWant", "true")
        self.program = tmp / "counting-upload-pack"
        self.program.write_text(f'#!/bin/sh\necho connected >> "{self.file}"\nexec git upload-pack "$@"\n', encoding="utf-8")
        self.program.chmod(0o755)

    @property
    def url(self) -> str:
        return self.folder.as_uri()

    def count(self) -> int:
        return len(self.file.read_text(encoding="utf-8").splitlines())


def _history(tmp: Path) -> tuple[Path, str]:
    """A checkout with two commits that hold different bytes in the same two files, and the
    older commit's id."""
    source = tmp / "source"
    source.mkdir()
    _git(source, "init", "-q", "-b", "main")
    (source / "poisson.toml").write_text('[model]\nrequested = "old-model"\n', encoding="utf-8")
    (source / "a.txt").write_text("as it was\n", encoding="utf-8")
    _git(source, "add", "-A")
    _git(source, "commit", "-q", "-m", "first")
    old = _git(source, "rev-parse", "HEAD")
    (source / "poisson.toml").write_text('[model]\nrequested = "new-model"\n', encoding="utf-8")
    (source / "a.txt").write_text("as it is now\n", encoding="utf-8")
    _git(source, "add", "-A")
    _git(source, "commit", "-q", "-m", "second")
    return source, old


def _partial_clone(tmp: Path) -> tuple[Path, str, Counted]:
    """A clone made without the bytes of any file but those its newest commit holds, of a
    remote that counts, and the older commit's id."""
    source, old = _history(tmp)
    remote = Counted(tmp, source)
    clone = tmp / "clone"
    _git(tmp, "clone", "-q", "--filter=blob:none", "--upload-pack", str(remote.program), remote.url, str(clone))
    _git(clone, "config", "remote.origin.uploadpack", str(remote.program))
    return clone, old, remote


def _dumping_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A `git` first on the path that writes its own environment to a file, and that file."""
    import json  # noqa: F401 - named in the program below

    out = tmp_path / "seen-env.json"
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "git").write_text(f'#!/bin/sh\n"{sys.executable}" -I -c "import json,os;open(r\'{out}\',\'w\').write(json.dumps(dict(os.environ)))"\n'
                              "exit 1\n", encoding="utf-8")
    (fake / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")
    return out


def _seen(out: Path) -> dict[str, str]:
    import json

    assert out.is_file(), "git was not started, so the test shows nothing"
    return json.loads(out.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- no git fetches

@pytest.mark.parametrize("module", ["poisson_labs.server._tools", "poisson_labs.runs._git", "poisson_labs.github._git"])
def test_every_git_the_lab_starts_is_told_not_to_fetch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module: str) -> None:
    """Each of the lab's parts that ask git about a checkout starts it with `GIT_NO_LAZY_FETCH`
    set, so git does not fetch what a partial clone is missing."""
    folder = tmp_path / "checkout"
    folder.mkdir()
    out = _dumping_git(tmp_path, monkeypatch)
    asked = importlib.import_module(module)
    if module.endswith("runs._git"):
        asked.ask(folder, "rev-parse", "HEAD")
    else:
        asked.git(folder, "rev-parse", "HEAD")
    assert _seen(out).get("GIT_NO_LAZY_FETCH") == "1"


def test_a_git_given_back_running_and_the_harness_git_are_told_not_to_fetch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The same for a git started and left running (an archive, the demo's copy), and for the
    environment the open harness gives its one git: what the caller adds does not take it away."""
    gits = importlib.import_module("poisson_labs._git")
    out = _dumping_git(tmp_path, monkeypatch)
    gits.start(["archive", "HEAD"], cwd=tmp_path, more={"GIT_CONFIG_NOSYSTEM": "1"}).wait(30)
    assert _seen(out).get("GIT_NO_LAZY_FETCH") == "1"
    assert gits.environment().get("GIT_NO_LAZY_FETCH") == "1"
    assert gits.environment({"GIT_CONFIG_NOSYSTEM": "1"}).get("GIT_NO_LAZY_FETCH") == "1"


@pytest.mark.parametrize("lab_installed", [True, False])
def test_the_team_containers_git_is_told_not_to_fetch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lab_installed: bool) -> None:
    """The team container's deploy reads a checkout with git too, with the lab's package beside
    it or without: either way its git is told not to fetch."""
    team = Path(__file__).resolve().parents[2] / "team" / "src"
    monkeypatch.syspath_prepend(str(team))
    deploy = importlib.import_module("poisson_team.deploy")
    if not lab_installed:
        package = importlib.import_module("poisson_labs")
        monkeypatch.delattr(package, "_git", raising=False)
        monkeypatch.setitem(sys.modules, "poisson_labs._git", None)
    assert deploy._git_environment().get("GIT_NO_LAZY_FETCH") == "1"


def test_reads_of_a_partial_clone_open_no_connection(tmp_path: Path) -> None:
    """In a clone that does not hold an older commit's files, the lab's reads of that commit
    (its export, a file of it by name, its setup file) are answered as not there, and the
    remote sees no connection. The same read by a git not told so does connect: the remote
    here does count."""
    arms = importlib.import_module("poisson_labs.runs._arms")
    tools = importlib.import_module("poisson_labs.server._tools")
    github = importlib.import_module("poisson_labs.github._git")
    versions = importlib.import_module("poisson_labs.server._versions")
    clone, old, remote = _partial_clone(tmp_path)
    before = remote.count()
    assert before >= 1, "the clone itself was not counted, so the count shows nothing"

    assert arms.export(clone, old, tmp_path / "export") is False
    assert not (tmp_path / "export").exists()
    assert tools.git(clone, "cat-file", "blob", f"{old}:a.txt") is None
    assert github.show(clone, old, "a.txt") is None
    assert versions.requested_at(clone, old) is None
    assert remote.count() == before, "a git the lab started connected to the remote"

    # The newest commit's files are here, and are still read.
    assert arms.export(clone, _git(clone, "rev-parse", "HEAD"), tmp_path / "export") is True
    assert (tmp_path / "export" / "a.txt").read_text(encoding="utf-8") == "as it is now\n"
    assert remote.count() == before

    plain = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, **GIT_ENV}
    fetched = subprocess.run(["git", "-C", str(clone), "cat-file", "blob", f"{old}:a.txt"], capture_output=True, text=True, env=plain)
    assert fetched.stdout == "as it was\n" and remote.count() > before, "the remote does not count a fetch"


def test_the_refusal_names_the_clone_only_where_the_clone_is_partial(tmp_path: Path) -> None:
    """The sentence is said for a partial clone. A whole clone that cannot export a commit keeps
    the caller's own sentence."""
    arms = importlib.import_module("poisson_labs.runs._arms")
    clone, old, _ = _partial_clone(tmp_path)
    assert arms.NOT_HELD == NOT_HELD
    assert arms.why_not(clone, "The commit could not be exported from git.") == NOT_HELD
    whole = tmp_path / "source"
    assert arms.why_not(whole, "The commit could not be exported from git.") == "The commit could not be exported from git."
    assert arms.why_not(tmp_path / "no-such-folder", "Other.") == "Other."


def _make_partial(world: Any, tmp: Path) -> tuple[str, Counted]:
    """Turn the world's checkout into a partial clone of a counting remote that lacks the bytes
    of one file of its newest commit, and give that commit's id."""
    (world.folder / "notes.txt").write_text("a file the clone will not hold\n", encoding="utf-8")
    head = world.commit("notes")
    remote = Counted(tmp, world.folder)
    blob = world.git("rev-parse", f"{head}:notes.txt")
    loose = world.folder / ".git" / "objects" / blob[:2] / blob[2:]
    assert loose.is_file(), "the file's bytes are not a loose object, so the test cannot take them away"
    loose.unlink()
    for name, value in (("core.repositoryformatversion", "1"), ("extensions.partialclone", "origin"), ("remote.origin.url", remote.url),
                        ("remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*"), ("remote.origin.promisor", "true"),
                        ("remote.origin.partialclonefilter", "blob:none"), ("remote.origin.uploadpack", str(remote.program))):
        world.git("config", name, value)
    return head, remote


def test_a_run_on_a_commit_the_clone_does_not_hold_is_refused_in_one_sentence(world: Any, tmp_path: Path) -> None:
    """A comparison against a commit, in a partial clone that does not hold that commit's files:
    the job fails, says in one sentence that the clone does not hold them, and the remote sees
    no connection from start to end."""
    world.baseline(scenarios=["order-status"])
    head, remote = _make_partial(world, tmp_path)
    plan = world.planned(kind="compare", arm={"kind": "ref", "ref": "main"}, scenarios=["order-status"])
    assert plan["ready"] is True and plan["arm"]["commit"] == head, plan["not_ready"]
    job = world.wait(world.start(plan["name"]).json["name"])
    assert remote.count() == 0, "a git the lab started connected to the remote"
    assert job["status"] == "failed", world.log(job["name"])
    assert world.job_file(job["name"])["failed"]["reason"] == "tool_failed"
    assert world.log(job["name"])[-1] == NOT_HELD, world.log(job["name"])


# ---------------------------------------------------------------- a tool's git reads the system's folder

@pytest.mark.parametrize("name", ELSEWHERE)
def test_no_child_the_server_starts_is_handed_where_another_repository_is(name: str, tmp_path: Path) -> None:
    """A tool run to its end, a job's Prove and a pin's check: none is handed a variable that
    points git at another repository, also when the setup declares it for its agent."""
    tools = importlib.import_module("poisson_labs.server._tools")
    jobs = importlib.import_module("poisson_labs.server._jobs")
    check = importlib.import_module("poisson_labs.pinned._check")
    own = {"PATH": os.environ["PATH"], "KEPT": "yes", name: "/somewhere/else"}
    assert tools.without_keys(own) == {"PATH": own["PATH"], "KEPT": "yes"}
    assert tools.without_keys(own, declared=[name]) == {"PATH": own["PATH"], "KEPT": "yes"}

    class Setup:
        model_key = None
        cloud: dict[str, Any] = {}

        def agent_env(self) -> list[str]:
            return [name]

        def host_rows(self) -> list[dict[str, Any]]:
            return []

    # What a job adds of its own: the limit on a recorded model call's attributes, lifted.
    assert jobs.child_environment(own, Setup()) == {"PATH": own["PATH"], "KEPT": "yes", jobs.SPAN_LIMIT_VARIABLE: jobs.SPAN_LIMIT}
    held = check.check_environ(tmp_path, own)
    assert name not in held and held.get("KEPT") == "yes"


def test_a_tool_started_with_git_dir_set_reads_the_systems_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The server is started from a shell that points git at another repository. A tool it runs
    in the system's folder asks its own git where it is: the answer is the system's folder."""
    tools = importlib.import_module("poisson_labs.server._tools")
    source, _ = _history(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    _git(other, "init", "-q", "-b", "main")
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / tools.TRACE).write_text('#!/bin/sh\nexec git rev-parse --show-toplevel\n', encoding="utf-8")
    (fake / tools.TRACE).chmod(0o755)
    monkeypatch.setattr(importlib.import_module("poisson_labs._tools"), "script_folder", lambda: str(fake))
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    monkeypatch.setenv("GIT_COMMON_DIR", str(other / ".git"))
    ran = tools.run(tools.TRACE, [], source)
    assert ran.code == 0, ran.err
    assert os.path.realpath(ran.out.strip()) == os.path.realpath(source)
