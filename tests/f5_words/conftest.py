"""F5's tests: the lab's words layer.

Every test here starts by importing the lab's package and its words module, inside the test's
own call and not in a fixture, so that while the module is missing each test is a plain failure
with that one reason.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
# F7's frozen fixtures are read where they are: the made-up system, its checkouts, the cases.
sys.path.insert(0, str(HERE.parent / "f7_downstream"))
sys.path.insert(0, str(HERE))

import f5_support  # noqa: E402


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module(f5_support.LAB_MODULE)


@pytest.fixture(scope="session")
def catalogue(tmp_path_factory: pytest.TempPathFactory) -> f5_support.Catalogue:
    """F7's 43 answered cases and 20 refused ones, asked of the built F7 once for the run, each
    on its own small machine under pytest's temporary folder."""
    return f5_support.Catalogue(tmp_path_factory.mktemp("f5-f7"))
