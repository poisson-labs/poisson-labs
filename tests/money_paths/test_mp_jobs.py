"""A job's log holds no part of a key, and a fix job checks its old side's target on the right file.

MPT.80 to MPT.89:

- A key's value read from any source (the keys folder, the environment, the system's `.env`)
  is removed from every log line before the line is cut to its length, so no part of a key
  survives a cut. The line is the failed job's last line, the one `Worker._last_line` builds
  from what Prove wrote to standard error.
- Prove 0.7.0 reports `target_file` as the file it imported its `target` from, the job's own
  `spec-old/rollout.py`, never inside the export; the check reads the setup's own
  `[entry] target` as the export resolves it.

Nothing here calls a model or spends: the jobs run F11's stand-in Prove against F11's loopback
stand-ins, and Prove 0.7.0 itself is run only as a dry run, which plans and starts nothing.
"""

from __future__ import annotations

import importlib.metadata
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import f11_system as system

ONE = ["order-status"]
#: A made-up key: its value is no key of any provider, and every run of it is distinct.
SECRET = "zqmp80-" + "7c4e1f0a9b3d5e2c8f6a4b1d0e9c7a5f3b2d1c0e"
CUT = 400


def pieces(value: str, size: int = 6) -> list[str]:
    return [value[i:i + size] for i in range(len(value) - size + 1)]


def holds_a_piece(text: str, value: str) -> str | None:
    """The first run of six characters of `value` found in `text`, or `None`."""
    return next((piece for piece in pieces(value) if piece in text), None)


def straddling(value: str, at: int = CUT) -> str:
    """An `error:` line with `value` starting a dozen characters before its `at`th character, so
    a cut at `at` keeps the first part of the value and drops the rest."""
    head = "error: the target refused its call with "
    filler = "x" * (at - 12 - len(head))
    line = head + filler + value + " and the sweep stopped"
    assert line.index(value) < at < line.index(value) + len(value)
    return line


def env_file_with(world: Any, name: str, value: str) -> None:
    """The system's `.env` gives `name` this value (and the environment gives it none)."""
    path = world.folder / ".env"
    kept = [line for line in (path.read_text(encoding="utf-8").splitlines() if path.exists() else [])
            if not line.strip().startswith(f"{name}=")]
    path.write_text("\n".join([*kept, f"{name}={value}"]) + "\n", encoding="utf-8")
    assert name not in os.environ


def failed_sweep(world: Any, stderr: str) -> dict:
    """A baseline whose sweep Prove ends with exit 3, `stderr` its last line."""
    plan = world.planned(kind="baseline", scenarios=ONE)
    assert plan["ready"] is True, plan["not_ready"]
    world.how(exit={"sweep": 3}, stderr=stderr)
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "failed", (job["status"], world.log(job["name"]))
    return job


# ---------------------------------------------------------------- MPT.80: a key from the system's .env

@pytest.mark.parametrize("where", ["in the line", "across the cut"])
def test_mpt_80_a_key_from_the_systems_env_file_is_kept_out_of_the_jobs_last_line(worlds: Any, where: str) -> None:
    """MPT.80: a key the job read from the system's `.env` (and nowhere else) that Prove writes
    to standard error is in no line of the job's log, not whole and not in part, whether it sits
    inside the line or across its 400th character."""
    world = worlds(environ={system.ORDERS_ENV: None})
    env_file_with(world, system.ORDERS_ENV, SECRET)
    line = f"error: the orders host refused key {SECRET} for order 7" if where == "in the line" else straddling(SECRET)
    job = failed_sweep(world, line)
    log = world.log(job["name"])
    for said in log:
        found = holds_a_piece(said, SECRET)
        assert found is None, f"the job's log holds {found!r} of the .env key: {said[-120:]!r}"
    assert not holds_a_piece(json.dumps(world.job(job["name"])), SECRET)


# ---------------------------------------------------------------- MPT.81: the cut comes after the redaction

SETUP = b"""schema = "poisson.setup/2"

[model]
client = "openai"

[[hosts]]
name = "openai"
url = "http://127.0.0.1:9/openai"
location = "header"
field = "Authorization"
format = "Bearer {key}"
env = "MP_TEST_MODEL_KEY"
"""


