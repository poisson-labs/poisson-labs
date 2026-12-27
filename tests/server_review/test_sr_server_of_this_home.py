"""Every command finds out whether the lab's server for its own home is there before it says or
sends anything.

The home's `service.address` can outlive the server that wrote it: a server killed outright
removes nothing, and another program may hold its port by the time a command next looks. So a
command asks the port who it is first, with no token, and takes only the lab's own health
document, from a server that was running when the address was written, for this home's server.
`poisson up` and `poisson down` ask the home's lock as well: with nobody holding it, no server of
this home is running, whatever answers at the old port.

A `poisson up` that gives up ends the server it started, and the port it takes is free on both
loopback addresses, since the browser is sent to `localhost`.
"""

from __future__ import annotations

import http.server
import json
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

TOKEN = "c" * 64
INSTALL = "ins_" + "0" * 26
NOT_RUNNING = "the local server is not running"


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def listens(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1.0)
        return probe.connect_ex(("127.0.0.1", port)) == 0


class Program:
    """Another program on a port of this machine: it answers every call the one way it was told,
    and writes down each call's method, path and headers."""

    def __init__(self, status: int = 200, body: bytes = b"<html>ok</html>", kind: str = "text/html", family: int = socket.AF_INET,
                 port: int = 0) -> None:
        self.seen: list[tuple[str, str, dict[str, str]]] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _answer(self) -> None:
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                outer.seen.append((self.command, self.path, dict(self.headers.items())))
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PUT = do_HEAD = _answer  # noqa: N815

            def log_message(self, *args: Any) -> None:
                pass

        class Server(http.server.ThreadingHTTPServer):
            address_family = family
            daemon_threads = True

            def server_bind(self) -> None:
                if family == socket.AF_INET6:
                    self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                super().server_bind()

        self.http = Server(("::1" if family == socket.AF_INET6 else "127.0.0.1", port), Handler)
        self.port = int(self.http.server_address[1])
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def given(self) -> str:
        return json.dumps(self.seen)

    def close(self) -> None:
        self.http.shutdown()
        self.http.server_close()


def health(started: str) -> bytes:
    return json.dumps({"schema": "poisson.api.health/1", "ok": True, "started_at": started}).encode()


class Home:
    """A home folder of the test's own, and the commands run on it."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(mode=0o700)
        self.env = {**os.environ, "POISSON_LAB_HOME": str(folder), "HOME": str(folder.parent)}
        self.env.pop("POISSON_LAB_TEST_PORT", None)
        self.ports: list[int] = []

    def left(self, port: int, token: str = TOKEN) -> None:
        """What a server that was killed leaves: its address, its token and the install's id."""
        (self.folder / "service.token").write_text(token + "\n", encoding="utf-8")
        (self.folder / "install").write_text(INSTALL + "\n", encoding="utf-8")
        (self.folder / "service.address").write_text(f"http://127.0.0.1:{port}/api/v1\n", encoding="utf-8")

    def poisson(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-m", "poisson_labs", *args], env={**self.env, **env}, cwd=str(self.folder),
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90)

    def python(self, code: str, **env: str) -> str:
        done = subprocess.run([sys.executable, "-c", code], env={**self.env, **env}, cwd=str(self.folder), stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=90)
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    @property
    def address(self) -> str | None:
        try:
            return (self.folder / "service.address").read_text(encoding="utf-8").strip()
        except OSError:
            return None

    def close(self) -> None:
        self.poisson("down")


@pytest.fixture
def homes(tmp_path: Path) -> Iterator[Any]:
    made: list[Home] = []

    def make() -> Home:
        made.append(Home(tmp_path / f"home{len(made)}"))
        return made[-1]

    yield make
    for home in made:
        home.close()


@pytest.fixture
def home(homes: Any) -> Home:
    return homes()


@pytest.fixture
def programs() -> Iterator[Any]:
    made: list[Program] = []

    def make(**how: Any) -> Program:
        made.append(Program(**how))
        return made[-1]

    yield make
    for one in made:
        one.close()


# ---- the token goes to the lab's server for this home, and to nothing else

FIND = "from poisson_labs.server import client\nprint(client.find('cli') is not None)"
RUNNING = "from poisson_labs import client\nprint(client.running('mcp') is not None)"

OTHERS = {
    "a page": {},
    "json": {"body": b'{"status": "ok"}', "kind": "application/json"},
    "json that says ok": {"body": b'{"ok": true}', "kind": "application/json"},
    "not found": {"status": 404},
    "a server of the lab that started later, for another home": {"body": health("2099-01-01T00:00:00Z"), "kind": "application/json"},
    "a server of the lab that cannot serve": {"body": health("2026-01-01T00:00:00Z").replace(b"true", b"false"), "kind": "application/json"},
}


