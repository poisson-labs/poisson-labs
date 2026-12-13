"""F0.1 to F0.12: `poisson up`, `poisson down`, the home folder and the address file.

Each test runs the command as a child process, with a home folder of its own.
"""

from __future__ import annotations

import json
import re
import shutil
import signal
import socket
import stat
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from conftest import built
from f0_support import (CALL_HEADERS, ID, Box, Lab, answers, digests, free_port, q, said, send, shared_support, until, wait)

HEX64 = re.compile(r"^[0-9a-f]{64}$")


@pytest.fixture
def boxes(tmp_path: Path) -> Iterator[Any]:
    made: list[Box] = []

    def make(loaded: Lab | None = None) -> Any:
        if not built():
            return None
        box = Box(tmp_path / f"box{len(made)}", loaded)
        made.append(box)
        return box

    yield make
    for box in made:
        box.close()


@pytest.fixture
def box(boxes: Any) -> Box:
    return boxes()


@pytest.fixture
def loaded(boxes: Any, labs: Any) -> Box:
    """The contract fixture's home folder, with its plans, its jobs and the stand-in tools,
    served by nothing yet."""
    return boxes(labs(serve=False))


def address_of(box: Box) -> str:
    return box.address_file.read_text(encoding="utf-8")


def link_in(text: str, port: int) -> str:
    found = re.search(rf"http://localhost:{port}/\S*[?&]code=[^\s&]+", text)
    assert found, f"no dashboard link with a code in:\n{text}"
    return found.group(0)


def test_f0_1_up_in_a_fresh_home_writes_token_install_and_address_and_serves(box: Box) -> None:
    """F0.1: the token is 64 hex characters at mode 0600, the install id and the address file
    are there, the home folder is 0700, and `GET /health` at that address answers 200."""
    assert not box.home.exists()
    done = box.up()
    assert done.returncode == 0, said(done)
    token = box.home / "service.token"
    assert HEX64.match(token.read_text(encoding="utf-8").strip())
    assert stat.S_IMODE(token.stat().st_mode) == 0o600
    assert stat.S_IMODE(box.home.stat().st_mode) == 0o700
    assert ID.match((box.home / "install").read_text(encoding="utf-8").strip())
    assert (box.home / "install").read_text(encoding="utf-8").strip().startswith("ins_")
    assert address_of(box).splitlines() == [f"http://127.0.0.1:{box.port}/api/v1"]
    assert send("GET", address_of(box).strip() + "/health", CALL_HEADERS, None).status == 200


def test_f0_1_up_prints_the_address_the_link_and_how_to_stop(box: Box) -> None:
    """F0.1: `up` prints the address, the dashboard's link and `poisson down`."""
    done = box.up()
    assert done.returncode == 0, said(done)
    assert f"http://127.0.0.1:{box.port}/api/v1" in done.stdout
    link_in(done.stdout, box.port)
    assert "poisson down" in done.stdout


def test_f0_1_up_without_a_port_serves_on_7878_or_says_it_is_taken(box: Box) -> None:
    """F0.1, F0.4: with no `--port` the server listens on 7878; where another program
    holds 7878 on this machine, `up` exits 1 naming the port and `--port`."""
    taken = answers(7878) is not None
    if not taken:
        with socket.socket() as probe:
            taken = probe.connect_ex(("127.0.0.1", 7878)) == 0
    done = box.up(port=False)
    if taken:
        assert done.returncode == 1 and "7878" in said(done) and "--port" in said(done)
        assert not box.address_file.exists()
    else:
        assert done.returncode == 0, said(done)
        assert address_of(box).strip() == "http://127.0.0.1:7878/api/v1"
        assert answers(7878).status == 200


def test_f0_2_second_up_starts_no_second_server(box: Box) -> None:
    """F0.2: a second `up` prints the same address, leaves the token as it was, and the server
    that answers is the one the first `up` started."""
    first = box.up()
    assert first.returncode == 0, said(first)
    token = box.token
    started = answers(box.port).json["started_at"]
    second = box.up()
    assert second.returncode == 0, said(second)
    assert f"http://127.0.0.1:{box.port}/api/v1" in second.stdout
    link_in(second.stdout, box.port)
    assert box.token == token
    assert answers(box.port).json["started_at"] == started
    assert address_of(box).strip() == f"http://127.0.0.1:{box.port}/api/v1"


def test_f0_2_second_up_with_another_port_starts_nothing(box: Box) -> None:
    """F0.2: with a server running, `up --port` for another port starts no second one."""
    assert box.up().returncode == 0
    other = free_port()
    second = box.run("up", "--port", str(other))
    assert second.returncode == 0, said(second)
    assert answers(other) is None, "a second server was started"
    assert address_of(box).strip() == f"http://127.0.0.1:{box.port}/api/v1"


