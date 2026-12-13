"""A fix job's Prove holds no key.

Each side of a fix job is a sweep of Prove started by the job, and Prove starts the agent's own
processes. The job's gateway holds the keys and puts each on the request it belongs to, so
neither side's Prove is given a provider's key, nor any variable whose name is shaped like a key
or a token (ending `_KEY`, `_TOKEN`, `_SECRET` or `_PASSWORD`, or holding `API_KEY`). The same
holds of the dry runs the plan asks.
"""

from __future__ import annotations

import os
import signal
import subprocess
from typing import Any

import pytest

pytestmark = pytest.mark.server

PLANTED = {"MADE_UP_VENDOR_API_KEY": "planted-word-one", "MADE_UP_SERVICE_TOKEN": "planted-word-two",
           "MADE_UP_DB_PASSWORD": "planted-word-three", "MADE_UP_SIGNING_SECRET": "planted-word-four",
           "MADE_UP_STORE_KEY": "planted-word-five"}
SHAPED = ("_KEY", "_TOKEN", "_SECRET", "_PASSWORD")


def watch_children(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Record the environment of every Prove the server starts from here on, and plant
    key-shaped variables in the server's own environment, each holding a planted word."""
    seen: list[dict[str, Any]] = []
    real = subprocess.Popen

    class Watched(real):  # type: ignore[type-arg, misc]
        def __init__(self, args: Any, *more: Any, **named: Any) -> None:
            words = [str(word) for word in args] if isinstance(args, (list, tuple)) else [str(args)]
            if os.path.basename(words[0]) == "poisson-prove":
                env = named.get("env")
                seen.append({"argv": words, "env": dict(os.environ if env is None else env), "before": named.get("preexec_fn")})
            super().__init__(args, *more, **named)

    monkeypatch.setattr(subprocess, "Popen", Watched)
    for name, word in PLANTED.items():
        monkeypatch.setenv(name, word)
    return seen


def holds_no_key(seen: list[dict[str, Any]], sweeps: int) -> None:
    ran = [one for one in seen if "sweep" in one["argv"] and "--dry-run" not in one["argv"]]
    assert len(ran) >= sweeps, f"{len(ran)} sweeps of Prove were seen, not {sweeps}"
    for one in seen:
        env = one["env"]
        shaped = sorted(name for name in env if name.upper().endswith(SHAPED) or "API_KEY" in name.upper())
        assert shaped == [], f"Prove ({' '.join(one['argv'][1:3])}) was started with key-shaped variables: {shaped}"
        told = sorted(name for name, value in env.items() if value in PLANTED.values())
        assert told == [], f"a planted word reached Prove under {told}"


def test_neither_side_of_a_fix_job_gives_prove_a_key(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = watch_children(monkeypatch)
    plan, job = world.run()
    assert job["status"] == "done", world.log(job["name"])
    holds_no_key(seen, sweeps=2)


def takes_an_interrupt(before: Any) -> bool:
    """Whether a child started with this `preexec_fn` has the interrupt signal at its default,
    even when the process that starts it ignores the signal: tried in a forked child, as
    `subprocess` runs it."""
    if before is None:
        return False
    pid = os.fork()
    if pid == 0:
        try:
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            before()
            os._exit(0 if signal.getsignal(signal.SIGINT) == signal.SIG_DFL else 1)
        except BaseException:  # noqa: BLE001 - the forked child reports by its exit code alone
            os._exit(2)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 0


def sweeps_take_an_interrupt(seen: list[dict[str, Any]], sweeps: int) -> None:
    """A job stops its Prove with an interrupt, and Prove writes what it has on one. A server
    started in the background ignores the signal and its children inherit that, so each sweep
    is started with the signal put back to its default."""
    ran = [one for one in seen if "sweep" in one["argv"] and "--dry-run" not in one["argv"]]
    assert len(ran) >= sweeps, f"{len(ran)} sweeps of Prove were seen, not {sweeps}"
    for one in ran:
        assert takes_an_interrupt(one["before"]), f"Prove ({' '.join(one['argv'][1:3])}) would start with the interrupt signal as its parent has it"


def test_each_side_of_a_fix_job_starts_prove_so_that_it_takes_an_interrupt(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = watch_children(monkeypatch)
    plan, job = world.run()
    assert job["status"] == "done", world.log(job["name"])
    sweeps_take_an_interrupt(seen, sweeps=2)
