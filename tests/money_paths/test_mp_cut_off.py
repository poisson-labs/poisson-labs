"""A conversation that was cut off is not what a plan's price rests on.

A conversation is cut off when the gateway refuses it a call: at the limit on the agent's model
calls, at the cap, or because its job was stopped or had failed. It cost less than it would have,
so a price made from it is too low. Its line is kept, for what it spent, and says it was cut;
a plan is priced from the others, and with no other it is not priced.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

import f11_support as s
import lab_hosts
import f11_system as system
import pp_support as pp
from test_mp_call_limit import LONG, SHORT, declares, limited

WHOLE = 4          # the calls LONG makes when nothing stops it


def one_call_usd() -> Any:
    return pp.call_usd({"model": system.MODEL, "usage": pp.usage(1000, 200)})


def fresh(worlds: Any, *scenarios: Any, horizon: int = 2) -> Any:
    return worlds(measured=False, system_options={"instrument": (), "horizon": horizon, "scenarios": [dict(one) for one in scenarios]})


def raise_the_limit(world: Any, limit: int = 20) -> None:
    file = world.folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    assert text.count("horizon = 2") == 1, text
    file.write_text(text.replace("horizon = 2", f"horizon = {limit}"), encoding="utf-8")
    world._accept(world.folder.parent, file)
    lab_hosts.accept(world.home, world.folder)


# ---------------------------------------------------------------- the limit on the agent's calls

def test_a_first_run_stopped_at_the_limit_prices_nothing(worlds: Any) -> None:
    """The first run was cut off after two of the four calls its agent makes. The next plan says
    it is not priced. Once the limit is raised and the run made again, the plan is priced at
    what the whole conversation cost, and rests on that one alone."""
    world = fresh(worlds, LONG)
    _, job = world.run(kind="smoke")
    assert job["status"] == "failed" and len(pp.lines(world, job["name"])[0]["calls"]) == 2, world.log(job["name"])
    plan = world.planned(kind="baseline")
    pp.is_not_measured(plan, ["order-status"])
    assert plan["estimate_usd"] is None and plan["measure"]["usd_per_rollout"] is None, plan["measure"]
    raise_the_limit(world)
    _, again = world.run(kind="smoke")
    assert again["status"] == "done", world.log(again["name"])
    plan = world.planned(kind="baseline")
    assert plan["ready"] is True and plan["measure"]["conversations"] == 1, (plan["not_ready"], plan["measure"])
    assert pp.per_rollout(plan) == one_call_usd() * WHOLE and plan["measure"]["costliest"]["job"] == again["name"]


def test_a_scenario_cut_off_is_named_beside_one_that_was_not(worlds: Any) -> None:
    world = fresh(worlds, LONG, SHORT)
    world.wait(world.start(world.planned(kind="smoke", scenarios=["order-status", "refund-simple"])["name"]).must_be(202).json["name"])
    plan = world.planned(kind="baseline")
    pp.is_not_measured(plan, ["order-status"])
    assert {one["scenario"]: one["conversations"] for one in plan["measure"]["scenarios"]} == {"order-status": 0, "refund-simple": 1}


def test_a_limit_the_setup_file_declares_as_an_end_is_one(worlds: Any) -> None:
    """Where the file lists `call_cap` among its outcomes, a conversation that reaches the limit
    has ended as the file says one may, and prices a run under that limit. Under a higher one
    it would have gone on, and prices nothing."""
    world = fresh(worlds, LONG)
    declares(world)
    _, job = world.run(kind="smoke")
    assert job["status"] == "done", world.log(job["name"])
    plan = world.planned(kind="baseline")
    assert plan["ready"] is True and pp.per_rollout(plan) == one_call_usd() * 2, (plan["not_ready"], plan["measure"])
    raise_the_limit(world)
    pp.is_not_measured(world.planned(kind="baseline"), ["order-status"])


# ---------------------------------------------------------------- a job that failed, and lines written before

def test_a_conversation_whose_job_failed_under_it_prices_nothing(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Its second call was to a model with no price, so its job failed there. Prove takes no
    interrupt here, so the conversation closes and its line is written."""
    world = fresh(worlds, {"id": "order-status", "input": "ask Hello; ask elsewhere please"}, horizon=8)
    app = world.folder / "agent" / "app.py"
    text = app.read_text(encoding="utf-8")
    assert text.count("model=model(), messages=[{") == 1
    app.write_text(text.replace("model=model(), messages=[{", f"model=({system.UNPRICED_MODEL!r} if 'elsewhere' in text else model()), messages=[{{"),
                   encoding="utf-8")
    monkeypatch.setattr(world.backend._running.lab.worker, "_interrupt", lambda child: None)
    job = world.wait(world.start(world.planned(kind="smoke")["name"]).must_be(202).json["name"])
    assert len(pp.lines(world, job["name"])[0]["calls"]) == 1, pp.lines(world, job["name"])
    assert job["status"] == "failed" and world.job_file(job["name"])["failed"]["reason"] == "cannot_price", world.log(job["name"])
    pp.is_not_measured(world.planned(kind="baseline"), ["order-status"])


