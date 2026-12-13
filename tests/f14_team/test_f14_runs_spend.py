"""Everyone's runs, and spend (TC.45's calls, TC.47, TC.48, TC.49).

The month's figures are worked here from F0's own job records (O25), by this rule: an ended
job started this calendar month (UTC) counts at its `progress.spent_usd`, or at its `cap_usd`
when that is `null`; a queued or running job counts at its `cap_usd`; a job started in another
month counts nothing. *Left* is the month's cap less both, never below zero.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import f14_support as s
import pytest

SLOW = {"default": {"outcome": "resolved", "cost_usd": "0.04", "delay_ms": 2500, "failure": None}}
ENDED = ("done", "stopped", "failed")


def started_at(job: dict[str, Any]) -> datetime | None:
    at = (job.get("started") or {}).get("at")
    return datetime.strptime(at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC) if at else None


def figures(lab: s.Lab, now: datetime) -> tuple[Decimal, Decimal]:
    spent, held = Decimal(0), Decimal(0)
    for job in every_job(lab):
        progress = job.get("progress") or {}
        cap = Decimal(progress["cap_usd"]) if progress.get("cap_usd") is not None else Decimal(0)
        if job["status"] in ("queued", "running"):
            held += cap
            continue
        at = started_at(job)
        if at is None or (at.year, at.month) != (now.year, now.month):
            continue
        spent += Decimal(progress["spent_usd"]) if progress.get("spent_usd") is not None else cap
    return spent, held


def every_job(lab: s.Lab) -> list[dict[str, Any]]:
    return list(lab.api.items("/jobs"))


def left_of(cap: Decimal, lab: s.Lab, now: datetime) -> Decimal:
    spent, held = figures(lab, now)
    return max(Decimal(0), cap - spent - held)


def through_the_gateway(lab: s.Lab) -> None:
    """Send every conversation of the setup's scenarios through the job's gateway: the stand-in
    Prove's call goes on to the loader's stand-in provider, which answers at the script's
    `cost_usd`, so what a job spent is the gateway's tally, never a figure Prove printed."""
    data = lab.backend.tools.data
    script = json.loads((data / "script.json").read_text(encoding="utf-8"))
    for one in json.loads((data / "scenarios.json").read_text(encoding="utf-8")):
        script.setdefault("scenarios", {}).setdefault(one, {})["through_gateway"] = True
    (data / "script.json").write_text(json.dumps(script), encoding="utf-8")
    assert lab.backend.provider is not None, "the loader put no stand-in provider behind the gateway"
    lab.backend.provider.script = script


def run_jobs(lab: s.Lab, n: int, cap: str = "2.00") -> list[str]:
    """Start `n` smoke plans on F0 itself (the `cli` client, as a terminal in the container would)
    and wait for each to end, each conversation priced by the job's gateway. The fixture's own
    jobs were filed with `started: null`, so they are no job the lab started and count nothing."""
    through_the_gateway(lab)
    names = []
    for _ in range(n):
        plan = lab.plan(kind="smoke", cap=cap)
        names.append(lab.api.post(f"/plans/{plan['name']}/start", {}).must_be(202).json["name"])
        assert s.poll(lambda: lab.api.get(f"/jobs/{names[-1]}").json["status"] in ENDED, 60), "waited, and it did not come"
    return names


def null_one_spend(lab: s.Lab) -> str:
    """Make one ended job of this month's record its spend as `null`, as a job that ended before
    Prove reported a cost does, and serve again (F0 reads its job files at start)."""
    run_jobs(lab, 2)
    now = lab.clock()
    for folder in sorted((lab.home / "jobs").iterdir()):
        file = folder / "job.json"
        held = json.loads(file.read_text())
        job = held["job"]
        at = started_at(job)
        if job["status"] in ENDED and at and (at.year, at.month) == (now.year, now.month) and job["progress"].get("cap_usd"):
            job["progress"]["spent_usd"] = None
            file.write_text(json.dumps(held))
            lab.backend.restart()
            return job["name"]
    raise AssertionError("the fixture holds no ended job of this month with a cap")


def plan_with_cap(c: s.Client, cap: Decimal) -> dict[str, Any]:
    answer = c.post(f"/api/v1/systems/{s.SYSTEM}/plans", json_body={"kind": "smoke", "cap_usd": f"{cap:.2f}"})
    assert answer.status == 201, answer
    return answer.json


