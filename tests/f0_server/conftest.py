"""F0's tests: the lab's local server.

Every test here starts by importing `poisson_labs.server`, inside the test's own call and not
in a fixture, so that where the module is missing each test is a plain failure with that one
reason.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import f0_support  # noqa: E402
from f0_support import Lab, Shared  # noqa: E402


def built() -> bool:
    """Whether the server is there to import. Where it is not, no fixture
    here does anything: the test's own call fails, for the one reason."""
    try:
        importlib.import_module(f0_support.SERVER_MODULE)
    except ImportError:
        return False
    return True


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module(f0_support.SERVER_MODULE)


@pytest.fixture
def labs(tmp_path: Path) -> Iterator[Any]:
    """Makes a lab: the contract fixture in one scene, loaded and served through the server's
    own loader. `labs()` is the base scene; `labs("setup_pending", drift=None)` and the like
    open the loader's switches. Every lab made is closed after the test."""
    made: list[Lab] = []

    def make(scene: str = "base", **options: Any) -> Any:
        if not built():
            return None
        lab = Lab(tmp_path / f"lab{len(made)}", scene, **options)
        made.append(lab)
        return lab

    yield make
    for lab in reversed(made):
        lab.close()


@pytest.fixture
def lab(labs: Any) -> Lab:
    return labs()


@pytest.fixture(scope="session")
def shared(tmp_path_factory: pytest.TempPathFactory) -> Shared:
    """Groups O and L of the shared contract tests, run once against the server through its
    loader, in a process of their own. The "Holds OT…" invariants read what each test did."""
    return Shared(tmp_path_factory.mktemp("f0-shared"))
