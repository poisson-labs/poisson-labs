"""A pin plan that names a production case, in a version that keeps production reads switched
off: it is answered as the production calls themselves are, never as a server error."""

from __future__ import annotations

import importlib
from typing import Any

import pytest

pytestmark = [pytest.mark.server]


@pytest.mark.parametrize("client", ["cli", "chat", "mcp"])
@pytest.mark.parametrize("more", [{}, {"scenario": "refund", "base": "HEAD"}], ids=["case-alone", "scenario-and-base"])
def test_a_pin_of_a_production_case_is_not_in_this_version_while_reads_are_off(world: Any, client: str, more: dict) -> None:
    assert importlib.import_module("poisson_labs._released").PRODUCTION_READS is False
    api = world.api.with_(client=client)
    plans = len(api.items(f"/systems/{world.s}/plans"))
    reply = api.post(f"/systems/{world.s}/plans", {"kind": "pin", "pin_of": {"production": f"{world.s}-case-1", **more}, "cap_usd": "1.00"})
    route = api.get(f"/systems/{world.s}/production")
    assert route.is_error(route.status, "not_in_this_version"), (route.status, route.json)
    assert (reply.status, reply.json["error"]) == (route.status, "not_in_this_version"), (reply.status, reply.json)
    assert reply.json["sentence"] == route.json["sentence"]
    assert len(api.items(f"/systems/{world.s}/plans")) == plans


def test_a_pin_of_that_is_no_pin_of_is_still_a_bad_request(world: Any) -> None:
    """The shape of `pin_of` is read first, as before."""
    reply = world.api.post(f"/systems/{world.s}/plans", {"kind": "pin", "pin_of": {"production": 7}, "cap_usd": "1.00"})
    reply.must_be_error(400, "bad_request", "pin_of")
