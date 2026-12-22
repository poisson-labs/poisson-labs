"""`poisson up` and `poisson down`: the only two commands that start and stop the local server.

`up` makes the home folder, starts the server in the background on the loopback address, writes
`service.address`, registers the folder it is run in when that holds a `poisson.toml`, and prints
three lines: the address, a link for the browser, and how to stop. It opens no browser. `down`
asks the server to stop through its loopback stop route, with the token, and removes the address
file. Neither keeps a pid file.

A server that takes the call and does not answer in time is still running, busy with a job or on
a loaded machine. Neither command treats it as gone: the address file is kept, so the next `up`
or `down` still finds it, and the command says it did not answer in time. Only a port where
nothing listens means the server is gone.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import _files as files
from . import _probe as probe

DEFAULT_PORT = 7878
#: The port `up` takes in place of 7878 when it is given no `--port`. It is for test runs, so that
#: two on one machine keep their servers apart; it is not a flag and no help names it.
TEST_PORT_VARIABLE = "POISSON_LAB_TEST_PORT"
START_SECONDS = 20.0
STOP_SECONDS = 60.0
#: How long `up` and `down` wait for the server their address file names to answer `GET /health`.
#: A port where nothing listens refuses at once, so only a server that is there and busy is waited
#: on. It is longer than `doctor`'s one second, which writes nothing: here the answer decides
#: whether the address file is removed and a server is called gone.
ANSWER_SECONDS = 5.0
NOT_CLEAN = "the last server did not stop cleanly."
#: Said when another process holds the home's lock and no server's address answers: a check
#: serves the home in its own process for as long as it runs, and writes no address.
ALREADY_SERVED = ("poisson up: another server already serves this home, most likely a check that is still running. "
                  "nothing was started.")
#: How `up --foreground` ends when the home is already served, for the `up` that started it.
ALREADY_SERVED_CODE = 3


def _say(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _fail(line: str) -> int:
    sys.stderr.write(line + "\n")
    return 1


def _slow(command: str, port: int, what: str) -> int:
    return _fail(f"poisson {command}: the local server at localhost:{port} did not answer in time, {what}. "
                 f"it may be busy: run poisson {command} again in a moment, or poisson doctor to see its state.")


def _clock() -> datetime:
    return datetime.now(UTC)


def _holder(port: int) -> str | None:
    """The program that holds a port, when the system tells it. Nothing is guessed."""
    tool = shutil.which("lsof")
    if tool is None:
        return None
    try:
        done = subprocess.run([tool, "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-Fc"], stdin=subprocess.DEVNULL,  # noqa: S603
                              capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    names = [line[1:] for line in done.stdout.decode("utf-8", "replace").splitlines() if line.startswith("c") and len(line) > 1]
    name = names[0] if names else None
    return name if name and name.isprintable() and len(name) <= 64 else None


def _taken(port: int) -> int:
    holder = _holder(port)
    by = f" by {holder}" if holder else " by another program"
    return _fail(f"poisson up: port {port} is taken{by}. run: poisson up --port N")


def _call(port: int, method: str, path: str, token: str, install: str, body: dict[str, Any] | None = None) -> tuple[int, Any] | None:
    """One call of the server's own API from the command line, as the `cli` client."""
    import http.client
    import json
    import secrets

    headers = {"Authorization": f"Bearer {token}", "X-Poisson-Client": "cli", "X-Poisson-Contract": probe.CONTRACT,
               "X-Poisson-Install": install, "Host": f"127.0.0.1:{port}"}
    data = None
    if method == "POST":
        data = json.dumps(body or {}).encode("utf-8")
        headers.update({"Content-Type": "application/json", "Idempotency-Key": "poisson-up-" + secrets.token_hex(8)})
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        connection.request(method, path, body=data, headers=headers)
        reply = connection.getresponse()
        raw, status = reply.read(), reply.status
    except (OSError, http.client.HTTPException):
        return None
    finally:
        connection.close()
    try:
        return status, json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return status, None