@pytest.mark.parametrize("ask", [FIND, RUNNING], ids=["the commands", "the chat and the read tools"])
@pytest.mark.parametrize("what", OTHERS)
def test_another_program_on_the_old_port_is_not_the_server_and_gets_no_token(home: Home, programs: Any, ask: str, what: str) -> None:
    other = programs(**OTHERS[what])
    home.left(other.port)
    assert home.python(ask) == "False", f"{what} was taken for the lab's server"
    assert other.seen, "the port was not asked"
    assert TOKEN not in other.given() and "Authorization" not in other.given(), other.seen


@pytest.mark.parametrize("ask", [FIND, RUNNING], ids=["the commands", "the chat and the read tools"])
def test_the_homes_own_server_is_found(home: Home, ask: str) -> None:
    assert home.poisson("up", "--port", str(free_port())).returncode == 0
    assert home.python(ask) == "True"


def test_the_health_call_carries_no_token_from_either_client(home: Home, programs: Any) -> None:
    """Whoever makes it, and whenever: the call that asks who is there never says who is asking."""
    other = programs(body=health("2026-01-01T00:00:00Z"), kind="application/json")
    home.left(other.port)
    assert home.python("from poisson_labs.server import client\nlab = client.find('cli')\nlab.get('/health')\nprint(lab.get('/systems').status)") == "200"
    assert home.python("from poisson_labs import client\napi = client.running('chat')\napi.get('/health')\nprint(api.get('/systems').status)") == "200"
    carried = {path: "Authorization" in headers for _, path, headers in other.seen}
    assert carried == {"/api/v1/health": False, "/api/v1/systems": True}


def test_an_address_file_is_stamped_by_this_machines_clock(home: Home) -> None:
    """A home on a shared disk has its files stamped by the disk's own clock. The address is
    stamped by the clock the server reads, so the two times can be compared."""
    from poisson_labs.server import _files as files

    before = time.time()
    files.write_address(home.folder, 7878)
    stamped = (home.folder / "service.address").stat().st_mtime
    assert before - 0.01 <= stamped <= time.time() + 0.01


# ---- up and down, with an address left behind

def test_up_starts_on_its_port_with_a_silent_program_on_the_old_one(home: Home) -> None:
    """Something takes the call on the old port and never answers. No server of this home is
    running, so `up` starts one on the port it was given, and says the last did not stop cleanly."""
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        home.left(silent.getsockname()[1])
        wanted = free_port()
        done = home.poisson("up", "--port", str(wanted))
    assert done.returncode == 0, done.stderr
    assert "did not stop cleanly" in done.stdout and "did not answer in time" not in done.stderr
    assert home.address == f"http://127.0.0.1:{wanted}/api/v1" and listens(wanted)


def test_down_clears_the_address_with_a_silent_program_on_the_old_port(home: Home) -> None:
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        home.left(silent.getsockname()[1])
        done = home.poisson("down")
        assert done.returncode == 0 and NOT_RUNNING in done.stdout, (done.stdout, done.stderr)
        assert home.address is None
        assert silent.fileno() != -1 and listens(silent.getsockname()[1]), "the other program was stopped"


@pytest.mark.parametrize("what", OTHERS)
def test_down_clears_the_address_and_asks_another_program_to_stop_nothing(home: Home, programs: Any, what: str) -> None:
    other = programs(**OTHERS[what])
    home.left(other.port)
    done = home.poisson("down")
    assert done.returncode == 0 and NOT_RUNNING in done.stdout, (done.stdout, done.stderr)
    assert home.address is None
    assert not [one for one in other.seen if one[0] != "GET"] and TOKEN not in other.given(), other.seen


def test_another_homes_server_on_the_old_port_is_left_alone(homes: Any) -> None:
    """Two homes on one machine. The first's server was killed, and the second's took its port.
    `up` for the first starts its own server on the port it was given; `down` for the first stops
    that one and not the other's."""
    first, second = homes(), homes()
    port = free_port()
    first.left(port)
    old = time.time() - 3600
    os.utime(first.folder / "service.address", (old, old))
    assert second.poisson("up", "--port", str(port)).returncode == 0
    quiet = first.poisson("down")
    assert quiet.returncode == 0 and NOT_RUNNING in quiet.stdout, (quiet.stdout, quiet.stderr)
    assert listens(port) and second.address is not None, "the other home's server was stopped"
    first.left(port)
    os.utime(first.folder / "service.address", (old, old))
    wanted = free_port()
    done = first.poisson("up", "--port", str(wanted))
    assert done.returncode == 0, done.stderr
    assert first.address == f"http://127.0.0.1:{wanted}/api/v1" and listens(wanted) and listens(port)
    assert first.poisson("down").returncode == 0
    assert not listens(wanted) and listens(port)


