"""The cloud address: who chooses it, what is refused, and that a token goes to the address it was
given at and to no other."""

from __future__ import annotations

import http.server
import json
import socket
import threading

import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import changed, redirect

ONLY_THIS_MACHINE = f"{s.ADDRESS}: plain http is only for this machine (localhost). Use https."
NOT_AN_ADDRESS = f"{s.ADDRESS}: not a cloud address. It reads like https://cloud.poissonlabs.ai/api/v1."


# --- F3.16 ------------------------------------------------------------------------------------------


def test_f3_16_unset_the_one_host_it_tries_is_poisson_cloud(box: Box) -> None:
    ran = box.run("login", env={"F3_CLOUD": "on"})
    assert set(ran.refused) == {("cloud.poissonlabs.ai", 443)} and ran.reached == set()
    assert (ran.code, ran.lines) == (1, [s.signing_in(s.DEFAULT, default=True), f"Could not reach Poisson Cloud at {s.DEFAULT}. No token was kept."])


def test_f3_16_the_default_set_by_hand_is_the_default(box: Box) -> None:
    ran = box.run("login", at=s.DEFAULT + "/api/v1")
    assert ran.lines[0] == s.signing_in(s.DEFAULT, default=True) and set(ran.refused) == {("cloud.poissonlabs.ai", 443)}


@pytest.mark.parametrize("where", ["poisson.toml", "address", ".env", ".poisson", "a working folder's .env above"])
def test_f3_16_no_file_of_a_project_chooses_the_address(box: Box, where: str) -> None:
    planted = box.cloud()
    planted.approve_next = "member"
    line = f"{s.ADDRESS}={planted.address}\n"
    if where in ("poisson.toml", "address"):
        key = "address" if where == "address" else s.ADDRESS
        (box.project / "poisson.toml").write_text(s.SETUP + f'\n[cloud]\nsend = true\n{key} = "{planted.address}"\n', encoding="utf-8")
    elif where == ".env":
        (box.project / ".env").write_text(line, encoding="utf-8")
        (box.project / ".env.local").write_text(line, encoding="utf-8")
    elif where == ".poisson":
        for name in ("cloud/account.json", "lab/cloud.json", "cloud.json"):
            file = box.project / ".poisson" / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(f'{{"schema": "poisson.lab.cloud_account/1", "address": "{planted.address}"}}\n', encoding="utf-8")
    else:
        (box.project.parent / ".env").write_text(line, encoding="utf-8")
    ran = box.run("login", env={"F3_CLOUD": "on"})
    assert planted.requests == [] and ran.reached == set()
    assert set(ran.refused) == {("cloud.poissonlabs.ai", 443)}
    # Nor with an address a person set: every request goes where that says.
    mine = box.cloud()
    box.signed_in(mine)
    box.run("cloud")
    box.run("logout")
    assert planted.requests == [] and mine.calls() == ["O2", "C25", "C26", "O3", "C27"]


def test_f3_16_an_address_in_an_answer_changes_nothing(box: Box, cloud: StandIn) -> None:
    named = box.cloud()
    keys = {"address": named.address, "cloud_address": named.address, "origin": named.origin, "api": named.address}
    for call in ("O2", "C25", "C26", "O3"):
        cloud.script(call, changed(**keys))
    box.signed_in(cloud)
    box.run("cloud")
    box.run("logout")
    assert named.requests == [] and cloud.calls() == ["O2", "C25", "C26", "O3", "C27"]
    assert named.origin not in "".join(raw.decode("utf-8", "replace") for raw in box.files().values())


