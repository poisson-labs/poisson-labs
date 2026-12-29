"""What a finished run says of its conversations beside the count of their outcomes.

A rule on a tool is read from the tool calls the run recorded. An agent that runs its own tools can
leave none, and its rule then never matches, or always does. A run with such a rule and no recorded
tool call says that the rule could not be read. That a model asked for a tool does not prove that it
ran, so no rule is read from that.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from poisson_labs import _scored as said
from poisson_labs.runs import _spec as specs

#: The rules that read a conversation's tool calls.
ON_A_TOOL = ("tool_called", "tool_not_called")

Rows = Sequence[Mapping[str, Any]] | None


def _lab(row: Mapping[str, Any]) -> Mapping[str, Any]:
    meta = row.get("meta")
    held = meta.get("lab") if isinstance(meta, Mapping) else None
    return held if isinstance(held, Mapping) else {}


def _outcome(row: Mapping[str, Any]) -> str | None:
    held = row.get("outcome")
    return held if isinstance(held, str) and held else None


def unread_rules(rows: Rows, doc: Mapping[str, Any], other: Callable[[], Rows] | None = None) -> str | None:
    """The sentence of a run whose setup has a rule on a tool by its name, and in which no
    conversation recorded a tool call; `None` for any other run, and for one whose every
    conversation ended in the agent's own error, which no rule was asked about. `other` gives the
    conversations of the run it is compared with: one tool call there shows that this agent's are
    recorded, and that the change makes none."""
    rules = doc.get("rule")
    named = [rule.get("value") for rule in (rules if isinstance(rules, list) else []) if isinstance(rule, Mapping) and rule.get("when") in ON_A_TOOL]
    tools = list(dict.fromkeys(one for one in named if isinstance(one, str) and one))
    held = [_lab(row).get("tools_called") for row in rows or [] if _outcome(row) not in (None, specs.APP_ERROR)]
    if not tools or not held or any(one != [] for one in held):
        return None
    try:
        elsewhere = other is not None and any(_lab(row).get("tools_called") for row in other() or [])
    except Exception:  # noqa: BLE001 - a run Prove's reader cannot give is not known to hold none
        return None
    return None if elsewhere else said.unread(tools)


def of_both(sides: Sequence[str | None]) -> str | None:
    """What a job of two sides says of its rules on a tool: the sentence, when each side gave it."""
    return sides[0] if len(sides) == 2 and None not in sides else None


__all__ = ["of_both", "unread_rules"]
