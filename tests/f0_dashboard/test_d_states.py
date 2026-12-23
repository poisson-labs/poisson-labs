"""D.35 to D.40: the states."""

from __future__ import annotations

import re
from typing import Any, Callable

import pytest

import d_support as d
from d_support import BASE, ROUTES, S, SHOWS, SWAP, SWAP_RUN, WORSE, Dash, Standin

NOT_HERE_ARM = "This kind of comparison runs from a later version of the lab."
P10_NOT_KNOWN = "Poisson cannot yet check poisson.toml against this repo in this version."
VERSIONS = "this dashboard and this server are different versions"

#: The calls the top bar and the footer make on every page. A page's own calls are the others.
SHARED = ("O1", "O2", "O4", "O6", "O7", "O25")


def moved(standin: Standin, name: str, scenario: str, word: str = "worse") -> None:
    """Make a change one that moved a scenario: Prove's own verdict word on that scenario's
    cell, as the words layer reads it. The change's own verdict is left as it was."""
    def change(body: dict, seen: Any) -> None:
        # Prove gives every cell a word: the scenario's cell of each event is given this one.
        for panel in body["prove"]["by_event"].values():
            for cell in panel["cells"]:
                if cell["config"]["scenario"] == scenario:
                    cell["verdict"] = word

    standin.alter("GET", f"/comparisons/{name}", change)


def all_resolved(standin: Standin, scenario: str | None = None) -> None:
    """Every conversation of the model swap's run (of one scenario, or of all) resolved."""
    for row in d.rows_of(standin, SWAP_RUN):
        if scenario in (None, row["scenario"]):
            row.update(outcome="resolved", ended_at="confirm", error_type=None)
            d.row_doc(standin, SWAP_RUN, row).update(outcome="resolved", ended_at="confirm", error_type=None)
    for item in standin.lists[f"/comparisons/{SWAP}/rows"]["items"]:
        if scenario in (None, item["scenario"]) and item["after"]:
            item["after"].update(outcome="resolved", ended_at="confirm")


# ---------------------------------------------------------------- D.35: each page's own states

def p1_nothing(s: Standin) -> str:
    d.no_systems(s)
    return ROUTES["P1"]


def p1_no_baseline(s: Standin) -> str:
    d.no_baseline(s)
    return ROUTES["P1"]


def p1_nothing_measured(s: Standin) -> str:
    d.no_comparisons(s)
    return ROUTES["P1"]


def p2_part(s: Standin) -> str:
    s.alter("GET", f"/comparisons/{SWAP}", lambda body, seen: body["tested"].update(scenarios=2, not_run=["order-status", "address-change"]))
    s.alter("GET", f"/comparisons/{SWAP}/rows", lambda body, seen: body.update(
        items=[i for i in body["items"] if i["scenario"] in ("refund-simple", "refund-partial")]))
    return d.change_route(SWAP)


def p2_trade(s: Standin) -> str:
    s.alter("GET", f"/comparisons/{WORSE}", lambda body, seen: body.update(verdict="trade", sentence="Planted: one scenario got worse and the cost fell."))
    return d.change_route(WORSE)


def p2_capped(s: Standin) -> str:
    s.alter("GET", f"/comparisons/{SWAP}", lambda body, seen: body.update(verdict=None, sentence=None, stopped="cap", prove=None))
    d.set_wording(s, SWAP, lines=None, sentence=None)
    return d.change_route(SWAP)


def p3_no_runs(s: Standin) -> str:
    d.no_baseline(s)
    for path in (f"/systems/{S}/runs", f"/systems/{S}/plans", "/jobs"):
        s.lists[path]["items"].clear()
    return ROUTES["P3"]


def p4_planned(s: Standin) -> str:
    return d.run_route(d.planned(s)["name"])


def p4_no_key(s: Standin) -> str:
    plan = d.planned(s, ready=False, not_ready={"reason": "key_missing", "sentence": "Planted: CS_AGENTS_MODEL_KEY is not set where poisson up was started."})
    plan["keys"] = [{"name": "CS_AGENTS_MODEL_KEY", "needed_for": "model", "found": False, "where": None}]
    return d.run_route(plan["name"])


def p4_arm_not_here(s: Standin) -> str:
    plan = d.planned(s, ready=False, arm={"kind": "ref", "ref": "main", "model": None},
                     not_ready={"reason": "arm_not_here", "sentence": NOT_HERE_ARM})
    return d.run_route(plan["name"])


def p4_job(status: str, **fields: Any) -> Callable[[Standin], str]:
    def setup(s: Standin) -> str:
        log = [f"planted log line {n}" for n in range(1, 26)] if status == "failed" else ["Queued."]
        return d.run_route(d.job_for(s, d.planned(s), status, log=log, **fields)["name"])
    return setup


