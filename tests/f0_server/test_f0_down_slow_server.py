"""`poisson down` and `poisson up` against a server that is there but slow to answer.

A server can be alive and still not answer within the probe's limit: a job is running, or the
machine is loaded. Only a port where nothing listens means the server is gone. A server that does
not answer in time keeps its address file, so a later `poisson down` or `poisson up` still finds
it, and the command says it did not answer in time and what to run next.

A paused process stands in for a slow server: its socket still takes connections, and nothing
answers until it is resumed.
"""

from __future__ import annotations

import os
import re
import signal
import socket
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from conftest import built
from f0_support import Box, Lab, answers, q, said, shared_support, until, wait

SLOW = "did not answer in time"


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
        for child in box.children:
            if child.poll() is None:
                os.kill(child.pid, signal.SIGCONT)
        box.close()


@pytest.fixture
def box(boxes: Any) -> Box:
    return boxes()


@pytest.fixture
def loaded(boxes: Any, labs: Any) -> Box:
    """The contract fixture's home folder, with its plans, its jobs and the stand-in tools,
    served by nothing yet."""
    return boxes(labs(serve=False))


def serve_here(box: Box) -> subprocess.Popen:
    """The server, served by a process the test holds, as a background `up` serves it."""
    child = box.start("up", "--foreground", "--port", str(box.port))
    until(lambda: (answers(box.port) is not None and box.address_file.is_file()) or child.poll() is not None)
    assert child.poll() is None, f"`up --foreground` ended at once: {child.communicate()}"
    return child


def family(pid: int) -> list[int]:
    """A process and every process under it, parents first."""
    found = subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True, check=False).stdout.split()
    return [pid] + [p for child in found for p in family(int(child))]


def pause(child: subprocess.Popen) -> list[int]:
    """Pause the server and every process it started. A job's Prove runs in a process of its
    own, which would go on with the sweep while the server is paused and could finish it before
    the server answers again."""
    paused = family(child.pid)
    for pid in paused:
        os.kill(pid, signal.SIGSTOP)
    return paused


def resume(paused: list[int]) -> None:
    for pid in reversed(paused):
        try:
            os.kill(pid, signal.SIGCONT)
        except ProcessLookupError:
            pass


def held_but_slow(done: subprocess.CompletedProcess, command: str) -> None:
    """What a command says of a server that is there and did not answer in time: no claim that
    it is not running, the plain reason, and what to run next."""
    text = said(done)
    assert done.returncode == 1, text
    assert "not running" not in text.lower(), text
    assert "did not stop cleanly" not in text, text
    assert SLOW in done.stderr, text
    assert f"poisson {command}" in done.stderr and "poisson doctor" in done.stderr, text


