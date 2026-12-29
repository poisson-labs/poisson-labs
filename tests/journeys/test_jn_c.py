"""Journey C, did my change make it worse: JN.34 to JN.41 (C.1 to C.8), the checks across C, and
JN.58 for C.4's comparison.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

import pytest

import jn_b
import jn_checks as c

pytestmark = pytest.mark.journey_c


@pytest.fixture(scope="module")
def cj(journeys):
    return journeys.c()


def words(run) -> list[str]:
    found = run.final.get("verdict_words") or []
    assert found, "the journey's machine gave no verdict words"
    return found


# --- C.1 ---------------------------------------------------------------------------------------------------


def test_jn_34_c1_verdict_says_no_comparison_exists_for_this_change_and_gives_no_verdict_word(cj):
    seen = cj.at("C.1")
    doc = seen["result"].get("doc") or {}
    said = list(c.strings_of(doc))
    assert not any(s in words(cj) for s in said), f"verdict gave a verdict word with no comparison: {doc}"
    assert seen["comparisons"] == [], "a comparison existed already: the step reads nothing"
    assert any("no comparison" in s.lower() or "not measured" in s.lower() or "no change" in s.lower() for s in said), doc


def test_jn_34_c1_verdict_names_the_plan_as_its_next(cj):
    doc = cj.at("C.1")["result"].get("doc") or {}
    nexts = [str(v) for v in c.find(doc, "next") if v]
    assert any("plan" in n for n in nexts), f"verdict's next is not a plan: {nexts}"


# --- C.2 ---------------------------------------------------------------------------------------------------


def test_jn_35_c2_plan_compare_is_planned_with_its_sides_estimate_cap_and_the_approve_command(cj):
    seen = cj.at("C.2")
    doc = seen["result"]["doc"]
    plan = seen["plan"]
    assert doc["result"] == "planned" and doc["started"] is False, doc
    assert seen["jobs_after"] == seen["jobs_before"], "planning started a job"
    said = "\n".join(c.strings_of(doc))
    assert "the same scenarios and seeds as the baseline" in said, said[:1500]
    assert str(plan["estimate_usd"]) in said or str(plan["estimate_usd"]) in str(doc.get("cost")), doc.get("cost")
    assert str(plan["cap_usd"]) in str(doc.get("cost")), doc.get("cost")
    assert re.search(r"could catch a change of about [0-9.]+ points", said), "the limit is not given as about N points"
    approve = doc["approve_with"]
    assert approve["command"] == f"poisson approve {plan['name']}" and "code=" not in str(approve), approve
    assert re.search(rf"/runs/{re.escape(plan['name'])}$", str(approve.get("page") or approve.get("url") or "")), approve


def test_jn_35_c2_the_size_gives_its_two_sides(cj):
    """The size is given as data: one entry for each side, the baseline's and the change's, each
    with its scenarios and its conversations, the same count on both."""
    seen = cj.at("C.2")
    held = seen["result"]["doc"].get("conversations") or {}
    sides = {one.get("side"): one for one in held.get("sides") or [] if isinstance(one, dict)}
    assert set(sides) == {"baseline", "change"}, f"the size does not give its two sides: {held}"
    episodes = seen["plan"]["episodes"]
    assert sides["baseline"]["conversations"] == sides["change"]["conversations"] == held.get("total") == episodes, held
    assert sides["change"]["scenarios"] == sides["baseline"]["scenarios"] == len(seen["plan"]["covers"]), held
    assert sides["baseline"]["new"] is False and sides["change"]["new"] is True, held


def test_jn_35_c2_no_name_inside_a_sentence(cj):
    doc = cj.at("C.2")["result"]["doc"]
    name = cj.at("C.2")["plan"]["name"]
    sentences = [s for s in c.strings_of(doc) if " " in s and s.rstrip().endswith(".")]
    assert not any(name in s for s in sentences), [s for s in sentences if name in s]


# --- C.3 ---------------------------------------------------------------------------------------------------


def test_jn_36_c3_runs_shows_the_plan_waiting_for_start_planned_by_the_client(cj):
    seen = cj.at("C.3")
    row = seen["row"]
    assert row, f"the plan is not on Runs: {[r['row'] for r in seen['view']['rows']]}"
    assert "planned" in row["text"] and "waiting for you to press Start" in row["text"], row["text"]
    assert not [j for j in seen["jobs"] if j["status"] in ("running", "queued")], "a job is running or queued"


def test_jn_36_c3_the_plan_is_started_by_the_clients_name_and_plan(cj):
    row = cj.at("C.3")["row"]
    assert row and f"{jn_b.CLIENT} · plan" in row["text"], row and row["text"]


# --- C.4 ---------------------------------------------------------------------------------------------------


def test_jn_37_c4_approve_shows_the_tools_numbers_planned_by_the_client(cj):
    seen = cj.at("C.4")
    tool = seen["tool_plan"]
    plan = seen["plan"]
    screen = seen["screen"]
    assert f"planned by {jn_b.CLIENT}" in screen, screen[-2000:]
    assert f"{plan['episodes']} conversations" in screen and f"${plan['cap_usd']}" in screen, screen[-2000:]
    assert (tool.get("plan") or {}).get("name") == plan["name"], ((tool.get("plan") or {}).get("name"), plan["name"])
    limit = c.limit_points((tool.get("can_catch") or {}).get("points"))
    assert f"about {limit} points" in screen, f"the plan's limit is not the tool's, about {limit} points:\n{screen[-1500:]}"


def test_jn_37_c4_only_y_starts_it(cj):
    seen = cj.at("C.4")
    for one in seen["tries"]:
        assert one["jobs"] == cj.jobs_at_start, f"{one['key']} at Run it? started a job"
    assert seen["job_at_start"] is not None


def test_jn_37_c4_then_the_running_line(cj):
    seen = cj.at("C.4")
    rows = [(at, row) for window in seen["samples"] for at, row in enumerate(window) if row.lstrip().startswith("running")]
    assert rows and len({at for at, _ in rows}) == 1, "no running line, redrawn in place, after the y"


# --- C.5 ---------------------------------------------------------------------------------------------------


def test_jn_38_c5_job_gives_progress_then_the_finding_with_proves_words_and_the_limit(cj):
    seen = cj.at("C.5")
    calls = [x.get("doc") or {} for x in seen["calls"]]
    running = [d for d in calls if d.get("result") in ("running", "queued")]
    done = calls[-1]
    assert running and all(d.get("progress") for d in running), "no progress while it ran"
    assert all(not d.get("finding") for d in running), "a verdict before done"
    finding = done.get("finding") or {}
    diff = seen["diff"]
    said = "\n".join(c.strings_of(finding))
    assert diff["verdict"] in said and diff["sentence"] in said, finding
    limit = c.LIMIT.search(said)
    assert limit and limit.group(1) == c.limit_of(diff), f"the finding's limit: {limit and limit.group(1)}"
    by_kind = list(c.find(done, "by_kind"))
    assert by_kind == ["person"], f"started.by_kind is {by_kind}"
    assert not list(v for v in c.find(done, "name") if v and "@" in str(v)), "a person's name"


# --- C.6 ---------------------------------------------------------------------------------------------------


def test_jn_39_c6_verdict_in_the_chat_gives_the_same_word_counts_and_limit_with_ran_and_open(cj):
    seen = cj.at("C.6")
    chat = seen["chat"]
    diff = cj.at("C.5")["diff"]
    finding = "\n".join(c.strings_of(cj.at("C.5")["calls"][-1]["doc"]))
    assert re.search(rf"(?m)^\s*{re.escape(diff['verdict'])}\s", chat), chat[-2000:]
    counts = re.findall(r"from \d+ of \d+ to \d+ of \d+", finding)
    assert counts and all(x in chat for x in counts), f"the chat's counts are not the tool's: {counts}"
    limit = c.LIMIT.search(finding)
    behind = seen["stats"].replace("\n           ", " ").replace("\n", " ")
    assert diff["verdict"] in c.MOVED and c.WHERE_ITS_LIMIT_IS.search(chat), "the chat does not say where the limit is"
    assert limit and limit.group(0) in behind, "the limit in the chat's /stats is not the tool's"
    assert re.search(r"(?m)^\s+ran\s+\S", chat) and seen["open"], "no ran line or open link"


def test_jn_39_c6_the_chats_counts_are_proves_whole_counts(cj):
    """Each scenario Prove found worse, its counts as diff/1 holds them, whole, in the chat."""
    diff = cj.at("C.5")["diff"]
    chat = cj.at("C.6")["chat"]
    worse = [cell for cell in (diff.get("by_event") or {}).get("resolved", {}).get("cells") or [] if cell.get("verdict") == "worse"]
    assert worse, "Prove found no scenario worse: the step reads nothing"
    for cell in worse:
        said = f"from {cell['events_a']} of {cell['n_a']} to {cell['events_b']} of {cell['n_b']}"
        assert said in chat, f"the chat does not give Prove's counts {said!r}:\n{chat[-1500:]}"


def test_jn_39_c6_no_history_line_under_the_verdict(cj):
    chat = cj.at("C.6")["chat"]
    assert "history" not in chat.lower() and "Poisson Cloud" not in chat, chat[-1500:]


# --- C.7 ---------------------------------------------------------------------------------------------------


def test_jn_40_c7_open_shows_the_same_verdict_started_by_the_client_from_a_plan_you_approved(cj):
    seen = cj.at("C.7")
    view = seen["view"]
    diff = cj.at("C.5")["diff"]
    assert view["page"] == "P2" and diff["sentence"] in view["text"], view["page"]
    started = view["facts"].get("started-by", "")
    assert "plan, you approved" in started and "You · Start" not in started, started
    kinds = {chip["kind"] for chip in view["chips"]}
    hrefs = [chip["href"] for chip in view["chips"] if chip["kind"] == "run"]
    assert "run" in kinds and any("/baselines/" in h for h in hrefs) and any("/runs/" in h for h in hrefs), view["chips"]


def test_jn_40_c7_the_open_link_is_on_the_dashboards_own_host(cj):
    seen = cj.at("C.7")
    link, origin = urlsplit(seen["address"]), urlsplit(seen["origin"])
    assert link.netloc == origin.netloc, f"the open link is on {link.netloc}, the dashboard on {origin.netloc}"


def test_jn_40_c7_started_by_names_the_client(cj):
    started = cj.at("C.7")["view"]["facts"].get("started-by", "")
    assert jn_b.CLIENT in started, started


# --- C.8 ---------------------------------------------------------------------------------------------------


def test_jn_41_c8_see_where_it_fails_then_a_cell_opens_the_funnel_and_the_conversation(cj):
    seen = cj.at("C.8")
    refused = [x for x in seen["calls"] if "/where" in x["path"] and x["status"] != 200]
    assert not refused, [(x["path"], x["status"]) for x in refused]
    assert seen["funnel"].get("steps"), "no funnel"
    assert seen["conversation"] and seen["conversation"]["page"] == "P8", "no conversation opened"


# --- across C ----------------------------------------------------------------------------------------------


def test_jn_41_across_c_the_job_was_started_by_cli_and_the_plan_made_by_mcp(cj):
    job = cj.at("C.5")["job"]
    plan = cj.at("C.4")["plan"]
    assert job["started"]["client"] == "cli", job["started"]
    assert plan.get("made_by") == "mcp", plan.get("made_by")


def test_jn_41_across_c_a_start_with_the_mcp_word_is_not_allowed_and_makes_no_job(cj):
    seen = cj.at("C.2")
    planted = seen["planted"]
    assert planted["status"] == 403 and (planted["body"] or {}).get("error") == "not_allowed", planted
    assert seen["jobs_after_planted"] == seen["jobs_after"], "the MCP start made a job"


def test_jn_58_c4_seeds_match_the_arm_is_the_working_tree_and_its_commit_is_dirty(cj):
    seen = cj.at("C.5")
    diff, comparison = seen["diff"], seen["comparison"]
    assert diff["seed_identity_match"] is True, diff["seed_identity_match"]
    left = {one["scenario"] if isinstance(one, dict) else one for one in cj.at("C.4")["plan"]["leaves_out"]}
    for row in seen["pairs"]:
        if row["after"] is None:
            # a scenario the plan left out has the baseline's conversations and no change side
            assert row["scenario"] in left, f"a compared scenario's conversation has no change side: {row}"
            continue
        assert row.get("seed") is not None and row["before"], f"a change-side conversation has no baseline seed: {row}"
    assert (comparison.get("arm") or {}).get("kind") == "working_tree", comparison.get("arm")
    assert comparison["runs"]["after"]["commit"]["dirty"] is True, comparison["runs"]["after"]["commit"]
