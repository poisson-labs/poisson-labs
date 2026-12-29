"""What a person taking the lab's journeys reads on the pages, held on the stand-in API.

Each test here holds one thing a journey reads on a page, close to the page, so that a mistake
in it is caught without a journey's twenty minutes.
"""

from __future__ import annotations

import re

import pytest

import d_support as d
import api
from d_support import ROUTES, S, SWAP, SWAP_RUN, Dash, Standin

CLIENT = "claude-code"


# ---------------------------------------------------------------- a plan's maker, by its own name


def test_a_plan_a_named_program_made_reads_that_name_before_it_is_approved(dash: Dash, standin: Standin) -> None:
    """A plan made through the MCP server by a client that declared its name reads
    "<that name> · plan" on Runs and on the plan's own page, not a general word for it."""
    plan = d.planned(standin, made_by="mcp", made_by_name=CLIENT)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    assert d.text_of(d.part(page, "value", d.fact(page, "planned-by"))) == f"{CLIENT} · plan"
    page = dash.open(ROUTES["P3"], ready="P3")
    assert f"{CLIENT} · plan" in d.text_of(page.locator(f'[data-row="{plan["name"]}"]'))
    assert "Coding agent" not in d.main_text(page)


def test_a_run_started_from_a_named_programs_plan_reads_that_name_and_you_approved(dash: Dash, standin: Standin) -> None:
    """Once a person starts it, the change and its row read "<that name> · plan, you approved"."""
    for name in (SWAP, SWAP_RUN):
        d.everywhere(standin, name, lambda record: record.update(started=d.started("cli")) if "started" in record else None)
    d.everywhere(standin, SWAP, lambda record: record.update(made_by="mcp", made_by_name=CLIENT) if "made_by" in record else None)
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert d.text_of(d.part(page, "value", d.fact(page, "started-by"))) == f"{CLIENT} · plan, you approved"
    page = dash.open(d.change_route(SWAP) + "?tab=run", ready="P2")
    assert f"{CLIENT} · plan" in d.text_of(d.part(page, "stages"))
    page = dash.open(ROUTES["P1"], ready="P1")
    assert f"{CLIENT} · plan, you approved" in d.text_of(page.locator(f'[data-row="{SWAP}"]'))
    page = dash.open(ROUTES["P3"], ready="P3")
    assert f"{CLIENT} · plan, you approved" in d.text_of(page.locator(f'[data-row="{SWAP_RUN}"]'))


def test_a_plan_with_no_declared_name_still_reads_as_a_coding_agents(dash: Dash, standin: Standin) -> None:
    plan = d.planned(standin, made_by="mcp", made_by_name=None)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    shown = d.text_of(d.part(page, "value", d.fact(page, "planned-by")))
    assert re.search(r"(?<!You) · plan$", shown) and shown != " · plan", shown


# ---------------------------------------------------------------- the baseline's page shows the command it ran


def test_the_baselines_page_shows_the_command_its_sweep_ran(dash: Dash, standin: Standin) -> None:
    """The baseline's own answer carries the command its sweep ran; its page shows that command
    whole, with Copy, as every other result's page does. The server prints that sweep as a shell
    comment, a record that runs nothing when pasted, and Copy copies the comment as given."""
    ran = "# poisson-prove sweep --yes --name cs-agents-base-1 --json"
    standin.get(f"/systems/{S}/baseline").update(ran=ran)
    page = dash.open(ROUTES["P5"], ready="P5")
    row = d.part(page, "ran")
    assert row.count() == 1 and d.words(row.locator("code").inner_text()) == ran
    assert row.locator("button[data-copy]").get_attribute("data-copy") == ran


def test_a_baseline_whose_answer_holds_no_command_shows_none(dash: Dash, standin: Standin) -> None:
    standin.get(f"/systems/{S}/baseline").pop("ran", None)
    page = dash.open(ROUTES["P5"], ready="P5")
    assert d.part(page, "ran").count() == 0 and "undefined" not in d.main_text(page)


