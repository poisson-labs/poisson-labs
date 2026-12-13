"""git, as the run asks it: `rev-parse`, `merge-base`, `rev-list --count`, `diff
--name-only`, `status --porcelain`, `show <commit>:<path>`, `symbolic-ref`, `log -1 --format=%cI`,
and nothing else. None of them writes. git is found on `PATH` at each call."""

from __future__ import annotations

import subprocess
from pathlib import Path

READS = ("rev-parse", "merge-base", "rev-list", "diff", "status", "show", "symbolic-ref", "log")


class Done:
    def __init__(self, code: int, out: str) -> None:
        self.code, self.out = code, out

    @property
    def ok(self) -> bool:
        return self.code == 0


def git(folder: Path, verb: str, *args: str) -> Done:
    if verb not in READS:
        raise ValueError(f"the run asks git only what it reads, not {verb!r}")
    try:
        done = subprocess.run(["git", verb, *args], cwd=str(folder), stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return Done(-1, "")
    return Done(done.returncode, done.stdout.decode("utf-8", "replace"))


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
    held = git(folder, "diff", "--name-only", "--no-renames", base, head)
    return [line for line in held.out.splitlines() if line] if held.ok else None