def test_doctor_says_another_homes_server_is_another_program(homes: Any) -> None:
    """The first's server was killed, and the second's took its port. `doctor` for the first says
    another program answers there, in words and as JSON, and for the second that its own server
    runs. Doctor changes neither. Its exit code is of the whole install, and is not read here."""
    first, second = homes(), homes()
    port = free_port()
    first.left(port)
    old = time.time() - 3600
    os.utime(first.folder / "service.address", (old, old))
    assert second.poisson("up", "--port", str(port)).returncode == 0

    said = first.poisson("doctor")
    assert f"another program answers at localhost:{port} · poisson up --port N" in said.stdout, said.stdout
    assert "running at" not in said.stdout
    server = json.loads(first.poisson("doctor", "--json").stdout)["server"]
    assert server == {"state": "other_program", "address": f"http://127.0.0.1:{port}/api/v1", "started_at": None, "contract": None, "version": None}

    assert f"running at localhost:{port}" in second.poisson("doctor").stdout
    server = json.loads(second.poisson("doctor", "--json").stdout)["server"]
    assert server["state"] == "running" and server["started_at"]
    assert first.address == second.address == f"http://127.0.0.1:{port}/api/v1" and listens(port)


@pytest.mark.parametrize("what", OTHERS)
def test_doctor_takes_no_other_program_for_the_server_and_gives_it_no_token(home: Home, programs: Any, what: str) -> None:
    other = programs(**OTHERS[what])
    home.left(other.port)
    assert json.loads(home.poisson("doctor", "--json").stdout)["server"]["state"] == "other_program"
    assert [path for _, path, _ in other.seen] == ["/api/v1/health"] and TOKEN not in other.given()


@pytest.mark.parametrize("locks", [False, True], ids=["0.1.2, which takes no lock", "0.1.3, which takes the lock"])
def test_a_server_an_earlier_version_started_is_still_this_homes(home: Home, locks: bool) -> None:
    """An upgrade leaves the server that was running as it was. The address it wrote keeps the
    time its disk gave it, and before 0.1.3 no lock was taken. `up` finds that server and starts
    no second, `doctor` and the other commands find it, and `down` stops it."""
    code = ("import sys, threading\nfrom datetime import UTC, datetime\nfrom pathlib import Path\nfrom poisson_labs import server\n"
            "from poisson_labs.server import _files as files\n"
            "home = Path(sys.argv[1])\nheld = files.take_home(home) if sys.argv[2] == 'True' else None\n"
            "running = server.serve(home=home, port=0, clock=lambda: datetime.now(UTC))\n"
            "files.write_atomic(home / 'service.address', f'http://127.0.0.1:{running.port}/api/v1\\n'.encode(), mode=0o600)\n"
            "print(running.port, flush=True)\nrunning.stopped.wait(60)\n")
    older = subprocess.Popen([sys.executable, "-c", code, str(home.folder), str(locks)], env=home.env, stdout=subprocess.PIPE, text=True)
    try:
        port = int(older.stdout.readline())  # type: ignore[union-attr]
        up = home.poisson("up", "--port", str(free_port()))
        assert up.returncode == 0 and f"http://127.0.0.1:{port}/api/v1" in up.stdout, (up.stdout, up.stderr)
        assert f"running at localhost:{port}" in home.poisson("doctor").stdout
        assert home.python(FIND) == home.python(RUNNING) == "True"
        down = home.poisson("down")
        assert down.returncode == 0 and "is stopped" in down.stdout, (down.stdout, down.stderr)
        assert older.wait(20) == 0 and home.address is None
    finally:
        if older.poll() is None:
            older.kill()
            older.wait(20)
        older.stdout.close()  # type: ignore[union-attr]


def test_a_server_of_this_home_that_is_slow_is_still_waited_for(home: Home) -> None:
    """The lock is held and the port takes the call without answering: that is this home's server,
    busy. Neither command treats it as gone."""
    with socket.socket() as slow, open(home.folder / "check.lock", "a+b") as held:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        slow.bind(("127.0.0.1", 0))
        slow.listen()
        home.left(slow.getsockname()[1])
        kept = home.address
        for command in (["up", "--port", str(free_port())], ["down"]):
            done = home.poisson(*command)
            assert done.returncode == 1 and "did not answer in time" in done.stderr, (done.stdout, done.stderr)
            assert home.address == kept


# ---- starting

