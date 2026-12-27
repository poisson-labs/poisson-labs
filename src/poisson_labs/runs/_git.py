"""The seven git commands a local run may ask, and no other: `archive`, `rev-parse`, `ls-files`,
`ls-tree`, `cat-file`, `status --porcelain` and `diff --name-only`. Each only reads the person's
checkout.

A system's folder may be the top of its checkout or any folder of it. `top` says where the
checkout is and `place` where the folder is in it.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from poisson_labs import _disk as disk
from poisson_labs import _git as gits

GIT = "git"
#: git is only asked to read. These keep it from refreshing its own index as a side effect.
READS_ONLY = ("--no-optional-locks", "-c", "diff.autoRefreshIndex=false")
ALLOWED = ("archive", "rev-parse", "ls-files", "ls-tree", "cat-file", "status", "diff")
#: An archive follows the attributes of the repository alone. The attributes file the person's
#: own configuration names (or git's own place for one) and the machine's are switched off:
#: they are on no other machine, and what they leave out or rewrite is not the commit's.
NO_ATTRIBUTES = ("-c", f"core.attributesFile={os.devnull}")
NO_MACHINE_ATTRIBUTES = {"GIT_ATTR_NOSYSTEM": "1"}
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


def _asked(folder: Path, args: tuple[str, ...], given: bytes | None = None, more: Mapping[str, str] | None = None) -> bytes | None:
    """The bytes git prints for one question, with `given` as what it reads and `more` in its
    environment, or `None`."""
    _checked(args)
    if shutil.which(GIT) is None or not folder.is_dir():
        return None
    try:
        done = gits.run([*READS_ONLY, *args], cwd=folder, timeout=TIMEOUT, more=more, **({} if given is None else {"input": given}))
    except (OSError, subprocess.SubprocessError):
        return None
    return bytes(done.stdout) if done.returncode == 0 else None


def ask(folder: Path, *args: str) -> str | None:
    """What git prints for one question about a folder, or `None` when git is not there, the
    folder is no checkout, or git refuses."""
    said = _asked(folder, args)
    return None if said is None else said.decode("utf-8", "replace")


def listing(folder: Path, command: str, *args: str, more: Mapping[str, str] | None = None) -> bytes | None:
    """The names git lists for one question, as git's own bytes with a zero byte after each, or
    `None` when git cannot say."""
    return _asked(folder, (command, "-z", *args), more=more)


def top(folder: Path) -> Path | None:
    """The top of the checkout the folder is in, or `None` when it is in none or git cannot say."""
    said = _asked(folder, ("rev-parse", "--show-toplevel"))
    held = os.fsdecode(said.removesuffix(b"\n")) if said else ""
    return Path(held) if held else None


def place(folder: Path) -> str | None:
    """Where the folder is in its checkout, as a path from the top by git's own bytes: `""` for
    the top itself, and `None` when git cannot say."""
    said = _asked(folder, ("rev-parse", "--show-prefix"))
    return None if said is None else said.removesuffix(b"\n").rstrip(b"/").decode("utf-8", "surrogateescape")


def is_checkout(folder: Path) -> bool:
    """Whether the folder is a git checkout's: its top, or a folder of it that the checkout
    keeps. A folder the repository around it ignores whole is no part of that repository: its
    commit says nothing of the code in the folder."""
    held = top(folder)
    return held is not None and bool(keeps(folder, held))


def keeps(folder: Path, top: Path) -> bool | None:
    """Whether the checkout with this top keeps the folder, or `None` when git cannot say."""
    if os.path.realpath(top) == os.path.realpath(folder):
        return True
    # The setup file answers for nearly every system, without a listing of the whole folder.
    for name in ("poisson.toml", "."):
        said = listing(folder, "ls-files", "--cached", "--others", "--exclude-standard", "--", name)
        if said is None or said:
            return None if said is None else True
    return False


@dataclass(frozen=True)
class Entry:
    """One path of a commit: its mode as git writes it, and the id of what it holds."""

    mode: str
    id: str


def tree(folder: Path, commit: str) -> dict[str, Entry] | None:
    """Every path a commit holds, from the top of the repository, or `None` when git cannot
    say. The names are git's own bytes, never quoted."""
    said = _asked(folder, ("ls-tree", "-r", "-z", "--full-tree", commit))
    if said is None:
        return None
    out: dict[str, Entry] = {}
    for one in said.split(b"\0"):
        about, tab, name = one.partition(b"\t")
        if tab:
            mode, _, ident = about.decode("ascii").split(" ")
            out[name.decode("utf-8", "surrogateescape")] = Entry(mode, ident)
    return out


def blobs(folder: Path, ids: Sequence[str], paths: Sequence[str] | None = None) -> list[bytes] | None:
    """The bytes git holds under each id, asked for at once, or `None` when it does not hold them
    all. With `paths`, the path each has, they are as git lays them in a folder: with the ends of
    lines and the filters the repository's attributes name."""
    if not ids:
        return []
    mark = uuid.uuid4().hex
    asked = "".join(f"{one}\n" if paths is None else f"{one} {path}\n" for one, path in zip(ids, paths or ids, strict=True))
    said = _asked(folder, ("cat-file", f"--batch={mark}", *(() if paths is None else ("--filters",))), asked.encode("utf-8", "surrogateescape"))
    out = [one[:-1] for one in (said or b"").split(f"{mark}\n".encode())[1:]]
    return out if len(out) == len(ids) else None        # `<id> missing`: a partial clone does not hold it


def holds(folder: Path, ids: Sequence[str]) -> bool:
    """Whether this clone holds each of these, without reading any. A git too old to be told not
    to fetch what is missing is left no way to."""
    said = _asked(folder, ("cat-file", "--batch-check"), "".join(f"{one}\n" for one in ids).encode("ascii"), {"GIT_ALLOW_PROTOCOL": "none"})
    return said is not None and not any(line.endswith(b" missing") for line in said.splitlines())


def own_attributes(folder: Path) -> str:
    """The attributes the repository keeps outside its commits, in its `info/attributes`, or
    `""` when it keeps none. Raises `OSError` when git cannot say where that is, or the file is
    there and cannot be read."""
    said = ask(folder, "rev-parse", "--git-path", "info/attributes")
    if not said:
        raise OSError("git does not say where the repository's own attributes are")
    try:
        return disk.regular(Path(folder) / said.removesuffix("\n")).decode("utf-8", "replace")
    except (FileNotFoundError, NotADirectoryError):
        return ""


def partial(folder: Path) -> bool:
    """Whether the folder is a partial clone: one made without everything its history names.
    Read from the repository's own configuration file, where `git clone --filter` writes it;
    `False` when the folder is no checkout or the file cannot be read."""
    said = ask(folder, "rev-parse", "--git-common-dir")
    if not said:
        return False
    try:
        held = (Path(folder) / said.removesuffix("\n") / "config").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return _PARTIAL.search(held) is not None


def stream(folder: Path, *args: str) -> subprocess.Popen[bytes]:
    """One of the seven, started with its output left to be read as it comes (an archive), and
    with no attributes but the repository's own."""
    _checked(args)
    return gits.start([*READS_ONLY, *NO_ATTRIBUTES, *args], cwd=folder, more=NO_MACHINE_ATTRIBUTES,
                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
