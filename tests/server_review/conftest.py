"""Tests of the local server's money and key paths, one file to a fault.

They reuse the gateway bench and the server world of tests/f11_runs, with its stand-in provider
and tool host on loopback and its stand-in Prove. Nothing here calls a model, reads a real key or
spends. Every test runs with `XDG_STATE_HOME` in its own folder and with no provider key in the
environment.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any, Iterator

import pytest

HERE = Path(__file__).resolve().parent
for folder in ("contract", "f0_server", "f11_runs", "priced_plans", "f6_mcp", "f6_plan"):
    sys.path.insert(0, str(HERE.parent / folder))
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE.parent))        # tests/, for the helpers every folder shares (lab_hosts)

MODULES = ("poisson_labs.runs", "poisson_labs.tape", "poisson_labs.harness")

#: Variables a provider's key or a person's model choice is read from: none is let through.
DROPPED = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "AZURE_OPENAI_API_KEY",
           "POISSON_LAB_KEYS_DIR", "XDG_STATE_HOME")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    for module in ("poisson_labs", *MODULES):
        importlib.import_module(module)


@pytest.fixture(autouse=True)
def no_person(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """No key and no model choice of the person running the tests."""
    for name in DROPPED:
        monkeypatch.delenv(name, raising=False)
    state = tmp_path / "xdg-state"
    state.mkdir()
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    return state


@pytest.fixture
def benches(tmp_path: Path) -> Iterator[Any]:
    """A gateway bench: a system on disk, loopback hosts, a job's folder."""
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
    """A server world: the local server through its loader, on the stand-in system."""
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
