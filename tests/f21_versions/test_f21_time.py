"""What a version costs the start of a run: a time a slow machine can keep, and a number of git
commands that does not grow with the repository."""

from __future__ import annotations

import time
from typing import Any

import f21_engine as engine
import f21_repos as repos
import f21_rules as rules
from f21_repos import CODE, PROMPT

FILES = 4_000
#: Seconds. On a laptop the answer takes well under one.
MOST = 20.0
#: How many git commands may be started for one answer, however many files there are.
COMMANDS = 12


def _grown(desk: Any, folder: str, files: int) -> list[str]:
    """New files of the agent's, a hundred to a folder: their paths."""
    made = [f"desk/{folder}/part{n // 100:02}/module{n:04}.py" for n in range(files)]
    for path in made:
        repos.put(desk.top, path, f'"""Module {path}."""\n' + "VALUE = 1\n" * 40)
    return made


def test_the_time_a_version_takes(desks: Any) -> None:
    """A repository of a few thousand files, half of them committed, half of them new: its version
    is right, comes within the limit, and takes no more git commands than a small one's."""
    desk = desks()
    made = _grown(desk, "library", FILES // 2)
    desk.commit()
    made += _grown(desk, "added", FILES // 2)
    with engine.started() as ran:
        began = time.monotonic()
        held = engine.identity(desk.folder)
        took = time.monotonic() - began
    assert held == rules.expected(desk.top, desk.doc, (*CODE, *made), (PROMPT,))
    assert took < MOST, f"the version of {len(made)} files took {took:.1f} s"
    assert len(engine.verbs(ran)) <= COMMANDS, engine.verbs(ran)
