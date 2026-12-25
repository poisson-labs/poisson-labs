"""What a run measured: the tests of a run's record, of a system in a folder of a larger
repository, and of the export of a commit (F22.111, F22.112, F22.121).

Every test runs on repositories made for it in its own scratch folder, with a home folder of its
own and a git that reaches no network (`f22_world.py`).
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
for _folder in (HERE.parent / "f0_server", HERE.parent / "f11_runs", HERE):
    sys.path.insert(0, str(_folder))


@pytest.fixture
def worlds(tmp_path: Path) -> Iterator[Any]:
    """Makes a world: the local server through its loader, on a stand-in system in a repository
    of its own. Every world made is closed after the test."""
    import f22_world

    made: list[Any] = []

    def make(**options: Any) -> Any:
        world = f22_world.World(tmp_path / f"world{len(made)}", **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()
