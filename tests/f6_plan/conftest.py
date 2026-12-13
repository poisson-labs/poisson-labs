"""Tests of the MCP server's plan tools: the plan, approve and watch flow (F6.38 to F6.73, F6.114
to F6.117).

Every test starts by looking for the lab's modules, inside the test's own call and not in a
fixture, so that before the build each test is a plain failure with one reason: a module the
flow stands on is missing. Today that is the lab's API client, `poisson_labs.client`, through
which the MCP server reaches the local server, and for the tests of the chat and the commands,
`poisson_labs.chat`.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
for folder in (HERE.parent / "f0_server", HERE.parent / "f6_mcp", HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

#: Looked for, not imported: importing `mcp_server` here would import the real downstream layer.
MODULES = ("poisson_labs.mcp_server", "poisson_labs.client")
CHAT = "poisson_labs.chat"


def missing(*names: str) -> None:
    importlib.import_module("poisson_labs")
    for name in names:
        if importlib.util.find_spec(name) is None:
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)


def built() -> bool:
    try:
        missing(*MODULES)
    except ImportError:
        return False
    return True


def pytest_configure(config: pytest.Config) -> None:
    for lane, what in (("unit", "lane U: `poisson mcp` as a child, against the stand-in local server"),
                       ("process", "lane P: `poisson mcp` as a child, asked to start a run"),
                       ("server", "lane S: through the local server's own loader"),
                       ("commands", "lane C: the chat and the commands, in script mode and a pseudo-terminal"),
                       ("waits", "red on a correct build until something outside it lands (README)")):
        config.addinivalue_line("markers", f"{lane}: {what}")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    missing(*MODULES)
    importlib.import_module("poisson_labs.words")
    if pyfuncitem.get_closest_marker("commands") is not None:
        missing(CHAT)


@pytest.fixture
def labs(tmp_path: Path) -> Iterator[Any]:
    """Makes a machine: a project folder whose lab home names a running stand-in local server."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        from f6p_support import Lab

        lab = Lab(tmp_path / f"lab{len(made)}", **options)
        made.append(lab)
        return lab

    yield make
    for lab in reversed(made):
        lab.close()


@pytest.fixture
def lab(labs: Any) -> Any:
    return labs()


#: The loader lays one finished conversation of each scenario on record, so a live plan is priced
#: and ready. These tests hold what the plan tool says of a plan nothing was measured for (a plan
#: held back for its setup or its cap, with Prove's own figures): their worlds have none laid.
UNMEASURED = ("test_f6_116_the_plan_tool_gives_an_unaccepted_plans_figures_and_says_them",
              "test_f6_117_the_cost_sentence_of_a_plan_with_no_cap_is_the_no_cap_form")


@pytest.fixture
def worlds(tmp_path: Path, request: pytest.FixtureRequest) -> Iterator[Any]:
    """Makes a world: the contract fixture, loaded and served by the lab's own local server
    through its loader, with `poisson mcp`, the chat and `poisson approve` as child processes.
    Before the build no world is made: the test's own call fails first, for the one reason."""
    made: list[Any] = []

    def make(scene: str = "base", **options: Any) -> Any:
        if not built():
            return None
        from f6p_world import World

        if request.node.originalname in UNMEASURED:
            options.setdefault("measured", False)
        world = World(tmp_path / f"world{len(made)}", scene, **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()


@pytest.fixture
def world(worlds: Any) -> Any:
    return worlds()