def test_tc48_a_plan_whose_cap_is_above_what_is_left_is_409_over_month_cap_and_no_job_exists(labs: Any, teams: Any) -> None:
    lab = labs()
    run_jobs(lab, 2)
    spent, held = figures(lab, lab.clock())
    assert spent > 0, "the jobs the lab started this month spent"
    cap = spent + held + Decimal("5.00")
    team = teams(lab=lab, month_cap=f"{cap:.2f}")
    c = team.signed_in()
    assert left_of(cap, lab, lab.clock()) == Decimal("5.00")
    over = plan_with_cap(c, Decimal("5.01"))
    jobs_before = [j["name"] for j in every_job(lab)]
    answer = c.post(f"/api/v1/plans/{over['name']}/start", json_body={})
    assert answer.status == 409, answer
    assert answer.json["error"] == "refused" and answer.json["reason"] == "over_month_cap"
    assert answer.json["sentence"] == s.month_sentence(f"{cap:.2f}")
    assert [j["name"] for j in every_job(lab)] == jobs_before, "no job exists"
    assert lab.api.get(f"/plans/{over['name']}").json["job"] is None
    exact = plan_with_cap(c, Decimal("5.00"))
    started = c.post(f"/api/v1/plans/{exact['name']}/start", json_body={})
    assert started.status == 202, f"a plan whose cap equals what is left starts: {started!r}"


def test_tc48_the_check_is_on_the_plans_cap_not_its_estimate(labs: Any, teams: Any) -> None:
    """Planted mistake 17: a run may spend up to its cap, so the cap is what must fit."""
    lab = labs()
    spent, held = figures(lab, lab.clock())
    cap = spent + held + Decimal("2.00")
    team = teams(lab=lab, month_cap=f"{cap:.2f}")
    c = team.signed_in()
    plan = plan_with_cap(c, Decimal("3.00"))
    assert plan.get("estimate_usd") is None or Decimal(plan["estimate_usd"]) <= Decimal("2.00"), \
        "the fixture's smoke estimate fits what is left, so only its cap is over"
    answer = c.post(f"/api/v1/plans/{plan['name']}/start", json_body={})
    assert answer.status == 409 and answer.json["reason"] == "over_month_cap", answer


def test_tc49_a_null_spend_counts_at_its_cap(labs: Any, teams: Any) -> None:
    lab = labs()
    name = null_one_spend(lab)
    job = lab.api.get(f"/jobs/{name}").json
    assert job["progress"]["spent_usd"] is None
    spent, held = figures(lab, lab.clock())
    cap = spent + held + Decimal("1.00")
    team = teams(lab=lab, month_cap=f"{cap:.2f}")
    c = team.signed_in()
    over = plan_with_cap(c, Decimal("1.01"))
    assert c.post(f"/api/v1/plans/{over['name']}/start", json_body={}).status == 409, "planted mistake 16: a null spend skipped"
    fits = plan_with_cap(c, Decimal("1.00"))
    assert c.post(f"/api/v1/plans/{fits['name']}/start", json_body={}).status == 202


def test_tc49_held_counts_every_queued_or_running_jobs_cap(labs: Any, teams: Any) -> None:
    lab = labs(script=SLOW)
    spent, _ = figures(lab, lab.clock())
    cap = spent + Decimal("10.00")
    team = teams(lab=lab, month_cap=f"{cap:.2f}")
    c = team.signed_in()
    first = plan_with_cap(c, Decimal("6.00"))
    assert c.post(f"/api/v1/plans/{first['name']}/start", json_body={}).status == 202
    job = s.poll(lambda: next((j for j in every_job(lab) if j["name"] == first["name"] and j["status"] in ("queued", "running")), None), 10)
    assert job, "the first job is still running"
    over = plan_with_cap(c, Decimal("4.01"))
    assert c.post(f"/api/v1/plans/{over['name']}/start", json_body={}).status == 409, "held counts the running job's cap"
    fits = plan_with_cap(c, Decimal("4.00"))
    assert c.post(f"/api/v1/plans/{fits['name']}/start", json_body={}).status == 202


