"""The `lab` container's health check: `poisson-team health`, run inside the container on
its own loopback, so no address answers anything without the login but the sign-in page.
Healthy once the systems are registered, the lab's local server answers its health call, and
the gate takes a connection."""

from __future__ import annotations

import socket

from . import GATE_PORT
from . import lab


def main(argv: list[str]) -> int:
    if not lab.READY.exists():
        return 1
    if not lab.f0_healthy():
        return 1
    try:
        with socket.create_connection(("127.0.0.1", GATE_PORT), timeout=5):
            pass
    except OSError:
        return 1
    return 0
