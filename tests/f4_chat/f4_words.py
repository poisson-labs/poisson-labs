"""A stand-in for `poisson_labs.words` (F5), for F4's tests.

In every child process F4's tests start, this module is what `import poisson_labs.words` gives
(`f4_site/sitecustomize.py`). It holds the names of F5's public interface that the chat's first
six commands use, with the same signatures, and writes those commands' lines as F5 does for
downstream answers and the lab's own lines. F5's own tests hold the real module; this one is
only as much of it as the chat needs to be tested alone.

Three things it does on purpose:

- It cleans nothing. A name with a control character in it comes back in a row as it was given,
  so what reaches the screen clean was cleaned by the chat (F4.11).
- `lab_line` takes any word for `about` that holds the line's own word (`no model`,
  `no_model`, `NO-MODEL`), because F5's interface does not fix the words.
- `guard` is a switch, not F5's guard: it drops a sentence that holds `F4DROP`, or one with a
  control character in it, and passes the rest. With `F4_GUARD=pass` it passes everything.

It imports nothing but the standard library, and nothing of the lab's.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

SCHEMAS: Mapping[str, str] = {"poisson.downstream/1": "downstream"}

GLOSSARY: tuple[tuple[str, str, str], ...] = (
    ("system", "the whole thing under test: what one poisson.toml describes", '"the agent" for the whole'),
    ("part", "one thing on the system map", '"node"'),
    ("scenario", "one kind of customer request, from the scenario files", ""),
)

LEARN: Mapping[str, str] = {
    "downstream": (
        "Downstream reads the system map in poisson.toml and follows what a change can reach: "
        "parts, then scenarios. It runs nothing. A scenario is reached, not seen in recorded runs, "
        "or not known, and not known is never the same as none."
    ),
}

FORBIDDEN: frozenset[str] = frozenset({"episode", "episodes", "node", "nodes", "ship", "block", "safe"})
HOW_SURE: tuple[tuple[float, str], ...] = ((0.001, "very sure"), (0.01, "sure"), (0.05, "fairly sure"))

TOOL = "poisson-graph"
ROW_CAP = 8
WHOSE = {
    "downstream": "the sentences and counts above are poisson-graph's and the lab's",
    "verdict": "the verdict, counts and limit are Prove's",
    "where": "the counts are Trace's",
    "plan": "the figures are Prove's",
}
DROPPED = "it held a number the tool did not give"
NOT_PLAIN = "it was not one or two plain sentences"


@dataclass(frozen=True, kw_only=True)
class Line:
    text: str
    tool: str | None


@dataclass(frozen=True, kw_only=True)
class Row:
    label: str
    values: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class Worded:
    sentences: tuple[str, ...]
    worded_by: str


@dataclass(frozen=True, kw_only=True)
class Allowed:
    numbers: tuple[tuple[str, str], ...]
    verdict_words: tuple[str, ...]
    bounds: tuple[tuple[str, str], ...]
    names: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class Answer:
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


@dataclass(frozen=True, kw_only=True)
class Guarded:
    shown: tuple[str, ...] | None
    reason: str | None


# --- downstream -----------------------------------------------------------------------------------

_OUTCOMES = {"reached": "reached", "not_seen": "not seen", "unknown": "not known"}


def _capped(label: str, values: list[str], left_out: int) -> Row | None:
    if not values:
        return None
    more = len(values) - ROW_CAP + left_out if len(values) > ROW_CAP else left_out
    shown = values[:ROW_CAP]
    if more > 0:
        shown.append(f"and {more:,} more")
    return Row(label=label, values=tuple(shown))


def _scenario(item: Mapping[str, Any]) -> str:
    runs = item.get("runs")
    if runs is None:
        count = "runs not known"
    else:
        count = f"{runs:,} run" + ("" if runs == 1 else "s")
    return f"{item['scenario']} · {_OUTCOMES.get(item['outcome'], item['outcome'])} · {count}"


def downstream(result: Any, *, label: str) -> Answer:
    """F5's downstream answer: F7's sentences unchanged, the names as data rows, F7's `ran`."""
    nothing = Allowed(numbers=(), verdict_words=(), bounds=(), names=())
    if not hasattr(result, "words"):  # F7's `Refused`
        return Answer(
            kind="refusal",
            word="not here" if result.error == "not_here" else "refused",
            label=label,
            lines=(Line(text=result.sentence, tool=TOOL),),
            rows=(),
            next=result.next,
            open=None,
            more=None,
            ran=result.ran,
            allowed=nothing,
        )
    words, lists = result.words, result.lists
    lines = (Line(text=words.headline, tool=TOOL), *(Line(text=one.sentence, tool=TOOL) for one in words.lines))
    rows = [
        _capped(
            "changed",
            [
                item["node"] + ("" if item.get("status") in (None, "connected") else f" · {item['status']}")
                for item in lists.changed.items
            ],
            lists.changed.left_out,
        ),
        _capped(
            "reaches",
            [item["node"] + (f" · {item['kind']}" if item.get("kind") else "") for item in lists.reaches.items],
            lists.reaches.left_out,
        ),
        _capped("scenarios", [_scenario(item) for item in lists.scenarios.items], lists.scenarios.left_out),
        _capped(
            "not on map",
            [
                item["name"] + (f" · nearest {', '.join(item['nearest'])}" if item.get("nearest") else "")
                for item in lists.not_on_map.items
            ],
            lists.not_on_map.left_out,
        ),
        _capped("unmatched", [item["path"] for item in lists.unmatched_paths.items], lists.unmatched_paths.left_out),
    ]
    step = None
    if not words.whole:
        step = next((one.next for one in words.lines if one.next), None)
    names = tuple(value for row in rows if row for value in row.values)
    return Answer(
        kind="downstream",
        word="downstream",
        label=label,
        lines=lines,
        rows=tuple(row for row in rows if row),
        next=step,
        open=None,
        more=None,
        ran=result.ran,
        allowed=Allowed(numbers=(), verdict_words=("reached", "not seen", "not known"), bounds=(), names=names),
    )