def p4_expired(s: Standin) -> str:
    return d.run_route(d.planned(s, created_at="2026-11-15T09:00:00Z", expires_at="2026-11-16T09:00:00Z")["name"])


def p5_before(s: Standin) -> str:
    d.no_comparisons(s)
    return ROUTES["P5"]


def p5_planned(s: Standin) -> str:
    return d.run_route(d.planned(s, "baseline")["name"])


def p5_running(s: Standin) -> str:
    return d.run_route(d.job_for(s, d.planned(s, "baseline"), "running")["name"])


def p7_worse(s: Standin) -> str:
    moved(s, SWAP, d.SCENARIO)
    return ROUTES["P7"]


def p7_none_failing(s: Standin) -> str:
    all_resolved(s, d.SCENARIO)
    return ROUTES["P7"]


def p8_no_text(s: Standin) -> str:
    d.everywhere(s, SWAP_RUN, lambda record: record["captured"].update(text=False) if "captured" in record else None)
    d.everywhere(s, BASE, lambda record: record["captured"].update(text=False) if "captured" in record else None)
    # O40 answers 200 for a row whose text was not captured, as the server does at contract 1.2.
    s.answer("GET", r"/runs/[^/]+/rows/[^/]+/content", 200, {"schema": "poisson.api.content/1", "captured": False, "items": [],
                                                           "setting": "[capture] content"})
    return ROUTES["P8"]


def p8_none_failed(s: Standin) -> str:
    all_resolved(s)
    return d.conversation_route(seed=102)


def p10_up_to_date(s: Standin) -> str:
    s.lists[f"/systems/{S}/setup/changes"]["items"].clear()
    s.get(f"/systems/{S}/setup").update(behind=0, checked_at="2026-11-16T11:56:00Z")
    d.everywhere(s, S, lambda record: record.update(setup_behind=0) if "setup_behind" in record else None)
    return ROUTES["P10"]


def p10_invalid(s: Standin) -> str:
    s.get(f"/systems/{S}/setup")["problems"] = [{"line": 23, "key": "outcomes.failure", "sentence": "Planted: no rule gives the outcome wrong_refunds."}]
    return ROUTES["P10"]


def p10_no_file(s: Standin) -> str:
    s.answer("GET", f"/systems/{S}/setup", 404, {"schema": "poisson.api.error/1", "error": "not_found", "reason": "no_setup",
                                                 "sentence": "There is no poisson.toml in this folder.", "next": "poisson setup"})
    d.everywhere(s, S, lambda record: record.update(state=None, problem="no_setup") if "setup_behind" in record else None)
    return ROUTES["P10"]


def p10_unreadable(s: Standin) -> str:
    s.fail("GET", f"/systems/{S}/setup", 503, "setup_unreadable")
    return ROUTES["P10"]


def p11_two(s: Standin) -> str:
    d.second_system(s)
    return ROUTES["P11"]


def p11_unreadable(s: Standin) -> str:
    d.second_system(s, "cs-ghost", state=None, problem="folder_missing")
    return ROUTES["P11"]


def p11_nothing(s: Standin) -> str:
    d.no_systems(s)
    return ROUTES["P11"]


def p12_nothing(s: Standin) -> str:
    d.no_systems(s)
    return ROUTES["P12"]


def at(address: str) -> Callable[[Standin], str]:
    return lambda s: address


def p2_not_read(s: Standin) -> str:
    """The comparison the server does not read, as a server that sends no sentence of its own
    answers it: the page then says its own words. The server now sends a sentence for Prove's
    `diff/2`, which the page shows as given (D.19)."""
    def no_sentence(record: dict) -> None:
        if record.get("not_read"):
            record["not_read"] = {k: v for k, v in record["not_read"].items() if k != "sentence"}

    d.everywhere(s, d.NOT_READ, no_sentence)
    return d.change_route(d.NOT_READ)


