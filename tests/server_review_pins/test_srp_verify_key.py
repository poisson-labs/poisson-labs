"""Verifying a pin starts a job, so the call takes an `Idempotency-Key` as every call that makes
or starts something does: the same key and body start one job, and the key is that call's alone."""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = [pytest.mark.server, pytest.mark.recorder, pytest.mark.wire]


def _checks(world: Any) -> list[str]:
    return sorted(job["name"] for job in world.api.items("/jobs") if job.get("kind") == "pin_check")


def test_verify_sent_twice_with_one_key_starts_one_job(world: Any) -> None:
    """The second answer is the first job, marked as a replay, and no second job is started."""
    pin = world.pinned()
    first = world.verify(pin["name"], key="srp-verify-key-one").must_be(202)
    assert first.header("Idempotent-Replayed") in (None, "false")
    again = world.verify(pin["name"], key="srp-verify-key-one")
    assert again.status == 202 and again.json["name"] == first.json["name"], (again.status, again.json)
    assert again.header("Idempotent-Replayed") == "true"
    assert _checks(world) == [first.json["name"]], _checks(world)


def test_the_key_that_started_a_verify_is_refused_on_another_call_and_another_body(world: Any) -> None:
    pin = world.pinned()
    world.verify(pin["name"], key="srp-verify-key-two").must_be(202)
    world.verify(pin["name"], "spec/elsewhere", key="srp-verify-key-two").must_be_error(409, "refused", "key_reused")
    world.api.post(f"/systems/{world.s}/pins", {"from": "any-job"},
                   key="srp-verify-key-two").must_be_error(409, "refused", "key_reused")
    world.api.post(f"/systems/{world.s}/plans", {}, key="srp-verify-key-two").must_be_error(409, "refused", "key_reused")
    assert len(_checks(world)) == 1, _checks(world)


def test_the_key_that_started_a_verify_answers_its_job_after_a_restart(world: Any) -> None:
    pin = world.pinned()
    first = world.verify(pin["name"], key="srp-verify-key-three").must_be(202).json
    world.wait(first["name"])
    world.backend.restart()
    again = world.verify(pin["name"], key="srp-verify-key-three")
    assert again.status == 202 and again.json["name"] == first["name"] and again.header("Idempotent-Replayed") == "true", (again.status, again.json)
    assert _checks(world) == [first["name"]], _checks(world)


def test_verify_with_no_key_starts_nothing(world: Any) -> None:
    """A call that starts something and carries no key is 400, as every such call is."""
    pin = world.pinned()
    world.verify(pin["name"], key=None).must_be_error(400, "bad_request", "idempotency_key")
    assert _checks(world) == []


def test_the_commands_own_client_sends_verify_with_a_key(world: Any) -> None:
    """`poisson pin verify` goes through the lab's client, which keys the call itself."""
    import importlib

    client = importlib.import_module("poisson_labs.server.client")
    assert any(verb == "POST" and pattern.fullmatch("/pins/cs-agents-pin-1/verify") for verb, pattern in client._MAKES)
