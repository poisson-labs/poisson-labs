"""A scenario's file is found in a pull request's diff whatever its name holds.

git prints a name with an accent, a quote mark, a tab or a line break in quotes, with its bytes as
escapes, unless it is asked for the names as it holds them. A name read in quotes is the name of no
file, and no pattern matches it.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pytest

import f10_support as s
import f10_text as t
from test_f10_run import advance_main, declaring, is_note, nothing_planned

pytestmark = [pytest.mark.run, pytest.mark.git]

NAMES = {"an accent": "scenarios/café.toml", "a space": "scenarios/two words.toml", "a quote mark": 'scenarios/a "late" bag.toml',
         "a line break": "scenarios/two\nlines.toml", "a line separator": "scenarios/two\u2028lines.toml", "a tab": "scenarios/a\ttab.toml"}


@pytest.fixture
def declared(scene: s.Scene) -> s.Scene:
    """`order-status` carries `files = ["scenarios/*.toml"]` on `main`."""
    advance_main(scene, {"poisson.toml": declaring((scene.runner.ws / "poisson.toml").read_text(encoding="utf-8"), {"order-status": ["scenarios/*.toml"]}),
                         "scenarios/orders.toml": 'id = "order-status"\n'})
    scene.backend.baseline["sha"] = scene.runner.main
    return scene


def checked(scene: s.Scene, files: dict[str, str | None]) -> s.Done:
    r = scene.runner
    r.branch("a-name", files)
    r.pull_request("a-name")
    scene.backend.ending["commit_sha"] = r.head
    scene.lay(s.REACHED_3)
    return scene.run()


@pytest.mark.parametrize("name", NAMES.values(), ids=NAMES)
def test_a_pull_request_that_adds_a_scenario_file_is_not_planned_whatever_the_file_is_called(declared: s.Scene, name: str) -> None:
    done = checked(declared, {name: 'id = "order-status"\n'})
    is_note(done, "setup_changed")
    nothing_planned(declared)
    assert done.code == 0


def test_a_file_of_such_a_name_that_no_pattern_matches_does_not_stop_the_check(declared: s.Scene) -> None:
    done = checked(declared, {"notes/café.toml": "a = 1\n", "agent/tools.py": "# changed\n"})
    assert t.note("setup_changed") not in [one["description"] for one in done.statuses]
    assert len(declared.planned) == 1 and len(declared.started) == 1, done.out[-800:]


@pytest.mark.parametrize("name", NAMES.values(), ids=NAMES)
def test_the_changed_names_are_the_files_own(tmp_path: Path, name: str) -> None:
    from poisson_labs.github import _git as g

    before = _repository(tmp_path)
    after = s.commit(tmp_path, "Add a file", {name: "1\n", "plain.txt": "2\n"})
    held = g.changed(tmp_path, before, after)
    assert held is not None and sorted(held) == sorted([name, "plain.txt"])
    assert all((tmp_path / one).is_file() for one in held)
    assert g.changed(tmp_path, after, after) == []


@pytest.mark.skipif(sys.platform == "darwin", reason="a Mac's disk holds no name that is not UTF-8")
def test_a_name_that_is_not_utf_8_is_the_files_own_too(tmp_path: Path) -> None:
    from poisson_labs.github import _git as g

    before = _repository(tmp_path)
    Path(os.fsdecode(os.fsencode(tmp_path) + b"/caf\xe9.toml")).write_text("1\n", encoding="utf-8")
    s.git(tmp_path, "add", "-A")
    s.git(tmp_path, "commit", "-q", "-m", "Add a file")
    [held] = g.changed(tmp_path, before, s.git(tmp_path, "rev-parse", "HEAD")) or []
    assert os.fsencode(held) == b"caf\xe9.toml" and (tmp_path / held).is_file()


def _repository(folder: Path) -> str:
    s.git(folder, "init", "-q")
    return s.commit(folder, "Start", {"README.md": "a repository\n"})