#: (page, the state's name, how the stand-in is set, `data-page`, `data-state`, words the page
#: shows in that state, its primary action or None where it has none).
STATES: list[tuple] = [
    ("P1", "nothing set up", p1_nothing, "P1", "nothing-set-up",
     ["Nothing set up in this folder. Poisson reads results from this folder, and there are none."], "Copy poisson"),
    ("P1", "set up, no baseline", p1_no_baseline, "P1", "no-baseline", ["No baseline yet.", "Every later change is measured against it."], "Run baseline"),
    ("P1", "a baseline, nothing measured", p1_nothing_measured, "P1", "nothing-measured",
     ["not measured", "No simulation has run on this change."], "Run simulation"),
    ("P1", "changes measured", at(ROUTES["P1"]), "P1", "measured", ["last 10"], "Run simulation"),
    ("P2", "worse", at(d.change_route(WORSE)), "P2", "read", ["worse"], "See where it fails"),
    ("P2", "part of the set run", p2_part, "P2", "read", ["2 scenarios were not run", "not run"], "See where it fails"),
    ("P2", "trade", p2_trade, "P2", "read", ["trade"], "See where it fails"),
    ("P2", "too small to tell", at(d.change_route(d.TOO_SMALL)), "P2", "read", ["too small to tell"], "Plan a larger run"),
    ("P2", "no significant change", at(d.change_route(d.NO_CHANGE) + "?stats=1"), "P2", "read", ["no significant change", "This run could not have seen a change smaller than"], None),
    ("P2", "stopped by the cap", p2_capped, "P2", "capped", ["cap"], "Plan the rest"),
    ("P2", "not read", p2_not_read, "P2", "not-read", ["This result needs a newer version of the lab."], None),
    ("P2", "no change at this address", at(d.change_route(d.GONE)), "P2", "not-here", ["This change is not on this machine."], "See the changes that are here"),
    ("P3", "runs", at(ROUTES["P3"]), "P3", "runs", ["A run is one batch of simulated conversations."], "Run simulation"),
    ("P3", "no runs", p3_no_runs, "P3", "no-runs", [], None),
    ("P4", "planned", p4_planned, "P4", "planned", ["Nothing has run and nothing has been spent."], "Start"),
    ("P4", "not ready, a missing key", p4_no_key, "P4", "not-ready",
     ["CS_AGENTS_MODEL_KEY", "Planted: CS_AGENTS_MODEL_KEY is not set where poisson up was started."], "Start"),
    ("P4", "not ready, an arm not in this version", p4_arm_not_here, "P4", "not-ready", [NOT_HERE_ARM], "Start"),
    ("P4", "running", p4_job("running"), "P4", "running", [], None),
    ("P4", "queued", p4_job("queued"), "P4", "queued", [], None),
    ("P4", "expired", p4_expired, "P4", "expired", ["expired"], None),
    ("P4", "stopped by the cap", p4_job("stopped", stop_reason="cap"), "P4", "capped", ["cap"], None),
    ("P4", "stopped by a person", p4_job("stopped", stop_reason="person"), "P4", "stopped", ["stopped"], None),
    ("P4", "failed", p4_job("failed"), "P4", "failed", ["planted log line 25", "planted log line 6"], None),
    ("P4", "no plan at this address", at(f"/{S}/runs/{S}-compare-999"), "P4", "not-here", ["No plan with this name on this machine."], "See the runs that are here"),
    ("P5", "after a comparison", at(ROUTES["P5"]), "P5", "after-comparison", ["This is what every change is measured against."], "Back to changes"),
    ("P5", "before a comparison", p5_before, "P5", "before-comparison", ["This is what every change is measured against."], "Back to changes"),
    ("P5", "planned", p5_planned, "P4", "planned", ["Nothing has run and nothing has been spent."], "Start"),
    ("P5", "running", p5_running, "P4", "running", [], None),
    ("P6", "scenarios", at(ROUTES["P6"]), "P6", "scenarios", ["A scenario is one kind of customer request."], None),
    ("P7", "worse in the latest change", p7_worse, "P7", "shown", ["worse in #12"], "Open a failing conversation"),
    ("P7", "none failing", p7_none_failing, "P7", "shown", [], None),
    ("P7", "steps not captured", at(ROUTES["P7"] + "?change=9"), "P7", "shown", ["Unknown"], None),
    ("P7", "not in the scenario set", at(f"/{S}/scenarios/no-such-scenario"), "P7", "not-here", ["not in the scenario set"], "Open Scenarios"),
    ("P8", "text captured", at(ROUTES["P8"]), "P8", "shown", ["this text is read from your own disk and does not leave this machine"], "Next failing conversation"),
    ("P8", "text not captured", p8_no_text, "P8", "shown", ["greet", "find_order"], "Next failing conversation"),
    ("P8", "none failed", p8_none_failed, "P8", "shown", [], None),
    ("P8", "no conversation at this address", at(d.conversation_route(seed=999)), "P8", "not-here",
     ["This run has no conversation with that seed on this machine"], "Open its run"),
    ("P10", "up to date", p10_up_to_date, "P10", "up-to-date", ["poisson.toml is up to date with this repo."], None),
    ("P10", "not known", at(ROUTES["P10"]), "P10", "not-known", [P10_NOT_KNOWN], None),
    ("P10", "does not validate", p10_invalid, "P10", "invalid", ["23", "outcomes.failure", "Planted: no rule gives the outcome wrong_refunds."], None),
    ("P10", "no poisson.toml", p10_no_file, "P10", "no-file", ["poisson.toml"], None),
    ("P10", "unreadable", p10_unreadable, "P10", "unreadable", ["poisson doctor"], None),
    ("P11", "two systems", p11_two, "P11", "systems", ["cs-returns"], None),
    ("P11", "one system", at(ROUTES["P11"]), "P11", "systems", [S], None),
    ("P11", "one unreadable", p11_unreadable, "P11", "systems", ["cs-ghost"], None),
    ("P11", "nothing set up", p11_nothing, "P11", "nothing-set-up", [], None),
    ("P12", "signed out", at(ROUTES["P12"]), "P12", "signed-out", ["Signing in sends nothing from this machine"], "Open the Poisson Cloud page"),
    ("P12", "nothing set up", p12_nothing, "P12", "nothing-set-up", ["Signing in sends nothing from this machine"], "Open the Poisson Cloud page"),
]


