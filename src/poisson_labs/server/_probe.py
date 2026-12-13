"""Asking whether a local server is running, for `poisson up`, `poisson down` and `poisson
doctor`.

The address file is read, and the loopback address it names is asked `GET /health` and
`GET /contract`, each with the two headers every call carries and a one-second limit. Nothing is
started and nothing is written. An address file that names anything but the loopback address is
never called.

A call has three outcomes: an answer; nothing listens at the port (the connection is refused or
dropped), so no server is there; or the call is taken and no answer comes within the limit, so a
server is there but busy. `reach` and `reach_health` keep the last two apart, for `up` and `down`,
which must not treat a busy server as gone; `ask` and `health` give `None` for both.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

ADDRESS_NAME = "service.address"
HOME_VARIABLE = "POISSON_LAB_HOME"
CONTRACT = "1.1"
_ADDRESS = re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/api/v1")


def home_folder() -> Path:
    given = os.environ.get(HOME_VARIABLE)
    return Path(given) if given else Path(os.path.expanduser("~")) / ".poisson" / "lab"


def read_address(home: Path) -> tuple[str | None, int | None] | None:
    """The address file's line and the port it names: `None` when there is no file, and a port
    of `None` when the file names no loopback address of the server's form."""
    try:
        with open(home / ADDRESS_NAME, "rb") as handle:
            line = handle.read(512).decode("utf-8", "replace").strip()
    except OSError:
        return None
    found = _ADDRESS.fullmatch(line)
    if found is None or not 1 <= int(found.group(1)) <= 65535:
        return None, None
    return line, int(found.group(1))


class _Slow:
    """What `reach` gives when the call is taken and no answer comes in time."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "SLOW"


#: The one value `reach` and `reach_health` give for a server that is there and does not answer
#: within the limit.
SLOW = _Slow()


def reach(port: int, path: str, *, timeout: float = 1.0, token: str | None = None,
          method: str = "GET") -> tuple[int, Any] | None | _Slow:
    """One call to the loopback address: its status and its JSON body (`None` when the body is
    no JSON object); `None` when nothing listens at the port; `SLOW` when the call is taken and
    no answer comes within `timeout`. No proxy is used, and no redirect followed."""
    import http.client

    headers = {"X-Poisson-Client": "cli", "X-Poisson-Contract": CONTRACT, "Host": f"127.0.0.1:{port}"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if method != "GET":
        headers["Content-Length"] = "0"
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request(method, path, headers=headers)
        reply = connection.getresponse()
        data = reply.read(1024 * 1024)
        status = reply.status
    except TimeoutError:
        return SLOW
    except (OSError, http.client.HTTPException):
        return None
    finally:
        connection.close()
    try:
        body = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        body = None
    return status, body if isinstance(body, dict) else None


def ask(port: int, path: str, *, timeout: float = 1.0, token: str | None = None, method: str = "GET") -> tuple[int, Any] | None:
    """One call to the loopback address, as `reach` makes it, with `None` both when nothing
    listens and when no answer comes in time."""
    answered = reach(port, path, timeout=timeout, token=token, method=method)
    return None if isinstance(answered, _Slow) else answered


def reach_health(port: int, *, timeout: float = 1.0) -> dict[str, Any] | None | bool | _Slow:
    """The lab's own health document from this port; `None` when nothing listens; `SLOW` when no
    answer comes within `timeout`; `False` when something answers that is not the lab's server."""
    answered = reach(port, "/api/v1/health", timeout=timeout)
    if answered is None or isinstance(answered, _Slow):
        return answered
    status, body = answered
    if status == 200 and body is not None and body.get("schema") == "poisson.api.health/1" and body.get("ok") is True:
        return body
    return False


def health(port: int, *, timeout: float = 1.0) -> dict[str, Any] | None | bool:
    """The lab's own health document from this port; `None` when nothing answers in time;
    `False` when something answers that is not the lab's server."""
    found = reach_health(port, timeout=timeout)
    return None if isinstance(found, _Slow) else found


def state(home: Path | None = None) -> dict[str, Any]:
    """The server's state as `poisson doctor` reports it: `state`, `address`, `started_at`,
    `contract`, `version`, each `None` where it does not apply."""
    out: dict[str, Any] = {"state": "stopped", "address": None, "started_at": None, "contract": None, "version": None}
    held = read_address(home_folder() if home is None else home)
    if held is None:
        return out
    address, port = held
    out.update(state="not_answering", address=address)
    if port is None:
        return out
    found = health(port)
    if found is None:
        return out
    served = ask(port, "/api/v1/contract") if found is not False else None
    document = served[1] if served is not None and served[0] == 200 else None
    backend = document.get("backend") if document is not None else None
    if found is False or document is None or document.get("schema") != "poisson.api.contract/1" or not isinstance(backend, dict):
        out["state"] = "other_program"
        return out
    out.update(state="running", started_at=found.get("started_at") if isinstance(found.get("started_at"), str) else None,
               contract=document.get("contract") if isinstance(document.get("contract"), str) else None,
               version=backend.get("version") if isinstance(backend.get("version"), str) else None)
    return out


def line(found: dict[str, Any]) -> str:
    """`doctor`'s one line for the server."""
    address = found.get("address")
    port = _ADDRESS.fullmatch(address).group(1) if isinstance(address, str) and _ADDRESS.fullmatch(address) else None
    where = f"localhost:{port}" if port else "the address in its file"
    if found["state"] == "running":
        since = found.get("started_at") or ""
        clock = f" since {since[11:16]} UTC" if len(since) >= 16 else ""
        return f"running at {where}{clock} · contract {found.get('contract')}"
    if found["state"] == "not_answering":
        return f"not answering at {where} · poisson up"
    if found["state"] == "other_program":
        return f"another program answers at {where} · poisson up --port N"
    return "stopped · poisson up"
