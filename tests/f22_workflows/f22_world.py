"""The world of these tests: the runs tests' world (`tests/f11_runs/f11_world.py`), served by the
local server through its loader, on the stand-in system of `f22_repos.py` in a repository of its
own.

The server and every tool it starts see a home folder made for the test, no configuration of the
machine's or the person's, and a git that writes down each command and can fetch from this disk
alone. Prove is the runs tests' stand-in, which calls each conversation for real through the lab's
gateway to loopback hosts, and which writes down what each sweep was given
(`standins/prove_cli.py`).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

import f0_support
import f11_support as s
import f11_world
import f22_repos as repos
import lab_hosts
import measured as measure
from f0_support import q, until

HERE = Path(__file__).resolve().parent
STANDINS = HERE / "standins"
F15 = HERE.parent / "f15_fix"
#: What a run's record says of what it measured, by its keys.
MEASURED = ("tree", "setup_sha256", "pinned_date", "repos", "repeats")
ONE = ["order-status"]
BOTH = ["order-status", "refund-simple"]


class World(f11_world.World):
    """`place` is the system's folder in its repository, `""` for the top of it. `store` is the
    folder of the system's own Prove store when it lies in the system's folder: `prove-runs`, where
    Prove puts it, or another the environment names; `None` for one outside the repository.
    `others` names repositories the setup declares beside its own, each a repository on this disk."""

    def __init__(self, tmp: Path, *, place: str = "", store: str | None = None, conversations: Sequence[str] = ("order-status",),
                 axes: Mapping[str, Any] | None = None, pin: Mapping[str, Any] | None = None, others: Sequence[str] = ()):
        self.person = tmp.parent / f"{tmp.name}-person"            # the person's home folder
        self.person.mkdir(parents=True)
        self.notes = tmp.parent / f"{tmp.name}-notes"              # what the stand-ins write down, and the test's hold
        self.notes.mkdir()
        self.real_git = shutil.which("git")
        assert self.real_git, "git must be on PATH"
        super().__init__(tmp, measured=False, environ={
            "HOME": str(self.person), "XDG_CONFIG_HOME": None, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": None,  # type: ignore[dict-item]
            "GIT_CONFIG_SYSTEM": None})  # type: ignore[dict-item]
        self.top = self.person / "shop"
        self.place = place
        self.others = {name: self.person / name for name in others}
        for name, folder in self.others.items():
            repos.repository(folder, {"rules.py": f'"""The rules of {name}. Made up."""\n'})
        self.folder = repos.lay_shop(self.top, place, provider=self.provider.url(), orders=self.orders_url,
                                     conversations=conversations, axes=axes, pin=pin, others=others)
        repos.commit(self.top, "the shop")
        if store is not None:
            self._setenv("POISSON_PROVE_STORE", None if store == "prove-runs" else str(self.folder / store))
            self.tools.store = self.folder / store
            self.tools.store.mkdir()
        self._watched_prove()
        self._watched_git()
        self._trace()
        self.api.post("/systems", {"dir": str(self.folder)}).must_be(201)
        self.sys = repos.SYSTEM
        self.accept()
        self.measuring = f"{self.sys}-measured-1"
        measure.file_job(home=self.home, store=self.tools.store, folder=self.folder, install=self.backend.install, system=self.sys,
                         name=self.measuring, at=self.backend.clock(), plan=False, laid=False)
        self.backend.restart()

    def accept(self) -> None:
        """Accept the setup file as it stands, as a person does at `poisson approve`, and agree to
        where its hosts send their keys. The registration names the folder of every declared
        repository, the system's own (`here`) among them."""
        lab = self.folder / ".poisson" / "lab"
        lab.mkdir(parents=True, exist_ok=True)
        file = self.folder / "poisson.toml"
        (lab / "registration.json").write_text(json.dumps({
            "schema": "poisson.lab.registration/1", "here": "cs-agents",
            "repos": {"cs-agents": str(self.top), **{name: str(at) for name, at in self.others.items()}},
            "setup_sha256": repos.sha256(file.read_bytes()), "accepted_at": "2026-11-21T00:00:00Z"}, indent=2) + "\n", encoding="utf-8")
        lab_hosts.accept(self.home, self.folder)
        lab_hosts.agree(self.home, self.folder)

    # ---- the stand-ins

    def _watched_prove(self) -> None:
        self.starts_file, self.hold_file = self.notes / "starts.jsonl", self.notes / "hold.json"
        self.starts_file.write_text("", encoding="utf-8")
        self._command("poisson-prove", f'PYTHONPATH="{s.SITE}${{PYTHONPATH:+:$PYTHONPATH}}" F11_SEEN="{self.seen_file}" '
                                       f'F22_STARTS="{self.starts_file}" F22_HOLD="{self.hold_file}" '
                                       f'exec "{sys.executable}" "{STANDINS / "prove_cli.py"}" "$@"')

    def _watched_git(self) -> None:
        self.git_file, self.machine = self.notes / "git.txt", self.notes / "machine-attributes"
        self._command("git", '{ printf "GIT\\n"; for a in "$@"; do printf "ARG %s\\n" "$a"; done; } >> ' f'"{self.git_file}"\n'
                             "GIT_ALLOW_PROTOCOL=file; export GIT_ALLOW_PROTOCOL\n"
                             f'if [ -f "{self.machine}" ]; then exec "{sys.executable}" "{STANDINS / "git_machine.py"}" '
                             f'"{self.real_git}" "{self.machine}" "$@"; fi\n'
                             f'exec "{self.real_git}" "$@"')

    def _trace(self) -> None:
        """The fix tests' stand-in Trace, answering one document of theirs to `fix-check`."""
        documents = self.tools.data / "f15" / "documents" / "trace"
        documents.mkdir(parents=True)
        shutil.copyfile(F15 / "documents" / "trace" / "different_less.json", documents / "different_less.json")
        (self.tools.data / "f15" / "trace.json").write_text(json.dumps({"document": "trace/different_less.json", "exit": 0}), encoding="utf-8")
        theirs = f0_support.local_server.STANDINS / "trace_cli.py"
        self._command("poisson-trace", f'POISSON_F15_TRACE_STANDIN="{theirs}" exec "{sys.executable}" "{F15 / "standins" / "trace_cli.py"}" "$@"')

    def _command(self, name: str, body: str) -> None:
        file = self.tools.bin / name
        new = file.with_name(f"{name}.new")
        new.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        new.chmod(0o755)
        os.replace(new, file)

    # ---- the repository, as the person changes it

    def path(self, name: str) -> str:
        """A path of the system's folder, from the repository's top."""
        return f"{self.place}/{name}" if self.place else name

    def edit(self, path: str, line: str) -> None:
        repos.add_line(self.top, path, line)

    # ---- runs

    def starts(self) -> list[dict[str, Any]]:
        """What each sweep that ran was given, in order."""
        return [json.loads(line) for line in self.starts_file.read_text(encoding="utf-8").splitlines()]

    def in_store(self) -> set[str]:
        return {one.name for one in self.tools.store.iterdir() if one.is_dir()}

    def record(self, name: str) -> dict[str, Any]:
        """A run's record as the server serves it: what it says of what it measured is the same by
        its name and in the list."""
        record = self.api.get(f"/runs/{q(name)}").must_be(200).json
        listed = next(one for one in self.api.items(f"/systems/{self.sys}/runs") if one["name"] == name)
        for key in ("role", "commit", *MEASURED):
            assert record.get(key, ...) == listed.get(key, ...), f"{name} is served with two values of {key}"
        return dict(record)

    def records(self, job: str) -> list[dict[str, Any]]:
        """The records of a job's runs, in the order the job made them."""
        return [self.record(run["name"]) for run in self.job_file(job)["runs"]]

    def ran_as(self, record: Mapping[str, Any], key: str) -> str:
        """What a run's own conversations say of themselves, each written by the harness as it ran:
        the digest of the setup file it loaded (`setup_sha256`), or the date it ran on
        (`pinned_date`). One value for the whole run."""
        said = {row["meta"]["lab"][key] for row in self.stored(record["prove"]["run_id"])}
        assert len(said) == 1, f"the run's conversations say {len(said)} values of {key}"
        return str(said.pop())

    def today(self) -> str:
        """The day it is on the server's clock, in UTC."""
        return self.backend.clock().date().isoformat()

    def full_run(self, scenarios: Sequence[str] | None = None) -> dict[str, Any]:
        """A full run of the folder as it stands, and its record."""
        job = self.baseline(scenarios=None if scenarios is None else list(scenarios))
        return self.records(job["name"])[-1]

    def on_commit(self, kind: str, sha: str, *, other: str = "working_tree") -> tuple[dict[str, Any], int]:
        """Run a job of this kind with one side on a commit: the finished job, and which of the
        job's runs is that side's. A comparison's changed side, an experiment's side `a` or `b`, or
        a fix check's old side."""
        if kind == "compare":
            _, job = self.run(kind="compare", arm={"kind": "ref", "ref": sha}, scenarios=ONE)
            return job, 0
        if kind == "fix":
            failing = next(one["name"] for one in self.api.items(f"/systems/{self.sys}/runs") if one["role"] == "baseline")
            _, job = self.run(kind="fix", failing_from=failing, base=sha, max_mde="0.10")
            return job, 0
        side = kind.rsplit(" ", 1)[1]
        arms = {"a": {"kind": other}, "b": {"kind": other}, side: {"kind": "ref", "ref": sha}}
        _, job = self.run(kind="experiment", arms=arms, scenarios=ONE, max_mde="0.10")
        return job, "ab".index(side)

    def hold(self, conversation: str, *, tone: str | None = None, after: int = 0) -> None:
        """Hold the next run in one conversation's cell, once `after` repeats of it have ended."""
        self.hold_file.write_text(json.dumps({"message": repos.CONVERSATIONS[conversation], "tone": tone, "after": after}), encoding="utf-8")

    def release(self) -> None:
        self.hold_file.unlink()

    def until_held(self) -> None:
        until(lambda: self.seen("held"), 60)

    def started(self, **body: Any) -> str:
        """Plan a job and start it, and give back its name while it runs."""
        plan = self.planned(**body)
        assert plan["ready"] is True, plan["not_ready"]
        return str(self.start(plan["name"]).must_be(202).json["name"])

    def ended(self, job: str) -> dict[str, Any]:
        return self.wait(job, 120)

    # ---- a job's kept record

    def rewrite(self, job: str, change: Any) -> None:
        """Change a job's kept runs where the lab keeps them, as an earlier version left them, and
        start the server again on them."""
        file = self.job_folder(job) / "job.json"
        held = json.loads(file.read_text(encoding="utf-8"))
        for run in held["runs"]:
            change(run)
        file.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
        self.backend.restart()

    def close(self) -> None:
        self.hold_file.unlink(missing_ok=True)
        super().close()


def said(record: Mapping[str, Any], *keys: str) -> Any:
    """What a record says under these keys. A key that is not there is the test's failure, by
    name."""
    missing = [key for key in keys if key not in record]
    assert not missing, f"the record of {record['name']} does not say {', '.join(missing)}"
    return record[keys[0]] if len(keys) == 1 else tuple(record[key] for key in keys)
