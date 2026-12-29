"""`poisson up` and `poisson down`: the only two commands that start and stop the local server.

`up` makes the home folder, starts the server in the background on the loopback address, writes
`service.address`, registers the folder it is run in when that holds a `poisson.toml`, and prints
three lines: the address, a link for the browser, and how to stop. It opens no browser. `down`
asks the server to stop through its loopback stop route, with the token. A server takes its address
file away as it ends; a command removes one only while no server holds the home. Neither keeps a
pid file.

A server that takes the call and does not answer in time is still running, busy with a job or on
a loaded machine. Neither command treats it as gone: the address file is kept, so the next `up`
or `down` still finds it, and the command says it did not answer in time.

A server found running from an earlier version of the lab, as after an upgrade, is stopped and
started again as this one, and `up` says so. While a run is queued or going it is left as it is, and
`up` says what to do when the run ends. A later version's server is left as it is.

Whether a server of this home is running at all is asked of the home's lock, which every server
holds for as long as it serves, and not of the port alone: another program, or another home's
server, may have the port of one that was killed. An address nobody of this home serves is
cleared, and whatever answers there is given no token and asked to stop nothing.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from poisson_labs import __version__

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
#: The same when nobody holds the home's lock. A server of the lab before 0.1.3 held none, so the
#: port is still asked who is there, once and briefly.
UNLOCKED_SECONDS = 1.0
#: How long a server that `up` gives up on is given to end by itself.
END_SECONDS = 10.0
NOT_CLEAN = "the last server did not stop cleanly."
#: Said when another process holds the home's lock and no server's address answers: a check
#: serves the home in its own process for as long as it runs, and writes no address.
ALREADY_SERVED = ("poisson up: another server already serves this home, most likely a check that is still running. "
                  "nothing was started.")
#: Said when the server found running was an earlier version's: it was started again as this one, or it
#: was left because a run is going on.
RENEWED = "The lab's server was still version {old}. It now runs {new}."
STILL_OLD = ("The lab's server is still version {old} and a run is going on. "
             "When the run ends: poisson down, then poisson up.")
#: Said when this shell has a key that the server found running does not: a run is given the keys of
#: the server that starts it. It was started again from this shell, or left because a run is going on.
WITH_KEYS = "The lab's server was started again with {names}."
NO_KEYS_YET = ("The lab's server started before {names} was set and a run is going on. "
               "When the run ends: poisson down, then poisson up.")
#: Said after either of the two, when the server that was stopped was given a key by the shell that
#: started it and the one started now finds that key nowhere.
KEY_GONE = (" {names} was set only where the old one was started, so no run finds it now. "
            "Set it here, then: poisson down, then poisson up.")
KEYS_GONE = (" {names} were set only where the old one was started, so no run finds them now. "
             "Set them here, then: poisson down, then poisson up.")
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


def _own_server(home: Path, port: int | None) -> Any:
    """What this home's address file leads to: the health document of the home's own server,
    `SLOW` when that server is there and did not answer in time, or `None` when no server of this
    home answers there, whatever else does."""
    if port is None:
        return None
    lock = files.take_home(home)
    files.release_home(lock)
    # With no lock to ask (`None`), a port that takes the call may be this home's.
    maybe = lock is None or lock is files.HELD_ELSEWHERE
    found = probe.reach_health(port, timeout=ANSWER_SECONDS if maybe else UNLOCKED_SECONDS)
    if found is probe.SLOW:
        return found if maybe else None
    return found if probe.is_this_homes(home, found) else None


def run_going(port: int, token: str, install: str) -> bool:
    """Whether a run is queued or going at this server. A server that does not say has one, so it
    is never stopped on a guess. Every job is looked at: the one that runs may be older than any
    number of newer ones that waited behind it and were stopped."""
    cursor: str | None = None
    asked: set[str] = set()
    while True:
        after = f"&cursor={urllib.parse.quote(cursor, safe='')}" if cursor is not None else ""
        answered = _call(port, "GET", f"/api/v1/jobs?limit=200{after}", token, install)
        page = answered[1] if answered is not None and answered[0] == 200 and isinstance(answered[1], dict) else {}
        listed = page.get("items")
        if not isinstance(listed, list) or any(isinstance(one, dict) and one.get("status") in ("queued", "running") for one in listed):
            return True
        cursor = page.get("next_cursor")
        if cursor is None:
            return False
        if not isinstance(cursor, str) or cursor in asked:
            return True
        asked.add(cursor)


def clear_address(home: Path, port: int | None) -> bool:
    """Remove the address file when it still names this port and no process serves the home:
    whether it was. The home's lock is held meanwhile, and a server writes its address while it
    holds that lock, so the address of a server that has started since is never taken away."""
    lock = files.take_home(home)
    if lock is files.HELD_ELSEWHERE:
        return False
    try:
        held = probe.read_address(home)
        if held is None or held[1] != port:
            return False
        files.remove_address(home)
        return True
    finally:
        files.release_home(lock)


def _still_ending(home: Path, port: int) -> bool:
    """Whether the home is held by a server that answers no more, at the address the file names."""
    held = probe.read_address(home)
    return serving(home) and held is not None and held[1] == port and probe.reach_health(port, timeout=0.5) is None


def _address_written(home: Path) -> tuple[int, int] | None:
    """Which writing of the home's address file is there, `None` with no file. A server writes the
    file once, as it starts, so another writing is another server's: the time a server says it
    started is to the second, and two may start in one."""
    try:
        found = os.stat(home / probe.ADDRESS_NAME)
    except OSError:
        return None
    return found.st_ino, found.st_mtime_ns


def _started_since(home: Path, before: tuple[int, int] | None) -> bool:
    """Whether the home is served by another server than the one whose address file was `before`
    (`_address_written`): a second command's, which stopped the same server and has started its own."""
    held = probe.read_address(home)
    if held is None or held[1] is None or _address_written(home) in (None, before):
        return False
    found = probe.reach_health(held[1], timeout=0.5)
    return isinstance(found, dict) and probe.is_this_homes(home, found)


