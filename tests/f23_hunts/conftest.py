"""The tests of a Break hunt's result record, and of the command that writes it to a folder.

Most of them run on a real hunt: Break's own `desk` example, whose agent is scripted and calls no
model, hunted by the installed Break in a folder made for the test, with a local server of the
test's own. The others run on the shared contract's fixture, as the server's own tests do.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
for _folder in (HERE.parent / "contract", HERE.parent / "f0_server", HERE):
    sys.path.insert(0, str(_folder))


@pytest.fixture
def labs(tmp_path: Path) -> Iterator[Any]:
    """Makes a lab of the shared contract's fixture, served in this process. Closed after the test."""
    from f0_support import Lab

    made: list[Any] = []

    def make(scene: str = "base", **options: Any) -> Any:
        made.append(Lab(tmp_path / f"lab{len(made)}", scene, **options))
        return made[-1]

    yield make
    for lab in reversed(made):
        lab.close()
