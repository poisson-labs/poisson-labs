"""F11's tests: local runs, the open harness, the gateway and the tape.

Every test starts by importing the three modules F11's build adds. Before the build that import
fails inside the test's own call, so each test fails with the one reason and none errors at
collection or in a fixture: no fixture here does anything until the modules are there.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any, Iterator

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "f0_server"))      # the server's own tests' support: a lab through the loader

MODULES = ("poisson_labs.runs", "poisson_labs.tape", "poisson_labs.harness")

LANES = (("unit", "in process, or the harness's rollout on golden inputs"),
         ("server", "through the local server's loader, on F11's own fixture system"),
         ("git", "real git in a temporary checkout"),
         ("recorder", "the gateway against stand-in hosts on loopback"),
         ("prove", "real Prove on a fixture system that calls no model"))


def built() -> bool:
    """Whether F11's modules are there to import. Before the build they are not, and then no
    fixture here does anything: the test's own call fails, for the one reason."""
    try:
        for module in MODULES:
            importlib.import_module(module)
    except ImportError:
        return False
    return True


def pytest_configure(config: pytest.Config) -> None:
    for lane, what in LANES:
        config.addinivalue_line("markers", f"{lane}: {what}")
    config.addinivalue_line("markers", "waits(what): red on a right build until `what` is released (README)")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    for module in MODULES:
        importlib.import_module(module)


@pytest.fixture
def benches(tmp_path: Path) -> Iterator[Any]:
    """Make a bench: a system on disk, loopback hosts, a job's folder. `None` before the build."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        if not built():
            return None
        import f11_support

        bench = f11_support.Bench(tmp_path / f"bench{len(made)}", **options)
        made.append(bench)
        return bench

    yield make
    for bench in reversed(made):
        bench.shut()


@pytest.fixture
def bench(benches: Any) -> Any:
    return benches()


#: The tests that hold what a live plan says before anything is measured, and measure by a smoke
#: of their own: their world starts with no conversation on record and lays none.
UNMEASURED = ("test_f11_71_a_live_runs_estimate_is_the_costliest_earlier_conversation",)


@pytest.fixture
def worlds(tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[Any]:
    """Make a world: the local server through its loader, on F11's fixture system."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        if not built():
            return None
        import f11_world

        options.setdefault("measured", request.node.originalname not in UNMEASURED)
        world = f11_world.World(tmp_path / f"world{len(made)}", **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()


@pytest.fixture
def world(worlds: Any) -> Any:
    return worlds()