def test_f0_3_up_with_a_port_serves_there_and_names_it(box: Box) -> None:
    """F0.3: `up --port N` serves on N, and `service.address` names N."""
    box.port = free_port()
    done = box.run("up", "--port", str(box.port))
    assert done.returncode == 0, said(done)
    assert address_of(box).strip() == f"http://127.0.0.1:{box.port}/api/v1"
    assert answers(box.port).status == 200


def test_f0_4_port_held_by_another_program(box: Box) -> None:
    """F0.4: with the port held by another program, `up` exits 1, names the port and
    `--port`, and writes no address file."""
    with socket.socket() as other:
        other.bind(("127.0.0.1", box.port))
        other.listen()
        done = box.up()
        assert done.returncode == 1, said(done)
        assert str(box.port) in said(done) and "--port" in said(done)
        assert not box.address_file.exists()


def test_f0_5_stale_address_file(box: Box) -> None:
    """F0.5: with an address file and nothing answering, `up` starts and says the last
    server did not stop cleanly."""
    box.home.mkdir(mode=0o700)
    stale = free_port()
    box.address_file.write_text(f"http://127.0.0.1:{stale}/api/v1\n", encoding="utf-8")
    done = box.up()
    assert done.returncode == 0, said(done)
    assert "did not stop cleanly" in said(done)
    assert address_of(box).strip() == f"http://127.0.0.1:{box.port}/api/v1"
    assert answers(box.port).status == 200


def test_f0_6_up_registers_the_folder_once(box: Box, lab: Lab) -> None:
    """F0.6: `up` run in a folder with a `poisson.toml` registers it and says so; run there
    again, with the server running and after a `down`, it registers nothing new."""
    project = box.tmp / "cs-returns"
    shutil.copytree(lab.fx.folder / "second", project)
    first = box.up(cwd=project)
    assert first.returncode == 0, said(first)
    assert "cs-returns" in first.stdout
    assert [s["name"] for s in box.api().items("/systems")] == ["cs-returns"]
    pointers = sorted(p.name for p in (box.home / "systems").iterdir())
    assert len(pointers) == 1
    assert box.up(cwd=project).returncode == 0
    assert box.run("down").returncode == 0
    assert box.up(cwd=project).returncode == 0
    assert [s["name"] for s in box.api().items("/systems")] == ["cs-returns"]
    assert sorted(p.name for p in (box.home / "systems").iterdir()) == pointers


def test_f0_6_up_in_a_folder_with_no_setup_registers_nothing(box: Box) -> None:
    """F0.6: a folder that holds no `poisson.toml` is not made a system."""
    assert box.up().returncode == 0
    assert box.api().items("/systems") == []


def test_f0_7_the_link_opens_one_session_and_no_browser_is_launched(box: Box) -> None:
    """F0.7: the printed link's code opens a session once and not again, and `up` starts no
    browser."""
    done = box.up()
    assert done.returncode == 0, said(done)
    link = link_in(done.stdout, box.port)
    first = send("GET", link, {}, None)
    assert first.header("set-cookie"), f"the link opened no session: {first.status}"
    assert send("GET", link, {}, None).header("set-cookie") is None, "the link opened a second session"
    assert not box.browser_log.exists(), f"a browser was launched: {box.browser_log.read_text()}"


def test_f0_8_down_stops_the_server_and_leaves_every_file(loaded: Box) -> None:
    """F0.8: `down` stops the server and removes `service.address`; the token, the install,
    the plans, the jobs and every system's files are left byte for byte."""
    assert loaded.up().returncode == 0
    api = loaded.api()
    made = shared_support.plan(api, loaded.lab.fx)
    assert (loaded.home / "plans" / f"{made['name']}.json").is_file()
    before = digests(loaded.lab.root)
    done = loaded.run("down")
    assert done.returncode == 0, said(done)
    assert answers(loaded.port) is None, "the server still answers"
    assert not loaded.address_file.exists()
    after = digests(loaded.lab.root)
    assert before.pop("home/service.address")
    assert after == before
    for kept in ("home/service.token", "home/install", f"home/plans/{made['name']}.json", "home/jobs/cs-agents-compare-12/job.json",
                 "repo/poisson.toml", "repo/.poisson/lab/registration.json"):
        assert kept in after, kept


