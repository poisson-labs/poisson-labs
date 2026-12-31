"""When the lab hands Break a version for a hunt, and when it hands none: every file that Python runs
on the way to the function the hunt calls has to be one of the version's, and with no function to
look at there is no version. `--version` starts no hunt, so the lab does nothing.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from test_f21_hunts import DIGEST, NO_VERSION, NOT_NAMED, STALE, VARIABLE, World, brakes_last, hunts, lines_of_the_lab, tree, written  # noqa: F401

LEAF = "from desk_agent import desk, old  # noqa: F401\n"
FLAG = "FLAG = 1\n"


@pytest.fixture
def desks(hunts: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:  # noqa: F811
    """Makes a desk with these files beside the agent's own, and asks what a command is handed there."""
    monkeypatch.setenv("POISSON_LAB_HOME", str(tmp_path / "a-home"))

    def make(paths: tuple[str, ...], files: dict[str, str], target: str = "desk_agent:desk") -> World:
        return hunts(up=False, files=files, setup={"paths": paths}, settings={"target": target})  # type: ignore[no-any-return]

    return make


def handed(world: World, *words: str) -> tuple[str | None, str | None]:
    from poisson_labs.server import _versions

    return _versions.for_hunt(world.folder, words)


def kept(folder: Path) -> list[str]:
    return sorted(path.name for path in (folder / "versions").iterdir()) if (folder / "versions").is_dir() else []


# ---- the files on the way to the function

PACKAGE = {"legacy/__init__.py": FLAG, "legacy/old_agent.py": LEAF}
DEEP = {"legacy/__init__.py": FLAG, "legacy/desks/__init__.py": FLAG, "legacy/desks/old_agent.py": LEAF}
#: What the setup names beside the agent's own file, the files there are, the function's module, and
#: the first file on the way that the version does not cover.
WAYS = {
    "a-package-that-is-not-named": (("legacy/old_agent.py",), PACKAGE, "legacy.old_agent", "legacy/__init__.py"),
    "an-empty-one": (("legacy/old_agent.py",), {**PACKAGE, "legacy/__init__.py": ""}, "legacy.old_agent", "legacy/__init__.py"),
    "the-second-of-two": (("legacy/__init__.py", "legacy/desks/old_agent.py"), DEEP, "legacy.desks.old_agent", "legacy/desks/__init__.py"),
    "the-first-of-two": (("legacy/desks/old_agent.py",), DEEP, "legacy.desks.old_agent", "legacy/__init__.py"),
    "the-module-itself": (("legacy/__init__.py",), PACKAGE, "legacy.old_agent", "legacy/old_agent.py"),
    "one-git-does-not-list": (("legacy/old_agent.py",), {**PACKAGE, ".gitignore": "break-runs/\n__pycache__/\nlegacy/__init__.py\n"},
                              "legacy.old_agent", "legacy/__init__.py"),
    "a-module-that-is-not-there": (("legacy",), PACKAGE, "legacy.no_agent", "legacy/no_agent.py"),
}


@pytest.mark.parametrize("old", [False, True], ids=["the-target", "the-old-side"])
@pytest.mark.parametrize("way", WAYS)
def test_a_file_on_the_way_that_the_version_does_not_cover_is_named(desks: Any, way: str, old: bool) -> None:
    paths, files, module, first = WAYS[way]
    world = desks(("desk_agent.py", *paths), files, "desk_agent:desk" if old else f"{module}:desk")
    words = ["recheck", "--old", f"{module}:old"] if old else ["hunt"]
    assert handed(world, *words) == (None, NOT_NAMED.format(file=first))
    assert kept(world.tmp.parent / "a-home") == []


@pytest.mark.parametrize("paths", [("legacy",), ("legacy/__init__.py", "legacy/desks/__init__.py", "legacy/desks/old_agent.py")], ids=["the-folder", "each-file"])
def test_with_every_file_on_the_way_covered_the_version_is_handed_over(desks: Any, paths: tuple[str, ...]) -> None:
    """And an edit to a package's own file is another version."""
    world = desks(("desk_agent.py", *paths), DEEP, "legacy.desks.old_agent:desk")
    digest, line = handed(world, "recheck", "--old=legacy.desks.old_agent:old")
    assert digest is not None and DIGEST.fullmatch(digest) and line is None
    (world.folder / "legacy" / "__init__.py").write_text("FLAG = 2\n", encoding="utf-8")
    after, line = handed(world, "hunt")
    assert after is not None and after != digest and line is None


