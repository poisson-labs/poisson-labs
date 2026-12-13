"""The demo recording's tests (DR.1 to DR.44; README.md).

Every test starts by importing the module under test, inside the test's own call and not in a
fixture. Without the module that import fails there, so each test is a plain failure with the one
reason and none errors at collection or in a fixture: no fixture here does anything until the
module is there.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
for folder in (HERE.parent / "f0_server", HERE.parent / "f11_runs", HERE.parent / "keyless_demo", HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

MODULE = "poisson_labs.demo_recording"
#: The version the stand-in Prove prints for the two shared jobs: not the one a build might write by hand.
PROVE_VERSION = "0.5.3"

LANES = (("unit", "in process: the plan's lines, the manifest's checker"),
         ("server", "through the local server's loader, with the stand-in Prove and a scripted provider behind the real gateway"),
         ("git", "real git, a temporary repository"),
         ("prove", "real Prove 0.5.0 on a scripted provider, at $0"),
         ("paid", "the paid recording, read afterwards at $0; never run here"))


def built() -> bool:
    """Whether the module is there to import. When it is not, no fixture
    here does anything: the test's own call fails, for the one reason."""
    try:
        importlib.import_module(MODULE)
    except ImportError:
        return False
    return True


def pytest_configure(config: pytest.Config) -> None:
    for lane, what in LANES:
        config.addinivalue_line("markers", f"{lane}: {what}")
    config.addinivalue_line("markers", "waits(what): frozen and red on a right build until `what` exists (README.md)")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module(MODULE)


#: The tests of this module hold what a plan says before anything is measured, and measure by
#: their own smokes: their worlds start with no conversation on record.
UNMEASURED = ("test_dr_priced",)


@pytest.fixture
def worlds(tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[Any]:
    """Make a world: the local server through its loader, the fork checkout registered, the
    stand-in Prove that runs each job's spec. `None` without the module."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        if not built():
            return None
        import dr_support

        options.setdefault("measured", request.module.__name__.rsplit(".", 1)[-1] not in UNMEASURED)

        world = dr_support.World(tmp_path / f"world{len(made)}", **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()


@pytest.fixture
def world(worlds: Any) -> Any:
    return worlds()


def _once(tmp: Path, **how: Any) -> Any:
    """One job run to its end in a world of its own, read whole, and the world closed: what the
    tests that only read a finished job share. Key-shaped markers are planted round it, and the
    network is made to raise for everything but loopback, in the server and in every child."""
    if not built():
        return None
    import dr_read
    import dr_support

    world = dr_support.World(tmp / "world", plant_keys=True, netoff=True)
    try:
        world.how(version=PROVE_VERSION)
        return dr_read.run_once(world, **how)
    finally:
        world.close()


@pytest.fixture(scope="session")
def recording(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """A recording that passed every gate, made once: 3 scenarios, 30 a side."""
    return _once(tmp_path_factory.mktemp("recording"))


@pytest.fixture(scope="session")
def pilot(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """A pilot run to its end, made once: 3 scenarios, 2 a side."""
    return _once(tmp_path_factory.mktemp("pilot"), pilot=True)
