"""Plans and a comparison that version 0.1.4 made and kept, as its server wrote them.

`kept/0.1.4` was written by the released wheel of 0.1.4, not by hand: its server planned and ran
on the system of `f6p_recorded.py`, with the runs of `DATED` and an edit to `agent/refunds.py`.
Five of the eight scenarios were not seen to reach the edit. The plans hold no count of
conversations and no day for them.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import f6p_support as s
from poisson_contract_tests.plugin import TEST_INSTALL

KEPT = Path(__file__).resolve().parent / "kept" / "0.1.4"
#: A clock some seconds after the plans were made: a plan holds for a day.
NOW = "2026-12-26T21:54:20Z"
#: A comparison of three scenarios, with the five not seen left out.
WAITING = "cs-agents-compare-16"
#: The same, which was run.
RAN = "cs-agents-compare-13"
#: One whose two scenarios a person named, one of every scenario, and an experiment on one part.
NAMED = "cs-agents-compare-14"
EVERY = "cs-agents-compare-15"
ON_A_PART = "cs-agents-experiment-1"


def plan(name: str) -> dict[str, Any]:
    """A plan as 0.1.4 served it."""
    return json.loads((KEPT / "plans" / f"{name}.json").read_text(encoding="utf-8"))["plan"]


def clock(folder: Path) -> None:
    manifest = folder / "fixture.json"
    doc = json.loads(manifest.read_text(encoding="utf-8"))
    doc["clock"]["now"] = NOW
    manifest.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def lay(world: Any) -> None:
    """Put the kept files in the home of a server, and start the server again on it."""
    home = world.backend.home
    for file in (KEPT / "plans").iterdir():
        assert not (home / "plans" / file.name).exists(), file.name
        shutil.copyfile(file, home / "plans" / file.name)
    for folder in (KEPT / "jobs").iterdir():
        shutil.copytree(folder, home / "jobs" / folder.name)
    world.backend.restart()
    # A command takes a server for this home's own when it started before the home names its address.
    s.write_home(world.home, world.backend.address, world.backend.token, install=TEST_INSTALL)
