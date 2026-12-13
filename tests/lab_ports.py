"""The port a test box gives the lab's local server, so that no test run takes 7878.

`poisson up` with no `--port` (and so the chat's first run, `init`, `setup`, `approve`, `open` and
the MCP tools, which all start the server that way) takes its port from `POISSON_LAB_TEST_PORT`
when it is set. A box puts `lab_port()` there for every child it starts, and stops every server
started in it when its test ends.

When `POISSON_LAB_PORT_BASE` names the first of a thousand ports kept for this run (a test runner
that runs several suites side by side sets it, so their ports never meet), the port comes from
that range: a hundred for each pytest worker, the next free one each time. Otherwise the system
is asked for a free port: bind to port 0, read it, close.

Not a test module: the folders that use it put this folder on their import path.
"""

from __future__ import annotations

import itertools
import os
import socket

#: The variable `poisson up` reads its port from when it is given none.
TEST_PORT_VARIABLE = "POISSON_LAB_TEST_PORT"
#: The first of a thousand ports kept for this run, when a test runner keeps some.
BASE_VARIABLE = "POISSON_LAB_PORT_BASE"
#: How many ports one run is given, and how many of them one pytest worker takes.
SPAN = 1000
PER_WORKER = 100

_taken = itertools.count()


def _free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _worker() -> int:
    name = os.environ.get("PYTEST_XDIST_WORKER", "")
    return int(name[2:]) if name.startswith("gw") and name[2:].isdecimal() else 0


def lab_port() -> int:
    """A port nothing listens on, for one box's lab server."""
    base = os.environ.get(BASE_VARIABLE, "").strip()
    if base.isdecimal() and base.isascii():
        first = int(base) + (_worker() * PER_WORKER) % SPAN
        for _ in range(PER_WORKER):
            port = first + next(_taken) % PER_WORKER
            if 1024 <= port <= 65535 and _free(port):
                return port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])
