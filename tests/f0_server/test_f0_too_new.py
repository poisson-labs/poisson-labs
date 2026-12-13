"""The server's reading of a tool document that is not the one it reads: the reason, and for a
newer major of the tool's own family the sentence it builds.

The server is where the tool ran, so it names the version installed in its own environment and
pins back to the version this release was tested with. It hands the sentence on (`not_read`, a
plan's `not_ready`, a job's last line, the runs list's 503), and no client builds another.
"""

from __future__ import annotations

import importlib
from typing import Any

import pytest

DIFF, SWEEP, CHECK, RUNS = (f"poisson-prove.{verb}/1" for verb in ("diff", "sweep", "check", "runs"))


def _tools() -> Any:
    return importlib.import_module("poisson_labs.server._tools")


def _pin(tool: str) -> str:
    return str(importlib.import_module("poisson_labs._tested").TESTED[tool])


@pytest.mark.parametrize("reads", [DIFF, SWEEP, CHECK, RUNS])
def test_a_newer_major_carries_the_sentence_with_the_installed_and_the_tested_version(monkeypatch: pytest.MonkeyPatch, reads: str) -> None:
    t = _tools()
    monkeypatch.setattr(t, "installed", lambda name: {"poisson-prove": "0.7.3"}.get(name))
    found = reads.replace("/1", "/2")
    said = (f'poisson-prove 0.7.3 printed {found}, and this poisson-labs reads {reads}; a newer poisson-labs may read it. '
            f'run: pip install "poisson-prove=={_pin("poisson-prove")}"')
    assert t.not_read(found, reads) == {"reason": "tool_too_new", "found": found, "sentence": said}
    assert t.unread(found, reads) == ("tool_too_new", said)


@pytest.mark.parametrize("found", ["acme.diff/2", "poisson-prove.diffs/1", "poisson-prove.diff", "poisson-prove.diff/0", "poisson-prove.sweep/2", None, 3])
def test_any_other_id_is_schema_with_no_sentence(found: Any) -> None:
    t = _tools()
    assert t.not_read(found, DIFF) == {"reason": "schema", "found": found if isinstance(found, str) else None}
    assert t.unread(found, DIFF) == ("schema", None)


def test_the_installed_version_is_read_from_the_tools_metadata() -> None:
    """Not made up, and not the tested version: what this environment holds."""
    from importlib import metadata

    said = _tools().not_read("poisson-prove.diff/2", DIFF)["sentence"]
    assert said.startswith(f"poisson-prove {metadata.version('poisson-prove')} printed poisson-prove.diff/2, ")
    assert said.endswith(f'run: pip install "poisson-prove=={_pin("poisson-prove")}"')


def test_an_id_outside_the_seven_is_never_too_new() -> None:
    assert _tools().not_read("poisson-trace.fix-check/3", "poisson-trace.fix-check/2") == {"reason": "schema", "found": "poisson-trace.fix-check/3"}
