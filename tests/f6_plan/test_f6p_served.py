"""Lane S: through the lab's own local server and its loader:
F6.43, F6.49, F6.55, F6.62 to F6.64, F6.69, F6.71 to F6.73 and F6.114.

`poisson mcp` is the lab's real command in a child process, driven by the tests' scripted MCP
client; the chat is the lab's real chat in script mode; the dashboard's side is what a page is
served when it asks as the `dashboard` client with a session's cookie. Prove, Trace and the
change library are the loader's stand-ins.
"""

from __future__ import annotations

import json
import re
import tomllib
from typing import Any

import pytest

import f0_support
import f6p_backend as b
import f6p_support as s
import f6p_world as w
from f0_support import q

pytestmark = pytest.mark.server


never_accepted = w.never_accepted
#: The four scenarios the fixture's baseline ran, three conversations each.
FOUR = ["refund-simple", "refund-partial", "order-status", "address-change"]


# --- F6.43 --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("given", [{"kind": "smoke"}, {"kind": "baseline"}, {"kind": "compare"}, {"kind": "compare", "all": True},
                                   {"kind": "compare", "scenarios": FOUR}])
def test_f6_43_a_plan_call_makes_one_plan_and_nothing_else(world: Any, given: dict[str, Any]) -> None:
    """F6.43: after a `plan` call exactly one plan record exists more than before, no job exists
    more than before, and no file under the repo has changed. `started` is `false`."""
    plans, jobs, files = world.plans(), world.jobs(), f0_support.stamp(world.folder)
    (made,) = world.mcp(("plan", given))
    doc = made.doc
    assert doc["result"] in ("planned", "not_ready") and doc["started"] is False
    after = world.plans()
    assert len(after) == len(plans) + 1
    (new,) = [p for p in after if p["name"] not in {old["name"] for old in plans}]
    assert new["name"] == doc["lists"]["name"] and new["made_by"] == "mcp" and new["job"] is None
    assert world.plan(new["name"])["approve_with"] == doc["approve_with"]
    assert [j["name"] for j in world.jobs()] == [j["name"] for j in jobs]
    assert f0_support.moved(files, f0_support.stamp(world.folder)) == []
    assert world.sweeps(dry=False) == [], "a sweep ran"


def test_f6_43_the_plan_in_the_result_is_the_servers_own_byte_for_byte(world: Any) -> None:
    """F6.45 on the real server: the plan carried is the plan the server holds."""
    (made,) = world.mcp(("plan", {"kind": "baseline"}))
    held = world.api.get(f"/plans/{q(made.doc['lists']['name'])}").must_be(200)
    assert f0_support.same_document(f0_support.loads_exact(s.members(made.text)["plan"].text(made.text)), held.exact)


# --- F6.49 --------------------------------------------------------------------------------------------


def test_f6_49_a_comparison_against_a_usable_baseline_is_the_same_conversations(world: Any) -> None:
    """F6.49: a `compare` plan with a usable baseline has `same_conversations: true` and
    the size sentence's second half, and the two sides are the same scenarios and replicates."""
    (made,) = world.mcp(("plan", {"kind": "compare", "scenarios": FOUR}))
    doc = made.doc
    assert doc["result"] == "planned", doc["not_ready"]
    assert doc["same_conversations"] is True
    assert s.sentences(doc["answer"])[1].endswith(s.SAME_AS_BASELINE)
    baseline, change = doc["conversations"]["sides"]
    assert (baseline["scenarios"], baseline["per_scenario"]) == (change["scenarios"], change["per_scenario"])
    assert baseline["new"] is False and change["new"] is True


