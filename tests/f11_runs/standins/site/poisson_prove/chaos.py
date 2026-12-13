"""The stand-in for `poisson_prove.chaos`: `position(name, attempt=1)`, which does nothing here
but keep the names it was entered with, so a test can see the entry ran inside one."""

from __future__ import annotations

import contextlib
from typing import Iterator

ENTERED: list[tuple[str, int]] = []


@contextlib.contextmanager
def position(name: str, attempt: int = 1) -> Iterator[None]:
    ENTERED.append((name, attempt))
    yield
