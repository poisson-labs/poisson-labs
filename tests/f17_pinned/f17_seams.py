"""The stand-ins F17's tests put in a child process, and how they are put there.

    replayer.replay(tape) -> a session with `environ`, `port` and `close()`, which returns
                             `{"misses": [{"ordinal", "namespace"}], "unconsumed": n, "judge_served": bool}`
                             put on `poisson_labs.pinned.engines` only where the build left
                             it `None`.

`check` runs the conversation in a child of its own through F11's rollout, and a pin with a
`fault` under Break's real `poisson_break.reapply.conditioned`, so neither is stood in here. What
is stood in:

- `poisson_labs.harness.build_rollout` is replaced, once `poisson_labs.harness` is imported, by
  `f17_rollout.build_rollout` (the stand-in system is no app the open harness runs);
- the contract's stand-in `poisson_prove` (`tests/contract/standins/site/`) gains the three names
  of Prove 0.6.0 that Break's `chosen` and `conditioned` and the lab read and it lacks:
  `poisson_prove.Episode`, `poisson_prove.store.config_hash` and `Store.count` (`augment`).

`check` runs wherever the developer's tests run, so the stand-ins have to reach every child:
`standins/site/sitecustomize.py` calls `hook()` at a child's start, when `POISSON_F17_SEAMS`
names this folder. The child `check` starts inherits it with the rest of its environment.

Standard library only. It shares no code with any build.
"""

from __future__ import annotations

import dataclasses
import importlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SEAMS = "poisson_labs.pinned.engines"
HARNESS = "poisson_labs.harness"
LOG_VARIABLE = "POISSON_F17_SEAMS_LOG"


def _note(what: str, **more: Any) -> None:
    log = os.environ.get(LOG_VARIABLE)
    if log:
        with open(log, "a", encoding="utf-8") as out:
            out.write(json.dumps({"what": what, "pid": os.getpid(), "cwd": os.getcwd(), **more}) + "\n")


@dataclasses.dataclass
class Episode:
    """STAND-IN for `poisson_prove.Episode` (Prove 0.6.0): the four fields a rollout returns."""

    outcome: Any
    t: Any
    horizon: Any
    meta: dict = dataclasses.field(default_factory=dict)


def _count(self: Any, run_id: str) -> int:
    """STAND-IN for `Store.count(run_id)`: the rows the run holds."""
    return len(self.read(run_id).to_dict("records"))


def _config_hash(cfg: Any) -> str:
    """STAND-IN for `poisson_prove.store.config_hash(cfg)`: the stand-in Prove's hash of the cell
    (`tests/action_loop/prove_cli.py`), which every F17 recording and laid row is named by."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import f17_rollout

    return f17_rollout._cell_hash(cfg)


def augment(module: Any) -> None:
    """Give the contract's stand-in `poisson_prove` (or its `store`) Prove 0.6.0's names it
    lacks. Real Prove is left as it is."""
    package = sys.modules.get("poisson_prove")
    if package is None or not getattr(package, "STAND_IN", False):
        return
    if not hasattr(package, "Episode"):
        package.Episode = Episode
    store = sys.modules.get("poisson_prove.store")
    if store is not None:
        if not hasattr(store, "config_hash"):
            store.config_hash = _config_hash
        if hasattr(store, "Store") and not hasattr(store.Store, "count"):
            store.Store.count = _count


def _harness(module: Any) -> None:
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import f17_rollout

    module.build_rollout = f17_rollout.build_rollout


def put(module: Any) -> list[tuple[str, Any]]:
    """Put the stand-in replayer on the seam module where it holds `None`. Returns what was
    there."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import f17_gateway

    was = [("replayer", getattr(module, "replayer", None))]
    if getattr(module, "replayer", None) is None:
        module.replayer = f17_gateway.Replayer()
    return was


#: What is done to each module once it is loaded.
AFTER = {SEAMS: put, HARNESS: _harness, "poisson_prove": augment, "poisson_prove.store": augment}


class _Finder:
    """Loads the real seam module, then puts the stand-ins on it."""

    def __init__(self) -> None:
        self._busy = False

    def find_spec(self, name: str, path: object = None, target: object = None) -> object:
        if name not in AFTER or self._busy:
            return None
        self._busy = True
        try:
            spec = importlib.util.find_spec(name)
        finally:
            self._busy = False
        if spec is None or spec.loader is None:
            return None
        spec.loader = _Loader(spec.loader, AFTER[name])
        return spec

    def invalidate_caches(self) -> None:
        pass


class _Loader:
    def __init__(self, inner: Any, after: Any) -> None:
        self._inner, self._after = inner, after

    def create_module(self, spec: Any) -> Any:
        return self._inner.create_module(spec)

    def exec_module(self, module: Any) -> None:
        self._inner.exec_module(module)
        self._after(module)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def hook() -> None:
    sys.meta_path.insert(0, _Finder())
