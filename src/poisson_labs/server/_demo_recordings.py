"""The demo recording's job kind: an internal kind of the local server, `demo_recording`, that
records the keyless demo's two sides.

It adds no call. Its plan is made by `POST /systems/{system}/plans` (`_calls.make_plan`, which
hands the kind to `poisson_labs.demo_recording`), started by the plan's start with a person's
`y`, and its job is run from here by its kind. The kind is refused to the `mcp` and `action`
clients, and is named by no tool, chat command, page or `poisson` word.

    <home>/jobs/<job>/job.json    kind `demo_recording`, with its own `demo_recording` block
    <home>/jobs/<job>/demo.json   `poisson.demo/1`, when every gate passed and the job is no pilot
"""

from __future__ import annotations

import importlib
from typing import Any

ROUTES: dict[tuple[str, str], tuple[Any, str | None, bool, tuple[str, ...]]] = {}


def run_demo_recording(worker: Any, name: str, held: dict[str, Any]) -> None:
    """The `demo_recording` job: `poisson_labs.demo_recording` runs and ends it, in the worker's thread."""
    importlib.import_module("poisson_labs.demo_recording").run(worker, name, held)


JOBS: dict[str, Any] = {"demo_recording": run_demo_recording}
CHANGES: tuple[str, ...] = ()


def served() -> tuple[str, ...]:
    """The kind adds no call of its own."""
    return ()