# ---------------------------------------------------------------- the path counts conversations


def test_the_path_counts_the_conversations_that_reached_a_part_as_conversations(dash: Dash, standin: Standin) -> None:
    """A scenario's path says how many conversations reached a part. A run is a batch of
    conversations, so the count is never worded as runs."""
    page = dash.open(ROUTES["P7"], ready="P7")
    path = d.text_of(d.part(page, "path"))
    assert re.search(r"\b\d+ of \d+ recorded conversations? reached it\b", path), path
    assert not re.search(r"\bruns? reached it\b", d.main_text(page))


# ---------------------------------------------------------------- a setup change's evidence


def test_a_setup_changes_evidence_reads_as_file_and_line_in_the_form_the_server_gives(dash: Dash, standin: Standin) -> None:
    """The local server gives a change's evidence as findings, each `{what, value, cited}` with
    `cited` a list of `file:line`. The sheet shows the first finding's sentence and every cited
    place, and never the word "undefined"."""
    standin.get(f"/systems/{S}/setup").update(behind=1)
    change = {"schema": "poisson.api.setup_change/1", "id": "chg_planted", "name": "chg_planted", "key": "scenarios", "alters": "meaning",
              "hunk": "@@ -1,1 +1,2 @@\n [[scenarios]]\n+id = \"added\"",
              "evidence": [{"what": "change", "value": "scenario `added` is in scenarios/added.toml:1 and is not in poisson.toml.",
                            "cited": ["scenarios/added.toml:1", "scenarios/added.toml:4"]},
                           {"what": "scenario", "value": "added", "cited": ["scenarios/added.toml:1"]}]}
    standin.lists[f"/systems/{S}/setup/changes"]["items"][:] = [change]
    page = dash.open(ROUTES["P10"], ready="P10")
    sheet = page.locator('[data-setup-change="chg_planted"]')
    text = d.text_of(sheet)
    assert "scenarios/added.toml:1" in text and "scenarios/added.toml:4" in text
    assert d.words(change["evidence"][0]["value"]) in text
    assert "undefined" not in text and "[object" not in text
    assert text.count("scenarios/added.toml:1") == 2, "a place cited twice is listed twice beside its sentence"


# ---------------------------------------------------------------- a scenario's page carries the lines of the change it names


LIMIT = "This run catches a change of 12.3 points or more at least 4 times in 5, and can miss a smaller one."
LINES = ["refund-simple resolved fell from 4 to 2 of 4.", LIMIT]


def moved(standin: Standin) -> None:
    """Every comparison's fixed lines hold a limit sentence, as the server words them."""
    standin.answer("POST", "/wording", 200, {"schema": "poisson.api.wording/1", "sentence": None, "worded_by": None, "checked": None, "lines": LINES})


def test_a_scenarios_page_shows_the_lines_of_the_change_its_badge_names(dash: Dash, standin: Standin) -> None:
    """Where a scenario's badge names a change's verdict word ("worse in #9"), the page shows that
    change's own fixed lines, as the server gives them. Something moved, so the limit is not among
    them: it is one link away, under "How sure" on that change's page."""
    moved(standin)
    page = dash.open(ROUTES["P7"], ready="P7")
    badge = d.text_of(d.part(page, "badge").first)
    assert re.search(r" in #\d+$", badge), f"the fixture's scenario is not moved by a change: {badge!r}"
    lines = d.part(page, "verdict-line")
    assert lines.count() == 1 and LINES[0] in d.text_of(lines) and LIMIT not in d.main_text(page)
    assert badge in d.text_of(lines), "the lines do not say which change they are of"
    assert d.part(page, "tool", lines).locator(f'a[href="/{S}/changes/{badge.rsplit("#", 1)[1]}"]').count() == 1, "no link to the change they are of"