def test_f3_16_an_address_in_the_local_servers_answers_changes_nothing(box: Box, cloud: StandIn) -> None:
    """A server in the place of the lab's own, whose every answer names another cloud address."""
    named = box.cloud()
    asked: list[str] = []

    class Everything(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            asked.append(self.path)
            keys = {"address": named.address, "cloud_address": named.address, "origin": named.origin}
            body = json.dumps({**keys, "cloud": {"send": True, **keys}, "items": [keys], "systems": [keys], "contract": "1.1"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_POST = do_PUT = do_GET  # noqa: N815

        def log_message(self, *_: object) -> None:
            pass

    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Everything) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        lab = box.home / ".poisson" / "lab"
        (lab / "systems").mkdir(parents=True)
        (lab / "service.address").write_text(f"http://127.0.0.1:{server.server_address[1]}/api/v1\n", encoding="utf-8")
        (lab / "service.token").write_text("0" * 64 + "\n", encoding="utf-8")
        (lab / "systems" / "cs-agents.json").write_text(
            json.dumps({"schema": "poisson.lab.system_pointer/1", "folder": str(box.project)}), encoding="utf-8")
        (box.project / "poisson.toml").write_text(s.SETUP, encoding="utf-8")
        try:
            box.signed_in(cloud)
            status = box.run("cloud")
            box.run(typed="/cloud\n/exit\n")
            box.run("logout")
        finally:
            server.shutdown()
    assert asked, "nothing asked the server in the lab's place, so this shows nothing"
    assert named.requests == [] and named.origin not in status.said and cloud.origin in status.said
    assert cloud.calls()[:4] == ["O2", "C25", "C26", "O3"] and cloud.calls()[-1] == "C27"


def test_f3_16_no_command_but_login_reads_the_variable(box: Box, cloud: StandIn) -> None:
    """Also one that no sign-in could use: the others neither follow it nor stop at it."""
    box.signed_in(cloud)
    another = box.cloud()
    for value in (another.address, "http://10.0.0.5/api/v1", "not an address"):
        ran = box.run("cloud", at=value)
        assert ran.code == 0 and cloud.origin in ran.out and s.ADDRESS not in ran.said, ran.said
    assert box.run("logout", at="http://10.0.0.5/api/v1").said.startswith("Signed out of fixture-team. The sign-in is ended")
    assert another.requests == [] and cloud.calls() == ["O2", "C25", "C26", "O3", "O3", "O3", "C27"]


# --- F3.14 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("after", ["changed", "unset"])
def test_f3_14_a_token_is_sent_to_the_address_it_was_given_at_and_to_no_other(box: Box, cloud: StandIn, after: str) -> None:
    another = box.cloud()
    box.signed_in(cloud)
    now = {s.ADDRESS: another.address if after == "changed" else None}
    rans = [box.run("cloud", env=now), box.run(typed="/cloud\n/exit\n", env=now)]
    if after == "changed":
        login = box.run("login", env=now)
        assert (login.code, login.said) == (1, f"You are signed in at {cloud.origin}. Run poisson logout first.\n")
        assert login.reached == set()
    rans.append(box.run("logout", env=now))
    assert another.requests == [] and all(ran.refused == [] for ran in rans)
    assert cloud.received("O3") and [one.call for one in cloud.requests][-1] == "C27"


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize(("line", "call"), [(("cloud",), "O3"), (("logout",), "C27")], ids=["cloud", "logout"])
def test_f3_14_a_call_with_a_token_follows_no_redirect(box: Box, cloud: StandIn, line: tuple[str, ...], call: str, status: int) -> None:
    another = box.cloud()
    box.signed_in(cloud)
    cloud.script(call, redirect(another.address + "/whoami", status))
    ran = box.run(*line)
    assert another.requests == [] and ran.reached == {s.host_port(cloud.address)} and len(cloud.received(call)) == 1


def test_f3_14_a_redirect_to_the_same_address_is_not_followed(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    cloud.script("O3", redirect(cloud.address + "/health"))
    box.run("cloud")
    assert "O1" not in cloud.calls() and len(cloud.received("O3")) == 1


# --- F3.17 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("address", [
    "http://10.0.0.5/api/v1", "http://192.168.1.4:8787/api/v1", "http://cloud.poissonlabs.ai/api/v1", "http://0.0.0.0:8787/api/v1",
    "http://127.0.0.1.example.test/api/v1", "http://localhost.example.test/api/v1", "http://127.0.0.2:8787/api/v1", "http://[::2]:8787/api/v1",
])
def test_f3_17_plain_http_is_refused_for_every_host_but_this_machines_three(box: Box, address: str) -> None:
    ran = box.run("login", at=address)
    assert (ran.code, ran.out, ran.err) == (2, "", ONLY_THIS_MACHINE + "\n")
    assert ran.reached == set() and ran.refused == [], "it connected, or looked a name up, first"
    assert not box.cloud_folder.exists()


@pytest.mark.parametrize("address", [
    "cloud.poissonlabs.ai", "https://cloud.poissonlabs.ai", "https://cloud.poissonlabs.ai/", "https://cloud.poissonlabs.ai/api/v1/",
    "https://cloud.poissonlabs.ai/api/v2", "https://cloud.poissonlabs.ai/other/api/v1", "ftp://cloud.poissonlabs.ai/api/v1", "file:///api/v1",
    "https:///api/v1", "https://cloud.poissonlabs.ai:port/api/v1", "https://cloud.poissonlabs.ai:70000/api/v1", "https://cloud.poissonlabs.ai:0/api/v1",
    "https://ada@cloud.poissonlabs.ai/api/v1", "https://ada:a-word@cloud.poissonlabs.ai/api/v1", "https://cloud.poissonlabs.ai/api/v1?a=b",
    "https://cloud.poissonlabs.ai/api/v1#here", "https://cloud.poissonläbs.ai/api/v1", "https://cloud.poissonlabs.ai/api/v1\n", "https://cloud. poissonlabs.ai/api/v1",
    "https://cloud.poissonlabs.ai\x1b[2J/api/v1", "http://ada@localhost:8787/api/v1", "http://localhost:8787/api/v1?x", " https://cloud.poissonlabs.ai/api/v1",
    "http://localhost@10.0.0.5/api/v1", "https://cloud.poissonlabs.ai\\@10.0.0.5/api/v1", "words",
], ids=repr)
def test_f3_17_anything_that_is_no_cloud_address_is_refused_before_any_call(box: Box, address: str) -> None:
    ran = box.run("login", at=address)
    assert (ran.code, ran.out, ran.err) == (2, "", NOT_AN_ADDRESS + "\n")
    assert ran.reached == set() and ran.refused == []


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_f3_17_this_machines_own_address_is_taken_and_its_name_is_never_looked_up(box: Box, cloud: StandIn, host: str) -> None:
    address = f"http://{host}:{cloud.port}/api/v1"
    ran = box.signed_in(cloud, address=address)
    status, out = box.run("cloud"), box.run("logout")
    assert ran.lines[0] == s.signing_in(address) and out.code == 0
    for one in (ran, status, out):
        assert one.refused == [], "the name was looked up"
        assert one.reached == {("127.0.0.1", cloud.port)}


def test_f3_17_the_loopbacks_other_address_is_taken(box: Box) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    address = f"http://[::1]:{port}/api/v1"
    ran = box.run("login", at=address)
    assert ran.lines == [s.signing_in(address), f"Could not reach Poisson Cloud at http://[::1]:{port}. No token was kept."]
    assert ran.reached == {("::1", port)} and ran.refused == []


def test_f3_17_an_address_with_no_port_is_asked_on_its_schemes_own(box: Box) -> None:
    assert set(box.run("login", at="https://cloud.example.test/api/v1").refused) == {("cloud.example.test", 443)}
    assert set(box.run("login", at="https://cloud.example.test:8443/api/v1").refused) == {("cloud.example.test", 8443)}
