"""Jobs that wait their turn, for a test of what a job does when something changed meanwhile."""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from typing import Any


@contextlib.contextmanager
def waiting(backend: Any) -> Iterator[list[str]]:
    """Every job started in the block waits, as behind a run that is going on, and the list names
    them. They are given to the worker as the block ends, in the order they were started."""
    worker = backend._running.lab.worker
    held: list[str] = []
    worker.submit = held.append
    try:
        yield held
    finally:
        del worker.submit
        for name in held:
            worker.submit(name)
