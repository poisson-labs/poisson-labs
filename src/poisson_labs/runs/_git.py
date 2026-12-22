"""The five git commands a local run may ask, and no other: `archive`, `rev-parse`,
`ls-files`, `status --porcelain` and `diff --name-only`. Each only reads the person's checkout.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from poisson_labs import _git as gits

GIT = "git"
#: git is only asked to read. These keep it from refreshing its own index as a side effect.
READS_ONLY = ("--no-optional-locks", "-c", "diff.autoRefreshIndex=false")
ALLOWED = ("archive", "rev-parse", "ls-files", "status", "diff")
TIMEOUT = 60
#: How a repository's own configuration says it is a partial clone: a remote that promises what
#: is not here, or the extension that names one.
_PARTIAL = re.compile(r"^\s*(?:promisor\s*=\s*true\b|partialclone\s*=)", re.IGNORECASE | re.MULTILINE)


def _checked(args: tuple[str, ...]) -> None:
    verb = args[0] if args else None
    if verb not in ALLOWED:
        raise ValueError(f"git {verb} is not one of the commands a local run may ask")
    if verb == "status" and "--porcelain" not in args:
        raise ValueError("git status is asked with --porcelain only")
    if verb == "diff" and "--name-only" not in args:
        raise ValueError("git diff is asked with --name-only only")


def environment() -> dict[str, str]:
    """What a run's git is started with: the lab's short environment for git, with no key."""
    return gits.environment()


def ask(folder: Path, *args: str) -> str | None:
    """What git prints for one question about a folder, or `None` when git is not there, the
    folder is no checkout, or git refuses."""
    _checked(args)
    if shutil.which(GIT) is None or not folder.is_dir():
        return None
    try:
        done = gits.run([*READS_ONLY, *args], cwd=folder, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def is_checkout(folder: Path) -> bool:
    """Whether the folder is the top of a git checkout."""
    top = ask(folder, "rev-parse", "--show-toplevel")
    return top is not None and os.path.realpath(top.strip()) == os.path.realpath(folder)


def partial(folder: Path) -> bool:
    """Whether the folder is a partial clone: one made without everything its history names.
    Read from the repository's own configuration file, where `git clone --filter` writes it;
    `False` when the folder is no checkout or the file cannot be read."""
    said = ask(folder, "rev-parse", "--git-common-dir")
    if not said or not said.strip():
        return False
    try:
        held = (Path(folder) / said.strip() / "config").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return _PARTIAL.search(held) is not None


def stream(folder: Path, *args: str) -> subprocess.Popen[bytes]:
    """One of the five, started with its output left to be read as it comes (an archive)."""
    _checked(args)
    return gits.start([*READS_ONLY, *args], cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
