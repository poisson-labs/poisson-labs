"""The two trees a demo recording runs on: the fork's source commit exported with
`git archive`, twice, and the planted change applied to the second by `git apply`, in a folder
that is no checkout.

The registered checkout is only read: `git archive` and `git rev-parse` are asked there, through
the run layer's own five commands. The patch is applied in the export, in the lab's own folder,
and nowhere else; it is never applied to the checkout and never twice to one tree.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Any

from poisson_labs import scenario_files
from poisson_labs.runs import _arms as arms
from poisson_labs.runs import _git as git

BASE, CHANGE = "base", "change"
TREES = "trees"
SETUP_NAME = "poisson.toml"
APPLY_TIMEOUT = 60


def digests(root: Path) -> dict[str, str]:
    """Every file of a tree by its path from the tree's top, with the SHA-256 of its bytes. A
    link is named by where it points, never followed."""
    out: dict[str, str] = {}
    for top, dirs, names in os.walk(root, followlinks=False):
        for name in [*names, *[d for d in dirs if os.path.islink(os.path.join(top, d))]]:
            path = Path(top) / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                out[rel] = "link:" + hashlib.sha256(os.readlink(path).encode("utf-8", "surrogateescape")).hexdigest()
            else:
                out[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def differ(base: Path, change: Path) -> list[str]:
    """The files that are not the same in the two trees: changed, added or removed."""
    one, other = digests(base), digests(change)
    return sorted(name for name in set(one) | set(other) if one.get(name) != other.get(name))


def apply(tree: Path, patch: str) -> bool:
    """Apply one unified diff to an exported tree with `git apply`, the tree as its working
    folder. git is told to look no higher for a repository than the tree's own parent, so the
    patch is applied to the files of the tree and to no index. `False` when git refuses it."""
    env = {**git.environment(), "GIT_CEILING_DIRECTORIES": str(tree.parent)}
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(name, None)
    try:
        done = subprocess.run([git.GIT, "apply", "--whitespace=nowarn", "-"], cwd=str(tree), input=patch.encode("utf-8"),  # noqa: S603
                              capture_output=True, timeout=APPLY_TIMEOUT, env=env)
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


class Refused(Exception):
    """The trees could not be made as the plan says. `reason` is the plan's reason word, and
    `data` what the reason names, as data: the one file, or the count of files."""

    def __init__(self, reason: str, **data: Any) -> None:
        super().__init__(reason)
        self.reason, self.data = reason, data


def export(checkout: Path, commit: str, into: Path) -> None:
    """Make `into/base` and `into/change`: the commit exported twice with `git archive`, each
    made new. Raises `Refused("tool_failed")` when git could not export it."""
    if not arms.export(checkout, commit, into / BASE) or not arms.export(checkout, commit, into / CHANGE):
        raise Refused("tool_failed")


def plant(into: Path, patch: str) -> str:
    """Apply the patch to `into/change`, once, and give the one file it changes, as its path
    from the tree's top.

    Raises `Refused("patch_refused", …)` when the patch does not apply, changes no file or more
    than one (`count`), or changes the setup file or a file a scenario declares (`file`)."""
    base, change = into / BASE, into / CHANGE
    if not apply(change, patch):
        raise Refused("patch_refused")
    moved = differ(base, change)
    if len(moved) != 1:
        raise Refused("patch_refused", count=len(moved))
    file = moved[0]
    try:
        doc = tomllib.loads((base / SETUP_NAME).read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        doc = None
    # Which files are a scenario's own is the one rule's to say, as for every other reader of
    # the setup: each `files` pattern is anchored at the setup file's folder, the tree's top here.
    if file == SETUP_NAME or scenario_files.is_scenario_file(scenario_files.patterns(doc), scenario_files.inside(file)):
        raise Refused("patch_refused", file=file)
    return file


def remove(into: Path) -> None:
    shutil.rmtree(into, ignore_errors=True)
