"""The local server answers before it goes, and an interrupt always reaches it.

`poisson down` asks the server to stop and reads its answer, which says how many jobs were
stopped. The server sends that answer first and closes after it, so a slow machine cannot end the
process with the answer unsent.

`poisson up --foreground` asks its own server for the link it prints. An interrupt that comes
while an answer to one of those calls is thrown away would be dropped if it were raised: Python
closes a discarded answer from code that ignores every error raised there. So an interrupt is
noted, as a request to end is, and the server stops.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Iterator

import pytest

#: Loaded by every Python the test starts. The answer to the stop call is held back, as a busy
#: machine holds it, when `SR_LATE_ANSWER` is set. With `SR_INTERRUPT` set, the process
#: interrupts itself once, at the moment an answer it has read is thrown away.
SITE = '''
import http.client, http.server, os, signal, threading, time

if os.environ.get("SR_LATE_ANSWER"):
    ends = http.server.BaseHTTPRequestHandler.end_headers

    def late(self):
        if self.path == "/_server/stop":
            time.sleep(1.5)
        ends(self)

    http.server.BaseHTTPRequestHandler.end_headers = late

if os.environ.get("SR_INTERRUPT"):
    closes, mark = http.client.HTTPResponse.close, os.environ["SR_INTERRUPT"]

    def close(self):
        if threading.current_thread() is threading.main_thread() and not os.path.exists(mark):
            open(mark, "w").close()
            signal.raise_signal(signal.SIGINT)
        closes(self)

    http.client.HTTPResponse.close = close
'''


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def listens(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1.0)
        return probe.connect_ex(("127.0.0.1", port)) == 0


class Home:
    def __init__(self, folder: Path) -> None:
        self.lab, site = folder / "lab", folder / "site"
        self.lab.mkdir(parents=True, mode=0o700)
        site.mkdir()
        (site / "sitecustomize.py").write_text(SITE, encoding="utf-8")
        self.address = self.lab / "service.address"
        self.env = {**os.environ, "POISSON_LAB_HOME": str(self.lab), "HOME": str(folder),
                    "PYTHONPATH": os.pathsep.join([str(site), os.environ.get("PYTHONPATH", "")])}
        self.children: list[subprocess.Popen[str]] = []

    def poisson(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-m", "poisson_labs", *args], env={**self.env, **env}, cwd=str(self.lab),
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90)

    def serve(self, port: int, **env: str) -> subprocess.Popen[str]:
        """`up --foreground`, with the interrupt signal as a terminal gives it."""
        child = subprocess.Popen([sys.executable, "-m", "poisson_labs", "up", "--foreground", "--port", str(port)],
                                 env={**self.env, **env}, cwd=str(self.lab), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True,
                                 preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler))
        self.children.append(child)
        return child

    def close(self) -> None:
        for child in self.children:
            if child.poll() is None:
                child.kill()
            child.communicate()
        self.poisson("down")


@pytest.fixture
def home(tmp_path: Path) -> Iterator[Home]:
    made = Home(tmp_path)
    yield made
    made.close()


def test_down_reads_that_the_server_stopped_however_late_the_answer_is_sent(home: Home) -> None:
    port = free_port()
    up = home.poisson("up", "--port", str(port), SR_LATE_ANSWER="1")
    assert up.returncode == 0, up.stderr
    down = home.poisson("down")
    assert down.returncode == 0, down.stderr
    assert "the local server is stopped" in down.stdout and "not running" not in down.stdout, down.stdout
    assert not listens(port) and not home.address.exists()


def test_the_server_still_stops_when_whoever_asked_has_gone(home: Home) -> None:
    """The answer to the stop call cannot be sent: the caller closed the connection. The server
    stops all the same."""
    port = free_port()
    child = home.serve(port, SR_LATE_ANSWER="1")
    deadline = time.monotonic() + 30
    while not home.address.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    token = (home.lab / "service.token").read_text(encoding="utf-8").strip()
    with socket.create_connection(("127.0.0.1", port), timeout=5) as caller:
        caller.sendall(f"POST /_server/stop HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {token}\r\n"
                       "X-Poisson-Client: cli\r\nContent-Length: 0\r\n\r\n".encode())
    assert child.wait(20) == 0
    assert not listens(port)


def test_an_interrupt_while_an_answer_is_thrown_away_stops_the_foreground_server(home: Home, tmp_path: Path) -> None:
    mark, port = tmp_path / "interrupted", free_port()
    child = home.serve(port, SR_INTERRUPT=str(mark))
    try:
        code = child.wait(30)
    except subprocess.TimeoutExpired:
        assert mark.exists(), "no interrupt was sent"
        pytest.fail("the interrupt was lost, and the server goes on serving")
    assert mark.exists(), "no interrupt was sent"
    assert code == 0, child.stderr.read()  # type: ignore[union-attr]
    assert not listens(port) and not home.address.exists()


def test_a_server_started_with_the_interrupt_ignored_goes_on_ignoring_it(home: Home) -> None:
    """A script that starts the server with `&` starts it with the interrupt signal ignored, so
    a Ctrl-C meant for another program does not stop it."""
    port = free_port()
    child = subprocess.Popen([sys.executable, "-m", "poisson_labs", "up", "--foreground", "--port", str(port)], env=home.env,
                             cwd=str(home.lab), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_IGN))
    home.children.append(child)
    while "stop it with" not in (line := child.stdout.readline()):  # type: ignore[union-attr]
        assert line, "the server ended as it started"
    child.send_signal(signal.SIGINT)
    time.sleep(1)
    assert child.poll() is None and listens(port)
    assert home.poisson("down").returncode == 0
    assert child.wait(20) == 0
