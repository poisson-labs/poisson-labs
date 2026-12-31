"""A hunt with a file that leads nowhere, is of another type or cannot be read is refused whole, and
its other runs are not written without it. What a killed command leaves is no damage.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import f23_desk as desk
import f23_made as made
import f23_rules as rules
from f23_world import read

SEARCH = f"{desk.SMALL}-search"
NOWHERE = "/nowhere/that/is"
#: A folder whose rights are taken away is read by root all the same.
NOT_ROOT = pytest.mark.skipif(os.geteuid() == 0, reason="root reads every folder")


def a_link_to_nowhere(path: Path) -> None:
    shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
    path.symlink_to(NOWHERE)


def a_file(path: Path) -> None:
    shutil.rmtree(path)
    path.write_text("held", encoding="utf-8")


def not_readable(path: Path) -> None:
    path.chmod(0)


@pytest.fixture
def hunt(small: Any) -> Any:
    """The small hunt's folder, put back as it was. Rights that were taken away are given back first."""
    with made.kept(small.hunt_folder(desk.SMALL), small.aside) as folder:
        try:
            yield folder
        finally:
            for path in (folder / "store", folder / "store" / SEARCH, folder / "store" / SEARCH / "episodes"):
                if path.is_dir() and not path.is_symlink():
                    path.chmod(0o755)


def refused(small: Any, to: Path, who: str) -> None:
    done = small.write("--hunt", desk.SMALL, "--to", str(to))
    assert (done.returncode, done.stdout, done.stderr) == (1, "", f"poisson results: {who}: {rules.HUNT_DAMAGED[1]}\n")
    assert not to.exists(), "nothing was to be written"


# ---- a run


def manifest_leads_nowhere(run: Path) -> None:
    """And the run has no row, so its manifest is all that says it is one."""
    for part in made.parts(run):
        part.unlink()
    a_link_to_nowhere(run / "manifest.json")


def without_manifest(damage: Callable[[Path], None]) -> Callable[[Path], None]:
    def change(run: Path) -> None:
        (run / "manifest.json").unlink()
        damage(run / "episodes")

    return change


def with_manifest(damage: Callable[[Path], None]) -> Callable[[Path], None]:
    return lambda run: damage(run / "episodes")


RUNS = [
    pytest.param(manifest_leads_nowhere, id="manifest-leads-nowhere"),
    pytest.param(a_link_to_nowhere, id="folder-leads-nowhere"),
    pytest.param(not_readable, id="folder-not-readable", marks=NOT_ROOT),
    pytest.param(without_manifest(a_file), id="no-manifest-and-episodes-a-file"),
    pytest.param(without_manifest(not_readable), id="no-manifest-and-episodes-not-readable", marks=NOT_ROOT),
    pytest.param(without_manifest(a_link_to_nowhere), id="no-manifest-and-episodes-lead-nowhere"),
    pytest.param(with_manifest(a_file), id="episodes-a-file"),
    pytest.param(with_manifest(not_readable), id="episodes-not-readable", marks=NOT_ROOT),
    pytest.param(with_manifest(a_link_to_nowhere), id="episodes-lead-nowhere"),
]


@pytest.mark.parametrize("damage", RUNS)
def test_a_damaged_run_is_refused_and_the_others_are_not_written(small: Any, hunt: Path, tmp_path: Path, damage: Any) -> None:
    damage(hunt / "store" / SEARCH)
    refused(small, tmp_path / "records", SEARCH)


@pytest.mark.parametrize("damage", [a_file, pytest.param(not_readable, marks=NOT_ROOT), a_link_to_nowhere])
def test_the_preview_of_a_run_whose_rows_cannot_be_looked_for_is_refused(small: Any, hunt: Path, damage: Any) -> None:
    """It is not answered as a run with no row."""
    run = small.run_of(desk.SMALL, "search")
    damage(hunt / "store" / SEARCH / "episodes")
    reply = small.preview(run.name)
    assert reply.status == 409 and rules.HUNT_DAMAGED[0] in reply.text and rules.HUNT_DAMAGED[1] in reply.text, reply.text


def no_episodes(left: Path) -> None:
    left.mkdir()


def empty_episodes(left: Path) -> None:
    (left / "episodes").mkdir(parents=True)


def a_stray_file(left: Path) -> None:
    left.write_text("held", encoding="utf-8")


@pytest.mark.parametrize("leave", [no_episodes, empty_episodes, a_stray_file])
def test_what_holds_no_manifest_and_no_row_is_no_run(small: Any, hunt: Path, tmp_path: Path, leave: Any) -> None:
    leave(hunt / "store" / f"{desk.SMALL}-shrink-1")
    done = small.write("--hunt", desk.SMALL, "--to", str(tmp_path / "records"))
    assert done.returncode == 0, done.stderr
    assert len(list((tmp_path / "records").iterdir())) == 2


@pytest.mark.parametrize("folder_is_there", [True, False])
def test_a_run_with_a_manifest_and_no_row_yet_is_written(small: Any, hunt: Path, folder_is_there: bool) -> None:
    """Also without the empty folder, which a copy made by git does not have."""
    run = small.run_of(desk.SMALL, "search")
    shutil.rmtree(hunt / "store" / SEARCH / "episodes")
    if folder_is_there:
        (hunt / "store" / SEARCH / "episodes").mkdir()
    assert small.record(run.name)["runs"][0]["rows"] == []


# ---- a hunt's store


@pytest.mark.parametrize("damage", [a_file, pytest.param(not_readable, marks=NOT_ROOT), a_link_to_nowhere])
def test_a_store_that_cannot_be_read_is_damage(small: Any, hunt: Path, tmp_path: Path, damage: Any) -> None:
    damage(hunt / "store")
    refused(small, tmp_path / "records", desk.SMALL)


def test_a_hunt_with_no_store_holds_no_run_yet(small: Any, hunt: Path, tmp_path: Path) -> None:
    shutil.rmtree(hunt / "store")
    done = small.write("--hunt", desk.SMALL, "--to", str(tmp_path / "records"))
    assert (done.returncode, done.stdout, done.stderr) == (1, "", f"poisson results: the hunt {desk.SMALL} holds no run yet.\n")


def test_a_damaged_hunt_does_not_hide_the_others(small: Any, hunt: Path) -> None:
    other = small.hunt_folder("a-whole-one")
    shutil.copytree(hunt, other)
    try:
        a_file(hunt / "store")
        run = small.run_of("a-whole-one", "search")
        assert len(read(small.preview(run.name).raw)["runs"][0]["rows"]) == 16
    finally:
        shutil.rmtree(other)
