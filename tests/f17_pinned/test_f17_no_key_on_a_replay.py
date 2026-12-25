"""A pin made on another job's recorded replies asks no place for a key; one that records reads
its key as before.

The keychain is the loader's stand-in `security` command, which writes down how it is asked and
answers the word in its file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.server

WORD = "f17-made-up-word-in-the-keychain"


def value_asks(world: Any) -> list[str]:
    log = world.tools.folder / "keychain.log"
    lines = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    return [line for line in lines if "-w" in line.split()]


def handed(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """For each side of a job from here on: whether the environment its gateway is given holds
    the keychain's word."""
    from poisson_labs.server import _jobs as jobs

    seen: list[bool] = []
    real = jobs.Worker._environment

    def watched(self: Any, *given: Any, **named: Any) -> dict[str, str]:
        env = real(self, *given, **named)
        seen.append(WORD in env.values())
        return env

    monkeypatch.setattr(jobs.Worker, "_environment", watched)
    return seen


def test_a_pin_on_recorded_replies_asks_for_no_key_and_one_that_records_finds_its_own(world: Any, tmp_path: Path,
                                                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    name = world.fx.environ_names["key"]
    world.backend._setenv(name, None)
    (world.folder / ".env").unlink(missing_ok=True)
    (world.tools.data / "keychain").write_text(WORD + "\n", encoding="utf-8")
    seen = handed(monkeypatch)
    _, first = world.recorded()
    assert first["status"] == "done", world.log(first["name"])
    assert seen and all(seen), "a pin that records a conversation was not given the keychain's key"
    assert value_asks(world), "a pin that records a conversation did not read the keychain"

    (world.tools.folder / "keychain.log").unlink()
    seen.clear()
    plan, second = world.recorded(recording=first["name"])
    assert plan["keys"] == [] and second["status"] == "done", (plan["keys"], world.log(second["name"]))
    assert seen and not any(seen), "a pin on recorded replies was handed a key"
    assert value_asks(world) == []


def test_a_pin_on_recorded_replies_that_prove_refuses_asks_the_keychain_for_nothing(world: Any) -> None:
    """The replay did not start: Prove's error line is kept, and the keychain is not asked for a
    key to look for in it."""
    _, first = world.recorded()
    assert first["status"] == "done", world.log(first["name"])
    world.backend._setenv(world.fx.environ_names["key"], None)
    (world.folder / ".env").unlink(missing_ok=True)
    (world.tools.data / "keychain").write_text(WORD + "\n", encoding="utf-8")
    (world.tools.folder / "keychain.log").unlink(missing_ok=True)
    said = "cannot read sweep file spec/prove.toml"
    world.control(try_refused={"exit": 1, "line": said})
    _, second = world.recorded(recording=first["name"])
    assert second["status"] == "failed", second
    assert any(said in line for line in world.log(second["name"])), world.log(second["name"])
    assert value_asks(world) == []