def end_server(home: Path, port: int) -> bool:
    """Ask this home's server to stop when no run is queued or going, and wait until it has:
    whether it has. The server says whether it can, in one step with its queue, and takes no run
    after that. An earlier lab's server has no such answer: every one of its jobs is looked at,
    and then it is told to stop, so a run started between the two is stopped with it."""
    token = files.read_token(home)
    if token is None:
        return False
    before = _address_written(home)
    answered = probe.ask(port, "/_server/stop-if-idle", timeout=STOP_SECONDS, token=token, method="POST")
    if answered is not None and answered[0] == 404 and not run_going(port, token, files.ensure_install(home)):
        answered = probe.ask(port, "/_server/stop", timeout=STOP_SECONDS, token=token, method="POST")
    if answered is None:
        # A second command may have stopped it between the look and the call.
        return _started_since(home, before)
    if answered[0] != 200:
        return False
    deadline = time.monotonic() + END_SECONDS
    while time.monotonic() < deadline:
        lock = files.take_home(home)
        files.release_home(lock)
        if lock is not files.HELD_ELSEWHERE and probe.reach(port, "/api/v1/health", timeout=0.5) is None:
            clear_address(home, port)
            return True
        if _started_since(home, before):
            return True
        time.sleep(0.05)
    # Another command's server may have taken longer to start than the wait.
    return _started_since(home, before)


def older(version: Any) -> bool:
    """Whether a server of this version is moved to this one's: only a newer lab moves an older
    server, as two installed on one machine would else take each other's away. A version that has no
    place in the order is not moved either."""
    from poisson_labs._tools import version_key

    theirs, ours = version_key(version), version_key(__version__)
    return theirs is not None and ours is not None and theirs < ours


def keys_it_lacks(home: Path, port: int) -> list[str]:
    """The keys a system set up here needs that this shell has and this home's running server finds
    nowhere, by name. A server that does not say lacks none."""
    return [one["name"] for one in _keys(home, port) if one.get("found") is False and os.environ.get(one["name"])]


def _keys(home: Path, port: int) -> list[dict[str, Any]]:
    """What this home's running server says of each key a system set up here needs: its name, whether
    it finds it and where, never a value. Nothing where it does not say."""
    token = files.read_token(home)
    answered = _call(port, "GET", "/api/v1/keys", token, files.ensure_install(home)) if token is not None else None
    listed = answered[1].get("keys") if answered is not None and answered[0] == 200 and isinstance(answered[1], dict) else None
    return [one for one in listed if isinstance(one, dict) and isinstance(one.get("name"), str)] if isinstance(listed, list) else []


def keys_of_its_shell(home: Path, port: int) -> list[str]:
    """The keys the running server was given by the shell that started it and this shell does not
    have, by name. Read before it is stopped, for `gone`."""
    return [one["name"] for one in _keys(home, port) if one.get("where") == "shell" and not os.environ.get(one["name"])]