def _report(home: Path, port: int, folder: str, before: tuple[str, ...]) -> int:
    """Register the folder `up` was run in, ask for a one-time code, and print the three lines."""
    token, install = files.read_token(home), files.ensure_install(home)
    if token is None:
        return _fail("poisson up: the server's token could not be read.")
    for line in before:
        _say(line)
    if os.path.isfile(os.path.join(folder, files.SETUP_NAME)):
        made = _call(port, "POST", "/api/v1/systems", token, install, {"dir": folder})
        if made is not None and made[0] == 201 and isinstance(made[1], dict):
            _say(f"registered        {made[1].get('name')} · this folder is now a system of the lab")
        elif made is not None and made[0] == 409 and isinstance(made[1], dict) and made[1].get("reason") == "name_taken":
            _say("not registered    another folder is already a system under this poisson.toml's [system] name")
    code = _call(port, "POST", "/api/v1/session/code", token, install)
    link = code[1].get("url") if code is not None and code[0] == 201 and isinstance(code[1], dict) else None
    _say(f"local server      http://127.0.0.1:{port}/api/v1")
    _say(f"dashboard         {link if isinstance(link, str) else 'no link could be made · run poisson up again'}")
    _say("stop it with      poisson down")
    return 0


def _default_port() -> int | None:
    """The port `up` takes when it is given none: the test port when that variable is set (empty
    counts as unset), otherwise 7878. `None` when the variable holds no port from 1 to 65535."""
    value = os.environ.get(TEST_PORT_VARIABLE, "").strip()
    if not value:
        return DEFAULT_PORT
    if not value.isdecimal() or not value.isascii() or not 1 <= int(value) <= 65535:
        return None
    return int(value)


def up(port: int | None, foreground: bool) -> int:
    wanted = _default_port() if port is None else port
    if wanted is None:
        return _fail(f"poisson up: {TEST_PORT_VARIABLE} is not a port from 1 to 65535. nothing was started.")
    home = files.home_folder()
    folder = os.getcwd()
    held = probe.read_address(home)
    notes: tuple[str, ...] = ()
    if held is not None:
        found = None if held[1] is None else probe.reach_health(held[1], timeout=ANSWER_SECONDS)
        if found is probe.SLOW:
            assert held[1] is not None
            return _slow("up", held[1], "and no second server was started")
        if isinstance(found, dict):
            assert held[1] is not None
            return _report(home, held[1], folder, ())           # already running: nothing is started
        files.remove_address(home)
        notes = (f"poisson up: {NOT_CLEAN} starting again.",)
    try:
        files.public_address()
    except ValueError:
        return _fail(f"poisson up: {files.PUBLIC_ADDRESS_VARIABLE} is not an address like https://lab.example.com:8443. nothing was started.")
    try:
        files.make_home(home)
        files.ensure_token(home)
        files.ensure_install(home)
    except OSError:
        return _fail(f"poisson up: the home folder could not be written: {home}")

    if foreground:
        code = _serve_here(home, wanted, folder, notes)
        if code != ALREADY_SERVED_CODE or os.environ.get("POISSON_LAB_BACKGROUND") == "1":
            return code         # started by a background `up`, which says the line itself
        return _fail(ALREADY_SERVED)
    # One server for a home: asked here, before anything is started, and taken for good by the
    # process that serves.
    free = files.take_home(home)
    if free is files.HELD_ELSEWHERE:
        return _fail(ALREADY_SERVED)
    files.release_home(free)
    if probe.ask(wanted, "/api/v1/health", timeout=1.0) is not None:
        return _taken(wanted)
    child = subprocess.Popen([sys.executable, "-m", "poisson_labs", "up", "--foreground", "--port", str(wanted)],  # noqa: S603
                             cwd=str(home), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True, env={**os.environ, "POISSON_LAB_BACKGROUND": "1"})
    deadline = time.monotonic() + START_SECONDS
    while time.monotonic() < deadline:
        if child.poll() is not None:
            if child.returncode == ALREADY_SERVED_CODE:
                return _fail(ALREADY_SERVED)
            return _taken(wanted) if child.returncode == 1 else _fail("poisson up: the server could not be started.")
        found = probe.read_address(home)
        if found is not None and found[1] == wanted and isinstance(probe.health(wanted), dict):
            return _report(home, wanted, folder, notes)
        time.sleep(0.05)
    return _fail("poisson up: the server did not answer in time. run poisson doctor to see its state.")


