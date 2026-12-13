"""A downstream answer: the downstream layer's sentences unchanged, its names as data rows, its
refusals verbatim.

The downstream layer's objects are read by their fields. Nothing of that layer is imported: the
words layer depends on the standard library only.
"""

from __future__ import annotations

from typing import Any

from . import _text as text
from ._clean import clean
from ._guard import numbers_in, verdict_words_in
from ._numbers import fmt
from ._objects import Allowed, Answer, Line, Row
from ._read import count, get, newer_version, parsed, reads, unique, unread

SCHEMA = "poisson.downstream/1"
ROW_CAP = 8
#: The downstream lines that mean "this is not the whole answer". `next` comes from one of
#: these, and from no other line.
NOT_WHOLE = frozenset(
    {"repo_not_described", "unplaced", "not_looked_at_not_known", "not_looked_at_not_a_checkout", "not_looked_at_other_repo"}
)
RUNS_NOT_KNOWN = "runs not known"


def _text_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _items(lists: Any, name: str) -> tuple[list[Any], int]:
    """One of the downstream lists: its items, and how many more the list left out."""
    held = getattr(lists, name, None)
    items = getattr(held, "items", None)
    left_out = count(getattr(held, "left_out", None))
    return (list(items) if isinstance(items, (list, tuple)) else []), (left_out or 0)


class _Rows:
    """A downstream answer's data rows, and what they give the guard: every name and every
    number in the fields the rows read, shown or not."""

    def __init__(self) -> None:
        self.rows: list[Row] = []
        self.names: list[str] = []
        self.numbers: list[tuple[str, str]] = []

    def name(self, value: str) -> str:
        """A name, for a row: allowed as the downstream layer gave it and as it is placed."""
        placed = clean(value)
        self.names += [value, placed]
        return placed

    def counted(self, value: int) -> str:
        printed = fmt("count", value)
        self.numbers.append((printed, "count"))
        return printed

    def add(self, label: str, values: list[str], left_out: int) -> None:
        """At most 8 values a row, then `and {n} more`: the list's further items and its `left_out`.
        A list with no items has no row."""
        if not values:
            return
        more = max(0, len(values) - ROW_CAP) + left_out
        shown = values[:ROW_CAP]
        if more:
            shown.append(f"and {self.counted(more)} more")
        self.rows.append(Row(label=label, values=tuple(shown)))


def _rows(lists: Any) -> _Rows:
    out = _Rows()

    values = []
    items, left_out = _items(lists, "changed")
    for item in items:
        node, status = _text_or_none(get(item, "node")), _text_or_none(get(item, "status"))
        if node is None:
            continue
        # The status, as the downstream layer's word, when the part is not `connected`.
        values.append(out.name(node) + (f" · {out.name(status)}" if status and status != "connected" else ""))
    out.add("changed", values, left_out)

    values = []
    items, left_out = _items(lists, "reaches")
    for item in items:
        node, kind = _text_or_none(get(item, "node")), _text_or_none(get(item, "kind"))
        if node is None:
            continue
        values.append(out.name(node) + (f" · {clean(kind)}" if kind else ""))
    out.add("reaches", values, left_out)

    values = []
    items, left_out = _items(lists, "scenarios")
    for item in items:
        scenario, outcome = _text_or_none(get(item, "scenario")), _text_or_none(get(item, "outcome"))
        if scenario is None:
            continue
        # `null` is "runs not known", never a number. A count of zero is a count.
        runs = count(get(item, "runs"))
        said = RUNS_NOT_KNOWN if runs is None else f"{out.counted(runs)} {'run' if runs == 1 else 'runs'}"
        known = text.OUTCOME_WORDS.get(outcome or "", text.OUTCOME_WORDS["unknown"])
        values.append(f"{out.name(scenario)} · {known} · {said}")
    out.add("scenarios", values, left_out)

    values = []
    items, left_out = _items(lists, "not_on_map")
    for item in items:
        name, nearest = _text_or_none(get(item, "name")), get(item, "nearest")
        if name is None:
            continue
        nearest = [nearest] if isinstance(nearest, str) else nearest if isinstance(nearest, (list, tuple)) else []
        near = [out.name(one) for one in nearest if isinstance(one, str)]
        values.append(out.name(name) + (f" · nearest {', '.join(near)}" if near else ""))
    out.add("not on map", values, left_out)

    values = []
    items, left_out = _items(lists, "unmatched_paths")
    for item in items:
        path = _text_or_none(get(item, "path"))
        if path is not None:
            values.append(out.name(path))
    out.add("unmatched", values, left_out)
    return out


def _refusal(result: Any, label: str) -> Answer:
    """A refusal: the downstream layer's sentence as its one line, its `next` and `ran`. Its
    `library` line is data and is no line of the answer."""
    sentence = getattr(result, "sentence", None)
    return Answer(
        kind="refusal",
        word="not here" if getattr(result, "error", None) == "not_here" else "refused",
        label=label,
        lines=(Line(text=sentence if isinstance(sentence, str) else "", tool=text.GRAPH),),
        rows=(),
        next=_text_or_none(getattr(result, "next", None)),
        open=None,
        more=None,
        ran=_text_or_none(getattr(result, "ran", None)),
        allowed=Allowed(numbers=(), verdict_words=(), bounds=(), names=(label,) if isinstance(label, str) else ()),
    )


def downstream(result: Any, *, label: str) -> Answer:
    """The answer for one of the downstream layer's results, an `Answered` or a `Refused`.

    The lines are its headline and its line sentences, in its order, character for character.
    The rows are its lists. `label` is what was asked, and stands on the label
    line, never in a sentence. A document in a schema this version does not read gives the
    newer-version line, or for a newer major of its own family the sentence that pins the tool
    back; nothing a document holds raises."""
    words, lists = getattr(result, "words", None), getattr(result, "lists", None)
    if words is None or lists is None:
        if hasattr(result, "sentence"):
            return _refusal(result, label)
        return newer_version(label)
    document = parsed(getattr(result, "envelope", None))
    if not reads(document, SCHEMA):
        return unread(document, SCHEMA, label)

    headline = getattr(words, "headline", None)
    held = getattr(words, "lines", None)
    held = list(held) if isinstance(held, (list, tuple)) else []
    sentences = [headline if isinstance(headline, str) else ""]
    sentences += [sentence if isinstance(sentence, str) else "" for sentence in (getattr(line, "sentence", None) for line in held)]

    # `next`: the first command carried by one of the "not whole" lines, and none otherwise.
    then = None
    for line in held:
        carried = getattr(line, "next", None)
        if getattr(line, "about", None) in NOT_WHOLE and isinstance(carried, str) and carried:
            then = carried
            break

    rows = _rows(lists)
    # In a downstream answer every number is a count: the layer's own, printed as it wrote them, and
    # the run counts and the counts of names left over.
    numbers = [(printed, "count") for sentence in sentences for printed, _ in numbers_in(sentence)] + rows.numbers
    names = ([label] if isinstance(label, str) else []) + rows.names
    return Answer(
        kind="downstream",
        word="downstream",
        label=label,
        lines=tuple(Line(text=sentence, tool=text.GRAPH) for sentence in sentences),
        rows=tuple(rows.rows),
        next=then,
        open=None,
        more=None,
        ran=_text_or_none(getattr(result, "ran", None)),
        allowed=Allowed(
            numbers=unique(numbers),
            # The downstream outcome words, where its sentences hold them, and only then.
            verdict_words=tuple(verdict_words_in(sentences, text.OUTCOME_WORDS.values())),
            bounds=(),
            names=unique(names),
        ),
    )