def test_f6_49_with_no_baseline_a_comparison_is_not_ready(worlds: Any) -> None:
    """F6.49: with no baseline the plan is not ready with `no_baseline`, `same_conversations` is
    `false`, and `next` plans a baseline. (It catches a comparison planned with no baseline
    that reads ready.)"""
    world = worlds(file_records=False)  # the loader files no job, so no run is the baseline
    (made,) = world.mcp(("plan", {"kind": "compare", "scenarios": FOUR}))
    doc = made.doc
    assert made.is_error is False and doc["result"] == "not_ready"
    assert doc["not_ready"]["reason"] == "no_baseline" and doc["same_conversations"] is False
    assert "baseline" in doc["not_ready"]["next"] and "compare" not in doc["not_ready"]["next"]
    assert not any(line.endswith(s.SAME_AS_BASELINE) for line in s.sentences(doc["answer"]))
    world.start(doc["lists"]["name"]).must_be_error(409, "refused", "not_ready")
    assert doc["lists"]["name"] not in [j["name"] for j in world.jobs()] and world.sweeps(dry=False) == []


def test_f6_49_a_baseline_that_does_not_hold_a_planned_scenario_differs(worlds: Any) -> None:
    """F6.49: when the baseline's scenario set does not hold a planned scenario the
    plan is not ready with `baseline_differs`, and `next` plans a new baseline."""

    def drop(rows: list[dict]) -> None:
        rows[:] = [row for row in rows if row["scenario"] != "order-status"]

    world = worlds(mutate=f0_support.edit_rows("cs-agents-base-1", drop))
    (made,) = world.mcp(("plan", {"kind": "compare", "scenarios": ["order-status", "refund-simple"]}))
    doc = made.doc
    assert doc["result"] == "not_ready" and doc["not_ready"]["reason"] == "baseline_differs", doc["not_ready"]
    assert doc["same_conversations"] is False and "baseline" in doc["not_ready"]["next"]
    assert "order-status" not in "\n".join(s.sentences(doc["answer"]))
    world.start(doc["lists"]["name"]).must_be_error(409, "refused", "not_ready")


# --- F6.55 --------------------------------------------------------------------------------------------


def test_f6_55_with_pending_setup_changes_the_plan_is_made_and_says_how_far_behind(worlds: Any) -> None:
    """F6.55, OT57: with pending setup changes the plan is made, `setup_behind` holds the count
    and the sentence that says how far behind is present."""
    world = worlds("setup_pending")
    pending = world.api.items(f"/systems/{q(world.system)}/setup/changes")
    assert len(pending) == 2
    (made,) = world.mcp(("plan", {"kind": "baseline"}))
    doc = made.doc
    assert doc["result"] == "planned", doc["not_ready"]
    assert doc["setup_behind"] == 2
    assert s.BEHIND.format(n=2) in s.sentences(doc["answer"])
    assert s.sentences(doc["answer"])[-1] == s.APPROVAL


def test_f6_55_with_nothing_pending_there_is_no_such_sentence(worlds: Any) -> None:
    world = worlds("setup_pending", drift=None)
    doc = world.mcp(("plan", {"kind": "baseline"}))[0].doc
    assert doc["setup_behind"] is None, "with no drift check the count is unknown, never 0"
    assert not any("behind" in line for line in s.sentences(doc["answer"]))
    doc = worlds().mcp(("plan", {"kind": "baseline"}))[0].doc
    assert doc["setup_behind"] in (0, None) and not any("behind" in line for line in s.sentences(doc["answer"]))


# --- F6.62 to F6.64 -----------------------------------------------------------------------------------


def test_f6_62_no_setup_call_changes_the_file_or_its_record(world: Any) -> None:
    """F6.62: the file on disk is unchanged after any call (where no citation-only change is
    pending), and so is the record of its acceptance."""
    files = f0_support.stamp(world.folder)
    before = world.setup()
    text = (world.folder / "poisson.toml").read_text(encoding="utf-8")
    made = world.mcp(("setup", {}), ("setup", {"check": True}), ("setup", {"check": text}), ("setup", {"check": "this is [not a setup file"}))
    assert [one.doc["result"] for one in made] == ["set_up", "set_up", "set_up", "invalid"]
    assert made[0].doc["accepted"] is True and made[0].doc["accepted_at"] == before["accepted_at"]
    assert made[0].doc["setup"]["sha256"] == before["sha256"]
    assert f0_support.moved(files, f0_support.stamp(world.folder)) == []
    after = world.setup()
    assert (after["sha256"], after["accepted_at"]) == (before["sha256"], before["accepted_at"])
    assert all(one.doc["registered"] is False for one in made)