def test_a_scenarios_page_words_no_limit_where_the_server_gives_no_lines(dash: Dash, standin: Standin) -> None:
    standin.answer("POST", "/wording", 200, {"schema": "poisson.api.wording/1", "sentence": None, "worded_by": None, "checked": None, "lines": None})
    page = dash.open(ROUTES["P7"], ready="P7")
    assert not d.LIMIT_SENTENCE.search(d.main_text(page))
    assert d.part(page, "verdict-line").count() == 0


@pytest.mark.parametrize("still", [False, True], ids=["another scenario moved", "none moved"])
def test_a_scenario_no_change_moved_shows_the_lines_of_the_change_its_badge_names(dash: Dash, standin: Standin, still: bool) -> None:
    """A scenario no change moved reads "no significant change in #N", N the newest change that
    was read and ran it. Those are a verdict's words, so that change's own fixed lines are shown
    with them, the limit among them, whether or not that change moved another scenario."""
    moved(standin)
    if still:
        d.everywhere(standin, SWAP, lambda doc: doc.update(verdict="no significant change"))
    steady = next(row["scenario"] for row in standin.lists[f"/comparisons/{SWAP}/rows"]["items"]
                  if row["scenario"] not in _moved_scenarios(standin))
    page = dash.open(f"/{S}/scenarios/{steady}", ready="P7")
    badge = d.text_of(d.part(page, "badge").first)
    assert re.fullmatch(r"no significant change in #\d+", badge), badge
    lines = d.part(page, "verdict-line")
    assert lines.count() == 1 and LINES[0] in d.text_of(lines) and LIMIT in d.text_of(lines) and badge in d.text_of(lines)


def _moved_scenarios(standin: Standin) -> set[str]:
    out: set[str] = set()
    for (method, path), (_, body) in standin.one.items():
        prove = body.get("prove") if isinstance(body, dict) and path.startswith("/comparisons/") else None
        for event in ((prove or {}).get("by_event") or {}).values():
            for cell in (event or {}).get("cells") or []:
                if cell.get("verdict") not in (None, "unchanged"):
                    out.add((cell.get("config") or {}).get("scenario"))
    return out


# ---------------------------------------------------------------- Runs, newest first


def test_runs_lists_the_newest_first_whatever_it_is(dash: Dash, standin: Standin) -> None:
    """Runs is in order of time, newest at the top: a plan just made, or a job just started, sits
    above every finished run, not under them."""
    plan = d.planned(standin)
    page = dash.open(ROUTES["P3"], ready="P3")
    rows = page.locator("main tr[data-row]")
    assert rows.first.get_attribute("data-row") == plan["name"]
    job = d.job_for(standin, d.planned(standin), "running")
    page = dash.open(ROUTES["P3"], ready="P3")
    assert page.locator("main tr[data-row]").first.get_attribute("data-row") == job["name"]
    times = page.locator("main tr[data-row] td:last-child time").evaluate_all("es => es.map((e) => e.getAttribute('datetime'))")
    assert times == sorted(times, reverse=True), "Runs is not newest first"


# ---------------------------------------------------------------- a run while it goes


def running_plan(standin: Standin, **progress: object) -> tuple[dict, dict]:
    plan = d.planned(standin, kind="baseline")
    job = d.job_for(standin, plan, "running", done=0)
    job["progress"].update(progress)
    return plan, job


def finished(standin: Standin, plan: dict, n: int) -> None:
    """The first `n` rows of the fixture's baseline, served as the conversations this run has finished."""
    rows = d.clone(standin.lists[f"/runs/{d.BASE}/rows"])
    rows["items"] = rows["items"][:n]
    standin.lists[f"/runs/{plan['name']}/rows"] = rows


