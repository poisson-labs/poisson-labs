"""The chat's cost line counts every kind of token a reply reports at its own rate.

An Anthropic reply reports its cache tokens apart from its input tokens: tokens read from the
cache, and tokens written to it for five minutes or for an hour. Each has its own price in the
table's row. The line under an answer adds them all; a row with no such rate prices those tokens
at its input rate, and a cache read never above it.
"""

from __future__ import annotations

import importlib
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

ROW = {"provider": "anthropic", "model": "claude-sonnet-5-5", "input_usd_per_mtok": Decimal("2.00"), "output_usd_per_mtok": Decimal("10.00"),
       "cache_read_usd_per_mtok": Decimal("0.10"), "cache_write_5m_usd_per_mtok": Decimal("2.50"),
       "cache_write_1h_usd_per_mtok": Decimal("4.00"), "as_of": "2026-12-10"}
DATED = "Anthropic's prices of 2026-12-10"


def model() -> Any:
    return importlib.import_module("poisson_labs.model")


def choice() -> Any:
    return model().Choice(kind="api", provider="anthropic", model="claude-sonnet-5-5", url=None, key_env=None)


def reported(**usage: Any) -> Any:
    """What the lab keeps of an Anthropic reply's usage, read as the client package gives it."""
    return importlib.import_module("poisson_labs.model._api").anthropic_usage(SimpleNamespace(**usage))


def test_an_anthropic_replys_cache_tokens_are_kept_by_kind() -> None:
    used = reported(input_tokens=200_000, output_tokens=100_000, cache_read_input_tokens=500_000, cache_creation_input_tokens=300_000,
                    cache_creation=SimpleNamespace(ephemeral_5m_input_tokens=200_000, ephemeral_1h_input_tokens=100_000))
    assert (used.input_tokens, used.output_tokens) == (1_000_000, 100_000), "every token of the prompt is an input token"
    assert (used.cache_read_tokens, used.cache_write_5m_tokens, used.cache_write_1h_tokens) == (500_000, 200_000, 100_000)


def test_cache_writes_a_reply_does_not_split_were_written_for_five_minutes() -> None:
    used = reported(input_tokens=200_000, output_tokens=100_000, cache_read_input_tokens=0, cache_creation_input_tokens=300_000)
    assert (used.cache_write_5m_tokens, used.cache_write_1h_tokens) == (300_000, 0)


def test_a_reply_with_no_cache_tokens_is_as_it_was() -> None:
    used = reported(input_tokens=1_200, output_tokens=40, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    assert used == model().Usage(input_tokens=1_200, output_tokens=40)
    assert reported(input_tokens=None, output_tokens=40) is None


def test_the_cost_line_prices_cache_reads_and_both_kinds_of_cache_write() -> None:
    """200,000 plain input tokens at $2.00, 500,000 read at $0.10, 200,000 written for five
    minutes at $2.50, 100,000 written for an hour at $4.00, 100,000 out at $10.00, a million:
    $0.40 + $0.05 + $0.50 + $0.40 + $1.00."""
    m = model()
    used = m.Usage(input_tokens=1_000_000, output_tokens=100_000, cache_read_tokens=500_000, cache_write_5m_tokens=200_000,
                   cache_write_1h_tokens=100_000)
    assert m.cost_line(used, choice(), [ROW]) == f"$2.35 for this question · {DATED}"


def test_a_row_with_no_cache_rates_prices_those_tokens_as_input() -> None:
    m = model()
    used = m.Usage(input_tokens=1_000_000, output_tokens=100_000, cache_read_tokens=500_000, cache_write_5m_tokens=200_000,
                   cache_write_1h_tokens=100_000)
    plain = {key: value for key, value in ROW.items() if not key.startswith("cache_")}
    assert m.cost_line(used, choice(), [plain]) == f"$3.00 for this question · {DATED}"


def test_an_hours_write_on_a_row_with_no_hour_rate_is_priced_as_input() -> None:
    m = model()
    used = m.Usage(input_tokens=1_000_000, output_tokens=0, cache_write_1h_tokens=1_000_000)
    row = {key: value for key, value in ROW.items() if key != "cache_write_1h_usd_per_mtok"}
    assert m.cost_line(used, choice(), [row]) == f"$2.00 for this question · {DATED}"


def test_the_chat_adds_a_turns_cache_tokens_up_with_the_rest() -> None:
    """Two calls of one turn: the line is priced on the cache tokens of both."""
    m = model()
    session = importlib.import_module("poisson_labs.chat._session")
    one = m.Usage(input_tokens=600_000, output_tokens=50_000, cache_read_tokens=300_000, cache_write_5m_tokens=100_000)
    two = m.Usage(input_tokens=400_000, output_tokens=50_000, cache_read_tokens=200_000, cache_write_5m_tokens=100_000, cache_write_1h_tokens=100_000)
    total = session.total_usage(m, [one, two])
    assert total == m.Usage(input_tokens=1_000_000, output_tokens=100_000, cache_read_tokens=500_000, cache_write_5m_tokens=200_000,
                            cache_write_1h_tokens=100_000)
    assert m.cost_line(total, choice(), [ROW]) == f"$2.35 for this question · {DATED}"
