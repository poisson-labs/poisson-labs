"""What every test folder shares: nothing a test starts outlives the run.

It imports nothing of the lab, so a folder's tests fail for their own reason where a module is
missing.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

HERE = str(Path(__file__).resolve().parent)
if HERE not in sys.path:
    sys.path.append(HERE)


@pytest.fixture(scope="session", autouse=True)
def nothing_left_running(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """What the tests leave running in this run's temporary folder is stopped when the run ends,
    also when it is killed (`leftovers.py`): the local server is in a session of its own, and
    `poisson down` is not run after a kill."""
    from leftovers import watching

    with watching(tmp_path_factory.getbasetemp()):
        yield
