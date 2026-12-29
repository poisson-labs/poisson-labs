"""The lab's API client: how the chat and the MCP server's read tools reach the local server.

It is the one module of the lab outside `server/` and `model/` that imports an HTTP client.

- **Loopback only.** The home address is read from `service.address` in the lab's home, and the
  token from `service.token` beside it: `POISSON_LAB_HOME` when it is set and absolute, else
  `~/.poisson/lab/`. Neither is ever read from the project folder or from the environment. An
  address that is not this machine's is not a server to read from: nothing is connected to it
  and its name is not looked up. `localhost` is this machine, whatever a lookup would say.
- **It reads.** Every request here is a `GET` of one of the contract's read calls. Nothing is
  planned, started, stopped, accepted, registered or sent, and no request carries a body.
- **It asks who is there first.** `GET /health` carries no token, and only the lab's own
  answer, from a server that started before the address file was written, is this home's server.
- **When the server is down** (no address file, or `GET /health` there does not answer so
  within 2 s) `connect` runs `poisson up` once, in the folder it is given, and waits at most 10 s
  for it. It never runs `poisson down` and never stops a server.
- Nothing is kept between calls: each `connect` reads the two files afresh.

An answer is handed back as received: its status, its own text, and the value parsed from it.
"""

from __future__ import annotations

import dataclasses
import http.client
import json
import os
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

from poisson_labs.server import _probe as probe

CONTRACT = "1.1"
HOME_VARIABLE = "POISSON_LAB_HOME"
ADDRESS_NAME = "service.address"
TOKEN_NAME = "service.token"
INSTALL_NAME = "install"
#: The call that asks who is at an address. It is sent neither the token nor the install's id.
HEALTH = "/health"
PROGRAM = "poisson"

HEALTH_SECONDS = 2.0
START_SECONDS = 10.0
#: How long a `poisson up` that is still running is waited for in all: it is still starting
#: the server, which a loaded machine can take this long to do.
SLOW_START_SECONDS = 30.0
POLL_SECONDS = 0.25
READ_SECONDS = 60.0
#: How many pages of one list are followed. A list longer than this is read as far as here.
PAGES = 40

#: The home address as the server writes it, and as a person may: this machine, by one of its
#: three names. The connection is always made to the loopback address itself.
_ADDRESS = re.compile(r"http://(127\.0\.0\.1|localhost|\[::1\]):([1-9][0-9]{0,4})(/api/v1)")
_HOSTS = {"127.0.0.1": "127.0.0.1", "localhost": "127.0.0.1", "[::1]": "::1"}
_INSTALL = re.compile(r"ins_[0-9a-z]{26}")


class Down(Exception):
    """The local server is not running and did not start."""


@dataclasses.dataclass(frozen=True)
class Reply:
    """One answer of the local server: its status, its text as received, and the value read
    from that text (`None` when it is not JSON)."""

    status: int
    text: str
    doc: Any

    @property
    def ok(self) -> bool:
        return self.status == 200 and isinstance(self.doc, Mapping)

    def get(self, key: str) -> Any:
        return self.doc.get(key) if isinstance(self.doc, Mapping) else None


def home_folder() -> Path:
    """The lab's home: `POISSON_LAB_HOME` when it is set and absolute, else `~/.poisson/lab`."""
    given = os.environ.get(HOME_VARIABLE)
    if given and os.path.isabs(given):
        return Path(given)
    return Path(os.path.expanduser("~")) / ".poisson" / "lab"


def _line(path: Path) -> str | None:
    try:
        with open(path, "rb") as handle:
            return handle.read(4096).decode("utf-8", "replace").strip() or None
    except OSError:
        return None


def _path(*parts: str) -> str:
    """A route from its parts, each name in it percent-encoded."""
    return "".join(part if part.startswith("/") else quote(part, safe="") for part in parts)


