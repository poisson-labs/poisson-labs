"""F2's tests: the lab's front door, the `poisson` command.

Every test here starts by importing the lab's package and its command line, inside the test's
own call and not in a fixture, so that without the package each test is a plain failure with
one reason: the module is missing.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from f2_support import Box, LabEnv, make_env  # noqa: E402


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module("poisson_labs.cli")


@pytest.fixture(scope="session")
def lab_env(tmp_path_factory: pytest.TempPathFactory) -> LabEnv:
    """One Python environment for the whole run, in pytest's own temporary folder, holding the
    `poisson` script as an install leaves it. Nothing is installed into it and nothing writes to
    it afterwards: the lab is found where the tests' own Python finds it."""
    return make_env(tmp_path_factory.mktemp("f2-env") / "env")


@pytest.fixture
def box(tmp_path: Path, lab_env: LabEnv) -> Iterator[Box]:
    """A command that starts the lab's local server starts it on the box's own port; the box stops
    it when the test ends."""
    made = Box(tmp_path, lab_env)
    try:
        yield made
    finally:
        made.stop_server()
