"""Tests of priced plans: a live plan's estimate comes from conversations measured on this machine.

They run on the local server through its loader, on F11's fixture system, with F11's stand-in
provider behind the gateway and F11's stand-in Prove. Nothing here calls a model, reads a key or
spends.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any, Iterator

import pytest

HERE = Path(__file__).resolve().parent
for folder in ("contract", "f0_server", "f11_runs"):
    sys.path.insert(0, str(HERE.parent / folder))
sys.path.insert(0, str(HERE))

MODULES = ("poisson_labs.runs", "poisson_labs.tape", "poisson_labs.harness")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "waits(what): frozen and red on a right build until `what` is built (README)")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    for module in ("poisson_labs", *MODULES):
        importlib.import_module(module)


@pytest.fixture
def worlds(tmp_path: Path) -> Iterator[Any]:
    """Make a world: the local server through its loader, on F11's fixture system."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        import f11_world

        options.setdefault("measured", False)       # these tests measure by their own smokes: nothing is on record until one runs
        world = f11_world.World(tmp_path / f"world{len(made)}", **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()


@pytest.fixture
def world(worlds: Any) -> Any:
    return worlds()


@pytest.fixture
def pair(worlds: Any) -> Any:
    """A world whose system has two scenarios: one model call, and three."""
    import pp_support as pp

    return worlds(system_options={"scenarios": pp.scenarios(pp.A, pp.B)})
