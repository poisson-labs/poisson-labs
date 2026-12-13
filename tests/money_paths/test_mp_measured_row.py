"""A plan's `measured` row gives the date of every price its costliest conversation was read at.

The costliest measured conversation called up to three models: the agent's, the simulated
customer's and the judge's. The row's price date is the latest `as_of` among the price table's
rows for those three, on the side that holds the costliest conversation, not the date of the
agent's row alone.
"""

from __future__ import annotations

import importlib
from typing import Any

import pytest


def measure_words() -> Any:
    return importlib.import_module("poisson_labs.words._measure")


TABLE = [
    {"provider": "openai", "model": "agent-model", "input_usd_per_mtok": 1, "output_usd_per_mtok": 2, "as_of": "2026-10-01"},
    {"provider": "openai", "model": "customer-model", "input_usd_per_mtok": 1, "output_usd_per_mtok": 2, "as_of": "2026-12-01"},
    {"provider": "anthropic", "model": "judge-model", "input_usd_per_mtok": 1, "output_usd_per_mtok": 2, "as_of": "2026-11-01"},
    {"provider": "openai", "model": "another-model", "input_usd_per_mtok": 1, "output_usd_per_mtok": 2, "as_of": "2026-12-09"},
]


def block(cost: str, at: str, **models: Any) -> dict[str, Any]:
    costliest = {"cost_usd": cost, "at": at, "commit": "0" * 40, "job": "shop-smoke-1", "agent_model": "agent-model",
                 "user_model": "agent-model", "judge_model": "agent-model", **models}
    return {"usd_per_rollout": cost, "conversations": 6, "unmeasured": [], "scenarios": [], "costliest": costliest, "prices_version": "t"}


@pytest.fixture(autouse=True)
def table(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(importlib.import_module("poisson_labs.model"), "prices", lambda: [dict(row) for row in TABLE])


def test_the_price_date_is_the_latest_among_the_three_models_of_the_costliest_conversation() -> None:
    plan = {"calls": {"client": "openai", "model": "agent-model"},
            "measure": block("0.40", "2026-12-08T10:00:00Z", user_model="customer-model", judge_model="judge-model")}
    assert measure_words().row(plan) == "costliest of 6 conversations, on 2026-12-08; prices of 2026-12-01"


def test_with_one_model_for_all_three_the_date_is_that_rows() -> None:
    plan = {"calls": {"client": "openai", "model": "agent-model"}, "measure": block("0.40", "2026-12-08T10:00:00Z")}
    assert measure_words().row(plan) == "costliest of 6 conversations, on 2026-12-08; prices of 2026-10-01"


def test_a_plan_of_two_sides_takes_the_models_of_the_costlier_side() -> None:
    """The old side's costliest conversation cost more and was judged by a model priced later;
    the row is that side's, with that side's price date."""
    plan = {"calls": {"client": "openai", "model": "agent-model"},
            "measure": {"old": block("0.90", "2026-12-07T09:00:00Z", judge_model="judge-model"),
                        "new": block("0.40", "2026-12-08T10:00:00Z", user_model="customer-model")}}
    assert measure_words().row(plan) == "costliest of 6 conversations, on 2026-12-07; prices of 2026-11-01"


def test_a_model_with_no_row_does_not_move_the_date() -> None:
    plan = {"calls": {"client": "openai", "model": "agent-model"},
            "measure": block("0.40", "2026-12-08T10:00:00Z", user_model="a-model-with-no-row", judge_model=None)}
    assert measure_words().row(plan) == "costliest of 6 conversations, on 2026-12-08; prices of 2026-10-01"
