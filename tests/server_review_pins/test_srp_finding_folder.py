"""A finding named by a pin plan is one of the system's own files. Break writes a hunt's findings
under the folder it is run in, `break-runs/<hunt>/findings/<n>.toml`, which is the system's folder.
A path that leads anywhere else is refused before anything opens it, so it answers the same
whether a finding, another file or nothing is there, and nothing from outside the folder reaches a
job or a pin."""

from __future__ import annotations

import importlib
import os
from pathlib import Path
from typing import Any

import pytest

import f17_documents as docs

pytestmark = [pytest.mark.server]

PRIVATE = "srp-outside-the-folder-bytes"


def _asked(world: Any, path: Path, client: str = "cli") -> tuple[int, Any]:
    reply = world.api.with_(client=client).post(f"/systems/{world.s}/plans", {"kind": "pin", "pin_of": {"finding": str(path)}, "cap_usd": "1.00"})
    return reply.status, (reply.json or {}).get("reason")


def _plans(world: Any) -> list[str]:
    return sorted(item["name"] for item in world.api.items(f"/systems/{world.s}/plans"))


def test_a_finding_break_can_read_outside_the_folder_answers_as_one_that_is_not_there(world: Any, tmp_path: Path) -> None:
    """A whole hunt beside the system's folder, its finding one Break reads and would pin: the
    plan call answers 400 `finding`, as it does for a path there with no file, and makes no plan."""
    finding = docs.lay_hunt(tmp_path / "break-runs")
    before = _plans(world)
    for client in ("cli", "mcp"):
        there, missing = _asked(world, finding, client), _asked(world, finding.with_name("no-such-finding.toml"), client)
        assert there == missing == (400, "finding"), f"{client}: a finding outside the folder answers {there}, no file there answers {missing}"
    assert _plans(world) == before, "a plan was made from a finding outside the system's folder"


def test_a_link_in_the_folder_to_a_finding_outside_it_is_outside(world: Any, tmp_path: Path) -> None:
    """A link inside the system's folder is followed: where it leads is what is asked about."""
    finding = docs.lay_hunt(tmp_path / "break-runs")
    link = world.folder / "linked-finding.toml"
    link.symlink_to(finding)
    hunts = world.folder / "linked-runs"
    hunts.symlink_to(tmp_path / "break-runs", target_is_directory=True)
    try:
        assert _asked(world, link) == (400, "finding")
        assert _asked(world, hunts / docs.HUNT / "findings" / "3.toml") == (400, "finding")
    finally:
        link.unlink()
        hunts.unlink()


@pytest.mark.parametrize("what", ["a finding", "another file", "nothing"])
def test_a_path_outside_the_folder_is_refused_before_anything_opens_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, what: str) -> None:
    """With the system's folder given, a path outside it is refused 400 `finding` and no process
    is started to read it."""
    pinjob = importlib.import_module("poisson_labs.server._pinjob")
    wire = importlib.import_module("poisson_labs.server._wire")
    folder = tmp_path / "system"
    folder.mkdir()
    path = tmp_path / "break-runs" / docs.HUNT / "findings" / "3.toml"
    if what == "a finding":
        docs.lay_hunt(tmp_path / "break-runs")
    elif what == "another file":
        path.parent.mkdir(parents=True)
        path.write_text("not a finding\n", encoding="utf-8")
    started: list[Any] = []

    def run(argv: Any, *args: Any, **kw: Any) -> Any:
        started.append(argv)
        raise OSError("no process is started in this test")

    monkeypatch.setattr(pinjob.subprocess, "run", run)
    with pytest.raises(wire.Refuse) as refused:
        pinjob.read_finding(str(path), folder)
    assert (refused.value.error, refused.value.reason) == ("bad_request", "finding")
    assert started == [], f"a process was started to read {what} outside the folder"


@pytest.mark.recorder
@pytest.mark.wire
def test_a_finding_in_the_folder_is_still_planned_and_recorded(world: Any) -> None:
    """What the rule leaves as it was: a hunt where Break writes it, under the system's folder,
    is planned, and its job keeps the finding's file."""
    world.on_wire()
    finding = docs.lay_hunt(world.folder / "break-runs")
    plan, job = world.recorded({"finding": str(finding)})
    assert job["status"] == "done", world.log(job["name"])
    assert (world.job_folder(job["name"]) / "finding.toml").read_bytes() == finding.read_bytes()


def _holding(root: Path, text: str) -> list[str]:
    found = []
    for path in root.rglob("*"):
        try:
            if path.is_file() and text.encode() in path.read_bytes():
                found.append(str(path.relative_to(root)))
        except OSError:
            continue
    return found


def test_a_finding_that_leads_out_of_the_folder_by_the_time_its_job_runs_is_not_copied(world: Any, tmp_path: Path) -> None:
    """A plan made from a finding in the folder, whose path is a link out of the folder by the
    time the job runs: the job fails, and the lab's home holds none of the file it leads to."""
    finding = docs.lay_hunt(world.folder / "break-runs")
    plan = world.planned({"finding": str(finding)})
    assert plan["ready"] is True, plan["not_ready"]
    private = tmp_path / "private.toml"
    private.write_text(finding.read_text(encoding="utf-8") + f'\nnote = "{PRIVATE}"\n', encoding="utf-8")
    finding.unlink()
    finding.symlink_to(private)
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    kept = _holding(world.home, PRIVATE)
    assert kept == [], f"the job ended {job['status']} and the lab's home holds the file outside the folder in {kept}"
    assert job["status"] == "failed", (job["status"], world.log(job["name"]))


@pytest.mark.recorder
@pytest.mark.wire
def test_a_pin_is_not_made_from_a_job_whose_finding_leads_out_of_the_folder(world: Any, tmp_path: Path) -> None:
    """A finished job whose plan names a finding that now leads outside the system's folder: no
    pin is made from it, so no pin holds a file from outside the folder."""
    world.on_wire()
    finding = docs.lay_hunt(world.folder / "break-runs")
    plan, job = world.recorded({"finding": str(finding)})
    assert job["status"] == "done", world.log(job["name"])
    moved = tmp_path / "moved-runs"
    os.rename(world.folder / "break-runs", moved)
    (world.folder / "break-runs").symlink_to(moved, target_is_directory=True)
    reply = world.make(job["name"])
    assert reply.status == 409 and world.pins() == [], (reply.status, reply.json)
