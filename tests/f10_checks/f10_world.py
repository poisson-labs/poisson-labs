"""A world for F10's lanes S and E: the contract fixture, loaded and served in the test's own
process by the lab's own local server through its loader (`tests/f0_server/f0_support.py`'s
`Lab`), and a runner whose workspace is the system's folder and whose lab home names that server.

Nothing is stood in but GitHub (`f10_support.GitHub`), Prove (the action loop's shared
stand-in, `tests/action_loop/prove_cli.py`, with this folder's fixture `f10_prove.py`), Trace and
the change library, which the loader stands in. Prove's `diff/1` and `check/1` are laid by the
tests as the stand-in's default documents. No model is called and nothing leaves loopback.
"""

from __future__ import annotations

import json
import sys
import zipfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import f0_support
import f10_backend as b
import f10_support as s
import f10_text as t
from f0_support import q

HERE = Path(__file__).resolve().parent
PROVE = HERE.parent / "action_loop" / "prove_cli.py"
PROVE_FIXTURE = HERE / "f10_prove.py"


def reader() -> Any:
    import poisson_labs.result_file as module

    return module.read_result


class World:
    """`options` are the loader's switches (`register=False` leaves the home with no system)."""

    def __init__(self, tmp: Path, scene: str = "base", *, mutate: Callable[[Path], None] | None = None, workflow: str | None = "default",
                 runner: bool = True, **options: Any) -> None:
        self.tmp = tmp
        options.setdefault("engines", {"read_result": reader()})
        self.lab = f0_support.Lab(tmp / "lab", scene, mutate=mutate, **options)
        self.api, self.fx, self.backend, self.folder = self.lab.api, self.lab.fx, self.lab.backend, self.lab.folder
        self.system = self.fx.system
        self.scenarios = list(self.backend.manifest["system"]["scenarios"])
        if options.get("register") is False or options.get("file_records") is False:
            self.measure()
        command = self.lab.tools.bin / "poisson-prove"
        command.write_text(f'#!/bin/sh\nPOISSON_PROVE_FIXTURE="{PROVE_FIXTURE}" exec "{sys.executable}" "{PROVE}" "$@"\n', encoding="utf-8")
        command.chmod(0o755)
        self.prove(replicates=3)
        self.github = s.GitHub()
        self.runner: s.Runner | None = None
        self.head: str | None = None
        if runner:
            s.git(self.folder, "checkout", "-q", "-B", "main")
            self.runner = s.Runner(tmp / "runner", github=self.github, address=self.backend.address, token=self.backend.token,
                                   workspace=self.folder, home=tmp / "runner-home", workflow=workflow)
            (self.runner.home / "install").write_text(f0_support.TEST_INSTALL + "\n", encoding="utf-8")
            self.lay(s.REACHED_3)
            self.verdict("worse", False, scenarios=self.scenarios[:3])

    def close(self) -> None:
        self.lab.close()
        self.github.close()

    def measure(self) -> None:
        """Put one finished conversation of each scenario on record in a home the loader filed no
        job in, so the first baseline a runner plans there is priced: a live plan is ready only
        when its scenarios are measured. The lines are laid in a filed job that the lab did not
        start and that has no plan, with their rows in the job's own store, and the server is
        started again to read them."""
        import measured

        name = f"{self.system}-measured-1"
        if measured.file_job(home=self.lab.home, store=self.lab.home / "jobs" / name / "store", folder=self.folder,
                             install=self.backend.install, system=str(self.system), name=name, at=self.backend.clock(),
                             plan=False, usage=measured.FREE):
            self.backend.restart()

    # ---- what the stand-ins say

    def prove(self, **config: Any) -> None:
        """Script the stand-in Prove (see `f10_prove.py`)."""
        file = self.lab.tools.data / "f10.json"
        held = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
        held.update(config)
        file.write_text(json.dumps(held), encoding="utf-8")
        provider = getattr(self.backend, "provider", None)
        if provider is not None:
            # What a conversation of a run costs is what the stand-in provider answers at, since
            # the job's gateway prices it and holds the cap.
            provider.script = {"default": {"cost_usd": str(held.get("cost_each", "0.01"))}, "scenarios": {}}

    def sweeps(self, dry: bool | None = False) -> list[dict[str, Any]]:
        log = self.lab.tools.folder / "f10-sweeps.jsonl"
        out = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
        return [one for one in out if dry is None or one["dry"] is dry]

    def lay(self, outcomes: Mapping[str, str], **how: Any) -> dict[str, Any]:
        """DWN1's answer to the `pull_request` question, which the loader's stand-in for the
        change library reads from the fixture's own file."""
        case = next(c for c in self.backend.manifest["upstream"]["cases"] if c["case"] == "pull_request")
        doc = b.envelope(s.ENVELOPE, outcomes, **how)
        (self.backend.fixture / case["envelope"]).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        return doc

    def verdict(self, word: str | None, passed: bool | None, **how: Any) -> dict[str, Any]:
        """What the stand-in Prove prints for the `diff` and the `check` of any two runs from now on."""
        doc = b.plain(b.diff(word, **how))
        data = self.lab.tools.data
        (data / "diff_default.json").write_text(b.dumps(b.diff(word, **how), indent=2) + "\n", encoding="utf-8")
        held = b.check(passed, verdict=word or "worse")
        (data / "check_default.json").write_text(json.dumps(held if held is not None else {"schema": "poisson-prove.check/1"}, indent=2) + "\n",
                                                 encoding="utf-8")
        return doc

    # ---- the workflow's runs

    def baseline(self, **how: Any) -> s.Done:
        """A person starts the workflow by hand with `run: baseline` on `main`."""
        assert self.runner is not None
        self.runner.run_id += 1
        self.runner.dispatch("baseline")
        return self.runner.run(**how)

    def branch(self, name: str = s.BRANCH, files: Mapping[str, str | None] | None = None, **how: Any) -> str:
        assert self.runner is not None
        files = files if files is not None else {"agent/tools.py": (self.folder / "agent" / "tools.py").read_text(encoding="utf-8") + f"\n# {name}\n"}
        self.head = self.runner.branch(name, files, **how)
        return self.head

    def check(self, branch: str = s.BRANCH, *, number: int = 7, env: Mapping[str, Any] | None = None, **how: Any) -> s.Done:
        """A pull request from `branch` is opened, and the workflow's step runs."""
        assert self.runner is not None
        self.runner.run_id += 1
        self.runner.pull_request(branch, number=number, **how)
        self.head = self.runner.head
        return self.runner.run(env=env, timeout=180)

    # ---- the server, asked by the test itself (as the `cli` client)

    def jobs(self) -> list[dict]:
        return self.api.items("/jobs")

    def job(self, name: str) -> dict:
        return self.api.get(f"/jobs/{q(name)}").must_be(200).json

    def plans(self) -> list[dict]:
        return self.api.items(f"/systems/{q(self.system)}/plans")

    def made(self, kind: str) -> list[dict]:
        """The jobs of this kind the `action` client started, oldest first."""
        return sorted((j for j in self.jobs() if j["kind"] == kind and (j.get("started") or {}).get("client") == "action"),
                      key=lambda j: j["created_at"] + j["id"])

    def comparison(self, name: str) -> dict:
        return self.api.get(f"/comparisons/{q(name)}").must_be(200).json

    def pairs(self, name: str) -> list[dict]:
        return self.api.items(f"/comparisons/{q(name)}/rows")


def zipped(folder: Path, dest: Path, *, layout: str = "folders") -> Path:
    """A result file from a run's `poisson-result/` folder, as GitHub would serve the artifact.

    folders   one top-level folder for each system (what `upload-artifact` makes of the folder)
    root      the one system's files at the zip's root
    nested    a zip whose only entry is the `folders` zip"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    systems = sorted(p for p in folder.iterdir() if p.is_dir())
    inner = dest if layout != "nested" else dest.with_name(dest.stem + "-inner.zip")
    with zipfile.ZipFile(inner, "w", zipfile.ZIP_DEFLATED) as z:
        for system in systems:
            for file in sorted(system.rglob("*")):
                if file.is_file():
                    rel = file.relative_to(system).as_posix()
                    z.write(file, rel if layout == "root" else f"{system.name}/{rel}")
    if layout == "nested":
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(inner, "poisson-result.zip")
        inner.unlink()
    return dest
