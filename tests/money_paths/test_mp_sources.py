"""A plan of two sides says where every side's price came from.

`estimate_source` stays one line: the basis of the side that holds the costliest measured
conversation, the side the plan's `measured` row is of. `estimate_sources` lists every side's
basis, in the order of the plan's `sides`. With no estimate both are `null`.
"""

from __future__ import annotations

import importlib
from typing import Any


def sources(sides: dict[str, Any], measure: dict[str, Any], estimate: Any = "1.00") -> tuple[Any, Any]:
    return importlib.import_module("poisson_labs.server._runs").side_sources(sides, measure, estimate)


def side(basis: Any) -> dict[str, Any]:
    return {"cost": {"agent_basis": basis, "total_usd": 0.5}}


def block(cost: Any) -> dict[str, Any]:
    return {"usd_per_rollout": cost, "conversations": 3, "unmeasured": [], "costliest": None if cost is None else {"cost_usd": cost}}


def test_every_sides_basis_is_listed_in_the_order_of_the_sides() -> None:
    one, each = sources({"old": side("basis of old"), "new": side("basis of new")}, {"old": block("0.10"), "new": block("0.40")})
    assert each == ["basis of old", "basis of new"]
    assert one == "basis of new", "the one line is not the costliest side's"


def test_the_one_line_is_the_costliest_sides_whichever_comes_first() -> None:
    one, each = sources({"a": side("basis of a"), "b": side("basis of b")}, {"a": block("0.90"), "b": block("0.40")})
    assert (one, each) == ("basis of a", ["basis of a", "basis of b"])


def test_sides_that_cost_the_same_give_the_first_sides_line() -> None:
    one, each = sources({"base": side("basis of base"), "change": side("basis of change")}, {"base": block("0.40"), "change": block("0.40")})
    assert (one, each) == ("basis of base", ["basis of base", "basis of change"])


def test_with_no_estimate_neither_is_given() -> None:
    assert sources({"old": side("basis of old"), "new": side("basis of new")}, {"old": block("0.10"), "new": block("0.40")}, None) == (None, None)


def test_a_side_whose_document_gives_no_basis_is_null_in_the_list() -> None:
    one, each = sources({"old": side(None), "new": side("basis of new")}, {"old": block("0.10"), "new": block("0.40")})
    assert (one, each) == ("basis of new", [None, "basis of new"])
