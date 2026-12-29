"""A client of the lab's local server, over loopback, for the commands, the chat, the MCP
server and the pull request check's run. It sits in the server's folder, the one folder of the
package that may reach the loopback address.

The server's address, token and install id are read from the home folder, as `poisson up` wrote
them. Each call carries the client's word (`cli`, `chat`, `mcp` or `action`), the contract
version, the token and, for a call that makes something, the install id and a fresh
`Idempotency-Key`; a caller that keys its own calls (the pull request check's run) hands the
key in, and the install id goes with it. `GET /health`, which asks who is there, carries no
token. No proxy is used and no redirect followed; an address that is not this machine's loopback
is never called. The token is never printed.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable
from typing import Any

CONTRACT = "1.1"
#: The call that asks who is at an address. It needs no token, and is never sent one.
HEALTH = "/health"
_ADDRESS = re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/api/v1")
#: What a plan's document calls itself.
PLAN = "poisson.api.plan/1"
#: The calls that make something, which carry an `Idempotency-Key`.
_MAKES = (("POST", re.compile(r"/systems")), ("POST", re.compile(r"/systems/[^/]+/setup/proposals")),
          ("POST", re.compile(r"/systems/[^/]+/plans")), ("POST", re.compile(r"/plans/[^/]+/revise")),
          ("POST", re.compile(r"/plans/[^/]+/start")), ("POST", re.compile(r"/imports")), ("POST", re.compile(r"/session/code")),
          ("POST", re.compile(r"/pins/[^/]+/verify")))


#: A team container. Its `lab` container sets `POISSON_TEAM`, and its gate adds
#: `X-Poisson-Team` to every answer it passes back.
TEAM_VARIABLE = "POISSON_TEAM"
TEAM_HEADER = "X-Poisson-Team"


class Unanswered(OSError):
    """The server was reached and its answer could not be read as HTTP."""


def in_team_container() -> bool:
    """Whether this process runs inside a team container: `POISSON_TEAM` is set."""
    return bool(os.environ.get(TEAM_VARIABLE))


def home_folder() -> Path:
    """The lab's home: the folder `POISSON_LAB_HOME` leads to, by its real path, else `~/.poisson/lab`."""
    given = os.environ.get("POISSON_LAB_HOME")
    return Path(os.path.realpath(given)) if given else Path(os.path.expanduser("~")) / ".poisson" / "lab"


@dataclass
class Reply:
    status: int
    body: Any
    #: The answer's own text as received, for a client that carries a document byte for byte.
    text: str = ""
    #: The answer's bytes as received, and its `Date` header.
    raw: bytes = b""
    date: str | None = None

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def sentence(self) -> str:
        if isinstance(self.body, dict) and isinstance(self.body.get("sentence"), str):
            return self.body["sentence"]
        return "The lab's local server could not answer."


