"""A person's own network settings at a terminal, and that no call is made over a connection whose
certificate does not verify."""

from __future__ import annotations

import subprocess
from pathlib import Path

import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.proxy import Proxy

NAME = "cloud.example.test"
UNREACHED = "Poisson Cloud could not be reached just now"


@pytest.fixture
def secure(box: Box) -> StandIn:
    """The stand-in over TLS, with a certificate for this machine that nothing trusts by itself."""
    return box.cloud(tls=True)


def trusted(cloud: StandIn) -> dict[str, str | None]:
    return {"SSL_CERT_FILE": str(cloud.certificate)}


# --- F3.47 ------------------------------------------------------------------------------------------


def test_f3_47_a_certificate_nothing_trusts_stops_a_sign_in_before_any_request(box: Box, secure: StandIn) -> None:
    ran = box.run("login", at=secure)
    assert (ran.code, ran.lines) == (1, [s.signing_in(secure.address), f"Could not reach Poisson Cloud at {secure.origin}. No token was kept."])
    assert secure.requests == [] and ran.reached == {s.host_port(secure.address)}
    box.nothing_kept()


@pytest.mark.parametrize(("line", "code", "said"), [
    (("cloud",), None, UNREACHED), (("login",), 1, "You are still signed in on this machine."),
    (("logout",), 1, "Poisson Cloud did not confirm that the sign-in is ended"),
], ids=["cloud", "login", "logout"])
def test_f3_47_a_call_that_carries_the_token_is_not_made_once_the_certificate_is_not_trusted(
        box: Box, secure: StandIn, line: tuple[str, ...], code: int | None, said: str) -> None:
    box.signed_in(secure, env=trusted(secure))
    secure.requests.clear()
    ran = box.run(*line, at=secure if line == ("login",) else None)
    assert said in ran.said and code in (None, ran.code), ran.said
    assert secure.requests == [], "a request was sent over a connection that does not verify"
    assert ran.reached == {s.host_port(secure.address)} and not s.marked(ran.said)


def test_f3_47_a_trusted_certificate_for_another_name_does_not_verify(box: Box) -> None:
    other = box.cloud(tls=True, names=("DNS:another.example.test",))
    ran = box.run("login", at=other, env=trusted(other))
    assert ran.code == 1 and ran.lines[-1] == f"Could not reach Poisson Cloud at {other.origin}. No token was kept."
    assert other.requests == []


@pytest.mark.parametrize("name", ["PYTHONHTTPSVERIFY", "POISSON_CLOUD_INSECURE", "POISSON_INSECURE", "CURL_INSECURE", "GIT_SSL_NO_VERIFY", "NODE_TLS_REJECT_UNAUTHORIZED"])
def test_f3_47_no_variable_turns_the_check_off(box: Box, secure: StandIn, name: str) -> None:
    for value in ("0", "1", "true"):
        assert box.run("login", at=secure, env={name: value}).code == 1
    assert secure.requests == []


def test_f3_47_no_line_of_the_cloud_package_turns_the_check_off() -> None:
    package = s.SRC / "cloud"
    assert package.is_dir(), "there is no cloud package"
    for file in sorted(package.rglob("*.py")):
        text = file.read_text(encoding="utf-8")
        for word in ("CERT_NONE", "CERT_OPTIONAL", "_create_unverified_context", "check_hostname = False", "_create_default_https_context"):
            assert word not in text, f"{file.name}: {word}"


# --- F3.60: certificates ----------------------------------------------------------------------------


def test_f3_60_a_certificate_a_person_names_is_trusted(box: Box, secure: StandIn) -> None:
    box.signed_in(secure, env=trusted(secure))
    assert f"until {s.ENDS}" in box.run("cloud", env=trusted(secure)).out
    assert box.run("logout", env=trusted(secure)).code == 0
    assert secure.calls() == ["O2", "C25", "C26", "O3", "C27"]


def test_f3_60_a_folder_of_certificates_a_person_names_is_trusted(box: Box, secure: StandIn) -> None:
    folder = box.harness / "certificates"
    folder.mkdir()
    named = subprocess.run(["openssl", "x509", "-noout", "-hash", "-in", str(secure.certificate)], capture_output=True, text=True, check=True)
    (folder / f"{named.stdout.strip()}.0").write_bytes(secure.certificate.read_bytes())
    box.signed_in(secure, env={"SSL_CERT_DIR": str(folder)})


