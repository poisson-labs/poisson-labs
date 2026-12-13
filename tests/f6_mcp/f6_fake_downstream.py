"""A stand-in for the downstream layer, `poisson_labs.downstream`, for the MCP server's tests.

`f6_child.py` puts this module in place of `poisson_labs.downstream` before the lab's command
runs, so these tests do not depend on the real layer. It has the layer's public names with
their signatures, and it words nothing and computes nothing: what `answer` returns is read from a
script file the test wrote, and every call is appended to a calls file the test reads.

- `F6_FAKE` names the script, a JSON file read afresh on every call.
- The script's `calls` names the calls file (JSON lines).
- The script's `result` is what `answer` returns; `by_ask` may hold one per `ask` word.

A result is `{"kind": "answered", "envelope_file", "words", "lists", "ran"}` or
`{"kind": "refused", "error", "reason", "sentence", "next", "library", "ran"}`. With no setup
file to be found, `answer` returns the layer's `not_here` refusal whatever the script says.

The registration is kept where the real layer keeps it, in `.poisson/lab/` beside the setup
file, so an install's second run sees what its first run wrote.

`Lists` has the layer's eight list fields, each a `NameList` with `items`, a tuple of plain
mappings, and `left_out`, a count.
"""

from __future__ import annotations

import hashlib
import json
import os
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ENVIRONMENT: str = "local"
MIN_RUNS: int = 30
LIST_CAP: int = 40
ITEM_STRING_CAP: int = 256
REGISTRATION_FORMAT: str = "poisson.lab.registration/1"
ASKS: tuple[str, ...] = ("node", "files", "working_tree", "pull_request")
LAB_REASONS: tuple[str, ...] = ("no_setup", "invalid_map", "newer_format", "lab_folder_not_own")

LIST_NAMES: tuple[str, ...] = (
    "changed",
    "reaches",
    "scenarios",
    "not_on_map",
    "unmatched_paths",
    "not_looked_at",
    "unplaced",
    "declared",
)

NO_SETUP_SENTENCE = (
    "There is no poisson.toml in this project, so there is no map to answer from."
)


@dataclass(frozen=True, kw_only=True)
class Question:
    ask: str
    node: str | None
    change_kind: str | None
    files: tuple[str | tuple[str, str], ...]
    since: str | None
    base: str | None
    head: str | None
    repo: str | None


@dataclass(frozen=True, kw_only=True)
class Line:
    about: str
    sentence: str
    next: str | None


@dataclass(frozen=True, kw_only=True)
class Words:
    whole: bool
    headline: str
    lines: tuple[Line, ...]


@dataclass(frozen=True, kw_only=True)
class NameList:
    items: tuple[Mapping[str, Any], ...]
    left_out: int


@dataclass(frozen=True, kw_only=True)
class Lists:
    changed: NameList
    reaches: NameList
    scenarios: NameList
    not_on_map: NameList
    unmatched_paths: NameList
    not_looked_at: NameList
    unplaced: NameList
    declared: NameList


@dataclass(frozen=True, kw_only=True)
class Answered:
    envelope: str
    receipt: str
    words: Words
    lists: Lists
    ran: str


@dataclass(frozen=True, kw_only=True)
class Refused:
    error: str
    reason: str
    sentence: str
    next: str | None
    library: str | None
    ran: str | None


@dataclass(frozen=True, kw_only=True)
class Registration:
    here: str | None
    repos: Mapping[str, str]
    setup_sha256: str | None
    accepted_at: datetime | None


@dataclass(frozen=True, kw_only=True)
class RunFact:
    scenario: str | None
    at: datetime
    tools: tuple[str, ...]


# --- the script and the calls file ----------------------------------------------------------------


def _script() -> dict[str, Any]:
    return json.loads(Path(os.environ["F6_FAKE"]).read_text(encoding="utf-8"))


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return {"time": value.isoformat(), "utc": value.utcoffset() is not None
                and value.utcoffset().total_seconds() == 0}
    if isinstance(value, os.PathLike):
        return os.fspath(value)
    if isinstance(value, Mapping):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_plain(v) for v in value]
    return value


def _record(fn: str, **fields: Any) -> None:
    line = json.dumps({"fn": fn, "cwd": os.getcwd(), **_plain(fields)})
    with open(_script()["calls"], "a", encoding="utf-8") as out:
        out.write(line + "\n")


# --- the layer's functions ------------------------------------------------------------------------


def _top_of_checkout(folder: Path) -> Path | None:
    for at in (folder, *folder.parents):
        if (at / ".git").exists():
            return at
    return None


def find_setup(*, project: os.PathLike[str] | str, setup: os.PathLike[str] | str | None) -> Path | None:
    _record("find_setup", project=project, setup=setup)
    return _find_setup(project, setup)


def _find_setup(project: Any, setup: Any) -> Path | None:
    if setup is not None:
        given = Path(setup)
        return given if given.is_file() else None
    start = Path(project)
    top = _top_of_checkout(start)
    for at in (start, *start.parents):
        if (at / "poisson.toml").is_file():
            return at / "poisson.toml"
        if top is None or at == top:
            break
    return None


