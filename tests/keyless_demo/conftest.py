"""The keyless demo's tests (KD.1 to KD.51; README.md).

Every test starts by importing the demo's two modules, inside the test's own call and not in a
fixture. Without them that import fails there, so each test is a plain failure with the one
reason and none errors at collection or in a fixture: no fixture here does anything until the
modules are there.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
for folder in (HERE.parent / "f0_server", HERE.parent / "f11_runs", HERE):     # the shared stand-ins, then this folder's own
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

MODULES = ("poisson_labs.demo", "poisson_labs.look")

LANES = (("unit", "the wheel's contents, the prompt's text"),
         ("server", "through the local server's loader, with the replayer and the stand-in Prove on the fixture demo"),
         ("chat", "the chat or the look in a pseudo-terminal"),
         ("git", "real git in temporary folders"),
         ("network", "with the network made to raise for every address but loopback"),
         ("fresh", "the end-to-end test on a fresh machine"))


def built() -> bool:
    """Whether the demo's modules are there to import. When they are not, no fixture here does
    anything: the test's own call fails, for the one reason."""
    try:
        for module in MODULES:
            importlib.import_module(module)
    except ImportError:
        return False
    return True


def pytest_configure(config: pytest.Config) -> None:
    for lane, what in LANES:
        config.addinivalue_line("markers", f"{lane}: {what}")
    config.addinivalue_line("markers", "waits(what): red on a right build until `what` exists (README.md)")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    importlib.import_module("poisson_labs")
    for module in MODULES:
        importlib.import_module(module)


@pytest.fixture(scope="session")
def fixture_demo(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The fixture demo as a wheel, and that wheel laid out as an install would lay it
    (`kd_wheel.Built`). It imports nothing of the lab, so it is made on any build."""
    import kd_wheel

    return kd_wheel.build(tmp_path_factory.mktemp("fixture-demo"))


GATE = "0.55"


@pytest.fixture(scope="session")
def gated_demo(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The fixture demo with the power gate's setting its recording ran under stated in its
    design (`design.max_mde`, a decimal string), as a recording that needed the gate loosened
    ships it. Everything else is the fixture's."""
    import json
    import shutil

    import kd_wheel

    source = tmp_path_factory.mktemp("gated-source")
    shutil.copytree(kd_wheel.FIXTURE / kd_wheel.PACKAGE, source / kd_wheel.PACKAGE)
    file = source / kd_wheel.PACKAGE / "demo.json"
    doc = json.loads(file.read_text(encoding="utf-8"))
    doc["design"]["max_mde"] = GATE
    file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return kd_wheel.build(tmp_path_factory.mktemp("gated-demo"), source=source)


@pytest.fixture(scope="session")
def lab_wheel(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """`lab_wheel()` builds the lab's own wheel from the tree this lab was found in, once, and
    gives its path. Nothing is built until a test calls it, so a missing index is that test's
    own failure and no fixture's error."""
    made: list[Path] = []

    def build() -> Path:
        if not made:
            import kd_wheel

            made.append(kd_wheel.build_lab(tmp_path_factory.mktemp("lab-wheel")))
        return made[0]

    return build


@pytest.fixture
def worlds(tmp_path: Path, fixture_demo: Any) -> Iterator[Any]:
    """Make a world: the local server through its loader, the fixture demo installed beside it,
    the stand-in Prove that runs the job's spec. `None` without the demo's modules."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        if not built():
            return None
        import kd_world

        options.setdefault("demo", fixture_demo)
        world = kd_world.World(tmp_path / f"world{len(made)}", **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()


@pytest.fixture
def world(worlds: Any) -> Any:
    return worlds()