class Api:
    """The local server at the address its home names, asked as one client (`chat`, `mcp`).

    `address` is the address file's own line, a loopback address. `origin` is where its pages
    are, by the name every page is opened under: a browser's session is kept by name, so the same
    page under the number would ask the person to sign in again. The token is held for the requests and is never part of anything handed back."""

    def __init__(self, word: str, address: str, host: str, port: int, base: str, token: str | None, install: str | None) -> None:
        self.word = word
        self.address = address
        self.origin = f"http://localhost:{port}"
        self._host, self._port, self._base = host, port, base
        self._token, self._install = token, install

    # ---- what the server's own client needs to send a call that makes something.
    # This client sends none: every request here is a bodiless GET.

    @property
    def port(self) -> int:
        return self._port

    @property
    def token(self) -> str | None:
        return self._token

    @property
    def install(self) -> str | None:
        return self._install

    # ---- one request

    def get(self, route: str, query: Mapping[str, Any] | None = None, *, content: bool = False, timeout: float = READ_SECONDS) -> Reply | None:
        """One read. `None` when nothing answers. `content` says the call asks for a
        conversation's text, which the server gives only when the request says so."""
        headers = {"X-Poisson-Client": self.word, "X-Poisson-Contract": CONTRACT, "Accept": "application/json",
                   "Host": f"{'[::1]' if self._host == '::1' else self._host}:{self._port}"}
        if self._token and route != HEALTH:
            headers["Authorization"] = f"Bearer {self._token}"
        if self._install and route != HEALTH:
            headers["X-Poisson-Install"] = self._install
        if content:
            headers["X-Poisson-Content"] = "yes"
        asked = {key: value for key, value in (query or {}).items() if value is not None}
        target = self._base + route + ("?" + urlencode(asked) if asked else "")
        connection = http.client.HTTPConnection(self._host, self._port, timeout=timeout)
        try:
            connection.request("GET", target, headers=headers)
            reply = connection.getresponse()
            raw, status = reply.read(), reply.status
        except (OSError, http.client.HTTPException):
            return None
        finally:
            connection.close()
        try:
            text = raw.decode("utf-8")
            doc = json.loads(text)
        except (ValueError, UnicodeDecodeError):
            return Reply(status, "", None)
        return Reply(status, text, doc)

    def healthy(self, timeout: float = HEALTH_SECONDS) -> bool:
        """Whether this home's own server answers at the address."""
        reply = self.get(HEALTH, timeout=timeout)
        return reply is not None and reply.status == 200 and probe.is_this_homes(home_folder(), reply.doc)

    def more(self, first: Reply, route: str, query: Mapping[str, Any] | None = None) -> list[Any]:
        """Every item of a list whose first page is `first`: the pages after it are asked by
        the cursor each page gives."""
        items = list(first.get("items") or []) if isinstance(first.get("items"), list) else []
        cursor = first.get("next_cursor")
        for _ in range(PAGES):
            if not isinstance(cursor, str) or not cursor:
                break
            page = self.get(route, {**(query or {}), "cursor": cursor})
            if page is None or not page.ok or not isinstance(page.get("items"), list):
                break
            items += page.get("items")
            cursor = page.get("next_cursor")
        return items

    # ---- the read calls, one method for each route

    def systems(self) -> Reply | None:
        return self.get("/systems")

    def setup(self, system: str) -> Reply | None:
        return self.get(_path("/systems/", system, "/setup"))

    def baseline(self, system: str) -> Reply | None:
        return self.get(_path("/systems/", system, "/baseline"))

    def comparisons(self, system: str) -> Reply | None:
        return self.get(_path("/systems/", system, "/comparisons"))

    def comparison(self, name: str) -> Reply | None:
        return self.get(_path("/comparisons/", name))

    def diff(self, comparison: str) -> Reply | None:
        """The edit kept with a comparison."""
        return self.get(_path("/comparisons/", comparison, "/diff"))

    def check(self, comparison: str) -> Reply | None:
        return self.get(_path("/comparisons/", comparison, "/check"))

    def where_run(self, run: str, *, scenario: str | None = None, timings_of: str | None = None) -> Reply | None:
        return self.get(_path("/runs/", run, "/where"), {"scenario": scenario, "timings_of": timings_of})

    def where_change(self, comparison: str, *, scenario: str | None = None, timings_of: str | None = None,
                     max_mde_hr: str | None = None) -> Reply | None:
        return self.get(_path("/comparisons/", comparison, "/where"), {"scenario": scenario, "max_mde_hr": max_mde_hr, "timings_of": timings_of})

    def rows(self, run: str, *, scenario: str | None = None, step: int | None = None) -> tuple[Reply | None, list[Any]]:
        """A run's rows, every page. No outcome is asked: the server's filter is exact, and "not
        resolved" is any outcome that is not the setup's success."""
        route, query = _path("/runs/", run, "/rows"), {"scenario": scenario, "step": step}
        first = self.get(route, query)
        return first, (self.more(first, route, query) if first is not None and first.ok else [])

    def pairs(self, comparison: str, *, scenario: str | None = None) -> tuple[Reply | None, list[Any]]:
        """Each conversation's outcome on both sides of a change, every page."""
        route, query = _path("/comparisons/", comparison, "/rows"), {"scenario": scenario}
        first = self.get(route, query)
        return first, (self.more(first, route, query) if first is not None and first.ok else [])

    def plan(self, name: str) -> Reply | None:
        return self.get(_path("/plans/", name))

    def fixes(self, system: str) -> Reply | None:
        return self.get(_path("/systems/", system, "/fixes"))

    def fix(self, name: str) -> Reply | None:
        return self.get(_path("/fixes/", name))

    def experiments(self, system: str) -> Reply | None:
        return self.get(_path("/systems/", system, "/experiments"))

    def experiment(self, name: str) -> Reply | None:
        return self.get(_path("/experiments/", name))

    def content(self, run: str, row: str, *, max_bytes: int) -> Reply | None:
        return self.get(_path("/runs/", run, "/rows/", row, "/content"), {"max_bytes": max_bytes}, content=True)

    def all_systems(self) -> tuple[Reply | None, list[Any]]:
        first = self.systems()
        return first, (self.more(first, "/systems") if first is not None and first.ok else [])

    def all_comparisons(self, system: str) -> tuple[Reply | None, list[Any]]:
        first = self.comparisons(system)
        return first, (first.get("items") if first is not None and first.ok and isinstance(first.get("items"), list) else [])


