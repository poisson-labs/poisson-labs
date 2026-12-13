"""Reading a document: a schema is checked before anything is read, a key that starts
with `_` is never read, and odd content never raises."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from . import _text as text
from . import _too_new
from ._clean import clean
from ._objects import NOTHING_ALLOWED, Answer, Line

#: The longest sentence a server may hand on to be printed as given.
SAID_CAP = 400


def reads(document: Any, schema: str) -> bool:
    """Whether a document says it is in `schema` (`name/major`), exactly."""
    return isinstance(document, Mapping) and isinstance(document.get("schema"), str) and document["schema"] == schema


def parsed(document: Any) -> Any:
    """A document given as text, read; `None` when it is not JSON."""
    if not isinstance(document, str):
        return document
    try:
        return json.loads(document)
    except ValueError:
        return None


def get(item: Any, key: str) -> Any:
    """A key of a mapping, or `None`. A key that starts with `_` is never read."""
    if key.startswith("_") or not isinstance(item, Mapping):
        return None
    return item.get(key)


def count(value: Any) -> int | None:
    """A count: a whole number, zero or above. Anything else is no count."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def newer_version(label: str | None = None, ran: str | None = None) -> Answer:
    """The answer for a document this version does not read: the newer-version
    line alone, no word, no row, and nothing the guard would accept."""
    return Answer(
        kind="lab",
        word=None,
        label=label,
        lines=(Line(text=text.NEWER_VERSION, tool=None, about="newer_version"),),
        rows=(),
        next=None,
        open=None,
        more=None,
        ran=ran,
        allowed=NOTHING_ALLOWED,
    )


def _alone(line: Line, label: str | None, ran: str | None) -> Answer:
    return Answer(kind="lab", word=None, label=label, lines=(line,), rows=(), next=None, open=None, more=None, ran=ran,
                  allowed=NOTHING_ALLOWED)  # fmt: skip


def too_new(said: str, label: str | None = None, ran: str | None = None) -> Answer:
    """The answer for a tool's document newer than the lab reads: the one sentence that names the
    tool, both ids and the pin back, alone. No word, no row, and nothing the guard would accept."""
    return _alone(Line(text=said, tool=None, about="tool_too_new"), label, ran)


def unread(document: Any, schema: str, label: str | None = None, ran: str | None = None) -> Answer:
    """The answer for a tool's document that is not `schema`, the id this place reads: the
    too-new sentence when it is that family at a higher major, the newer-version line for any
    other id. Nothing of the document is read beyond its `schema`."""
    said = _too_new.sentence(get(document, "schema"), schema)
    return newer_version(label, ran) if said is None else too_new(said, label, ran)


def marked(not_read: Any, schema: str, ran: str | None = None) -> Answer:
    """The answer for a record the server did not read out (`not_read`). Marked `tool_too_new`,
    it is the server's own sentence as given, when the server gave one that can be printed, and
    otherwise the sentence built here from the id found. Marked anything else, the
    newer-version line."""
    if get(not_read, "reason") != _too_new.REASON:
        return newer_version(ran=ran)
    given = get(not_read, "sentence")
    if isinstance(given, str) and given and len(given) <= SAID_CAP and clean(given) == given:
        return too_new(given, ran=ran)
    said = _too_new.sentence(get(not_read, "found"), schema)
    return newer_version(ran=ran) if said is None else too_new(said, ran=ran)


def unique(values: Any) -> tuple[Any, ...]:
    """The values in their order, each once."""
    return tuple(dict.fromkeys(values))