def test_a_folder_with_no_file_of_a_packages_own_is_no_file_on_the_way(desks: Any) -> None:
    world = desks(("desk_agent.py", "legacy/old_agent.py"), {"legacy/old_agent.py": LEAF}, "legacy.old_agent:desk")
    assert DIGEST.fullmatch(str(handed(world, "hunt")[0]))


def test_a_real_hunt_past_a_package_that_is_not_named_has_no_version(desks: Any) -> None:
    world = desks(("desk_agent.py", "legacy/old_agent.py"), PACKAGE, "legacy.old_agent:desk")
    done = world.hunt("past-it", environ={VARIABLE: STALE})
    assert [line for line in done.stderr.splitlines() if NO_VERSION[:-1] in line] == [NOT_NAMED.format(file="legacy/__init__.py")]
    assert brakes_last(world)["version"] is None and kept(world.home) == []
    runs = world.runs_of("past-it")
    assert runs and all(set(written(run)) == {None} for run in runs)


# ---- no function to look at


def ends_alike(done: subprocess.CompletedProcess[str], alone: subprocess.CompletedProcess[str]) -> None:
    assert (done.returncode, done.stdout) == (alone.returncode, alone.stdout)


SETTINGS = {
    "no-toml": "no toml [",
    "nothing-in-it": "",
    "no-target": "version = 1\n",
    "a-target-that-is-a-word": 'version = 1\ntarget = "desk_agent:desk"\n',
    "no-function-named": 'version = 1\n[target]\nkind = "rollout"\ncases = "two.jsonl"\n',
    "a-number": 'version = 1\n[target]\nkind = "rollout"\nentry = 3\ncases = "two.jsonl"\n',
    "a-module-alone": 'version = 1\n[target]\nkind = "rollout"\nentry = "desk_agent"\ncases = "two.jsonl"\n',
    "a-module-and-a-colon": 'version = 1\n[target]\nkind = "rollout"\nentry = "desk_agent:"\ncases = "two.jsonl"\n',
    "an-empty-word": 'version = 1\n[target]\nkind = "rollout"\nentry = ""\ncases = "two.jsonl"\n',
}


@pytest.mark.parametrize("settings", SETTINGS)
def test_with_no_function_to_look_at_no_version_is_handed_over(hunts: Any, settings: str) -> None:  # noqa: F811
    """Break then says what is wrong with its own file."""
    world = hunts(up=False)
    (world.folder / "break.toml").write_text(SETTINGS[settings], encoding="utf-8")
    done = world.hunt("none", environ={VARIABLE: STALE}, check=False)
    assert brakes_last(world)["version"] is None and kept(world.home) == []
    alone = world.hunt("none", lab=False, check=False)
    ends_alike(done, alone)
    assert done.returncode != 0 and lines_of_the_lab(done, alone) == [NO_VERSION]


def test_an_old_side_that_names_no_function_is_handed_no_version(desks: Any) -> None:
    world = desks(("desk_agent.py",), {})
    assert DIGEST.fullmatch(str(handed(world, "recheck")[0]))
    for words in (["--old", "desk_agent"], ["--old=desk_agent"], ["--old="], ["--old"]):
        assert handed(world, "recheck", *words) == (None, NO_VERSION), words


# ---- a command that prints Break's version


@pytest.mark.parametrize("in_git", [True, False], ids=["a-folder-with-a-version", "a-folder-with-none"])
@pytest.mark.parametrize("words", [["--version", "hunt"], ["--plain", "--version", "rate"]], ids=" ".join)
def test_a_command_that_prints_breaks_version_is_breaks_own(hunts: Any, words: list[str], in_git: bool) -> None:  # noqa: F811
    world = hunts(up=False)
    if not in_git:
        shutil.rmtree(world.folder / ".git")
    home, folder = tree(world.home), tree(world.folder)
    done = world.poisson("break", *words, environ={VARIABLE: STALE})
    assert brakes_last(world)["version"] == STALE, "the environment was changed"
    alone = world.breaks(*words, environ={VARIABLE: STALE})
    ends_alike(done, alone)
    assert done.returncode == 0 and done.stderr == alone.stderr
    assert tree(world.home) == home and tree(world.folder) == folder
