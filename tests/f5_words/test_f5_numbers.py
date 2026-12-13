"""F5.10: one formatter for every number a fixed line prints, and the limit rounded up.

The layer has `points_up` and `fmt(kind, value)`, so that each row of the number table can be
held: the kinds are `count`, `points`, `limit`, `money`, `q`, `duration` and `time`. Where the
table follows Prove's look rule 10, the cases are Prove's own (`poisson_prove._look`, read at
`00daf79`). The home prompt's "2 hours ago" is not tested here.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

import f5_support as s
from f5_support import answered

LABEL = "prompts/refunds.md, as a file"

# --- the limit, rounded up --------------------------------------------------------------------------

UP = {
    # the three worked examples
    0.1684: "16.9",
    0.168: "16.8",
    0.16801: "16.9",
    # at a tenth of a point exactly: no higher
    0.1: "10.0",
    0.07: "7.0",
    0.29: "29.0",
    0.57: "57.0",
    0.583: "58.3",
    0.007: "0.7",
    0.014: "1.4",
    0.058: "5.8",
    0.082: "8.2",
    0.112: "11.2",
    0.001: "0.1",
    0.5: "50.0",
    1.0: "100.0",
    0.0: "0.0",
    # just above one: the next
    0.1681: "16.9",
    0.16899: "16.9",
    0.1231: "12.4",
    0.0001: "0.1",
    0.00001: "0.1",
    0.9999: "100.0",
    0.5001: "50.1",
    0.16800000001: "16.9",
    0.524: "52.4",
    0.5241: "52.5",
}


@pytest.mark.parametrize("fraction,points", UP.items(), ids=[repr(key) for key in UP])
def test_f5_10_points_up_is_the_smallest_one_decimal_value_at_or_above(fraction: float, points: str) -> None:
    """F5.10: a limit is the fraction as points, to one decimal, rounded up: the smallest
    one-decimal value at or above the true one. 0.1684 gives 16.9, 0.168 gives 16.8, 0.16801 gives
    16.9. (It catches the limit 0.1684 printed as 16.8.)"""
    assert s.lab().points_up(fraction) == points


def test_f5_10_points_up_never_states_a_limit_below_the_true_one() -> None:
    """F5.10: over a thousand fractions, the points printed are never below the true value, and less
    than a tenth of a point above it."""
    from decimal import Decimal

    points_up = s.lab().points_up
    for n in range(0, 10000, 7):
        fraction = n / 10000
        true = Decimal(str(fraction)) * 100
        shown = Decimal(points_up(fraction))
        assert true <= shown < true + Decimal("0.1"), f"{fraction} is shown as {shown}"
        assert points_up(fraction) == f"{shown:.1f}"


def test_f5_10_the_limit_kind_is_points_up() -> None:
    """F5.10: `fmt("limit", x)` is `points_up(x)`."""
    w = s.lab()
    for fraction in UP:
        assert w.fmt("limit", fraction) == w.points_up(fraction)


# --- the number table, kind by kind ---------------------------------------------------------------

UTC = dt.UTC
KINDS: dict[str, list[tuple[Any, str]]] = {
    # an integer with thousands separators
    "count": [(4200, "4,200"), (0, "0"), (1, "1"), (999, "999"), (1000, "1,000"), (1746, "1,746"), (1234567, "1,234,567")],
    # a change or a rate difference, from a fraction: x100, one decimal
    "points": [(0.168, "16.8"), (0.1684, "16.8"), (0.1686, "16.9"), (0.05, "5.0"), (0.0, "0.0"), (1.0, "100.0"), (0.9, "90.0"), (0.333, "33.3")],
    # Prove's look rule 10: $1.63; two significant digits below $0.10; $0 for nothing at all;
    # a declared rate, as written
    "money": [
        (1.63, "$1.63"),
        (2, "$2.00"),
        (2.0, "$2.00"),
        (0.5, "$0.50"),
        (0.1, "$0.10"),
        (1234.5, "$1,234.50"),
        (0.021, "$0.021"),
        (0.0214, "$0.021"),
        (0.0052, "$0.0052"),
        (0.0274, "$0.027"),
        (0, "$0"),
        ("0.0274", "$0.0274"),
        ("0.02740", "$0.02740"),
    ],
    # three decimals, or 2.3e-08 below 0.001
    "q": [(0.004, "0.004"), (0.0123, "0.012"), (0.5, "0.500"), (1, "1.000"), (0.001, "0.001"), (2.3e-08, "2.3e-08"), (0.00023, "2.3e-04"), (0, "0.000")],
    # 1 min 40 s, 1 h 36 min
    "duration": [(100, "1 min 40 s"), (5760, "1 h 36 min"), (125, "2 min 5 s"), (7500, "2 h 5 min"), (3599, "59 min 59 s")],
    # UTC with Z
    "time": [
        (dt.datetime(2026, 11, 21, 8, 0, 0, tzinfo=UTC), "2026-11-21T08:00:00Z"),
        (dt.datetime(2026, 11, 21, 8, 29, 59, tzinfo=UTC), "2026-11-21T08:29:59Z"),
        (dt.datetime(2026, 11, 21, 10, 0, 0, tzinfo=dt.timezone(dt.timedelta(hours=2))), "2026-11-21T08:00:00Z"),
        (dt.datetime(2026, 12, 31, 20, 30, 0, tzinfo=dt.timezone(dt.timedelta(hours=-5))), "2027-01-01T01:30:00Z"),
    ],
}
CASES = [(kind, value, printed) for kind, cases in KINDS.items() for value, printed in cases]


@pytest.mark.parametrize("kind,value,printed", CASES, ids=[f"{kind} {value!r}" for kind, value, _ in CASES])
def test_f5_10_the_formatter_follows_section_7s_table(kind: str, value: Any, printed: str) -> None:
    """F5.10: each kind of number is printed by its row of the table."""
    assert s.lab().fmt(kind, value) == printed


def test_f5_10_a_kind_the_table_does_not_have_is_an_error() -> None:
    """F5.10: `fmt` formats the table's kinds and no other."""
    for kind in ("", "percent", "rate", "ago", "COUNT"):
        with pytest.raises(ValueError):
            s.lab().fmt(kind, 1)