def test_a_running_runs_cells_fill_in_as_its_conversations_finish(dash: Dash, standin: Standin) -> None:
    """While a run goes its page reads the conversations finished so far each time it asks for the
    job, and draws a cell for each: none at first, then those that have finished."""
    plan, job = running_plan(standin)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    assert d.state(page) == "running" and page.locator('[data-piece="filling"] [data-cell]').count() == 0
    page.clock.pause_at(standin.now.replace(second=30))
    finished(standin, plan, 3)
    job["progress"].update(episodes_done=3)
    dash.tick(3)
    assert d.state(page) == "running"
    cells = page.locator('[data-piece="filling"] [data-side] [data-cell]')
    assert cells.count() == 3, f"{cells.count()} cells after three conversations finished"
    finished(standin, plan, 5)
    dash.tick(3)
    assert page.locator('[data-piece="filling"] [data-side] [data-cell]').count() == 5


def test_a_running_runs_spend_follows_the_job_and_is_never_not_priced(dash: Dash, standin: Standin) -> None:
    """The spend beside the progress bar is the job's `spent_usd` as it goes. Before the job has a
    figure it says no spend is counted yet; it never reads "not priced"."""
    plan, job = running_plan(standin, spent_usd=None)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    progress = d.text_of(d.part(page, "progress"))
    assert "not priced" not in progress and "no spend counted yet" in progress, progress
    assert f"${plan['cap_usd']}" in progress
    page.clock.pause_at(standin.now.replace(second=30))
    job["progress"].update(spent_usd="0.35", episodes_done=2)
    dash.tick(3)
    progress = d.text_of(d.part(page, "progress"))
    assert "$0.35" in progress and "no spend counted yet" not in progress and "not priced" not in progress, progress
    assert "$0.35" in d.text_of(d.fact(page, "cost"))


# ---------------------------------------------------------------- a plan's page says its size, its sides and what it could catch


def sized(standin: Standin, kind: str, **fields: object) -> dict:
    covers = ["refund-simple", "refund-partial", "order-status"]
    plan = d.planned(standin, kind=kind, scenarios=None, covers=covers, leaves_out=[], episodes=93,
                     sweep={"schema": "poisson-prove.sweep/1", "verdict": "plan", "sentence": "93 rollouts of cs-agents: 3 cells x 31 replicates on local, $0",
                            "plan": {"rollouts": 93, "cells": 3, "replicates": 31}, "design_mde": {"mde": 0.5126, "flaggable": True}})
    plan.update(fields)
    return plan


def test_a_planned_baseline_gives_its_conversations_for_each_scenario_and_in_all(dash: Dash, standin: Standin) -> None:
    plan = sized(standin, "baseline")
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    shown = d.text_of(d.part(page, "value", d.fact(page, "conversations")))
    assert "93 conversations" in shown and "31 for each of 3 scenarios" in shown, shown
    assert "per side" not in shown


def test_a_planned_baselines_sheet_of_parts_is_what_it_will_touch(dash: Dash, standin: Standin) -> None:
    plan = sized(standin, "baseline")
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    text = d.main_text(page)
    assert "What it will touch" in text and "What it will simulate" not in text
    touch = text[text.index("What it will touch"):]
    for scenario in plan["covers"]:
        assert scenario in touch


def test_a_planned_comparison_gives_its_size_per_side_and_whose_conversations_they_are(dash: Dash, standin: Standin) -> None:
    """A comparison's size is per side, and when the plan pairs with the baseline it says they are
    the baseline's same conversations; when it does not, it does not say so."""
    plan = sized(standin, "compare", same_conversations=True)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    shown = d.text_of(d.part(page, "value", d.fact(page, "conversations")))
    assert "93 conversations per side" in shown and "31 for each of 3 scenarios" in shown, shown
    assert "the baseline's same conversations" in shown
    other = sized(standin, "compare", same_conversations=False)
    page = dash.open(d.run_route(other["name"]), ready="P4")
    assert "same conversations" not in d.main_text(page)