def gone(home: Path, port: int, had: list[str]) -> str:
    """What the line of a restart ends with when the server started now finds one of the keys
    `had` nowhere: which, and what to do. Nothing where it finds each."""
    missing = {one["name"] for one in _keys(home, port) if one.get("found") is False} if had else set()
    names = [name for name in had if name in missing]
    return (KEY_GONE if len(names) == 1 else KEYS_GONE).format(names=" and ".join(names)) if names else ""


def serving(home: Path) -> bool:
    """Whether a server process holds this home: it keeps the home's lock for as long as it serves.
    What answers at the home's address and holds no lock, a proxy say, is not one to stop. (A
    server of 0.1.2 or earlier takes no lock: `poisson up` moves that one.)"""
    held = files.take_home(home)
    files.release_home(held)
    return held is files.HELD_ELSEWHERE


def free(home: Path, port: int) -> bool:
    """Whether this home's running server can be stopped now: no run is going on."""
    token = files.read_token(home)
    return token is not None and not run_going(port, token, files.ensure_install(home))


def _end(child: subprocess.Popen[bytes], home: Path, port: int) -> None:
    """End a server this command started and gives up on, and clear the address it may have
    written on its way."""
    child.terminate()
    try:
        child.wait(END_SECONDS)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()
    clear_address(home, port)


def _another_ups(home: Path) -> int | None:
    """The port of the server that serves this home, when it is this version's: a second `up`
    at the same moment stopped the old server first and started its own."""
    deadline = time.monotonic() + START_SECONDS
    while serving(home) and time.monotonic() < deadline:
        held = probe.read_address(home)
        if held is not None and held[1] is not None and probe.is_this_homes(home, probe.reach_health(held[1], timeout=0.5)):
            return held[1] if probe.version(held[1]) == __version__ else None
        time.sleep(0.05)
    return None


def up(port: int | None, foreground: bool) -> int:
    wanted = _default_port() if port is None else port
    if wanted is None:
        return _fail(f"poisson up: {TEST_PORT_VARIABLE} is not a port from 1 to 65535. nothing was started.")
    home = files.home_folder()
    folder = os.getcwd()
    held = probe.read_address(home)
    notes: tuple[str, ...] = ()
    had: list[str] = []
    if held is not None:
        found = _own_server(home, held[1])
        if found is probe.SLOW:
            assert held[1] is not None
            return _slow("up", held[1], "and no second server was started")
        if isinstance(found, dict):
            assert held[1] is not None
            running = probe.version(held[1])
            old = running if older(running) else None
            keys = keys_it_lacks(home, held[1]) if running == __version__ else []
            if old is None and not keys:
                return _report(home, held[1], folder, ())       # already running: nothing is started
            said = {"old": old, "new": __version__, "names": " and ".join(keys)}
            had = keys_of_its_shell(home, held[1])
            if not end_server(home, held[1]):
                if not free(home, held[1]):
                    return _report(home, held[1], folder, ((STILL_OLD if old is not None else NO_KEYS_YET).format(**said),))
                return _slow("up", held[1], "and was not stopped")
            now = _another_ups(home)
            if now is not None:
                return _report(home, now, folder, ())
            # The page a person has open stays at its address.
            wanted = held[1] if port is None else port
            notes = ((RENEWED if old is not None else WITH_KEYS).format(**said),)
        else:
            if clear_address(home, held[1]):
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
        if probe.listening(wanted):
            return _taken(wanted)
        code = _serve_here(home, wanted, folder, notes, had)
        if code != ALREADY_SERVED_CODE or os.environ.get("POISSON_LAB_BACKGROUND") == "1":
            return code         # started by a background `up`, which says the line itself
        return _fail(ALREADY_SERVED)
    # One server for a home: asked here, before anything is started, and taken for good by the
    # process that serves.
    lock = files.take_home_to_serve(home)
    if lock is files.HELD_ELSEWHERE:
        return _fail(ALREADY_SERVED)
    files.release_home(lock)
    if probe.listening(wanted):
        return _taken(wanted)
    child = subprocess.Popen([sys.executable, "-m", "poisson_labs", "up", "--foreground", "--port", str(wanted)],  # noqa: S603
                             cwd=str(home), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True, env={**os.environ, "POISSON_LAB_BACKGROUND": "1"})
    deadline = time.monotonic() + START_SECONDS
    answers = False
    try:
        while time.monotonic() < deadline:
            if child.poll() is not None:
                if child.returncode == ALREADY_SERVED_CODE:
                    return _fail(ALREADY_SERVED)
                return _taken(wanted) if child.returncode == 1 else _fail("poisson up: the server could not be started.")
            found = probe.read_address(home)
            if found is not None and found[1] == wanted and isinstance(probe.health(wanted), dict):
                answers = True
                break
            time.sleep(0.05)
    finally:
        if not answers and child.poll() is None:
            _end(child, home, wanted)       # given up on, or interrupted: nothing started here is left
    if answers:
        return _report(home, wanted, folder, _with_gone(home, wanted, notes, had))
    return _fail("poisson up: the server did not answer in time. run poisson doctor to see its state.")


