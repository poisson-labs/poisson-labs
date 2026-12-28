"""The world of these tests: the workflow tests' world (`tests/f22_workflows/f22_world.py`), its
local server and its git, on the made-up desk of `f21_repos.py`.

A job here runs for real: the lab's server starts it, the lab's harness runs the agent in Prove's
stand-in (`standins/prove_cli.py`), and the run's record is read from the server. The agent calls
no model.

The fixture that serves the shared contract puts a stand-in of its own in the place of the engine
that answers for a folder. These tests are of the lab's own, so a world here puts that back.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import f11_support as s
import f21_repos as repos
import f21_rules as rules
import f22_world
import measured as measure
from f0_support import q, until

from poisson_labs.server import engines

HERE = Path(__file__).resolve().parent
NO_VERSION = {"agent_version": None, "not_versioned": None, "not_versioned_files": None}


class World(f22_world.World):
    """`place`, `doc`, `files` and `here` are the desk's. `python` is a list of folders put on the
    agent's `PYTHONPATH`, first to last; `saves` lets Python keep the bytecode it makes."""

    def __init__(self, tmp: Path, *, place: str = "", doc: Mapping[str, Any] | None = None, steps: Mapping[str, str] | None = None,
                 files: Mapping[str, str] | None = None, here: str | None = repos.REPO, store: str | None = None,
                 python: Sequence[Path] = (), saves: bool = False, change: Any = None,
                 proposed: Callable[[Path], dict[str, Any]] | None = None) -> None:
        real = engines.identity
        self.desk: repos.Desk | None = None
        self.python, self.saves, self.here = list(python), saves, here
        super().__init__(tmp, place=place, store=store)
        engines.identity = real
        for path in sorted(self.top.rglob("*"), reverse=True):
            if ".git" not in path.relative_to(self.top).parts and not self._kept(path):
                path.rmdir() if path.is_dir() and not path.is_symlink() else path.unlink()
        self.desk = repos.Desk(self.top, place=place, doc=None if proposed else self._document(doc, steps, change), files=files, here=here,
                               proposed=None if proposed is None else lambda folder: self._at_the_provider(proposed(folder)))
        self.accept()
        self.backend.restart()

    def _document(self, doc: Mapping[str, Any] | None, steps: Mapping[str, str] | None, change: Any) -> dict[str, Any]:
        held = self._at_the_provider(repos.document(steps=steps, place=self.place) if doc is None else dict(doc))
        if change is not None:
            change(held)
        return held

    def _at_the_provider(self, doc: dict[str, Any]) -> dict[str, Any]:
        """The setup with its model host the stand-in on this machine, under the tests' own key."""
        doc["hosts"][0].update(url=self.provider.url() + "/openai", env=repos.KEY_ENV)
        return doc

    def _kept(self, path: Path) -> bool:
        """What the server has of its own in the folder: the store, and the lab's `.poisson/`."""
        own = (self.tools.store, self.folder / ".poisson")
        return any(path == one or one in path.parents or path in one.parents for one in own)

    def accept(self) -> None:
        super().accept()
        if self.desk is not None:
            self.desk.register(self.here)

    def _watched_prove(self) -> None:
        super()._watched_prove()
        self.how_file, self.saw_file = self.notes / "how.json", self.notes / "saw.jsonl"
        self.saw_file.write_text("", encoding="utf-8")
        self.put_prove()

    def put_prove(self) -> None:
        """Prove's command: the stand-in of this folder, with what a test says of its Python."""
        path = ":".join([*map(str, self.python), str(s.SITE)])
        self._command("poisson-prove", ("unset PYTHONDONTWRITEBYTECODE\n" if self.saves else "")
                      + f'PYTHONPATH="{path}${{PYTHONPATH:+:$PYTHONPATH}}" F11_SEEN="{self.seen_file}" '
                      f'F21_HOW="{self.how_file}" F21_SEEN="{self.saw_file}" F21_NOTES="{self.notes}" '
                      f'exec "{sys.executable}" "{HERE / "standins" / "prove_cli.py"}" "$@"')

    def script(self, **how: Any) -> None:
        """How the stand-in runs the conversations from now on; nothing for as it always does."""
        self.how_file.write_text(json.dumps(how), encoding="utf-8")

    def saw(self, what: str) -> list[dict[str, Any]]:
        """What the agent wrote down of itself."""
        lines = [json.loads(line) for line in self.saw_file.read_text(encoding="utf-8").splitlines()]
        return [line for line in lines if line["what"] == what]

    # ---- the setup

    def change(self, edit: Any) -> None:
        """Change the setup file as a person does, and accept it."""
        assert self.desk is not None
        edit(self.desk.doc)
        self.desk.write()
        self.accept()

    def says(self, **steps: str) -> None:
        """Give scenarios these inputs, adding the ones the setup does not hold."""

        def edit(doc: dict[str, Any]) -> None:
            held = {row["id"]: row for row in doc["scenarios"]}
            for name, text in steps.items():
                if name not in held:
                    doc["scenarios"].append({"id": name, "input": text})
                    doc["axes"]["scenario"]["values"].append(name)
                else:
                    held[name]["input"] = text

        self.change(edit)

    # ---- runs

    def smoke(self, *scenarios: str) -> dict[str, Any]:
        """One conversation of each of these scenarios on the folder as it stands: the run's record."""
        _, job = self.run(kind="smoke", scenarios=list(scenarios) or ["one"])
        assert job["status"] == "done", (job, self.log(job["name"]))
        return self.records(job["name"])[0]

    def job_of(self, kind: str, **more: Any) -> dict[str, Any]:
        """A finished job of one of the three kinds that write runs."""
        _, job = self.run(kind=kind, **more)
        assert job["status"] == "done", (job, self.log(job["name"]))
        return job

    def entry(self, record: Mapping[str, Any]) -> dict[str, Any]:
        """What the job's own file keeps of a run."""
        for file in sorted((self.home / "jobs").glob("*/job.json")):
            for run in json.loads(file.read_text(encoding="utf-8")).get("runs") or []:
                if run.get("name") == record["name"]:
                    return dict(run)
        raise AssertionError(f"no job holds {record['name']}")

    def here_now(self) -> dict[str, Any]:
        """The server's answer to which agent version the folder holds."""
        return dict(self.api.get(f"/systems/{q(self.sys)}/agent-version").must_be(200).json)

    def answered(self) -> dict[str, Any]:
        """The system's full run, as the server serves it."""
        return dict(self.api.get(f"/systems/{q(self.sys)}/baseline").must_be(200).json)

    def version(self, ref: str, **query: str) -> dict[str, Any]:
        return dict(self.api.get(f"/systems/{q(self.sys)}/agent-versions/{q(ref)}", query=query or None).must_be(200).json)

    def result(self, record: Mapping[str, Any]) -> dict[str, Any]:
        """The result record that holds a run, as the send preview shows it."""
        return dict(self.api.get(f"/results/{q(record['name'])}/preview", query={"system": self.sys}).must_be(200).json)

    def edits(self, path: str, line: str) -> None:
        repos.put(self.folder, path, (self.folder / path).read_text(encoding="utf-8") + line)