def test_f3_60_no_key_log_is_written(box: Box, secure: StandIn) -> None:
    log = box.tmp / "keys.log"
    env = {**trusted(secure), "SSLKEYLOGFILE": str(log)}
    box.signed_in(secure, env=env)
    box.run("cloud", env=env)
    box.run("logout", env=env)
    assert secure.calls() == ["O2", "C25", "C26", "O3", "C27"] and not log.exists()


# --- F3.60: a proxy ---------------------------------------------------------------------------------


@pytest.fixture
def named(box: Box) -> StandIn:
    """The stand-in under a name of its own, which only the proxy knows the way to."""
    return box.cloud(tls=True, names=(f"DNS:{NAME}",))


@pytest.fixture
def proxy(box: Box, named: StandIn) -> Proxy:
    return box.holds(Proxy({(NAME, 443): ("127.0.0.1", named.port), (NAME, 8443): ("127.0.0.1", named.port)}))


def no_part_of_a_call(proxy: Proxy) -> None:
    """The proxy was asked for tunnels and sent nothing it could read of what went through them."""
    assert {one.method for one in proxy.asked} == {"CONNECT"}
    seen = proxy.seen()
    assert not s.marked(seen)
    for text in (b"uthorization", b"X-Poisson", b"x-poisson", b"/api/v1", b"whoami", b"auth/device"):
        assert text not in seen, text


@pytest.mark.parametrize("name", ["HTTPS_PROXY", "https_proxy"])
@pytest.mark.parametrize("port", ["", ":8443"], ids=["443", "8443"])
def test_f3_60_every_call_goes_through_a_tunnel_the_proxy_is_asked_for(box: Box, named: StandIn, proxy: Proxy, name: str, port: str) -> None:
    env = {**trusted(named), name: proxy.address}
    ran = box.signed_in(named, address=f"https://{NAME}{port}/api/v1", env=env)
    assert f"until {s.ENDS}" in box.run("cloud", env=env).out and box.run("logout", env=env).code == 0
    assert named.calls() == ["O2", "C25", "C26", "O3", "C27"]
    assert set(proxy.asked_for()) == {(NAME, int(port[1:] or 443))} and 1 <= len(proxy.asked) <= 5
    assert ran.refused == [] and ran.reached == {("127.0.0.1", proxy.port)}, "the cloud's own name was looked up here"
    no_part_of_a_call(proxy)


def test_f3_60_through_a_proxy_the_certificate_is_still_checked(box: Box, named: StandIn, proxy: Proxy) -> None:
    ran = box.run("login", at=f"https://{NAME}/api/v1", env={"HTTPS_PROXY": proxy.address})
    assert ran.code == 1 and ran.lines[-1] == f"Could not reach Poisson Cloud at https://{NAME}. No token was kept."
    assert named.requests == [] and proxy.asked_for() == [(NAME, 443)]
    other = box.cloud(tls=True, names=("DNS:another.example.test",))
    proxy.leads_to[NAME, 443] = ("127.0.0.1", other.port)
    assert box.run("login", at=f"https://{NAME}/api/v1", env={"HTTPS_PROXY": proxy.address, **trusted(other)}).code == 1
    assert other.requests == [], "the certificate is for another name"


def test_f3_60_a_proxy_that_opens_no_tunnel_is_an_address_not_reached(box: Box, named: StandIn, proxy: Proxy) -> None:
    proxy.leads_to.clear()
    ran = box.run("login", at=f"https://{NAME}/api/v1", env={"HTTPS_PROXY": proxy.address, **trusted(named)})
    assert (ran.code, ran.lines[-1]) == (1, f"Could not reach Poisson Cloud at https://{NAME}. No token was kept.")


