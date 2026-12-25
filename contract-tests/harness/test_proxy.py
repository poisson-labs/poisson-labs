"""The stand-in proxy opens a tunnel where a test said, records what it was asked, and carries no
request that was handed to it whole."""

from __future__ import annotations

import http.client
import ssl

import pytest
from poisson_contract_tests.cloud import Cloud
from poisson_contract_tests.proxy import Proxy

NAME = "cloud.example.test"
HEADERS = {"X-Poisson-Client": "cli", "X-Poisson-Contract": "1.3", "Authorization": "Bearer a-made-up-token"}


def through(proxy: Proxy, cloud: Cloud, name: str = NAME, port: int = 443) -> int:
    trusting = ssl.create_default_context(cafile=str(cloud.certificate))
    conn = http.client.HTTPSConnection("127.0.0.1", proxy.port, timeout=10, context=trusting)
    conn.set_tunnel(name, port)
    try:
        conn.request("GET", "/api/v1/contract", headers=HEADERS)
        return conn.getresponse().status
    finally:
        conn.close()


def test_a_tunnel_reaches_the_place_a_test_gave_and_hides_what_is_in_it():
    with Cloud(tls=True, names=(f"DNS:{NAME}",)) as cloud, Proxy() as proxy:
        proxy.leads_to[NAME, 443] = ("127.0.0.1", cloud.port)
        assert through(proxy, cloud) == 200
        assert [r.call for r in cloud.requests] == ["O2"]
        assert proxy.asked_for() == [(NAME, 443)] and proxy.asked[0].method == "CONNECT"
        assert b"a-made-up-token" not in proxy.seen() and b"/api/v1/contract" not in proxy.seen()
        assert len(proxy.asked[0].sent) > 100, "what went through the tunnel is kept"


def test_a_place_it_was_not_given_is_refused():
    with Cloud(tls=True, names=(f"DNS:{NAME}",)) as cloud, Proxy() as proxy:
        with pytest.raises(OSError):
            through(proxy, cloud)
        assert proxy.asked_for() == [(NAME, 443)] and cloud.requests == []


def test_a_request_handed_to_it_whole_shows_and_goes_nowhere():
    with Cloud() as cloud, Proxy() as proxy:
        conn = http.client.HTTPConnection("127.0.0.1", proxy.port, timeout=10)
        conn.request("GET", cloud.address + "/whoami", headers=HEADERS)
        assert conn.getresponse().status == 405
        conn.close()
        assert proxy.asked_for() == [None] and cloud.requests == []
        assert proxy.asked[0].headers["authorization"] == "Bearer a-made-up-token"
        assert b"a-made-up-token" in proxy.seen()


def test_a_certificate_is_for_the_names_it_was_made_for_and_no_other():
    with Cloud(tls=True, names=("DNS:another.example.test",)) as cloud, Proxy() as proxy:
        proxy.leads_to[NAME, 443] = ("127.0.0.1", cloud.port)
        with pytest.raises(ssl.SSLCertVerificationError):
            through(proxy, cloud)
        assert cloud.requests == []
