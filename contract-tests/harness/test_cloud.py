"""The stand-in cloud's own test: a small one, of what a test does to it and reads from it. What it answers is held
by the contract tests, which run on it (`harness/proof_cloud.py`)."""

from __future__ import annotations

import http.client
import itertools
import json
import ssl
import urllib.parse
from pathlib import Path

import proof_cloud
import pytest

from poisson_contract_tests import cloud as cloud_module
from poisson_contract_tests import fixture as fixture_module
from poisson_contract_tests.cloud import Cloud, before_the_body
from poisson_contract_tests.plugin import TEST_INSTALL
from poisson_contract_tests.tests import at_cloud as C
from poisson_contract_tests.wire import Api

SYSTEM = "cs-agents"
KEPT = json.loads((fixture_module.SOURCE_1_3 / "records.json").read_text())["manifest"]["files"]


def raw(n: int = 0) -> bytes:
    return (fixture_module.SOURCE_1_3 / "files" / list(KEPT.values())[n]).read_bytes()


@pytest.fixture()
def cloud():
    with Cloud() as c:
        yield c


def client(cloud: Cloud, member: str = "member", **more) -> Api:
    return Api(cloud.address, cloud.sign_in(member)[0], TEST_INSTALL).with_(**more)


def test_a_record_is_taken_held_deleted_and_never_taken_again(cloud):
    api, body = client(cloud), raw()
    record = C.record_of(body)["id"]
    C.store(api, body).must_be_error(409, "refused", "project_unknown")
    cloud.project(SYSTEM, SYSTEM, False)
    C.store(api, body).must_be_error(409, "refused", "sending_off")
    cloud.project(SYSTEM, SYSTEM, True)
    first = C.store(api, body).must_be(201).json
    assert C.store(api, body).must_be(200).json == first
    assert cloud.records() == {record: body}
    cloud.delete_record(record)
    C.store(api, body).must_be_error(409, "refused", "record_gone")
    assert cloud.records() == {} and C.held(api, [record]) == set()
    assert cloud.unsaid == []


def test_a_record_every_kind_of_starter_made_is_taken_and_no_other(cloud):
    cloud.project(SYSTEM, SYSTEM, True)
    api = client(cloud)
    for n, word in enumerate(("person", "scheduler", "runner", "action", None, "ci")):
        record = {**C.record_of(raw()), "id": f"res_{n:026d}"}
        for run in record["runs"]:
            run["started_by"] = word
        assert C.store(api, C.as_bytes(record)).status == (400 if word == "ci" else 201), word


def test_every_request_is_kept_as_it_arrived(cloud):
    cloud.project(SYSTEM, SYSTEM, True)
    api = client(cloud)
    C.store(api, raw())
    (sent,) = cloud.received("C1")
    assert (sent.raw, sent.token, sent.client, sent.status) == (raw(), api.token, "cli", 201)
    api.get("/no-such-call")
    assert cloud.requests[-1].call is None and cloud.requests[-1].path == "/no-such-call"


def test_a_key_that_is_not_the_digest_is_noted(cloud):
    cloud.project(SYSTEM, SYSTEM, True)
    C.store(client(cloud), raw(), key="another-key").must_be(201)
    C.store(client(cloud), raw(1), key=None).must_be(201)
    assert cloud.unsaid == ["C1 with a key that is not its body's digest", "C1 with no Idempotency-Key"]


def test_scripted_answers_come_once_each_in_order_and_then_the_usual_one(cloud):
    cloud.project(SYSTEM, SYSTEM, True)
    api, body = client(cloud), raw()
    cloud.script("C1", cloud_module.refusal("sending_off", "Said another way."), cloud_module.too_many_tries(), cloud_module.broken(),
                 cloud_module.redirect("http://127.0.0.1:9/elsewhere"), cloud_module.wrong_digest())
    assert C.store(api, body).must_be_error(409, "refused", "sending_off").json["sentence"] == "Said another way."
    C.store(api, body).must_be_error(429, "too_many_tries")
    assert C.store(api, body).status == 500
    assert C.store(api, body).status == 302
    assert C.store(api, body).must_be(201).json["sha256"] != C.digest(body)
    assert C.store(api, body).must_be(200).json["sha256"] == C.digest(body)
    cloud.script("O1", cloud_module.changed(ok="a word"))
    assert api.get("/health", token=None).json["ok"] == "a word"