def test_f6_63_a_passing_check_registers_the_folder_and_accepts_nothing(world: Any) -> None:
    """F6.63: with `check: true`, no problems and an unregistered project folder, the folder
    is registered once; `accepted` is `false` and `accepted_at` is `null` after."""
    second = world.backend.root / "second"
    name = tomllib.loads((second / "poisson.toml").read_text(encoding="utf-8"))["system"]["name"]
    systems = [one["name"] for one in world.api.items("/systems")]
    assert name not in systems
    files = f0_support.stamp(second)
    first, again, read = world.mcp(("setup", {"check": True}), ("setup", {"check": True}), ("setup", {}), cwd=second)
    assert first.doc["result"] != "invalid" and first.doc["registered"] is True
    assert s.REGISTERED in s.sentences(first.doc["answer"])
    assert first.doc["accepted"] is False and first.doc["accepted_at"] is None
    assert again.doc["registered"] is False
    assert sorted(one["name"] for one in world.api.items("/systems")) == sorted([*systems, name])
    assert read.doc["result"] == "unaccepted" and read.doc["accepted"] is False and read.doc["accepted_at"] is None
    assert world.setup(name)["accepted_at"] is None
    assert f0_support.moved(files, f0_support.stamp(second)) == [] or all(".poisson/" in path for path in f0_support.moved(files, f0_support.stamp(second)))
    assert (second / "poisson.toml").read_bytes() == (world.backend.fixture / "second" / "poisson.toml").read_bytes()
    assert world.jobs() == [j for j in world.jobs() if j["system"] != name]


def test_f6_63_a_failed_check_registers_nothing(world: Any) -> None:
    """F6.63: with problems, O8 is not sent."""
    second = world.backend.root / "second"
    (second / "poisson.toml").write_text('[system]\nname = "cs-returns"\n\n[scenarios]\nids = ["one"]\n', encoding="utf-8")
    systems = [one["name"] for one in world.api.items("/systems")]
    (made,) = world.mcp(("setup", {"check": True}), cwd=second)
    assert made.doc["result"] == "invalid" and made.doc["registered"] is False
    assert made.doc["lists"]["problems"], "the check found no problem in a file that names no scenario"
    assert [one["name"] for one in world.api.items("/systems")] == systems


def test_f6_64_a_file_changed_since_it_was_accepted_is_unaccepted(world: Any) -> None:
    """F6.64: `result` is `unaccepted` for a file changed since it was accepted, and `next` is
    `poisson setup` when no plan waits."""
    file = world.folder / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8") + "\n# edited by hand after it was accepted\n", encoding="utf-8")
    doc = world.mcp(("setup", {}))[0].doc
    assert doc["result"] == "unaccepted" and doc["accepted"] is False
    assert doc["answer"]["next"] == "poisson setup"
    assert "edited by hand" not in s.lab_words(doc)


def test_f6_64_a_file_never_accepted_points_at_the_plan_that_waits(worlds: Any) -> None:
    """F6.64: for a file never accepted, a plan is built not ready, and the setup
    tool's `next` is that waiting plan's approve command."""
    world = worlds(mutate=never_accepted)
    assert world.setup()["accepted_at"] is None
    plan, setup = world.mcp(("plan", {"kind": "smoke"}), ("setup", {}))
    assert plan.doc["result"] == "not_ready" and plan.doc["not_ready"]["reason"] == "setup_unaccepted"
    assert setup.doc["result"] == "unaccepted" and setup.doc["accepted_at"] is None
    assert setup.doc["answer"]["next"] == plan.doc["approve_with"]["command"]
    world.start(plan.doc["lists"]["name"]).must_be_error(409, "refused", "not_ready")


