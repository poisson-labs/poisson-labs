"""What the lab keeps about a checkout: the registration.

One file of the lab's own, `.poisson/lab/registration.json`, in the folder that holds the setup
file. It holds three things only the lab can know: which declared repo this checkout is, where
other declared repos are on this machine, and when the developer accepted the setup file.

It holds machine paths. It is never committed (the folder's own ignore file sees to that) and
never sent anywhere.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from typing import Any

from poisson_labs import __version__

from . import _sentences as text
from ._objects import REGISTRATION_FORMAT, Refused, Registration

LAB_FOLDER = (".poisson", "lab")
RECORD_NAME = "registration.json"
IGNORE_NAME = ".gitignore"
_IGNORE_TEXT = "*\n"
_IGNORE_FORMS = (b"*", b"*\n")

#: The setup file's rule for a repo's name. No name holds a colon.
_REPO_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
_SCHEMA = re.compile(r"poisson\.lab\.registration/(0|[1-9][0-9]{0,8})")
_MAJOR = 1
_DIGEST = re.compile(r"[0-9a-f]{64}")
_KEYS = ("schema", "here", "repos", "setup_sha256", "accepted_at")
_ZERO = timedelta(0)


def is_repo_name(value: object) -> bool:
    return isinstance(value, str) and _REPO_NAME.fullmatch(value) is not None


def utc(moment: datetime, name: str) -> datetime:
    """A time the caller gave, in UTC. A time with no zone is the caller's mistake."""
    if not isinstance(moment, datetime):
        raise TypeError(f"{name} is not a datetime")
    if moment.utcoffset() is None:
        raise ValueError(f"{name} is a time with no zone")
    return moment.astimezone(UTC)


def when(moment: datetime) -> str:
    """A time as poisson-graph writes one: ISO 8601 in UTC with a `Z`, a fraction only when it
    is not zero."""
    return moment.astimezone(UTC).replace(tzinfo=None).isoformat() + "Z"


# --- refusals -----------------------------------------------------------------------------------


def refusal(
    error: str,
    reason: str,
    sentence: str,
    *,
    next: str | None = None,
    library: str | None = None,
    ran: str | None = None,
) -> Refused:
    return Refused(
        error=error, reason=reason, sentence=sentence, next=next, library=library, ran=ran
    )


def lab_refusal(reason: str, *, error: str = "refused") -> Refused:
    """One of the lab's own four refusals about its record of a checkout."""
    sentence, then = text.REFUSALS[("lab", reason)]
    return refusal(error, reason, sentence, next=then)


def bad_request(reason: str, key: str) -> Refused:
    """A question, or a write, that is itself wrong. `key` is one of the lab's own field words."""
    return refusal("bad_request", reason, text.fill(text.BAD_REQUEST[reason], key=key))


def _damaged() -> Refused:
    return refusal("refused", "record_damaged", text.RECORD_DAMAGED, next=text.ACCEPT_COMMAND)


# --- where things are ---------------------------------------------------------------------------


def absolute_setup(setup: object) -> str:
    """A setup path given to a function that is told no project folder. A relative one is read
    against the process's current folder, which is where the command runs."""
    if isinstance(setup, (bytes, bytearray)) or not isinstance(setup, (str, os.PathLike)):
        raise TypeError("setup is not a path")
    path = os.fspath(setup)
    if not isinstance(path, str):
        raise TypeError("setup is not a path written as text")
    if not path or "\x00" in path:
        raise ValueError("setup is not a path")
    return os.path.abspath(path)


def lab_folder(setup: str) -> str:
    return os.path.join(os.path.dirname(setup), *LAB_FOLDER)


def record_path(setup: str) -> str:
    return os.path.join(lab_folder(setup), RECORD_NAME)


def checkout_top(setup: str) -> str:
    """The top of the checkout that holds the setup file, every link resolved, or the setup
    file's own folder when it is in no checkout. This is where poisson-graph looks, by its own
    rule."""
    folder = os.path.realpath(os.path.dirname(os.path.normpath(setup)))
    at = folder
    while True:
        if os.path.lexists(os.path.join(at, ".git")):
            return at
        above = os.path.dirname(at)
        if above == at:
            return folder
        at = above


