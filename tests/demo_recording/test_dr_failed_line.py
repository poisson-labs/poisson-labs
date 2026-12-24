"""The line a recording's Prove ends with, when a side or a replay of it fails.

A line is kept in the job's log only when it holds no key of a place the job read one from. A
side recorded reads its key where any paid run does. A replay reads none, so the keychain is not
asked when one fails.

The keychain is a stand-in `security` command that writes down how it is asked and answers a
made-up word.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.server

KEY = "OPENAI_API_KEY"
WORD = "dr-made-up-word-in-the-env-file"
IN_THE_KEYCHAIN = "dr-made-up-word-in-the-keychain"


def keychain(world: Any) -> Path:
    """Put a keychain that holds the key on `PATH`: the file it writes each question in."""
    log: Path = world.tools.folder / "keychain-asked.log"
    command = world.tools.bin / "security"
    command.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\necho "{IN_THE_KEYCHAIN}"\n', encoding="utf-8")
    command.chmod(0o755)
    return log


def value_asks(log: Path) -> int:
    lines = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    return len([line for line in lines if "-w" in line.split()])


def test_a_failed_replay_asks_the_keychain_for_nothing(world: Any) -> None:
    import dr_read

    log = keychain(world)
    world._setenv(KEY, None)
    (world.folder / ".env").unlink(missing_ok=True)
    said = "error: the target could not be imported"
    asked: list[int] = []

    def sealed(tapes: Path) -> None:
        asked.append(value_asks(log))
        if len(asked) == 2:                                    # both sides are sealed: what follows are the replays
            world.how(exit={"sweep": 3}, stderr=said)

    rec = dr_read.run_once(world, after_seal=sealed)
    assert rec.error is None and rec.job is not None, rec.error
    assert rec.job["status"] == "failed" and any("Prove's replay stopped" in line and said in line for line in rec.log), rec.log
    assert asked[0] >= 1, "the recorded side did not read its key from the keychain"
    assert value_asks(log) == asked[1], "the keychain was asked for a key to look for in a replay's line"


@pytest.mark.parametrize("part", ["a side", "a replay", "the comparison"])
def test_a_failed_line_with_the_env_files_key_is_not_kept(world: Any, monkeypatch: pytest.MonkeyPatch, part: str) -> None:
    """The key is in the folder's `.env` alone. It is looked for under every name the plan lists."""
    import dr_read
    from poisson_labs.server import _jobs as jobs
    from poisson_labs.server import _tools as tools

    looked: list[tuple[Any, list[str]]] = []
    look = jobs.key_values

    def looking(setup: Any, folder: Any = None, more: Any = (), **named: Any) -> list[str]:
        looked.append((folder, list(more or ())))
        return look(setup, folder, more, **named)

    monkeypatch.setattr(jobs, "key_values", looking)
    world._setenv(KEY, None)
    said = f"error: refused {WORD}"
    env_file = world.folder / ".env"
    sealed_sides: list[Path] = []

    def sealed(tapes: Path) -> None:
        sealed_sides.append(tapes)
        if part == "a replay" and len(sealed_sides) == 2:
            world.how(exit={"sweep": 3}, stderr=said)

    def before(of: Any, plan: dict) -> None:
        if part == "a side":
            of.how(exit={"sweep": 3}, stderr=said)

    if part == "the comparison":
        real = tools.run

        def run(command: str, args: list[str], *more: Any, **named: Any) -> Any:
            ran = real(command, args, *more, **named)
            return tools.Ran(ran.argv, 1, "", said + "\n") if args[:1] == ["diff"] else ran

        monkeypatch.setattr(tools, "run", run)
    env_file.write_text(f"{KEY}={WORD}\n", encoding="utf-8")
    rec = dr_read.run_once(world, before_start=before, after_seal=sealed)
    assert rec.error is None and rec.job is not None, rec.error or rec.plan
    assert rec.job["status"] == "failed", (rec.job["status"], rec.log)
    assert any(line.endswith("stopped with an error.") for line in rec.log), rec.log
    assert WORD not in json.dumps([rec.log, rec.job])
    assert looked and all(names == [key["name"] for key in rec.plan["keys"]] != [] for _, names in looked), looked
