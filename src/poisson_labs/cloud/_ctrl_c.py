"""Ctrl-C, taken only where a command can still end with a true line.

While the door is open Ctrl-C raises `KeyboardInterrupt`, as it does anywhere, and shuts the door
behind it. While it is shut Ctrl-C is noted and nothing is raised. A command shuts it round what
must be done whole: a token and its account, and a removal and the line that says so."""

from __future__ import annotations

import signal
import threading
from collections.abc import Iterator
from contextlib import contextmanager

_open, _struck = True, False


def _taken(number: int, frame: object) -> None:
    global _open, _struck
    if _open:
        _open = False
        raise KeyboardInterrupt
    _struck = True


@contextmanager
def guarded() -> Iterator[None]:
    """One command, from its first line to its last. A program started with Ctrl-C ignored, or with
    a way of its own to take it, keeps that."""
    global _open, _struck
    ours = threading.current_thread() is threading.main_thread() and signal.getsignal(signal.SIGINT) is signal.default_int_handler
    if ours:
        _open, _struck = True, False
        signal.signal(signal.SIGINT, _taken)
    try:
        yield
    finally:
        if ours:
            signal.signal(signal.SIGINT, signal.default_int_handler)


def shut() -> None:
    global _open
    _open = False


def struck() -> bool:
    """Whether Ctrl-C came while the door was shut. It counts until the command that took it has ended."""
    return _struck and signal.getsignal(signal.SIGINT) is _taken


def open_again() -> None:
    """Open the door, and take the Ctrl-C that came while it was shut."""
    global _open
    _open = True
    if struck():
        _taken(signal.SIGINT, None)


def open_for_another() -> None:
    """Open the door for a Ctrl-C still to come: one that came before was acted on."""
    global _open, _struck
    _open, _struck = True, False
