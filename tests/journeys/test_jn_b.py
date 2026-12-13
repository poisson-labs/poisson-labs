"""Journey B, set up my own repo: JN.25 to JN.33 (B.1 to B.9) and the checks across B.

B.1 to B.3 are the chat's route in the first copy, B.4 to B.6 the coding agent's in the second,
B.7 to B.9 follow in the first. On the demo the proposal is checked against the demo's own file,
with `persona` and `goal` named as not found, and B.3's one conversation runs on the shipped setup
at $0: the proposal's provisional values would miss the recording.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

import jn_b

pytestmark = pytest.mark.journey_b


@pytest.fixture(scope="module")
def b(journeys):
    return journeys.b()


def cited_exists(folder: Path, file: str, line: str) -> bool:
    path = folder / file
    return path.is_file() and 0 < int(line) <= len(path.read_text(encoding="utf-8").splitlines())


# --- B.1 ---------------------------------------------------------------------------------------------------


def test_jn_25_b1_two_proposes_a_setup_with_the_counts_the_reader_found(b):
    seen = b.at("B.1")
    assert seen["offered"], "the first run offered no repo step"
    assert seen["proposed"], f"`2` proposed nothing:\n{seen['chat'][-2000:]}"
    shipped = tomllib.loads(b.at("start")["shipped"])
    said = seen["chat"]
    assert re.search(r"\b1 system\b", said) and re.search(rf"\b{len(shipped['scenarios'])} scenarios\b", said), said[-2000:]


def test_jn_25_b1_reading_the_repo_calls_no_model_asks_no_key_and_runs_none_of_its_code(b):
    seen = b.at("B.1")
    screen = seen.get("init") or seen["chat"]
    assert not seen["ran"], "the repo's own code was run while it was read"
    assert seen["refusals"] == [], f"a connection beyond this machine was tried: {seen['refusals'][:3]}"
    assert "API key" not in screen and "key:" not in screen.lower(), f"a key was asked for:\n{screen[-2000:]}"


# --- B.2 ---------------------------------------------------------------------------------------------------


def test_jn_26_b2_four_blocks_in_order_each_with_evidence_that_exists(b):
    seen = b.at("B.2")
    screen = seen["screen"]
    heads = [screen.find(f" {n} of 4") for n in range(1, 5)]
    assert all(h >= 0 for h in heads) and heads == sorted(heads), f"the four blocks are not shown in order: {heads}"
    folder = b.one.folder
    cited = re.findall(r"([\w./-]+\.(?:py|toml|md|json|txt)):(\d+)", screen)
    assert cited, "no block gives its evidence as file:line"
    assert all(cited_exists(folder, f, n) for f, n in cited), [(f, n) for f, n in cited if not cited_exists(folder, f, n)]
    for n, name in ((2, "the scenarios"), (3, "what counts as not resolved")):
        block = screen[heads[n - 1]:heads[n]]
        assert name in block and "# confirm" in block, f"block {n} is not marked # confirm:\n{block[:600]}"


def test_jn_26_b2_the_cap_is_typed_with_none_suggested_and_the_file_is_written_only_at_the_end(b):
    seen = b.at("B.2")
    cap = seen["screen"][seen["screen"].find(" 4 of 4"):]
    asked = cap.find(jn_b.CAP_PROMPT)
    assert asked >= 0, f"the cap was not asked for:\n{cap[:800]}"
    shown = cap[:asked + len(jn_b.CAP_PROMPT)].replace("4 of 4", "")
    assert "no default" in shown and not re.search(r"\d", shown), f"a cap is suggested:\n{shown}"
    assert all(step["file_before"] is None for step in seen["shown"]), "poisson.toml was written before the fourth accept"
    assert jn_b.WROTE in seen["screen"], "no \"wrote poisson.toml\" after the last block"
    assert seen["file"] and "# confirm" not in seen["file"], "the written file holds a # confirm marker"


def test_jn_26_b2_what_the_proposal_states_unmarked_is_the_demos_own_and_persona_and_goal_are_not_found(b):
    """On the demo the proposal is checked against the demo's own file: every value it states
    without marking it provisional is the demo's, the scenarios are the demo's by id and file, and
    persona and goal are named as not found. The change map is not one of the four decisions."""
    seen = b.at("B.2")
    wrong = jn_b.unequal_to(seen["file"], b.at("start")["shipped"])
    assert wrong == [], "the proposal states values the demo's own file does not hold:\n" + "\n".join(wrong)
    written = tomllib.loads(seen["file"])
    shipped = tomllib.loads(b.at("start")["shipped"])
    ids = [one["id"] for one in written.get("scenarios") or []]
    assert ids == [one["id"] for one in shipped["scenarios"]], ids
    for one in written["scenarios"]:
        files = one.get("files") or []
        assert files and all(Path(f).stem == one["id"] and (b.one.folder / f).is_file() for f in files), one
    assert re.search(r"not found\s+persona and goal", seen["screen"]), "persona and goal are not named as not found"
    assert written["cap"] == shipped["cap"], f"the cap typed is not the one written: {written['cap']}"


# --- B.3 ---------------------------------------------------------------------------------------------------


def test_jn_27_b3_y_runs_one_conversation_then_the_dashboard_opens_on_changes(b):
    assert "B.3" not in b.detours, b.detours.get("B.3")
    seen = b.at("B.3")
    assert seen["asked"] and seen["opened"], "no plan was asked after the setup, or no browser opened"
    assert seen["view"]["page"] == "P1" and seen["view"]["state"] == "no-baseline"


def test_jn_27_b3_the_one_conversation_on_the_shipped_setup_is_served_by_the_recording(b):
    seen = b.at("B.3")
    job = seen["job"]
    assert job["status"] == "done", f"the one conversation did not run: {job['status']} {job.get('stop_reason')}"
    assert job["progress"]["episodes_done"] == 1
    assert "tape" not in str(job).lower() or "miss" not in str(job).lower(), "a tape missed"
    assert seen["view"]["page"] == "P1" and seen["view"]["state"] == "no-baseline", (seen["view"]["page"], seen["view"]["state"])


# --- B.4 ---------------------------------------------------------------------------------------------------


def test_jn_28_b4_mcp_install_says_its_three_lines_and_writes_inside_the_project(b):
    seen = b.at("B.4")
    out = seen["ran"]["out"]
    assert seen["ran"]["code"] == 0, out + seen["ran"]["err"]
    assert "this repo" in out and "it cannot start a run or spend" in out and "try" in out, out
    assert ".claude/skills/poisson-setup/SKILL.md" in seen["skill_files"], seen["skill_files"]
    outside = [f for f in seen["new"] if not f.startswith(seen["folder"] + "/")]
    assert outside == [], f"files written outside the project: {outside}"
    assert seen["root"] not in (seen["config"] or ""), f"the config names a path of the machine: {seen['config']}"


# --- B.5 ---------------------------------------------------------------------------------------------------


def test_jn_29_b5_setup_checks_clean_registered_and_not_accepted(b):
    seen = b.at("B.5")
    last = seen["checks"][-1]["doc"]
    assert (last.get("lists") or {}).get("problems") == [], f"setup's check still finds problems: {last}"
    assert last.get("registered") is True and last.get("accepted") is False, last


def test_jn_29_b5_plan_is_not_ready_no_cap_started_false_with_the_approve_command(b):
    seen = b.at("B.5")
    doc = seen["plan"]["doc"]
    # The file the coding agent wrote holds no cap, and a plan with no cap is refused for that first.
    assert doc.get("result") in ("not_ready", "planned") and (doc.get("not_ready") or {}).get("reason") == "no_cap", doc
    assert doc.get("started") is False, doc
    command = (doc.get("approve_with") or {}).get("command") or ""
    assert command.startswith("poisson approve "), doc.get("approve_with")


def test_jn_29_b5_no_job_no_key_written_no_accept_and_no_yes_flag(b):
    seen = b.at("B.5")
    assert seen["jobs"] == [], f"jobs: {[j['name'] for j in seen['jobs']]}"
    assert (seen["registration"] or {}).get("accepted_at") is None and not seen["accepted_file"], "the agent-written file was accepted"
    shown = seen["file"] or ""
    assert not any(k in shown for k in ("sk-", "API_KEY =")), "a key was written"
    flags = re.findall(r"(?<!\S)(--yes|-y)(?!\S)", b.at("B.4")["skill_text"] + str(seen["plan"]) + str(seen["checks"]))
    assert flags == [], f"a yes flag is shown: {flags}"


# --- B.6 ---------------------------------------------------------------------------------------------------


def test_jn_30_b6_approve_walks_the_four_decisions_before_any_start(b):
    seen = b.at("B.6")
    accepted = seen["accepted"]
    assert len(accepted) == 4, f"{len(accepted)} decisions were asked about, not four"
    assert all(step["jobs"] == 0 for step in accepted), "a job started before the four accepts"
    asked = seen["asked_at"]
    assert asked > accepted[-1]["at"], "Run it? was asked before the last decision was accepted"
    assert seen["y_in_walk"] == {"jobs": 0, "asked": False}, f"a `y` during the walk was taken: {seen['y_in_walk']}"


def test_jn_30_b6_the_decisions_come_before_the_plan(b):
    seen = b.at("B.6")
    first_decision = seen["screen"].find(" 1 of 4")
    first_plan = seen["screen"].find(" plan ")
    assert 0 <= first_decision < first_plan, "the plan is shown before the four decisions"


def test_jn_30_b6_the_plan_says_planned_by_the_client(b):
    seen = b.at("B.6")
    tail = seen["screen"][seen["accepted"][-1]["at"]:]
    assert f"planned by {jn_b.CLIENT}" in tail, f"the plan does not say planned by {jn_b.CLIENT}:\n{tail[-1500:]}"


def test_jn_30_b6_the_plan_is_for_one_conversation_and_y_starts_it(b):
    seen = b.at("B.6")
    assert seen["job"] and seen["job"]["status"] == "done" and seen["job"]["progress"]["episodes_done"] == 1, seen["job"]
    assert seen["view"]["page"] == "P1" and seen["view"]["state"] == "no-baseline", (seen["view"]["page"], seen["view"]["state"])


# --- B.7 ---------------------------------------------------------------------------------------------------


def test_jn_31_b7_the_chat_says_once_that_the_setup_is_one_change_behind_with_setup_to_review(b):
    seen = b.at("B.7")
    notices = re.findall(r"poisson\.toml is \d+ changes? behind[^\n]*", seen["opening"])
    assert len(set(notices)) == 1 and "1 change behind · /setup to review" in notices[0], notices


def test_jn_31_b7_the_chat_notices_one_change_behind_and_blocks_nothing(b):
    seen = b.at("B.7")
    assert re.search(r"poisson\.toml is 1 change behind", seen["opening"]), seen["opening"][-2000:]
    plan = seen["plan"]
    assert plan is not None and plan["kind"] == "baseline", "`/plan baseline` built no plan"
    assert plan.get("setup_behind") == 1, f"the plan carries setup_behind {plan.get('setup_behind')}"
    assert seen["jobs_after_enter"] == seen["jobs_before_enter"], "Enter at Run it? started a job"


# --- B.8 ---------------------------------------------------------------------------------------------------


def test_jn_32_b8_the_setup_tab_shows_one_change_that_changes_what_results_mean(b):
    seen = b.at("B.8")
    view = seen["view"]
    assert view["page"] == "P10" and view["state"] == "behind", (view["page"], view["state"])
    assert "1 behind" in view["text"]
    assert len(seen["sheets"]) == 1, f"{len(seen['sheets'])} changes are proposed"
    sheet = seen["sheets"][0]
    assert "changes what your results mean" in sheet["text"], sheet["text"][:500]
    assert sheet["buttons"] == ["Accept", "Skip"], sheet
    assert "[cap]" not in sheet["diff"] and "usd" not in sheet["diff"], "the change touches the cap"


def test_jn_32_b8_the_change_shows_its_diff_and_its_evidence_as_file_and_line(b):
    sheet = b.at("B.8")["sheets"][0]
    assert sheet["diff"].strip(), "the change shows no diff"
    assert re.search(r"[\w./-]+:\d+", sheet["text"]) and "undefined" not in sheet["text"], "the change gives no evidence as file:line"


def test_jn_32_b8_the_tabs_count_is_orange(b):
    tab = b.at("B.8")["tab"]
    assert tab and tab["text"] == "1" and tab["tone"] in ("worse", "orange", "warn"), tab


# --- B.9 ---------------------------------------------------------------------------------------------------


def test_jn_33_b9_accept_writes_the_hunk_into_the_working_tree_and_commits_nothing(b):
    seen = b.at("B.9")
    assert not (seen["changes"].get("items") or []), "a change is still proposed after Accept"
    before, after = seen["before"], seen["after"] or ""
    assert after != before, "Accept changed nothing"
    hunk = b.at("B.8")["sheets"][0]["diff"]
    added = [line[1:] for line in hunk.splitlines() if line.startswith("+") and not line.startswith("+++")]
    assert added and all(line in after for line in added if line.strip()), "the hunk is not in poisson.toml"
    kept = [line for line in before.splitlines() if line not in after.splitlines()]
    removed = [line[1:] for line in hunk.splitlines() if line.startswith("-") and not line.startswith("---")]
    assert all(line in removed for line in kept), f"lines outside the hunk changed: {[x for x in kept if x not in removed][:5]}"
    state = seen["state"]
    assert state["staged"] == "" and state["commits"] == b.at("start")["one"]["commits"], "Accept staged or committed"
    assert " M poisson.toml" in state["status"] or "?? poisson.toml" in state["status"] or "M  poisson.toml" not in state["status"]
    assert seen["view"]["state"] == "up-to-date" and "up to date" in seen["view"]["text"], (seen["view"]["state"],)


# --- across B ----------------------------------------------------------------------------------------------


def test_jn_33_across_b_the_comment_and_the_hand_edited_value_survive_and_are_not_proposed_back(b):
    """Read with B.9's own test: until Accept writes, the file after B.9 is the file before it."""
    after = b.at("B.9")["after"] or ""
    assert jn_b.HAND_COMMENT in after, "the hand-written comment is gone"
    assert jn_b.HAND_TO in after, "the hand-edited value is gone"
    proposed = "\n".join(s["diff"] for s in b.at("B.8")["sheets"])
    assert jn_b.HAND_FROM not in proposed, "a change proposes the hand-edited value back"


def test_jn_33_across_b_each_copy_states_only_the_demos_own_and_the_two_agree(b):
    """The finish line's "byte-equal in its four decisions", read as journey B on the demo is:
    each copy's file states nothing unmarked that the demo's own does not hold; every value the
    first copy states unmarked the second holds the same; both name the same scenarios. The
    values the first copy's proposal marked provisional may differ."""
    shipped = b.at("start")["shipped"]
    one_text, two_text = b.at("B.2")["file"], b.at("B.6")["file"]
    for text in (one_text, two_text):
        assert jn_b.unequal_to(text, shipped) == [], jn_b.unequal_to(text, shipped)
    apart = jn_b.unequal_to(one_text, two_text)
    assert apart == [], "the first copy states values the second does not hold:\n" + "\n".join(apart)
    ids = [[one["id"] for one in tomllib.loads(text).get("scenarios") or []] for text in (one_text, two_text)]
    assert ids[0] == ids[1], ids