# --- F6.69 --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("client", ["cli", "chat"])
def test_f6_69_started_names_the_client_that_started_it_and_the_plan_stays_the_agents(world: Any, client: str) -> None:
    """F6.69, OT78: after a start, the job's `started` holds the client word of the starting
    call, `trigger: "manual"` and the plan's name; the plan's `made_by` is still `mcp`."""
    (made,) = world.mcp(("plan", {"kind": "baseline"}))
    name = made.doc["lists"]["name"]
    started = world.as_client(client).post(f"/plans/{q(name)}/start", {"by": "Pct Person"}).must_be(202).json
    job = world.wait(started["name"])
    assert job["started"]["client"] == client and job["started"]["trigger"] == "manual" and job["started"]["plan"] == name
    assert world.plan(name)["made_by"] == "mcp"
    (seen,) = world.mcp(("job", {"plan": name}))
    assert seen.doc["started"] == {"by_kind": "person", "client": client, "trigger": "manual", "plan": name, "at": job["started"]["at"]}
    assert "Pct Person" not in seen.text


# --- F6.71 --------------------------------------------------------------------------------------------


def test_f6_71_a_run_goes_on_with_every_client_closed(worlds: Any) -> None:
    """F6.71: with a job running, closing every client leaves it running, and a client opened
    again shows it.

    A baseline with no scenarios names the setup's whole list, eight scenarios, 24 conversations
    at three seconds each, about 72 seconds, past the test's 60 second wait. So the baseline is
    planned on one scenario: three conversations."""
    # Three conversations, three seconds each: long enough that a client can open, close and
    # open again while it runs.
    world = worlds(script=w.slow(3000))
    (made,) = world.mcp(("plan", {"kind": "baseline", "scenarios": world.scenarios[:1]}))
    name = made.doc["lists"]["name"]
    world.start(name).must_be(202)
    world.wait(name, until=lambda j: j["status"] == "running" and (j["progress"]["episodes_done"] or 0) >= 1)
    (first,) = world.mcp(("job", {"plan": name}))
    assert first.doc["result"] == "running" and first.doc["poll_after_s"] == s.POLL
    # Every client is closed: the MCP server's process has ended, and the test asks nothing.
    done_then = first.doc["progress"]["episodes_done"]
    still = world.wait(name, until=lambda j: (j["progress"]["episodes_done"] or 0) > done_then or j["status"] != "running")
    assert still["status"] in ("running", "done"), still["status"]
    assert (still["progress"]["episodes_done"] or 0) > done_then, "nothing moved while no client was open"
    (again,) = world.mcp(("job", {}))
    assert again.doc["lists"]["name"] == name and again.doc["result"] in ("running", "done")
    assert again.doc["progress"]["episodes_done"] >= still["progress"]["episodes_done"]
    said = world.chat("/exit")
    assert said.code == 0
    assert world.wait(name)["status"] == "done"


# --- F6.72, F6.73 -------------------------------------------------------------------------------------


def three_surfaces(world: Any) -> tuple[dict, dict, str, dict]:
    """One finished comparison, as the `job` tool and the chat show it, and as the change's page
    is served it: the comparison asked for as the dashboard asks, with a session's cookie and no
    token (the page is drawn in a browser, and the dashboard's own tests hold what it draws)."""
    plan, job = world.compared()
    assert job["status"] == "done", job
    name = job["result"]["name"]
    (tool,) = world.mcp(("job", {"job": job["name"]}))
    chat = world.chat("/verdict").flat
    page = world.lab.as_dashboard("GET", f"/comparisons/{q(name)}", world.lab.cookie(), **{"X-Poisson-Client": "dashboard"})
    assert page.status == 200, page.text
    return world.api.get(f"/comparisons/{q(name)}").must_be(200).json, tool.doc, chat, page.json


def moved_cell(comparison: dict) -> dict:
    (cell,) = [c for c in comparison["prove"]["by_event"]["resolved"]["cells"] if c["verdict"] != "unchanged"]
    return cell


