"""Whether a person is at a terminal, and one line read from it."""

from __future__ import annotations

import os
import sys


def at_terminal() -> bool:
    try:
        return os.isatty(sys.stdin.fileno()) and os.isatty(sys.stdout.fileno())
    except (OSError, ValueError):
        return False


def typed_line() -> str | None:
    """One line typed at the terminal, as it was typed but for its Enter. `None` at the end of input,
    also where something was typed before it: what no Enter ended is no answer. It is read a byte at a
    time, so a line typed ahead stays for the next question."""
    data = b""
    fd = sys.stdin.fileno()
    while not data.endswith(b"\n"):
        got = os.read(fd, 1)
        if not got or got == b"\x04":
            return None
        data += got
    return data.decode("utf-8", "replace").rstrip("\r\n")