def test_tc49_a_job_started_last_month_counts_nothing_and_the_figure_survives_a_restart(labs: Any, teams: Any) -> None:
    lab = labs()
    run_jobs(lab, 2)
    now = lab.clock()
    first_of_next = (now.replace(day=1) + timedelta(days=32)).replace(day=1, hour=0, minute=5, second=0, microsecond=0)
    spent_now, held_now = figures(lab, now)
    assert spent_now > 0, "the fixture's jobs spent this month"
    cap = spent_now + held_now + Decimal("3.00")
    team = teams(lab=lab, month_cap=f"{cap:.2f}")
    c = team.signed_in()
    assert c.post(f"/api/v1/plans/{plan_with_cap(c, Decimal('3.01'))['name']}/start", json_body={}).status == 409
    team.restart()
    c = team.signed_in()
    assert c.post(f"/api/v1/plans/{plan_with_cap(c, Decimal('3.01'))['name']}/start", json_body={}).status == 409, \
        "the same figure after a restart: it is read from the job records"
    lab.advance((first_of_next - lab.clock()).total_seconds())
    c = team.signed_in()
    assert figures(lab, lab.clock())[0] == 0
    big = plan_with_cap(c, cap)
    assert c.post(f"/api/v1/plans/{big['name']}/start", json_body={}).status == 202, "last month's jobs count nothing"


def test_tc48_a_cap_above_the_whole_month_is_refused_with_the_sentence_naming_the_month_cap(teams: Any) -> None:
    team = teams(month_cap="0.50")
    c = team.signed_in()
    plan = plan_with_cap(c, Decimal("1.00"))
    answer = c.post(f"/api/v1/plans/{plan['name']}/start", json_body={})
    assert answer.status == 409 and answer.json["sentence"] == s.month_sentence("0.50")


# ---------------------------------------------------------------- TC.45, its calls

def test_tc45_a_plan_made_in_browser_a_and_started_in_browser_b_runs_once_and_both_see_it(teams: Any) -> None:
    team = teams(lab_options={"script": {"default": {"outcome": "resolved", "cost_usd": "0.04", "delay_ms": 400, "failure": None}}})
    a, b = team.signed_in("198.51.100.11"), team.signed_in("198.51.100.12")
    plan = a.post(f"/api/v1/systems/{s.SYSTEM}/plans", json_body={"kind": "smoke", "cap_usd": "5.00"}).json
    seen_by_b = b.get(f"/api/v1/plans/{plan['name']}")
    assert seen_by_b.status == 200 and seen_by_b.json["name"] == plan["name"]
    started = b.post(f"/api/v1/plans/{plan['name']}/start", json_body={})
    assert started.status == 202
    again = a.post(f"/api/v1/plans/{plan['name']}/start", json_body={})
    assert again.status == 409, "it runs once"
    job = started.json["name"]
    progress_a, progress_b = [], []
    for _ in range(60):
        ja, jb = a.get(f"/api/v1/jobs/{job}").json, b.get(f"/api/v1/jobs/{job}").json
        progress_a.append(ja["status"])
        progress_b.append(jb["status"])
        if ja["status"] in ENDED and jb["status"] in ENDED:
            break
        __import__("time").sleep(0.5)
    assert progress_a[-1] == progress_b[-1] == "done"
    ja, jb = a.get(f"/api/v1/jobs/{job}"), b.get(f"/api/v1/jobs/{job}")
    assert ja.body == jb.body, "both see the same job, byte for byte"
    assert ja.json["started"]["client"] == "dashboard" and ja.json["started"]["by"]["name"] is None
    jobs = [j for j in team.lab.api.items("/jobs") if j.get("started") and j["started"].get("plan") == plan["name"]]
    assert len(jobs) == 1


# ---------------------------------------------------------------- TC.47

PUBLIC = "https://lab.example.internal:8443"


def test_tc47_the_links_f0_builds_name_the_public_address_never_localhost(teams: Any) -> None:
    team = teams(environ={"POISSON_LAB_PUBLIC_ADDRESS": PUBLIC})
    c = team.signed_in()
    plan = c.post(f"/api/v1/systems/{s.SYSTEM}/plans", json_body={"kind": "smoke", "cap_usd": "1.00"}).json
    url = plan["approve_with"]["url"]
    assert url.startswith(PUBLIC + "/"), f"approve_with.url: {url} is not under the public address"
    assert url == f"{PUBLIC}/{s.SYSTEM}/runs/{plan['name']}"
    code = team.lab.api.post("/session/code").must_be(201).json
    assert code["url"].startswith(PUBLIC + "/?code="), code["url"]
    for text in (json.dumps(plan), json.dumps(code)):
        assert "localhost" not in text and "127.0.0.1" not in text


def test_tc47_with_no_public_address_f0_is_unchanged(labs: Any) -> None:
    lab = labs()
    plan = lab.plan()
    assert plan["approve_with"]["url"].startswith(f"http://localhost:{lab.port}/")
