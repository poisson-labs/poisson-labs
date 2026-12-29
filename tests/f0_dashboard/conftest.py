"""The tests of the lab's local dashboard (D.1 to D.63).

Every test starts by looking for the dashboard's own files, inside the test's own call and not
in a fixture, so that without those files each test is a plain failure with one reason: the
dashboard is not built.

A test that takes `dash` runs once in each browser engine (Chromium, Firefox and WebKit, through
Playwright). `--engine chromium` runs one; it may be given more than once.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import d_support  # noqa: E402
from d_support import ENGINES, Dash, Standin  # noqa: E402


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--engine", action="append", choices=ENGINES, default=None,
                     help="a browser engine to drive the dashboard in; default all three")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "scene(name): the recorded scene the stand-in serves (base, behind, worded)")


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if "engine" in metafunc.fixturenames:
        metafunc.parametrize("engine", metafunc.config.getoption("--engine") or list(ENGINES), scope="session")


@pytest.hookimpl(wrapper=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> Any:
    """Before the test's own lines: the dashboard must be built. After them: the page asked the
    stand-in nothing a server would refuse, asked no other origin anything, and no script failed."""
    d_support.must_be_built()
    result = yield
    args = pyfuncitem.funcargs
    standin: Standin | None = args.get("standin")
    dash: Dash | None = args.get("dash")
    if standin is not None and not pyfuncitem.get_closest_marker("problems_expected"):
        assert not standin.problems, "the page asked what a server refuses:\n" + "\n".join(standin.problems[:20])
    if dash is not None:
        assert not dash.foreign, f"the page asked another origin: {dash.foreign[:10]}"
        assert not dash.errors, "a script failed:\n" + "\n".join(dash.errors[:20])
    return result


@pytest.fixture(scope="session")
def playwright_driver() -> Iterator[Any]:
    """Playwright, started only once the dashboard is built."""
    if not d_support.built():
        yield None
        return
    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        yield driver


@pytest.fixture(scope="session")
def browser(playwright_driver: Any, engine: str) -> Iterator[Any]:
    if playwright_driver is None:
        yield None
        return
    launched = getattr(playwright_driver, engine).launch()
    yield launched
    launched.close()


@pytest.fixture(autouse=True)
def no_page_left_open(request: pytest.FixtureRequest) -> Iterator[None]:
    """After a test, every page it opened is closed.

    An engine is one browser for all of its tests. A test that opens a page on the demo's own
    server does not close it, and a page left open goes on asking the server: Chromium came to
    57 such pages and 5 GB by the end of its tests."""
    browser = request.getfixturevalue("browser") if "browser" in request.fixturenames else None
    before = list(browser.contexts) if browser is not None else []
    yield
    for context in browser.contexts if browser is not None else []:
        if context not in before:
            context.close()


@pytest.fixture
def standin(request: pytest.FixtureRequest) -> Iterator[Standin | None]:
    """The stand-in API over one recorded scene, serving the dashboard's files."""
    if not d_support.built():
        yield None
        return
    marker = request.node.get_closest_marker("scene")
    server = Standin(d_support.dashboard_folder(), marker.args[0] if marker else "base").start()
    yield server
    server.stop()


@pytest.fixture
def dash(standin: Standin | None, browser: Any, engine: str) -> Iterator[Dash | None]:
    """One browser engine, driving the dashboard against the stand-in."""
    if standin is None or browser is None:
        yield None
        return
    driver = Dash(standin, browser, engine)
    yield driver
    driver.close()
