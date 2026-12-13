"""F1's tests: the lab's distribution, the `poisson-labs` wheel and sdist.

Every test here starts by looking for the built files, inside the test's own call and not in a
fixture, so that before the build each test is a plain failure with one reason: there is no
build.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from f1_support import Lab, the_build  # noqa: E402


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "waits(what): red on a correct build until `what` exists; CI deselects it")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    the_build()


@pytest.fixture(scope="session")
def lab(tmp_path_factory: pytest.TempPathFactory) -> Lab:
    """What one run makes once, all of it in pytest's own temporary folder. Making this touches
    nothing: each environment is made by the first test that asks for it."""
    return Lab(tmp_path_factory.mktemp("f1"))