def test_f6_72_one_finished_comparison_reads_the_same_on_all_three_surfaces(world: Any) -> None:
    """F6.72: the verdict word, the before and after counts and the limit are the
    same characters in the `job` tool's `finding` and in the chat, and the change's page is
    served the documents that hold the same word, counts and limit. Where a scenario moved the
    chat's answer leaves the limit to `/stats`."""
    comparison, tool, chat, page = three_surfaces(world)
    assert comparison["verdict"] == "worse" and tool["result"] == "done"
    limit = s.words().limit_sentence(0.1684)
    counts = "from 22 of 24 to 13 of 24"
    in_tool = " ".join([tool["answer"]["word"] or "", *s.sentences(tool["answer"]), json.dumps(tool["finding"])])
    for where, text in (("the job tool", in_tool), ("the chat", chat)):
        assert re.search(r"(?<!\w)worse(?!\w)", text), where
        assert counts in text, where
        assert s.NOT_SAME not in text, where
    assert limit in in_tool and limit not in chat and limit in world.chat("/verdict", "/stats").flat
    assert tool["finding"]["verdict"] == comparison["verdict"] == "worse" == tool["answer"]["word"]
    assert tool["finding"]["sentence"] == comparison["sentence"]
    assert limit in [held for held in tool["finding"].values() if isinstance(held, str)]
    # The page's side: the same word, sentence, counts and limit figure, in what it is served.
    assert (page["verdict"], page["sentence"]) == (comparison["verdict"], comparison["sentence"])
    cell = moved_cell(page)
    assert f"from {cell['events_a']} of {cell['n_a']} to {cell['events_b']} of {cell['n_b']}" == counts
    assert s.words().limit_sentence(page["prove"]["by_event"]["resolved"]["max_mde_unchanged"]) == limit
    assert page["prove"] == comparison["prove"] and page["prove"]["seed_identity_match"] is True


def test_f6_73_runs_whose_seeds_did_not_match_say_so_everywhere(worlds: Any) -> None:
    """F6.73: when Prove's document says the two runs' seeds did not match, the line
    is in the `job` tool's answer and the chat's, above the verdict's lines; the page is served
    Prove's statement as Prove gave it; and the verdict word is Prove's unchanged everywhere."""
    world = worlds()
    world.lay_diff(b.diff(scenarios=world.scenarios[:4], seeds_match=False))
    comparison, tool, chat, page = three_surfaces(world)
    assert comparison["prove"]["seed_identity_match"] is False
    said = s.sentences(tool["answer"])
    assert s.NOT_SAME in said and s.NOT_SAME in chat
    counts = "from 22 of 24 to 13 of 24"
    assert chat.index(s.NOT_SAME) < chat.index(counts), "the line is not above the verdict's lines"
    assert said.index(s.NOT_SAME) < next(at for at, line in enumerate(said) if counts in line)
    assert tool["finding"]["verdict"] == comparison["verdict"] == "worse" == tool["answer"]["word"]
    assert re.search(r"(?<!\w)worse(?!\w)", chat)
    assert page["prove"]["seed_identity_match"] is False and page["prove"]["unpaired_analysis"] is True
    assert page["verdict"] == "worse" and page["prove"] == comparison["prove"]


# --- F6.114 -------------------------------------------------------------------------------------------

EIGHT = ("refund-simple", "refund-partial", "order-status", "address-change", "sc-slow", "sc-flaky", "sc-flaky-2", "sc-costly")
#: Reached or not known: three of the four the baseline holds. Not seen: the fourth, and the rest.
SOME = dict(zip(EIGHT, ("reached", "unknown", "not_seen", "reached", "not_seen", "not_seen", "not_seen", "not_seen"), strict=True))
NONE = dict.fromkeys(EIGHT, "not_seen")


def default_plan(world: Any) -> dict[str, Any]:
    (made,) = world.mcp(("plan", {"kind": "compare"}))
    return made.doc


