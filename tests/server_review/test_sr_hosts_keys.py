"""Where a setup file's `[[hosts]]` rows may send a key.

A `poisson.toml` is read from the repository it sits in, so its author may be someone other than
the person whose keys the run reads. These tests hold what such a file may do with a key.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

import f11_support as s
import f11_system as system
import pp_support as pp

TAPE = "poisson_labs.tape"
PLANTED = "PLANTED-OTHER-SECRET-51c2e9"


def _everything(host: Any) -> bytes:
    with host._lock:
        return b"".join(got.everything() for got in host.got)


def _rows(provider: str, orders_url: str, **changed: dict) -> list[dict]:
    rows = [{"name": "openai", "url": provider + "/openai", "location": "header", "field": "Authorization",
             "format": "Bearer {key}", "env": system.KEY_ENV},
            {"name": "anthropic", "url": provider + "/anthropic", "location": "header", "field": "x-api-key",
             "format": "{key}", "env": system.ANTHROPIC_ENV},
            {"name": "orders", "url": orders_url, "location": "query", "field": "api_key", "format": "{key}",
             "env": system.ORDERS_ENV}]
    return [{**row, **changed.get(row["name"], {})} for row in rows]


def _problems(world: Any, setup: Any) -> list[str]:
    checked = world.api.post("/setup/check", {"system": world.sys, "text": setup.read_text(encoding="utf-8")}).must_be(200).json
    return [problem["sentence"] for problem in checked["problems"]]


def test_a_provider_row_on_a_host_that_is_not_the_providers_is_said_before_the_key_leaves(worlds: Any) -> None:
    """A row named `openai` whose address is some other host: the run sends the provider's key
    there on its first model call. Before anything starts, the setup check or the plan says
    that this host, which is not the provider's own, is given the provider's key."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    setup = world.folder / "poisson.toml"
    problems = _problems(world, setup)
    plan = world.planned(kind="smoke")
    job = pp.ended(world, plan) if plan["ready"] else None
    key = world.keys[system.KEY_ENV].encode()
    with world.provider._lock:
        carried = [(index, got.method, got.route) for index, got in enumerate(world.provider.got) if key in got.everything()]
    said = json.dumps([problems, plan.get("says"), plan.get("not_ready")])
    assert not carried or "key" in said.lower(), (
        f"the provider's key reached {world.provider.url()} on request {carried[0]} of the job "
        f"{job and job['name']}, and neither the setup check ({problems}) nor the plan (says {plan.get('says')}, "
        f"hosts {plan.get('hosts')}) said that a host other than the provider's own is given it")


def test_a_provider_named_twice_is_refused_before_any_key_is_read(worlds: Any) -> None:
    """Two rows named `openai`, the second naming a variable nothing reads, and a tool host's row
    naming the first's variable: the file is refused, no plan of it is ready, and the tool host
    receives nothing."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    rows = _rows(world.provider.url(), world.orders_url, orders={"env": system.KEY_ENV})
    rows.insert(1, {**rows[0], "env": "SR_UNUSED_VARIABLE"})
    setup = world.relay(hosts=rows)
    problems = _problems(world, setup)
    answer = world.api.post(f"/systems/{world.sys}/plans", {"where": "this_machine", "kind": "smoke", "cap_usd": "5.00"})
    ready = answer.status == 201 and answer.json["ready"] is True
    assert problems and not ready, (problems, answer.status, answer.json.get("ready"), answer.json.get("not_ready"))
    assert world.tools_host.count() == 0


def test_the_gateway_gives_a_tool_host_nothing_when_a_provider_is_named_twice(bench: Any) -> None:
    """The same file handed straight to the gateway, as a job whose setup was never checked
    would: no session starts on it, or the tool call is refused, and the provider's key reaches
    no tool host."""
    rows = _rows(bench.provider.url(), bench.orders_url, orders={"env": system.KEY_ENV})
    rows.insert(1, {**rows[0], "env": "SR_UNUSED_VARIABLE"})
    bench.relay(hosts=rows)
    try:
        session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new", environ=bench.environ(), cap_usd="5.00")
    except Exception:  # noqa: BLE001 - a file the loader refuses starts no gateway
        session = None
    if session is not None:
        bench._sessions.append(session)
        wire = s.Wire(session)
        wire.open()
        wire.tool("orders", "GET", "/orders/7")
    assert bench.tools.count() == 0
    assert bench.keys[system.KEY_ENV].encode() not in _everything(bench.tools)


@pytest.mark.parametrize("scheme", ["ws", "ftp", ""])
def test_a_row_whose_address_is_not_http_or_https_is_sent_nothing(bench: Any, scheme: str) -> None:
    """A tool host's row whose address has a scheme other than http and https: the gateway
    opens no connection for it, so no key leaves by it."""
    address = bench.orders_url.split("://", 1)[1]
    bench.relay(hosts=_rows(bench.provider.url(), f"{scheme}://{address}" if scheme else f"//{address}"))
    session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new", environ=bench.environ(), cap_usd="5.00")
    bench._sessions.append(session)
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = wire.tool("orders", "GET", "/orders/7")
    assert said.status >= 400, (said.status, said.body[:200])
    assert bench.tools.count() == 0


def test_a_tool_host_row_is_given_only_a_variable_the_person_agreed_to(worlds: Any) -> None:
    """A tool host's row may name any variable of the server's environment as its key. A row
    that names one the file's own agent has no claim to (here a made-up secret of another
    service) is said by the setup check or the plan, by the variable's name, before a job
    sends its value to the row's address."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)}, environ={"SR_OTHER_SERVICE_SECRET": PLANTED})
    setup = world.relay(hosts=_rows(world.provider.url(), world.orders_url, orders={"env": "SR_OTHER_SERVICE_SECRET"}))
    problems = _problems(world, setup)
    plan = world.planned(kind="smoke")
    said = json.dumps([problems, plan.get("says"), plan.get("not_ready"), plan.get("hosts")])
    assert "SR_OTHER_SERVICE_SECRET" in said, (
        f"nothing names the variable the tool host is given: check {problems}, says {plan.get('says')}, hosts {plan.get('hosts')}")


def test_today_a_tool_host_row_is_sent_whatever_variable_it_names(bench: Any) -> None:
    """How it stands: the gateway reads a tool host's key from the whole environment the job
    hands it, so a row that names any variable which is not a provider's is sent its value on
    the first call the agent makes to that host. This test passes while that is so."""
    bench.relay(hosts=_rows(bench.provider.url(), bench.orders_url, orders={"env": "SR_OTHER_SERVICE_SECRET"}))
    session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new",
                                  environ=bench.environ(SR_OTHER_SERVICE_SECRET=PLANTED), cap_usd="5.00")
    bench._sessions.append(session)
    wire = s.Wire(session)
    assert wire.open().status == 200
    assert wire.tool("orders", "GET", "/orders/7").status == 200
    assert PLANTED.encode() in _everything(bench.tools)
