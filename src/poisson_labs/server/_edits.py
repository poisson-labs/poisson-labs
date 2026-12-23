"""The edit a comparison measured, kept with it.

    <home>/jobs/<job>/edit.json      {"files": [{"path", "text"}]}

A comparison of the working tree measures code that exists nowhere but in the person's folder.
Undone, edited again or committed, the folder no longer holds it, so its diff is read once,
before the run starts, and kept in the job's own folder. A comparison that kept none has none to
show: the folder's diff at another time is another change's.

`text` is git's own unified diff of the file, against the baseline's commit. It is `null` where
the file is named and its text is not kept: git could not say, the text is longer than
`TEXT_MOST`, or it holds the value of a key.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from . import _files as files
from . import _tools as tools

NAME = "edit.json"
#: The most of one file's diff that is kept, in characters, and the most files whose diff is read.
TEXT_MOST = 400_000
FILES_MOST = 200

Edit = list[dict[str, Any]]


def taken(folder: Path, before: Any, after: str | None, changed: str | None, keys: Iterable[str]) -> Edit:
    """The edit between the baseline's commit and what this comparison runs: the working tree, or
    the commit `after`. `changed` is the working tree's own changed files, one path a line, as
    the job read them."""
    uncommitted = [name for name in (changed or "").splitlines() if name] if after is None else []
    sha = before.get("sha") if isinstance(before, dict) else None
    between = [str(sha)] if after is None else [str(sha), after]
    listed = tools.git(folder, "diff", "--name-only", "--no-renames", "-z", *between, "--") if isinstance(sha, str) else None
    if listed is None:
        return [{"path": name, "text": None} for name in uncommitted]
    keys = [value for value in keys if value]
    out: Edit = []
    for n, name in enumerate(sorted({*uncommitted, *[one for one in listed.split("\0") if one]})):
        text = tools.git(folder, "diff", "--no-renames", *between, "--", name) if n < FILES_MOST else None
        if text == "":
            # Git lists a file whose timestamp moved and whose content did not, and a tree
            # edited back to the baseline's commit differs from its own and not from that.
            continue
        if text is not None and (len(text) > TEXT_MOST or any(value in text for value in keys)):
            text = None
        out.append({"path": name, "text": text})
    return out


def keep(job_folder: Path, edit: Edit) -> None:
    files.write_atomic(job_folder / NAME, (json.dumps({"files": edit}, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def read(job_folder: Path) -> Edit | None:
    """The edit a comparison's job kept, or `None` when it kept none."""
    try:
        held = files.read_json(job_folder / NAME)
    except (OSError, ValueError):
        return None
    listed = held.get("files") if isinstance(held, dict) else None
    if not isinstance(listed, list):
        return None
    return [{"path": one["path"], "text": one["text"] if isinstance(one.get("text"), str) else None}
            for one in listed if isinstance(one, dict) and isinstance(one.get("path"), str)]