def smaller_plan(world: Any) -> dict[str, Any]:
    (made,) = world.mcp(("plan", {"kind": "compare", "all": False}))
    return made.doc


def test_f6_114_a_whole_answer_covers_exactly_what_is_reached_or_not_known(worlds: Any) -> None:
    """F6.114: with the downstream answer whole, a `compare` plan asked with `all: false` covers
    exactly the scenarios whose outcome is reached or not known, and its `leaves_out` holds only
    scenarios "not seen in recorded runs", with how many conversations those were and when."""
    world = worlds(mutate=w.envelope(SOME))
    rule, those = world.pc3()
    assert rule == "those" and sorted(those) == sorted(name for name, outcome in SOME.items() if outcome != "not_seen")
    doc = smaller_plan(world)
    assert doc["result"] == "planned", doc["not_ready"]
    assert sorted(set(s.names_in(doc["lists"]["covers"]["items"])) & set(EIGHT)) == sorted(those)
    left = doc["lists"]["leaves_out"]["items"]
    assert sorted(set(s.names_in(left)) & set(EIGHT)) == sorted(name for name, outcome in SOME.items() if outcome == "not_seen")
    assert all("not_seen" in json.dumps(item) or "not seen in recorded runs" in json.dumps(item) for item in left), left
    assert s.sentences(doc["answer"]).count(s.left_out(5, s.recorded(195, "2026-11-03", "2026-11-15"))) == 1
    assert not any("clear" in line for line in s.sentences(doc["answer"]))
    assert sorted(world.plan(doc["lists"]["name"])["covers"]) == sorted(those)


@pytest.mark.parametrize("asked", [{}, {"all": False}])
def test_f6_114_an_answer_that_is_not_whole_covers_every_scenario(worlds: Any, asked: dict[str, Any]) -> None:
    """F6.114: with the downstream answer not whole, every scenario the baseline ran, asked for the
    smaller comparison or not: "not known" is never "nothing"."""
    world = worlds(mutate=w.envelope(NONE, whole=False))
    rule, those = world.pc3()
    assert rule == "all", "the fixture's answer was meant not to be the whole answer"
    (made,) = world.mcp(("plan", {"kind": "compare", **asked}))
    doc = made.doc
    # The fixture's baseline ran four of the eight: those are covered, none left out for its reach,
    # and the other four are left out as ones the baseline never ran.
    assert doc["result"] == "planned", doc["not_ready"]
    plan = world.plan(doc["lists"]["name"])
    assert plan["covers"] == world.scenarios[:4]
    assert plan["leaves_out"] == [{"scenario": one, "outcome": "not_in_baseline"} for one in world.scenarios[4:]]
    assert not any("not seen" in line for line in s.sentences(doc["answer"]))
    # Every scenario, asked for as such, is more than the baseline holds.
    (made,) = world.mcp(("plan", {"kind": "compare", "all": True}))
    doc = made.doc
    assert doc["result"] == "not_ready" and doc["not_ready"]["reason"] == "baseline_differs", doc["not_ready"]
    assert sorted(world.plan(doc["lists"]["name"])["covers"]) == sorted(EIGHT)
    assert doc["lists"]["leaves_out"]["items"] == []
    assert not any("left out" in line for line in s.sentences(doc["answer"]))


def test_f6_114_a_change_that_reaches_nothing_is_a_plan_that_cannot_start(worlds: Any) -> None:
    """F6.114: with none reached or not known, the plan asked with `all: false` is made not
    ready, `reaches_none`, with the full comparison as `next`, and O24 on it is refused."""
    world = worlds(mutate=w.envelope(NONE))
    assert world.pc3() == ("none", [])
    doc = smaller_plan(world)
    assert doc["result"] == "not_ready" and doc["not_ready"]["reason"] == "reaches_none"
    assert doc["plan"] is not None and doc["approve_with"] is not None
    assert doc["not_ready"]["next"] == "/plan compare"
    said = s.sentences(doc["answer"])
    assert said == [s.NOT_READY, "No scenario was seen to reach this change, in 312 conversations recorded 2026-11-03 to 2026-11-15, "
                    "so the smaller comparison has nothing to run.", s.APPROVAL]
    assert not set(EIGHT) & set(re.findall(r"[\w-]+", "\n".join(said)))
    world.start(doc["lists"]["name"]).must_be_error(409, "refused", "not_ready")
    assert doc["lists"]["name"] not in [j["name"] for j in world.jobs()]
    assert world.sweeps(dry=False) == []


