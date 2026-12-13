"""The line with Poisson Cloud (TC.39, TC.42, TC.44).

Through the gate, every answer about the cloud is the one F0 gives a laptop, byte for byte: the
same F0 answering the same call with its token, straight on its loopback.
"""

from __future__ import annotations

import json
from typing import Any

import f14_support as s
import pytest


def names(team: s.Team) -> dict[str, str]:
    comparisons = team.lab.api.items(f"/systems/{s.SYSTEM}/comparisons")
    runs = team.lab.api.items(f"/systems/{s.SYSTEM}/runs")
    return {"system": s.SYSTEM, "comparison": comparisons[0]["name"], "run": runs[0]["name"], "pr": "17", "node": "orders-api",
            "row": "row_00000000000000000000000000", "project": s.SYSTEM}


def through_gate(c: s.Client, call: Any, path: str) -> s.Answer:
    body = {} if call.method in ("POST", "PUT") else None
    return c.request(call.method, "/api/v1" + path, json_body=body)


def straight(team: s.Team, call: Any, path: str) -> Any:
    return team.lab.api.with_(client="cli").call(call.method, path, json_body={} if call.method in ("POST", "PUT") else None)


def test_tc39_each_live_cloud_call_answers_402_byte_for_byte_as_f0_on_a_laptop(teams: Any) -> None:
    from poisson_contract_tests import calls
    team = teams()
    c = team.signed_in()
    filled = names(team)
    assert {x.id for x in calls.LIVE} == {"C7", "C11", "C13", "C14", "C15", "C16", "C18"}
    for call in calls.LIVE:
        path = call.fill(filled)
        mine, laptop = through_gate(c, call, path), straight(team, call, path)
        assert laptop.status == 402, f"{call.id} {path}: the laptop's F0 says {laptop.status}"
        assert mine.status == 402 and mine.body == laptop.raw, f"{call.id} {call.method} {path}: {mine!r}"


def test_tc39_each_reserved_cloud_call_answers_not_in_this_version_as_f0_does(teams: Any) -> None:
    from poisson_contract_tests import calls
    team = teams()
    c = team.signed_in()
    filled = names(team)
    for call in calls.RESERVED:
        path = call.fill(filled)
        mine, laptop = through_gate(c, call, path), straight(team, call, path)
        assert laptop.status == 404 and json.loads(laptop.raw)["error"] == "not_in_this_version", f"{call.id}: {laptop.status}"
        assert mine.status == 404 and mine.body == laptop.raw, f"{call.id} {call.method} {path}: {mine!r}"


def test_tc39_hosted_compute_answers_402_as_on_a_laptop(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    body = {"kind": "smoke", "cap_usd": "1.00", "where": "hosted"}
    mine = c.post(f"/api/v1/systems/{s.SYSTEM}/plans", json_body=body)
    laptop = team.lab.api.post(f"/systems/{s.SYSTEM}/plans", body)
    assert laptop.status == 402 and mine.status == 402 and mine.body == laptop.raw


def test_tc42_at_most_the_10_newest_comparisons_are_listed_with_more_on_cloud_as_on_a_laptop(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    for query in ("", "?limit=50", "?limit=200", "?limit=20"):
        mine = c.get(f"/api/v1/systems/{s.SYSTEM}/comparisons{query}")
        laptop = team.lab.api.get(f"/systems/{s.SYSTEM}/comparisons{query}")
        assert mine.status == laptop.status == 200
        assert mine.json == laptop.json, f"O32{query} differs from the laptop's (planted mistake 19)"
        assert len(mine.json["items"]) <= 10 and mine.json["more_on_cloud"] is not None
    listed = {x["name"] for x in c.get(f"/api/v1/systems/{s.SYSTEM}/comparisons").json["items"]}
    every = json.loads((team.lab.backend.root / "fixture.json").read_text())["prove"]["comparisons"]
    older = [x["name"] for x in every if x["name"] not in listed]
    assert older, "the fixture holds more than 10 comparisons"
    for name in older:
        mine, laptop = c.get(f"/api/v1/comparisons/{name}"), team.lab.api.get(f"/comparisons/{name}")
        assert mine.status == laptop.status and mine.body == laptop.raw, f"{name}: the 11th is fetchable only as on a laptop"


def test_tc42_a_parts_changes_and_commits_come_from_the_containers_own_comparisons_and_git_log(teams: Any) -> None:
    team = teams()
    c = team.signed_in()
    mine = c.get(f"/api/v1/systems/{s.SYSTEM}/map")
    laptop = team.lab.api.get(f"/systems/{s.SYSTEM}/map")
    assert mine.status == laptop.status == 200
    assert mine.body == laptop.raw, "O18 through the gate is F0's, unchanged"


def test_tc44_a_comparison_made_on_another_machines_own_lab_is_on_no_page_or_list(teams: Any, labs: Any) -> None:
    team = teams()
    laptop = labs()
    plan = laptop.plan(kind="smoke")
    job = laptop.api.post(f"/plans/{plan['name']}/start", {}).must_be(202).json
    assert s.poll(lambda: laptop.api.get(f"/jobs/{job['name']}").json["status"] in ("done", "failed", "stopped"), 60), "waited, and it did not come"
    made = laptop.api.get(f"/jobs/{job['name']}").json
    c = team.signed_in()
    blob = b"".join(c.get(p).body for p in ("/api/v1/jobs", f"/api/v1/systems/{s.SYSTEM}/runs",
                                            f"/api/v1/systems/{s.SYSTEM}/comparisons", f"/api/v1/systems/{s.SYSTEM}/plans",
                                            "/api/v1/systems"))
    for held in (made["id"], plan["id"]):
        assert held.encode() not in blob, f"the other machine's {held} is on the team container"
    assert c.get(f"/api/v1/jobs/{made['id']}").status == 404
