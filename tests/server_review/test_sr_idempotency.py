"""An `Idempotency-Key` is the tenant's across every call: the same key on another call is
refused, before and after the server starts again, and on every reply that took the key."""

from __future__ import annotations

from typing import Any

import pp_support as pp


def _two_plans(world: Any) -> tuple[dict, dict]:
    one = world.planned(kind="smoke", scenarios=[pp.A])
    two = world.planned(kind="smoke", scenarios=[pp.A])
    assert one["ready"] is True and two["ready"] is True, (one["not_ready"], two["not_ready"])
    return one, two


def test_a_key_used_on_another_call_is_refused_after_a_restart(worlds: Any) -> None:
    """A key that started one plan, sent after the server started again to start another plan
    with the same body: 409 `refused`, `key_reused`, as before the restart. It is never
    answered with the first plan's job as if it were the second's."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    one, two = _two_plans(world)
    first = world.api.post(f"/plans/{one['name']}/start", {}, key="sr-key-one").must_be(202).json
    world.wait(first["name"])
    world.backend.restart()
    again = world.api.post(f"/plans/{two['name']}/start", {}, key="sr-key-one")
    assert (again.status, (again.json or {}).get("reason")) == (409, "key_reused"), (
        f"the key that started {one['name']} was taken on {two['name']}'s start: {again.status}, answered with "
        f"{(again.json or {}).get('name')}, Idempotent-Replayed {again.headers.get('Idempotent-Replayed')}")


def test_a_key_used_on_another_call_is_refused_before_a_restart(worlds: Any) -> None:
    """The same with no restart: the rule as it holds today."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    one, two = _two_plans(world)
    first = world.api.post(f"/plans/{one['name']}/start", {}, key="sr-key-two").must_be(202).json
    world.wait(first["name"])
    world.api.post(f"/plans/{two['name']}/start", {}, key="sr-key-two").must_be_error(409, "refused", "key_reused")


def test_the_same_call_sent_again_with_a_trailing_slash_is_the_same_call(worlds: Any) -> None:
    """A start sent again with its key, the path written with a trailing slash: the same call,
    so it answers the job it made, and is not refused as another call."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    one, _ = _two_plans(world)
    first = world.api.post(f"/plans/{one['name']}/start", {}, key="sr-key-three").must_be(202).json
    world.wait(first["name"])
    again = world.api.post(f"/plans/{one['name']}/start/", {}, key="sr-key-three")
    assert again.status in (200, 202) and again.json["name"] == first["name"], (again.status, again.json)


def test_a_key_taken_by_a_registration_that_was_already_there_is_held(worlds: Any) -> None:
    """A registration of a folder already registered answers 200 and takes its key: the same key
    on another call is then refused."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    registered = world.api.post("/systems", {"dir": str(world.folder)}, key="sr-key-four")
    assert registered.status == 200, (registered.status, registered.json)
    again = world.api.post(f"/systems/{world.sys}/plans", {"where": "this_machine", "kind": "smoke", "cap_usd": "5.00"}, key="sr-key-four")
    assert (again.status, (again.json or {}).get("reason")) == (409, "key_reused"), (again.status, (again.json or {}).get("name"))
