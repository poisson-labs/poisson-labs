"""The objects of the words layer.

Every object is frozen and is built with keywords: a field left out, or given by position, is a
`TypeError` when it is built.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class Line:
    """One fixed line. `tool` is `Prove`, `Trace`, `poisson-graph`, or `None` for the lab's
    own."""

    text: str
    tool: str | None
    #: A plain word for what the line is about (`limit`, `step`, `cannot_say`), never a name.
    about: str | None = None
    #: The line's own next step, such as the setting that turns capture on.
    next: str | None = None


@dataclass(frozen=True, kw_only=True)
class Row:
    """A data row: one value per printed row. Names are values here, never part of a sentence."""

    label: str
    values: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class Worded:
    """What a model wrote, once the guard has passed it, and the line that says whose words
    they are."""

    sentences: tuple[str, ...]
    worded_by: str


@dataclass(frozen=True, kw_only=True)
class Allowed:
    """What the guard accepts for one answer.

    `numbers`: pairs of the number as printed, without `$` or a unit, and its class (`count`,
    `points`, `percent`, `money`, `q`, `seed`, `step`). `bounds`: pairs of the number as
    printed and `limit` or `cap`. `names`: every name the answer holds; the caller adds the
    words of the question a person typed."""

    numbers: tuple[tuple[str, str], ...]
    verdict_words: tuple[str, ...]
    bounds: tuple[tuple[str, str], ...]
    names: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class Ref:
    """One reference of the reference form: `scenario 1`, its kind, and the name
    it stands for. The name goes with the answer as data; no sentence holds it."""

    ref: str
    kind: str
    name: str


@dataclass(frozen=True, kw_only=True)
class Answer:
    """One answer in one shape: the word, the label, the fixed lines, the data rows, and
    what comes last."""

    kind: str
    word: str | None
    label: str | None
    lines: tuple[Line, ...]
    rows: tuple[Row, ...]
    next: str | None
    open: str | None
    more: str | None
    ran: str | None
    allowed: Allowed
    #: The reference form's references, in order of first appearance; empty in the chat's form.
    refs: tuple[Ref, ...] = ()
    #: What is said beside `next` and is no part of what is typed, or `None`.
    next_note: str | None = None


@dataclass(frozen=True, kw_only=True)
class Guarded:
    """What the guard gives back: the sentences exactly as given, or `None` and the
    first failing check's phrase. Nothing of a dropped sentence is kept."""

    shown: tuple[str, ...] | None
    reason: str | None


NOTHING_ALLOWED = Allowed(numbers=(), verdict_words=(), bounds=(), names=())