# --- the guard, as a switch -----------------------------------------------------------------------


def guard(sentences: Sequence[str], answer: Answer) -> Guarded:
    held = tuple(sentences)
    if os.environ.get("F4_GUARD") == "pass":
        return Guarded(shown=held, reason=None)
    if not 1 <= len(held) <= 2 or any(re.search(r"[\x00-\x1f\x7f-\x9f]", one) for one in held):
        return Guarded(shown=None, reason=NOT_PLAIN)
    if any("F4DROP" in one for one in held):
        return Guarded(shown=None, reason=DROPPED)
    return Guarded(shown=held, reason=None)


def guard_no_numbers(sentences: Sequence[str], answer: Answer) -> Guarded:
    """F5's guard that also bans numbers, which the chat calls in `guard`'s place. Here it is the
    same switch as `guard`: it bans no number, so that a test can still see a sentence printed.
    F5's own tests hold the real ban."""
    return guard(sentences, answer)


# --- the lab's own lines --------------------------------------------------------------------------


def _about(about: str) -> str:
    word = re.sub(r"[^a-z]+", " ", about.lower()).strip()
    for key, marks in (
        ("downloading", ("download",)),
        ("no route", ("route", "match")),
        ("no model", ("no model", "nomodel")),
        ("newer", ("newer", "format")),
        ("folder", ("folder",)),
        ("worded", ("worded",)),
        ("cost", ("cost", "price")),
        ("guard", ("guard", "left out", "note")),
        ("first run", ("first",)),
    ):
        if any(mark in word for mark in marks):
            return key
    raise ValueError(f"the stand-in for F5 knows no line about {about!r}")


def lab_line(about: str, **fields: Any) -> str:
    """F5's lab lines, slot for slot. The slots are named as F5 names them."""

    kind = _about(about)
    if kind == "no model":
        return f"I have no model to read that with. Closest command: {fields['command']}. Add one with /model."
    if kind == "downloading":
        return (
            f"The model is still downloading ({fields['pct']}% of {fields['size']}). "
            f"Closest command: {fields['command']}."
        )
    if kind == "no route":
        return f"I could not match that to a command. Closest command: {fields['command']}."
    if kind == "newer":
        return "This result was written in a format this version does not read. Upgrade poisson-labs."
    if kind == "folder":
        if fields.get("system"):
            return f"this folder  {fields['folder']} · poisson.toml found, system {fields['system']}"
        return f"this folder  {fields['folder']} · no poisson.toml here"
    if kind == "worded":
        whose = fields.get("whose") or WHOSE[fields.get("kind") or fields.get("answer") or "downstream"]
        return f"worded by {fields['model']} {fields['where']} · {whose}"
    if kind == "cost":
        if fields.get("cost") is not None:
            return f"{fields['cost']} for this question · {fields['provider']}'s prices of {fields['date']}"
        return f"{fields['in']} in, {fields['out']} out tokens · price not known for this model"
    if kind == "guard":
        return f"the model's sentence was left out: {fields['reason']}."
    return "Poisson tells you whether a change made your system better or worse, and how sure the measurement is."


def points_up(fraction: float) -> str:
    import math

    return f"{math.ceil(round(fraction * 1000, 6)) / 10:.1f}"
