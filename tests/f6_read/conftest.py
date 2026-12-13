"""Tests of the MCP server's four read tools (F6.76 to F6.111).

Every test starts by looking for the lab's modules, inside the test's own call and not in a
fixture, so that when one is missing each test is a plain failure with one reason, such as the
lab's API client, `poisson_labs.client`, missing.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
for folder in (HERE.parent / "f5_words", HERE.parent / "f6_mcp", HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from f6r_support import Lab  # noqa: E402

#: Looked for, not imported: importing `mcp_server` here would import the real F7.
MODULES = ("poisson_labs.mcp_server", "poisson_labs.mcp_install", "poisson_labs.client")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module("poisson_labs.words")
    for name in MODULES:
        if importlib.util.find_spec(name) is None:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)


@pytest.fixture
def lab(tmp_path: Path) -> Iterator[Lab]:
    """A project folder whose system is on a running stand-in local server."""
    made = Lab(tmp_path)
    yield made
    made.close()