def test_down_keeps_the_address_of_a_port_that_takes_a_call_and_never_answers(box: Box) -> None:
    """The home's lock is held, as its server holds it, and the server's port gives no answer:
    `down` keeps the address file and says the server did not answer in time, never that it is
    not running."""
    fcntl = pytest.importorskip("fcntl", reason="the home's lock is a file lock, which this platform does not have")
    box.home.mkdir(mode=0o700)
    (box.home / "service.token").write_text("a" * 64 + "\n", encoding="utf-8")
    line = f"http://127.0.0.1:{box.port}/api/v1\n"
    box.address_file.write_text(line, encoding="utf-8")
    with socket.socket() as held, open(box.home / "check.lock", "a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        held.bind(("127.0.0.1", box.port))
        held.listen()
        done = box.run("down")
    held_but_slow(done, "down")
    assert box.address_file.read_text(encoding="utf-8") == line


def test_down_removes_the_address_of_a_port_where_nothing_listens(box: Box) -> None:
    """Nothing listens at the address the file names: the server is gone, and `down` removes the
    file and says it is not running, exit 0."""
    box.home.mkdir(mode=0o700)
    (box.home / "service.token").write_text("a" * 64 + "\n", encoding="utf-8")
    box.address_file.write_text(f"http://127.0.0.1:{box.port}/api/v1\n", encoding="utf-8")
    done = box.run("down")
    assert done.returncode == 0, said(done)
    assert "not running" in said(done).lower()
    assert not box.address_file.exists()


def test_down_against_a_paused_server_keeps_it_and_stops_it_once_it_answers(box: Box) -> None:
    """A server that does not answer in time is left as it is, address file and all; once it
    answers, `down` stops it and removes the file."""
    child = serve_here(box)
    line = box.address_file.read_text(encoding="utf-8")
    paused = pause(child)
    try:
        done = box.run("down")
    finally:
        resume(paused)
    held_but_slow(done, "down")
    assert box.address_file.read_text(encoding="utf-8") == line
    assert child.poll() is None, "the server ended while it was paused"
    assert answers(box.port) is not None
    again = box.run("down")
    assert again.returncode == 0, said(again)
    assert "stopped" in again.stdout
    assert answers(box.port) is None
    assert not box.address_file.exists()
    child.wait(15)


def test_f0_9_down_against_a_slow_server_with_a_job_running(loaded: Box) -> None:
    """F0.9 with the server slow: `down` that gets no answer in time leaves the server and its
    job running; once the server answers, `down` ends the job `stopped`, `stop_reason` `person`,
    says it stopped one job, and the job's finished conversations are still listed."""
    child = serve_here(loaded)
    api, fx = loaded.api(), loaded.lab.fx
    shared_support.baseline_for(api, fx, "slow")
    p = shared_support.plan(api, fx, "slow")
    job = shared_support.start(api, p["name"]).must_be(202).json["name"]
    wait(api, job, until=lambda j: j["status"] in shared_support.TERMINAL or (j["progress"]["episodes_done"] or 0) >= 1)
    paused = pause(child)
    assert len(paused) > 1, "the job's Prove was not found under the server, so it was not paused"
    try:
        slow = loaded.run("down")
    finally:
        resume(paused)
    held_but_slow(slow, "down")
    assert loaded.address_file.is_file()
    assert api.get(f"/jobs/{q(job)}").must_be(200).json["status"] not in ("stopped", "failed")
    done = loaded.run("down")
    assert done.returncode == 0, said(done)
    words = re.sub(r"\S*\d+\.\d+\S*|\S*:\d+\S*", " ", said(done))          # addresses and ports are not counts
    assert re.search(r"\b(1|one)\b", words), f"`down` does not say it stopped one job: {said(done)!r}"
    assert answers(loaded.port) is None
    child.wait(15)
    assert loaded.up().returncode == 0
    ended = api.get(f"/jobs/{q(job)}").must_be(200).json
    assert (ended["status"], ended["stop_reason"]) == ("stopped", "person")
    assert ended["progress"]["episodes_done"] >= 1
    runs = [r for r in api.items(f"/systems/{q(fx.system)}/runs") if (r.get("started") or {}).get("plan") == p["name"]]
    assert runs, "the stopped job's run is not listed"
    assert sum(len(api.items(f"/runs/{q(r['name'])}/rows")) for r in runs) >= ended["progress"]["episodes_done"]


def test_up_against_a_paused_server_keeps_it_and_finds_it_once_it_answers(box: Box) -> None:
    """`up` that gets no answer in time from the server its address file names starts no second
    server and keeps the file; once that server answers, `up` finds it running."""
    child = serve_here(box)
    line = box.address_file.read_text(encoding="utf-8")
    started = answers(box.port).json["started_at"]
    paused = pause(child)
    try:
        done = box.up()
    finally:
        resume(paused)
    held_but_slow(done, "up")
    assert box.address_file.read_text(encoding="utf-8") == line
    again = box.up()
    assert again.returncode == 0, said(again)
    assert answers(box.port).json["started_at"] == started
    assert box.address_file.read_text(encoding="utf-8") == line