def ended_at_the_limit(row: dict[str, Any], limit: float = 1.0) -> None:
    row.update(outcome="app_error", horizon=limit, meta={"lab": {"rule": None, "error": {"type": "CallCap", "message": "m"}}})


def ended_at_the_cap(row: dict[str, Any]) -> None:
    row.update(outcome=None, error="CapReached: the spend cap refused a call in cs-agents 0123456789abcdef seed 7")


@pytest.mark.parametrize("ended", [ended_at_the_limit, ended_at_the_cap], ids=["the limit", "the cap"])
def test_a_line_written_before_lines_said_so_is_read_with_its_row(worlds: Any, ended: Callable[[dict[str, Any]], None]) -> None:
    """A line of an earlier version does not say it was cut off. Its conversation's row does."""
    world = fresh(worlds, SHORT, horizon=8)
    _, job = world.run(kind="smoke")
    assert world.planned(kind="baseline")["ready"] is True
    pp.edit_rows(world, job["name"], ended)
    pp.is_not_measured(world.planned(kind="baseline"), ["refund-simple"])


def test_a_line_with_fewer_calls_than_the_limit_was_not_stopped_at_it(worlds: Any) -> None:
    """A conversation stopped at the limit made that many of the agent's calls. A line that
    holds fewer is of one that was not, whatever its row says, and it prices a plan."""
    world = fresh(worlds, SHORT, horizon=8)
    _, job = world.run(kind="smoke")
    pp.edit_rows(world, job["name"], lambda row: ended_at_the_limit(row, 2.0))
    assert [call["namespace"] for call in pp.lines(world, job["name"])[0]["calls"]].count("agent") == 1
    assert world.planned(kind="baseline")["ready"] is True


# ---------------------------------------------------------------- what the gateway writes down

def the_lines(bench: Any) -> list[dict[str, Any]]:
    file = bench.job / "conversations.jsonl"
    return [json.loads(one) for one in file.read_text(encoding="utf-8").splitlines()] if file.is_file() else []


@pytest.mark.parametrize(("how", "cut"), [
    ("whole", None), ("stopped after its last call", None), ("stopped", {"how": "stop"}), ("a tool call after the stop", {"how": "stop"}),
    ("limit", {"how": "call_limit", "limit": 1}), ("cap", {"how": "cap"}), ("no price", {"how": "stop"})])
def test_a_conversations_line_says_whether_and_how_it_was_cut_off(bench: Any, how: str, cut: Any) -> None:
    """A line says so only where the gateway refused the conversation a call: a conversation
    that asked for nothing more when its job was stopped was finished."""
    told: list[Any] = []
    cap = "0.02" if how == "cap" else "5.00"
    session = s.lab(s.TAPE).gateway(mode="live", folder=bench.job, side="new", environ=dict(bench.environ()), cap_usd=cap,
                                    on_fault=lambda *said: told.append(said))
    bench._sessions.append(session)
    wire = s.Wire(session)
    assert wire.open(call_cap=1 if how == "limit" else None).status == 200
    assert wire.chat("agent", "one", max_tokens=16).status == 200
    if how.startswith("stopped") or "stop" in how:
        session.stop()
    if how == "a tool call after the stop":
        assert wire.tool("orders", "GET", "/orders/7").status == 503
    elif how == "no price":
        assert wire.chat("agent", "two", model=system.UNPRICED_MODEL).status == 422
    elif how in ("stopped", "limit", "cap"):
        assert wire.chat("agent", "two", max_tokens=32_768).status in (402, 429, 503)
    assert wire.close().status == 200
    [line] = the_lines(bench)
    assert line.get("cut") == cut and ("cut" in line) is (cut is not None), line
    assert len(line["calls"]) == 1


def test_a_recording_keeps_no_tape_of_a_conversation_a_stop_cut_off(bench: Any) -> None:
    """Replayed, it would ask for a call its tape does not hold. The one that was finished is kept."""
    session = bench.record()
    first, second = s.Wire(session), s.Wire(session)
    first.open("order-status", seed=1)
    second.open("refund-simple", seed=2)
    assert first.chat("agent", "one", max_tokens=16).status == second.chat("agent", "one", max_tokens=16).status == 200
    session.stop()
    assert first.chat("agent", "two", max_tokens=16).status == 503
    assert first.close().status == second.close().status == 200
    assert [tape.name.endswith("-2.jsonl.gz") for tape in bench.tapes()] == [True], bench.tapes()
    assert [line.get("cut") for line in the_lines(bench)] == [{"how": "stop"}, None]
