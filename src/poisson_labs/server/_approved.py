"""What a person's yes to a plan covers, and whether it still stands when the plan's job starts.

A plan is made from the setup file, from the files its scenarios name and, for a pin of a finding,
from the finding's own file. What each of them held is kept beside the plan, with the size the plan
was priced at, and comes back with it when the server is started again. A job waits its turn, and a
run of two sides reads those files once for each side: each time, before anything is paid for, they
are held against what was kept. The baseline a comparison and a fix check are paired with is the one
their plan names, whatever baseline was made since."""

from __future__ import annotations

import contextlib
import os
from pathlib import Path
from typing import Any

from . import _files as files
from . import _runs as runs
from . import _wire as wire

#: What a plan, and a job that waited, say when the setup file is another than the plan's.
SETUP_CHANGED = wire.Refuse("refused", "setup_changed").sentence
#: What they say when it is a file one of its scenarios names, and the finding a pin was planned from.
SCENARIO_CHANGED = "A file of a scenario changed after this plan was made, so it is not the plan you approved. Plan again."
FINDING_CHANGED = "The finding's file changed after this plan was made, so it is not the plan you approved. Plan again."

#: The kind of plan whose job reads a commit, and nothing of the folder as it stands.
FROM_A_COMMIT = "demo_recording"


def setup_digest(folder: Path) -> str | None:
    """The digest of the setup file's bytes as it stands, `None` for a file that is not there."""
    try:
        return wire.sha256_hex((folder / files.SETUP_NAME).read_bytes())
    except OSError:
        return None


def runs_the_folder(plan: dict[str, Any]) -> bool:
    """Whether any side of a plan's run is the folder as it stands, whose scenario files it reads. A
    side that runs a commit reads the ones that commit holds."""
    kind = plan.get("kind")
    if kind == FROM_A_COMMIT:
        return False
    if kind == "experiment":
        sides = (plan.get("experiment") or {}).get("arms") or {}
        return any((side or {}).get("kind") != "ref" for side in sides.values())
    return (plan.get("arm") or {}).get("kind") != "ref"


def made_from(folder: Path, plan: dict[str, Any], held: dict[str, str] | None = None) -> dict[str, Any]:
    """The digest of each scenario the plan covers, its files' bytes in it, and the finding's. `held`
    is the scenarios' digests where they were read already. A finding is read only inside the
    system's folder, as it was when the plan was made."""
    held = {} if not runs_the_folder(plan) else runs.digests(folder) if held is None else held
    finding = (plan.get("does") or {}).get("finding")
    found = None
    if isinstance(finding, str) and Path(os.path.realpath(finding)).is_relative_to(os.path.realpath(folder)):
        with contextlib.suppress(OSError):
            found = wire.sha256_hex(Path(finding).read_bytes())
    return {"scenarios": {one: held[one] for one in plan.get("covers") or [] if one in held}, "finding": found}


def changed(held: dict[str, Any], folder: Path) -> str | None:
    """Why the plan a stored entry holds is no longer the one a person said yes to: a file it was
    made from is another one now. `None` when each is as it was. A plan stored before these were
    kept is asked only what it holds, and a scenario or a finding that could not be read then or cannot
    be now is left to what the job says of it."""
    if held["plan"].get("kind") != FROM_A_COMMIT and "setup_sha256" in held and held["setup_sha256"] != setup_digest(folder):
        return SETUP_CHANGED
    then = held.get("made_from")
    if not isinstance(then, dict):
        return None
    now = made_from(folder, held["plan"])
    before = then.get("scenarios") or {}
    if any(now["scenarios"][one] != before[one] for one in before if one in now["scenarios"]):
        return SCENARIO_CHANGED
    return FINDING_CHANGED if None not in (now["finding"], then.get("finding")) and now["finding"] != then["finding"] else None


def baseline(lab: Any, plan: dict[str, Any]) -> dict[str, Any] | None:
    """The baseline job a comparison or a fix check is paired with: the one whose run its plan
    names. `None` when that run is no longer there; the newest for a plan that names none."""
    named = (plan.get("does") or {}).get("against")
    newest = lab.baseline_job(plan["system"])
    if not isinstance(named, str) or (newest is not None and newest["runs"][0].get("name") == named):
        return newest  # type: ignore[no-any-return]
    return next((held for held in lab.jobs_of(plan["system"])
                 if held["job"].get("kind") == "baseline" and held["job"].get("status") == "done" and held.get("runs")
                 and held["runs"][0].get("name") == named), None)


def follow_setup(lab: Any, slug: str, before: str | None, after: str) -> None:
    """The lab itself wrote the setup file, and nothing of what a run is: a line number a decision
    cites, or whether results are sent. The plans made from the file as it was follow the write."""
    for name, held in list(lab.plans.items()):
        plan = held["plan"]
        if plan.get("system") == slug and held.get("setup_sha256") == before is not None and plan.get("replaced_by") is None \
                and (lab.jobs.get(name, {}).get("job") or {}).get("status") not in ("done", "stopped", "failed"):
            held["setup_sha256"] = after
            lab.save_plan(name)
