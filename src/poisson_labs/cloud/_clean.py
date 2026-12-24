"""A text a repo's file or a cloud answer chose, as it may be printed; and what a token looks like.

Every line this package prints with such a text in it goes through `clean`, `slug` or `day`."""

from __future__ import annotations

import re
import unicodedata
from datetime import UTC, datetime

#: What each kind of text is cut to: a name or an id, and a sentence of the backend's.
NAME, SENTENCE = 80, 300
#: Controls, format characters (those that turn a line's direction among them), the line and
#: paragraph separators, and halves of a character: none is printed.
_NOT_PRINTED = ("Cc", "Cf", "Zl", "Zp", "Cs")
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_TOKEN = re.compile(r"[!-~]{20,200}")
_MAY_HOLD_ONE = re.compile(r"[!-~]{20}")


def clean(text: str, length: int = NAME) -> str:
    """The text with `?` for each character that is not printed, cut to `length` and then ending
    in `…`."""
    shown = "".join("?" if unicodedata.category(one) in _NOT_PRINTED else one for one in text[: length + 1])
    return shown if len(shown) <= length else shown[:length] + "…"


def is_slug(text: object) -> bool:
    """Whether this is a team's short name: lowercase letters, digits and single dashes."""
    return isinstance(text, str) and len(text) <= NAME and _SLUG.fullmatch(text) is not None


def slug(text: object) -> str:
    """A team's short name, or `?` for what is none."""
    return str(text) if is_slug(text) else "?"


def is_token(text: object) -> bool:
    """Whether this can be a token: printable ASCII with no space, 20 to 200 characters. Nothing
    else is ever sent as one."""
    return isinstance(text, str) and _TOKEN.fullmatch(text) is not None


def may_hold_a_token(line: str) -> bool:
    """Whether anything in the line has a token's form."""
    return _MAY_HOLD_ONE.search(line) is not None


def day(stamp: object) -> str | None:
    """The day of a time the backend wrote, in UTC, or `None` where it is no time with a zone."""
    if not isinstance(stamp, str):
        return None
    try:
        at = datetime.fromisoformat(stamp)
        return None if at.tzinfo is None else at.astimezone(UTC).date().isoformat()
    except (ValueError, OverflowError):
        return None
