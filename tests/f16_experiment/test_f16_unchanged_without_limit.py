"""An experiment's limit when an unchanged scenario has no detection limit.

From poisson-prove 0.7.2 a `diff/1` panel's `max_mde_unchanged` is also null when a scenario that
showed no significant change has no detection limit in either direction; `n_unchanged_without_limit`
counts them and `max_mde_unchanged_cell` names the first. The experiment's answer says so, never
that every scenario moved. A count of 0, or no count (0.7.1 and older), keeps today's line.
"""

from __future__ import annotations

import importlib
from typing import Any

import pytest

import f16_documents as documents
import f16_text as text

NO_LIMIT = "Every scenario moved significantly, so there is no scenario left to state a limit from."


def words() -> Any:
    return importlib.import_module(text.WORDS_MODULE)


def record(k: Any, *, first: int = 2, verdict: str = "worse") -> dict[str, Any]:
    prove = documents.diff(verdict)
    panel = prove["by_event"]["resolved"]
    panel["max_mde_unchanged"] = None
    panel["max_mde_unchanged_cell"] = panel["cells"][first]["config_hash"]
    if k != "absent":
        panel["n_unchanged_without_limit"] = k
    return documents.plain(documents.record(verdict, prove=prove))


def lines_of(made: Any) -> list[str]:
    return [line.text for line in made.lines]


def test_the_experiment_says_an_unchanged_scenario_has_no_limit() -> None:
    lines = lines_of(words().experiment(record(1)))
    name = documents.SCENARIOS[2]
    assert f"{name} showed no significant change but has no detection limit, so there is no limit to state for this experiment." in lines
    assert NO_LIMIT not in lines


def test_the_experiment_names_the_first_and_counts_the_rest() -> None:
    lines = lines_of(words().experiment(record(2, first=3)))
    name = documents.SCENARIOS[3]
    assert (f"2 scenarios showed no significant change but have no detection limit (the first is {name}), "
            "so there is no limit to state for this experiment.") in lines


def test_too_small_to_tell_leads_with_it() -> None:
    lines = lines_of(words().experiment(record(1, verdict="too small to tell")))
    assert "no detection limit" in lines[0], lines


@pytest.mark.parametrize("k", (0, None, "absent"))
def test_the_experiment_keeps_every_scenario_moved_with_a_count_of_0_or_no_count(k: Any) -> None:
    """There is then no scenario left to state a limit from, and no line about one."""
    lines = lines_of(words().experiment(record(k)))
    assert not any("moved significantly" in line or "catches a change of" in line for line in lines), lines
    assert not any("no detection limit" in line for line in lines)