def test_f5_10_a_rate_difference_is_points_and_never_a_percent_sign() -> None:
    """F5.10: points carry no sign of their own and no unit: the line's template writes "points"."""
    w = s.lab()
    for printed in (w.fmt("points", 0.168), w.fmt("limit", 0.1684), w.points_up(0.1684)):
        assert printed.replace(".", "").isdigit(), printed


# --- the formatter in the downstream answer's lines -----------------------------------------------


def test_f5_10_counts_in_a_downstream_answer_have_thousands_separators() -> None:
    """F5.10: the counts a downstream answer prints (a run count, the names left over) are the
    formatter's: `1,746 runs`, `and 1,240 more`."""
    result = answered(
        scenarios=[s.scenario("refund_request", "reached", 1746), s.scenario("seat_change", "not_seen", 1000000)],
        reaches=[s.reach(f"tool:tool_{i}", "tool") for i in range(40)],
        left_out={"reaches": 1208},
    )
    rows = dict(s.rows_in(s.lab().downstream(result, label=LABEL)))
    assert rows["scenarios"] == ("refund_request · reached · 1,746 runs", "seat_change · not seen · 1,000,000 runs")
    assert rows["reaches"][-1] == "and 1,240 more"


def test_f5_10_the_allowed_set_holds_each_number_as_it_was_printed() -> None:
    """F5.10: each number the formatter prints is entered in the answer's allowed set with its
    class, so the guard compares exactly what was printed. In a downstream answer every number is a
    count."""
    result = answered(
        scenarios=[s.scenario("refund_request", "reached", 1746), s.scenario("seat_change", "not_seen", 31)],
        reaches=[s.reach(f"tool:tool_{i}", "tool") for i in range(40)],
        left_out={"reaches": 1208},
    )
    answer = s.lab().downstream(result, label=LABEL)
    numbers = s.allowed_of(answer)["numbers"]
    assert {("1,746", "count"), ("31", "count"), ("1,240", "count")} <= numbers
    # the numbers of F7's own sentences, printed as F7 wrote them
    assert {("1", "count"), ("2", "count"), ("3", "count")} <= numbers
    assert {cls for _, cls in numbers} == {"count"}
    s.passes(("refund_request has 1,746 runs.",), answer)
    s.passes(("refund_request has 1746 runs.",), answer)
    s.dropped(("refund_request has 1,747 runs.",), answer, 2)
    s.dropped(("refund_request has 1.746 runs.",), answer, 2)