@pytest.mark.parametrize("setup,shown,state,says,action", [c[2:] for c in STATES], ids=[f"{c[0]}-{c[1]}".replace(" ", "-").replace(",", "") for c in STATES])
def test_d_35_each_state_is_reachable_and_shows_its_words_and_action(
        dash: Dash, standin: Standin, setup: Callable, shown: str, state: str, says: list[str], action: str | None) -> None:
    """D.35: each state of the table above is reached, shows its words, and has its primary
    action. A state with no named action has at most one primary action."""
    page = dash.open(setup(standin), ready=shown)
    assert d.page_id(page) == shown and d.state(page) == state
    text = d.main_text(page)
    for words in says:
        assert words in text, f"the state does not say {words!r}"
    one = d.primary(page)
    if action is None:
        assert one.count() <= 1
    else:
        assert one.count() == 1 and d.text_of(one) == action, f"the primary action is {one.all_inner_texts()}"
    assert d.text_of(d.part(page, "title")), "the state has no title"


@pytest.mark.scene("behind")
def test_d_35_setup_behind_shows_each_change_and_its_two_actions(dash: Dash, standin: Standin) -> None:
    """D.35: Setup, behind: the badge says how many, each proposed change has what it changes,
    its evidence, Accept and Skip, and being behind is said never to block."""
    changes = standin.lists[f"/systems/{S}/setup/changes"]["items"]
    page = dash.open(ROUTES["P10"], ready="P10")
    assert d.state(page) == "behind" and "2 behind" in d.text_of(d.part(page, "badge").first)
    for change in changes:
        sheet = page.locator(f'[data-setup-change="{change["id"]}"]')
        assert sheet.count() == 1
        evidence = change["evidence"][0]
        assert f'{evidence["file"]}:{evidence["line"]}' in d.text_of(sheet)
        assert "changes the map" in d.text_of(sheet) if change["alters"] == "graph" else "changes what your results mean" in d.text_of(sheet)
        assert sheet.get_by_role("button", name="Accept", exact=True).count() == 1 and sheet.get_by_role("button", name="Skip", exact=True).count() == 1
    assert d.part(page, "decisions").count() == 1


