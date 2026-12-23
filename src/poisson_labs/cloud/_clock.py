"""The time, and waiting. Nothing else in this package reads a clock or sleeps."""

from __future__ import annotations

import time
from datetime import UTC, datetime


def monotonic() -> float:
    return time.monotonic()


def now() -> datetime:
    return datetime.now(UTC)


def sleep(seconds: float) -> None:
    time.sleep(seconds)
