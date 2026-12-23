"""The worlds of the other test folders, for the tests here that need a job of every kind: a fix
(`tests/f15_fix`), an experiment (`tests/f16_experiment`), a pin (`tests/f17_pinned`), a demo
recording (`tests/demo_recording`) and the demo's own system (`tests/keyless_demo`).

Each is the folder's own world, made as its own tests make it and closed when the test is done
with it. Nothing here adds to one.
"""

from __future__ import annotations

import contextlib
import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from f0_support import q, until

TESTS = Path(__file__).resolve().parents[1]


def _module(folder: str, name: str, *beside: str) -> Any:
    for one in (*beside, folder):
        if str(TESTS / one) not in sys.path:
            sys.path.insert(0, str(TESTS / one))
    return importlib.import_module(name)


@contextlib.contextmanager
def _closing(world: Any) -> Iterator[Any]:
    try:
        yield world
    finally:
        world.close()


def fix(tmp: Path, **options: Any) -> Any:
    return _closing(_module("f15_fix", "f15_support").World(tmp / "fix", **options))


#: How a fix is brought to an end, as the fix folder's own tests bring it: the stand-in Prove's control
#: file, or the stand-in Trace's answer. Each conversation of one scenario costs far more than its
#: estimate, so its side reaches the cap; or its side is slow enough to be stopped.
CAP_ON_THE_OLD_SIDE = {"control": {"cost": {"default": "0.04", "scenarios": {"refund-simple": "3.00"}},
                                   "total_usd": {"old": 0.24, "new": 0.96}, "stops_for_cost_at": "5.00"}}
CAP_ON_THE_NEW_SIDE = {"control": {"cost": {"default": "0.04", "scenarios": {"sc-costly": "3.00"}},
                                   "total_usd": {"old": 0.24, "new": 0.96}, "stops_for_cost_at": "5.00"}}
A_SLOW_NEW_SIDE = {"control": {"delay_ms": {"default": 0, "scenarios": {"sc-slow": 400}}}}
TRACE_REFUSES = {"trace": {"document": None, "exit": 1, "stderr": "error: these runs cannot be read together\n"}}


def stopped_on_the_new_side(world: Any) -> dict:
    """A fix job a person stopped once its new side had finished a conversation."""
    plan = world.planned()
    assert plan["ready"] is True, plan["not_ready"]
    job = world.start(plan["name"]).must_be(202).json["name"]

    def there() -> bool:
        made = [p / "events.jsonl" for p in world.store.iterdir() if p.name.startswith("prove-run-f15-new-")]
        return any("progress" in one.read_text(encoding="utf-8") for one in made if one.is_file())

    assert until(there, 30), "the new side finished no conversation"
    world.api.post(f"/jobs/{q(job)}/stop", {}).must_be(200)
    return world.wait(job)


def experiment(tmp: Path) -> Any:
    return _closing(_module("f16_experiment", "f16_support").ExLab(tmp / "experiment"))


def pin(tmp: Path) -> Any:
    return _closing(_module("f17_pinned", "f17_support").World(tmp / "pin"))


def recording(tmp: Path) -> Any:
    return _closing(_module("demo_recording", "dr_support", "f11_runs", "keyless_demo").World(tmp / "recording"))


def demo(tmp: Path) -> Any:
    """The demo's system, laid down as `poisson init --demo` lays it, from a wheel of the demo built
    for the tests."""
    wheel = _module("keyless_demo", "kd_wheel", "f11_runs").build(tmp / "wheel")
    world = _module("keyless_demo", "kd_world").World(tmp / "demo", demo=wheel)
    world.lay()
    return _closing(world)
