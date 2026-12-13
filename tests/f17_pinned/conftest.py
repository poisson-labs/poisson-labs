"""F17's tests: the pinned test (PT.1 to PT.71).

Every test here starts by importing `poisson_labs.pinned`, inside the test's own call and not in
a fixture, so that without the module each test is a plain failure with one reason: the module
is missing.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

MODULE = "poisson_labs.pinned"


def built() -> bool:
    """Whether the module is there to import. Before the build it is not, and then no fixture
    here does anything: the test's own call fails, for the one reason."""
    try:
        importlib.import_module(MODULE)
    except ImportError:
        return False
    return True


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module(MODULE)


def pytest_configure(config: pytest.Config) -> None:
    for lane, what in (("unit", "in process, or `check` on a pin laid by hand"), ("server", "the server, through its loader"),
                       ("git", "a real temporary repository"), ("recorder", "through the stand-in recorder and replayer"),
                       ("mcp", "the MCP server as a child process"), ("chat", "the chat and the front door as child processes"),
                       ("journey", "journey P, end to end over the stand-ins")):
        config.addinivalue_line("markers", f"{lane}: {what}")
    config.addinivalue_line("markers", "wire: held on F11's published wire and seam, through the build's own "
                                       "recorder and replayer; red until F11 is built (README)")
    config.addinivalue_line("markers", "waits(what): red on a right build until `what` is released (README)")


@pytest.fixture
def benches(tmp_path: Path) -> Iterator[Any]:
    """Makes a bench: a developer's folder with the stand-in system, the stand-in hosts, and
    pins laid by the tests' own hand. No server."""
    made: list[Any] = []

    def make(code: str | None = None) -> Any:
        if not built():
            return None
        import f17_support

        bench = f17_support.Bench(tmp_path / f"bench{len(made)}", code)
        made.append(bench)
        return bench

    yield make
    for bench in reversed(made):
        bench.close()


@pytest.fixture
def bench(benches: Any) -> Any:
    return benches()


@pytest.fixture
def worlds(tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[Any]:
    """Makes a world: the contract fixture loaded and served through the server's own loader,
    with F17's stand-ins. Every world made is closed after the test. A test marked `wire` gets
    the build's own recorder and no stand-in, unless it names its own."""
    made: list[Any] = []
    wire = request.node.get_closest_marker("wire") is not None

    def make(**options: Any) -> Any:
        if not built():
            return None
        import f17_support

        if wire:
            options.setdefault("recorder", "build")
        world = f17_support.World(tmp_path / f"world{len(made)}", **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()


@pytest.fixture
def world(worlds: Any) -> Any:
    return worlds()
