"""PT.35: nothing in this module writes outside the lab's home.

"Every file the module writes goes through one function whose root is the lab's home." Held
from outside: every file the server's process opens to write, makes, renames or removes, across
everything this module does, is under the lab's home; and a root that leads out of the home is
not followed.

The root test is marked `wire`: its world takes the build's own recorder, as every other test
that records does.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f17_cases as cases
import f17_documents as docs
import f17_support as f17
from f17_cases import T4

pytestmark = [pytest.mark.unit, pytest.mark.server]


def stray(world: Any, watch: Any) -> list[tuple[str, str]]:
    """What was written outside the lab's home. The stand-in tools' own folder is the loader's
    (its commands' log, the stand-in Prove store), and the run layer is F0's (`.poisson/`)."""
    return [w for w in watch.outside(world.home, world.tools.folder, world.folder / ".poisson")
            if "__pycache__" not in w[1] and not w[1].endswith(".pyc")]


@pytest.mark.wire
def test_pt_35_making_a_pin_a_pin_job_and_a_verify_write_only_under_the_labs_home(world: Any) -> None:
    """PT.35: no source path of this module writes a file outside the lab's home."""
    with f17.Writes() as watch:
        record = world.pinned()
        world.make(record["pin"]["recorded"]["job"], to="spec/pinned").must_be(201)
        world.pins()
    assert watch.paths, "the watch saw nothing written: the test proves nothing"
    assert stray(world, watch) == [], stray(world, watch)
    assert world.copy_in(record).returncode == 0
    with f17.Writes() as watch:
        job = world.verified(record["name"])
    assert job["check"]["lead"] == "tells them apart"
    assert stray(world, watch) == [], stray(world, watch)


@pytest.mark.waits(T4)
@pytest.mark.wire
def test_pt_35_reading_picking_and_playing_again_write_only_under_the_labs_home(world: Any, tmp_path: Path) -> None:
    """PT.35, for production: a read, a pick, a production pin job and its pin."""
    with f17.Writes() as watch:
        case, job, record = cases.pinned(world, tmp_path)
    assert stray(world, watch) == [], stray(world, watch)
    assert f17.files_under(tmp_path / "exports") == ["traces-0.jsonl", "traces-1.jsonl"], "a file was written beside the trace files"


@pytest.mark.wire
def test_pt_35_a_root_that_leads_out_of_the_home_is_not_followed(world: Any, tmp_path: Path) -> None:
    """PT.35: one writer, its root checked. With the pins folder made a link to a folder outside
    the lab's home, no pin is written through it."""
    plan, job = world.recorded()
    outside = tmp_path / "outside-the-home"
    outside.mkdir()
    assert not (world.home / "pins").exists()
    (world.home / "pins").symlink_to(outside, target_is_directory=True)
    reply = world.make(job["name"])
    assert reply.status != 201, "a pin was made through a link that leads out of the lab's home"
    assert f17.files_under(outside) == [], f"files were written outside the lab's home: {f17.files_under(outside)}"


@pytest.mark.wire
def test_pt_35_a_system_folder_named_in_a_request_is_never_a_root(world: Any) -> None:
    """A planted mistake: O51 writes the test file into the system's folder."""
    plan, job = world.recorded()
    before = f17.snapshot(world.folder)
    with f17.Writes() as watch:
        world.make(job["name"], to="tests/poisson").must_be(201)
        world.make(job["name"], to=".").status
        world.make(job["name"], to="agent")
    inside = [w for w in watch.paths if f17._within(w[1], world.folder) and ".poisson" not in w[1]]
    assert inside == [], f"the server wrote under the system's folder: {inside}"
    assert f17.moved(before, f17.snapshot(world.folder)) == []
