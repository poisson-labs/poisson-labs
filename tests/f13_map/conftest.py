"""F13's tests: the lab's system map, M.1 to M.42.

Two halves, and each fails for one reason while its code is missing, raised inside the test's
own call:

- the server's side of O18 (`test_f13_o18.py`, M.1 to M.16) needs `poisson_labs.server`;
- the page (every other module, M.17 to M.42) needs the dashboard's files, at
  `poisson_labs/dashboard/index.html`. It runs against a stand-in API, so it does not wait on
  the server.

No fixture here does anything while that code is missing: the test's own call fails, for the
one reason.
"""

from __future__ import annotations

import importlib
import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "f0_server"))   # the server's own tests' support: a lab through the loader

import f13_standin  # noqa: E402
from f13_page import MapPage  # noqa: E402

SERVER_MODULE = "poisson_labs.server"
ENGINES = ("chromium", "firefox", "webkit")


def server_built() -> bool:
    try:
        importlib.import_module(SERVER_MODULE)
    except ImportError:
        return False
    return True


def page_built() -> bool:
    try:
        return (f13_standin.dashboard_folder() / "index.html").is_file()
    except ImportError:
        return False


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "server: the test needs poisson_labs.server (M.1 to M.16)")
    config.addinivalue_line("markers", "page: the test needs the dashboard's files and a browser engine (M.17 to M.42)")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    if pyfuncitem.get_closest_marker("server"):
        importlib.import_module(SERVER_MODULE)
    if pyfuncitem.get_closest_marker("page"):
        index = f13_standin.dashboard_folder() / "index.html"
        if not index.is_file():
            raise FileNotFoundError(f"the dashboard is not built: no {index.parent.name}/{index.name} in the poisson_labs package")


# ---------------------------------------------------------------- the server's side, through the loader

@pytest.fixture
def labs(tmp_path: Path) -> Iterator[Any]:
    """Makes a lab: the contract fixture in one scene, loaded and served through the server's own
    loader (`tests/contract/local_server.py`), as the server's own tests make it."""
    made: list[Any] = []

    def make(scene: str = "base", **options: Any) -> Any:
        if not server_built():
            return None
        from f13_support import MapLab

        lab = MapLab(tmp_path / f"lab{len(made)}", scene, **options)
        made.append(lab)
        return lab

    yield make
    for lab in reversed(made):
        lab.close()


@pytest.fixture(scope="session")
def shared(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The shared contract tests the invariants name (OT59, OT83, OT84, LT13, OT44), run once
    against the server through its loader, in a process of their own."""
    from f13_support import SharedMap

    return SharedMap(tmp_path_factory.mktemp("f13-shared"))


# ---------------------------------------------------------------- the page, in a browser engine

def engine_name() -> str:
    name = os.environ.get("POISSON_F13_BROWSER", "chromium")
    assert name in ENGINES, f"POISSON_F13_BROWSER is {name!r}; it is one of {ENGINES}"
    return name


@pytest.fixture(scope="session")
def playwright_() -> Iterator[Any]:
    if not page_built():
        yield None
        return
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        yield p


@pytest.fixture(scope="session")
def browsers(playwright_: Any) -> Iterator[Any]:
    """Launches an engine once, on first ask, and closes every one launched at the end."""
    launched: dict[str, Any] = {}

    def get(name: str | None = None) -> Any:
        name = name or engine_name()
        if name not in launched:
            launched[name] = getattr(playwright_, name).launch()
        return launched[name]

    yield get
    for b in launched.values():
        b.close()


@pytest.fixture
def fx(tmp_path: Path) -> Any:
    """The contract fixture's base scene, built for this test."""
    from poisson_contract_tests import fixture as fixture_module
    from poisson_contract_tests.fixture import Fixture

    return Fixture(fixture_module.build("base", tmp_path / "fixture"))


@pytest.fixture
def standin(fx: Any) -> Iterator[Any]:
    """The stand-in API, serving the dashboard's own files and the default world."""
    if not page_built():
        yield None
        return
    made = f13_standin.MapStandIn(fx)
    yield made
    made.close()


@pytest.fixture
def new_page(browsers: Any, standin: Any) -> Iterator[Any]:
    """Makes a page on the stand-in: `new_page()` or `new_page(color_scheme="dark", viewport=...)`,
    `engine="firefox"` for another engine. Each is closed after the test."""
    contexts: list[Any] = []

    def make(engine: str | None = None, **context: Any) -> MapPage:
        context.setdefault("viewport", {"width": 1440, "height": 900})
        ctx = browsers(engine).new_context(**context)
        contexts.append(ctx)
        return MapPage(ctx.new_page(), standin.origin, standin.fx.system)

    yield make
    for ctx in contexts:
        ctx.close()


@pytest.fixture
def mp(new_page: Any, standin: Any) -> Any:
    """One page, not yet opened. `mp.open()` opens the map; `mp.open(part=...)` with an address."""
    if standin is None:
        return None
    return new_page()
