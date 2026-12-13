"""Tests of the lab's MCP server and its installer.

Every test here starts by importing the lab's own modules, inside the test's call and not in a
fixture, so that when a module is missing each test is a plain failure with one reason: the
module is missing.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from f6_support import Box  # noqa: E402

#: The MCP server's two modules. They are looked for, not imported: importing them here would
#: import the real downstream layer, and these tests stand in for it.
F6_MODULES = ("poisson_labs.mcp_server", "poisson_labs.mcp_install")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module("poisson_labs.cli")
    for name in F6_MODULES:
        if importlib.util.find_spec(name) is None:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)


@pytest.fixture
def box(tmp_path: Path) -> Box:
    return Box(tmp_path)