class Lab:
    """One local server, as the home folder names it."""

    def __init__(self, port: int, token: str, install: str, client: str, home: Path) -> None:
        self.port, self.token, self.install, self.client, self.home = port, token, install, client, home
        #: Whether an answer from this address came through a team container's gate.
        self.behind_gate = False

    def on_team(self) -> bool:
        """Whether the server this client calls is a team container's: `POISSON_TEAM` is set
        (the client runs inside the container), or the address answered through a gate."""
        return in_team_container() or self.behind_gate

    def decided_by(self, name: str | None = None) -> dict[str, Any]:
        """The `by` of a call a person decides (the plan's start, `PUT /systems/{system}/send` and
        the others), as the fields to put in its body. A team container records no person's
        name, so there it is `by` with no name, whatever name was given. Elsewhere it is the
        name given, and nothing when none was."""
        if self.on_team():
            return {"by": None}
        return {"by": name} if name else {}

    def call(self, method: str, path: str, body: dict[str, Any] | None = None, *, timeout: float | None = 120.0,
             key: str | None = None, headers: dict[str, str] | None = None) -> Reply:
        """One call. `key` is the caller's own `Idempotency-Key`, sent with the install id;
        `headers` are more headers the call asks with (`X-Poisson-Content`). With a `timeout` of
        `None` the call waits for as long as the server is there. `OSError` when nothing answers
        (`Unanswered` when what answered was not HTTP)."""
        more = headers or {}
        headers = {"X-Poisson-Client": self.client, "X-Poisson-Contract": CONTRACT,
                   **({"Authorization": f"Bearer {self.token}"} if path != HEALTH else {}),
                   "Host": f"127.0.0.1:{self.port}", "Accept": "application/json", **more}
        if body is not None and body.get("by") is not None and self.on_team():
            # The one place a call leaves from: no call site, built or to come, sends a
            # person's name to a team container.
            body = {**body, "by": None}
        data = None if body is None and method == "GET" else json.dumps(body or {}).encode("utf-8")
        if data is not None:
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(data))
        if any(method == verb and pattern.fullmatch(path) for verb, pattern in _MAKES):
            if self.install:
                headers["X-Poisson-Install"] = self.install
            headers["Idempotency-Key"] = uuid.uuid4().hex
        if key is not None:
            if self.install:
                headers["X-Poisson-Install"] = self.install
            headers["Idempotency-Key"] = key
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            connection.request(method, "/api/v1" + path, body=data, headers=headers)
            reply = connection.getresponse()
            raw = reply.read()
            status = reply.status
            date = reply.getheader("Date")
            if reply.getheader(TEAM_HEADER):
                self.behind_gate = True
        except http.client.HTTPException as error:
            raise Unanswered(type(error).__name__) from None
        finally:
            connection.close()
        try:
            text = raw.decode("utf-8")
            held = json.loads(text) if raw else None
        except (UnicodeDecodeError, ValueError):
            text, held = "", None
        if isinstance(held, dict) and held.get("schema") == PLAN:
            told = self._plan(held)
            if told is not held:
                held, text = told, json.dumps(told, ensure_ascii=False)
        return Reply(status, held, text, raw, date)

    def _plan(self, plan: dict[str, Any]) -> dict[str, Any]:
        """A plan as this version of the lab answers it. A server that was running before an
        upgrade answers as it did then, and would show a folder the earlier demo laid as an
        agent to run live: every command that reads a plan reads it here. A command with no demo
        installed beside it cannot tell, and gives the server's answer as it came."""
        import importlib

        demos = importlib.import_module("poisson_labs.demo")
        if demos.installed() is None:
            return plan
        told: dict[str, Any] = demos.held(plan, self.folders().get(str(plan.get("system"))))
        return told

    def get(self, path: str, **options: Any) -> Reply:
        return self.call("GET", path, **options)

    def post(self, path: str, body: dict[str, Any] | None = None, **options: Any) -> Reply:
        return self.call("POST", path, body or {}, **options)

    def put(self, path: str, body: dict[str, Any], **options: Any) -> Reply:
        return self.call("PUT", path, body, **options)

    def folders(self) -> dict[str, Path]:
        """Each system's folder, from the server's own pointers in the home folder."""
        out: dict[str, Path] = {}
        for file in sorted((self.home / "systems").glob("*.json")):
            try:
                held = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(held, dict) and isinstance(held.get("folder"), str):
                out[file.stem] = Path(held["folder"])
        return out

    def system_of(self, folder: str | os.PathLike[str]) -> str | None:
        """The system whose folder this is, by the server's pointers."""
        real = os.path.realpath(folder)
        for name, held in self.folders().items():
            if os.path.realpath(held) == real:
                return name
        return None


