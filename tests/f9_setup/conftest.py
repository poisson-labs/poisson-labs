"""F9's tests: setting up a person's own repo into poisson.toml (README.md).

Every test starts by importing `poisson_labs.setup`, inside the test's own call and not in a
fixture, so that where the module is missing each test is a plain failure with that one
reason. No fixture here imports the lab or starts anything before that import has passed.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import f9_support as s  # noqa: E402


def built() -> bool:
    try:
        importlib.import_module(s.SETUP)
    except ImportError:
        return False
    return True


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module(s.SETUP)


@pytest.fixture
def served(tmp_path: Path) -> Iterator[Any]:
    """`served()` serves the contract fixture with F9's engines bound; closed after the test.
    Where the module is missing it gives `None`, and the test's own call fails for that reason."""
    made: list[s.Served] = []

    def make(**options: Any) -> Any:
        if not built():
            return None
        one = s.Served(tmp_path / f"served{len(made)}", **options)
        made.append(one)
        return one

    yield make
    for one in reversed(made):
        one.close()
