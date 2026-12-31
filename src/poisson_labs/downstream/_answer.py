"""`answer`: one question put to poisson-graph, and its result worded.

The lab adds no rule about reach and computes no count. It chooses the question, supplies what
only the lab knows (which repo this checkout is, when the setup file was accepted, whether a
core part may have just changed), calls poisson-graph in this process, and words what comes
back.

A question writes nothing, anywhere, starts no program of the lab's own and opens no
connection. poisson-graph starts `git` for two of the four questions, under its own rule.
"""

from __future__ import annotations

import json
import os
import shlex
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import poisson_graph
import poisson_graph.downstream as dwn1
from poisson_graph.map import InvalidMap

from . import _sentences as text
from ._objects import ASKS, ENVIRONMENT, MIN_RUNS, Answered, Question, Refused
from ._record import (
    bad_request,
    checkout_top,
    is_repo_name,
    lab_refusal,
    read_at,
    refusal,
    setup_digest,
    utc,
    when,
)
from ._runs import layer_path
from ._words import lists_of, words_of

SETUP_NAME = "poisson.toml"
#: poisson-graph's own stand-in for "this setup file was never accepted".
NEVER_ACCEPTED = datetime(1970, 1, 1, tzinfo=UTC)

_FIELDS = ("node", "change_kind", "files", "since", "base", "head", "repo")
#: The fields that belong to each ask, and the one an ask cannot do without.
_OWN = {
    "node": ("node", "change_kind"),
    "files": ("files",),
    "working_tree": ("since",),
    "pull_request": ("base", "head", "repo"),
}
_REQUIRED = {"node": "node", "files": "files"}


# --- the folders --------------------------------------------------------------------------------


def _project(project: object) -> str:
    """The developer's project folder, which the caller gives as an absolute path. The lab never
    takes the process's own current folder for it."""
    if isinstance(project, (bytes, bytearray)) or not isinstance(project, (str, os.PathLike)):
        raise TypeError("project is not a path")
    folder = os.fspath(project)
    if not isinstance(folder, str):
        raise TypeError("project is not a path written as text")
    if "\x00" in folder or not os.path.isabs(folder):
        raise ValueError("project is not an absolute path")
    return folder


def _given_setup(folder: str, setup: object) -> str:
    """A setup path the caller gives. An absolute one is taken as it is; a relative one is read
    against the project folder, which is where the command runs."""
    if isinstance(setup, (bytes, bytearray)) or not isinstance(setup, (str, os.PathLike)):
        raise TypeError("setup is not a path")
    path = os.fspath(setup)
    if not isinstance(path, str):
        raise TypeError("setup is not a path written as text")
    if not path or "\x00" in path:
        raise ValueError("setup is not a path")
    if os.path.isabs(path):
        return path
    return os.path.normpath(os.path.join(folder, path))


def _found_setup(folder: str) -> str | None:
    """`poisson.toml` in the project folder, or the nearest one above it up to the top of the
    checkout. A setup file above the top is never taken; in no checkout, only the project
    folder is looked in."""
    folders = [folder]
    at = folder
    while not os.path.lexists(os.path.join(at, ".git")):
        above = os.path.dirname(at)
        if above == at:
            folders = [folder]
            break
        at = above
        folders.append(at)
    for one in folders:
        candidate = os.path.join(one, SETUP_NAME)
        if os.path.isfile(candidate):
            return candidate
    return None


def find_setup(
    *, project: str | os.PathLike[str], setup: str | os.PathLike[str] | None
) -> Path | None:
    """The setup file a question in this project folder is answered from, or `None`.

    A path the caller gives is the setup path, whether or not it names a file: an absolute one
    is returned as given, and a relative one is made absolute against the project folder.
    With none given it is `poisson.toml` in the project folder, or the nearest one above it up
    to the top of the checkout."""
    folder = _project(project)
    if setup is not None:
        return Path(_given_setup(folder, setup))
    found = _found_setup(folder)
    return None if found is None else Path(found)


def _in_checkout(setup: str) -> str:
    """The setup file's path from the top of the checkout that holds it, as git writes one."""
    held = os.path.join(os.path.realpath(os.path.dirname(setup)), os.path.basename(setup))
    return os.path.relpath(held, checkout_top(setup)).replace(os.sep, "/")


# --- the question -------------------------------------------------------------------------------


def _is_given(question: Question, name: str) -> bool:
    value = getattr(question, name)
    if name == "files":
        return value is not None and (not isinstance(value, (tuple, list)) or len(value) > 0)
    return value is not None


def _is_commit_name(value: object) -> bool:
    """poisson-graph's rule for a commit's name, checked before git sees it."""
    return (
        isinstance(value, str)
        and bool(value)
        and not value.startswith("-")
        and not any(ch in value for ch in "\x00\n\r")
    )


def _is_pair_path(value: object) -> bool:
    """poisson-graph's rule for a pair's path: under its repo's root, with `/` between parts."""
    if not isinstance(value, str) or not value or value.startswith("/") or "\x00" in value:
        return False
    return not any(part in ("", ".", "..") for part in value.split("/"))