def _read(file: Path) -> str | None:
    try:
        return file.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def find(client: str, *, home: Path | None = None, timeout: float = 1.0) -> Lab | None:
    """The local server of this home that is running, or `None`. What answers at the address in
    the home's file is asked who it is, with no token, and is this home's server only when it
    says so as the lab does and started before the file was written (`_probe.is_this_homes`)."""
    from . import _probe as probe

    base = home or home_folder()
    address, token, install = _read(base / "service.address"), _read(base / "service.token"), _read(base / "install")
    found = _ADDRESS.fullmatch(address or "")
    if found is None or not token or not install:
        return None
    lab = Lab(int(found.group(1)), token, install, client, base)
    try:
        health = lab.get(HEALTH, timeout=timeout)
    except OSError:
        return None
    return lab if health.status == 200 and probe.is_this_homes(base, health.body) else None


#: What a command prints when it started the server itself: the server outlives the command.
STARTED = "started the lab's local server at localhost:{port}. it keeps running after this command; poisson down stops it."


def started(client: str, *, tell: Callable[[str], None] | None = None, port: Callable[[int], None] | None = None,
            failed: Callable[[str], None] | None = None, on: int | None = None) -> Lab | None:
    """The local server, started when it is down. A command that prints to a
    person passes `tell`: when the server was down and this call started it, `tell` is given
    the one line that says so. A caller with a line of its own passes `port` in its place, and
    is given the port the server it started answers on. A server found running is not announced.
    When the server could not be started, `failed` is given what `poisson up` said last. `on` is
    the port to start it on, in place of the one `poisson up` takes by itself.

    A server found running from an earlier version of the lab is started again as this one, and `tell`
    is given the line that says so; with a run going on it is left, and the line says that."""
    lab = find(client)
    if lab is not None:
        return current(lab, tell=_as_said_by(client, tell), failed=failed)
    import subprocess
    import sys
    import tempfile

    # `poisson up`, in a process of its own whose output goes nowhere: an MCP server's standard
    # output is its protocol, and the commands say what they need themselves. It is started in a
    # folder of no system, so it registers nothing on its own.
    said = ""
    try:
        done = subprocess.run([sys.executable, "-m", "poisson_labs", "up", *(["--port", str(on)] if on is not None else [])],  # noqa: S603
                              stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE if failed is not None else subprocess.DEVNULL,
                              timeout=60, check=False, cwd=tempfile.gettempdir())
        said = (done.stderr or b"").decode("utf-8", "replace") if failed is not None else ""
    except (OSError, subprocess.SubprocessError):
        done = None
    lab = find(client, timeout=5.0) if done is not None and done.returncode == 0 else None
    if lab is None:
        if failed is not None:
            lines = [line.strip() for line in said.splitlines() if line.strip()]
            failed(lines[-1] if lines else "")
        return None
    if port is not None:
        port(lab.port)
    elif tell is not None:
        tell(STARTED.format(port=lab.port))
    return lab


def version_of(lab: Lab) -> str | None:
    """The version of the lab that the running server says it is; `None` when it does not say."""
    told = lab.get("/contract").body
    backend = told.get("backend") if isinstance(told, dict) else None
    version = backend.get("version") if isinstance(backend, dict) else None
    return version if isinstance(version, str) else None


def current(lab: Lab, *, tell: Callable[[str], None] | None = None, failed: Callable[[str], None] | None = None) -> Lab | None:
    """The running server as this version of the lab. One of an earlier version is stopped and
    started again where it was, unless a run is going on; `tell` is given the line that says which.
    A later version's is left as it is. `None` when it was stopped and could not be started."""
    from poisson_labs import __version__

    from . import command

    old = version_of(lab)
    if not command.older(old) or lab.on_team() or not command.serving(lab.home):
        return lab
    return _again(lab, command.free(lab.home, lab.port), command.RENEWED.format(old=old, new=__version__), command.STILL_OLD.format(old=old), tell, failed)