def bind_engines() -> None:
    """`poisson up`'s own server process binds the setup layer's two engines, and the result
    file's reader, before it serves. Importing the server binds nothing, and neither does
    `serve()`."""
    from poisson_labs import result_file, setup

    from . import engines

    engines.propose = setup.propose
    engines.pending = setup.pending
    engines.read_result = result_file.read_result        # `poisson open` reads a check's result


def _serve_here(home: Path, port: int, folder: str, notes: tuple[str, ...]) -> int:
    """Serve in this process until it is interrupted or asked to stop, then remove the address
    file. This is `up --foreground`, and it is what a background `up` starts. The home's lock is
    held from before the port is taken until the server has closed; with the home already
    served by another process nothing is started, and `ALREADY_SERVED_CODE` is given back."""
    from . import serve

    bind_engines()
    background = os.environ.get("POISSON_LAB_BACKGROUND") == "1"
    held = files.take_home(home)
    if held is files.HELD_ELSEWHERE:
        return ALREADY_SERVED_CODE
    try:
        running = serve(home=home, port=port, clock=_clock)
    except OSError:
        files.release_home(held)
        return _taken(port)
    files.write_address(home, port)
    asked = threading.Event()
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: asked.set())
    by_down = False
    try:
        if not background:
            _report(home, port, folder, notes)
        while not asked.is_set():
            if running.stopped.wait(0.2):
                by_down = True      # `poisson down` stopped it, and removes the address file itself
                break
    except KeyboardInterrupt:
        pass
    finally:
        running.close()
        if not by_down:
            files.remove_address(home)
        files.release_home(held)
    return 0


def down() -> int:
    home = files.home_folder()
    held = probe.read_address(home)
    if held is None:
        _say("poisson: the local server is not running.")
        return 0
    _, port = held
    token = files.read_token(home)
    answered: Any = None
    if port is not None:
        found = probe.reach_health(port, timeout=ANSWER_SECONDS)
        if found is not probe.SLOW and token is not None and isinstance(found, dict):
            answered = probe.reach(port, "/_server/stop", timeout=STOP_SECONDS, token=token, method="POST")
        if found is probe.SLOW or answered is probe.SLOW:
            return _slow("down", port, "and was not stopped")
    if answered is None or answered[0] != 200 or answered[1] is None:
        if port is not None:
            again = probe.reach(port, "/api/v1/health", timeout=ANSWER_SECONDS)
            if again is probe.SLOW:
                return _slow("down", port, "and was not stopped")
            if again is not None:
                return _fail("poisson down: something answers at the server's address, and it did not stop. "
                             "run poisson doctor to see what it is.")
        files.remove_address(home)
        _say("poisson: the local server is not running. its address file was left from a server that did not stop cleanly, and is removed.")
        return 0
    assert port is not None
    deadline = time.monotonic() + 15
    while probe.reach(port, "/api/v1/health", timeout=0.5) is not None and time.monotonic() < deadline:
        time.sleep(0.05)        # a server still stopping may be slow to answer: it is waited for, as one that answers
    files.remove_address(home)
    stopped = answered[1].get("jobs_stopped")
    if isinstance(stopped, int) and stopped > 0:
        _say(f"poisson: the local server is stopped. it stopped {stopped} job{'' if stopped == 1 else 's'}, and what had finished is kept.")
    else:
        _say("poisson: the local server is stopped. no job was running.")
    return 0