def test_an_up_that_gives_up_ends_the_server_it_started(home: Home) -> None:
    """The server is still starting when `up` stops waiting for it. Nothing `up` started is left:
    no process, no address and nobody holding the home."""
    wanted, mark = free_port(), home.folder / "child.pid"
    slow = home.folder.parent / "slow"
    slow.mkdir()
    # The background server sleeps before it serves, and `up` waits one second for it.
    (slow / "sitecustomize.py").write_text(
        "import os, sys, time\n"
        "if os.environ.get('POISSON_LAB_BACKGROUND') == '1':\n"
        f"    open({str(mark)!r}, 'w').write(str(os.getpid()))\n"
        "    time.sleep(6)\n", encoding="utf-8")
    code = ("import sys\nfrom poisson_labs.server import command\ncommand.START_SECONDS = 1.0\n"
            f"sys.exit(command.up({wanted}, False))\n")
    env = {**home.env, "PYTHONPATH": os.pathsep.join([str(slow), home.env.get("PYTHONPATH", "")])}
    done = subprocess.run([sys.executable, "-c", code], env=env, cwd=str(home.folder), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "did not answer in time" in done.stderr, (done.stdout, done.stderr)
    pid = int(mark.read_text())
    try:
        time.sleep(8)               # long enough for the one it started to have come up
        assert not listens(wanted), "the server came up after the command said it had not"
        assert home.address is None
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
    finally:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _six() -> bool:
    try:
        with socket.socket(socket.AF_INET6) as probe:
            probe.bind(("::1", 0))
        return True
    except OSError:
        return False


six = pytest.mark.skipif(not _six(), reason="this machine has no IPv6 loopback address")


@six
def test_a_port_another_program_holds_on_the_other_loopback_address_is_taken(home: Home, programs: Any) -> None:
    """A browser sent to `localhost` may try `::1` first, so a port is free only when it is free
    on both addresses."""
    other = programs(family=socket.AF_INET6)
    done = home.poisson("up", "--port", str(other.port))
    assert done.returncode == 1 and f"port {other.port} is taken" in done.stderr and "--port" in done.stderr, (done.stdout, done.stderr)
    assert home.address is None and not listens(other.port)
    assert "code=" not in other.given()


@six
def test_up_in_the_foreground_finds_the_other_address_taken_too(home: Home, programs: Any) -> None:
    other = programs(family=socket.AF_INET6)
    child = subprocess.Popen([sys.executable, "-m", "poisson_labs", "up", "--foreground", "--port", str(other.port)], env=home.env,
                             cwd=str(home.folder), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        out, err = child.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        child.kill()
        out, err = child.communicate()
        pytest.fail(f"it serves on a port another program holds on the other loopback address: {out}")
    assert child.returncode == 1 and f"port {other.port} is taken" in err, (out, err)


@six
def test_the_free_port_is_free_on_both_addresses(home: Home, programs: Any) -> None:
    """The port `poisson demo` moves to: taken on either address, another is given."""
    other = programs(family=socket.AF_INET6)
    ask = "from poisson_labs.server import client\nprint(*client.a_free_port())"
    wanted, free = home.python(ask, POISSON_LAB_TEST_PORT=str(other.port)).split()
    assert int(wanted) == other.port and free != "None" and int(free) != other.port
    unused = free_port()
    assert home.python(ask, POISSON_LAB_TEST_PORT=str(unused)).split() == [str(unused), "None"]


def test_a_free_port_is_not_one_taken_on_the_other_address(monkeypatch: pytest.MonkeyPatch) -> None:
    """The system gives a port that is free on `127.0.0.1`; one another program holds on `::1` is
    passed over for the next."""
    from poisson_labs.server import _probe as probe, client

    asked: list[int] = []

    def listening(port: int, **_: Any) -> bool:
        asked.append(port)
        return len(asked) <= 3      # the usual port, and the first two the system gives

    monkeypatch.setattr(probe, "listening", listening)
    wanted, free = client.a_free_port()
    assert free is not None and free == asked[-1] and len(asked) == 4 and free != wanted


def test_a_home_with_no_file_lock_is_served_as_it_was(home: Home) -> None:
    """Where the platform has no file lock, `up` and `down` go by the address alone."""
    port = free_port()
    code = ("import sys\nfrom poisson_labs.server import _files as files, command\nfiles.take_home = lambda home: None\n"
            "sys.exit(command.up({port}, False) if sys.argv[1] == 'up' else command.down())\n").format(port=port)

    def run(word: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-c", code, word], env=home.env, cwd=str(home.folder), stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=60)

    assert run("up").returncode == 0 and listens(port)
    assert run("down").returncode == 0 and not listens(port)
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        home.left(silent.getsockname()[1])
        done = run("down")
        assert done.returncode == 1 and "did not answer in time" in done.stderr and home.address is not None
    (home.folder / "service.address").unlink()
