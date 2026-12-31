"""The sentences of a run that stopped or failed for a reason of its calls' own: a call the
gateway refused before it was sent, a conversation stopped at the limit on its model calls, and
a run whose every conversation ended in the system's own error.

Each is built from what the gateway kept. With `names=False` a sentence holds no name read from
the repo's setup (the model's), for a surface that gives names only as data.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

WHOSE = {"agent": "the agent's call", "user": "the simulated customer's call", "judge": "a judge's call"}
NO_LIMIT = ("Stopped before a call was sent: {call} names no output limit, so {held} has to be held for it, the cost of "
            "the model's maximum output{most}, and {left} was left of the cap{cap}. Set an output limit on that call, or raise the cap.")
#: What is held for a call that names no limit, to a model priced from the setup file: the lab does
#: not know that model's own maximum.
MAXIMUM_OUTPUT = "the model's maximum output"
TABLE_MAXIMUM = "the most output any of its provider's models in the lab's price table gives"
LIMIT = ("Stopped before a call was sent: {call} needs {held} held for it at its output limit{limit}, and {left} was left "
         "of the cap{cap}. Lower that limit, or raise the cap.")
WAITED = " It waited for the run's other calls to settle first."
ALL_ERRORED = "Every conversation ended in an error of the system's own: {n} of {n} ended app_error."
HOST_REFUSED = " The model host answered HTTP {status} to {call}{said} A call its host refuses is not billed."
ERROR_TYPE = " The first error was a {kind}."
FIX = " Nothing was measured. Fix it and run this again."
CALL_LIMIT = ("Your agent made more than {calls} in one conversation. That is the limit set by horizon under [sweep] in poisson.toml. "
              "Raise it there and run this again.")


def _money(value: Any) -> str | None:
    """A money string with its `$`, as written, with cents where it was written with fewer places."""
    if not isinstance(value, str) or not value:
        return None
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return None
    if not amount.is_finite():
        return None
    return f"${amount.quantize(Decimal('0.01')) if amount.as_tuple().exponent > -2 else amount}"


def _count(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _call(namespace: Any, model: Any, names: bool) -> str:
    call = WHOSE.get(namespace if isinstance(namespace, str) else "", "a call")
    return f"{call} to {model}" if names and isinstance(model, str) and model else call


def refused_call(refused: Any, cap: Any = None, *, names: bool = True) -> str | None:
    """The sentence of a run stopped by a call that was refused before it was sent: which call,
    its model, what was held for it and why, what was left of the cap, and what to set. `None`
    for anything that is not such a call's record."""
    if not isinstance(refused, Mapping):
        return None
    held, left = _money(refused.get("held_usd")), _money(refused.get("left_usd"))
    if held is None or left is None:
        return None
    of_cap = f" of {_money(cap)}" if _money(cap) is not None else ""
    call = _call(refused.get("namespace"), refused.get("model"), names)
    limit, most = _count(refused.get("output_limit")), _count(refused.get("max_output_tokens"))
    if limit is None:
        said = NO_LIMIT.format(call=call, held=held, left=left, cap=of_cap, most=f" ({most:,} tokens)" if most is not None else "")
        if refused.get("max_output_from") == "table":
            said = said.replace(MAXIMUM_OUTPUT, TABLE_MAXIMUM)
    else:
        said = LIMIT.format(call=call, held=held, left=left, cap=of_cap, limit=f" of {limit:,} tokens")
    return said + (WAITED if refused.get("waited") is True else "")


def host_refused(rejected: Any, *, names: bool = True) -> str | None:
    """The sentence for the first request a model host refused for what it said, with the
    host's own message; `None` when the gateway kept none."""
    first = next((one for one in rejected or [] if isinstance(one, Mapping)), None)
    if first is None:
        return None
    message = first.get("message")
    said = f': "{message}"' if isinstance(message, str) and message else "."
    return HOST_REFUSED.format(status=first.get("status"), call=_call(first.get("namespace"), first.get("model"), names), said=said).strip()


def call_limit(limit: Any) -> str | None:
    """The sentence of a conversation stopped because its agent made more model calls than
    `[sweep] horizon` allows: the limit, and the line to change. `None` with no such limit."""
    n = _count(limit)
    return None if n is None else CALL_LIMIT.format(calls=f"{n:,} model call{'' if n == 1 else 's'}")


def all_errored(count: int, rejected: Any = None, error_type: Any = None, *, names: bool = True, fix: bool = True, limit: Any = None) -> str:
    """The sentence of a run whose every conversation ended in the system's own error: how
    many, and the reason: the first request a model host refused for what it said, with the
    host's own message, else the kind of the first error. Where the first was stopped at the
    `limit` on its model calls, that sentence alone: it says what happened and what to do."""
    said = ALL_ERRORED.format(n=count)
    refused, stopped = host_refused(rejected, names=names), call_limit(limit)
    if refused is not None:
        said += f" {refused}"
    elif stopped is not None:
        return stopped
    elif isinstance(error_type, str) and error_type.isidentifier():
        said += ERROR_TYPE.format(kind=error_type)
    return said + (FIX if fix else "")
