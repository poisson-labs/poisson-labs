"""The result record of a pull request's check names the pull request.

The check tells the job it starts its number, its two branches, its two commits and its address, and
the server keeps those six and refuses anything else. A baseline's job is told of none.
"""

from __future__ import annotations

from typing import Any

import pytest

import f10_support as s
from f0_support import q

KEYS = ("number", "branch", "commit", "base_branch", "base_commit", "url")


@pytest.mark.run
def test_a_check_tells_its_job_the_six_keys(scene: s.Scene) -> None:
    done = scene.run()
    assert done.code == 0
    [start] = scene.backend.bodies("O24")
    assert set(start) == {"month_cap_usd", "pr"}
    pull = start["pr"]
    assert tuple(pull) == KEYS
    assert pull["branch"] == s.BRANCH and pull["commit"] == scene.head
    assert pull["base_branch"] == "main" and pull["base_commit"] == scene.runner.main
    env = scene.runner.environ()
    assert pull["url"] == f"{env['GITHUB_SERVER_URL']}/{env['GITHUB_REPOSITORY']}/pull/{pull['number']}"


@pytest.mark.run
def test_a_check_started_by_hand_names_the_same_pull_request(scene: s.Scene) -> None:
    scene.runner.dispatch("check", pr=7)
    assert scene.run().code == 0
    [start] = scene.backend.bodies("O24")
    assert (start["pr"]["number"], start["pr"]["commit"]) in ((7, scene.head), ("7", scene.head)) and isinstance(start["pr"]["number"], int)


@pytest.mark.server
def test_the_record_of_a_check_names_its_pull_request_and_a_baselines_names_none(worlds: Any) -> None:
    world = worlds()
    world.baseline()
    world.branch()
    done = world.check()
    assert done.last(s.CONTEXT)["description"].startswith("worse: "), done.out[-1500:]
    [compare], [baseline] = world.made("compare"), world.made("baseline")
    record = world.api.get(f"/results/{q(compare['name'])}/preview").must_be(200).json
    assert tuple(record["pr"]) == KEYS
    env = world.runner.environ()
    assert record["pr"]["url"] == f"{env['GITHUB_SERVER_URL']}/{env['GITHUB_REPOSITORY']}/pull/{record['pr']['number']}"
    assert record["pr"]["branch"] == s.BRANCH and record["pr"]["base_branch"] == "main"
    assert compare["started"]["pr"] == record["pr"] and "pr" not in baseline["started"]
    run = world.api.get(f"/systems/{q(world.system)}/baseline").must_be(200).json["run"]["name"]
    assert world.api.get(f"/results/{q(run)}/preview").must_be(200).json["pr"] is None


GOOD = {"number": 7, "branch": "offer-compensation", "commit": "a" * 40, "base_branch": "main", "base_commit": "b" * 40,
        "url": "https://github.example/desk/agent/pull/7"}


@pytest.mark.unit
@pytest.mark.parametrize("change", [
    {"title": "a title"}, {"number": 0}, {"number": -7}, {"number": "7"}, {"number": None}, {"number": 7.5}, {"number": True},
    {"branch": 7}, {"branch": ""}, {"url": ["x"]}, {"commit": {"sha": "a"}}, {"merge_base": "c" * 40},
], ids=lambda change: "-".join(f"{k}={v}" for k, v in change.items())[:40])
def test_the_server_keeps_the_six_keys_and_nothing_else(change: dict[str, Any]) -> None:
    import json

    from poisson_labs.server import _result, _wire

    def told(value: Any) -> Any:
        return _result.pull_request(_wire.plain(_wire.loads_exact(json.dumps(value))))   # as a call's body is read

    kept = told(GOOD)
    assert tuple(kept) == KEYS and json.loads(_wire.dumps(kept)) == GOOD
    assert told({**GOOD, "branch": None, "url": None})["branch"] is None
    with pytest.raises(_wire.Refuse):
        told({**GOOD, **change})
    with pytest.raises(_wire.Refuse):
        told({key: held for key, held in GOOD.items() if key != "url"})


@pytest.mark.server
def test_only_the_workflows_client_may_name_one(world: Any) -> None:
    """A person's own start that names a pull request is refused, and the plan is still to start."""
    made = world.api.post(f"/systems/{q(world.system)}/plans", {"kind": "smoke"}).must_be(201).json
    refused = world.api.post(f"/plans/{q(made['name'])}/start", {"pr": GOOD})
    assert refused.status == 400 and refused.json["error"] == "unknown_field"
    assert world.api.get(f"/jobs/{q(made['name'])}").status == 404
