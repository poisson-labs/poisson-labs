"""A provider's key reaches that provider's own host and no other, held by the gateway itself.

MPT.37: the setup's check already refuses a `[[hosts]]` row that names a provider's key variable
(MPT.36). These tests start the gateway on such a setup all the same, as a job whose setup was
never checked would, and speak its wire: the gateway forwards nothing that would carry the key.
"""

from __future__ import annotations

from typing import Any

import pytest

import f11_support as s
import f11_system as system

TAPE = "poisson_labs.tape"


def _hosts(bench: Any, **changed: dict) -> list[dict]:
    rows = [{"name": "openai", "url": bench.provider.url() + "/openai", "location": "header", "field": "Authorization",
             "format": "Bearer {key}", "env": system.KEY_ENV},
            {"name": "anthropic", "url": bench.provider.url() + "/anthropic", "location": "header", "field": "x-api-key",
             "format": "{key}", "env": system.ANTHROPIC_ENV},
            {"name": "orders", "url": bench.orders_url, "location": "query", "field": "api_key", "format": "{key}",
             "env": system.ORDERS_ENV}]
    return [{**row, **changed.get(row["name"], {})} for row in rows]


def _gateway(bench: Any, environ: dict | None = None) -> Any:
    session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new", environ=environ or bench.environ(), cap_usd="5.00")
    bench._sessions.append(session)
    return session


def _everything(host: Any) -> bytes:
    with host._lock:
        return b"".join(got.everything() for got in host.got)


@pytest.mark.parametrize("variable", [system.KEY_ENV, system.ANTHROPIC_ENV])
def test_mpt_37_a_tool_host_row_that_names_a_providers_key_is_sent_nothing(bench: Any, variable: str) -> None:
    """MPT.37: a tool host's row whose `env` is the variable a provider's own row names: the
    gateway refuses the tool call, and the tool host receives no request at all, so no byte of
    the provider's key."""
    bench.relay(hosts=_hosts(bench, orders={"env": variable}))
    session = _gateway(bench)
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = wire.tool("orders", "GET", "/orders/7")
    assert said.status >= 400, (said.status, said.body[:200])
    assert bench.tools.count() == 0, "a request went to a tool host whose row names a provider's key"
    assert bench.keys[variable].encode() not in _everything(bench.tools)
    assert bench.keys[variable].encode() not in said.body


@pytest.mark.parametrize("variable", ["OPENAI_API_KEY", "ANTHROPIC_API_KEY"])
def test_mpt_37_a_tool_host_row_that_names_a_providers_well_known_variable_is_sent_nothing(bench: Any, variable: str) -> None:
    """MPT.37: the same for a provider's well-known variable, whatever the provider's own row
    names: a tool host's row that names `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` is sent nothing."""
    planted = "sk-PLANTED-WELL-KNOWN-KEY-7f3a91"
    bench.relay(hosts=_hosts(bench, orders={"env": variable}))
    session = _gateway(bench, bench.environ(**{variable: planted}))
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = wire.tool("orders", "GET", "/orders/7")
    assert said.status >= 400, (said.status, said.body[:200])
    assert bench.tools.count() == 0
    assert planted.encode() not in _everything(bench.tools) and planted.encode() not in said.body


def test_mpt_37_a_provider_row_that_names_another_providers_key_is_sent_nothing(bench: Any) -> None:
    """MPT.37: the `anthropic` row naming the variable the `openai` row names: a call to
    Anthropic's host is refused before it leaves, so OpenAI's key is never sent to Anthropic's
    host. Two providers' rows naming one variable leave no telling whose key it is, so the call
    to OpenAI's host is refused as well: nothing is sent to either."""
    bench.relay(hosts=_hosts(bench, anthropic={"env": system.KEY_ENV}))
    session = _gateway(bench)
    wire = s.Wire(session)
    assert wire.open().status == 200
    assert wire.messages("user", "a customer's turn").status >= 400
    assert wire.chat("agent", "hello", max_tokens=16).status >= 400
    assert bench.provider.count() == 0
    assert bench.keys[system.KEY_ENV].encode() not in _everything(bench.provider)


def test_mpt_37_each_host_still_gets_its_own_key(bench: Any) -> None:
    """MPT.37: on a setup whose rows each name their own variable, nothing is refused: the tool
    host gets the tool host's key and no provider's."""
    session = _gateway(bench)
    wire = s.Wire(session)
    assert wire.open().status == 200
    assert wire.tool("orders", "GET", "/orders/7").status == 200
    sent = _everything(bench.tools)
    assert bench.keys[system.ORDERS_ENV].encode() in sent
    for variable in (system.KEY_ENV, system.ANTHROPIC_ENV):
        assert bench.keys[variable].encode() not in sent
