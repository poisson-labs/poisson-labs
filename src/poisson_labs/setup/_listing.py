"""Which files of a folder the read may open.

In a checkout, git says which files the folder holds: tracked, and untracked but not ignored
(`git ls-files -c -o --exclude-standard`). In a folder that is no checkout no program is started
and the folder is walked. Either way the same folders are left out, at most 20,000 files are
taken, and a file is opened only when its name says it is one the reader parses, it is no larger
than 1,000,000 bytes and it does not lead out of the folder through a link. A file holding a NUL
byte is dropped after it was read: nothing in it is found.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from poisson_labs import _environments as environments
from poisson_labs import _git as gits

LIMIT = 20_000
MAX_BYTES = 1_000_000
#: Folders never read: git's own, virtual environments, packages, caches, the lab's own folder and
#: the system's Prove store.
SKIPPED = frozenset({".git", ".venv", "venv", "node_modules", "__pycache__", ".poisson", "prove-runs"})
#: The extensions the reader parses. A file with any other name is binary to the reader, or text it
#: has no use for, and is never opened.
PARSED = frozenset({".py", ".json", ".jsonl", ".yaml", ".yml", ".toml"})


def env_like(name: str) -> bool:
    """`.env` and the files named like it: `.env.local`, `prod.env`."""
    return name == ".env" or name.startswith(".env.") or name.endswith(".env")


@dataclass(frozen=True)
class Listing:
    """The files of a folder the read takes, as relative paths with `/`, sorted."""

    folder: Path
    files: tuple[str, ...]
    whole: bool
    stopped: str | None


def _in_checkout(folder: Path) -> bool:
    """Whether the folder is inside a git checkout, asked of the file system alone."""
    at = folder
    while True:
        if os.path.lexists(at / ".git"):
            return True
        if at.parent == at:
            return False
        at = at.parent


def place(folder: str | os.PathLike[str]) -> str:
    """Where the folder is in its git checkout, as a path from the checkout's top: `""` for the
    top itself and for a folder in no checkout, where no program is started."""
    root = Path(os.path.realpath(folder))
    if not _in_checkout(root) or os.path.lexists(root / ".git"):
        return ""
    try:
        done = gits.run(["-C", str(root), "rev-parse", "--show-prefix"], timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    return os.fsdecode(done.stdout).removesuffix("\n").rstrip("/") if done.returncode == 0 else ""


def _from_git(folder: Path) -> list[str] | None:
    try:
        # Listing files runs no program a person's git settings name: no fsmonitor hook.
        done = gits.run(["-C", str(folder), "ls-files", "-z", "-c", "-o", "--exclude-standard"], timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    names = [os.fsdecode(one) for one in done.stdout.split(b"\x00") if one]
    return sorted({name.replace(os.sep, "/") for name in names})


def _walked(folder: Path) -> list[str]:
    found: list[str] = []
    for top, dirs, names in os.walk(folder, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIPPED)
        rel = os.path.relpath(top, folder)
        for name in names:
            found.append(name if rel == "." else f"{rel}/{name}".replace(os.sep, "/"))
    return sorted(found)


def listing(folder: str | os.PathLike[str]) -> Listing:
    root = Path(os.path.abspath(folder))
    names = _from_git(root) if _in_checkout(root) else None
    if names is None:
        names = _walked(root)
    # `.env` files are usually ignored, so git does not list them: the folder's top is looked at
    # too, for their names alone.
    try:
        top = sorted(os.listdir(root))
    except OSError:
        top = []
    names = sorted(set(names) | {name for name in top if env_like(name) and os.path.isfile(root / name)})
    kept = [name for name in names if not (set(name.split("/")[:-1]) & SKIPPED) and os.path.lexists(root / name)]
    installed = environments.in_checkout(root, root, kept)
    kept = [name for name in kept if not environments.within(name, installed)]
    if len(kept) > LIMIT:
        return Listing(root, tuple(kept[:LIMIT]), False, "too_many_files")
    return Listing(root, tuple(kept), True, None)


def beside(folder: Path, place: str, names: list[str]) -> set[str]:
    """Which of these files, named from the top of the checkout the folder is in at `place`, git
    lists there, where the read itself does not look."""
    top = Path(os.path.realpath(folder)).parents[place.count("/")]
    try:
        done = gits.run(["-C", str(top), "--literal-pathspecs", "ls-files", "-z", "-c", "-o", "--exclude-standard", "--", *names], timeout=60)
    except (OSError, subprocess.SubprocessError):
        return set()
    listed = {os.fsdecode(one) for one in done.stdout.split(b"\x00") if one} if done.returncode == 0 else set()
    return {name for name in names if name in listed and may_be_named(top, name)}


def may_be_named(top: Path, name: str) -> bool:
    """Whether a listed file is one the setup may name: there, no environment file, in no folder
    that is never read, and not led out of `top` by a link."""
    *folders, base = name.split("/")
    return not env_like(base) and not set(folders) & SKIPPED and os.path.isfile(top / name) \
        and os.path.realpath(top / name).startswith(os.path.realpath(top) + os.sep)


def inside(files: Listing) -> list[str]:
    """The listed files that are in the folder itself: none reached through a link, of the file
    or of a folder above it, that leads out of the folder."""
    top = os.path.realpath(files.folder)
    return [name for name in files.files if os.path.realpath(files.folder / name).startswith(top + os.sep)]


def wanted(name: str) -> bool:
    """Whether the reader would ever open a file of this name."""
    base = name.rsplit("/", 1)[-1]
    return env_like(base) or os.path.splitext(base)[1].lower() in PARSED


def read_text(root: Path, name: str) -> str | None:
    """A file's text, or `None` when it is not to be opened or holds what is not text."""
    if not wanted(name):
        return None
    path = root / name
    real = os.path.realpath(path)
    top = os.path.realpath(root)
    if not real.startswith(top + os.sep):
        return None
    try:
        held = os.stat(real)
    except OSError:
        return None
    if not os.path.isfile(real) or held.st_size > MAX_BYTES:
        return None
    try:
        with open(real, "rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    except OSError:
        return None
    if len(data) > MAX_BYTES or b"\x00" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None
