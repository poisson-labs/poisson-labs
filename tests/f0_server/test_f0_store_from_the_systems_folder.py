"""A relative `POISSON_PROVE_STORE` is a path from each system's own folder.

Prove is started in the system's folder, so it reads a relative path from there. The server
looks at the same store itself, for its files and for whether anything in it has changed, and it
may have been started anywhere, in another system's folder among them. So one function names the
store for every reader, whole, as Prove would find it.

The stand-in Prove and its world are those of `test_f0_runs_listing.py`.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from test_f0_runs_listing import World


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    return World(tmp_path, monkeypatch)


def two_systems(world: World, named: str) -> tuple[Path, Path]:
    """Two systems, each with a store of its own, the server started in the first's folder."""
    first, second = world.system("one"), world.system("two", runs=("run-c", "run-d"))
    world.monkeypatch.chdir(first)
    world.monkeypatch.setenv("POISSON_PROVE_STORE", named)
    world.later()
    return first, second


@pytest.mark.parametrize("named", ["prove-runs", "./prove-runs", "../two/prove-runs"])
def test_a_run_deleted_from_another_systems_store_is_no_longer_listed(world: World, named: str) -> None:
    _, second = two_systems(world, named)
    assert sorted(world.listed(second)) == ["run-c", "run-d"]
    shutil.rmtree(second / "prove-runs" / "run-d")
    world.later()
    assert sorted(world.listed(second)) == ["run-c"], "the list is older than the store"


def test_a_store_only_the_second_system_has_is_found(world: World) -> None:
    """The first system holds no such folder: the second's is looked for in the second's."""
    first, second = two_systems(world, "prove-runs")
    shutil.rmtree(first / "prove-runs")
    assert sorted(world.listed(second)) == ["run-c", "run-d"]
    assert world.listed(first) == {}


def test_every_way_the_store_is_named_is_the_systems_own(world: World, tmp_path: Path) -> None:
    first, second = two_systems(world, "prove-runs")
    tools = world.tools
    for folder in (first, second):
        assert Path(tools.store_of(folder)) == folder / "prove-runs"
        assert tools.trace_store(folder) == "prove-runs"
        assert tools.shown(tools.PROVE, tools.prove(folder, "runs"), folder) == "poisson-prove runs --json --store prove-runs"
        said = {"prove": {"store": str(folder / "prove-runs")}}
        assert tools.without_store_path(said, folder) == {"prove": {"store": "prove-runs"}}
    outside = tmp_path / "kept elsewhere"
    world.monkeypatch.setenv("POISSON_PROVE_STORE", str(outside))
    assert tools.store_of(first) == tools.store_of(second) == str(outside), "a whole path is every system's"
