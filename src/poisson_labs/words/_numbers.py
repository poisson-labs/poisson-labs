"""One formatter for every number a fixed line prints, so the guard
compares exactly what was printed."""

from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from typing import Any

KINDS: tuple[str, ...] = ("count", "points", "limit", "money", "q", "duration", "time", "ratio")
_TENTH = Decimal("0.1")


def _decimal(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise TypeError("a number is needed, not a truth value")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    # A float is taken as it is written, so 0.07 is seven hundredths and not the binary value
    # nearest to it: 0.07 as a limit is 7.0 points, never 7.1.
    return Decimal(str(value))


def _count(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, int):
        whole = _decimal(value)
        if whole != whole.to_integral_value():
            raise ValueError(f"a count is a whole number: {value!r}")
        value = int(whole)
    return f"{value:,}"


def _points(value: Any) -> str:
    return f"{(_decimal(value) * 100).quantize(_TENTH, rounding=ROUND_HALF_UP):.1f}"


def points_up(fraction: float) -> str:
    """A limit, from a fraction: as points, to one decimal, rounded up: the
    smallest one-decimal value at or above the true one. 0.1684 is `16.9`; 0.168 is `16.8`."""
    return f"{(_decimal(fraction) * 100).quantize(_TENTH, rounding=ROUND_CEILING):.1f}"


def _money(value: Any) -> str:
    """Money as Prove prints it: `$1.63`; two significant digits below $0.10; `$0` for nothing at
    all; a declared rate, given as text, as written."""
    if isinstance(value, str):
        return f"${value}"
    amount = _decimal(value)
    if amount == 0:
        return "$0"
    sign, amount = ("-", -amount) if amount < 0 else ("", amount)
    if amount < _TENTH:
        two = amount.quantize(Decimal(1).scaleb(amount.adjusted() - 1), rounding=ROUND_HALF_EVEN)
        if two < _TENTH:
            return f"{sign}${two:f}"
    return f"{sign}${amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_EVEN):,.2f}"


def _q(value: Any) -> str:
    """Three decimals, or `2.3e-08` below 0.001, as Prove prints it."""
    q = float(value)
    if q == 0:
        return "0.000"
    if abs(q) < 0.001:
        return f"{q:.1e}"
    return f"{q:.3f}"


def _duration(value: Any) -> str:
    """`1 min 40 s`, `1 h 36 min`. Under a minute, `3.9 s`, as Prove prints it."""
    seconds = _decimal(value)
    if seconds < 60:
        return f"{seconds.quantize(_TENTH, rounding=ROUND_HALF_UP):.1f} s"
    whole = int(seconds.to_integral_value(rounding=ROUND_HALF_UP))
    if whole < 3600:
        return f"{whole // 60} min {whole % 60} s"
    return f"{whole // 3600} h {whole % 3600 // 60} min"


def _ratio(value: Any) -> str:
    """A hazard ratio: two decimals. The smallest one Trace could have detected is a limit, so
    it is rounded up."""
    return f"{_decimal(value).quantize(Decimal('0.01'), rounding=ROUND_CEILING):.2f}"


def _time(value: Any) -> str:
    """UTC with `Z`. A time that names no zone is taken as UTC already: nothing here asks the
    machine what its zone is."""
    offset = value.utcoffset()
    if offset is not None:
        value = value - offset
    return f"{value.year:04d}-{value.month:02d}-{value.day:02d}T{value.hour:02d}:{value.minute:02d}:{value.second:02d}Z"


_FORMATTERS = {
    "count": _count,
    "points": _points,
    "limit": points_up,
    "money": _money,
    "q": _q,
    "duration": _duration,
    "time": _time,
    "ratio": _ratio,
}


def fmt(kind: str, value: Any) -> str:
    """A number as a fixed line prints it. `kind` is one of eight: `count`, `points`, `limit`,
    `money`, `q`, `duration`, `time`, `ratio`. Any other is a `ValueError`. It carries no unit of its
    own but money's `$`: the line's template writes "points"."""
    try:
        formatter = _FORMATTERS[kind]
    except (KeyError, TypeError):
        raise ValueError(f"fmt has no kind {kind!r}; the kinds are {', '.join(KINDS)}") from None
    return formatter(value)
