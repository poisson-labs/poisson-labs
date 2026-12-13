"""A baseline planned at a size: O20 `{"kind": "baseline", "replicates": N}` plans and runs the
baseline at N replicates a scenario instead of the setup's `[sweep] replicates`. It is the step a
fix plan names when its baseline is too short to pair with. Only a baseline takes it; N is a whole
number of at least 1."""

from __future__ import annotations

from typing import Any

import pytest

import pp_support as pp


def test_a_baseline_is_planned_and_run_at_the_size_asked(pair: Any) -> None:
    pp.smoke(pair, pp.A, pp.B)
    plan = pair.planned(kind="baseline", replicates=3)
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["sweep"]["plan"]["replicates"] == 3 and plan["episodes"] == 3 * 2, plan["sweep"]["plan"]
    job = pp.ended(pair, plan)
    assert job["status"] == "done", pair.log(job["name"])
    assert job["progress"]["episodes_total"] == 6 and job["progress"]["episodes_done"] == 6, job["progress"]


def test_without_it_the_setups_size_stands(pair: Any) -> None:
    pp.smoke(pair, pp.A, pp.B)
    plan = pair.planned(kind="baseline")
    assert plan["sweep"]["plan"]["replicates"] == 2 and plan["episodes"] == 2 * 2, plan["sweep"]["plan"]


def test_a_revised_plan_keeps_the_size(pair: Any) -> None:
    pp.smoke(pair, pp.A, pp.B)
    plan = pair.planned(kind="baseline", replicates=3)
    again = pair.api.post(f"/plans/{plan['name']}/revise", {}).must_be(201).json
    assert again["sweep"]["plan"]["replicates"] == 3, again["sweep"]["plan"]


@pytest.mark.parametrize("kind", ["smoke", "compare"])
def test_another_kind_is_refused_it(pair: Any, kind: str) -> None:
    pp.smoke(pair, pp.A, pp.B)
    pair.baseline()
    pair.plan(kind=kind, replicates=3).must_be_error(400, "bad_request", "wrong_field")


@pytest.mark.parametrize("value", [0, -1, "3", 2.5, True])
def test_a_size_that_is_no_whole_number_from_1_is_refused(pair: Any, value: Any) -> None:
    pp.smoke(pair, pp.A, pp.B)
    pair.plan(kind="baseline", replicates=value).must_be_error(400, "bad_request", "bad_value")
