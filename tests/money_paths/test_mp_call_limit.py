"""The limit on an agent's model calls in one conversation: `horizon` under `[sweep]`.

A conversation stopped by it did not fail for a reason of the agent's own code, so whoever reads
the run is told the limit and the line that sets it, wherever the run is shown. The limit is no
part of a price: neither a plan's estimate nor what is held for a call against the cap reads it.

Through the local server on F11's fixture system, against F11's stand-in provider and stand-in
Prove. Nothing here calls a model or spends.
"""

from __future__ import annotations

import importlib
import json
from collections.abc import Mapping
from typing import Any

import lab_hosts
import pytest

SENTENCE = ("Your agent made more than {calls} in one conversation. That is the limit set by horizon under [sweep] in poisson.toml. "
            "Raise it there and run this again.")
TWO = SENTENCE.format(calls="2 model calls")
LONG = {"id": "order-status", "input": "ask one; ask two; ask three; ask four"}
SHORT = {"id": "refund-simple", "input": "ask one"}


def limited(worlds: Any, *scenarios: Mapping[str, str], horizon: int = 2) -> Any:
    return worlds(system_options={"instrument": (), "horizon": horizon, "scenarios": [dict(one) for one in scenarios]})


def told(world: Any, job: Mapping[str, Any]) -> str:
    """Everything the lab says of a job: its record, its log and its run's conversations."""
    rows = [world.api.items(f"/runs/{run['name']}/rows") for run in world.job_file(job["name"]).get("runs") or []]
    return json.dumps([world.job(job["name"]), world.log(job["name"]), rows])


@pytest.mark.parametrize(("horizon", "calls"), [(1, "1 model call"), (2, "2 model calls")])
def test_a_first_run_stopped_by_the_limit_says_so_and_names_the_line(worlds: Any, horizon: int, calls: str) -> None:
    world = limited(worlds, LONG, horizon=horizon)
    _, job = world.run(kind="smoke")
    assert job["status"] == "failed", (job, world.log(job["name"]))
    assert world.log(job["name"])[-1] == SENTENCE.format(calls=calls)
    assert "CallCap" not in told(world, job)


def test_a_full_run_with_some_conversations_stopped_says_so(worlds: Any) -> None:
    """Prove's figures count the stopped conversations as failures. Why they failed is told as
    the run ends, by its job and by each of them; the others say nothing of a limit."""
    world = limited(worlds, LONG, SHORT)
    job = world.baseline()
    assert job["result"]["call_limit"] == TWO
    assert world.log(job["name"])[-1] == f"Prove's sweep finished. {TWO}"
    rows = world.api.items(f"/runs/{job['result']['name']}/rows")
    assert {row["scenario"]: row.get("call_limit") for row in rows} == {"order-status": 2, "refund-simple": None}
    stopped = next(row for row in rows if row["scenario"] == "order-status")
    assert world.api.get(f"/runs/{job['result']['name']}/rows/{stopped['id']}").must_be(200).json["call_limit"] == 2
    assert all("call_limit" not in row for row in rows if row["scenario"] == "refund-simple")
    assert "CallCap" not in told(world, job)
    chat = importlib.import_module("poisson_labs.chat._run")
    assert chat.call_limit(job) == TWO


def test_a_full_run_with_every_conversation_stopped_says_it_once(worlds: Any) -> None:
    world = limited(worlds, LONG)
    job = world.baseline()
    assert world.log(job["name"])[-1] == f"Prove's sweep finished. {TWO}"
    assert job["result"]["call_limit"] == TWO


def test_a_run_within_the_limit_says_nothing_of_it(worlds: Any) -> None:
    world = limited(worlds, LONG, SHORT, horizon=4)
    job = world.baseline()
    assert "call_limit" not in job["result"] and "horizon" not in " ".join(world.log(job["name"]))
    assert importlib.import_module("poisson_labs.chat._run").call_limit(job) is None


def test_a_comparison_whose_change_goes_round_and_round_says_so(worlds: Any) -> None:
    """The change makes the agent ask four times where it asked once."""
    world = limited(worlds, SHORT)
    world.baseline()
    agent = world.folder / "agent" / "app.py"
    text = agent.read_text(encoding="utf-8")
    assert text.count("    out = act(message)\n") == 1
    agent.write_text(text.replace("    out = act(message)\n", '    out = act("; ".join([message] * 4))\n'), encoding="utf-8")
    _, job = world.compare()
    assert job["status"] == "done", (job, world.log(job["name"]))
    assert job["result"]["kind"] == "comparison" and job["result"]["call_limit"] == TWO
    assert world.log(job["name"])[-1].endswith(TWO)


