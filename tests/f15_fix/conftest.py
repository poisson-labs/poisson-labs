"""The fix plans' tests: fix and prove (FP.1 to FP.46).

Every test here starts by importing `poisson_labs.fix`, inside the test's own call and not in a
fixture, so that without the module each test is a plain failure with one reason: the module is
missing.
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

FIX_MODULE = "poisson_labs.fix"


def built() -> bool:
    """Whether the fix module is there to import. When it is not, no fixture here does
    anything: the test's own call fails, for the one reason."""
    try:
        importlib.import_module(FIX_MODULE)
    except ImportError:
        return False
    return True


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module(FIX_MODULE)


def pytest_configure(config: pytest.Config) -> None:
    for lane, what in (("unit", "the words, in process"), ("server", "the server, through its loader"),
                       ("git", "a real temporary repository"), ("mcp", "the MCP server as a child process"),
                       ("chat", "the chat in script mode"), ("waits", "waits on a tool's release (README)")):
        config.addinivalue_line("markers", f"{lane}: {what}")


@pytest.fixture
def worlds(tmp_path: Path) -> Iterator[Any]:
    """Makes a world: the contract fixture loaded and served through the server's own loader,
    with this folder's stand-ins for Prove and Trace. Every world made is closed after the test."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        if not built():
            return None
        import f15_support

        world = f15_support.World(tmp_path / f"world{len(made)}", **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()


@pytest.fixture
def world(worlds: Any) -> Any:
    return worlds()