def _with_gone(home: Path, port: int, notes: tuple[str, ...], had: list[str]) -> tuple[str, ...]:
    """The notes of a restart, its line ending with the keys that are gone with the old server."""
    return (notes[0] + gone(home, port, had), *notes[1:]) if notes else notes


def bind_engines() -> None:
    """`poisson up`'s own server process binds the setup layer's two engines, and the result
    file's reader, before it serves. Importing the server binds nothing, and neither does
    `serve()`."""
    from poisson_labs import result_file, setup

    from . import engines

    engines.propose = setup.propose
    engines.pending = setup.pending
    engines.read_result = result_file.read_result        # `poisson open` reads a check's result


def _serve_here(home: Path, port: int, folder: str, notes: tuple[str, ...], had: list[str]) -> int:
    """Serve in this process until it is interrupted or asked to stop, then remove the address
    file. This is `up --foreground`, and it is what a background `up` starts. The home's lock is
    held from before the port is taken until the server has closed; with the home already
    served by another process nothing is started, and `ALREADY_SERVED_CODE` is given back."""
    from . import serve

    asked = threading.Event()
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        # An interrupt is noted, as a request to end is, and never raised: raised while Python
        # throws an answer away, it would be dropped. One this process was started to ignore, as
        # a script's `&` starts it, stays ignored.
        if hasattr(signal, name) and not (name == "SIGINT" and signal.getsignal(signal.SIGINT) is signal.SIG_IGN):
            signal.signal(getattr(signal, name), lambda *_: asked.set())
    bind_engines()
    background = os.environ.get("POISSON_LAB_BACKGROUND") == "1"
    held = files.take_home_to_serve(home)
    if held is files.HELD_ELSEWHERE:
        return ALREADY_SERVED_CODE
    try:
        running = serve(home=home, port=port, clock=_clock)
    except OSError:
        files.release_home(held)
        return _taken(port)
    files.write_address(home, port)
    try:
        if not background and not asked.is_set():
            _report(home, port, folder, _with_gone(home, port, notes, had))
        while not asked.is_set():
            if running.stopped.wait(0.2):
                break               # asked to stop, by `poisson down` or by a command that starts it again
    finally:
        running.close()
        # Its own address goes with it, while it still holds the home: no other server's is there.
        now = probe.read_address(home)
        if now is not None and now[1] == port:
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
    written = _address_written(home)
    token = files.read_token(home)
    answered: Any = None
    found = _own_server(home, port)
    if port is not None:
        if token is not None and isinstance(found, dict):
            answered = probe.reach(port, "/_server/stop", timeout=STOP_SECONDS, token=token, method="POST")
        if found is probe.SLOW or answered is probe.SLOW:
            return _slow("down", port, "and was not stopped")
    if answered is None or answered[0] != 200 or answered[1] is None:
        if port is not None and isinstance(found, dict):
            again = probe.reach(port, "/api/v1/health", timeout=ANSWER_SECONDS)
            if again is probe.SLOW:
                return _slow("down", port, "and was not stopped")
            if again is not None:
                return _fail("poisson down: something answers at the server's address, and it did not stop. "
                             "run poisson doctor to see what it is.")
        left = clear_address(home, port)
        _say("poisson: the local server is not running." + (" its address file was left from a server that did not stop cleanly, and is removed."
                                                            if left else ""))
        return 0
    assert port is not None
    deadline = time.monotonic() + 15
    before = found.get("started_at")
    while (now := probe.reach_health(port, timeout=0.5)) is not None and time.monotonic() < deadline:
        if isinstance(now, dict) and (now.get("started_at") != before or _address_written(home) not in (None, written)):
            break               # another server has the port already
        time.sleep(0.05)        # a server still stopping may be slow to answer: it is waited for, as one that answers
    # An earlier version's server leaves its address to this command, and holds the home until its process ends.
    while not clear_address(home, port) and _still_ending(home, port) and time.monotonic() < deadline:
        time.sleep(0.05)
    stopped = answered[1].get("jobs_stopped")
    if isinstance(stopped, int) and stopped > 0:
        _say(f"poisson: the local server is stopped. it stopped {stopped} job{'' if stopped == 1 else 's'}, and what had finished is kept.")
    else:
        _say("poisson: the local server is stopped. no job was running.")
    return 0
