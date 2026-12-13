"""Names and text from elsewhere: what is placed in a slot or a data row is cleaned
first, and a name in a fixed line is cut in the middle past 80 characters."""

from __future__ import annotations

import re
import unicodedata

REPLACEMENT = "�"
SLOT_CAP = 80

#: A whole escape sequence: a CSI sequence, an OSC sequence up to its end, or ESC and one more
#: character. Each becomes one U+FFFD.
_ESCAPE = re.compile(
    r"\x1b\[[0-?]*[ -/]*[@-~]"
    r"|\x9b[0-?]*[ -/]*[@-~]"
    r"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?"
    r"|\x9d[^\x07\x1b\x9c]*(?:\x07|\x9c|\x1b\\)?"
    r"|\x1b[@-Z\\^_]?"
)


def is_control(ch: str) -> bool:
    """A control character, DEL included, or a Unicode line or paragraph separator."""
    return unicodedata.category(ch) in ("Cc", "Zl", "Zp")


def clean(value: object) -> str:
    """Text as it may be placed: each escape sequence, and each control character left, is one
    U+FFFD. The text round them stays."""
    text = value if isinstance(value, str) else str(value)
    text = _ESCAPE.sub(REPLACEMENT, text)
    return "".join(REPLACEMENT if is_control(ch) else ch for ch in text)


def cut(text: str, cap: int = SLOT_CAP) -> str:
    """A name in a fixed line: whole up to `cap` characters, then its start, `…` and its end."""
    if len(text) <= cap:
        return text
    head = cap // 2
    tail = cap - head - 1
    return text[:head] + "…" + text[len(text) - tail :]


def slot(value: object) -> str:
    """A name for a fixed line's slot: cleaned, then cut."""
    return cut(clean(value))
