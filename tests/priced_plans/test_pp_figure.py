"""PP.15 to PP.19: the figure a measured side declares, and its basis.

The figure is the cost of the costliest line that measures any of the side's scenarios, each
line priced at the price table as it is when the plan is made. The expected amounts are worked
out here from token counts and the table's rows, apart from the lab's own arithmetic.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import f11_support as s
import f11_system as system
import pp_support as pp
from f11_hosts import LocalServer

BLOCK_KEYS = {"usd_per_rollout", "conversations", "scenarios", "costliest", "oldest_at", "prices_version", "unmeasured"}
COSTLIEST_KEYS = {"job", "side", "scenario", "seed", "at", "commit", "cost_usd"}
USAGES = {pp.A: [pp.usage(123457, 891)], pp.B: [pp.usage(1001, 7), pp.usage(40321, 1999), pp.usage(3, 1)]}


def with_usages(world: Any, job: str, usages: dict[str, list[dict]] = USAGES) -> dict[str, dict]:
    def change(line: dict) -> None:
        given = usages[line["scenario"]]
        line["calls"] = [{**line["calls"][0], "usage": usage} for usage in given]

    return {line["scenario"]: line for line in pp.edit(world, job, change)}


def test_pp_15_the_figure_is_the_costliest_measuring_line_to_the_decimal(pair: Any) -> None:
    """PP.15: with every scenario measured, the plan's figure for one conversation is the
    costliest measuring line's cost, each call rounded up to six places and summed: not the
    mean, and not the sum. The measure block counts the lines and names the costliest."""
    job = pp.smoke(pair, pp.A, pp.B)
    held = with_usages(pair, job["name"])
    costs = {scenario: pp.line_usd(line) for scenario, line in held.items()}
    assert costs[pp.A] > costs[pp.B] > 0 and costs[pp.A] != sum(costs.values()) / 2
    plan = pair.planned(kind="baseline")
    pp.is_priced(plan, costs[pp.A], 4)
    block = plan["measure"]
    assert set(block) == BLOCK_KEYS and set(block["costliest"]) == COSTLIEST_KEYS, block
    assert block["conversations"] == 2 and block["unmeasured"] == []
    assert block["scenarios"] == [{"scenario": pp.A, "conversations": 1, "costliest_usd": block["scenarios"][0]["costliest_usd"]},
                                  {"scenario": pp.B, "conversations": 1, "costliest_usd": block["scenarios"][1]["costliest_usd"]}]
    assert [Decimal(one["costliest_usd"]) for one in block["scenarios"]] == [costs[pp.A], costs[pp.B]]
    line = held[pp.A]
    assert block["costliest"] == {"job": job["name"], "side": line["side"], "scenario": pp.A, "seed": line["seed"], "at": line["at"],
                                  "commit": line["commit"], "cost_usd": block["costliest"]["cost_usd"]}
    assert Decimal(block["costliest"]["cost_usd"]) == costs[pp.A]
    assert block["oldest_at"] == min(one["at"] for one in held.values()) and block["prices_version"] == s.lab_version()
    ended = pp.ended(pair, plan)
    assert ended["status"] == "done", pair.log(ended["name"])
    assert Decimal(str(pp.cost_table(pair, ended["name"])["usd_per_rollout"])) == costs[pp.A]


def test_pp_15_only_the_plans_own_scenarios_are_counted(pair: Any) -> None:
    """PP.15: the costliest line is the costliest among the side's scenarios. A costlier line
    of a scenario the plan does not run is not its figure."""
    job = pp.smoke(pair, pp.A, pp.B)
    costs = {scenario: pp.line_usd(line) for scenario, line in with_usages(pair, job["name"]).items()}
    plan = pair.planned(kind="baseline", scenarios=[pp.B])
    pp.is_priced(plan, costs[pp.B], 2)
    assert plan["measure"]["conversations"] == 1 and [one["scenario"] for one in plan["measure"]["scenarios"]] == [pp.B]


def test_pp_15_a_line_is_priced_at_the_table_as_it_is_at_the_plan(pair: Any, monkeypatch: Any) -> None:
    """PP.15: a line is priced at the price table as it stands when the plan is made, not at
    the table it was spent under. With the model's row changed after the conversations ran, the
    figure is the lines' tokens at the new row."""
    job = pp.smoke(pair, pp.A, pp.B)
    held = with_usages(pair, job["name"])
    before = pp.per_rollout(pair.planned(kind="baseline"))
    model = s.lab("poisson_labs.model")
    rows = [dict(row) for row in model.prices()]
    for row in rows:
        if row["model"] == system.MODEL:
            row["input_usd_per_mtok"], row["output_usd_per_mtok"] = Decimal("0.07"), Decimal("123.45")
    monkeypatch.setattr(model, "prices", lambda: [dict(row) for row in rows])
    costs = {scenario: pp.line_usd(line, rows) for scenario, line in held.items()}
    assert costs[pp.B] > costs[pp.A], "the new row does not change which line is the costliest"
    plan = pair.planned(kind="baseline")
    pp.is_priced(plan, costs[pp.B], 4)
    assert pp.per_rollout(plan) != before and plan["measure"]["costliest"]["scenario"] == pp.B


