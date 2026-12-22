"""One server for a home, whichever command starts it.

A check that finds no server serves the home in its own process for as long as it runs, and
`poisson up` serves it until it is stopped. Both take the home's one lock for as long as they
serve, so the second to come is refused or joins the first, and two workers never write one
store. The lock is the operating system's: it is gone the moment its process is, however it ends.

Each test runs the commands as child processes on a home folder of its own.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Iterator

import pytest

fcntl = pytest.importorskip("fcntl", reason="the home's lock is a file lock, which this platform does not have")

ALREADY = "poisson up: another server already serves this home, most likely a check that is still running. nothing was started."
#: A check that serves the home in its own process until its standard input closes. It prints
#: the address it asks, and whether it serves that address itself.
CHECK = """
import sys
from poisson_labs.github import _lab
lab = _lab.connect()
print(lab.lab.port, "serves" if lab.running is not None else "joined", flush=True)
sys.stdin.read()
lab.close()
"""


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _listens(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1.0)
        return probe.connect_ex(("127.0.0.1", port)) == 0


class Home:
    """A home folder of the test's own, and the commands run on it."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.env = {**os.environ, "POISSON_LAB_HOME": str(folder)}
        self.env.pop("POISSON_LAB_TEST_PORT", None)
        self.checks: list[subprocess.Popen[str]] = []

    def check(self) -> subprocess.Popen[str]:
        child = subprocess.Popen([sys.executable, "-c", CHECK], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
        self.checks.append(child)
        return child

    @staticmethod
    def said(check: subprocess.Popen[str], seconds: float = 30.0) -> tuple[int, str]:
        """The line a check prints once it has a server to ask: its port, and `serves` or `joined`."""
        got: list[str] = []
        reader = threading.Thread(target=lambda: got.append(check.stdout.readline()), daemon=True)  # type: ignore[union-attr]
        reader.start()
        reader.join(seconds)
        assert got and got[0].strip(), "the check found no server to ask in time"
        port, how = got[0].split()
        return int(port), how

    def poisson(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-m", "poisson_labs", *args], env=self.env, cwd=str(self.folder), stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=90)

    @property
    def address(self) -> str | None:
        try:
            return (self.folder / "service.address").read_text(encoding="utf-8").strip()
        except OSError:
            return None

    def close(self) -> None:
        self.poisson("down")
        for check in self.checks:
            if check.poll() is None:
                check.kill()
            check.wait(20)
            for stream in (check.stdin, check.stdout, check.stderr):
                if stream is not None:
                    stream.close()


@pytest.fixture
def home(tmp_path: Path) -> Iterator[Home]:
    folder = tmp_path / "home"
    folder.mkdir(mode=0o700)
    made = Home(folder)
    yield made
    made.close()


def test_poisson_up_is_refused_while_a_check_serves_the_home(home: Home) -> None:
    """A check serves the home. `poisson up` starts no second server: it says so in one line,
    ends with an error, writes no address and listens on no port. The check's server is still
    the one that answers."""
    check = home.check()
    port, how = home.said(check)
    assert how == "serves"
    wanted = _free_port()
    up = home.poisson("up", "--port", str(wanted))
    assert up.returncode == 1, (up.stdout, up.stderr)
    assert up.stderr.strip().splitlines() == [ALREADY] and up.stdout == ""
    assert home.address is None, "poisson up wrote an address beside the check's server"
    assert not _listens(wanted), "a second server was started on the same home"
    assert _listens(port) and check.poll() is None


def test_poisson_up_in_the_foreground_is_refused_the_same_way(home: Home) -> None:
    """`poisson up --foreground`, which serves in its own process, is refused with the same line."""
    home.said(home.check())
    wanted = _free_port()
    up = home.poisson("up", "--foreground", "--port", str(wanted))
    assert up.returncode == 1, (up.stdout, up.stderr)
    assert up.stderr.strip().splitlines() == [ALREADY]
    assert home.address is None and not _listens(wanted)
    # Started by a background `poisson up`, it ends with a code of its own and leaves the line
    # to the command that started it, which the person reads.
    home.env["POISSON_LAB_BACKGROUND"] = "1"
    quiet = home.poisson("up", "--foreground", "--port", str(wanted))
    assert (quiet.returncode, quiet.stdout, quiet.stderr) == (3, "", "")
    assert home.address is None and not _listens(wanted)


def test_poisson_up_starts_once_the_check_has_ended(home: Home) -> None:
    """When the check ends, the home is free again: `poisson up` starts its server."""
    check = home.check()
    home.said(check)
    assert home.poisson("up", "--port", str(_free_port())).returncode == 1
    check.stdin.close()  # type: ignore[union-attr]
    assert check.wait(30) == 0
    wanted = _free_port()
    up = home.poisson("up", "--port", str(wanted))
    assert up.returncode == 0, up.stderr
    assert home.address == f"http://127.0.0.1:{wanted}/api/v1" and _listens(wanted)


def test_a_check_that_is_killed_leaves_nothing_in_the_way(home: Home) -> None:
    """A check killed outright cleans nothing up. The lock file is still in the home, and it
    holds nobody back: `poisson up` starts at once, and so does the next check after it stops."""
    check = home.check()
    home.said(check)
    check.send_signal(signal.SIGKILL)
    check.wait(20)
    assert (home.folder / "check.lock").is_file()
    wanted = _free_port()
    up = home.poisson("up", "--port", str(wanted))
    assert up.returncode == 0, up.stderr
    assert home.address == f"http://127.0.0.1:{wanted}/api/v1" and _listens(wanted)
    assert home.poisson("down").returncode == 0
    assert home.said(home.check())[1] == "serves"


def test_a_server_that_is_killed_leaves_nothing_in_the_way(home: Home) -> None:
    """The same for `poisson up`'s own server, killed outright: the next check serves the home."""
    wanted = _free_port()
    serving = subprocess.Popen([sys.executable, "-m", "poisson_labs", "up", "--foreground", "--port", str(wanted)], env=home.env,
                               cwd=str(home.folder), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 30
        while home.address is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert home.address is not None, "the server did not start"
        serving.send_signal(signal.SIGKILL)
        serving.wait(20)
        (home.folder / "service.address").unlink()          # what it left behind names no server
        assert home.said(home.check())[1] == "serves"
    finally:
        if serving.poll() is None:
            serving.kill()
            serving.wait(20)


def test_a_check_joins_the_server_poisson_up_started(home: Home) -> None:
    """`poisson up` serves the home. A check asks that server and serves none of its own."""
    wanted = _free_port()
    assert home.poisson("up", "--port", str(wanted)).returncode == 0
    port, how = home.said(home.check())
    assert (port, how) == (wanted, "joined")


def test_poisson_up_holds_the_homes_lock_for_as_long_as_it_serves(home: Home) -> None:
    """While `poisson up`'s server runs, the home's lock is held, so nothing else can take the
    home; after `poisson down` it is free."""
    assert home.poisson("up", "--port", str(_free_port())).returncode == 0
    with open(home.folder / "check.lock", "a+b") as handle:
        with pytest.raises(BlockingIOError):
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert home.poisson("down").returncode == 0
    deadline = time.monotonic() + 20
    while True:
        with open(home.folder / "check.lock", "a+b") as handle:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                assert time.monotonic() < deadline, "the lock was still held after the server stopped"
        time.sleep(0.1)


def test_a_check_waiting_for_the_home_joins_the_server_that_takes_it(home: Home, monkeypatch: pytest.MonkeyPatch) -> None:
    """A check finds the home's lock held and no address yet: a server is on its way up. When
    that server's address answers, the waiting check asks it, and does not wait for the lock."""
    import importlib
    from datetime import UTC, datetime

    lab = importlib.import_module("poisson_labs.github._lab")
    server = importlib.import_module("poisson_labs.server")
    files = importlib.import_module("poisson_labs.server._files")
    monkeypatch.setenv("POISSON_LAB_HOME", str(home.folder))
    with open(home.folder / "check.lock", "a+b") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)          # a server is starting, and holds the home
        running = server.serve(home=home.folder, port=0, clock=lambda: datetime.now(UTC))
        try:
            got: list[Any] = []
            waiting = threading.Thread(target=lambda: got.append(lab.connect()), daemon=True)
            waiting.start()
            waiting.join(1.5)
            assert waiting.is_alive(), "the check did not wait while the home was held"
            port = int(str(running.address).rsplit(":", 1)[1].split("/")[0])
            files.write_address(home.folder, port)                           # the server says where it answers
            waiting.join(20)
            assert not waiting.is_alive(), "the check still waits for the lock, though a server answers"
            assert got[0].running is None and got[0].lab.port == port
        finally:
            running.close()
            (home.folder / "service.address").unlink(missing_ok=True)
