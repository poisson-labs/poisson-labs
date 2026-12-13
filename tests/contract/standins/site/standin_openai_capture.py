"""A stand-in capture package: it provides the instrumentors named `openai` and `requests`, and
records nothing.

The tests' setup files name `[capture] instrument = ["openai"]`, and one names `requests` beside
it. An instrument is installed
when a distribution provides an entry point of that name in the group
`opentelemetry_instrumentor`, which the distribution beside this file does
(`standin_openai_capture-0.0.0.dist-info/entry_points.txt`). With this folder on the import path
the instrument reads as installed, as it does on a machine that has the real package, and no
real instrumentation is needed to run the tests.

Turning it on patches nothing, so a run captures exactly what it captured without it.
"""

from __future__ import annotations

from typing import Any


class Instrumentor:
    """The two calls a capture makes of an instrumentor. Neither does anything."""

    def instrument(self, **options: Any) -> None:
        return None

    def uninstrument(self, **options: Any) -> None:
        return None
