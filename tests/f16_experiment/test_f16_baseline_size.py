"""A baseline too small for Prove's power gate says the size that would do: Prove's refusal holds the
number (`replicates_needed`), and the plan's next step is the command with it. It is here for the
stand-in Prove, which refuses as Prove prints it (`gate` in `f16_prove.py`)."""

from __future__ import annotations

from typing import Any

import pytest

from f16_support import NEEDED, ExLab

NEXT = f"/plan baseline --replicates {NEEDED}"


def planned(lab: ExLab, **body: Any) -> dict[str, Any]:
    return lab.api.post(f"/systems/{lab.fx.system}/plans", body).must_be(201).json


def refused(plan: dict[str, Any]) -> dict[str, Any]:
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "prove_refused", plan["not_ready"]
    return plan["not_ready"]


def test_the_next_step_is_the_command_with_proves_number(lab: ExLab) -> None:
    lab.prove(gate={"needs": NEEDED, "refusal": "released"})
    held = refused(planned(lab, kind="baseline"))
    assert held["next"] == NEXT
    assert "no single condition of this design can be flagged" in held["sentence"], "Prove's own line is said as before"


def test_the_command_as_printed_plans_a_baseline_the_gate_passes(lab: ExLab) -> None:
    from poisson_labs.chat._results import parse_plan

    lab.prove(gate={"needs": NEEDED, "refusal": "released"})
    typed = refused(planned(lab, kind="baseline"))["next"].split()
    plan = planned(lab, **parse_plan(typed[1:]), cap_usd="5000.00")
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["sweep"]["plan"]["replicates"] == NEEDED


def test_a_number_only_in_a_commands_text_is_not_read(lab: ExLab) -> None:
    lab.prove(gate={"needs": NEEDED, "refusal": "text_only"})
    reply = lab.api.post(f"/systems/{lab.fx.system}/plans", {"kind": "baseline"}).must_be(201)
    assert refused(reply.json)["next"] is None
    assert str(NEEDED) not in reply.text


@pytest.mark.parametrize("value", [None, 0, -3, True, "214", 2.5])
def test_only_a_whole_number_of_replicates_is_a_size(value: Any) -> None:
    import json

    from poisson_labs.server import _runs as runs

    said = json.dumps({"schema": runs.SWEEP_SCHEMA, "verdict": "refused", "replicates_needed": value})
    assert runs.size_needed(said) is None
    assert runs.size_needed(said.replace(runs.SWEEP_SCHEMA, "another/9")) is None


def test_the_command_that_starts_a_plan_prints_it(lab: ExLab, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from poisson_labs import setup_cli
    from poisson_labs.server import client

    lab.prove(gate={"needs": NEEDED, "refusal": "released"})
    plan = planned(lab, kind="baseline")
    monkeypatch.setattr(client, "started", lambda *_, **__: client.Lab(int(lab.backend.address.split(":")[2].split("/")[0]), lab.backend.token,
                                                                        "install", "cli", lab.home))
    assert setup_cli.approve(plan["name"]) == 1
    # At the terminal a step of the chat's is typed in the chat: `poisson` opens it first.
    assert f"next       poisson, then {NEXT}" in capsys.readouterr().out.splitlines()
