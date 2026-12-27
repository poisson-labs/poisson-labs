"""One worked example of `poisson-tasks.test-summary/1`: what C40's `POST` takes of a run of a task set.

A summary is made from the report of a run, by allowlist: the report itself is never sent. It is written in one way, so
that any two programs make the same bytes of the same report. `task_summary.json` is one summary, whole, for a program
that writes one or reads one to be held to.

Its report has a time limit of 2.5005 seconds, one attempt of 1.005 seconds and a set named `rückzahlungen "nord"`. So
the example holds each place where two writers can part: a letter outside ASCII, written as itself; a quotation mark,
escaped; no space between parts, and no line end after the last brace; and seconds as whole milliseconds,
`floor(seconds * 1000 + 0.5)`, which are 2501 and 1005.
"""

from __future__ import annotations

from pathlib import Path

SCHEMA = "poisson-tasks.test-summary/1"
#: The example's size in bytes, and its SHA-256: of the bytes as they are sent.
SIZE = 780
SHA256 = "68f207c54ccb7e53f0296d539b0e127e854fd39e3ee7368148442175598b059c"


def example() -> Path:
    """The path of the worked example. Read it as bytes: its digest is of the bytes."""
    return Path(__file__).resolve().parent / "task_summary.json"
