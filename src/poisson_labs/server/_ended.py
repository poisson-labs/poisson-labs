"""What a finished run says of its conversations beside the count of their outcomes.

A first run has one conversation of each customer, so with few of them each is named with its
outcome. One that was stopped at the most turns a conversation may take says that limit and the line
that sets it, and nothing of whether the customer had more to write, which the run does not know.

A rule on a tool is read from the tool calls the run recorded. An agent that runs its own tools can
leave none, and its rule then never matches, or always does. A run with such a rule and no recorded
tool call says that the rule could not be read. That a model asked for a tool does not prove that it
ran, so no rule is read from that.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from poisson_labs import _scored as said
from poisson_labs.runs import _spec as specs
from poisson_labs.runs import _store as stores

#: The most customers whose outcomes are given one by one.
MOST_NAMED = 10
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


def turn_limit(row: Mapping[str, Any], doc: Mapping[str, Any]) -> int | None:
    """The most turns a conversation may take (`[conversation] horizon`), for a conversation that was
    stopped there; `None` for one that ended another way, or when that is not known. A customer of
    version 2 says why a conversation ended. One of version 1 is asked for no word after the last
    turn, so a conversation that has all its turns was stopped there."""
    conversation, sweep = doc.get("conversation"), doc.get("sweep")
    limit = conversation.get("horizon") if isinstance(conversation, Mapping) else None
    lab = _lab(row)
    if not isinstance(limit, int) or isinstance(limit, bool) or lab.get("error") is not None or stores.call_limit(dict(row)) is not None:
        return None
    turns = row.get("t") if isinstance(sweep, Mapping) and sweep.get("t_unit") == "turns" else None
    stopped = lab.get("ended") == "turns" or (lab.get("ended") is None and turns == limit)
    return limit if stopped else None


def _at_the_limit(limits: list[int], total: int) -> str | None:
    if not limits:
        return None
    turns = f"{limits[0]} turn{'' if limits[0] == 1 else 's'}"
    return said.AT_THE_LIMIT.format(turns=turns) if total == 1 else said.SOME_AT_THE_LIMIT.format(n=len(limits), total=total, turns=turns)


def one_by_one(rows: Rows, doc: Mapping[str, Any]) -> list[str]:
    """What a first run says under its count of outcomes: a line for each customer when there are two
    to ten, in the setup's order, and where a conversation was stopped at the limit on its turns, that."""
    ended = [row for row in rows or [] if _outcome(row) is not None]
    customers: dict[str, list[Mapping[str, Any]]] = {one: [] for one in specs.scenario_ids(dict(doc))}
    for row in ended:
        customers.setdefault(str(stores.scenario_of(dict(row))), []).append(row)
    customers = {one: held for one, held in customers.items() if held}
    if not 1 < len(customers) <= MOST_NAMED:
        whole = _at_the_limit([limit for row in ended if (limit := turn_limit(row, doc)) is not None], len(ended))
        return [] if whole is None else [whole]
    lines = []
    for one, held in customers.items():
        counts = Counter(said.shown(str(_outcome(row))) for row in held)
        how = [outcome if len(held) == 1 else f"{outcome} {n} of {len(held)}" for outcome, n in counts.most_common()]
        limited = _at_the_limit([limit for row in held if (limit := turn_limit(row, doc)) is not None], len(held))
        lines.append(said.CUSTOMER.format(customer=said.shown(one), ended=", ".join([*how, *([] if limited is None else [limited])])))
    return lines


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


__all__ = ["MOST_NAMED", "of_both", "one_by_one", "turn_limit", "unread_rules"]
