"""The `ref` arm's two steps: a ref resolved once to a full commit, and that commit
exported read-only into the job's own folder.

The person's folder is never changed to run old code: no checkout, stash, branch, commit or
worktree is made in it. The export holds exactly the files git holds at the commit, and is
removed when the job ends, whatever its end.

`git archive` does not always give the commit: it leaves out what an `export-ignore` attribute
names, rewrites a file under `export-subst`, and leaves a submodule's folder empty. A run on
such an export would not be a run of its commit, so none is made. Nor would one on an export whose
link leads out of the commit: what it finds there is of no commit. `in_the_way` says which of the
four it is, before anything runs. Every other link is in the export with the text the commit has.

An export is of the whole repository, from its top. A system in a folder of it is at the same
place in the export: `code_in`.
"""

from __future__ import annotations

import os
import re
import shutil
import tarfile
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from . import _git as git
from . import _sources as sources

_COMMIT = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
EXPORT_NAME = "ref"
#: The pattern of an attributes line written in quotes, as C writes a string.
_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')
#: Said when a commit could not be exported from a partial clone. git is never left to fetch
#: what is missing, so the commit's files have to be here already.
NOT_HELD = "This clone does not hold that commit's files, and the lab does not fetch them."
#: The two attributes that make an archive differ from its commit.
ATTRIBUTES = ("export-ignore", "export-subst")
SUBMODULE, LINK = "submodule", "link"
#: git's mode of a submodule among a commit's paths.
_SUBMODULE_MODE = "160000"
#: What is said for each thing in the way of an export.
IN_THE_WAY = {
    "export-ignore": "This repository's git attributes mark files export-ignore, so git leaves them out when the lab copies a commit.",
    "export-subst": "This repository's git attributes mark files export-subst, so git rewrites them when the lab copies a commit.",
    SUBMODULE: "That commit holds a submodule, and git leaves its folder empty when the lab copies a commit.",
    LINK: "A link in that commit leads out of the repository, so the lab does not copy the commit.",
}
#: What the person can do next, for each.
MEASURE_IT = {
    **dict.fromkeys((*ATTRIBUTES, LINK), "To measure that commit, check it out and start a full run there."),
    SUBMODULE: "To measure that commit, check it out, fetch its submodules with git, and start a full run there.",
}


