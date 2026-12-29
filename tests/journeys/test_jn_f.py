"""Journey F, plan, approve and watch: JN.50 to JN.55 (F.1 to F.6) and JN.57 (F.8). JN.56 was F.7,
struck: the over-cap plan is held by the plan's own module tests, not by a journey.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

import pytest

import jn_checks as c

pytestmark = pytest.mark.journey_f


@pytest.fixture(scope="module")
def f(journeys):
    return journeys.f()


def words(run) -> list[str]:
    found = run.final.get("verdict_words") or []
    assert found, "the journey's machine gave no verdict words"
    return found


# --- F.1 ---------------------------------------------------------------------------------------------------


def test_jn_50_f1_plan_compare_shows_the_plan_and_asks_with_no_job_and_no_spend(f):
    seen = f.at("F.1")
    plan, screen = seen["plan"], seen["screen"]
    assert plan and plan["kind"] == "compare", plan
    assert f"{plan['episodes']} conversations" in screen and f"${plan['estimate_usd']}" in screen and f"${plan['cap_usd']}" in screen
    assert "ran " in screen and "poisson-prove" in screen, "the command behind it is not shown"
    assert screen.rstrip().endswith("Run it? [y/N]"), screen[-300:]
    assert seen["jobs_after"] == seen["jobs_before"] and seen["spent"] == [], "a job or a spend"


def test_jn_50_f1_the_plan_block_has_per_side_compares_calls_can_see_and_where(f):
    """What the plan could catch is the row every plan names `can see`."""
    screen = f.at("F.1")["screen"]
    for row in ("per side", "compares", "calls", "can see", "where"):
        assert re.search(rf"(?m)^\s+{row}\s{{2,}}\S", screen), f"no {row} row:\n{screen[-1500:]}"


def test_jn_50_f1_the_plan_covers_every_scenario_and_says_which_were_not_seen_in_how_many_and_when(f):
    seen = f.at("F.1")
    plan = seen["plan"]
    assert plan["leaves_out"] == [] and set(plan["not_seen"]["scenarios"]) < set(plan["covers"]), (plan["covers"], plan["not_seen"])
    said = " ".join(seen["screen"].split())
    assert said.count(c.not_seen_line(plan) + " /plan compare --reached") == 1, seen["screen"][-2500:]


# --- F.2 ---------------------------------------------------------------------------------------------------


def test_jn_51_f2_enter_n_esc_and_the_same_line_piped_start_nothing(f):
    seen = f.at("F.2")
    start = f.at("F.1")["jobs_before"]
    for one in seen["answers"]:
        assert one["jobs"] == start, f"{one['key']} at Run it? started a job"


def test_jn_51_f2_plan_compare_again_makes_a_new_plan_with_a_new_name(f):
    first = f.at("F.1")["plan"]
    again = f.at("F.2")["again"]
    assert again and again["name"] != first["name"], (first and first["name"], again and again["name"])


# --- F.3 ---------------------------------------------------------------------------------------------------


def test_jn_52_f3_o_opens_the_plans_page_and_prints_no_code(f):
    seen = f.at("F.3")
    assert len(seen["opened"]) == 1, f"`o` opened {len(seen['opened'])} pages"
    assert "code=" not in seen["chat"], "a one-time code is printed in the chat"


def test_jn_52_f3_the_plans_page_has_start_the_same_numbers_and_what_it_will_touch(f):
    seen = f.at("F.3")
    view, plan = seen["view"], seen["plan"]
    assert view["page"] == "P4" and view["state"] == "planned" and view["primary"] == "Start", (view["page"], view["state"])
    assert f"{plan['episodes']} conversations" in view["facts"].get("conversations", "")
    assert f"${plan['cap_usd']}" in view["facts"].get("estimate", "")
    assert "What it will touch" in view["text"]
    assert "code=" not in seen["chat"]


# --- F.4 ---------------------------------------------------------------------------------------------------


def test_jn_53_f4_start_on_run_all_runs_one_job_with_progress_and_time_left(f):
    seen = f.at("F.4")
    assert seen["jobs_started"] == 1, f"{seen['jobs_started']} jobs started"
    plan = seen["all_plan"]
    assert plan and not plan["leaves_out"], "the plan started is not the run of all"
    running = [v for v in seen["views"] if v.get("state") == "running"] + [seen["running"]]
    progress = [p for v in running for p in (v.get("pieces") or {}).get("progress") or []]
    assert any(re.search(r"\d+ of \d+ conversations", p) for p in progress), progress[:2]
    assert any("left" in v.get("facts", {}) for v in running), "no time left while it runs"
    row = next((r for r in seen["runs"]["rows"] if r["row"] == seen["job"]["name"]), None)
    assert row and "Start" in row["text"], "Runs does not list the run with who started it"


def test_jn_53_f4_the_run_is_at_the_top_of_runs(f):
    seen = f.at("F.4")
    rows = seen["runs"]["rows"]
    assert rows and rows[0]["row"] == seen["job"]["name"], f"the top of Runs is {rows[0]['row'] if rows else None}, not {seen['job']['name']}"


def test_jn_53_f4_the_chat_shows_the_same_count_on_its_running_line(f):
    seen = f.at("F.4")
    rows = [row for window in seen["samples"] for row in window if row.lstrip().startswith("running")]
    assert rows, "the chat shows no running line for the run started on the dashboard"


# --- F.5 ---------------------------------------------------------------------------------------------------


def test_jn_54_f5_closing_the_chat_does_not_stop_the_job(f):
    seen = f.at("F.5")
    assert seen["closed"]["status"] in ("running", "queued", "done"), seen["closed"]["status"]
    assert seen["closed"]["status"] != "stopped" and seen["reopened"]["status"] not in ("stopped", "failed")


def test_jn_54_f5_the_chat_opened_again_shows_the_running_line(f):
    seen = f.at("F.5")
    assert seen["closed"]["status"] == "running", "the run was not running when the chat closed: the step must be run again"
    rows = [row for window in seen["samples"] for row in window if row.lstrip().startswith("running")]
    assert rows, "the chat opened again shows no running line"


# --- F.6 ---------------------------------------------------------------------------------------------------


def test_jn_55_f6_the_chat_prints_the_verdict_with_its_limit_and_ran(f):
    seen = f.at("F.6")
    diff = seen["diff"]
    chat = seen["chat"]
    assert re.search(rf"(?m)^\s*{re.escape(diff['verdict'])}\s", chat), chat[-2000:]
    assert diff["verdict"] in c.MOVED and c.WHERE_ITS_LIMIT_IS.search(chat), "the chat does not say where the limit is"
    limit = c.LIMIT.search(seen["stats"].replace("\n           ", " "))
    assert limit and limit.group(1) == c.limit_of(diff)
    assert re.search(r"(?m)^\s+ran\s+\S", chat)


def test_jn_55_f6_the_plans_address_shows_the_change_with_a_one_line_receipt(f):
    seen = f.at("F.6")
    view = seen["view"]
    assert view["page"] == "P2", view["page"]
    assert view["path"].split("?")[0] == urlsplit(seen["address"]).path, (view["path"], seen["address"])
    assert len((view.get("pieces") or {}).get("receipt") or []) == 1, "no one-line receipt"
    assert seen["diff"]["sentence"] in view["text"]


# --- F.8 ---------------------------------------------------------------------------------------------------


def test_jn_57_f8_stop_asks_once_and_the_job_ends_stopped_by_a_person(f):
    seen = f.at("F.8")
    assert len(seen["asked"]) == 1 and seen["dialogs_after"] == 0, seen["asked"]
    job = seen["job"]
    assert job["status"] == "stopped" and job["stop_reason"] == "person", (job["status"], job["stop_reason"])
    assert seen["view"]["state"] == "stopped" and "stopped" in seen["view"]["text"]


def test_jn_57_f8_run_all_instead_on_the_smaller_comparisons_page_plans_every_scenario(f):
    plan = f.at("F.8")["all_plan"]
    assert plan and plan["leaves_out"] == [] and sorted(plan["covers"]) == sorted(f.at("F.1")["plan"]["covers"]), plan


def test_jn_57_f8_what_finished_is_kept_and_no_verdict_or_comparison_is_made_from_it(f):
    seen = f.at("F.8")
    assert seen["rows"] is None or isinstance(seen["rows"], list)
    assert seen["sweep"] is not None or seen["rows"], "what finished is not readable"
    assert seen["diff"] is None, "a comparison was made from the part that finished"
    view = seen["view"]
    badges = (view.get("pieces") or {}).get("badge") or []
    assert not [b for b in badges if b in words(f)], f"the stopped run shows a verdict word: {badges}"
    names = {x["name"] for x in seen["comparisons"]}
    assert seen["job"]["name"] not in names and not (seen["job"].get("result") or {}).get("name") in names
