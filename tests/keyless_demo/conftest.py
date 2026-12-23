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
def story_demo(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The story fixture demo (`fixture/story`): another made-up system, whose agent the setup
    reader can read, with four requests, ten conversations of each, the replies' text captured,
    one request its edit cannot reach, and one that comes out worse."""
    import kd_wheel

    return kd_wheel.build(tmp_path_factory.mktemp("story-demo"), source=kd_wheel.HERE / "fixture" / "story")


@pytest.fixture(scope="session")
def better_demo(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The story fixture demo whose edit takes the goodwill line out (`fixture/story_better`):
    the request that fails before the edit ends resolved after it."""
    import kd_wheel

    return kd_wheel.build(tmp_path_factory.mktemp("better-demo"), source=kd_wheel.HERE / "fixture" / "story_better")


#: The line of the story demo's agent that names its model, and the same call with the name
#: taken from the environment, where the setup reader does not find it.
MODEL_NAMED = 'answer = client.chat.completions.create(model="gpt-4.1-mini", messages=messages, tools=tools.SCHEMAS)'
MODEL_NOT_NAMED = 'answer = client.chat.completions.create(model=os.environ["DESK_MODEL"], messages=messages, tools=tools.SCHEMAS)'


@pytest.fixture(scope="session")
def no_model_demo(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The story fixture demo with an agent that names no model in its code: it reads the name
    from the variable the setup file's `[model] model_env` names. The requests it sends are the
    same, so the story's tapes serve it. Everything else is the story's."""
    import shutil

    import kd_wheel

    source = tmp_path_factory.mktemp("no-model-source")
    shutil.copytree(kd_wheel.HERE / "fixture" / "story" / kd_wheel.PACKAGE, source / kd_wheel.PACKAGE)
    agent = source / kd_wheel.PACKAGE / "repo" / "desk" / "agent.py"
    text = agent.read_text(encoding="utf-8")
    assert text.count(MODEL_NAMED) == 1 and text.count("import json\n") == 1, "the story demo's agent no longer names its model on this line"
    agent.write_text(text.replace(MODEL_NAMED, MODEL_NOT_NAMED).replace("import json\n", "import json\nimport os\n"), encoding="utf-8")
    setup = source / kd_wheel.PACKAGE / "repo" / "poisson.toml"
    held = setup.read_text(encoding="utf-8")
    assert held.count('requested = "gpt-4.1-mini"\n') == 1
    setup.write_text(held.replace('requested = "gpt-4.1-mini"\n', 'requested = "gpt-4.1-mini"\nmodel_env = "DESK_MODEL"\n'), encoding="utf-8")
    return kd_wheel.build(tmp_path_factory.mktemp("no-model-demo"), source=source)


class Ran:
    """One `poisson demo` run to its end at a terminal 92 columns wide, kept for the tests that
    only read it: its stage (with the server it left up), its exit code, what it printed, how
    long it took, and what the browser stand-in was given."""

    def __init__(self, stage: Any, *args: str) -> None:
        import time

        self.stage = stage
        began = time.monotonic()
        self.screen = stage.screen(*args)
        self.code = self.screen.end(300)
        self.seconds = time.monotonic() - began
        self.text = self.screen.text
        self.raw = self.screen.raw
        self.shown = self.screen.shown()

    def ok(self) -> "Ran":
        assert self.code == 0, f"poisson demo ended {self.code}:\n{self.text[-3000:]}"
        return self


def _ran(tmp_path_factory: pytest.TempPathFactory, name: str, demo: Any, *args: str, **options: Any) -> Iterator[Any]:
    import kd_demo

    if not built():
        yield None
        return
    stage = kd_demo.Stage(tmp_path_factory.mktemp(name), demo, **options)
    try:
        yield Ran(stage, *args)
    finally:
        stage.close()


@pytest.fixture(scope="session")
def story_ran(tmp_path_factory: pytest.TempPathFactory, story_demo: Any) -> Iterator[Any]:
    """`poisson demo` run once on the story demo, under the installed Prove (which keeps the
    replies' text), with the browser stood in. Its server stays up for the session."""
    yield from _ran(tmp_path_factory, "story-ran", story_demo, prove="real")


@pytest.fixture(scope="session")
def better_ran(tmp_path_factory: pytest.TempPathFactory, better_demo: Any) -> Iterator[Any]:
    """`poisson demo` run once on the demo whose edit makes a request better."""
    yield from _ran(tmp_path_factory, "better-ran", better_demo, prove="real")


@pytest.fixture(scope="session")
def no_model_ran(tmp_path_factory: pytest.TempPathFactory, no_model_demo: Any) -> Iterator[Any]:
    """`poisson demo` run once on the demo whose agent names no model in its code."""
    yield from _ran(tmp_path_factory, "no-model-ran", no_model_demo, "--no-open")


@pytest.fixture(scope="session")
def real_ran(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Any]:
    """`poisson demo --no-open` run once on the real recording (`poisson-labs-demo`: the wheel
    this environment has installed, or the one in the folder of wheels, laid out as an install
    lays it), under the installed Prove."""
    import kd_wheel

    real = kd_wheel.real(tmp_path_factory.mktemp("real-demo"))
    assert real is not None, kd_wheel.NO_REAL_DEMO
    yield from _ran(tmp_path_factory, "real-ran", None if kd_wheel.real_is_installed() else real, "--no-open", prove="real")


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
