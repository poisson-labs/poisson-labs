"""Tests of the lab's money paths: what a run may spend, what it is told it spent, and where a key
may go.

They reuse the gateway bench and the server world of F11's tests (tests/f11_runs), with F11's
stand-in provider and tool host on loopback and F11's stand-in Prove. Nothing here calls a model,
reads a real key or spends. Every test runs with `XDG_STATE_HOME` in its own folder and with no
provider key in the environment, so no choice of a wording model and no key of the person
running the tests is read.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any, Iterator

import pytest

HERE = Path(__file__).resolve().parent
for folder in ("contract", "f0_server", "f11_runs", "priced_plans"):
    sys.path.insert(0, str(HERE.parent / folder))
sys.path.insert(0, str(HERE))

MODULES = ("poisson_labs.runs", "poisson_labs.tape", "poisson_labs.harness")

#: Variables a provider's key or a person's model choice is read from: none is let through.
DROPPED = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "AZURE_OPENAI_API_KEY",
           "POISSON_LAB_KEYS_DIR", "XDG_STATE_HOME")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "waits(what): frozen and red on a right build until `what` is built (README)")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    for module in ("poisson_labs", *MODULES):
        importlib.import_module(module)


@pytest.fixture(autouse=True)
def no_person(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """No key and no model choice of the person running the tests: `XDG_STATE_HOME` is a folder
    of the test's own, and every provider key variable is unset."""
    for name in DROPPED:
        monkeypatch.delenv(name, raising=False)
    state = tmp_path / "xdg-state"
    state.mkdir()
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    return state


@pytest.fixture
def benches(tmp_path: Path) -> Iterator[Any]:
    """A gateway bench (F11's): a system on disk, loopback hosts, a job's folder."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        import f11_support

        bench = f11_support.Bench(tmp_path / f"bench{len(made)}", **options)
        made.append(bench)
        return bench

    yield make
    for bench in reversed(made):
        bench.shut()


@pytest.fixture
def bench(benches: Any) -> Any:
    return benches()


@pytest.fixture
def worlds(tmp_path: Path) -> Iterator[Any]:
    """A server world (F11's): the local server through its loader, on F11's fixture system."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        import f11_world

        world = f11_world.World(tmp_path / f"world{len(made)}", **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()


@pytest.fixture
def world(worlds: Any) -> Any:
    return worlds()