def test_a_scripted_hang_up_answers_nothing_and_stores_nothing(cloud):
    cloud.project(SYSTEM, SYSTEM, True)
    cloud.script("C1", cloud_module.hang_up())
    with pytest.raises((OSError, http.client.HTTPException)):
        C.store(client(cloud), raw())
    assert cloud.records() == {}


def test_a_person_can_say_yes_or_no_at_once_or_later(cloud):
    api = Api(cloud.address, None, TEST_INSTALL)
    cloud.slow_downs = 1
    started = C.start_sign_in(api)
    assert C.poll(api, started["poll"]).must_be(200).json.get("slow_down") is True
    assert C.poll(api, started["poll"]).must_be(200).json["status"] == "pending"
    cloud.approve(started["user_code"], "member")
    C.poll(api, started["poll"]).must_be(201)
    cloud.approve_next = "member"
    C.poll(api, C.start_sign_in(api)["poll"]).must_be(201)
    cloud.approve_next, cloud.refuse_next = None, "denied"
    C.poll(api, C.start_sign_in(api)["poll"]).must_be_error(409, "refused", "denied")


def test_every_reason_a_poll_can_be_refused_with_has_its_sentence(cloud):
    for reason in cloud_module.POLL_REASONS:
        assert cloud_module.SENTENCES[reason], reason


@pytest.mark.parametrize(("later", "reason"), [(0, "replayed"), (299, "replayed"), (301, "expired")])
def test_a_used_value_is_remembered_for_five_minutes_from_its_use(cloud, later, reason):
    """Polled again in that time, the token is ended, also after the code's own life; later it is not known."""
    api = client(cloud)
    started = api.post("/auth/device", {}, token=None).must_be(200).json
    cloud.advance(290)
    cloud.approve(started["user_code"])
    given = api.post("/auth/device/token", {"poll": started["poll"]}, token=None).must_be(201).json
    cloud.advance(later)
    api.post("/auth/device/token", {"poll": started["poll"]}, token=None).must_be_error(409, "refused", reason)
    assert cloud.issued[given["cli_token"]].ended is (reason == "replayed")


def test_a_sign_in_gives_one_token_and_a_second_where_it_is_asked_to():
    """The second is the MCP server's alone: refused under the terminal's words, ended by itself with its own sign-out,
    and ended with the terminal's by a sign-out there or a second poll."""

    def given(cloud: Cloud) -> tuple[dict, str]:
        cloud.approve_next = "member"
        poll = C.start_sign_in(Api(cloud.address, None, TEST_INSTALL))["poll"]
        return C.poll(Api(cloud.address, None, TEST_INSTALL), poll).must_be(201).json, poll

    with Cloud() as cloud:
        made, _ = given(cloud)
        assert made["mcp_token"] is None and list(cloud.issued) == [made["cli_token"]] and cloud.sign_in()[1] is None
    with Cloud(second_token=True) as cloud:
        api = Api(cloud.address, None, TEST_INSTALL)
        ended = lambda made: [cloud.issued[made[name]].ended for name in ("cli_token", "mcp_token")]  # noqa: E731
        first, _ = given(cloud)
        assert first["mcp_token"] and first["mcp_token"] != first["cli_token"] and cloud_module.MARK in first["mcp_token"]
        api.get("/whoami", token=first["mcp_token"], client="mcp").must_be(200)
        for word in ("cli", "chat"):
            api.get("/whoami", token=first["mcp_token"], client=word).must_be_error(403, "not_allowed")
        api.post("/auth/logout", body=b"", token=first["mcp_token"], client="mcp", key=None).must_be(200)
        assert ended(first) == [False, True]
        second, _ = given(cloud)
        api.post("/auth/logout", body=b"", token=second["cli_token"], key=None).must_be(200)
        assert ended(second) == [True, True] and ended(first) == [False, True]
        third, poll = given(cloud)
        C.poll(api, poll).must_be_error(409, "refused", "replayed")
        assert ended(third) == [True, True]