def test_what_a_plan_could_catch_is_proves_design_figure_worded_about(dash: Dash, standin: Standin) -> None:
    """What a plan could catch is Prove's own design figure, in points and worded "about": it is a
    figure for the whole run from before it runs. With none it reads not known, and Prove's line
    about rollouts and cells is not shown in its place."""
    plan = sized(standin, "compare")
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    shown = d.text_of(d.part(page, "value", d.fact(page, "catch")))
    assert shown == "a change of about 51.3 points", shown
    assert "rollouts" not in d.main_text(page)
    none = sized(standin, "compare")
    none["sweep"]["design_mde"] = None
    page = dash.open(d.run_route(none["name"]), ready="P4")
    assert d.text_of(d.part(page, "value", d.fact(page, "catch"))) == "not known before it runs"


def test_each_scenario_a_plan_leaves_out_says_how_the_change_reaches_it(dash: Dash, standin: Standin) -> None:
    """A scenario left out because recorded runs never saw the change reach it says so by name;
    one whose reach is unknown says that; one with no reach worked out says nothing."""
    left = [{"scenario": "address-change", "outcome": "not_seen"}, {"scenario": "greeting", "outcome": "unknown"},
            {"scenario": "refund-late", "outcome": None}]
    plan = sized(standin, "compare", leaves_out=left)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    text = d.text_of(d.part(page, "leaves-out"))
    assert "address-change not seen in recorded runs" in text and "greeting not known" in text
    assert "[object" not in text and "undefined" not in text
    assert not re.search(r"refund-late (not|unknown)", text)


# ---------------------------------------------------------------- a scenario whose newest run captured no steps


def capture_off_run(standin: Standin, scenario: str, name: str = f"{S}-smoke-7") -> dict:
    """A run of one scenario, newer than every other, that captured no steps."""
    runs = standin.lists[f"/systems/{S}/runs"]["items"]
    run = d.clone(next(r for r in runs if r["role"] == "smoke"))
    run.update(name=name, id="run_standin0000000000000captureoff", created_at="2026-11-16T11:30:00Z", captured={"steps": False, "text": False}, episodes=1)
    runs.insert(0, run)
    standin.put(f"/runs/{name}", run)
    rows = d.clone(standin.lists[f"/runs/{d.BASE}/rows"])
    rows["items"] = [r for r in rows["items"] if r["scenario"] == scenario][:1]
    standin.lists[f"/runs/{name}/rows"] = rows
    standin.put(f"/runs/{name}/where", {"schema": "poisson.api.where/1", "captured": False, "setting": "[capture] instrument",
                                        "where": None, "steps": None, "ran": None})
    return run


def test_a_scenario_whose_newest_run_captured_no_steps_reads_unknown_with_the_setting(dash: Dash, standin: Standin) -> None:
    """The path a scenario takes is read from its runs' captured steps. When the newest run that
    simulated it captured none, the path reads "Unknown", names that run and the setting that
    turns capture on, and draws no part and no count."""
    run = capture_off_run(standin, d.SCENARIO)
    page = dash.open(ROUTES["P7"], ready="P7")
    path = d.part(page, "path")
    assert path.get_attribute("data-state") == "unknown"
    text = d.text_of(path)
    assert text.startswith("Unknown") and "[capture] instrument" in text and run["name"] in text
    assert not re.search(r"\b0\b", text) and "reached it" not in text
    assert path.locator("[data-path-part]").count() == 0
    assert "not captured" in d.text_of(d.fact(page, "steps"))


def test_a_newer_run_of_another_scenario_leaves_this_scenarios_path_as_it_was(dash: Dash, standin: Standin) -> None:
    capture_off_run(standin, "order-status")
    page = dash.open(ROUTES["P7"], ready="P7")
    path = d.part(page, "path")
    assert path.get_attribute("data-state") != "unknown" and path.locator("[data-path-part]").count() >= 1