@pytest.mark.parametrize("name", ["NO_PROXY", "no_proxy"])
@pytest.mark.parametrize("value", [NAME, f"localhost,{NAME}", ".example.test", "*"])
def test_f3_60_a_host_the_person_excepts_is_not_asked_of_the_proxy(box: Box, named: StandIn, proxy: Proxy, name: str, value: str) -> None:
    ran = box.run("login", at=f"https://{NAME}/api/v1", env={"HTTPS_PROXY": proxy.address, name: value, **trusted(named)})
    assert proxy.asked == [] and set(ran.refused) == {(NAME, 443)}


def test_f3_60_another_excepted_host_changes_nothing(box: Box, named: StandIn, proxy: Proxy) -> None:
    env = {"HTTPS_PROXY": proxy.address, "NO_PROXY": "another.example.test,example", **trusted(named)}
    box.signed_in(named, address=f"https://{NAME}/api/v1", env=env)
    assert set(proxy.asked_for()) == {(NAME, 443)}


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_f3_60_a_plain_address_on_this_machine_uses_no_proxy(box: Box, cloud: StandIn, proxy: Proxy, host: str) -> None:
    env = {name: proxy.address for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")}
    ran = box.signed_in(cloud, address=f"http://{host}:{cloud.port}/api/v1", env=env)
    box.run("cloud", env=env)
    box.run("logout", env=env)
    assert proxy.asked == [] and ran.reached == {("127.0.0.1", cloud.port)} and cloud.calls() == ["O2", "C25", "C26", "O3", "C27"]


@pytest.mark.parametrize("name", ["ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy"])
def test_f3_60_no_other_proxy_variable_is_read(box: Box, named: StandIn, proxy: Proxy, name: str) -> None:
    ran = box.run("login", at=f"https://{NAME}/api/v1", env={name: proxy.address, **trusted(named)})
    assert proxy.asked == [] and set(ran.refused) == {(NAME, 443)}


NOT_A_PROXY = "(HTTPS_PROXY is not an http://host:port address)"


@pytest.mark.parametrize("value", ["https://127.0.0.1:{port}", "socks5://127.0.0.1:{port}", "127.0.0.1:{port}", "http://127.0.0.1", "words", "http://:{port}"])
def test_f3_60_a_proxy_the_lab_cannot_use_is_said_and_nothing_goes_around_it(box: Box, named: StandIn, proxy: Proxy, value: str) -> None:
    ran = box.run("login", at=f"https://{NAME}/api/v1", env={"HTTPS_PROXY": value.format(port=proxy.port), **trusted(named)})
    assert ran.code == 1 and ran.lines[-1].count(NOT_A_PROXY) == 1, ran.said
    assert s.words([ran.lines[-1].replace(NOT_A_PROXY, "").replace(" .", ".")]) == f"Could not reach Poisson Cloud at https://{NAME}. No token was kept."
    assert proxy.asked == [] and ran.refused == [] and ran.reached == set() and named.requests == []


def test_f3_60_no_file_of_a_project_names_a_proxy_or_a_certificate(box: Box, secure: StandIn, proxy: Proxy) -> None:
    lines = f"HTTPS_PROXY={proxy.address}\nhttps_proxy={proxy.address}\nSSL_CERT_FILE={secure.certificate}\nNO_PROXY=\n"
    (box.project / ".env").write_text(lines, encoding="utf-8")
    (box.project / "poisson.toml").write_text(
        s.SETUP + f'\n[cloud]\nproxy = "{proxy.address}"\nHTTPS_PROXY = "{proxy.address}"\ncertificate = "{secure.certificate}"\n'
                  f'SSL_CERT_FILE = "{secure.certificate}"\n', encoding="utf-8")
    kept = box.project / ".poisson"
    kept.mkdir()
    (kept / "cloud.env").write_text(lines, encoding="utf-8")
    ran = box.run("login", at=secure)
    assert ran.code == 1 and secure.requests == [], "a project's file named a certificate and it was trusted"
    ran = box.run("login", at=f"https://{NAME}/api/v1")
    assert proxy.asked == [] and set(ran.refused) == {(NAME, 443)}


def test_the_certificate_is_a_file_a_test_can_name(secure: StandIn) -> None:
    assert Path(secure.certificate).read_text(encoding="ascii").startswith("-----BEGIN CERTIFICATE-----")