class Through(Api):
    """The read calls, asked through a client a command already holds: a command that starts and
    follows a run has the server's own client, and reads the answer with the reader the chat has."""

    def __init__(self, lab: Any) -> None:
        super().__init__(lab.client, "", "127.0.0.1", lab.port, "", None, None)
        self._lab = lab

    def get(self, route: str, query: Mapping[str, Any] | None = None, *, content: bool = False, timeout: float = READ_SECONDS) -> Reply | None:
        asked = {key: value for key, value in (query or {}).items() if value is not None}
        try:
            held = self._lab.get(route + ("?" + urlencode(asked) if asked else ""), timeout=timeout,
                                 headers={"X-Poisson-Content": "yes"} if content else None)
        except OSError:
            return None
        return Reply(held.status, held.text, held.body)


def folder_of(system: str) -> Path | None:
    """The folder a system is registered from, by the server's own pointers in the home folder."""
    from poisson_labs.server.client import Lab

    return Lab(0, "", "", "", home_folder()).folders().get(system)


def at_home(word: str) -> Api | None:
    """The server the lab's home names, or `None` when there is no address file or it names no
    loopback address of the server's form."""
    home = home_folder()
    address = _line(home / ADDRESS_NAME)
    found = _ADDRESS.fullmatch(address) if address is not None else None
    if found is None or not 1 <= int(found[2]) <= 65535:
        return None
    install = _line(home / INSTALL_NAME)
    return Api(word, found[0], _HOSTS[found[1]], int(found[2]), found[3], _line(home / TOKEN_NAME),
               install if install is not None and _INSTALL.fullmatch(install) else None)


def running(word: str) -> Api | None:
    """The local server, when it is running; nothing is started."""
    api = at_home(word)
    return api if api is not None and api.healthy() else None


def connect(word: str, folder: str | os.PathLike[str]) -> tuple[Api, bool]:
    """The local server, and whether this call started it. When it is down, `poisson up` is run
    once in `folder`, as a child process, and the address file and `GET /health` are read every
    250 ms for at most 10 s, or for at most 30 s while that `poisson up` is still running: it
    waits for its own server, so the server is still on its way. `Down` when it does not answer."""
    api = running(word)
    if api is not None:
        return api, False
    program = shutil.which(PROGRAM)
    if program is None:
        raise Down
    try:
        child = subprocess.Popen([program, "up"], cwd=os.fspath(folder), stdin=subprocess.DEVNULL,  # noqa: S603 - an argument list, no shell
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        raise Down from None
    # It is never stopped. A thread waits for it, so that when it ends it is not left unreaped.
    threading.Thread(target=child.wait, daemon=True).start()
    began = time.monotonic()
    until = began + START_SECONDS
    ended = False
    while True:
        api = at_home(word)
        if api is not None and api.healthy(min(HEALTH_SECONDS, max(until - time.monotonic(), 0.05))):
            return api, True
        now = time.monotonic()
        if now >= until:
            if ended or now - began >= SLOW_START_SECONDS:
                raise Down
            if child.poll() is not None:
                # It has just ended: the server it started is looked for once more, since it
                # may have answered between the last look and now.
                ended = True
                continue
            # The program that starts the server has not ended: it is given until it does.
            until = min(now + POLL_SECONDS * 2, began + SLOW_START_SECONDS)
        time.sleep(min(POLL_SECONDS, max(until - time.monotonic(), 0)))
