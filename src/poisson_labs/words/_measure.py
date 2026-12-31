"""What a plan says of the conversations its price was measured from: one row, one date.

A plan's `measure` is one block, or one block a side. The row is the block's that holds the
costliest conversation of all: how many conversations measured that side, the day the costliest
one closed, and the date of the prices it was read at.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from ._plan import MEASURED_ROW, SMOKE_NEXT
from ._read import get


def _is_block(value: Any) -> bool:
    return isinstance(value, Mapping) and "unmeasured" in value and "costliest" in value


def blocks(plan: Any) -> list[Mapping[str, Any]]:
    """A plan's measure blocks, in the order of its sides: one for a plan of one side, none for
    a plan on recorded replies or one made before plans were measured."""
    held = plan.get("measure") if isinstance(plan, Mapping) else None
    if _is_block(held):
        return [held]
    if isinstance(held, Mapping):
        return [one for one in held.values() if _is_block(one)]
    return []


def costliest(plan: Any) -> Mapping[str, Any] | None:
    """The block that holds the plan's costliest measured conversation, or `None` while any
    side is not measured."""
    held = blocks(plan)
    if not held or any(not isinstance(one.get("costliest"), Mapping) or one.get("usd_per_rollout") is None for one in held):
        return None

    def cost(block: Mapping[str, Any]) -> Decimal:
        try:
            return Decimal(str(block["costliest"].get("cost_usd")))
        except (InvalidOperation, ValueError):
            return Decimal(0)

    best = held[0]
    for one in held[1:]:
        if cost(one) > cost(best):
            best = one
    return best


def measured_at(plan: Any) -> str | None:
    """The day the plan's costliest measured conversation closed, `YYYY-MM-DD`."""
    block = costliest(plan)
    at = block["costliest"].get("at") if block is not None else None
    return at[:10] if isinstance(at, str) and len(at) >= 10 else None


def as_of(model: Any = None) -> str | None:
    """The date of the prices a measure was read at: the latest `as_of` among the price table's
    rows for the model or models named, else among all its rows."""
    try:
        from poisson_labs.model import prices

        rows = [row for row in prices() if isinstance(row, Mapping)]
    except Exception:  # noqa: BLE001 - a table that cannot be read gives no date
        return None
    models = [model] if isinstance(model, str) else list(model) if isinstance(model, (list, tuple)) else []
    named = [row for row in rows if row.get("model") in models]
    dates = sorted(str(row["as_of"]) for row in (named or rows) if row.get("as_of") is not None)
    return dates[-1] if dates else None


def row(plan: Any) -> str | None:
    """The `measured` row's text for a measured plan, or `None` for a plan with no measure."""
    block = costliest(plan)
    date = measured_at(plan)
    if block is None or date is None:
        return None
    calls = plan.get("calls") if isinstance(plan, Mapping) else None
    # Every model the costliest conversation called was priced at its own row: the date is the
    # latest among them. A block that names none is dated by the plan's own model.
    held = block.get("costliest")
    called = [held.get(key) for key in ("agent_model", "user_model", "judge_model")] if isinstance(held, Mapping) else []
    own = held.get("file_price") if isinstance(held, Mapping) else None
    if isinstance(own, Mapping):
        # A call was priced from the setup file: its price is the file's, with the file's own date.
        beside = own.get("beside")
        dates = [one for one in (as_of(beside) if beside else None,) if one is not None]
        read_on = own.get("read_on")
        return MEASURED_ROW.format(n=block.get("conversations"), date=date, as_of=" and of ".join(
            [*dates, f"poisson.toml, {f'read {read_on}' if read_on else 'no date given'}"]))
    priced_at = as_of([one for one in called if isinstance(one, str)] or (calls.get("model") if isinstance(calls, Mapping) else None))
    if priced_at is None:
        return None
    return MEASURED_ROW.format(n=block.get("conversations"), date=date, as_of=priced_at)


def smoke_next(not_ready: Any) -> str | None:
    """The next step of a plan that is not measured: the smoke of what no conversation has measured,
    as it is typed in the chat, with no scenario's name."""
    return SMOKE_NEXT if get(not_ready, "reason") == "not_measured" else None
