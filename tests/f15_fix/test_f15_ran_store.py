"""A fix's printed commands name the store they read.

The fix record's `ran` holds the two reads the fix job made for its answer, Trace's `fix-check`
and Prove's `diff`. Each runs as printed: pasted in the system's folder it reads the same store
the job read, named with `--store` as that folder sees it (from the folder when the store is
inside it, whole when it is not). The fix plan's dry run pairs with the baseline's stored run, so
its line names that store too; it stays the record of the plan's own dry run, whose spec is the
plan's and is not kept, and it spends nothing (`--dry-run`).
"""

from __future__ import annotations

import os
import shlex
from pathlib import Path
from typing import Any

import pytest

import f15_support as f15

pytestmark = pytest.mark.server


def _store_of(printed: str) -> str:
    words = shlex.split(printed)
    assert words.count("--store") == 1, printed
    return words[words.index("--store") + 1]


def _resolves_to(printed: str, folder: Path, store: Path) -> bool:
    named = Path(_store_of(printed))
    return os.path.realpath(named if named.is_absolute() else folder / named) == os.path.realpath(store)


def _as_printed(argv: list[str], tool: str, folder: Path) -> list[str]:
    """A command a job ran, its store written as a command typed in `folder` names it."""
    words = list(argv)
    at = words.index("--store") + 1
    held, top = os.path.realpath(words[at]), os.path.realpath(folder)
    words[at] = os.path.relpath(held, top) if held.startswith(top + os.sep) else held
    return [tool, *words]


def _made(worlds: Any) -> tuple[Any, dict, dict]:
    world = worlds(trace={"document": "trace/left_out.json", "exit": 0})
    plan, job = world.run()
    assert job["status"] == "done", world.log(job["name"])
    return world, plan, world.fix(job["name"]).must_be(200).json


def test_the_fix_records_fix_check_line_is_the_command_the_job_ran(worlds: Any) -> None:
    world, _, record = _made(worlds)
    lines = record["ran"]
    assert isinstance(lines, list) and len(lines) == 2, lines
    [ran] = world.fix_checks()
    assert shlex.split(lines[0]) == _as_printed(ran["argv"], "poisson-trace", world.folder), (lines[0], ran["argv"])
    assert _resolves_to(lines[0], world.folder, world.store)


def test_the_fix_records_diff_line_names_the_store_it_read(worlds: Any) -> None:
    world, _, record = _made(worlds)
    line = record["ran"][1]
    words = shlex.split(line)
    assert words[:2] == ["poisson-prove", "diff"] and "--json" in words, line
    assert _resolves_to(line, world.folder, world.store)
    printed = [_as_printed(one["argv"], "poisson-prove", world.folder) for one in world.proves("diff")]
    assert sorted(words) in [sorted(one) for one in printed], (line, printed)


def test_a_fix_plans_dry_run_line_names_the_store_its_pairing_reads(worlds: Any) -> None:
    world, plan, _ = _made(worlds)
    paired = [line for line in plan["ran"] if "--pair-with" in shlex.split(line)]
    assert paired, plan["ran"]
    for line in paired:
        words = shlex.split(line)
        assert "--dry-run" in words, line
        assert _resolves_to(line, world.folder, world.store)
        assert not [word for word in words if word.endswith(".toml")], "the plan's own spec is not named"
    assert f15.FIX_SCHEMA