def _ask_of(question: Question, folder: str) -> Any | Refused:
    """poisson-graph's ask for one of the lab's questions, or the refusal of a question that is
    itself wrong. Nothing is read and poisson-graph is not called."""
    ask = question.ask
    if not isinstance(ask, str) or ask not in ASKS:
        return bad_request("bad_value", "ask")
    for name in _FIELDS:
        if name not in _OWN[ask] and _is_given(question, name):
            return bad_request("wrong_field", name)
    required = _REQUIRED.get(ask)
    if required is not None and not _is_given(question, required):
        return bad_request("missing_field", required)

    if ask == "node":
        # A name is passed as given: never lowercased, trimmed or matched by likeness.
        if not isinstance(question.node, str) or "\x00" in question.node:
            return bad_request("bad_value", "node")
        kind = question.change_kind
        if kind is not None and (not isinstance(kind, str) or kind not in poisson_graph.KINDS):
            return bad_request("bad_value", "change_kind")
        return dwn1.AskNode(name=question.node, change_kind=kind)

    if ask == "files":
        if not isinstance(question.files, (tuple, list)):
            return bad_request("bad_value", "files")
        paths: list[str] = []
        pairs: list[tuple[str, str]] = []
        for entry in question.files:
            if isinstance(entry, (str, os.PathLike)) and not isinstance(entry, (bytes, bytearray)):
                path = os.fspath(entry)
                if not isinstance(path, str) or not path or "\x00" in path:
                    return bad_request("bad_value", "files")
                # An absolute path is passed as it is. A relative one is read against the
                # project folder, never the process's current folder.
                if not os.path.isabs(path):
                    path = os.path.normpath(os.path.join(folder, path))
                paths.append(path)
            elif isinstance(entry, (tuple, list)) and len(entry) == 2:
                repo, under = entry
                if not is_repo_name(repo) or not _is_pair_path(under):
                    return bad_request("bad_value", "files")
                pairs.append((repo, under))
            else:
                return bad_request("bad_value", "files")
        return dwn1.AskFiles(paths=tuple(paths), repo_paths=tuple(pairs))

    if ask == "working_tree":
        if question.since is not None and not _is_commit_name(question.since):
            return bad_request("bad_value", "since")
        return dwn1.AskWorkingTree(since=question.since)

    if question.repo is not None and not is_repo_name(question.repo):
        return bad_request("bad_value", "repo")
    for name in ("base", "head"):
        value = getattr(question, name)
        if value is not None and not _is_commit_name(value):
            return bad_request("bad_value", name)
    return dwn1.AskPullRequest(repo=question.repo, base=question.base, head=question.head)


# --- the `ran` line -----------------------------------------------------------------------------


def ran_line(call: Mapping[str, Any]) -> str:
    """poisson-graph's own command that gives the same result from any folder: every default
    written out, every path absolute, the whole line quoted by POSIX shell rules.

    `call` is the inputs of one question to poisson-graph, by name: `setup`, `ask`,
    `environment`, `home`, `repos`, `layer`, `core_changed_at`, `min_runs` and `as_of`. The local
    server's downstream call gives the same line for the same question."""
    ask = call["ask"]
    words = ["poisson-graph", "downstream"]
    last: list[str] = []
    if isinstance(ask, dwn1.AskNode):
        if ask.name.startswith("-"):
            # A name that begins with a dash would be read as an option: it goes last, after
            # the mark that ends the options.
            last = ["--", ask.name]
        else:
            words.append(ask.name)
        if ask.change_kind is not None:
            words += ["--kind", ask.change_kind]
    elif isinstance(ask, dwn1.AskFiles):
        for path in ask.paths:
            words += ["--file", path]
        for repo, under in ask.repo_paths:
            words += ["--path", f"{repo}:{under}"]
    elif isinstance(ask, dwn1.AskWorkingTree):
        words.append("--working-tree")
        if ask.since is not None:
            words += ["--since", ask.since]
    else:
        words.append("--pr")
        for option, value in (("--base", ask.base), ("--head", ask.head), ("--in", ask.repo)):
            if value is not None:
                words += [option, value]
    words += ["--setup", call["setup"], "--environment", call["environment"]]
    words += ["--as-of", when(call["as_of"])]
    if call["home"] is not None:
        words += ["--here", call["home"]]
    for name in sorted(call["repos"]):
        words += ["--repo", f"{name}={call['repos'][name]}"]
    if call["layer"] is None:
        words.append("--no-layer")
    else:
        words += ["--layer", call["layer"]]
    if call["core_changed_at"] is not None:
        words += ["--core-changed-at", when(call["core_changed_at"])]
    words += ["--min-runs", str(call["min_runs"])]
    return shlex.join(words + last)


# --- the refusals poisson-graph makes -----------------------------------------------------------


