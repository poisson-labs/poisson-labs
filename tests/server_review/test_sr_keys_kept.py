"""What an `Idempotency-Key` is held to: the call, written one way, kept with the record it made
so that it holds across a restart, also for a record written before files held the call."""

from __future__ import annotations

import json
from typing import Any

import pp_support as pp


def _world(worlds: Any) -> Any:
    return worlds(system_options={"scenarios": pp.scenarios(pp.A)})


def _plan(world: Any) -> dict:
    plan = world.planned(kind="smoke", scenarios=[pp.A])
    assert plan["ready"] is True, plan["not_ready"]
    return plan


def test_the_same_start_after_a_restart_answers_the_job_it_made(worlds: Any) -> None:
    """The same key, call and body after the server started again: the job, replayed."""
    world = _world(worlds)
    plan = _plan(world)
    first = world.api.post(f"/plans/{plan['name']}/start", {}, key="srk-one").must_be(202).json
    world.wait(first["name"])
    world.backend.restart()
    again = world.api.post(f"/plans/{plan['name']}/start", {}, key="srk-one")
    assert again.status == 202 and again.json["name"] == first["name"], (again.status, again.json)
    assert again.headers.get("idempotent-replayed") == "true"


def test_a_call_written_in_percent_form_is_the_same_call(worlds: Any) -> None:
    """A start sent again with a character of its path in its percent form: the same call."""
    world = _world(worlds)
    plan = _plan(world)
    first = world.api.post(f"/plans/{plan['name']}/start", {}, key="srk-two").must_be(202).json
    world.wait(first["name"])
    name = plan["name"]
    written = f"%{ord(name[0]):02X}{name[1:]}"
    again = world.api.post(f"/plans/{written}/start", {}, key="srk-two")
    assert again.status == 202 and again.json["name"] == first["name"], (again.status, again.json)


def test_a_plans_key_is_refused_on_its_own_revise_after_a_restart(worlds: Any) -> None:
    """The key that made a plan, sent after a restart to revise that plan: another call."""
    world = _world(worlds)
    body = {"where": "this_machine", "kind": "smoke", "scenarios": [pp.A], "cap_usd": "5.00"}
    made = world.api.post(f"/systems/{world.sys}/plans", body, key="srk-three").must_be(201).json
    world.backend.restart()
    world.api.post(f"/plans/{made['name']}/revise", body, key="srk-three").must_be_error(409, "refused", "key_reused")
    again = world.api.post(f"/systems/{world.sys}/plans", body, key="srk-three")
    assert again.status == 201 and again.json["name"] == made["name"] and again.headers.get("idempotent-replayed") == "true"


def test_a_record_written_before_files_held_the_call_is_held_to_its_call(worlds: Any) -> None:
    """A job's file with no `call`, as an earlier version wrote it: after a start the key still
    answers the job on its plan's start, and is refused on another plan's."""
    world = _world(worlds)
    one, two = _plan(world), _plan(world)
    first = world.api.post(f"/plans/{one['name']}/start", {}, key="srk-four").must_be(202).json
    world.wait(first["name"])
    for file in (world.home / "jobs" / first["name"] / "job.json", world.home / "plans" / f"{one['name']}.json"):
        held = json.loads(file.read_text(encoding="utf-8"))
        assert isinstance(held.pop("call", None), str), f"{file.name} holds no call"
        file.write_text(json.dumps(held), encoding="utf-8")
    world.backend.restart()
    world.api.post(f"/plans/{two['name']}/start", {}, key="srk-four").must_be_error(409, "refused", "key_reused")
    again = world.api.post(f"/plans/{one['name']}/start", {}, key="srk-four")
    assert again.status == 202 and again.json["name"] == first["name"], (again.status, again.json)


def test_a_registration_that_was_already_there_answers_the_same_again(worlds: Any) -> None:
    """A registration of a folder already registered, sent again with its key: 200 as it was
    first answered, marked as a replay."""
    world = _world(worlds)
    body = {"dir": str(world.folder)}
    first = world.api.post("/systems", body, key="srk-five")
    again = world.api.post("/systems", body, key="srk-five")
    assert (first.status, again.status) == (200, 200) and again.headers.get("idempotent-replayed") == "true"
    world.api.post("/systems", {"dir": str(world.folder.parent)}, key="srk-five").must_be_error(409, "refused", "key_reused")
