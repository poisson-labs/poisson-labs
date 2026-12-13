"""The five git commands a local run may ask, and no other: `archive`, `rev-parse`,
`ls-files`, `status --porcelain` and `diff --name-only`. Each only reads the person's checkout.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

GIT = "git"
#: git is only asked to read. These keep it from refreshing its own index as a side effect.
READS_ONLY = ("--no-optional-locks", "-c", "diff.autoRefreshIndex=false")
ALLOWED = ("archive", "rev-parse", "ls-files", "status", "diff")
TIMEOUT = 60


def _checked(args: tuple[str, ...]) -> None:
    verb = args[0] if args else None
    if verb not in ALLOWED:
        raise ValueError(f"git {verb} is not one of the commands a local run may ask")
    if verb == "status" and "--porcelain" not in args:
        raise ValueError("git status is asked with --porcelain only")
    if verb == "diff" and "--name-only" not in args:
        raise ValueError("git diff is asked with --name-only only")


def environment() -> dict[str, str]:
    return {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}


def ask(folder: Path, *args: str) -> str | None:
    """What git prints for one question about a folder, or `None` when git is not there, the
    folder is no checkout, or git refuses."""
    _checked(args)
    if shutil.which(GIT) is None or not folder.is_dir():
        return None
    try:
        done = subprocess.run([GIT, *READS_ONLY, *args], cwd=str(folder), stdin=subprocess.DEVNULL, capture_output=True,  # noqa: S603
                              timeout=TIMEOUT, env=environment())
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def is_checkout(folder: Path) -> bool:
    """Whether the folder is the top of a git checkout."""
    top = ask(folder, "rev-parse", "--show-toplevel")
    return top is not None and os.path.realpath(top.strip()) == os.path.realpath(folder)


def stream(folder: Path, *args: str) -> subprocess.Popen[bytes]:
    """One of the five, started with its output left to be read as it comes (an archive)."""
    _checked(args)
    return subprocess.Popen([GIT, *READS_ONLY, *args], cwd=str(folder), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,  # noqa: S603
                            stderr=subprocess.DEVNULL, env=environment())
