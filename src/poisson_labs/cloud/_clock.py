"""The time, and waiting. Nothing else in this package reads a clock or sleeps."""

from __future__ import annotations

import time
from datetime import UTC, datetime


#: A clock that also runs while the machine sleeps, which `time.monotonic` does not on every system.
_RUNS_ON = getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)


def monotonic() -> float:
    return time.clock_gettime(_RUNS_ON)


def now() -> datetime:
    return datetime.now(UTC)


def sleep(seconds: float) -> None:
    time.sleep(seconds)
