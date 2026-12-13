"""The team container's tests (TC.1 to TC.72; README.md).

Every test starts by importing `poisson_team` (from `team/src`), inside the test's own call and
not in a fixture, so that without the package each test is a plain failure with one reason: the
module is missing. No fixture here imports the team package, the lab, or starts
anything before that import has passed: each fixture hands the test a function to call.
"""

from __future__ import annotations

import importlib
import shutil
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import f14_support as s  # noqa: E402


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "image_lane: needs a Linux Docker Engine and the built image files (README.md); CI runs it in its own job")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module(s.TEAM_MODULE)


_TEMPLATE: dict[str, Path] = {}


def template() -> Path:
    """A team folder as `deploy --files-only` writes it, made once per run with a typed
    passphrase (`s.PASSPHRASE`), the address `127.0.0.1`, one checkout of the contract fixture's
    `poisson.toml`, no key, the default hosts and a month cap of $40.00. Tests copy it."""
    if "folder" in _TEMPLATE:
        return _TEMPLATE["folder"]
    root = Path(tempfile.mkdtemp(prefix="f14-template-"))
    fake = s.FakeDocker(root)
    try:
        repo = s.checkout(root / "home" / "ops" / s.SYSTEM)
        folder = root / "srv" / "poisson-team"
        answers = s.Answers(folder, [repo], port="8443")
        term, code = s.deploy(folder, fake, answers, "--files-only")
        assert code == 0, f"deploy --files-only failed ({code}):\n{term.transcript[-3000:]}"
    finally:
        fake.close()
    _TEMPLATE["folder"] = folder
    _TEMPLATE["root"] = root
    return folder


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    root = _TEMPLATE.get("root")
    if root is not None:
        shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def teams(tmp_path: Path) -> Iterator[Any]:
    """`teams(**options)` gives a `Team` (the gate and the relay in this process in front of the
    contract fixture's F0), closed after the test."""
    made: list[s.Team] = []

    def make(**options: Any) -> s.Team:
        one = s.Team(tmp_path / f"team{len(made)}", template(), **options)
        made.append(one)
        return one

    yield make
    for one in reversed(made):
        one.close()


@pytest.fixture
def labs(tmp_path: Path) -> Iterator[Any]:
    made: list[s.Lab] = []

    def make(**options: Any) -> s.Lab:
        one = s.Lab(tmp_path / f"lab{len(made)}", **options)
        made.append(one)
        return one

    yield make
    for one in reversed(made):
        one.close()


@pytest.fixture
def fakes(tmp_path: Path) -> Iterator[Any]:
    made: list[s.FakeDocker] = []

    def make(**options: Any) -> s.FakeDocker:
        one = s.FakeDocker(tmp_path / f"fake{len(made)}", **options)
        made.append(one)
        return one

    yield make
    for one in reversed(made):
        one.close()


@pytest.fixture
def made_template() -> Any:
    """`made_template()` gives the shared team folder of `template()`."""
    return template