def test_pp_16_one_measured_scenario_never_prices_another(pair: Any) -> None:
    """PP.16: with one of two scenarios measured the plan is not ready, `not_measured`, naming
    the other. It has no figure: not the measured scenario's, and not $0. Prove was asked for a
    plan with no price, and no job starts on it."""
    pp.smoke(pair, pp.A)
    jobs = pp.started_jobs(pair)
    plan = pair.planned(kind="baseline")
    pp.is_not_measured(plan, [pp.B])
    block = plan["measure"]
    assert block["usd_per_rollout"] is None and block["costliest"] is None and block["unmeasured"] == [pp.B]
    assert [(one["scenario"], one["conversations"]) for one in block["scenarios"]] == [(pp.A, 1), (pp.B, 0)]
    assert block["scenarios"][1]["costliest_usd"] is None
    cost = plan["sweep"]["cost"]
    assert cost["total_usd"] is None and cost["agent_usd_per_rollout"] is None and cost["agent_basis"] is None, cost
    pair.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert not pair.sweeps(dry=False)[1:] and [j for j in pp.started_jobs(pair) if (pair.job_folder(j) / "job.json").is_file()] == \
        [j for j in jobs if (pair.job_folder(j) / "job.json").is_file()]


def test_pp_17_a_measured_zero_is_a_figure(pair: Any) -> None:
    """PP.17: lines whose every call reports no tokens measure at $0. The plan is ready, its
    estimate is `"0"` with the basis, and the job's spec declares `usd_per_rollout = 0`: a
    measured nothing is not "no measure"."""
    job = pp.smoke(pair, pp.A, pp.B)
    with_usages(pair, job["name"], {pp.A: [pp.usage(0, 0)], pp.B: [pp.usage(0, 0)] * 3})
    plan = pair.planned(kind="baseline")
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["estimate_usd"] is not None and Decimal(plan["estimate_usd"]) == 0
    assert plan["measure"]["usd_per_rollout"] == "0" and plan["measure"]["unmeasured"] == []
    assert pp.BASIS.match(plan["estimate_source"]), plan["estimate_source"]
    ended = pp.ended(pair, plan)
    cost = pp.cost_table(pair, ended["name"])
    assert cost is not None and cost["usd_per_rollout"] == 0 and cost["basis"] == plan["estimate_source"]


