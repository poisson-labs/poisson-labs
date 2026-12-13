"""A pin on the demo. Lane S, with Prove as installed.

A pin job on the demo calls no model: it runs on the demo's recorded replies and writes no tape
of its own. The pin made from it holds its own copy, byte for byte, of the tape the installed
demo holds for that conversation, with the digest the demo's manifest lists for it, and names
the demo and its version as what recorded it. On a tree the tapes were not made for, the plan is
not ready.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import conftest
import kd_support as s
from f0_support import q

PROVE = "Prove with its one-conversation call, installed"
pytestmark = pytest.mark.server


@pytest.fixture
def prove_worlds(tmp_path: Path, gated_demo: Any) -> Iterator[Any]:
    """Worlds on the fixture demo that run the installed Prove, which has the one-conversation call."""
    made: list[Any] = []

    def make(**options: Any) -> Any:
        if not conftest.built():
            return None
        import kd_world

        assert shutil.which("poisson-prove"), "Prove is not installed: this test needs " + PROVE
        world = kd_world.World(tmp_path / f"pin{len(made)}", demo=gated_demo, real_prove=True, **options)
        made.append(world)
        return world

    yield make
    for world in reversed(made):
        world.close()


def a_conversation(world: Any) -> dict:
    """The demo's one conversation at setup run to its end: a conversation that resolved."""
    _, job = world.done("smoke")
    run = world.job_file(job["name"])["runs"][0]["name"]
    row = next(r for r in world.rows(job["name"]) if r["outcome"] == "resolved")
    return {"run": run, "scenario": row["config"]["scenario"], "seed": int(row["seed"]), "config_hash": row["config_hash"]}


def files_under(folder: Path) -> list[str]:
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()) if folder.is_dir() else []


def test_a_pin_on_the_demo_keeps_the_demos_own_tape_and_its_job_writes_none(prove_worlds: Any, gated_demo: Any) -> None:
    world = prove_worlds()
    world.lay()
    of = a_conversation(world)
    plan = world.planned("pin", pin_of={"run": of["run"], "scenario": of["scenario"], "seed": of["seed"]})
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["estimate_usd"] == "0" and not plan["keys"], (plan["estimate_usd"], plan["keys"])
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "done", world.log(job["name"])
    folder = world.job_folder(job["name"])
    assert files_under(folder / "tapes") == [], "the pin job wrote a tape"
    report = world.replay(job["name"])
    assert not report.get("misses") and not report.get("unconsumed"), report

    record = world.api.post(f"/systems/{world.sys}/pins", {"from": job["name"]}).must_be(201).json
    pin = record["pin"]
    name = f"{of['config_hash']}-{of['seed']}.jsonl.gz"
    side = gated_demo.root / "tapes" / "base"
    listed = {entry["file"]: entry for entry in s.read_json(side / "manifest.json")["tapes"]}
    kept = Path(record["folder"]) / record["to"] / "pinned" / pin["name"] / pin["tape"]["file"]
    assert kept.read_bytes() == (side / name).read_bytes(), "the pin's tape is not the demo's, byte for byte"
    assert pin["tape"]["sha256"] == listed[name]["sha256"] == hashlib.sha256(kept.read_bytes()).hexdigest()
    assert pin["scenario"] == of["scenario"] and pin["seed"] == of["seed"]
    assert pin["recorder"] == {"name": "poisson-labs-demo", "version": gated_demo.version}, pin["recorder"]
    assert files_under(folder / "tapes") == [], "making the pin put a tape in the job's folder"


def test_a_pin_on_the_demo_whose_replay_left_the_recording_is_not_made(prove_worlds: Any) -> None:
    world = prove_worlds()
    world.lay()
    of = a_conversation(world)
    plan, job = world.done("pin", pin_of={"run": of["run"], "scenario": of["scenario"], "seed": of["seed"]})
    report = world.job_folder(job["name"]) / "replay.json"
    held = json.loads(report.read_text(encoding="utf-8"))
    held["misses"] = [{"side": "new", "namespace": "agent", "key": "0" * 64, "occurrence": 0}]
    report.write_text(json.dumps(held), encoding="utf-8")
    world.api.post(f"/systems/{world.sys}/pins", {"from": job["name"]}).must_be_error(409, "refused", "no_recording")


def test_a_pin_plan_on_a_demo_tree_the_tapes_were_not_made_for_is_not_ready(prove_worlds: Any) -> None:
    world = prove_worlds()
    world.lay()
    of = a_conversation(world)
    path = world.folder / "airline" / "agent.py"
    path.write_text(path.read_text(encoding="utf-8") + "\n# a change of the person's own\n", encoding="utf-8")
    jobs = len(world.jobs())
    plan = world.planned("pin", pin_of={"run": of["run"], "scenario": of["scenario"], "seed": of["seed"]})
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_recording", plan["not_ready"]
    assert plan["not_ready"]["sentence"] == s.EDITED, plan["not_ready"]["sentence"]
    refused = world.start(plan["name"])
    assert 400 <= refused.status < 500 and refused.json["reason"] == "not_ready", (refused.status, refused.json)
    assert len(world.jobs()) == jobs
    assert q(world.sys)
