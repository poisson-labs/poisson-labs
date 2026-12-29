"""The first baseline: `poisson init` writes `[sweep] replicates = 1`, a place for the number and no
size anybody chose. The plan is then made at the size Prove asks for, and says so. A size a person
wrote is theirs: too small for Prove, it is refused as it was, with the command that would do."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

import pytest

from f16_support import NEEDED, ExLab, shared_support, wait
from test_f16_baseline_size import planned, refused

SIZE_LINE = re.compile(rf"^{NEEDED:,} conversations for each scenario, the number Prove asks for to see a change of [\d.]+ points$")


def test_the_change_it_names_is_the_one_proves_own_document_says_it_can_see() -> None:
    """The record as Prove 0.7.5 printed it for four scenarios and three outcomes."""
    from poisson_labs.server import _runs as runs

    design = {"mde": 0.1998, "base_rate": 0.39, "direction": "rise", "test": "paired", "level": 0.004166666666666667, "family": 12,
              "conditions": 4, "events": 3, "q": 0.05, "power": 0.8, "flaggable": True}
    assert runs.sized_line(182, {"design_mde": design}) == "182 conversations for each scenario, the number Prove asks for to see a change of 20 points"
    assert runs.sized_line(182, {"design_mde": None}) is None


def said_of_the_size(plan: dict[str, Any]) -> list[str]:
    return [line for line in plan["says"] if "the number Prove asks for" in line]


def sized(lab: ExLab, replicates: int) -> None:
    """The setup file's own size, which the stand-in Prove then reads from the sweep file it is given."""
    lab.replicates(replicates)
    del lab.config["replicates"]
    lab.prove()


@pytest.fixture
def first(lab: ExLab) -> ExLab:
    """A system whose setup file holds what `poisson init` wrote, on a Prove that needs more."""
    sized(lab, 1)
    lab.prove(gate={"needs": NEEDED, "refusal": "released"})
    return lab


def test_the_first_baseline_is_planned_at_the_size_prove_asks_for(first: ExLab) -> None:
    plan = planned(first, kind="baseline", cap_usd="5000.00")
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["sweep"]["plan"]["replicates"] == NEEDED
    said = said_of_the_size(plan)
    assert len(said) == 1 and SIZE_LINE.fullmatch(said[0]), plan["says"]


def test_the_terminal_shows_the_size_and_that_prove_asked_for_it(first: ExLab) -> None:
    from poisson_labs import setup_cli

    lines = setup_cli.plan_lines(planned(first, kind="baseline", cap_usd="5000.00"))
    assert [line for line in lines if line.startswith("           size      ") and SIZE_LINE.fullmatch(line.split("size", 1)[1].strip())], lines


def test_a_size_a_person_wrote_is_kept_and_refused_with_the_command_that_would_do(lab: ExLab) -> None:
    sized(lab, 2)
    lab.prove(gate={"needs": NEEDED, "refusal": "released"})
    plan = planned(lab, kind="baseline", cap_usd="5000.00")
    assert refused(plan)["next"] == f"/plan baseline --replicates {NEEDED}"
    assert said_of_the_size(plan) == []


def test_a_size_asked_for_is_the_one_asked_for(first: ExLab) -> None:
    plan = planned(first, kind="baseline", replicates=NEEDED + 7, cap_usd="5000.00")
    assert plan["sweep"]["plan"]["replicates"] == NEEDED + 7 and said_of_the_size(plan) == []
    assert refused(planned(first, kind="baseline", replicates=1))["next"] == f"/plan baseline --replicates {NEEDED}"


def test_revised_it_is_sized_again_by_the_file_as_it_stands(first: ExLab) -> None:
    plan = planned(first, kind="baseline", cap_usd="5000.00")
    first.prove(gate={"needs": NEEDED + 9, "refusal": "released"})
    again = first.api.post(f"/plans/{plan['name']}/revise", {"cap_usd": "5000.00"}).must_be(201).json
    assert again["sweep"]["plan"]["replicates"] == NEEDED + 9 and len(said_of_the_size(again)) == 1, again["says"]


def test_one_that_prove_lets_through_as_it_is_says_nothing_of_a_size(lab: ExLab) -> None:
    sized(lab, 1)
    plan = planned(lab, kind="baseline", cap_usd="5000.00")
    assert plan["ready"] is True and plan["sweep"]["plan"]["replicates"] == 1 and said_of_the_size(plan) == []


@pytest.mark.parametrize("restarted", [False, True], ids=["as it was planned", "after the server was started again"])
def test_its_job_runs_the_size_that_was_planned(first: ExLab, restarted: bool) -> None:
    """What the plan says and what its job gives Prove are one size, to the last conversation."""
    first.prove(gate={"needs": 5, "refusal": "released"})
    plan = planned(first, kind="baseline", cap_usd="5000.00")
    assert plan["ready"] is True and plan["sweep"]["plan"]["replicates"] == 5, plan["not_ready"]
    if restarted:
        first.backend.restart()
    shared_support.start(first.api, plan["name"]).must_be(202)
    job = wait(first.api, plan["name"])
    assert job["status"] == "done", job
    ran = first.api.items(f"/runs/{job['result']['name']}/rows")
    each = Counter(row["scenario"] for row in ran)
    assert set(each.values()) == {5} and sum(each.values()) == plan["episodes"], each


def test_revised_after_the_server_was_started_again_it_is_sized_again(first: ExLab) -> None:
    plan = planned(first, kind="baseline", cap_usd="5000.00")
    first.prove(gate={"needs": NEEDED + 9, "refusal": "released"})
    first.backend.restart()
    again = first.api.post(f"/plans/{plan['name']}/revise", {"cap_usd": "5000.00"}).must_be(201).json
    assert again["sweep"]["plan"]["replicates"] == NEEDED + 9 and len(said_of_the_size(again)) == 1, again["says"]
