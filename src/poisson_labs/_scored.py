"""The sentences about how conversations were scored.

The local server writes them, and the terminal, the chat and the MCP server show them as they are. No
line of the MCP server's holds a name read from the repo, so `unnamed` gives the same sentence without
one.
"""

from __future__ import annotations

import re

# --- a comparison that would be scored another way than its baseline --------------------------------

OUTCOMES = "The outcomes in poisson.toml are not the ones the baseline was scored with: {what}. Measure a new baseline first."

_NAMED_OUTCOMES = re.compile(re.escape(OUTCOMES).replace(re.escape(": {what}"), "(: .+)"), re.DOTALL)


def shown(name: str) -> str:
    """A name of the setup file's, written with its printable characters."""
    return "".join(ch for ch in name if ch.isprintable())


def listed(names: list[str]) -> str:
    """"a", "a and b", "a, b and c"."""
    said = [shown(one) for one in names]
    return " and ".join([", ".join(said[:-1]), said[-1]] if len(said) > 1 else said)


def unnamed(sentence: str) -> str:
    """A sentence with no outcome's name in it; any other as it is."""
    held = _NAMED_OUTCOMES.fullmatch(sentence)
    return sentence if held is None else sentence[: held.start(1)] + sentence[held.end(1):]


__all__ = ["OUTCOMES", "listed", "shown", "unnamed"]
