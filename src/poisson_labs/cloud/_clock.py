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


def stamp(at: datetime | None = None) -> str:
    """A moment, or now, in UTC and cut to the whole second: the form every time of the lab's own is kept in."""
    return (at or now()).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def when(text: object) -> datetime | None:
    """A kept time, to be compared as a time; `None` for a text that is none, or that names no zone."""
    if not isinstance(text, str):
        return None
    try:
        at = datetime.fromisoformat(text)
        return None if at.tzinfo is None else at.astimezone(UTC)
    except (ValueError, OverflowError):
        return None
