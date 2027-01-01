"""git, as the run asks it: `rev-parse`, `merge-base`, `rev-list --count`, `diff
--name-only`, `status --porcelain`, `show <commit>:<path>`, `symbolic-ref`, `log -1 --format=%cI`,
and nothing else. None of them writes. git is found on `PATH` at each call."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

from poisson_labs import _environments as environments
from poisson_labs import _git as gits

READS = ("rev-parse", "merge-base", "rev-list", "diff", "status", "show", "symbolic-ref", "log")
#: Where an environment has its Python: on macOS and Linux, and on Windows.
PYTHONS = ("bin/python", "Scripts/python.exe")


class Done:
    def __init__(self, code: int, raw: bytes) -> None:
        self.code, self.raw = code, raw

    @property
    def ok(self) -> bool:
        return self.code == 0

    @property
    def out(self) -> str:
        return self.raw.decode("utf-8", "replace")

    @property
    def names(self) -> list[str]:
        """What a question asked with `-z` lists, each name as the disk has it: git then quotes
        none, and ends each with a zero byte, the one character no name holds."""
        return [os.fsdecode(one) for one in self.raw.split(b"\0") if one]


def git(folder: Path, verb: str, *args: str) -> Done:
    if verb not in READS:
        raise ValueError(f"the run asks git only what it reads, not {verb!r}")
    try:
        done = gits.run([verb, *args], cwd=folder, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return Done(-1, b"")
    return Done(done.returncode, done.stdout)


def text(folder: Path, verb: str, *args: str) -> str | None:
    done = git(folder, verb, *args)
    return done.out.strip() if done.ok else None


def root(folder: Path) -> Path | None:
    held = text(folder, "rev-parse", "--show-toplevel")
    return Path(held) if held else None


def show(folder: Path, commit: str, path: str) -> str | None:
    """A file as one commit holds it, or `None` when that commit has no such file."""
    done = git(folder, "show", f"{commit}:{path}")
    return done.out if done.ok else None


def merge_base(folder: Path, one: str, other: str) -> str | None:
    return text(folder, "merge-base", one, other)


def is_ancestor(folder: Path, older: str, newer: str) -> bool:
    return git(folder, "merge-base", "--is-ancestor", older, newer).code == 0


def count_between(folder: Path, older: str, newer: str) -> int | None:
    held = text(folder, "rev-list", "--count", f"{older}..{newer}")
    return int(held) if held and held.isdigit() else None


def changed(folder: Path, base: str, head: str) -> list[str] | None:
    """The files that differ between two commits, by name from the checkout's top, or `None` when
    git cannot say. An empty list is git's word that none does."""
    held = git(folder, "diff", "--name-only", "--no-renames", "-z", base, head)
    return held.names if held.ok else None


def as_committed(folder: Path, systems: Sequence[Path]) -> bool:
    """Whether the checkout at `folder` holds its commit and nothing else, a Python environment
    aside. A changed, deleted or staged file is an edit wherever it is, and so is each file git was
    not told of that is in no environment. git is asked for every such file by name, whatever the
    machine's own settings have it list. `False` when git cannot say."""
    said = git(folder, "status", "--porcelain", "-z", "--untracked-files=all", "--no-renames")
    entries = said.names
    if not said.ok or any(not entry.startswith("?? ") for entry in entries):
        return False
    names = [entry[3:] for entry in entries]
    installed = _installed(folder, systems, names) if names else []
    return all(environments.within(name, installed) for name in names)


def _installed(folder: Path, systems: Sequence[Path], names: Sequence[str]) -> list[str]:
    """The folders of the checkout that are environments and nothing else: with a Python in them,
    with no file of the commit's, and with no folder of a system's, whose code lies there."""
    found = [set(environments.in_checkout(folder, system, names)) for system in systems]
    return [one for one in sorted(set.intersection(*found))
            if any(os.path.lexists(folder / one / python) for python in PYTHONS)
            and not git(folder, "rev-parse", "--verify", "--quiet", f"HEAD:{one}").ok]