def test_mpt_81_a_key_across_the_400th_character_is_not_left_half_visible(monkeypatch: pytest.MonkeyPatch) -> None:
    """MPT.81: the key is removed before the line is cut to its 400 characters. A key in the
    environment whose value starts a dozen characters before the cut leaves no part of itself
    in the line `Worker._last_line` builds."""
    from poisson_labs.server import _jobs as jobs
    from poisson_labs.server import _setup as setups

    setup = setups.Setup(SETUP)
    assert setup.model_key == "MP_TEST_MODEL_KEY"
    monkeypatch.setenv("MP_TEST_MODEL_KEY", SECRET)
    line = straddling(SECRET)
    said = jobs.Worker._last_line(line.encode("utf-8"), setup)
    found = holds_a_piece(said, SECRET)
    assert found is None, f"the last line keeps {found!r} of the key, cut at {CUT}: ...{said[-60:]!r}"
    # The whole key inside the line is kept out as before.
    whole = f"error: the host refused {SECRET}"
    assert SECRET not in jobs.Worker._last_line(whole.encode("utf-8"), setup)


# ---------------------------------------------------------------- MPT.85: the old side's target, on the right file

def prove_version() -> str | None:
    try:
        return importlib.metadata.version("poisson-prove")
    except importlib.metadata.PackageNotFoundError:
        return None


def dry_run_document(tmp: Path, export: Path) -> dict:
    """The document real Prove 0.7.0 prints for the old side's dry run, on the sweep file the
    lab writes into the job's `spec-old/` (setup and code: the export). A dry run plans and
    starts nothing: no conversation runs, no store is written, no model is called."""
    from poisson_labs.runs import _spec as specs

    spec = specs.write(tmp / "jobs" / "fix-1" / "spec-old", setup=export / "poisson.toml", code=export,
                       scenarios=ONE, replicates_=69, cost=None)
    assert spec is not None
    env = {k: v for k, v in os.environ.items() if not any(w in k.upper() for w in ("KEY", "TOKEN", "SECRET"))}
    env.update(HOME=str(tmp / "home"), XDG_STATE_HOME=str(tmp / "xdg"), PYTHONDONTWRITEBYTECODE="1")
    store = tmp / "store"
    ran = subprocess.run([sys.executable, "-m", "poisson_prove", "sweep", "--dry-run", str(spec), "--replicates", "69",
                          "--max-mde", "0.3", "--json", "--store", str(store)],
                         cwd=str(export), capture_output=True, text=True, env=env, timeout=180)
    assert ran.returncode == 0, ran.stderr[-600:]
    assert not store.exists(), "the dry run wrote a store"
    doc = json.loads(ran.stdout)
    assert doc["schema"] == "poisson-prove.sweep/1" and doc["verdict"] == "plan", doc.get("verdict")
    return doc


def test_mpt_85_the_old_sides_check_reads_the_setups_target_not_the_rollouts_file(tmp_path: Path) -> None:
    """MPT.85: Prove 0.7.0's `target_file` is the job's own `spec-old/rollout.py`, which is
    never inside the export. The check reads the setup's `[entry] target` as the export
    resolves it: with the export holding the target's module the old side ran the old code
    (`target_outside` is false); with the target's module reached through the export to a
    folder outside it, it did not."""
    from poisson_labs.fix import _job as fix_job

    if not (prove_version() or "").startswith("0.7."):
        pytest.skip(f"needs Prove 0.7.0 installed; found {prove_version()}")
    export = tmp_path / "jobs" / "fix-1" / "old"
    export.mkdir(parents=True)
    system.lay(export, provider="http://127.0.0.1:9", orders="http://127.0.0.1:9", commit=False)
    doc = dry_run_document(tmp_path, export)
    # What 0.7.0 reports: the rollout's file in the job's folder, outside the export.
    assert Path(doc["target_file"]).name == "rollout.py"
    assert Path(doc["target_file"]).parent.name == "spec-old"
    assert not Path(doc["target_file"]).resolve().is_relative_to(export.resolve())

    assert fix_job.target_outside(doc, export) is False, (
        "the old side's target (`[entry] target = \"agent.app:answer\"`, inside the export) was judged outside it, "
        f"from Prove's target_file {doc['target_file']}")

    # The same target reached through the export to a folder outside it: outside.
    elsewhere = tmp_path / "working-tree"
    (export / "agent").rename(elsewhere)
    (export / "agent").symlink_to(elsewhere, target_is_directory=True)
    assert fix_job.target_outside(doc, export) is True, "a target loaded from outside the export was judged inside it"