def test_f6_114_all_is_every_scenario_whatever_the_change_reaches(worlds: Any) -> None:
    """`all: true` is every scenario, whatever the changed files reach."""
    world = worlds(mutate=w.envelope(NONE))
    (made,) = world.mcp(("plan", {"kind": "compare", "all": True}))
    assert made.doc["not_ready"] is None or made.doc["not_ready"]["reason"] == "baseline_differs", made.doc["not_ready"]
    assert sorted(world.plan(made.doc["lists"]["name"])["covers"]) == sorted(EIGHT)


def test_f6_114_an_explicit_choice_can_leave_unknown_scenarios_out_and_says_so(worlds: Any) -> None:
    """An explicit `scenarios` can still leave out scenarios whose reach is not known, and then
    says of how many. Those it leaves out that were not seen are said with their dates."""
    world = worlds(mutate=w.envelope(SOME))
    (made,) = world.mcp(("plan", {"kind": "compare", "scenarios": ["refund-simple", "address-change"]}))
    doc = made.doc
    assert doc["result"] == "planned", doc["not_ready"]
    assert sorted(world.plan(doc["lists"]["name"])["covers"]) == ["address-change", "refund-simple"]
    assert s.sentences(doc["answer"]).count(
        "6 scenarios are left out, as asked. Whether the change reaches 1 of them is not known. 5 scenarios were not seen to reach "
        "this change, in 195 conversations recorded 2026-11-03 to 2026-11-15. Those runs may be of older code.") == 1


@pytest.mark.parametrize("smaller", [False, True], ids=["every scenario", "the smaller comparison"])
def test_f6_114_the_tool_the_chat_and_the_changes_page_cover_the_same(worlds: Any, smaller: bool) -> None:
    """F6.114: the `plan` tool, `/plan compare` and the Changes page's Run simulation give the
    same covers for one working tree: every scenario the baseline ran, which is four of the
    fixture's eight, or, where each is asked for the smaller comparison, the rule for which
    scenarios that one simulates, worked out on the same answer."""
    world = worlds(mutate=w.envelope(SOME))
    those = world.pc3()[1] if smaller else world.scenarios[:4]
    asked = {"all": False} if smaller else {}
    before, jobs = {plan["name"] for plan in world.plans()}, [j["name"] for j in world.jobs()]
    tool = smaller_plan(world) if smaller else default_plan(world)
    world.chat("/plan compare --reached" if smaller else "/plan compare")
    page = world.lab.as_dashboard("POST", f"/systems/{q(world.system)}/plans", world.lab.cookie(), {"kind": "compare", **asked},
                                  **{"Idempotency-Key": "f6p-run-simulation", "Origin": world.lab.origin, "X-Poisson-Client": "dashboard"})
    assert page.status == 201, page.text
    by = {plan["made_by"]: plan for plan in world.plans() if plan["name"] not in before}
    assert set(by) == {"mcp", "chat", "dashboard"}, f"plans were made by {sorted(by)}"
    for who, plan in by.items():
        assert sorted(plan["covers"]) == sorted(those), who
        assert plan["job"] is None and plan["not_ready"] is None, who
        # The four the baseline never ran are each named with that reason, whoever asked.
        fresh = [one["scenario"] for one in plan["leaves_out"] if one["outcome"] == "not_in_baseline"]
        assert smaller or sorted(fresh) == sorted(world.scenarios[4:]), who
    assert by["mcp"]["name"] == tool["lists"]["name"]
    assert [j["name"] for j in world.jobs()] == jobs
