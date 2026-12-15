"""A world, once closed, leaves this process as it found it.

The world puts stand-ins into the test process itself: a `poisson_prove` package in
`sys.modules`, folders on `sys.path`, variables in the environment. Other test files run later
in the same process, and some of them need the installed Prove: a stand-in left behind by a
closed world makes them read it for the real one.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.server


def proves() -> dict[str, Any]:
    return {name: module for name, module in sys.modules.items() if name == "poisson_prove" or name.startswith("poisson_prove.")}


def test_a_closed_world_leaves_the_prove_modules_the_path_and_the_environment_as_they_were(tmp_path: Path) -> None:
    import f11_world

    modules, path, environ = proves(), list(sys.path), dict(os.environ)
    world = f11_world.World(tmp_path / "world")
    try:
        assert world.reader is sys.modules["poisson_prove.store"], "the world's stand-in reader is not the one in place"
        assert proves() != modules, "the world put no stand-in in place, so this test holds nothing"
    finally:
        world.close()
    left = proves()
    assert sorted(left) == sorted(modules), f"a closed world left other Prove modules behind: {sorted(set(left) ^ set(modules))}"
    assert all(left[name] is modules[name] for name in modules), "a closed world left a stand-in where another module was"
    assert sys.path == path
    assert dict(os.environ) == environ


def test_a_world_closed_after_the_installed_prove_was_loaded_gives_it_back(tmp_path: Path) -> None:
    """The order a whole folder runs in: a file that uses the world, then a file that imports
    the installed Prove and reads its store module."""
    import f11_world

    held = proves()
    for name in held:
        del sys.modules[name]
    try:
        store = pytest.importorskip("poisson_prove.store", reason="poisson-prove is not installed")
        if not hasattr(store, "RunManifest"):
            pytest.skip("the poisson_prove on the path is a stand-in")
        world = f11_world.World(tmp_path / "world")
        world.close()
        assert sys.modules.get("poisson_prove.store") is store, "the installed Prove's store module was not put back"
    finally:
        for name in list(proves()):
            del sys.modules[name]
        sys.modules.update(held)