def _receipt_of(envelope: str) -> str:
    """The raw text of the envelope's `receipt` member."""
    decoder = json.JSONDecoder()
    start = envelope.index(', "receipt": ') + len(', "receipt": ')
    _, end = decoder.raw_decode(envelope, start)
    return envelope[start:end]


def _lists(doc: Mapping[str, Any]) -> Lists:
    return Lists(
        **{
            name: NameList(
                items=tuple(dict(item) for item in doc[name]["items"]),
                left_out=doc[name]["left_out"],
            )
            for name in LIST_NAMES
        }
    )


def _words(doc: Mapping[str, Any]) -> Words:
    return Words(
        whole=doc["whole"],
        headline=doc["headline"],
        lines=tuple(
            Line(about=line["about"], sentence=line["sentence"], next=line["next"])
            for line in doc["lines"]
        ),
    )


def answer(
    *,
    project: os.PathLike[str] | str,
    setup: os.PathLike[str] | str | None,
    question: Question,
    now: datetime,
) -> Answered | Refused:
    if not isinstance(question, Question):
        raise TypeError("question is not poisson_labs.downstream.Question")
    _record(
        "answer",
        project=project,
        setup=setup,
        question={
            "ask": question.ask,
            "node": question.node,
            "change_kind": question.change_kind,
            "files": question.files,
            "since": question.since,
            "base": question.base,
            "head": question.head,
            "repo": question.repo,
        },
        now=now,
    )
    script = _script()
    found = _find_setup(project, setup)
    if found is None and not script.get("answer_without_setup", False):
        return Refused(
            error="not_here",
            reason="no_setup",
            sentence=NO_SETUP_SENTENCE,
            next=None,
            library=None,
            ran=None,
        )
    result = script.get("by_ask", {}).get(question.ask, script["result"])
    if result["kind"] == "refused":
        return Refused(
            error=result["error"],
            reason=result["reason"],
            sentence=result["sentence"],
            next=result["next"],
            library=result["library"],
            ran=result["ran"],
        )
    envelope = Path(result["envelope_file"]).read_text(encoding="utf-8")
    lists = json.loads(json.dumps(result["lists"]))
    if script.get("name_from_setup", False) and found is not None:
        # What the real layer does on every call: read the setup file as it stands now.
        name = tomllib.loads(found.read_text(encoding="utf-8"))["system"]["name"]
        lists["changed"]["items"] = [{"node": name, "status": "connected"}]
    return Answered(
        envelope=envelope,
        receipt=_receipt_of(envelope),
        words=_words(result["words"]),
        lists=_lists(lists),
        ran=result["ran"],
    )


def send_record(answered: Answered) -> bytes:
    _record("send_record")
    return answered.receipt.encode("utf-8")


def _registration_file(setup: Any) -> Path:
    return Path(setup).parent / ".poisson" / "lab" / "registration.json"


def _read(setup: Any) -> Registration | None:
    held = _registration_file(setup)
    if not held.is_file():
        return None
    doc = json.loads(held.read_text(encoding="utf-8"))
    return Registration(
        here=doc["here"],
        repos=dict(doc["repos"]),
        setup_sha256=doc["setup_sha256"],
        accepted_at=None
        if doc["accepted_at"] is None
        else datetime.fromisoformat(doc["accepted_at"].replace("Z", "+00:00")),
    )


def read_registration(setup: os.PathLike[str] | str) -> Registration | None:
    _record("read_registration", setup=setup)
    return _read(setup)


def write_registration(
    setup: os.PathLike[str] | str,
    *,
    here: str | None,
    repos: Mapping[str, os.PathLike[str] | str],
    accept: bool,
    now: datetime,
) -> Registration:
    _record("write_registration", setup=setup, here=here, repos=repos, accept=accept, now=now)
    before = _read(setup)
    held_repos = {} if before is None else dict(before.repos)
    held_repos.update({name: os.path.abspath(os.fspath(folder)) for name, folder in repos.items()})
    sha = None if before is None else before.setup_sha256
    at = None if before is None else before.accepted_at
    if accept:
        sha = hashlib.sha256(Path(setup).read_bytes()).hexdigest()
        at = now.astimezone(UTC)
    doc = {
        "schema": REGISTRATION_FORMAT,
        "here": here if here is not None else (None if before is None else before.here),
        "repos": held_repos,
        "setup_sha256": sha,
        "accepted_at": None if at is None else at.isoformat().replace("+00:00", "Z"),
        "written_by": "f6 tests stand-in",
    }
    folder = _registration_file(setup).parent
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".gitignore").write_text("*\n", encoding="utf-8")
    # Written in place and not through a rename: F6.28 counts the renames the installer makes.
    (folder / "registration.json").write_text(json.dumps(doc) + "\n", encoding="utf-8")
    after = _read(setup)
    assert after is not None
    return after


def write_runs(
    setup: os.PathLike[str] | str,
    *,
    core_changed_at: datetime | None,
    runs: Iterable[RunFact],
) -> str:
    _record("write_runs", setup=setup)
    raise AssertionError("F6 never writes the file of recorded runs")