def test_neither_a_plans_price_nor_its_room_under_the_cap_reads_the_limit(worlds: Any) -> None:
    """The same finished conversation prices a plan the same under a limit of 1 and of 20, and a
    cap that has room for one call has it under both."""
    said = []
    for horizon in (1, 20):
        world = worlds(measured=False, system_options={"instrument": (), "horizon": horizon, "scenarios": [SHORT]})
        world.run(kind="smoke")
        plans = [world.planned(kind="baseline", replicates=30, cap_usd=cap) for cap in ("5.00", "0.000001")]
        said.append([[plan[key] for key in ("estimate_usd", "cap_usd", "ready")] + [(plan["not_ready"] or {}).get("reason")] for plan in plans])
    assert said[0] == said[1] and said[0][0][2] is True and said[0][1][2] is False, said


# ------------------------------------------------------------------ however it is written, and whichever conversation

def declares(world: Any) -> None:
    """The setup file with the outcome a conversation stopped at the limit ends in declared."""
    file = world.folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    line = next(one for one in text.splitlines() if one.startswith("failure = ["))
    file.write_text(text.replace(line, line.replace("[", '["call_cap", ', 1)), encoding="utf-8")
    world._accept(world.folder.parent, file)
    lab_hosts.accept(world.home, world.folder)


def test_a_run_whose_setup_file_declares_the_outcome_says_so_too(worlds: Any) -> None:
    world = limited(worlds, LONG, SHORT)
    declares(world)
    job = world.baseline()
    assert job["status"] == "done" and job["result"]["call_limit"] == TWO, (job, world.log(job["name"]))
    rows = world.api.items(f"/runs/{job['result']['name']}/rows")
    assert {row["scenario"]: (row["outcome"], row.get("call_limit")) for row in rows}["order-status"] == ("call_cap", 2)
    assert all("call_limit" not in row for row in rows if row["scenario"] == "refund-simple")
    _, first = world.run(kind="smoke")
    assert first["status"] == "done" and first["result"]["call_limit"] == TWO and world.log(first["name"])[-1].endswith(TWO)


def errored(kind: str) -> dict[str, Any]:
    return {"outcome": "app_error", "horizon": 2.0, "meta": {"lab": {"rule": None, "error": {"type": kind, "message": "m"}}}}


@pytest.mark.parametrize(("row", "limit"), [
    (errored("CallCap"), 2),
    ({"outcome": "call_cap", "horizon": 2.0, "meta": {"lab": {"rule": None}}}, 2),
    ({"outcome": "call_cap", "horizon": 2.0, "meta": {"lab": {"rule": 1}}}, None),
    ({"outcome": "resolved", "horizon": 2.0, "meta": {"lab": {"rule": None}}}, None),
    (errored("KeyError"), None),
])
def test_a_conversation_was_stopped_by_the_limit_and_not_by_a_rule_of_the_file(row: dict[str, Any], limit: int | None) -> None:
    assert importlib.import_module("poisson_labs.runs._store").call_limit(row) == limit


@pytest.mark.parametrize("kind", ["smoke", "baseline"])
def test_a_run_of_errors_whose_first_was_another_says_both(worlds: Any, monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    """The first conversation ended in the agent's own error, and a later one at the limit."""
    world = limited(worlds, LONG, SHORT)
    stores = importlib.import_module("poisson_labs.runs._store")
    real = stores.rows

    def rows(store: Any, run: Any, *more: Any, **named: Any) -> Any:
        held = [dict(row) for row in real(store, run, *more, **named)]
        held += [dict(row) for row in held if len(held) == 1]       # a smoke run is one conversation
        return [{**row, **errored("CallCap" if at else "KeyError")} for at, row in enumerate(held)]

    monkeypatch.setattr(stores, "rows", rows)
    _, job = world.run(kind=kind)
    said = world.log(job["name"])[-1]
    assert job["status"] == ("failed" if kind == "smoke" else "done"), (job, said)
    assert said.count(TWO) == 1 and said.endswith(TWO) and "KeyError" in said, said
