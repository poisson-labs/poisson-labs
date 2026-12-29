"""The edit a comparison measured, kept with it.

    <home>/jobs/<job>/job.json      its `comparison` holds `edit`: [{"path", "text"}]

A comparison of the working tree measures code that exists nowhere but in the person's folder.
Undone, edited again or committed, the folder no longer holds it, so its diff is read once,
before the run starts, and kept in the job's own record. A comparison that kept none has none to
show: the folder's diff at another time is another change's.

`text` is git's own unified diff of the file, against the baseline's commit. It is `null` where
the file is named and its text is not kept: git could not say, the text is longer than
`TEXT_MOST` or would take the whole edit over `ALL_MOST`, or it holds the value of a key.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from poisson_labs import _git as gits
from poisson_labs.runs import _arms as arms

from . import _measured
from . import _tools as tools

FIELD = "edit"
#: The most of one file's diff that is kept, in characters, and the most files whose diff is read.
TEXT_MOST = 400_000
#: The most of a whole edit: the record is held in memory for as long as the server is up.
ALL_MOST = 1_000_000
FILES_MOST = 200

Edit = list[dict[str, Any]]


def taken(folder: Path, before: Any, after: str | None, changed: str | None, keys: Iterable[str]) -> Edit:
    """The edit between the baseline's commit and what this comparison runs: the working tree, or
    the commit `after`. `changed` is the working tree's own changed files, one path a line, as
    the job read them.

    In the person's folder git is asked only for names and for the baseline's own files. Their
    text is compared in a folder of the lab's, made for it and removed after it."""
    uncommitted = [name for name in (changed or "").splitlines() if name] if after is None else []
    sha = before.get("sha") if isinstance(before, dict) else None
    if not isinstance(sha, str):
        return [{"path": name, "text": None} for name in uncommitted]
    between = [sha] if after is None else [sha, after]
    listed = _names(folder, between)
    added, deleted = _names(folder, between, "A"), _names(folder, between, "D")
    if listed is None or added is None or deleted is None:
        return [{"path": name, "text": None} for name in uncommitted]
    names = sorted({*uncommitted, *listed})
    asked = [name for name in listed if name in set(names[:FILES_MOST])]
    keys = [value for value in keys if value]
    out: Edit = []
    held = 0
    folder = tools.checkout_top(folder) or folder           # git names a file from the checkout's top
    with tempfile.TemporaryDirectory(prefix="poisson-edit-") as made:
        work = Path(made)
        old = [name for name in asked if name not in added]
        new = [name for name in asked if name not in deleted]
        ready = not old or arms.export(folder, sha, work / "a", old)
        if after is not None:
            ready = ready and (not new or arms.export(folder, after, work / "b", new))
        for name in names:
            text = _between(folder if after is None else None, work, name, name not in added, name not in deleted) if ready and name in asked else None
            if text == "" or (text is None and name not in listed and ready):
                # Git lists a file whose timestamp moved and whose content did not, and a tree
                # edited back to the baseline's commit differs from its own and not from that.
                continue
            if text is not None and (len(text) > TEXT_MOST or held + len(text) > ALL_MOST or any(value in text for value in keys)):
                text = None
            held += len(text or "")
            out.append({"path": name, "text": text})
    return out


def since(folder: Path, run: Any, before: Any, measured: Any) -> list[str]:
    """The files that differ now from what a comparison of the working tree measured, by path:
    `run` is its run's record, `before` the baseline's commit and `measured` the edit kept with it.

    The files are compared, not the commit: an edit committed as it was measured is the same edit.
    A file is left out where its text is not known on both sides (`_not_known`), and so is every
    file where git cannot say: none is named that is not known to differ."""
    if not isinstance(measured, list) or not all(isinstance(run, dict) and run.get(key) for key in _measured.NEEDED) or _measured.stands(run, folder):
        return []
    changed = tools.changed_files(folder)
    if changed is None or tools.commit(folder) is None:
        return []
    then = {one["path"]: one.get("text") for one in measured if isinstance(one, dict) and isinstance(one.get("path"), str)}
    now = {one["path"]: one["text"] for one in taken(folder, before, None, changed, ())}
    # A path on one side only is an edit made since, or one that was undone.
    edited = {path for path in {*then, *now}
              if then.get(path, "") is not None and now.get(path, "") is not None and then.get(path, "") != now.get(path, "")}
    return sorted(edited - _not_known(folder, before["sha"], then, edited)) if edited else []


def _not_known(folder: Path, sha: str, then: dict[str, Any], edited: set[str]) -> set[str]:
    """The files of `edited` that may be as they were. A run reads every file of the folder, and a
    kept edit holds only what git tracked: to git, a file it does not track is not there. So a file
    is not known where it is new since the baseline and is not in the edit that was measured,
    where that edit has it deleted and it is there now, and where it is there now untracked."""
    top = tools.checkout_top(folder)
    added = _names(folder, [sha], "A")
    untracked = None if top is None else tools.git(top, "ls-files", "--others", "-z", "--", *(f":(literal){path}" for path in sorted(edited)))
    if top is None or added is None or untracked is None:
        return edited
    deleted = {path for path in edited if "\ndeleted file mode " in "\n".join((then.get(path) or "").split("\n", 2)[:2])}
    return (set(added) - then.keys()) | {path for path in deleted if os.path.lexists(top / path)} | set(untracked.split("\0"))


def _names(folder: Path, between: list[str], kind: str | None = None) -> list[str] | None:
    only = [f"--diff-filter={kind}"] if kind else []
    said = tools.git(folder, "diff", "--name-only", "--no-renames", "-z", *only, *between, "--")
    return None if said is None else [one for one in said.split("\0") if one]


def _between(folder: Path | None, work: Path, name: str, was: bool, is_now: bool) -> str | None:
    """One file's diff, as git prints it, between its copy under `work`/a and the one under
    `work`/b, which is taken from `folder` when it is given. `None` where a side that should be
    there is not, or is no plain file."""
    old, new = work / "a" / name, work / "b" / name
    try:
        if folder is not None and is_now:
            source = folder / name
            if source.is_symlink() or not source.is_file():
                return None
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, new)
        if any(side.is_symlink() or not side.is_file() for side, there in ((old, was), (new, is_now)) if there):
            return None
        done = gits.run(["diff", "--no-index", "--no-prefix", "--no-color", "--", f"a/{name}" if was else os.devnull,
                         f"b/{name}" if is_now else os.devnull], cwd=work, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    # Asked outside a checkout, git ends with 1 where the two files differ.
    if done.returncode not in (0, 1):
        return None
    text = done.stdout.decode("utf-8", "replace")
    first, newline, rest = text.partition("\n")
    if was is not is_now and text:
        # With one side only, git's first line names that side twice. In a checkout it is a/ and
        # then b/. The two names are one text written twice, whatever is in it.
        command, form, twice = first.split(" ", 2)
        half = twice[:len(twice) // 2]
        first = " ".join([command, form, *[half.replace("a/" if was else "b/", side, 1) for side in ("a/", "b/")]])
    return first + newline + rest


def kept(comparison: dict[str, Any]) -> Edit | None:
    """The edit a comparison's record holds, or `None` when it kept none."""
    listed = comparison.get(FIELD)
    if not isinstance(listed, list):
        return None
    return [{"path": one["path"], "text": one["text"] if isinstance(one.get("text"), str) else None}
            for one in listed if isinstance(one, dict) and isinstance(one.get("path"), str)]