def test_f0_9_down_stops_a_running_job_and_keeps_what_finished(loaded: Box) -> None:
    """F0.9: `down` with a job running ends that job `stopped`, `stop_reason` `person`, says
    how many jobs it stopped, and the job's finished conversations are still listed.
    The `slow` comparison is planned after a baseline of its scenario has run (`baseline_for`), so
    it covers only scenarios its baseline ran."""
    assert loaded.up().returncode == 0
    api, fx = loaded.api(), loaded.lab.fx
    shared_support.baseline_for(api, fx, "slow")
    p = shared_support.plan(api, fx, "slow")
    job = shared_support.start(api, p["name"]).must_be(202).json["name"]
    wait(api, job, until=lambda j: j["status"] in shared_support.TERMINAL or (j["progress"]["episodes_done"] or 0) >= 1)
    done = loaded.run("down")
    assert done.returncode == 0, said(done)
    words = re.sub(r"\S*\d+\.\d+\S*|\S*:\d+\S*", " ", said(done))          # addresses and ports are not counts
    assert re.search(r"\b(1|one)\b", words), f"`down` does not say it stopped one job: {said(done)!r}"
    assert answers(loaded.port) is None
    assert loaded.up().returncode == 0
    ended = api.get(f"/jobs/{q(job)}").must_be(200).json
    assert (ended["status"], ended["stop_reason"]) == ("stopped", "person")
    assert ended["progress"]["episodes_done"] >= 1
    runs = [r for r in api.items(f"/systems/{q(fx.system)}/runs") if (r.get("started") or {}).get("plan") == p["name"]]
    assert runs, "the stopped job's run is not listed"
    assert sum(len(api.items(f"/runs/{q(r['name'])}/rows")) for r in runs) >= ended["progress"]["episodes_done"]


def test_f0_10_down_with_nothing_running(box: Box) -> None:
    """F0.10: `down` with nothing running exits 0 and says so."""
    done = box.run("down")
    assert done.returncode == 0, said(done)
    assert "not running" in said(done).lower()


def test_f0_10_down_twice(box: Box) -> None:
    """F0.10: after one `down`, a second finds nothing running, exits 0 and says so."""
    assert box.up().returncode == 0
    assert box.run("down").returncode == 0
    again = box.run("down")
    assert again.returncode == 0 and "not running" in said(again).lower()


STOP_REFUSED = {
    "no token": {"X-Poisson-Client": "cli"},
    "a token that is not the server's": {"X-Poisson-Client": "cli", "Authorization": "Bearer " + "0" * 64},
    "the mcp client word": {"X-Poisson-Client": "mcp", "Authorization": "TOKEN"},
    "the dashboard client word": {"X-Poisson-Client": "dashboard", "Authorization": "TOKEN"},
    "a session cookie alone": {"X-Poisson-Client": "cli", "Cookie": "COOKIE"},
    "a session cookie as the dashboard": {"X-Poisson-Client": "dashboard", "Cookie": "COOKIE", "Origin": "ORIGIN"},
    "a foreign Host": {"X-Poisson-Client": "cli", "Authorization": "TOKEN", "Host": "example.invalid"},
    "the loopback address with another port": {"X-Poisson-Client": "cli", "Authorization": "TOKEN", "Host": "127.0.0.1:1"},
}


@pytest.mark.parametrize("how", sorted(STOP_REFUSED))
def test_f0_11_the_stop_route_stops_nothing_when_wrongly_asked(lab: Lab, how: str) -> None:
    """F0.11: `POST /_server/stop` without the token, with the `mcp` or `dashboard` client
    word, with a session cookie alone, or with a foreign `Host`, is refused and stops nothing."""
    cookie = lab.cookie()
    fill = {"TOKEN": "Bearer " + lab.backend.token, "COOKIE": cookie, "ORIGIN": lab.origin}
    headers = {k: fill.get(v, v) for k, v in STOP_REFUSED[how].items()}
    try:
        status = send("POST", lab.origin + "/_server/stop", {**headers, "X-Poisson-Contract": "1.1"}, b"").status
    except OSError:
        status = 599            # the connection was closed: refused
    assert status >= 400, f"the stop route answered {status} to {how}"
    assert lab.api.get("/health", token=None).status == 200, "the server stopped"
    assert lab.api.get("/systems").status == 200


def test_f0_11_the_stop_route_is_not_a_contract_call(lab: Lab) -> None:
    """F0.11: the stop route is outside `/api/v1`; under it the path is no call."""
    lab.api.post("/_server/stop").must_be_error(404, "not_in_this_version")
    assert not any("_server" in c["path"] for c in lab.api.get("/contract", token=None).must_be(200).json["calls"])


def test_f0_12_foreground_serves_in_the_calling_process_and_stops_on_an_interrupt(box: Box) -> None:
    """F0.12: `up --foreground` serves in the process that was started, and an interrupt stops
    it and removes the address file."""
    child = box.start("up", "--foreground", "--port", str(box.port))
    until(lambda: answers(box.port) is not None or child.poll() is not None)
    assert child.poll() is None, f"`up --foreground` ended at once: {child.communicate()}"
    assert address_of(box).strip() == f"http://127.0.0.1:{box.port}/api/v1"
    child.send_signal(signal.SIGINT)
    try:
        child.wait(15)
    except subprocess.TimeoutExpired:
        pytest.fail("`up --foreground` did not stop on an interrupt")
    assert answers(box.port) is None, "something still serves after the foreground process ended"
    assert not box.address_file.exists()
