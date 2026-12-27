"""Which agent a run ran: the tests of the agent version on every run the lab makes.

Every test runs on a repository made for it in its own scratch folder, with a home folder of its
own, an agent that calls no model, and a git that reaches no network.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
for _folder in (HERE.parent / "contract", HERE.parent / "f5_words", HERE.parent / "f0_server", HERE.parent / "f11_runs", HERE.parent / "f22_workflows", HERE):
    sys.path.insert(0, str(_folder))


@pytest.fixture
def desks(tmp_path: Path) -> Callable[..., Any]:
    """Makes a desk's repository, with no server."""
    import f21_repos

    made: list[Any] = []

    def make(**options: Any) -> Any:
        made.append(f21_repos.Desk(tmp_path / f"desk{len(made)}", **options))
        return made[-1]

    return make


@pytest.fixture(scope="module")
def shared(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Any]:
    """Makes the one world a file's tests share. It is closed after the file's last test."""
    import f21_world

    made: list[Any] = []

    def make(**options: Any) -> Any:
        assert not made, "a file shares one world"
        made.append(f21_world.World(tmp_path_factory.mktemp("shared") / "world", **options))
        return made[0]

    yield make
    for world in made:
        world.close()


@pytest.fixture
def worlds(tmp_path: Path) -> Iterator[Any]:
    """Makes a world of a test's own, closed after the test."""
    import f21_world

    made: list[Any] = []

    def make(**options: Any) -> Any:
        made.append(f21_world.World(tmp_path / f"world{len(made)}", **options))
        return made[-1]

    yield make
    for world in reversed(made):
        world.close()


@pytest.fixture(autouse=True)
def _own_store(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    """A test with no server reads no store the machine's environment names."""
    if "worlds" not in request.fixturenames and "shared" not in request.fixturenames and os.environ.get("POISSON_PROVE_STORE"):
        monkeypatch.delenv("POISSON_PROVE_STORE")