def setup_digest(setup: str) -> str | None:
    """The digest of the setup file's bytes as they stand, or `None` when it cannot be read."""
    try:
        with open(setup, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except OSError:
        return None


# --- reading ------------------------------------------------------------------------------------


def _parse(data: bytes) -> Registration | Refused:
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return _damaged()
    if not isinstance(document, dict):
        return _damaged()
    schema = document.get("schema")
    matched = _SCHEMA.fullmatch(schema) if isinstance(schema, str) else None
    if matched is None:
        return _damaged()
    if int(matched.group(1)) > _MAJOR:
        return lab_refusal("newer_format")
    if schema != REGISTRATION_FORMAT or any(key not in document for key in _KEYS):
        return _damaged()
    here, repos = document["here"], document["repos"]
    digest, accepted = document["setup_sha256"], document["accepted_at"]
    if here is not None and not is_repo_name(here):
        return _damaged()
    if not isinstance(repos, dict):
        return _damaged()
    for name, folder in repos.items():
        if not is_repo_name(name):
            return _damaged()
        if not isinstance(folder, str) or "\x00" in folder or not os.path.isabs(folder):
            return _damaged()
    if digest is not None and (not isinstance(digest, str) or _DIGEST.fullmatch(digest) is None):
        return _damaged()
    accepted_at = None
    if accepted is not None:
        if not isinstance(accepted, str):
            return _damaged()
        try:
            read = datetime.fromisoformat(accepted)
        except ValueError:
            return _damaged()
        if read.utcoffset() != _ZERO:
            return _damaged()
        accepted_at = read.astimezone(UTC)
    return Registration(
        here=here,
        repos=MappingProxyType(dict(repos)),
        setup_sha256=digest,
        accepted_at=accepted_at,
    )


def read_at(setup: str) -> Registration | Refused | None:
    """The record beside a setup file whose path is already absolute."""
    try:
        with open(record_path(setup), "rb") as handle:
            data = handle.read()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        return _damaged()
    return _parse(data)


def read_registration(setup: str | os.PathLike[str]) -> Registration | Refused | None:
    """The lab's record of the checkout that holds this setup file, or `None` when there is
    none. Nothing is written.

    A record that cannot be read is a `Refused`, never "no record", and it is left as it is:
    `record_damaged`, with `poisson mcp install --accept` as the next step, or `newer_format`
    for a record a newer version of the lab wrote."""
    return read_at(absolute_setup(setup))


# --- the folders named --------------------------------------------------------------------------


def _inside(outer: str, inner: str) -> bool:
    return inner.startswith(outer.rstrip(os.sep) + os.sep)


def _overlap(top: str, here: str | None, repos: Mapping[str, str]) -> bool:
    """Whether poisson-graph would refuse these folders as a wrong argument: two names for one
    folder, one name for two folders, or one folder inside another. `top` is the checkout the
    setup file is in. This is poisson-graph's own rule for what it is given, checked before a
    record is kept."""
    roots = {name: os.path.realpath(folder) for name, folder in repos.items()}
    names = sorted(roots)
    for index, one in enumerate(names):
        for other in names[index + 1 :]:
            a, b = roots[one], roots[other]
            if a == b or _inside(a, b) or _inside(b, a):
                return True
    at_top = [name for name in names if roots[name] == top]
    name = here
    if at_top:
        if here is not None and here != at_top[0]:
            return True
        name = at_top[0]
    elif here is not None and here in roots:
        return True
    if name is None:
        return False
    return any(
        _inside(top, root) or _inside(root, top) for held, root in roots.items() if held != name
    )


# --- writing ------------------------------------------------------------------------------------


def _folder_is_own(folder: str) -> bool | None:
    """Whether the lab may take `.poisson/lab/`: `None` when it does not exist, true when it is
    empty or already holds the lab's ignore file, false when it holds anything else."""
    try:
        held = os.listdir(folder)
    except FileNotFoundError:
        return None
    except OSError:
        return False
    if IGNORE_NAME in held:
        try:
            with open(os.path.join(folder, IGNORE_NAME), "rb") as handle:
                return handle.read() in _IGNORE_FORMS
        except OSError:
            return False
    return not held


def write_registration(
    setup: str | os.PathLike[str],
    *,
    here: str | None,
    repos: Mapping[str, str | os.PathLike[str]],
    accept: bool,
    now: datetime,
) -> Registration | Refused:
    """Write the lab's record beside this setup file, and return what it now holds.

    `here` names the repo this checkout is; `None` keeps the name the record has. Each entry of
    `repos` adds or replaces one repo's folder, which must exist and is stored absolute with
    its links resolved. With `accept`, the digest of the setup file as it stands and the time
    `now` are recorded; without it, neither is changed.

    Everything is checked before anything is written, and a refusal is returned, never raised:
    a name that breaks the name rule or a folder that is not there (`bad_request`,
    `bad_value`); folders poisson-graph would refuse (`folders_overlap`); a folder
    `.poisson/lab/` that holds other things (`lab_folder_not_own`); a record that cannot be read
    and is not being accepted afresh (`record_damaged`); a record a newer version wrote
    (`newer_format`).

    The folder's ignore file is written before the record, and the record through a temporary
    file and one rename in the same folder. The setup file is never written."""
    path = absolute_setup(setup)
    moment = utc(now, "now")
    if here is not None and not is_repo_name(here):
        return bad_request("bad_value", "here")
    if not isinstance(repos, Mapping):
        return bad_request("bad_value", "repos")
    given: dict[str, str] = {}
    for name, folder in repos.items():
        if not is_repo_name(name):
            return bad_request("bad_value", "repos")
        if isinstance(folder, (bytes, bytearray)) or not isinstance(folder, (str, os.PathLike)):
            return bad_request("bad_value", "repos")
        place = os.fspath(folder)
        if not isinstance(place, str) or not place or "\x00" in place:
            return bad_request("bad_value", "repos")
        if not os.path.isdir(place):
            return bad_request("bad_value", "repos")
        given[name] = os.path.realpath(place)
    digest = setup_digest(path)
    if digest is None:
        return lab_refusal("no_setup", error="not_here")

    folder = lab_folder(path)
    own = _folder_is_own(folder)
    if own is False or os.path.isdir(os.path.join(folder, RECORD_NAME)):
        return lab_refusal("lab_folder_not_own")

    before = read_at(path)
    if isinstance(before, Refused):
        # A record of a newer version is never rewritten. A damaged one is replaced only by an
        # accept, which is the next step its refusal gives, and nothing read from it is kept.
        if before.reason != "record_damaged" or not accept:
            return before
        before = None
    held_here = here if here is not None or before is None else before.here
    held_repos = {} if before is None else dict(before.repos)
    held_repos.update(given)
    if _overlap(checkout_top(path), held_here, held_repos):
        return refusal("bad_request", "folders_overlap", text.FOLDERS_OVERLAP)
    held_digest = None if before is None else before.setup_sha256
    held_at = None if before is None else before.accepted_at
    if accept:
        held_digest, held_at = digest, moment

    document: dict[str, Any] = {
        "schema": REGISTRATION_FORMAT,
        "here": held_here,
        "repos": held_repos,
        "setup_sha256": held_digest,
        "accepted_at": None if held_at is None else when(held_at),
        "written_by": f"poisson-labs {__version__}",
    }
    written = json.dumps(document, indent=2, ensure_ascii=True) + "\n"

    if own is None:
        os.makedirs(folder)
    ignore = os.path.join(folder, IGNORE_NAME)
    if not os.path.lexists(ignore):
        with open(ignore, "w", encoding="utf-8", newline="") as handle:
            handle.write(_IGNORE_TEXT)
    target = os.path.join(folder, RECORD_NAME)
    temporary = os.path.join(folder, f".{RECORD_NAME}.{os.getpid()}.tmp")
    try:
        with open(temporary, "w", encoding="utf-8", newline="") as handle:
            handle.write(written)
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return Registration(
        here=held_here,
        repos=MappingProxyType(dict(held_repos)),
        setup_sha256=held_digest,
        accepted_at=held_at,
    )