def test_the_unknown_path_names_the_setting_the_server_gives(dash: Dash, standin: Standin) -> None:
    """Where a change's own run captured no steps, the setting named is the one the server gives
    for that run."""
    page = dash.open(ROUTES["P7"] + "?change=9", ready="P7")
    text = d.text_of(d.part(page, "path"))
    assert text.startswith("Unknown") and "[capture] instrument" in text and "[capture] steps" not in text


# ---------------------------------------------------------------- Run baseline says the baseline's size and cost


def baseline_template(standin: Standin) -> dict:
    return next(e["json"] for e in standin.posts if e["status"] == 201 and e["json"]["kind"] == "baseline")


def test_with_no_baseline_run_baseline_says_the_baselines_size_and_cost(dash: Dash, standin: Standin) -> None:
    """With no baseline, Changes says beside Run baseline what the baseline would be: its
    conversations and its estimate, as a plan previewed gives them, and that the plan comes first.
    The preview files no plan."""
    d.no_baseline(standin)
    would = baseline_template(standin)
    plans = [p["name"] for p in standin.lists[f"/systems/{S}/plans"]["items"]]
    page = dash.open(ROUTES["P1"], ready="P1")
    assert d.state(page) == "no-baseline"
    size = d.text_of(d.part(page, "plan-size"))
    assert f"{would['episodes']} conversations" in size and f"about ${would['estimate_usd']}" in size, size
    assert size.endswith("You see the plan first.")
    asked = [c for c in standin.calls("O20") if (c.body or {}).get("preview") is True]
    assert len(asked) == 1 and asked[0].body == {"kind": "baseline", "preview": True}
    assert [p["name"] for p in standin.lists[f"/systems/{S}/plans"]["items"]] == plans, "the preview filed a plan"


def test_run_baseline_still_makes_the_plan_and_opens_it(dash: Dash, standin: Standin) -> None:
    d.no_baseline(standin)
    page = dash.open(ROUTES["P1"], ready="P1")
    page.get_by_role("button", name="Run baseline", exact=True).click()
    page.wait_for_function("() => (document.querySelector('main[data-page]') || {dataset: {}}).dataset.page === 'P4'")
    made = [c for c in standin.calls("O20") if c.status == 201]
    assert len(made) == 1 and made[0].body == {"kind": "baseline"}


def test_where_the_baseline_cannot_be_previewed_the_page_names_the_scenarios_and_no_figure(dash: Dash, standin: Standin) -> None:
    """A preview that is refused, or holds no size, leaves the line saying how many scenarios the
    baseline simulates and that the plan comes first: no figure is made up for it."""
    d.no_baseline(standin)
    refused = api.error(503, "unavailable", "tool_failed", "This could not be read.")
    standin.answer("POST", f"/systems/{S}/plans", refused[0], lambda seen: refused[1] if (seen.body or {}).get("preview") else None)
    page = dash.open(ROUTES["P1"], ready="P1")
    size = d.text_of(d.part(page, "plan-size"))
    assert re.fullmatch(r"\d+ scenarios? of the set\. You see the plan first\.", size), size
    assert "$" not in size and "conversations" not in size


# ---------------------------------------------------------------- nothing in the transcript is marked up


def test_the_transcript_holds_no_emphasis_link_or_heading_of_the_pages_own(dash: Dash, standin: Standin) -> None:
    """A conversation's text is set as text. So that anything marked up inside the transcript can
    only have come from the text, the page puts no emphasis, link, image or heading of its own
    there: the outcome under it is a `code`, as every other id on the page."""
    page = dash.open(ROUTES["P8"], ready="P8")
    box = d.part(page, "transcript")
    page.wait_for_function("() => { const t = document.querySelector('[data-piece=\"transcript\"]'); return !!t && t.dataset.state === 'text'; }")
    assert box.locator("script, img, iframe, object, embed, b, i, strong, em, a, u, h1, h2, h3").count() == 0
    assert "outcome" in d.text_of(box)
