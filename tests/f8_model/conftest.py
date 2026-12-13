"""F8's tests: the lab's model access.

Every test starts by importing the module under test, inside the test's own call and not in a
fixture, so that without the module each test is a plain failure with one reason: the module is
missing. After each test that has a box, what must hold in every scene is checked (`Box.problems`).
"""

from __future__ import annotations

import importlib
import ssl
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from f8_support import Box, make_sandbox, make_tls  # noqa: E402


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module("poisson_labs.model")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Iterator[None]:
    outcome: Any = yield
    box = getattr(item, "funcargs", {}).get("box") or getattr(item, "funcargs", {}).get("whole")
    if outcome.excinfo is None and isinstance(box, Box):
        problems = box.problems()
        if problems:
            outcome.force_exception(AssertionError("in this scene: " + "; ".join(problems)))


@pytest.fixture(scope="session")
def tls(tmp_path_factory: pytest.TempPathFactory) -> tuple[ssl.SSLContext, Path]:
    """A certificate authority of the tests' own, and the providers' stand-in certificate."""
    return make_tls(("api.anthropic.com", "api.openai.com"), tmp_path_factory.mktemp("f8-tls"))


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tls: tuple[ssl.SSLContext, Path]) -> Iterator[Box]:
    """One test's machine. Ollama is installed and answering, with no model pulled; no key is
    set; nothing is saved."""
    made = Box(tmp_path, monkeypatch, *tls)
    try:
        yield made
    finally:
        made.close()


@pytest.fixture(scope="session")
def sandbox(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The downstream sandbox, made once for the run. A test works in a copy of it."""
    return make_sandbox(tmp_path_factory.mktemp("f8-sandbox")).parent


@pytest.fixture
def whole(box: Box, sandbox: Path) -> Box:
    """A box for the lab run whole: it acts in a copy of the sandbox's project, on a machine
    the chat has opened on before."""
    import shutil

    copy = box.tmp / "sandbox"
    shutil.copytree(sandbox, copy, symlinks=True)
    box.into(copy / "cs-agents")
    box.opened_before()
    return box
