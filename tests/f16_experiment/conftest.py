"""The experiment tests: an experiment from a question (EX.1 to EX.28).

Every test here starts by importing the lab's package and `poisson_labs.experiment`, inside the
test's own call and not in a fixture, so that before the build each test is a plain failure with
one reason: the module is missing. No fixture here does anything before the build.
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

import f16_support  # noqa: E402
import f16_text  # noqa: E402


def built() -> bool:
    try:
        importlib.import_module(f16_text.MODULE)
    except ImportError:
        return False
    return True


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "waits(what): the test stays red on a right build until `what` is released: by Prove, or by the lab's own priced plans")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module(f16_text.MODULE)


@pytest.fixture
def labs(tmp_path: Path) -> Iterator[Any]:
    """Makes a lab: the contract fixture, loaded and served through the server's own loader, with
    the stand-in Prove. Every lab made is closed after the test."""
    made: list[Any] = []

    def make(scene: str = "base", **options: Any) -> Any:
        if not built():
            return None
        lab = f16_support.ExLab(tmp_path / f"lab{len(made)}", scene, **options)
        made.append(lab)
        return lab

    yield make
    for lab in reversed(made):
        lab.close()


@pytest.fixture
def lab(labs: Any) -> Any:
    return labs()


@pytest.fixture
def fx(tmp_path: Path) -> Any:
    """The contract fixture's base scene, built for this test."""
    if not built():
        return None
    from poisson_contract_tests import fixture as fixture_module
    from poisson_contract_tests.fixture import Fixture

    return Fixture(fixture_module.build("base", tmp_path / "fixture"))


@pytest.fixture
def backends(fx: Any) -> Iterator[Any]:
    """Makes a stand-in local server for the MCP server and the chat (`f16_support.ExBackend`)."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        if fx is None:
            return None
        backend = f16_support.ExBackend(fx, **options)
        made.append(backend)
        return backend

    yield make
    for backend in made:
        backend.close()


@pytest.fixture(scope="session")
def lab_env(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The chat tests' own Python environment for the chat's child processes, made once for the
    run."""
    if not built():
        return None
    from f4_support import make_env

    return make_env(tmp_path_factory.mktemp("f16-env") / "env")


@pytest.fixture
def box(tmp_path: Path, lab_env: Any) -> Any:
    """The chat tests' box: a machine the chat has opened on before, so a launch goes to the home
    prompt."""
    if lab_env is None:
        return None
    from f4_support import Box

    root = tmp_path / "box"
    root.mkdir()
    made = Box(root, lab_env)
    made.seen()
    return made
