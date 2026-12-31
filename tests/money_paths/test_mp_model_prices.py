"""The price table's rows for Anthropic's earlier models, and what a plan says of a model with none.

Each figure is the one the provider's own pages showed on 2026-12-29:
https://platform.claude.com/docs/en/about-claude/pricing for the prices,
https://platform.claude.com/docs/en/about-claude/models/overview for the most a model answers and
reads, and https://platform.claude.com/docs/en/build-with-claude/vision for an image.
"""

from __future__ import annotations

import datetime
import importlib
from decimal import Decimal
from typing import Any

import pytest

import f11_support as s
import f11_system as system

READ = datetime.date(2026, 12, 29)
DOCS = "https://platform.claude.com/docs/en/"
RATES = ("input_usd_per_mtok", "output_usd_per_mtok", "cache_read_usd_per_mtok", "cache_write_5m_usd_per_mtok", "cache_write_1h_usd_per_mtok")
#: Input, output, a cache read, a five-minute write and an hour's write, in dollars a million
#: tokens; then the most output, the most input and the most an image is billed at, in tokens.
ROWS = {
    "claude-haiku-4-5": (("1.00", "5.00", "0.10", "1.25", "2.00"), 64_000, 200_000, 1_568),
    "claude-opus-4-5": (("5.00", "25.00", "0.50", "6.25", "10.00"), 64_000, 200_000, 1_568),
    "claude-sonnet-5": (("2.00", "10.00", "0.20", "2.50", "4.00"), 128_000, 1_000_000, 4_784),
}


def rows() -> list[dict[str, Any]]:
    return [dict(row) for row in importlib.import_module("poisson_labs.model").prices()]


@pytest.mark.parametrize("model", ROWS)
def test_the_row_is_what_the_providers_pages_give(model: str) -> None:
    [row] = [row for row in rows() if row["model"] == model]
    rates, output, window, image = ROWS[model]
    assert row["provider"] == "anthropic" and {key: Decimal(str(row[key])) for key in row if key.endswith("_usd_per_mtok")} == \
        dict(zip(RATES, map(Decimal, rates)))
    assert "long_above_tokens" not in row, "a prompt of any length is billed at one rate"
    assert (row["max_output_tokens"], row["max_input_tokens"], row["max_image_tokens"]) == (output, window, image)
    assert {row[key] for key in ("as_of", "max_output_as_of", "max_input_as_of", "max_image_as_of")} == {READ}
    assert [row[key] for key in ("source", "max_output_source", "max_input_source", "max_image_source")] == \
        [DOCS + page for page in ("about-claude/pricing", "about-claude/models/overview", "about-claude/models/overview", "build-with-claude/vision")]


def test_a_model_its_provider_no_longer_serves_has_no_row() -> None:
    assert not {"claude-sonnet-4-5", "gpt-5-mini"} & {row["model"] for row in rows()}


def test_a_judge_on_an_earlier_model_is_priced_as_its_row_says(bench: Any) -> None:
    """A call to the model leaves the gateway, and is counted at the row's own rates."""
    session = bench.gateway("live")
    wire = s.Wire(session)
    wire.open()
    assert wire.messages("judge", "hello", model="claude-haiku-4-5").status == 200
    wire.close()
    usage = bench.provider.usage(bench.provider.got[-1])
    [line] = bench.ledger()
    [row] = [row for row in rows() if row["model"] == "claude-haiku-4-5"]
    assert line["model"] == "claude-haiku-4-5" and Decimal(line["cost_usd"]) == s.lab("poisson_labs.tape._prices").cost(usage, row) > 0


def test_a_plan_on_a_model_with_no_price_says_what_to_do(worlds: Any) -> None:
    world = worlds(system_options={"model": system.UNPRICED_MODEL})
    plan = world.planned(kind="smoke")
    told = plan["not_ready"]
    assert plan["ready"] is False and told["reason"] == "cannot_price" and told["names"] == [system.UNPRICED_MODEL], told
    version = importlib.import_module("poisson_labs.server._runs").lab_version()
    assert told["sentence"] == (f"The price table (version {version}) holds no price for {system.UNPRICED_MODEL}, so a run could not be held "
                                "to its cap. Name another model, or give its price under [model.price] in poisson.toml."), told["sentence"]
