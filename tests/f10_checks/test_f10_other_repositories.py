"""A check's result file says nothing of where a system's other repositories stand.

A run's record names, under `repos`, the branch, the commit and a digest of each other repository
the setup declares. Anyone signed in to GitHub can download a public repository's artifacts, and
one of those repositories may be private. So no run's record in the result file holds the key:
neither `runs/before.json` and `runs/after.json`, nor the two records `comparison.json` carries.
The rest of each document is as the server writes it, and the server's own answers keep the key.

A file opened with `poisson open` lacks the key, and one written by an earlier version lacks
every key that says what a run measured. A key that is missing is served as `null`, not known.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f10_backend as b
import f10_support as s
from f0_support import q
from f10_world import zipped
from test_f10_file import key_of, opened, plain

#: What a run's record says of what it measured. `repos` is the one a result file leaves out.
MEASURED = ("tree", "setup_sha256", "pinned_date", "repos", "repeats")
BRANCH, SHA, TREE = "planted-private-branch", "5ec2e7" * 6 + "abcd", "71ee" * 16
SAID = {"tree": "0a" * 32, "setup_sha256": "0b" * 32, "pinned_date": "2026-11-21",
        "repos": {"cs-policies": {"commit": {"sha": SHA, "branch": BRANCH, "dirty": True}, "tree": TREE}},
        "repeats": {"refund": 3}}


def measured(scene: s.Scene, **said: Any) -> None:
    """The stand-in server's runs say what they measured, as the lab's own server's do."""
    made = scene.backend._runs
    says = {**SAID, **said}
    scene.backend._runs = lambda comparison: {name: {**run, **says} for name, run in made(comparison).items()}  # type: ignore[method-assign]


def without(run: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in run.items() if key != "repos"}


def written(document: dict[str, Any]) -> bytes:
    """A document as the lab's server writes one: its spacing, and a number in the characters it came
    in. (The stand-in server spaces its answers its own way.)"""
    from poisson_labs.server import _wire as wire

    return wire.dumps(wire.loads_exact(b.dumps(document))).encode("utf-8")


def bytes_without(raw: bytes, times: int) -> bytes:
    """The lab's server's own bytes with the key cut out of them, found `times` times."""
    from poisson_labs.server import _wire as wire

    key = b', "repos": ' + wire.dumps(SAID["repos"]).encode("utf-8")
    raw = raw if isinstance(raw, bytes) else raw.encode("utf-8")
    assert raw.count(key) == times, f"the key is in the server's answer {raw.count(key)} times"
    return raw.replace(key, b"")


# ---------------------------------------------------------------- the file

@pytest.mark.run
def test_no_file_of_the_result_says_where_another_repository_stands(scene: s.Scene) -> None:
    measured(scene)
    done = scene.run()
    assert done.last(s.CONTEXT)["description"].startswith("worse: "), done.out[-1500:]
    files = done.files()
    assert {"runs/before.json", "runs/after.json", "comparison.json"} <= set(files)
    for planted in (BRANCH, SHA, TREE):
        held = sorted(name for name, data in files.items() if planted.encode() in data)
        assert held == [], f"{planted} is in {held}"
        assert planted not in done.summary and planted not in done.out


@pytest.mark.run
def test_the_rest_of_each_record_is_what_the_server_said(scene: s.Scene) -> None:
    """Only the key is taken out: every other key is there, in its place, with its own value."""
    measured(scene)
    files = scene.run().files()
    name = list(scene.backend.jobs)[0]
    before, after = scene.backend._names(name)
    runs = scene.backend._runs(name)
    assert runs[before]["repos"] == SAID["repos"], "the server's own record no longer names them"
    assert files["runs/before.json"] == written(without(runs[before]))
    assert files["runs/after.json"] == written(without(runs[after]))
    served = scene.backend.comparison(name)
    served["runs"] = {side: without(run) for side, run in served["runs"].items()}
    assert files["comparison.json"] == written(served)
    assert b"0.1684" in files["comparison.json"] and b'"0.1684"' not in files["comparison.json"]


@pytest.mark.run
def test_the_key_is_left_out_where_there_is_nothing_to_name(scene: s.Scene) -> None:
    """A file with `null` would say that the setup's other repositories were not on the runner."""
    measured(scene, repos=None)
    files = scene.run().files()
    records = [json.loads(files[f"runs/{side}.json"]) for side in ("before", "after")]
    records += list(json.loads(files["comparison.json"])["runs"].values())
    assert len(records) == 4
    for record in records:
        assert "repos" not in record and record["tree"] == SAID["tree"] and record["repeats"] == SAID["repeats"]


@pytest.mark.server
def test_a_check_on_the_labs_own_server_leaves_them_out_too(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The lab's own server on a runner that keeps its workspace between runs, so the checkout's
    registration still names another repository: the server's answers say where it stood, and no
    file of the check's result does. (`actions/checkout` cleans the workspace unless told not to,
    and a cleaned one names none.)"""
    from poisson_labs.server import _measured

    monkeypatch.setattr(_measured, "other_repos", lambda folder: json.loads(json.dumps(SAID["repos"])))
    world = worlds()
    assert world.baseline().last(s.BASELINE_CONTEXT)["state"] == "success"
    world.branch()
    done = world.check()
    assert done.last(s.CONTEXT)["description"].startswith("worse: "), done.out[-1500:]
    files = done.files()
    compared = world.api.get(f"/comparisons/{q(world.made('compare')[-1]['name'])}").must_be(200)
    served = plain(compared)
    for side in ("before", "after"):
        assert served["runs"][side]["repos"] == SAID["repos"], "the server's own answer no longer says it"
        run = world.api.get(f"/runs/{q(served['runs'][side]['name'])}").must_be(200)
        assert files[f"runs/{side}.json"] == bytes_without(run.raw, 1), f"more than the key left the {side} run"
    assert files["comparison.json"] == bytes_without(compared.raw, 2), "more than the key left the comparison"
    for planted in (BRANCH, SHA, TREE):
        held = sorted(name for name, data in files.items() if planted.encode() in data)
        assert held == [], f"{planted} is in {held}"


# ---------------------------------------------------------------- opened on another machine

@pytest.mark.server
@pytest.mark.parametrize("version", ["this", "earlier"])
def test_poisson_open_reads_a_missing_key_as_not_known(scene: s.Scene, worlds: Any, tmp_path: Path, version: str) -> None:
    """`earlier` is a file written before a run's record said what it measured: every one of the
    keys is missing, and every one is `null`. Nothing is read off the machine that opens it."""
    if version == "this":
        measured(scene)
    done = scene.run()
    assert done.last(s.CONTEXT)["description"].startswith("worse: "), done.out[-1500:]
    world = worlds(runner=False)
    job, line = opened(world, zipped(done.result, tmp_path / "poisson-result.zip"))
    assert job["status"] == "done", line
    known = {**SAID, "repos": None} if version == "this" else dict.fromkeys(MEASURED)
    served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    for side in ("before", "after"):
        run = plain(world.api.get(f"/runs/{q(served['runs'][side]['id'])}").must_be(200))
        for record in (served["runs"][side], run):
            assert {key: record.get(key, "missing") for key in MEASURED} == known, side