def _refused_by_dwn1(error: BaseException, ran: str) -> Refused:
    """poisson-graph's refusal as the lab's: poisson-graph's reason word unchanged where it has
    one, the lab's sentence, and poisson-graph's own line only in `library`."""
    line = str(error)
    if isinstance(error, dwn1.DownstreamError):
        found = text.REFUSALS.get((type(error).__name__, error.reason))
        if found is None:
            # A reason word this version holds no sentence for comes from a newer
            # poisson-graph than it was built against. The word is passed on unchanged.
            return refusal("refused", error.reason, text.NEWER_FORMAT, library=line, ran=ran)
        return refusal("refused", error.reason, found[0], next=found[1], library=line, ran=ran)
    if isinstance(error, InvalidMap):
        reason = "invalid_map"
    elif isinstance(error, poisson_graph.NewerFormat):
        reason = "newer_format"
    else:
        # The question itself was checked before poisson-graph was called, so what poisson-graph
        # refuses as a wrong argument is the folders the record names.
        return refusal(
            "refused",
            "folders_overlap",
            text.FOLDERS_OVERLAP,
            next=text.REPO_COMMAND,
            library=line,
            ran=ran,
        )
    sentence, then = text.REFUSALS[("lab", reason)]
    return refusal("refused", reason, sentence, next=then, library=line, ran=ran)


_DWN1_REFUSES = (
    dwn1.DownstreamError,
    InvalidMap,
    poisson_graph.NewerFormat,
    ValueError,
    TypeError,
)


def core_change_cannot_be_ruled_out(call: Mapping[str, Any]) -> bool:
    """The one check the lab can make that runs recorded so far are not too old:
    poisson-graph's working-tree question, with no commit to start from, no run layer and no time.

    An uncommitted core change cannot be ruled out when the walk's core is not empty, when a
    changed file lies in a repo the map does not describe (which is where the agent's own code
    lies under a setup file of today's form), when a known repo is not a git checkout, or when
    the check itself is refused.

    `call` is the inputs of the question that will be asked next, as `ran_line` takes them. The
    local server asks the same check when a job begins."""
    try:
        first = dwn1.downstream(
            **{
                **call,
                "ask": dwn1.AskWorkingTree(since=None),
                "layer": None,
                "core_changed_at": None,
            }
        )
    except _DWN1_REFUSES:
        return True
    if first.walk.core or first.counts.unmatched_no_node > 0:
        return True
    return any(
        not repo["looked_at"] and repo["reason"] == "not_a_checkout" for repo in first.asked.repos
    )


# --- the answer ---------------------------------------------------------------------------------


def answer(
    *,
    project: str | os.PathLike[str],
    setup: str | os.PathLike[str] | None,
    question: Question,
    now: datetime,
) -> Answered | Refused:
    """What is downstream of one change, asked from the developer's project folder.

    Returns an `Answered` (poisson-graph's document as its own text, its receipt, the lab's
    sentences and lists, and the command that prints the same document) or a `Refused` (a fixed
    sentence and the next step). Nothing poisson-graph or a file can do makes it raise. It raises
    only for its caller's own mistake: a `project` that is not an absolute path, a `now` with no
    zone."""
    folder = _project(project)
    moment = utc(now, "now")
    if not isinstance(question, Question):
        raise TypeError("question is not a Question")
    ask = _ask_of(question, folder)
    if isinstance(ask, Refused):
        return ask

    found = _given_setup(folder, setup) if setup is not None else _found_setup(folder)
    if found is None:
        return lab_refusal("no_setup", error="not_here")
    record = read_at(found)
    if isinstance(record, Refused):
        return record

    layer: str | None = layer_path(found)
    if not os.path.lexists(layer):
        layer = None
    accepted_at = None if record is None else record.accepted_at
    call: dict[str, Any] = {
        "setup": found,
        "map_file": None,
        "ask": ask,
        "environment": ENVIRONMENT,
        "home": None if record is None else record.here,
        "repos": {} if record is None else dict(record.repos),
        "layer": layer,
        "core_changed_at": None,
        "min_runs": MIN_RUNS,
        "as_of": NEVER_ACCEPTED if accepted_at is None else accepted_at,
    }
    # With no runs file there is no row to be too old, and nothing is asked first.
    if layer is not None and core_change_cannot_be_ruled_out(call):
        call["core_changed_at"] = moment

    ran = ran_line(call)
    try:
        result = dwn1.downstream(**call)
    except _DWN1_REFUSES as refused:
        return _refused_by_dwn1(refused, ran)

    envelope = dwn1.to_json(result)
    doc = json.loads(envelope)
    setup_changed = (
        record is not None
        and record.accepted_at is not None
        and setup_digest(found) != record.setup_sha256
    )
    return Answered(
        envelope=envelope,
        receipt=result.receipt,
        words=words_of(doc, setup_changed=setup_changed, setup_file=_in_checkout(found)),
        lists=lists_of(doc),
        ran=ran,
    )


def send_record(answered: Answered) -> bytes:
    """The receipt of an answer, as bytes: ids, change keys and counts, and no name, path or
    citation. It is the only thing of an answer that may ever leave the machine, and this is
    the only function that hands it over. The lab itself sends nothing."""
    if not isinstance(answered, Answered):
        raise TypeError("only an answer has a receipt")
    return answered.receipt.encode("utf-8")
