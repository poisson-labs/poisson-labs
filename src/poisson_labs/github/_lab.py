"""The run's client of the lab's local server: the contract's calls only, as the `action`
client, over loopback and nowhere else.

Every call leaves through the lab's one client of its local server, `poisson_labs.server.client`:
this module opens no connection of its own and imports no HTTP client and no network module.

The server is the home's running one when `service.address` answers; else one served in this
process for the length of the command, which writes no address file. Every call carries
`X-Poisson-Client: action`, the contract's version and the token; a call that makes or starts
something carries the install's id and an `Idempotency-Key`. An answer is kept as the bytes the
server sent, so a tool's document goes into the result file as it was served.
"""

from __future__ import annotations

import email.utils
import json
import time
import urllib.parse
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from poisson_labs.server import client as one_client

CLIENT = "action"
CONTRACT = one_client.CONTRACT
TIMEOUT = 300.0


def home_folder() -> Path:
    return one_client.home_folder()


@dataclass
class Reply:
    status: int
    raw: bytes
    date: datetime | None

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def json(self) -> Any:
        try:
            return json.loads(self.raw.decode("utf-8")) if self.raw else None
        except (UnicodeDecodeError, ValueError):
            return None

    def sentence(self) -> str | None:
        held = self.json
        return held.get("sentence") if isinstance(held, dict) and isinstance(held.get("sentence"), str) else None

    def reason(self) -> str | None:
        held = self.json
        return held.get("reason") if isinstance(held, dict) and isinstance(held.get("reason"), str) else None


class Unreachable(Exception):
    """The local server could not be asked."""


class Lab:
    """The local server as the run asks it: `poisson_labs.server.client.Lab`, as `action`, and
    the server this process serves, when it serves one."""

    def __init__(self, lab: one_client.Lab, running: Any = None) -> None:
        self.lab, self.running = lab, running
        self.held: Any = None        # the home's lock, while this process serves the home

    def close(self) -> None:
        try:
            if self.running is not None:
                running, self.running = self.running, None
                running.close()
        finally:
            held, self.held = self.held, None
            _release(held)

    def call(self, method: str, path: str, body: Any = None, *, key: str | None = None, headers: dict[str, str] | None = None,
             query: dict[str, str] | None = None) -> Reply:
        target = path + ("?" + urllib.parse.urlencode(query) if query else "")
        if method == "GET":
            sent, key = None, None
        else:
            sent, key = (body if body is not None else {}), key or "poisson-github-" + uuid.uuid4().hex
        try:
            reply = self.lab.call(method, target, sent, timeout=TIMEOUT, key=key, headers=headers)
        except OSError:
            raise Unreachable() from None
        when = None
        if reply.date:
            try:
                when = email.utils.parsedate_to_datetime(reply.date).astimezone(UTC)
            except (TypeError, ValueError):
                when = None
        return Reply(reply.status, reply.raw, when)

    def get(self, path: str, **how: Any) -> Reply:
        return self.call("GET", path, **how)

    def post(self, path: str, body: Any = None, **how: Any) -> Reply:
        return self.call("POST", path, body, **how)

    def items(self, path: str, *, headers: dict[str, str] | None = None) -> tuple[list[Any], datetime | None]:
        """Every item of a list, every page, and the time the first page was answered."""
        out: list[Any] = []
        cursor, date, pages = None, None, 0
        while pages < 10_000:
            reply = self.get(path, query={"limit": "200", **({"cursor": cursor} if cursor else {})}, headers=headers)
            pages += 1
            held = reply.json
            if not reply.ok or not isinstance(held, dict) or not isinstance(held.get("items"), list):
                raise Unreachable()
            date = date or reply.date
            out += held["items"]
            cursor = held.get("next_cursor")
            if not isinstance(cursor, str) or not cursor:
                break
        return out, date


def q(name: str) -> str:
    return urllib.parse.quote(str(name), safe="")


def connect() -> Lab:
    """The home's running server when its address answers, else one served in this process for
    the length of the command (it writes no address file). `Unreachable` when neither can be."""
    home = home_folder()
    try:
        found = one_client.find(CLIENT, home=home, timeout=TIMEOUT)
    except ValueError:  # a home file that is not text: no address to ask
        found = None
    if found is not None:
        return Lab(found)
    # One server for a home. Every process that serves a home holds the home's lock, this one
    # and `poisson up`'s alike, so a second never serves the same home beside the first, each
    # with a worker of its own and each holding the month's cap on its own. While another
    # holds it, this check waits: for a server's address to answer, which it then asks, or for
    # the lock, when the other was a check that has closed.
    held = _wait_for_the_home(home)
    if isinstance(held, Lab):
        return held
    try:
        found = one_client.find(CLIENT, home=home, timeout=TIMEOUT)      # `poisson up` may have started meanwhile
    except ValueError:
        found = None
    if found is not None:
        _release(held)
        return Lab(found)
    try:
        lab = _serve_here(home)
    except BaseException:
        _release(held)
        raise
    lab.held = held
    return lab


LOCK_POLL = 0.5
#: How long a waiting check gives a server's address to answer, each time it looks.
ANSWER = 5.0


def _wait_for_the_home(home: Path) -> Any:
    """Take the home's lock for a check that serves in its own process, waiting while another
    process holds it. The lock, or `None` where there is no file lock to take, or the server
    to ask when one's address answers while this check waits."""
    from poisson_labs.server import _files as files

    while True:
        held = files.take_home(home)
        if held is not files.HELD_ELSEWHERE:
            return held
        try:
            found = one_client.find(CLIENT, home=home, timeout=ANSWER)
        except ValueError:
            found = None
        if found is not None:
            return Lab(found)
        time.sleep(LOCK_POLL)


def _release(held: Any) -> None:
    from poisson_labs.server import _files as files

    files.release_home(held)


def _serve_here(home: Path) -> Lab:
    from poisson_labs import server
    from poisson_labs.server import _files as files

    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        running = server.serve(home=home, port=0, clock=lambda: datetime.now(UTC))
    except OSError:
        raise Unreachable() from None
    token, install = files.read_token(home), files.ensure_install(home)
    found = one_client._ADDRESS.fullmatch(str(running.address))
    if token is None or found is None:
        running.close()
        raise Unreachable()
    return Lab(one_client.Lab(int(found.group(1)), token, install, CLIENT, home), running)
