"""F4's tests: the lab's terminal chat.

Every test here starts by importing the lab's package and its chat, inside the test's own call
and not in a fixture, so that where the chat is missing each test is a plain failure with one
reason: the module is missing.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from f4_support import Box, LabEnv, make_env  # noqa: E402


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module("poisson_labs.cli")
    importlib.import_module("poisson_labs.chat")


@pytest.fixture(scope="session")
def lab_env(tmp_path_factory: pytest.TempPathFactory) -> LabEnv:
    """One Python environment for the whole run, in pytest's own temporary folder, holding the
    `poisson` script as an install leaves it. Nothing is installed into it and nothing writes to
    it afterwards: the lab is found where the tests' own Python finds it."""
    return make_env(tmp_path_factory.mktemp("f4-env") / "env")


@pytest.fixture
def new(tmp_path: Path, lab_env: LabEnv) -> Iterator[Box]:
    """A machine the chat has never opened on: the next launch at a terminal is a first run. A
    first run starts the lab's local server, which the box stops when the test ends."""
    made = Box(tmp_path, lab_env)
    try:
        yield made
    finally:
        made.stop_server()


@pytest.fixture
def box(new: Box) -> Box:
    """A machine the chat has opened on before, so a launch goes to the home prompt."""
    new.seen()
    return new


@pytest.fixture
def signed_in_machine(tmp_path: Path) -> Iterator[Any]:
    """A machine of the tests of signing in (`tests/f3_login`): a keychain, a cloud and a clock of its own,
    and a guard that notes every address tried and refuses each that is not this machine's."""
    sys.path.append(str(Path(__file__).resolve().parents[1] / "f3_login"))
    import f3_support

    made = f3_support.Box(tmp_path / "machine")
    try:
        yield made
    finally:
        made.close()
