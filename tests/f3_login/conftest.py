"""The tests of signing in: every test gets a machine of its own, and no test reaches a network, an
account or the real keychain (`f3_support`)."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from f3_support import Box, StandIn  # noqa: E402


@pytest.fixture
def box(tmp_path: Path) -> Iterator[Box]:
    made = Box(tmp_path / "machine")
    try:
        yield made
    finally:
        made.close()


@pytest.fixture
def cloud(box: Box) -> StandIn:
    """The stand-in cloud, over plain `http` on this machine."""
    return box.cloud()
