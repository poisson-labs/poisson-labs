"""`poisson-team VERB` (the image's entrypoint) and `python -m poisson_team VERB` (README).

    deploy | stop | start | upgrade | remove | status   [--folder DIR]   the deploy verbs
    login                                              a new passphrase (POISSON_TEAM_DATA)
    health                                             the `lab` container's health check
    lab | edge                                         the two containers' own commands

and three that deploy runs in a short-lived container of the same image: `_read PATH` (a
checkout, read-only), `_port N` (whether a host port is free) and `_rmdir PATH`.
"""

from __future__ import annotations

import json
import os
import socket
import sys


def _port(argv: list[str]) -> int:
    try:
        port = int(argv[0])
        with socket.socket() as one:
            one.bind(("0.0.0.0", port))
        return 0
    except (OSError, ValueError, IndexError):
        return 1


def main(argv: list[str]) -> int:
    if not argv:
        sys.stderr.write("usage: poisson-team deploy|stop|start|upgrade|remove|status|login|health [--folder DIR]\n")
        return 2
    verb, rest = argv[0], argv[1:]
    if verb in ("deploy", "stop", "start", "upgrade", "remove", "status"):
        from . import deploy
        return deploy.main(verb, rest)
    if verb == "login":
        from . import login
        return login.main(rest)
    if verb == "health":
        from . import health
        return health.main(rest)
    if verb == "lab":
        from . import lab
        return lab.main(rest)
    if verb == "edge":
        from . import edge
        return edge.main(rest)
    if verb == "_read" and len(rest) == 1:
        from . import deploy
        sys.stdout.write(json.dumps(deploy.read_checkout(rest[0])) + "\n")
        return 0
    if verb == "_port":
        return _port(rest)
    if verb == "_rmdir" and len(rest) == 1:
        try:
            os.rmdir(rest[0])
            return 0
        except OSError:
            return 1
    sys.stderr.write(f"poisson-team: {verb} is not a verb.\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