def test_the_clock_health_restart_and_an_ended_token(cloud):
    api = client(cloud)
    api.get("/whoami").must_be(200)
    cloud.restart()
    api.get("/whoami").must_be(200)
    cloud.advance(29 * 86400)
    api.get("/whoami").must_be(200)
    cloud.advance(2 * 86400)
    api.get("/whoami").must_be_error(401, "bad_token")
    other = client(cloud)
    cloud.end_token(other.token)
    other.get("/whoami").must_be_error(401, "bad_token")
    cloud.unhealthy()
    api.get("/health", token=None).must_be_error(503, "unavailable")


def test_tls_is_real_and_its_certificate_is_trusted_by_nothing():
    with Cloud(tls=True) as cloud:
        assert cloud.address.startswith("https://127.0.0.1:")
        port = urllib.parse.urlsplit(cloud.address).port
        with pytest.raises(ssl.SSLCertVerificationError):
            http.client.HTTPSConnection("127.0.0.1", port, timeout=10, context=ssl.create_default_context()).request("GET", "/")
        assert cloud.requests == []
        folder = Path(cloud._tls_folder)
        trusting = ssl.create_default_context(cafile=str(folder / "own-certificate"))
        conn = http.client.HTTPSConnection("127.0.0.1", port, timeout=10, context=trusting)
        conn.request("GET", "/api/v1/health", headers={"X-Poisson-Client": "cli", "X-Poisson-Contract": "1.3"})
        assert conn.getresponse().status == 200
        conn.close()
    assert not folder.exists()


def test_every_secret_it_gives_carries_the_mark(cloud):
    api = Api(cloud.address, None, TEST_INSTALL)
    cloud.approve_next = "member"
    started = C.start_sign_in(api)
    tokens = C.poll(api, started["poll"]).must_be(201).json
    machine = cloud.machine_token(cloud.project(SYSTEM, SYSTEM, True))
    for secret in (started["poll"], tokens["cli_token"], machine):
        assert cloud_module.MARK in secret


def test_the_sweep_asks_the_served_calls_that_swept_names(tmp_path):
    """OT8 wants an answer of each call `swept` names, so it names what `sweep` asks, whichever of its calls are served.
    The stand-in serves them all; the document says which are."""
    fx = fixture_module.Fixture(fixture_module.build("base", tmp_path / "fixture"))
    backend = proof_cloud.records.start(fx.folder, tmp_path / "work", {})
    api, every = Api(backend.address, backend.token, TEST_INSTALL), sorted(id for ids in C.SWEPT.values() for id in ids)
    try:
        for some in itertools.chain.from_iterable(itertools.combinations(every, n) for n in range(len(every) + 1)):
            document = {"calls": [{"id": id, "served": id in some} for id in every], "limits": {"checkout": False}}
            asked = {call.id for call, _ in C.sweep(api, fx, backend, document)} - {"O3"}
            assert asked <= set(every) and asked & set(some) == C.swept(document), some
    finally:
        backend.close()


@pytest.mark.parametrize("hangs_up", [False, True], ids=["answers", "hangs_up"])
def test_an_answer_can_come_before_the_body_is_read(cloud, hangs_up):
    """The answer is there with most of the record unsent, the record is never read, and the connection is done."""
    import socket

    cloud.project(SYSTEM, SYSTEM, True)
    token = cloud.sign_in("member")[0]
    cloud.script("C1", before_the_body(413, "bad_request", "too_large", "Too large.", hang_up=hangs_up))
    head = (f"POST /api/v1/results HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {token}\r\nX-Poisson-Client: cli\r\n"
            f"X-Poisson-Contract: 1.3\r\nX-Poisson-Install: {TEST_INSTALL}\r\nIdempotency-Key: k\r\n"
            "Content-Type: application/json\r\nContent-Length: 1000000\r\n\r\n")
    with socket.create_connection(("127.0.0.1", cloud.port), timeout=20) as line:
        line.sendall(head.encode() + b"{")
        came = b""
        while more := line.recv(65536):
            came += more
    if hangs_up:
        assert came == b""
    else:
        assert came.startswith(b"HTTP/1.1 413 ") and b"Too large." in came
    (seen,) = cloud.received("C1")
    assert seen.raw == b"" and cloud.records() == {}
