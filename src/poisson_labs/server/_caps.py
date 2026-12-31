"""Whose cap a new plan is held to.

A plan takes the cap its request asks for, else the setup file's. A cap that a coding agent
asks for (the `mcp` client) is held to the file's, which a person accepted: one above it is
brought down to it, and the plan says so. A cap a person sends is taken as it is.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

#: Where a plan's cap came from, kept beside the plan: a plan made again takes the file's cap as
#: it stands then when its cap was the file's, and never keeps a coding agent's above it.
FILE, REQUEST, AGENT = "file", "request", "agent"
#: The client word of a coding agent.
CODING_AGENT = "mcp"
#: What a plan says when a coding agent asked for more than the file allows.
HELD_START = "The cap asked for, "
HELD = HELD_START + "{asked}, is above the {file} in poisson.toml, so this plan is held to {file}."


def above(asked: Any, file: Any) -> bool:
    """Whether a cap asked for is above the file's, compared as amounts. A file with no cap has
    none to be above."""
    try:
        return asked is not None and file is not None and Decimal(str(asked)) > Decimal(str(file))
    except ArithmeticError:
        return False


def _money(amount: Any) -> str:
    """An amount as typed, with its cents: `50` is `$50.00`, and `0.125` stays `$0.125`."""
    held = Decimal(str(amount))
    return f"${held:.2f}" if held == held.quantize(Decimal("0.01")) else f"${held.normalize():f}"


def settle(client: str | None, asked: Any, file: str | None) -> tuple[Any, str, list[str]]:
    """The cap of a new plan, where it came from, and what the plan says of it. `asked` is the
    request's cap, or `None` where it sent none."""
    if asked is None:
        return file, FILE, []
    if client != CODING_AGENT:
        return asked, REQUEST, []
    if above(asked, file):
        return file, FILE, [HELD.format(asked=_money(asked), file=_money(file))]
    return asked, AGENT, []


def outlived(came_from: Any, cap: Any, file: str | None) -> bool:
    """Whether a plan made again leaves its old cap for the file's: it had none, it was the
    file's, or a coding agent asked for it and the file now says less."""
    return cap is None or came_from == FILE or (came_from == AGENT and above(cap, file))
