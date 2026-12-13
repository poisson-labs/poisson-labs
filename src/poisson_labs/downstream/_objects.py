"""The public constants and objects of the lab's downstream layer.

Every object is frozen, is built with keywords and has no default: a field left out, or a field
the object does not have, is a `TypeError` when it is built.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

ENVIRONMENT: str = "local"
MIN_RUNS: int = 30
LIST_CAP: int = 40
ITEM_STRING_CAP: int = 256
REGISTRATION_FORMAT: str = "poisson.lab.registration/1"
ASKS: tuple[str, ...] = ("node", "files", "working_tree", "pull_request")

#: The lab's own reason words for poisson-graph's two errors that carry none, and for its two
#: refusals that need no record.
LAB_REASONS: tuple[str, ...] = ("no_setup", "invalid_map", "newer_format", "lab_folder_not_own")
#: The reason words of a question, or a write, that is itself wrong.
BAD_REQUEST_REASONS: tuple[str, ...] = ("missing_field", "wrong_field", "bad_value")
#: The lab's own reason words about its record of a checkout.
RECORD_REASONS: tuple[str, ...] = ("folders_overlap", "record_damaged")


@dataclass(frozen=True, kw_only=True)
class Question:
    """One question. `ask` is one of `ASKS`, and only that ask's own fields are given: the rest
    are `None`, and `files` is empty. An entry of `files` is a path, or a `(repo, path)` pair."""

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
    """One fixed sentence of an answer, the word for what it is about, and a command or `None`."""

    about: str
    sentence: str
    next: str | None


@dataclass(frozen=True, kw_only=True)
class Words:
    """The lab's sentences for one answer. `whole` is false when the answer is not the whole
    answer, and then the lines that say why come first."""

    whole: bool
    headline: str
    lines: tuple[Line, ...]


@dataclass(frozen=True, kw_only=True)
class NameList:
    """One list of names: at most `LIST_CAP` plain mappings, and how many more were left out."""

    items: tuple[Mapping[str, Any], ...]
    left_out: int


@dataclass(frozen=True, kw_only=True)
class Lists:
    """The lab's lists of names. Names are data: none is ever in a sentence."""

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
    """An answer: poisson-graph's document as its own text, the receipt embedded in it, the
    lab's sentences and lists, and the command that prints the same document."""

    envelope: str
    receipt: str
    words: Words
    lists: Lists
    ran: str


@dataclass(frozen=True, kw_only=True)
class Refused:
    """A refusal. `error` is `refused`, `not_here` or `bad_request`. `reason` is poisson-graph's
    word unchanged, or one of the lab's. `library` is poisson-graph's own line, passed as data."""

    error: str
    reason: str
    sentence: str
    next: str | None
    library: str | None
    ran: str | None


@dataclass(frozen=True, kw_only=True)
class Registration:
    """What the lab keeps about a checkout. Folders are absolute; the time is in UTC."""

    here: str | None
    repos: Mapping[str, str]
    setup_sha256: str | None
    accepted_at: datetime | None


@dataclass(frozen=True, kw_only=True)
class RunFact:
    """One recorded run: its scenario's id or `None`, its time in UTC, the tools it called."""

    scenario: str | None
    at: datetime
    tools: tuple[str, ...]
