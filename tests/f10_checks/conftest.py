"""F10's tests: the lab's pull request checks (PR.1 to PR.77).

Every test starts by looking for the two modules under test, inside the test's own call and
not in a fixture, so that without them each test is a plain failure with one reason:
`poisson_labs.github` is missing.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
for folder in (HERE.parent / "f0_server", HERE.parent / "f7_downstream", HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

#: Looked for, not imported, so nothing of the code under test runs before the test's own call.
MODULES = ("poisson_labs.github", "poisson_labs.result_file")
LANES = (("unit", "lane U: in process"),
         ("workflow", "lane W: the workflow file and setup, as text and at a pseudo-terminal"),
         ("git", "lane G: real temporary repositories"),
         ("run", "lane N: `poisson github run` against the stand-in GitHub and a stand-in local server"),
         ("server", "lane S: the lab's own local server through its loader, with the shared stand-in Prove"),
         ("journey", "lane E: journey G end to end on the sandbox"),
         ("waits", "red on a correct build until something outside this module lands (README)"))


def missing(*names: str) -> None:
    importlib.import_module("poisson_labs")
    for name in names:
        if importlib.util.find_spec(name) is None:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)


def built() -> bool:
    try:
        missing(*MODULES)
    except ImportError:
        return False
    return True


def pytest_configure(config: pytest.Config) -> None:
    for lane, what in LANES:
        config.addinivalue_line("markers", f"{lane}: {what}")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    missing(*MODULES)
    importlib.import_module("poisson_labs.words")


@pytest.fixture
def scenes(tmp_path: Path) -> Iterator[Any]:
    """Makes lane N's scene (`f10_support.Scene`). Without the modules under test none is made:
    the test's own call fails first, for the one reason."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        if not built():
            return None
        from f10_support import Scene

        scene = Scene(tmp_path / f"scene{len(made)}", **options)
        made.append(scene)
        return scene

    yield make
    for scene in reversed(made):
        scene.close()


@pytest.fixture
def scene(scenes: Any) -> Any:
    return scenes()


@pytest.fixture
def worlds(tmp_path: Path) -> Iterator[Any]:
    """Makes lane S's world (`f10_world.World`): the contract fixture served by the lab's own
    local server through its loader, the shared stand-in Prove, and a runner pointed at it."""
    made: list[Any] = []

    def make(scene: str = "base", **options: Any) -> Any:
        if not built():
            return None
        from f10_world import World

        world = World(tmp_path / f"world{len(made)}", scene, **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()


@pytest.fixture
def world(worlds: Any) -> Any:
    return worlds()
