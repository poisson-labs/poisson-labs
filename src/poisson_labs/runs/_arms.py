"""The `ref` arm's two steps: a ref resolved once to a full commit, and that commit
exported read-only into the job's own folder.

The person's folder is never changed to run old code: no checkout, stash, branch, commit or
worktree is made in it. The export holds exactly the files git holds at the commit, and is
removed when the job ends, whatever its end.
"""

from __future__ import annotations

import os
import re
import shutil
import tarfile
import tempfile
from collections.abc import Sequence
from pathlib import Path

from . import _git as git

_COMMIT = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
EXPORT_NAME = "ref"
#: Said when a commit could not be exported from a partial clone. git is never left to fetch
#: what is missing, so the commit's files have to be here already.
NOT_HELD = "This clone does not hold that commit's files, and the lab does not fetch them."


def resolve(folder: Path, ref: str) -> str | None:
    """The full commit id a ref names in this checkout, or `None` when it names none. A ref
    that could be read as an option is never handed to git."""
    if not ref or ref.startswith("-") or any(c.isspace() for c in ref):
        return None
    out = git.ask(folder, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
    found = (out or "").strip()
    return found if _COMMIT.fullmatch(found) else None


def export(folder: Path, commit: str, into: Path, paths: Sequence[str] | None = None) -> bool:
    """Export a commit with `git archive` into `into`, which is made new: the whole of it, or
    the files `paths` names, each of which the commit must hold. `False` when the archive could
    not be made or read; what was written is then removed."""
    if not _COMMIT.fullmatch(commit):
        return False
    remove(into)
    into.mkdir(mode=0o700, parents=True)
    try:
        only = [] if paths is None else ["--", *[f":(literal){path}" for path in paths]]
        child = git.stream(folder, "archive", "--format=tar", commit, *only)
    except OSError:
        remove(into)
        return False
    ok = True
    try:
        assert child.stdout is not None
        with tarfile.open(fileobj=child.stdout, mode="r|") as archive:
            archive.extractall(into, filter="data")
    except (tarfile.TarError, OSError, ValueError):
        ok = False
    finally:
        if child.stdout is not None:
            child.stdout.close()
        try:
            code = child.wait(git.TIMEOUT)
        except Exception:  # noqa: BLE001 - an archive that does not end is ended
            child.kill()
            child.wait()
            code = 1
    if not ok or code != 0:
        remove(into)
        return False
    return True


def why_not(folder: Path, otherwise: str) -> str:
    """The sentence for a commit that could not be exported: that the clone does not hold its
    files, in a partial clone, and `otherwise` in any other checkout."""
    return NOT_HELD if git.partial(folder) else otherwise


def place_setup(into: Path, person: Path) -> bool:
    """Put the bytes of the person's setup file, as they stand now, over the export's own copy
    of it: the setup a `ref` run loads is the one its plan was built on, and
    the code beside it is the export's. Only the export, in the job's folder, is written."""
    target = into / person.name
    try:
        data = person.read_bytes()
        handle, name = tempfile.mkstemp(dir=str(into), prefix=f".{target.name}.")
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        os.replace(name, target)
    except OSError:
        return False
    return True


def remove(into: Path) -> None:
    """Remove an export, if it is there."""
    shutil.rmtree(into, ignore_errors=True)
