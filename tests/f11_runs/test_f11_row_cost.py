"""A row's cost is at the top of its `meta`, beside the lab's own copy.

Every row the harness writes carries what the conversation's model calls cost as
`meta["cost_usd"]`, the same value as `meta["lab"]["cost_usd"]`: a reader of rows that knows
nothing of the lab's own keys finds the price under the plain name. A replayed conversation
called no model; both are `null`, and the key is still there.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import f11_format as fmt


def test_a_recorded_row_carries_its_cost_at_the_top_of_meta(bench: Any) -> None:
    session = bench.record()
    ran = bench.sweep(session, ["order-status", "refund-simple"])
    bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.rows)
    assert ran.rows
    for row in ran.rows:
        meta = row["meta"]
        assert "cost_usd" in meta, sorted(meta)
        assert meta["cost_usd"] == meta["lab"]["cost_usd"]
        assert fmt.is_money(meta["cost_usd"]) and Decimal(meta["cost_usd"]) > 0, meta["cost_usd"]


def test_a_replayed_row_carries_the_key_with_no_cost(bench: Any) -> None:
    first = bench.record()
    made = bench.sweep(first, ["order-status"])
    bench.close(first)
    session = bench.gateway("replay")
    ran = bench.sweep(session, ["order-status"], pair_with=made.run_id)
    bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.rows)
    for row in ran.rows:
        meta = row["meta"]
        assert "cost_usd" in meta, sorted(meta)
        assert meta["cost_usd"] is None and meta["lab"]["cost_usd"] is None