def test_pp_17_a_local_arms_agent_calls_cost_nothing(worlds: Any) -> None:
    """PP.17, PP.3: a `local` arm's agent calls are priced at 0 with no row in the table. A
    call-shaped system on a local model measures at $0 and its plan is ready."""
    local = LocalServer("llama3.2:latest")
    try:
        world = worlds(environ={"OLLAMA_HOST": f"127.0.0.1:{local.port}"}, system_options={"scenarios": pp.scenarios(pp.A, pp.B)})
        arm = {"kind": "local", "model": "llama3.2:latest"}
        pp.smoke(world, pp.A, pp.B)
        world.baseline()
        pp.is_not_measured(world.planned(kind="compare", arm=arm), [pp.A, pp.B])
        pp.smoke(world, pp.A, pp.B, arm=arm)
        plan = world.planned(kind="compare", arm=arm)
        assert plan["ready"] is True, plan["not_ready"]
        assert plan["measure"]["usd_per_rollout"] == "0" and Decimal(plan["estimate_usd"]) == 0
    finally:
        local.close()


def tie(world: Any) -> tuple[dict, dict]:
    """Two smokes of one scenario, their lines costing the same."""
    first, second = pp.smoke(world, pp.A), pp.smoke(world, pp.A)
    assert pp.parse(first["created_at"]) <= pp.parse(second["created_at"])
    return first, second


def test_pp_18_of_two_lines_costing_the_same_the_earlier_at_stands(pair: Any) -> None:
    """PP.18: where two lines cost the same, the one that closed earlier is the costliest
    named, though a later job wrote it."""
    first, second = tie(pair)
    pp.edit(pair, first["name"], lambda line: line.update(at="2026-11-20T10:00:05Z"))
    pp.edit(pair, second["name"], lambda line: line.update(at="2026-11-20T10:00:04Z"))
    costliest = pair.planned(kind="baseline", scenarios=[pp.A])["measure"]["costliest"]
    assert (costliest["job"], costliest["at"]) == (second["name"], "2026-11-20T10:00:04Z")


def test_pp_18_then_the_earlier_job_and_then_the_earlier_line(pair: Any) -> None:
    """PP.18: with the same cost and the same `at`, the earlier job's line stands; within one
    job's file, the earlier line."""
    first, second = tie(pair)
    for job, commits in ((first, ("a" * 40, "b" * 40)), (second, ("c" * 40, "d" * 40))):
        pp.edit(pair, job["name"], lambda line: [{**line, "at": "2026-11-20T10:00:00Z", "commit": commit} for commit in commits])
    block = pair.planned(kind="baseline", scenarios=[pp.A])["measure"]
    assert block["conversations"] == 4
    assert (block["costliest"]["job"], block["costliest"]["commit"]) == (first["name"], "a" * 40)
    pp.edit(pair, first["name"], lambda line: False if line["commit"] == "a" * 40 else None)
    assert pair.planned(kind="baseline", scenarios=[pp.A])["measure"]["costliest"]["commit"] == "b" * 40
    pp.lines_file(pair, first["name"]).unlink()
    costliest = pair.planned(kind="baseline", scenarios=[pp.A])["measure"]["costliest"]
    assert (costliest["job"], costliest["commit"]) == (second["name"], "c" * 40)


def test_pp_19_the_basis_is_one_line_in_its_form_and_is_the_plans_source(pair: Any) -> None:
    """PP.19: the basis reads `measured: costliest of {n} conversations, {date}, commit {7 hex},
    job {job}; prices of table {version}`, within 200 characters. Prove prints it back, and it is
    the plan's `estimate_source` and the job's spec's `basis`."""
    job = pp.smoke(pair, pp.A, pp.B)
    pair.baseline()
    plan = pair.planned(kind="compare")
    assert plan["ready"] is True, plan["not_ready"]
    basis, block = plan["estimate_source"], plan["measure"]
    found = pp.BASIS.match(basis)
    assert found and len(basis) <= 200 and "\n" not in basis, basis
    assert int(found.group(1)) == block["conversations"] == 6
    assert found.group(2) == block["costliest"]["at"][:10]
    assert found.group(3) == block["costliest"]["commit"][:7]
    assert found.group(4) == block["costliest"]["job"] and found.group(4) in (job["name"], *pp.started_jobs(pair))
    assert found.group(5) == block["prices_version"] == s.lab_version()
    assert plan["sweep"]["cost"]["agent_basis"] == basis
    ended = pp.ended(pair, plan)
    assert pp.cost_table(pair, ended["name"])["basis"] == basis
