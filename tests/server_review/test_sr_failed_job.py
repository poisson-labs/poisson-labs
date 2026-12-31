"""A job that has failed sends nothing more, and keeps what was finished.

A job fails while its Prove still runs in two ways: a call for a model the price table has no
row for, and a first conversation in which no step of the agent was captured. From that moment
the job's gateway answers no further call, as at a person's stop: a conversation in flight is
cut, and a conversation that was finished keeps its line. The Prove of these tests takes no
interrupt, so what is seen is the gateway's own doing and not Prove winding down.
"""

from __future__ import annotations

import json
import time
from decimal import Decimal
from typing import Any

import pytest

import f11_support as s
import f11_system as system

FIRST, UNPRICED, AFTER = "order-status", "sc-flaky", "address-change"
SCENARIOS = [{"id": FIRST, "input": "ask Where is order 7?"}, {"id": UNPRICED, "input": "ask elsewhere please"},
             {"id": AFTER, "input": "ask Please change my address; ask And my name"}]


def worker_of(world: Any) -> Any:
    return world.backend._running.lab.worker


def takes_no_interrupt(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker_of(world), "_interrupt", lambda child: None)


def asks_elsewhere(world: Any) -> None:
    """The agent asks a model of its own choosing, one with no price, when it is told to."""
    app = world.folder / "agent" / "app.py"
    text = app.read_text(encoding="utf-8")
    assert text.count("model=model(), messages=[{") == 1
    app.write_text(text.replace("model=model(), messages=[{", f"model=({system.UNPRICED_MODEL!r} if 'elsewhere' in text else model()), messages=[{{"),
                   encoding="utf-8")


def test_a_job_failed_for_a_call_with_no_price_sends_nothing_more(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The second of three conversations calls a model with no price: the job fails, the third
    conversation's calls are never sent, and the first, which was finished, keeps its line, its
    row and its cost."""
    world = worlds(system_options={"scenarios": SCENARIOS})
    asks_elsewhere(world)
    plan = world.planned(kind="smoke", scenarios=[FIRST, UNPRICED, AFTER])
    assert plan["ready"] is True, plan["not_ready"]
    takes_no_interrupt(world, monkeypatch)
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    name = job["name"]
    assert job["status"] == "failed" and world.job_file(name)["failed"]["reason"] == "cannot_price", (job, world.log(name))
    asked = [got.json["messages"][-1]["content"] for got in world.provider.got]
    assert asked == ["Where is order 7?"], f"{len(asked) - 1} call(s) were sent after the job had failed: {asked[1:]}"
    [paid] = world.ledger(name)
    assert Decimal(job["progress"]["spent_usd"]) == Decimal(paid["cost_usd"]) > 0
    lines = [json.loads(line) for line in (world.job_folder(name) / "conversations.jsonl").read_text(encoding="utf-8").splitlines()]
    [first] = [line for line in lines if line["scenario"] == FIRST]
    assert len(first["calls"]) == 1 and not [line for line in lines if line["scenario"] == AFTER and line["calls"]]


@pytest.mark.parametrize(("reason", "model"), [("cannot_price", system.UNPRICED_MODEL), ("no_agent_step", None)])
def test_a_conversation_in_flight_is_cut_when_its_job_fails(world: Any, monkeypatch: pytest.MonkeyPatch, reason: str, model: Any) -> None:
    """A conversation is open, with one call answered, when the job fails: its next call is
    refused as after a person's stop, no other conversation opens, nothing more is sent, and it
    can still be closed, so what it spent is kept."""
    world.how(delay_ms=5000)
    takes_no_interrupt(world, monkeypatch)
    plan = world.planned(kind="baseline", scenarios=[system.SCENARIOS[0]])
    name = world.start(plan["name"]).must_be(202).json["name"]
    worker = worker_of(world)
    s.until(lambda: name in worker.spending and world.job(name)["status"] == "running")
    session = worker.spending[name][0]
    wire, other = s.Wire(session), s.Wire(session)
    assert wire.open(system.SCENARIOS[0]).status == 200
    assert wire.chat("agent", "before", max_tokens=16).status == 200
    before = world.provider.count()
    worker._on_fault(name, reason, model)
    said = wire.chat("agent", "after", max_tokens=16)
    assert (said.status, said.json["error"]["message"]) == (503, "The run was stopped; no further request is answered."), said
    assert other.open(system.SCENARIOS[1]).status == 503
    assert world.provider.count() == before, "a failed job's gateway sent a call"
    closed = wire.close()
    assert closed.status == 200 and closed.json["calls_by_ns"] == {"agent": 1} and Decimal(closed.json["cost_usd"]) > 0
    job = world.wait(name)
    assert job["status"] == "failed" and world.job_file(name)["failed"]["reason"] == reason, (job, world.log(name))


@pytest.mark.parametrize(("reason", "stopped"), [("person", True), ("cannot_price", True), ("no_agent_step", True), ("cap", False)])
def test_a_gateway_that_starts_after_its_job_ended_sends_nothing(world: Any, reason: str, stopped: bool) -> None:
    """A job of two sides starts one gateway after another. One that comes up when the job was
    already asked to stop, or has failed, is stopped before any call can pass it. At the cap
    each gateway holds its own."""

    class Session:
        calls = 0

        def stop(self) -> None:
            self.calls += 1

    worker, session = worker_of(world), Session()
    monkey = dict(worker.stopping)
    try:
        worker.stopping["a-job"] = reason
        worker.follow("a-job", session, "0")
        assert (session.calls > 0) is stopped, (reason, session.calls)
    finally:
        worker.stopping.clear()
        worker.stopping.update(monkey)
        worker.spending.pop("a-job", None)


def test_nothing_passes_between_a_call_with_no_price_and_the_jobs_end(bench: Any) -> None:
    """The gateway that refuses a call for want of a price tells the job once its answer is
    sent. It does not wait for the job to stop it: another process's call that comes right
    behind is not sent either."""
    told: list[Any] = []
    environ = dict(bench.environ())
    session = s.lab(s.TAPE).gateway(mode="live", folder=bench.job, side="new", environ=environ, cap_usd="5.00",
                                    on_fault=lambda *said: told.append(said))
    bench._sessions.append(session)
    asks, beside = s.Wire(session), s.Wire(session)
    asks.open()
    beside.open("refund-simple")
    assert beside.chat("agent", "before", max_tokens=16).status == 200
    before = bench.provider.count()
    refused = asks.chat("agent", "hello", model=system.UNPRICED_MODEL)
    assert refused.status == 422, refused
    assert beside.chat("agent", "right behind", max_tokens=16).status == 503
    assert bench.provider.count() == before
    limit = time.monotonic() + 5
    while not told and time.monotonic() < limit:
        time.sleep(0.01)
    assert told == [("cannot_price", system.UNPRICED_MODEL)]
    assert beside.close().status == 200 == asks.close().status
