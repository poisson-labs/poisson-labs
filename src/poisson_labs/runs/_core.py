"""When the core last changed.

The core files are the files of the agent's own table and of every part the setup file marks
`core`, as the change library reports them for this checkout: Graph's `core_paths`, given the
setup file's text and the repo this checkout is. Its paths are relative to the checkout's top,
and they are listed from there. Each run the lab makes records a digest of them as they were in
the tree the run used. When a job ends, the lab walks the system's runs from the newest back
while their digest equals the working tree's as it is then: the core last changed at the start
of the oldest run of that unbroken block. A run with no digest, or a newest run that differs
from the tree, ends the block, and nothing older can then prove that a scenario does not reach a
part.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterable, Sequence
from datetime import datetime
from pathlib import Path

from poisson_labs import _environments as environments

from . import _git as git

#: Never core, whatever the tables say: the lab's own folder and Prove's store.
OWN = (".poisson", "prove-runs", ".git")


def core_paths(setup: str | bytes, *, repo: str | None) -> list[str] | None:
    """The core paths of one repo, as Graph reports them (`poisson_graph.map.core_paths`): the
    agent's own code, every part Graph's walk counts as core, and the files of their versions,
    each relative to the repo's top. `None` when every file of the repo is core: an agent table
    with no `paths`, a core part with none, or no agent table at all.

    `repo` is the declared repo this checkout is; `None`, or a name no table can carry, asks
    about the agent's repo. A file Graph's reader refuses has no core Graph can name, and then
    every file is core: never fewer core files than Graph could need."""
    from poisson_graph.map import CorePaths, InvalidMap
    from poisson_graph.map import core_paths as graph_core_paths

    try:
        found: CorePaths = graph_core_paths(setup, repo=repo)
    except InvalidMap:
        return None
    except ValueError:
        if repo is None:
            raise
        return core_paths(setup, repo=None)
    return None if found.whole else list(found.paths)


def _own(relative: str, folder: str = "") -> bool:
    """Whether a file is the lab's own or Prove's, by its path under the system's folder."""
    relative = relative.replace(os.sep, "/")
    if folder and relative.startswith(folder):
        relative = relative[len(folder) :]
    return relative.split("/", 1)[0] in OWN


def _walk(tree: Path, paths: Sequence[str] | None, folder: str = "") -> list[str]:
    """Every file of a tree that is no checkout (an export) under the paths, or all of it.
    `folder` is where the system's own is in it, `""` for its top."""
    found: set[str] = set()
    for start in [tree] if paths is None else [tree / p for p in paths]:
        try:
            start.resolve().relative_to(tree.resolve())
        except ValueError:
            continue
        if start.is_file():
            found.add(start.relative_to(tree).as_posix())
        elif start.is_dir():
            for top, _, names in os.walk(start):
                found.update((Path(top) / name).relative_to(tree).as_posix() for name in names)
    return sorted(f for f in found if not _own(f, folder))


def _top(tree: Path) -> Path | None:
    """The top of the git checkout the tree is in, or `None` when it is in none."""
    said = git.ask(tree, "rev-parse", "--show-toplevel")
    top = said.strip() if said else ""
    return Path(top) if top and os.path.isdir(top) else None


def _under(tree: Path, top: Path) -> str:
    """Where a folder is under a top, as the start of its files' paths: `""`, or `folder/`."""
    try:
        folder = tree.resolve().relative_to(top.resolve()).as_posix()
    except ValueError:
        folder = ""
    return "" if folder in ("", ".") else folder + "/"


def _listed(tree: Path, setup: str | bytes, repo: str | None, export: bool, within: Path | None) -> tuple[Path, list[str]]:
    """Where the core files are read from, and their paths from there. In a checkout that is its
    top, the tree itself or the one above it (Graph's paths are relative to the checkout's top,
    never to the folder that holds the setup file), and the files are what git lists under the
    core paths, tracked or not yet, less what it ignores. In an export it is the export's top
    (`within`, the tree itself when not given), and in no checkout the tree, and the files are
    those there. An export is never asked of git: the lab's
    home, where exports are made, may sit inside some other checkout."""
    paths = core_paths(setup, repo=repo)
    top = None if export else _top(tree)
    if top is not None:
        folder = _under(tree, top)
        listed = git.ask(top, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *(paths if paths is not None else ["."]))
        return top, sorted({name for name in (listed or "").split("\0") if name and not _own(name, folder)})
    base = within if export and within is not None else tree
    return base, _walk(base, paths, _under(tree, base))


def core_files(tree: Path, setup: str | bytes, *, store: Path | None = None, repo: str | None = None,
               export: bool = False, top: Path | None = None) -> list[str]:
    """The core files of a tree, as paths from the top of its checkout (from `top`, the export's
    top, for an export, and from the tree itself with none given or in no checkout). `setup` is the setup file's text as the job reads it;
    `repo` is the declared repo the checkout is, `None` for the agent's."""
    return _core_files(tree, setup, store=store, repo=repo, export=export, top=top)[1]


def _core_files(tree: Path, setup: str | bytes, *, store: Path | None, repo: str | None, export: bool,
                top: Path | None) -> tuple[Path, list[str]]:
    base, names = _listed(tree, setup, repo, export, top)
    installed = environments.in_checkout(base, tree, names)
    names = [name for name in names if not environments.within(name, installed)]
    if store is not None:
        # A store that holds the system's own folder is around the code, and no reason to leave it out.
        try:
            inside = None if tree.resolve().is_relative_to(store.resolve()) else store.resolve().relative_to(base.resolve()).as_posix() + "/"
        except ValueError:
            inside = None
        if inside is not None:
            names = [name for name in names if not (name + "/").startswith(inside)]
    return base, names


def digest(tree: Path, setup: str | bytes, *, store: Path | None = None, repo: str | None = None, export: bool = False,
           top: Path | None = None) -> str:
    """The core digest: SHA-256 over the sorted list of each core file's path and the digest of
    its bytes as they are in this tree. A listed file that is not there has no bytes to count.
    For an export, `top` is the export's own top, of which the tree may be a folder."""
    whole = hashlib.sha256()
    base, names = _core_files(tree, setup, store=store, repo=repo, export=export, top=top)
    for name in names:
        try:
            data = (base / name).read_bytes()
        except OSError:
            continue
        whole.update(name.encode("utf-8", "surrogateescape") + b"\0" + hashlib.sha256(data).hexdigest().encode("ascii") + b"\n")
    return whole.hexdigest()


def changed_at(runs: Iterable[tuple[datetime, str | None]], now: str, ended: datetime) -> datetime:
    """When the core last changed, from the system's runs as `(started, core digest or None)`:
    the start of the oldest run of the unbroken block of runs, newest first, whose digest is the
    tree's as it is now. With no such block (the newest run differs, or has no digest, or there
    is no run), it is when the job ended."""
    block: datetime | None = None
    for started, held in sorted(runs, key=lambda run: run[0], reverse=True):
        if held is None or held != now:
            break
        block = started
    return ended if block is None else block
