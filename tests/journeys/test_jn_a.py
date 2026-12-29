"""Journey A, first run: JN.10 to JN.24 (A.1 to A.15), and JN.58 for A.12's comparison.

Each test reads what its step saw on the one run of journey A (conftest.py). A test marked `waits`
reads a step whose product is not built yet; it says which build, and what that build must make.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

import jn_checks as c

pytestmark = pytest.mark.journey_a


@pytest.fixture(scope="module")
def a(journeys):
    return journeys.a()


def verdict_words(a) -> list[str]:
    words = a.seen["A.6"]["verdict_words"]
    assert words, "the installed lab gave no verdict words"
    return words


# --- A.1 ---------------------------------------------------------------------------------------------------


def test_jn_10_a1_the_first_screen_says_what_poisson_does_and_starts_the_server(a):
    seen = a.at("A.1")
    assert c.WHAT_IT_DOES in seen["screen"], f"the first screen has no sentence saying what Poisson does:\n{seen['screen'][-3000:]}"
    started = c.SERVER_STARTED.search(seen["screen"])
    assert started, f"the first screen does not say it started the local server:\n{seen['screen'][-3000:]}"
    assert seen["health"] and seen["health"] is True, "the server the first screen started does not answer GET /health"


def test_jn_10_a1_the_banner_names_the_lab_and_its_tools(a):
    seen = a.at("A.1")
    assert f"poisson labs  {seen['version']}" in seen["screen"], "the banner does not name the lab and its version"
    assert "▄██▄" in seen["screen"], "the fish is not on the first screen"


def test_jn_10_a1_nothing_in_journey_a_signs_in_or_shows_a_paid_line_on_a_reserved_call(a):
    """A.1's must-not-find, here or at any later step: no sign-in anywhere, and no paid line but the
    change's printable memo and the team's shared setup, which are shown while their calls are
    reserved. "Poisson Cloud" is named only beside one of those two."""
    texts = [a.every_screen(), *[str(v.get("text") or "") for v in a.views]]
    found = [(at, word) for at, text in enumerate(texts) for word in c.LOGIN_WORDS if word in text.lower()]
    assert found == [], f"journey A shows a sign-in: {found}"
    assert "Poisson Cloud" not in a.every_screen(), "the chat names Poisson Cloud"
    paid = c.reserved_paid(a.views, history=False)
    assert paid == [], f"journey A shows a paid line on a reserved call: {paid}"
    named = [v.get("tag") for v in a.views if "Poisson Cloud" in str(v.get("text") or "")
             and not (v.get("pieces") or {}).get("paid-line")]
    assert named == [], f"Poisson Cloud is named on a page with no paid line: {named}"


def test_jn_10_a1_changes_shows_no_history_paid_line(a):
    shown = [tag for tag, line in c.paid_lines(a.views) if c.HISTORY_PAID in line]
    assert shown == [], f"the history's paid line is shown on {shown}"


# --- A.2 ---------------------------------------------------------------------------------------------------


def test_jn_11_a2_the_download_size_is_named_before_the_question(a):
    seen = a.at("A.2")
    assert seen["asked"], f"the model step asked nothing with Ollama answering and the model not pulled:\n{seen['before'][-2500:]}"
    before = seen["before"]
    question = before.rfind("[y/N]")
    size = re.search(r"a ([0-9.]+) GB download", before)
    assert size and size.start() < question, f"the download's size is not named before the question:\n{before[-2500:]}"


def test_jn_11_a2_n_goes_on_and_help_lists_the_commands(a):
    seen = a.at("A.2")
    assert seen["pulls"] == [], f"a download was asked for without a y: {seen['pulls']}"
    help_text = seen.get("help") or ""
    for command in ("/verdict", "/where", "/plan", "/model", "/help", "/exit"):
        assert command in help_text, f"/help after `n` does not list {command}:\n{help_text[-2500:]}"


def test_jn_11_a2_with_the_model_server_absent_a_y_starts_no_download_and_no_server(a):
    seen = a.at("A.2-y")
    asked = [line for line in seen["ollama_asked"] if not line.startswith(("--version", "-v"))]
    assert asked == [], f"the lab ran Ollama itself: {asked}"
    assert not seen["model_port_answers"], "a model server answers where Ollama is looked for, and none was started by the test"
    pulled = [f for f in seen["files"] if "/.ollama/" in f]
    assert pulled == [], f"a model download was written: {pulled}"


# --- A.3 ---------------------------------------------------------------------------------------------------


def test_jn_12_a3_the_keys_step_names_found_and_missing_keys_and_that_the_demo_needs_none(a):
    seen = a.at("A.3")
    assert seen["shown"], "the first run shows no keys step"
    section = seen["section"]
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        assert name in section, f"the keys step does not name {name}:\n{section[-2500:]}"
    assert "missing" in section and "demo" in section, f"the keys step does not say what is missing and that the demo needs none:\n{section[-2500:]}"


def test_jn_12_a3_no_key_value_and_no_marker_on_the_first_run_screen(a):
    screen = a.at("A.1")["screen"] + a.at("A.3").get("after", "")
    assert c.markers_in(screen) == [], "a planted key marker is on the first run's screen"


# --- A.4 ---------------------------------------------------------------------------------------------------


def test_jn_13_a4_the_demo_choice_says_airline_recorded_replies_no_key_zero_dollars(a):
    seen = a.at("A.4")
    line = [x for x in seen["choice"].splitlines() if x.strip().startswith("1 Use the demo repo")]
    assert line, f"the repo step offers no `1 Use the demo repo`:\n{seen['choice']}"
    assert "airline support system with recorded model replies" in line[0] and "no key" in line[0] and "$0" in line[0], line[0]


def test_jn_13_a4_one_lays_the_demo_and_names_its_folder(a):
    seen = a.at("A.4")
    assert seen["folder"] in seen["after"].replace("\n            ", " "), f"`1` does not print the demo's folder {seen['folder']}:\n{seen['after'][-2000:]}"
    assert seen["record"] and seen["record"]["demo"] == seen["system"], "the folder laid is not the demo's"


def test_jn_13_a4_nothing_is_written_outside_the_demo_folder_and_the_labs_home(a):
    seen = a.at("A.4")
    # the lab's home: its own folder and the chat's state folder beside it
    homes = (str(Path(a.m.home) / ".poisson") + "/", str(Path(a.m.home) / ".local" / "state" / "poisson-labs") + "/")
    outside = [f for f in seen["written"] if not (f.startswith(seen["folder"] + "/") or f.startswith(homes))]
    assert outside == [], f"`1` wrote outside the demo's folder and the lab's home: {outside}"


# --- A.5 ---------------------------------------------------------------------------------------------------


def test_jn_14_a5_the_review_shows_the_four_decisions_each_with_a_file_line_that_exists(a):
    seen = a.at("A.5")
    review = seen["after"]
    cited = re.findall(r"([\w./-]+\.\w+):(\d+)", review)
    assert len(cited) >= 4, f"the setup review after `1` shows no four decisions with their file and line:\n{review[-3000:]}"
    folder = Path(a.at("A.4")["folder"])
    for file, line in cited:
        path = folder / file
        assert path.is_file() and int(line) <= len(path.read_text(encoding="utf-8").splitlines()), f"{file}:{line} is not in the demo copy"


def test_jn_14_a5_the_review_holds_no_confirm_marker_and_asks_nothing_of_the_demos_file(a):
    seen = a.at("A.5")
    assert "# confirm" not in seen["after"], "the demo's review shows a `# confirm` marker"
    assert "[a/s]" not in seen["after"] and "accept this block" not in seen["after"], "the demo's file, shipped accepted, is asked about"


# --- A.6 ---------------------------------------------------------------------------------------------------


def test_jn_15_a6_the_first_run_plans_one_conversation_and_answers_with_its_resolved_count(a):
    assert "A.6" not in a.detours, a.detours.get("A.6")
    seen = a.at("A.6")
    plan = seen["plan"]
    screen = seen["before_y"]
    assert "learn" in screen.lower(), f"the plan has no learn note:\n{screen[-2000:]}"
    assert re.search(r"\b1 conversation\b(?!s)", screen), f"the plan does not say 1 conversation:\n{screen[-2000:]}"
    assert "recorded" in screen, f"the plan does not say the replies are recorded:\n{screen[-2000:]}"
    successes = seen["sweep"]["outcomes"]["successes"]
    total = seen["sweep"]["plan"]["rollouts"]
    assert f"{successes} of {total}" in seen["after_y"], f"the answer does not give Prove's resolved count {successes} of {total}"
    del plan


def test_jn_15_a6_the_plan_shows_its_estimate_and_its_cap(a):
    seen = a.at("A.6")
    plan = seen["plan"]
    assert f"${plan['estimate_usd']}" in seen["before_y"] or f"${c.Decimal(plan['estimate_usd'])}" in seen["before_y"], \
        f"the plan does not show its estimate {plan['estimate_usd']}"
    assert f"${plan['cap_usd']}" in seen["before_y"], f"the plan does not show its cap {plan['cap_usd']}"
    assert plan["episodes"] == 1, f"the plan is for {plan['episodes']} conversations, not one"


def test_jn_15_a6_one_running_line_is_redrawn_in_place(a):
    seen = a.at("A.6")
    rows = [(at, row) for window in seen["samples"] for at, row in enumerate(window) if row.lstrip().startswith("running")]
    assert rows, "no running line was on screen while the run went"
    assert len({at for at, _ in rows}) == 1, "the running line moved instead of being redrawn in place"


def test_jn_15_a6_no_job_before_the_y_and_no_verdict_word_for_one_conversation(a):
    seen = a.at("A.6")
    assert seen["jobs_before_y"] == 0, f"{seen['jobs_before_y']} jobs existed before the `y`"
    words = verdict_words(a)
    assert c.verdict_lines(seen["after_y"], words) == [], f"one conversation's answer shows a verdict word:\n{seen['after_y'][-2000:]}"


# --- A.7 ---------------------------------------------------------------------------------------------------


def test_jn_16_a7_the_chat_opens_the_dashboard_on_changes_and_prints_the_same_address(a):
    seen = a.at("A.7")
    assert len(seen["opened"]) == 1, f"the chat opened the browser {len(seen['opened'])} times"
    opened = urlsplit(seen["opened"][0])
    assert "code" in parse_qs(opened.query), "the browser was not opened through a one-time code"
    assert seen["view"]["page"] == "P1", f"the dashboard opened on {seen['view']['page']}, not Changes"
    assert seen["view"]["path"].split("?")[0] in seen["chat"], "the chat does not print the address it opened"


def test_jn_16_a7_changes_with_no_baseline_reads_none_yet_and_known_after_a_baseline(a):
    view = a.at("A.7")["view"]
    assert view["page"] == "P1" and view["state"] == "no-baseline", f"the dashboard is on {view['page']} {view['state']}"
    facts = view["facts"]
    assert "none yet" in facts.get("baseline", ""), facts
    assert "known after a baseline" in facts.get("smallest-change", ""), facts
    assert "No baseline yet" in view["text"], view["text"][:2000]
    assert view["primary"] == "Run baseline", view["primary"]


def test_jn_16_a7_run_baseline_shows_the_baselines_size_and_cost_as_its_plan_gives_them(a):
    view = a.at("A.7")["view"]
    plan = a.at("A.8")["plan"]
    size = " ".join((view.get("pieces") or {}).get("plan-size") or [])
    assert f"{plan['episodes']} conversations" in size, f"beside Run baseline: {size!r}; the plan is {plan['episodes']} conversations"
    assert f"${plan['estimate_usd']}" in size or f"${float(plan['estimate_usd']):g}" in size, f"beside Run baseline: {size!r}"


def test_jn_16_a7_the_landing_page_is_not_the_map_and_the_chats_link_holds_no_code(a):
    seen = a.at("A.7")
    assert seen["view"]["page"] != "P9", "the first run lands on the system map"
    links = re.findall(r"http://\S+", seen["chat"])
    assert all("code=" not in link for link in links), f"the chat printed a one-time code: {links}"


# --- A.8 ---------------------------------------------------------------------------------------------------


def test_jn_17_a8_run_baseline_shows_a_planned_baseline_and_starts_nothing(a):
    seen = a.at("A.8")
    view, plan = seen["view"], seen["plan"]
    assert view["page"] == "P4" and view["state"] == "planned", f"Run baseline opened {view['page']} {view['state']}"
    assert plan["kind"] == "baseline"
    assert f"${plan['estimate_usd']}" in view["facts"].get("estimate", "") and f"${plan['cap_usd']}" in view["facts"].get("estimate", ""), \
        view["facts"]
    assert "Nothing has run and nothing has been spent." in view["text"]
    ran = " ".join(view["pieces"].get("ran") or [])
    assert "The command behind it" in ran and plan["sweep"]["plan"] and "poisson-prove" in ran, ran
    assert seen["jobs_after"] == seen["jobs_before"], "Run baseline started a job"


def test_jn_17_a8_the_planned_baseline_gives_conversations_per_scenario_and_what_it_will_touch(a):
    seen = a.at("A.8")
    view, plan = seen["view"], seen["plan"]
    per = plan["episodes"] // len(plan["covers"])
    assert f"{per} " in view["facts"].get("conversations", "") and f"{plan['episodes']}" in view["facts"].get("conversations", ""), \
        view["facts"].get("conversations")
    text = view["text"]
    assert "What it will touch" in text, "the planned baseline has no \"What it will touch\""
    touch = text[text.index("What it will touch"):]
    for scenario in plan["covers"]:
        assert scenario in touch, f"\"What it will touch\" does not name {scenario}"


# --- A.9 ---------------------------------------------------------------------------------------------------


def test_jn_18_a9_start_runs_the_baseline_with_progress_and_spend_against_the_cap(a):
    seen = a.at("A.9")
    running = [v for v in seen["views"] if v.get("state") == "running"]
    assert running, "the baseline's page never read running"
    progress = [p for v in running for p in (v.get("pieces") or {}).get("progress") or []]
    assert any(re.search(r"\d+ of \d+ conversations", p) for p in progress), progress[:3]
    assert any(f"${seen['job']['progress']['cap_usd']}" in p for p in progress), f"no spend against the cap: {progress[:3]}"


def test_jn_18_a9_the_spend_is_counted_and_the_runs_tab_shows_its_dot(a):
    seen = a.at("A.9")
    running = [v for v in seen["views"] if v.get("state") == "running"]
    progress = [p for v in running for p in (v.get("pieces") or {}).get("progress") or []]
    assert all("not priced" not in p for p in progress), f"the spend is not counted: {progress[:2]}"
    assert any((v.get("tabs") or {}).get("runs", {}).get("dot") for v in running), "the Runs tab shows no dot while the run goes"
    cells = [v for v in running if any(cell.get("side") for cell in v.get("cells") or [])]
    assert cells, "no cell filled in while the run went"


def test_jn_18_a9_then_at_the_same_address_the_baselines_resolved_count_and_a_receipt(a):
    seen = a.at("A.9")
    final = seen["final"]
    assert final["page"] == "P5" and final["path"].split("?")[0] == seen["address"].split("?")[0], (final["page"], final["path"])
    sweep = seen["sweep"]
    successes, total = sweep["outcomes"]["successes"], sweep["plan"]["rollouts"]
    assert f"{successes} of {total} conversations resolved" in final["text"], f"P5 does not give Prove's {successes} of {total}"
    assert len(final["pieces"].get("receipt") or []) == 1, "P5 has no one-line receipt"


def test_jn_18_a9_no_per_scenario_limit_no_chance_words_and_one_job(a):
    seen = a.at("A.9")
    text = seen["final"]["text"]
    assert not c.ANY_LIMIT.search(text), "the baseline's page shows a limit"
    assert "by chance" not in text.lower() and "chance" not in text.lower(), "the baseline's page speaks of chance"
    assert len([j for j in seen["jobs"] if j["kind"] == "baseline"]) == 1, "Start made more than one baseline job"


# --- A.10 ------------------------------------------------------------------------------------------------


def test_jn_19_a10_changes_shows_a_baseline_and_the_working_tree_not_measured_edited_by_the_demo(a):
    seen = a.at("A.10")
    view = seen["view"]
    assert view["page"] == "P1" and view["state"] == "nothing-measured", (view["page"], view["state"])
    edited = seen["system"]["demo"]["edited"]
    assert edited and edited["file"] in view["text"], f"the demo's changed file is not on Changes: {edited}"
    assert "not measured" in view["text"] and "edited by the demo" in view["text"]
    reach = seen["reach"]
    reached = [v for v in c.find(reach, "scenarios")]
    assert re.search(r"reaches \d+ of \d+", view["text"]), "Changes does not say how many scenarios the change reaches"
    assert view["primary"] == "Run simulation", view["primary"]
    del reached


def test_jn_19_a10_the_chat_says_the_demo_made_the_edit(a):
    seen = a.at("A.10")
    edited = seen["system"]["demo"]["edited"]
    assert "The demo has now made one edit for you to measure" in seen["chat"] and edited["file"] in seen["chat"], seen["chat"][-2000:]


def test_jn_19_a10_no_commit_by_the_lab_and_no_change_before_the_baseline(a):
    assert a.at("A.10")["tree"]["commits"] == a.at("A.4")["tree"]["commits"], "the lab made a commit"
    for step in ("A.4", "A.5", "A.7"):
        assert a.at(step)["tree"]["status"] == "", f"the demo's change was in the tree at {step}, before the baseline"


# --- A.11 ------------------------------------------------------------------------------------------------


def test_jn_20_a11_run_simulation_plans_a_comparison_of_the_working_tree_and_starts_nothing(a):
    seen = a.at("A.11")
    view, plan = seen["view"], seen["plan"]
    assert view["page"] == "P4" and view["state"] == "planned"
    assert plan["kind"] == "compare" and (plan["arm"] or {}).get("kind") == "working_tree", plan["arm"]
    assert plan["does"]["against"] == a.at("A.9")["job"]["result"]["name"], "the comparison is not against the baseline"
    assert f"${plan['estimate_usd']}" in view["facts"].get("estimate", "") and f"${plan['cap_usd']}" in view["facts"].get("estimate", "")
    assert seen["jobs_after"] == seen["jobs_before"], "Run simulation started a job"
    assert not c.LIMIT.search(view["text"]), "the planned comparison shows a limit"


def test_jn_20_a11_the_plan_covers_every_scenario_and_says_which_were_not_seen_in_how_many_and_when(a):
    seen = a.at("A.11")
    view, plan = seen["view"], seen["plan"]
    assert plan["leaves_out"] == [] and "left out" not in view["text"], "the comparison leaves a scenario out"
    ran = a.at("A.9")["sweep"]["plan"]
    assert (len(plan["covers"]), plan["episodes"]) == (ran["cells"], ran["rollouts"]), "the comparison is not of everything the baseline ran"
    assert plan["not_seen"] and plan["not_seen"]["scenarios"], "every scenario was seen to reach the change, so the step checks nothing"
    assert set(plan["not_seen"]["scenarios"]) < set(plan["covers"])
    assert plan["not_seen"]["conversations"] == plan["episodes"] // len(plan["covers"]) * len(plan["not_seen"]["scenarios"]), plan["not_seen"]
    said = c.not_seen_line(plan)
    assert " ".join(view["text"].split()).count(said) == 1, f"the page does not say {said!r}:\n{view['text'][:3000]}"
    for scenario in plan["covers"]:
        assert scenario in view["text"]


def test_jn_20_a11_the_plan_gives_per_side_counts_same_conversations_and_about(a):
    seen = a.at("A.11")
    view, plan = seen["view"], seen["plan"]
    text = view["text"]
    assert "per side" in text and "same conversations" in text, "no per side counts, or not said to be the baseline's same conversations"
    assert re.search(r"\babout\b", view["facts"].get("catch", "")), f"what it could catch is not worded about: {view['facts'].get('catch')}"
    assert "[object Object]" not in text, "something of the plan is drawn as [object Object]"


# --- A.12 ------------------------------------------------------------------------------------------------


def test_jn_21_a12_start_runs_then_the_same_address_shows_the_change_worse_as_prove_said(a):
    seen = a.at("A.12")
    assert any(v.get("state") == "running" for v in seen["views"]), "the comparison's page never read running"
    final, diff = seen["final"], seen["diff"]
    assert final["page"] == "P2" and final["path"].split("?")[0] == seen["address"].split("?")[0]
    assert diff["verdict"] == "worse", f"Prove's verdict on the demo's change is {diff['verdict']}"
    assert final["pieces"].get("badge", [None])[0] == diff["verdict"], final["pieces"].get("badge")
    assert diff["sentence"] in final["text"], "the verdict line is not Prove's own sentence"


def test_jn_21_a12_the_verdict_line_gives_the_before_and_after_counts_and_the_limit(a):
    seen = a.at("A.12")
    final, diff = seen["final"], seen["diff"]
    limit = c.LIMIT.search(final["text"])
    assert limit and limit.group(1) == c.limit_of(diff), f"the limit on the page is {limit and limit.group(1)}, diff/1's is {c.limit_of(diff)}"
    gate = c.GATE.search(final["text"])
    replicates, threshold = c.gate_of(diff)
    assert gate and gate.group(2) == replicates and gate.group(3) == threshold, f"the power-gate line is {gate and gate.group(0)}"
    worse = re.search(r"(\w+): resolved fell from (\d+) of (\d+) to (\d+) of (\d+)", final["text"])
    assert worse, "the page gives no before and after counts"
    rows = seen["pairs"]
    scenario = worse.group(1)
    before = sum(1 for r in rows if r["scenario"] == scenario and r["before"]["outcome"] == "resolved")
    after = sum(1 for r in rows if r["scenario"] == scenario and r["after"]["outcome"] == "resolved")
    assert (int(worse.group(2)), int(worse.group(4))) == (before, after), f"the counts are not the comparison's rows: {before} to {after}"


def test_jn_21_a12_the_change_says_how_many_scenarios_ran_and_who_started_it(a):
    seen = a.at("A.12")
    final = seen["final"]
    plan, tested = a.at("A.11")["plan"], seen["comparison"]["tested"]
    assert tested["not_run"] == [] and tested["conversations"] == plan["episodes"], tested
    each, text = plan["episodes"] // len(plan["covers"]), " ".join(final["text"].split())
    assert f"The same {plan['episodes']} conversations before and after: {len(plan['covers'])} scenarios, {each} each." in text, text[:3000]
    assert "were not run" not in text and not [one for one in plan["covers"] if f"{one} was not run" in text], "the page says a scenario was not run"
    assert final["facts"].get("started-by", "").endswith("You · Start"), final["facts"].get("started-by")
    assert "Where it lands in the system" in final["text"]


# --- A.13 ------------------------------------------------------------------------------------------------


def test_jn_22_a13_see_where_it_fails_opens_the_worse_scenarios_funnel_with_trace_counts(a):
    seen = a.at("A.13")
    view = seen["view"]
    failed = [x for x in seen["calls"] if x["path"].startswith("/comparisons/") and "/where" in x["path"] and x["status"] != 200]
    assert not failed, f"the funnel's call was refused: {[(x['path'], x['status'], (x['body'] or {}).get('reason')) for x in failed]}"
    steps = view.get("steps") or []
    assert steps, "no funnel is drawn"
    assert any("ended here" in s["text"] for s in steps), "no step of the funnel says ended here"
    assert "cannot say" in view["text"], "the funnel does not say what Trace cannot say"
    where = next(x for x in seen["calls"] if "/where" in x["path"])
    counted = {str(v) for v in c.find(where["body"], "reached")}
    for step in steps:
        shown = re.match(r"\d+", step["reached"] or "")
        assert shown is None or shown.group() in counted, f"the funnel's {step['reached']} is not in Trace's document"


# --- A.14 ------------------------------------------------------------------------------------------------


def test_jn_23_a14_a_cell_that_did_not_resolve_opens_the_conversation_side_by_side(a):
    seen = a.at("A.14")
    view = seen["view"]
    assert view["page"] == "P8", view["page"]
    assert seen["scenario"] is None or seen["scenario"] in view["title"], f"the conversation is not of {seen['scenario']}: {view['title']}"
    assert "/arm-" in view["path"] or "-arm-" in view["path"], f"the cell opened the baseline's conversation, not the change's: {view['path']}"
    assert re.search(r"seed \d+", view["title"]), view["title"]
    assert "not resolved" in view["text"]
    assert "They part here" in view["text"], "the two conversations are not set side by side with where they part"


def test_jn_23_a14_the_transcript_is_read_from_this_disk_and_never_set_as_markup(a):
    """The transcript's text, shown with the sentence that it is read from this disk, and none of it
    set as markup. Until the text is shown there is nothing to hold the markup rule against: the
    elements counted are the page's own around the transcript."""
    seen = a.at("A.14")
    assert "this text is read from your own disk and does not leave this machine" in seen["view"]["text"]
    assert seen["markup_elements"] == 0, f"{seen['markup_elements']} elements of markup inside the transcript"


