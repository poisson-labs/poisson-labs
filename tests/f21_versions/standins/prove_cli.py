"""The runs tests' stand-in Prove (`tests/f11_runs/standins/prove_cli.py`), run as a test here asks.

`$F21_HOW` names a JSON file, every key optional:

    {"limit": 2.0}        each conversation runs in a forked child of its own, ended after that
                          many seconds: it then gives no row back but an error, as Prove's does
    {"unmarked": ["s1"]}  the rows of these scenarios come back without the harness's word that
                          their list of files is whole
    {"lost": true}        no row comes back: each conversation's answer is an error

Without the file it runs every conversation in this one process, as the stand-in always does.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import os
import pickle
import select
import signal
import sys
import types
from pathlib import Path
from typing import Any

RUNS = Path(__file__).resolve().parents[2] / "f11_runs" / "standins" / "prove_cli.py"


def how() -> dict[str, Any]:
    try:
        return dict(json.loads(Path(os.environ["F21_HOW"]).read_text(encoding="utf-8")))
    except (KeyError, OSError):
        return {}


def in_a_child(target: Any, limit: float) -> Any:
    """The target, each call of it in a child that is killed at the limit."""

    def call(cfg: dict[str, Any], seed: int) -> Any:
        out, into = os.pipe()
        child = os.fork()
        if child == 0:
            os.close(out)
            for name in (signal.SIGINT, signal.SIGTERM):
                signal.signal(name, signal.SIG_DFL)
            try:
                episode = target(cfg, seed)
                said: Any = ("ended", (episode.outcome, float(episode.t), episode.horizon, dict(episode.meta or {})))
            except BaseException as wrong:  # noqa: BLE001 - told to the parent
                said = ("raised", f"{type(wrong).__name__}: {wrong}")
            with os.fdopen(into, "wb") as file:
                pickle.dump(said, file)
            os._exit(0)
        os.close(into)
        with os.fdopen(out, "rb") as file:
            if not select.select([file], [], [], limit)[0]:
                os.kill(child, signal.SIGKILL)
                os.waitpid(child, 0)
                raise TimeoutError("the conversation was ended at its time limit")
            word, held = pickle.load(file)  # noqa: S301 - our own child's
        os.waitpid(child, 0)
        if word == "raised":
            raise RuntimeError(held)
        outcome, t, horizon, meta = held
        return types.SimpleNamespace(outcome=outcome, t=t, horizon=horizon, meta=meta)

    return call


def scripted(target: Any) -> Any:
    script = how()
    call = in_a_child(target, float(script["limit"])) if "limit" in script else target

    def run(cfg: dict[str, Any], seed: int) -> Any:
        episode = call(cfg, seed)
        if script.get("lost"):
            raise RuntimeError("the conversation's answer was lost")
        if cfg["scenario"] in script.get("unmarked", ()):
            meta = dict(episode.meta or {})
            meta["lab"] = {key: held for key, held in meta["lab"].items() if key != "files_seen"}
            return types.SimpleNamespace(outcome=episode.outcome, t=episode.t, horizon=episode.horizon, meta=meta)
        return episode

    return run


class Imports:
    """`importlib` as the stand-in uses it, with the sweep's target wrapped."""

    util = importlib.util

    @staticmethod
    def import_module(name: str) -> Any:
        module = importlib.import_module(name)
        if name.startswith("poisson_prove"):
            return module
        return types.SimpleNamespace(**{key: scripted(held) if callable(held) else held for key, held in vars(module).items()})


def main(argv: list[str]) -> int:
    # The size of drop a sweep must be able to see is Prove's to size it by. The stand-in runs
    # every sweep it is given and does not take the words.
    while "--max-mde" in argv:
        at = argv.index("--max-mde")
        argv = [*argv[:at], *argv[at + 2:]]
    spec = importlib.util.spec_from_file_location("runs_prove_cli", RUNS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.importlib = Imports
    return int(module.main(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