def with_keys(lab: Lab, names: list[str], *, tell: Callable[[str], None] | None = None,
              failed: Callable[[str], None] | None = None) -> Lab | None:
    """The running server, started again when this shell has one of the keys named, which the server
    said it finds nowhere. A run is given the keys of the server that starts it, so a key a person
    sets after the server started reaches no run otherwise. With a run going on it is left, and
    `tell` is given what to do. A later version's is left. No key is read here but by its name."""
    from poisson_labs import __version__

    from . import command

    here = [name for name in names if os.environ.get(name)]
    if not here or lab.on_team() or not command.serving(lab.home):
        return lab
    running = version_of(lab)
    if running != __version__ and not command.older(running):
        return lab
    said = " and ".join(here)
    return _again(lab, command.free(lab.home, lab.port), command.WITH_KEYS.format(names=said), command.NO_KEYS_YET.format(names=said),
                  _as_said_by(lab.client, tell), failed)


def _as_said_by(client: str, tell: Callable[[str], None] | None) -> Callable[[str], None] | None:
    """`tell` for a command, whose lines are in lower case; as it is for anything else."""
    if tell is None or client != "cli":
        return tell
    return lambda line: tell(re.sub(r"(^|\. )([A-Z])(?=[a-z])", lambda found: found.group().lower(), line))


def _again(lab: Lab, can: bool, done: str, left: str, tell: Callable[[str], None] | None, failed: Callable[[str], None] | None) -> Lab | None:
    """Stop the running server and start it where it was, saying `done`; or leave it, saying `left`."""
    from . import command

    def say(line: str) -> None:
        if tell is not None:
            tell(line)

    had = command.keys_of_its_shell(lab.home, lab.port) if can else []
    if not can or not command.end_server(lab.home, lab.port):
        say(left)
        return lab
    again = started(lab.client, failed=failed, on=lab.port)
    if again is not None:
        say(done + command.gone(again.home, again.port, had))
    return again


def a_free_port() -> tuple[int | None, int | None]:
    """The port `poisson up` would take, and a free one to take in its place when another
    program is listening there; `None` for the second when the first is free, or none was found.
    A port is free when nothing listens there on either loopback address."""
    import socket

    from . import _probe as probe, command

    wanted = command._default_port()
    if wanted is None:
        return None, None
    if not probe.listening(wanted):
        return wanted, None             # nothing answers there: it is free, or `poisson up` will say what is wrong
    for _ in range(10):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as given:
                given.bind(("127.0.0.1", 0))
                port = int(given.getsockname()[1])
        except OSError:
            break
        if not probe.listening(port):
            return wanted, port
    return wanted, None


def ask_for_the_page(port: int, page: str) -> None:
    """Ask the local server for a page as a browser with no session does. It answers that the
    page opens from the terminal, and remembers the page: the next link `poisson up` prints
    lands on it. So an address a command printed is the page a person gets, though no browser
    was opened and the printed line holds no code."""
    import http.client

    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", page, headers={"Host": f"localhost:{port}"})
        connection.getresponse().read()
    except (OSError, http.client.HTTPException):
        pass                            # the address is still printed; asking for it in a browser remembers it too
    finally:
        connection.close()


def open_page(lab: Lab, page: str, *, one_browser: bool = False) -> tuple[str | None, bool]:
    """Open the browser on one of the dashboard's pages. A one-time code is asked for here, for
    this one opening, and goes to the browser only: what is given back is the page's plain
    address, for printing, and whether a browser took it. With no code made, no address is given.
    With `one_browser` only the first browser this machine offers is asked, once: when it does
    not take the page, no other is tried."""
    import urllib.parse
    import webbrowser

    code = lab.post("/session/code")
    url = code.body.get("url") if code.status == 201 and isinstance(code.body, dict) else None
    if not isinstance(url, str):
        return None, False
    where = urllib.parse.urlsplit(url)
    plain = urllib.parse.urlunsplit((where.scheme, where.netloc, page, "", ""))
    try:
        address = urllib.parse.urlunsplit((where.scheme, where.netloc, page, where.query, ""))
        opened = bool(webbrowser.get().open(address) if one_browser else webbrowser.open(address))
    except Exception:  # noqa: BLE001 - a browser that cannot be started is the same as none
        opened = False
    return plain, opened