def test_jn_23_a14_with_a_stand_in_wording_model_its_sentence_is_marked_model_worded(a):
    """The model-worded sentence and its mark are held on the change's page.
    The lab words a comparison's verdict with a model and nothing else, so a conversation's page
    has no worded sentence to mark; the repeat sets the stand-in model and opens the change."""
    seen = a.at("A.14-model")
    assert seen["view"]["page"] == "P2", seen["view"]["page"]
    pieces = seen["view"].get("pieces") or {}
    worded = pieces.get("worded") or []
    assert worded and worded[0] == c.m.WORDED, f"the stand-in model's sentence is not on the change's page; the chat said:\n{seen['chat'][-1500:]}"
    by = " ".join(pieces.get("worded-by") or [])
    assert "worded by" in by and c.m.MODEL_TAG in by, f"the model-worded sentence carries no mark naming its model: {by!r}"


# --- A.15 ------------------------------------------------------------------------------------------------


def test_jn_24_a15_the_timeline_puts_the_baseline_above_this_change_and_types_its_errors(a):
    seen = a.at("A.15")
    assert seen["sides"], f"no waterfall on the Timeline tab:\n{seen['view']['text'][-1500:]}"
    first_after = seen["sides"].index("after") if "after" in seen["sides"] else None
    first_before = seen["sides"].index("before") if "before" in seen["sides"] else None
    # Before is drawn above After whichever of the two was opened, as the Transcript has them left and right.
    assert first_after is not None and first_before is not None and first_before < first_after, seen["sides"][:10]
    for error in seen["errors"]:
        assert error["type"], f"an error's bar does not show its type: {error}"
        assert not error["message"] or not error["bar"], f"an error's message is drawn from the timings: {error}"


# --- across A (JN.58 for A.12) -------------------------------------------------------------------------------


def test_jn_58_a12_seeds_match_the_arm_is_the_working_tree_and_its_commit_is_dirty(a):
    seen = a.at("A.12")
    diff, comparison, rows = seen["diff"], seen["comparison"], seen["pairs"]
    assert diff["seed_identity_match"] is True, diff["seed_identity_match"]
    assert rows, "the comparison has no rows"
    assert {row["scenario"] for row in rows} == set(a.at("A.11")["plan"]["covers"])
    for row in rows:
        assert row["after"] is not None, f"a conversation has no change side: {row}"
        assert row.get("seed") is not None and row["before"], f"a change-side conversation has no baseline seed: {row}"
    assert (comparison.get("arm") or {}).get("kind") == "working_tree", comparison.get("arm")
    assert comparison["runs"]["after"]["commit"]["dirty"] is True, comparison["runs"]["after"]["commit"]