def said(record: Mapping[str, Any]) -> tuple[Any, Any, Any]:
    """What a run's served record says of its agent version: the version, the reason there is none,
    and the files behind that reason. A key that is not there is the test's failure, by name."""
    missing = [key for key in NO_VERSION if key not in record]
    assert not missing, f"the record of {record['name']} has no {', '.join(missing)}"
    return record["agent_version"], record["not_versioned"], record["not_versioned_files"]


def none_for(reason: str, *files: str, count: int | None = None) -> tuple[Any, Any, Any]:
    """`said` of a run with no version: its reason, and the files a person can see to."""
    return None, reason, {"count": len(files) if count is None else count, "first": sorted(files)} if files else None


def kept(world: World, record: Mapping[str, Any]) -> dict[str, Any]:
    """The version a job keeps for a run: its whole identity, held against the digest beside it
    and against what the server says of the run. A run with none is the test's failure, by its
    reason."""
    why = [record.get(key) for key in ("not_versioned", "not_versioned_files") if record.get(key) is not None]
    assert record["agent_version"] is not None, f"the run {record['name']} has no agent version: {why}"
    version, reason, files = said(record)
    assert (reason, files) == (None, None)
    held = dict(world.entry(record)["agent_version"])
    digest = rules.digest(held["identity"])
    assert held["digest"] == digest
    assert (version["id"], version["short"]) == (rules.id_of(digest), digest[:8])
    return held


def digest_of(world: World, record: Mapping[str, Any]) -> str:
    return str(kept(world, record)["digest"])


__all__ = ["NO_VERSION", "World", "digest_of", "kept", "measure", "none_for", "said", "until"]
