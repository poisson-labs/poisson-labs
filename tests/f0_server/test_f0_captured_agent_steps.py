"""A run captured steps when a conversation of it holds a step of the agent's.

With `[capture] instrument = []` nothing instruments the agent, but the harness still records
the simulated customer's turns. A run recorded that way holds spans and no step: the server said
it had captured steps, so the pages drew a path for it and the where call asked Trace about a
run with nothing to place. A simulated customer's spans are not steps anywhere else the server
counts them; they are not what a run captured either.

In process, on the server's own reader.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from test_f0_agent_steps import TURN, conversation, row, span


def read(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    from poisson_labs.server import _lab as labs
    from poisson_labs.server import _tools as tools

    class Kept:
        _captured: dict[Any, Any] = {}

    monkeypatch.setattr(tools, "rows", lambda folder, run_id: rows)
    return labs.Lab.rows_read(Kept(), tmp_path, {"run_id": "run-1", "status": "running"})  # type: ignore[arg-type]


def customers_only() -> list[dict[str, Any]]:
    return [span("u1", None, "other", TURN, 1, {"poisson.simulated_user": True}), span("u1-llm", "u1", "llm", "customer_reply", 2),
            span("u2", None, "other", TURN, 3, {"demo.simulated_user": True}), span("u2-llm", "u2", "llm", "customer_reply", 4)]


def test_a_run_holding_only_the_customers_turns_captured_no_steps(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert read(monkeypatch, tmp_path, [row(customers_only())])["steps"] is False


def test_a_run_with_one_conversation_of_the_agents_steps_captured_steps(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert read(monkeypatch, tmp_path, [row(customers_only()), row(conversation(), 1)])["steps"] is True
    assert read(monkeypatch, tmp_path, [row(conversation())])["steps"] is True


def test_a_run_with_no_spans_captured_no_steps(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    bare = {**row([]), "meta": {}}
    assert read(monkeypatch, tmp_path, [bare]) == {"steps": False, "text": False, "rows": 1}