def test_d_35_a_change_that_is_worse_is_orange_and_one_that_trades_is_split(dash: Dash, standin: Standin) -> None:
    """D.35: the badge of a change that is worse has the worse tone; a trade's has the trade
    tone; stopped by the cap has no verdict word at all."""
    page = dash.open(d.change_route(WORSE) + "?stats=1", ready="P2")     # the verdict's sheet is inside "How sure"
    assert d.part(page, "badge", d.part(page, "verdict-line")).get_attribute("data-tone") == "worse"
    page = dash.open(p2_trade(standin) + "?stats=1", ready="P2")
    assert d.part(page, "badge", d.part(page, "verdict-line")).get_attribute("data-tone") == "trade"
    page = dash.open(p2_capped(standin), ready="P2")
    words = [d.words(t) for t in d.part(page, "badge").all_inner_texts()]
    assert not [w for w in words if w in ("safer", "worse", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")]


def test_d_35_a_plan_that_is_not_ready_cannot_be_started(dash: Dash, standin: Standin) -> None:
    """D.35: on a plan that is not ready, Start is disabled, and pressing it sends nothing."""
    page = dash.open(p4_no_key(standin), ready="P4")
    start = page.get_by_role("button", name="Start", exact=True)
    assert start.is_disabled()
    start.dispatch_event("click")
    standin.settle()
    assert standin.calls("O24") == []


def test_d_35_a_failed_run_shows_its_last_20_log_lines(dash: Dash, standin: Standin) -> None:
    """D.35: a failed run shows the last 20 lines of its log, and no earlier one."""
    page = dash.open(p4_job("failed")(standin), ready="P4")
    text = d.main_text(page)
    for n in range(6, 26):
        assert re.search(rf"planted log line {n}\b", text)
    assert not re.search(r"planted log line [1-5]\b", text)


def test_d_35_a_running_run_shows_its_progress_from_the_job(dash: Dash, standin: Standin) -> None:
    """D.35: a running run shows conversations done of the total and spend against the cap, as
    the job gives them, and Stop as a quiet button."""
    job = d.job_for(standin, d.planned(standin), "running", done=7)
    page = dash.open(d.run_route(job["name"]), ready="P4")
    text = d.main_text(page)
    assert re.search(rf"\b7 of {job['progress']['episodes_total']}\b", text)
    assert f"${job['progress']['spent_usd']}" in text and f"${job['progress']['cap_usd']}" in text
    stop = page.get_by_role("button", name="Stop", exact=True)
    assert stop.count() == 1 and stop.get_attribute("data-primary") is None


def test_d_35_a_scenario_with_none_failing_says_so_and_draws_no_funnel(dash: Dash, standin: Standin) -> None:
    """D.35: a scenario none of whose conversations failed says so and has no funnel."""
    page = dash.open(p7_none_failing(standin), ready="P7")
    sheet = d.part(page, "funnel-sheet")
    assert sheet.get_attribute("data-state") == "none-failing" and d.part(page, "funnel").count() == 0
    assert d.primary(page).count() == 0 or d.primary(page).is_disabled()


def test_d_35_a_scenarios_badge_is_the_cells_own_word_or_steady(dash: Dash, standin: Standin) -> None:
    """D.35: a scenario no change moved reads "no significant change" and the number of the newest
    change that was read. One a change moved reads that
    scenario's own word from Prove's cell and the change's number, whatever the change's own
    verdict is."""
    # `address-change` is the scenario no change of the fixture moved: Prove's word for each of its cells is `unchanged`.
    page = dash.open(f"/{S}/scenarios/address-change", ready="P7")
    assert re.fullmatch(r"no significant change in #\d+", d.text_of(d.part(page, "badge").first))
    assert d.comparison(standin, SWAP)["verdict"] == "higher"
    page = dash.open(p7_worse(standin), ready="P7")
    badge = d.part(page, "badge").first
    assert d.text_of(badge) == "worse in #12" and badge.get_attribute("data-tone") == "worse"


def test_d_35_a_conversation_without_text_shows_its_steps_and_asks_for_none(dash: Dash, standin: Standin) -> None:
    """D.35: where text was not captured, the Transcript shows steps, tool names and outcomes,
    and no text is asked for."""
    page = dash.open(p8_no_text(standin), ready="P8")
    transcript = d.part(page, "transcript")
    assert transcript.get_attribute("data-state") == "no-text"
    row = d.row_doc(standin, SWAP_RUN, d.row_of(standin))
    for step in row["steps"]:
        assert step["name"] in d.text_of(transcript)
    assert d.part(page, "content").count() == 0
    assert "PCT-" not in d.main_text(page)


def test_d_35_a_system_that_cannot_be_read_is_listed_with_its_problem(dash: Dash, standin: Standin) -> None:
    """D.35: on Systems, a system whose folder cannot be read is a row that says so, and the
    other system is still listed."""
    page = dash.open(p11_unreadable(standin), ready="P11")
    assert page.locator(f'[data-row="{S}"]').count() == 1
    ghost = page.locator('[data-row="cs-ghost"]')
    assert ghost.count() == 1 and re.search(r"could not be read|not readable|unreadable|missing", d.text_of(ghost))


# ---------------------------------------------------------------- D.36: loading and error

@pytest.mark.parametrize("page_id", list(ROUTES))
def test_d_36_loading_shows_no_number(dash: Dash, standin: Standin, page_id: str) -> None:
    """D.36: while a page reads, it shows its title and "Reading", and no number; it shows its
    page when the answers come."""
    hold = standin.hold("GET")
    page = dash.open(ROUTES[page_id], ready=False)
    page.wait_for_selector('main[data-page][data-state="loading"]')
    assert "Reading" in d.text_of(d.part(page, "reading"))
    rest = page.evaluate("""() => { const copy = document.querySelector('main').cloneNode(true);
        copy.querySelectorAll('[data-piece="title"], [data-piece="breadcrumb"], [data-piece="reading"]').forEach(e => e.remove());
        document.body.appendChild(copy); const t = copy.innerText; copy.remove(); return t; }""")
    assert d.numbers_in(rest) == [], f"a number is shown while loading: {rest!r}"
    assert page.locator("main [data-row], main [data-cell]").count() == 0
    hold.release()
    dash.ready(SHOWS[page_id])
    assert d.state(page) not in ("loading", "error")


@pytest.mark.parametrize("page_id", [p for p in ROUTES if p != "P12"])
def test_d_36_error_names_what_could_not_be_read_and_gives_doctor(dash: Dash, standin: Standin, page_id: str) -> None:
    """D.36: when a page's own calls fail, it says what could not be read, lists each path or
    call it tried, and gives `poisson doctor` to copy. It shows no data."""
    def refuse(seen: Any) -> dict:
        return {"schema": "poisson.api.error/1", "error": "unavailable", "reason": "tool_failed", "sentence": "Planted: the tool failed.", "next": None}

    shared = "|".join(["/health", "/contract", "/doctor", "/systems", f"/systems/{S}", "/jobs"])
    standin.answer("GET", rf"^(?!(?:{shared})$).*$", 503, refuse)
    if page_id == "P11":
        standin.answer("GET", "/systems", 503, refuse)
    page = dash.open(ROUTES[page_id], ready=False)
    page.wait_for_selector('main[data-page][data-state="error"], main[data-page][data-state="unreadable"]')
    standin.settle()
    assert "could not read" in d.text_of(d.part(page, "badge").first)
    tried = [d.words(t) for t in d.part(page, "tried").locator("li, tr, [data-tried]").all_inner_texts()]
    assert tried and all(tried), "the page lists nothing it tried"
    failed = {r.path for r in standin.calls() if r.status == 503}
    assert failed and any(path in line for path in failed for line in tried), f"none of {sorted(failed)[:4]} is named in {tried}"
    doctor = page.locator("main button[data-copy]", has_text="poisson doctor")
    assert doctor.count() >= 1
    doctor.first.click()
    page.wait_for_function("() => window.__copied.length > 0")
    assert dash.copied()[-1] == "poisson doctor"
    assert page.locator("main [data-row], main [data-cell]").count() == 0


def test_d_36_a_server_of_another_major_version_is_the_error_state(dash: Dash, standin: Standin) -> None:
    """D.36: a backend whose contract's major is not 1 gives the error state, saying the
    dashboard and the server are different versions, with `poisson doctor`."""
    standin.alter("GET", "/contract", lambda body, seen: body.update(contract="2.0"))
    page = dash.open(ROUTES["P1"], ready=False)
    page.wait_for_selector('main[data-page][data-state="error"]')
    assert VERSIONS in d.main_text(page) and "poisson doctor" in d.main_text(page)
    assert page.locator("main [data-row]").count() == 0
    assert len(standin.calls("O2")) == 1, "the contract is checked once per load"


def test_d_36_the_contract_is_checked_once_per_load(dash: Dash, standin: Standin) -> None:
    """D.36: `GET /contract` is asked once per load, however many pages are opened in it."""
    page = dash.open(ROUTES["P1"], ready="P1")
    page.locator('[data-tab="runs"]').click()
    dash.ready("P3")
    page.locator('[data-tab="scenarios"]').click()
    dash.ready("P6")
    assert len(standin.calls("O2")) == 1


# ---------------------------------------------------------------- D.37: the server stopped

def stopped_page(dash: Dash, standin: Standin, address: str, shown: str) -> Any:
    page = dash.open(address, ready=shown)
    page.clock.pause_at(standin.now.replace(second=20))
    for _ in range(3):                    # let the liveness check that the jump fired reach the stand-in
        page.evaluate("() => 0")
        standin.settle()
    return page


def stop_and_wait(dash: Dash, standin: Standin, page: Any) -> None:
    standin.stop()
    dash.tick(10)
    d.part(page, "stopped-bar").wait_for(timeout=3000)


def test_d_37_the_bar_appears_within_ten_seconds_and_nothing_is_cleared(dash: Dash, standin: Standin) -> None:
    """D.37: with the server stopped, the bar appears within 10 seconds, with
    `role="status"`, "Not live", the time the page last heard and `poisson up`; everything the
    page showed is still there, faded."""
    page = stopped_page(dash, standin, ROUTES["P1"], "P1")
    before = d.main_text(page)
    rows = page.locator("main [data-row]").count()
    assert d.part(page, "stopped-bar").count() == 0 and "local" in d.text_of(d.part(page, "local"))
    stop_and_wait(dash, standin, page)
    bar = d.part(page, "stopped-bar")
    assert bar.get_attribute("role") == "status"
    text = d.text_of(bar)
    assert "Not live" in text and "poisson up" in text and re.search(r"\b12:00\b", text), text
    assert d.main_text(page) == before and page.locator("main [data-row]").count() == rows, "the page cleared what it had read"
    assert "not live" in d.text_of(d.part(page, "local"))
    for faded in (d.main(page), d.part(page, "tabs"), d.part(page, "footer")):
        assert abs(d.opacity(faded) - 0.6) < 0.02
    for full in (bar, d.part(page, "topbar")):
        assert d.opacity(full) == 1


def test_d_37_one_refused_connection_on_a_call_puts_the_page_in_the_state_at_once(dash: Dash, standin: Standin) -> None:
    """D.37: the page checks at once when a call fails; it does not wait for the next 5
    seconds."""
    page = stopped_page(dash, standin, ROUTES["P1"], "P1")
    standin.stop()
    page.locator('[data-tab="runs"]').click()
    dash.tick(2)
    d.part(page, "stopped-bar").wait_for(timeout=3000)


@pytest.mark.parametrize("which", ["a-plan", "setup-behind", "changes"])
def test_d_37_nothing_that_needs_the_server_can_be_pressed(dash: Dash, standin: Standin, which: str, request: pytest.FixtureRequest) -> None:
    """D.37: with the server stopped, every button that is not a Copy button is disabled; a
    click on a tab, a row, a chip, Start or Accept changes nothing and sends nothing; every
    link carries the title saying why."""
    if which == "setup-behind":
        behind = d.Standin(d.dashboard_folder(), "behind")
        standin.lists[f"/systems/{S}/setup/changes"] = behind.lists[f"/systems/{S}/setup/changes"]
        standin.one[("GET", f"/systems/{S}/setup")] = behind.one[("GET", f"/systems/{S}/setup")]
    address, shown = {"a-plan": (None, "P4"), "setup-behind": (ROUTES["P10"], "P10"), "changes": (ROUTES["P1"], "P1")}[which]
    address = address or d.run_route(d.planned(standin)["name"])
    page = stopped_page(dash, standin, address, shown)
    stop_and_wait(dash, standin, page)
    buttons = page.locator("button:not([data-copy])")
    assert buttons.count() >= 1 or which == "changes"
    assert buttons.evaluate_all("bs => bs.filter(b => !b.disabled).map(b => b.textContent.trim())") == []
    links = page.locator('a:not([href^="mailto:"])')
    assert links.count() >= 6
    assert links.evaluate_all("(as, title) => as.filter(a => a.getAttribute('title') !== title).map(a => a.textContent.trim())",
                              d.STOPPED_TITLE) == []
    url, text, asked, seen = page.url, d.main_text(page), len(dash.asked), standin.mark()
    targets = [page.locator('[data-tab="runs"]'), page.locator('[data-piece="system-name"]'), page.locator("main [data-chip]").first,
               page.locator("main [data-row]").first, page.locator("main a").first, page.locator("footer a").first,
               page.get_by_role("button", name="Start", exact=True), page.get_by_role("button", name="Accept", exact=True).first,
               page.get_by_role("button", name="Run simulation"), d.primary(page)]
    pressed = 0
    for target in targets:
        if target.count():
            target.first.dispatch_event("click")
            target.first.click(force=True, timeout=2000, no_wait_after=True)
            pressed += 2
    assert pressed >= 6
    page.wait_for_timeout(150)
    assert page.url == url and d.main_text(page) == text and d.part(page, "stopped-bar").count() == 1
    assert [u for u in dash.asked[asked:] if not u.endswith("/api/v1/health")] == [], "a click sent something"
    assert standin.requests[seen:] == []


def test_d_37_copy_still_works_and_the_email_link_stays_live(dash: Dash, standin: Standin) -> None:
    """D.37: with the server stopped, a Copy button still copies, the bar's own Copy gives
    `poisson up`, and "Ask for access" and "Open the Poisson Cloud page", which need no server,
    stay live links with no stopped title."""
    page = stopped_page(dash, standin, ROUTES["P12"], "P12")
    stop_and_wait(dash, standin, page)
    bar = d.part(page, "stopped-bar")
    bar.locator("button[data-copy]").click()
    page.wait_for_function("() => window.__copied.length > 0")
    assert dash.copied() == ["poisson up"]
    cloud = d.primary(page)
    assert cloud.get_attribute("href") == d.CLOUD_PAGE
    assert cloud.get_attribute("title") != d.STOPPED_TITLE and cloud.get_attribute("aria-disabled") != "true"
    assert d.style(cloud, "pointer-events") != "none" and d.style(cloud, "cursor") != "not-allowed"
    mail = page.locator('main a[href^="mailto:"]')
    assert mail.get_attribute("href").startswith("mailto:work@poissonlabs.ai")
    assert mail.get_attribute("title") != d.STOPPED_TITLE and mail.get_attribute("aria-disabled") != "true"
    assert d.style(mail, "pointer-events") != "none" and d.style(mail, "cursor") != "not-allowed"
    assert mail.evaluate("a => a.tabIndex") >= 0


# ---------------------------------------------------------------- D.38: the server back

def test_d_38_the_page_recovers_by_itself(dash: Dash, standin: Standin) -> None:
    """D.38: when the server answers again, the page reads its calls again, the bar goes, the
    controls return and one line says it is back live, with no reload and no new link."""
    plan = d.planned(standin)
    page = stopped_page(dash, standin, d.run_route(plan["name"]), "P4")
    page.evaluate("() => { window.__same_load = true; }")
    stop_and_wait(dash, standin, page)
    assert page.get_by_role("button", name="Start", exact=True).is_disabled()
    plan["cap_usd"] = "41.50"                                 # changed while the server was down
    mark = standin.mark()
    standin.start()
    dash.tick(6)
    d.part(page, "back-live").wait_for(timeout=3000)
    assert d.part(page, "stopped-bar").count() == 0
    assert d.part(page, "back-live").count() == 1 and "back live" in d.text_of(d.part(page, "back-live")).lower()
    assert page.evaluate("() => window.__same_load === true"), "the page was loaded again"
    assert d.path_of(page) == d.run_route(plan["name"]) and "code=" not in page.url
    assert {"O1", "O22"} <= {r.call for r in standin.calls(since=mark)}, "the page did not read its calls again"
    assert "$41.50" in d.main_text(page), "the page shows what it read before the stop"
    assert page.get_by_role("button", name="Start", exact=True).is_enabled()
    assert d.opacity(d.main(page)) == 1 and "local" in d.text_of(d.part(page, "local")) and "not live" not in d.text_of(d.part(page, "local"))
    assert page.locator(f'a[title="{d.STOPPED_TITLE}"]').count() == 0
    page.locator('[data-tab="runs"]').click()
    dash.ready("P3")


def test_d_38_when_the_session_has_ended_the_bar_says_the_link_has_expired(dash: Dash, standin: Standin) -> None:
    """D.38: when the server is back and answers 401, the bar says the link has expired and
    gives `poisson up`; the controls stay off."""
    page = stopped_page(dash, standin, ROUTES["P1"], "P1")
    stop_and_wait(dash, standin, page)
    standin.end_sessions()
    standin.start()
    dash.tick(6)
    page.wait_for_function("() => /expired/i.test((document.querySelector('[data-piece=\"stopped-bar\"]') || {}).textContent || '')", timeout=3000)
    text = d.text_of(d.part(page, "stopped-bar"))
    assert "expired" in text and "poisson up" in text
    assert d.part(page, "back-live").count() == 0
    assert page.locator("button:not([data-copy]):not([disabled])").count() == 0


# ---------------------------------------------------------------- D.39

def test_d_39_a_job_seen_running_is_read_again_after_the_stop(dash: Dash, standin: Standin) -> None:
    """D.39: a job the page saw `running` before the stop is shown, after it, with the state
    the server then gives; it is not assumed to be running still."""
    job = d.job_for(standin, d.planned(standin), "running")
    page = stopped_page(dash, standin, d.run_route(job["name"]), "P4")
    assert d.state(page) == "running"
    stop_and_wait(dash, standin, page)
    assert d.state(page) == "running", "the page changed what it showed while it could not ask"
    job.update(status="stopped", stop_reason="person", ended_at="2026-11-16T12:00:25Z")
    standin.start()
    dash.tick(6)
    page.wait_for_function("() => document.querySelector('main').dataset.state === 'stopped'", timeout=3000)
    assert page.locator("[data-running-dot]").count() == 0
    assert page.get_by_role("button", name="Stop", exact=True).count() == 0


# ---------------------------------------------------------------- D.40

def test_d_40_setup_that_is_not_known_says_so_and_offers_nothing(dash: Dash, standin: Standin) -> None:
    """D.40: P10 with `behind: null` says "not known" and why, shows no count on its tab, shows
    the four decisions, and has no Accept and no Skip."""
    assert standin.get(f"/systems/{S}/setup")["behind"] is None
    page = dash.open(ROUTES["P10"], ready="P10")
    assert d.state(page) == "not-known"
    text = d.main_text(page)
    assert "not known" in text and P10_NOT_KNOWN in text
    assert "up to date" not in text and not re.search(r"\b0 behind\b", text)
    assert page.locator('[data-tab="setup"] [data-tab-count]').count() == 0
    assert page.get_by_role("button", name="Accept").count() == 0 and page.get_by_role("button", name="Skip").count() == 0
    decisions = d.part(page, "decisions")
    assert decisions.count() == 1
    parsed = standin.get(f"/systems/{S}/setup")["parsed"]
    shown = d.text_of(decisions)
    assert set(parsed) == {"entry", "scenarios", "outcomes", "cap"}, "the four decisions, as O9 gives them"
    assert parsed["entry"]["target"] in shown and parsed["entry"]["cite"] in shown
    # `outcomes.failure` is a list of outcome words, as the server gives it;
    # the page shows each, apart. A single word, as an older server gave it, is shown as one.
    failure = parsed["outcomes"]["failure"]
    words = failure if isinstance(failure, list) else [failure]
    assert len(words) > 1, "the recording's setup has one failure outcome: the list is not exercised"
    assert ", ".join(words) in shown, f"the failure outcomes are not each shown: {shown!r}"
    assert parsed["outcomes"]["rules"][0]["cite"] in shown
    assert f'${parsed["cap"]["cap_usd"]}' in shown and str(len(parsed["scenarios"]["ids"])) in shown
