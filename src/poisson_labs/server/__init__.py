"""The lab's local server: the one API on the loopback address, served from the user's files.

    running = serve(home=folder, port=7878, clock=now)
    running.address          # http://127.0.0.1:7878/api/v1
    running.close()          # stops serving, and stops a running job as `poisson down` does

`poisson up` and `poisson down` are the two commands that start and stop it
(`poisson_labs.server.command`). Importing this module starts nothing: no thread, no socket, no
file. Everything it serves is read from the user's files and the tools' documents when a call
asks; every number is a tool's. It keeps the ten kinds of file the contract's calls need and
two of its own, listed in `_files`: the wordings a person asked a model for (`wording/`) and
`server.log`, written when a wording fails. It serves on the loopback address only. It opens
a connection in two places and no others: a job's gateway sends the system's calls to the
hosts the setup file names, and the wording call asks the wording model, an API model only
when a person asks for it. It needs nothing beyond the standard library, the tools it reads
and the lab's own modules. It answers contract 1.3.

The engines that are other modules' are in `poisson_labs.server.engines`.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import datetime
from typing import Any

__all__ = ["serve"]


def serve(*, home: str | os.PathLike[str], port: int, clock: Callable[[], datetime]) -> Any:
    """Serve the home folder `home` on `127.0.0.1:<port>`, and return at once.

    `clock` is the one function the server reads the time through: it returns the time in UTC,
    with its zone. What is returned has `address`, ending `/api/v1`, and `close()`. Serving again
    with the same arguments is a restart: everything is read again from the files.

    The token and the install id are written when the home folder holds none. The address file
    is `poisson up`'s to write, never this function's. A port another program holds is an
    `OSError`."""
    from pathlib import Path

    from . import _http

    return _http.start(Path(os.fspath(home)), int(port), clock)
