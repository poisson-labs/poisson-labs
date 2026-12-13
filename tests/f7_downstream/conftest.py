"""F7's tests: the lab's downstream layer (38 invariants).

Every test here starts by importing `poisson_labs.downstream`, inside the test's own call and
not in a fixture, so that without the module each test is a plain failure with one reason: the
module is missing.
"""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import f7_support  # noqa: E402
from f7_world import GIT_ENV, World  # noqa: E402

# Before anything can import the lab: DWN1's two functions are watched from here on.
f7_support.install_spy()
f7_support.install_watch()


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    importlib.import_module(f7_support.LAB_MODULE)


@pytest.fixture(autouse=True)
def boxed_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Each test has its own temporary folder, its own home folder and a git that reads no
    configuration of this machine's. The record of calls to DWN1 starts empty."""
    own_tmp = tmp_path / "system-tmp"
    own_home = tmp_path / "home"
    own_tmp.mkdir()
    own_home.mkdir()
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(own_tmp))
    monkeypatch.setenv("HOME", str(own_home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(own_home / ".config"))
    for name in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM", "GIT_TERMINAL_PROMPT"):
        monkeypatch.setenv(name, GIT_ENV[name])
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_CEILING_DIRECTORIES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(tempfile, "tempdir", str(own_tmp))
    monkeypatch.chdir(tmp_path)
    f7_support.SPY.reset()
    yield
    f7_support.SPY.reset()


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """The test's own folder with every link resolved, as DWN1 resolves a root."""
    return Path(os.path.realpath(tmp_path))


@pytest.fixture
def system_tmp(root: Path) -> Path:
    return root / "system-tmp"


@pytest.fixture
def world(root: Path) -> World:
    return World(root)