def resolve(folder: Path, ref: str) -> str | None:
    """The full commit id a ref names in this checkout, or `None` when it names none. A ref
    that could be read as an option is never handed to git."""
    if not ref or ref.startswith("-") or any(c.isspace() for c in ref):
        return None
    out = git.ask(folder, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
    found = (out or "").strip()
    return found if _COMMIT.fullmatch(found) else None


def _names_in(text: str) -> set[str]:
    """Which of the two attributes a git attributes file sets. A macro that sets one counts:
    another line may use it. A line that only takes one away (`-export-ignore`) does not."""
    found: set[str] = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        quoted = _QUOTED.match(line)            # a pattern with a space in it is written in quotes
        words = line[quoted.end():].split() if quoted else line.split()[1:]
        found.update(word for word in words if word in ATTRIBUTES)
    return found


def _attributes(folder: Path, held: Mapping[str, git.Entry]) -> set[str]:
    """Which of the two attributes is set for a commit with these paths: in any attributes file
    the commit holds, at the top or below it, or in the repository's own. Raises `OSError`
    where one of them cannot be read: then it is not known."""
    files = git.blobs(folder, [entry.id for path, entry in held.items() if path.rsplit("/", 1)[-1] == ".gitattributes"])
    if files is None:
        raise OSError("an attributes file of the commit is not held")
    texts = [*(data.decode("utf-8", "replace") for data in files), git.own_attributes(folder)]
    return set().union(*map(_names_in, texts))


def _links(top: Path, held: Mapping[str, git.Entry]) -> dict[str, str] | None:
    """The text of each link among these paths, or `None` where one leads out of them, by a whole
    path or to a folder above. One that leads nowhere, or round in a circle, does so in the export
    as in the commit. Raises `OSError` where git does not give them."""
    try:
        files = sources.stored(top, held)
        return None if any(files.follow(path).kind == sources.OUTSIDE for path in files.links) else files.links
    except sources.Unread as wrong:
        raise OSError("a link of the commit is not held") from wrong


def _reason(top: Path, held: Mapping[str, git.Entry]) -> str | None:
    """What stands between a commit with these paths and an export that is the commit, or
    `None`. Raises `OSError` where that is not known."""
    if any(entry.mode == _SUBMODULE_MODE for entry in held.values()):
        return SUBMODULE
    named = _attributes(top, held)
    return next((word for word in ATTRIBUTES if word in named), LINK if _links(top, held) is None else None)


def in_the_way(folder: Path, commit: str) -> str | None:
    """What keeps an export of this commit from being the commit: `export-ignore` or
    `export-subst`, set in any attributes file the commit holds or in the repository's own,
    `submodule`, or a `link` that leads out of it. `None` when nothing does, and when git cannot
    say: `export` then makes none."""
    top = git.top(folder) if _COMMIT.fullmatch(commit) else None
    held = None if top is None else git.tree(top, commit)
    if top is None or held is None:
        return None
    try:
        return _reason(top, held)
    except OSError:
        return None


def _paths_in(into: Path) -> set[str]:
    """Every file and link of an export, by its path from the top."""
    found: set[str] = set()
    for at, below, names in os.walk(into):
        links = [one for one in below if os.path.islink(os.path.join(at, one))]
        found.update(os.path.relpath(os.path.join(at, one), into).replace(os.sep, "/") for one in [*names, *links])
    return found


def export(folder: Path, commit: str, into: Path, paths: Sequence[str] | None = None) -> bool:
    """Export a commit with `git archive` into `into`, which is made new: the whole repository
    from its top, or the files `paths` names from there, each of which the commit must hold.

    The export is the commit or there is none. `False` when something is in the way
    (`in_the_way`), when the archive could not be made or read, and when the paths it gave are
    not exactly the ones asked for; what was written is then removed."""
    top = git.top(folder) if _COMMIT.fullmatch(commit) else None
    remove(into)
    if top is None:
        return False
    try:
        wanted = _wanted(top, commit, paths)
        links = None if wanted is None else _links(top, wanted)
    except OSError:
        return False
    if wanted is None or links is None:
        return False
    into.mkdir(mode=0o700, parents=True)
    try:
        only = [] if paths is None else ["--", *[f":(literal){path}" for path in paths]]
        child = git.stream(top, "archive", "--format=tar", commit, *only)
    except OSError:
        remove(into)
        return False
    ok = True
    try:
        assert child.stdout is not None
        with tarfile.open(fileobj=child.stdout, mode="r|", encoding="utf-8", errors="surrogateescape") as archive:
            # The links are made last, as the commit has them: Python's reader of an archive
            # writes a shorter text for some.
            archive.extractall(into, filter=lambda member, to: None if member.issym() else tarfile.data_filter(member, to))
        for path, to in links.items():
            at = os.path.join(os.fsencode(into), path.encode("utf-8", "surrogateescape"))
            os.makedirs(os.path.dirname(at), exist_ok=True)
            os.symlink(to.encode("utf-8", "surrogateescape"), at)
        # This disk may take one name for another, and so lead a link where the commit does not.
        copy = os.path.realpath(into)
        ok = all(os.path.commonpath((copy, os.path.realpath(into / os.fsdecode(path.encode("utf-8", "surrogateescape"))))) == copy for path in links)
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
    if not ok or code != 0 or _paths_in(into) != set(wanted):
        remove(into)
        return False
    return True


def takes(folder: Path, commit: str) -> bool:
    """Whether `export` would copy this commit: nothing is in the way of it, and this clone holds
    its files. Nothing is copied."""
    top = git.top(folder) if _COMMIT.fullmatch(commit) else None
    try:
        wanted = None if top is None else _wanted(top, commit, None)
    except OSError:
        return False
    return top is not None and wanted is not None and (not git.partial(top) or git.holds(top, [entry.id for entry in wanted.values()]))


def _wanted(top: Path, commit: str, paths: Sequence[str] | None) -> dict[str, git.Entry] | None:
    """What an export has to hold, by its path, or `None` when it could not be the commit's. An
    export of some files is held to those files alone: a rule about another file is not in its
    way."""
    held = git.tree(top, commit)
    if held is None:
        return None
    if paths is None:
        return None if _reason(top, held) is not None else held
    named = {path: held[path] for path in paths if path in held}
    if len(named) != len(set(paths)) or "export-subst" in _attributes(top, held):
        return None
    return named


def code_in(folder: Path, export: Path) -> Path:
    """Where a system's own folder is in an export: the export's top, or the same folder of it
    as the system's is of its repository. The disk says where that is when git does not."""
    place = git.place(folder)
    if place is None:
        above = sources.repository_above(folder)
        place = "" if above is None else os.path.relpath(os.path.realpath(folder), above)
    return export / os.fsdecode(place.encode("utf-8", "surrogateescape"))


def refusal(reason: str) -> str:
    """What a job that needed the export says as it ends, before it ran anything."""
    return f"{IN_THE_WAY[reason]} Nothing was run. {MEASURE_IT[reason]}"


def why_not(folder: Path, otherwise: str, commit: str | None = None) -> str:
    """The sentence for a commit that could not be exported: what is in the way of one, when
    `commit` is given and something is; that the clone does not hold its files, in a partial
    clone; and `otherwise` in any other checkout."""
    reason = in_the_way(folder, commit) if commit is not None else None
    if reason is not None:
        return refusal(reason)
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
