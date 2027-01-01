"""What the demo's pages say, held to what happened and to what a newcomer can follow.

Each test holds one thing a first reader of the demo's dashboard was told that was untrue,
contradicted another page, or could not be followed:

- The demo's change runs every request, and its page says of none that it was not run. The
  smaller comparison leaves one out: its page says "not run", for the reason the plan has, with
  how many recorded conversations did not show the edit reaching it and when. "Why these
  requests?" shows that evidence, one click from the count. Nothing says the edit cannot reach
  it, and its scenario is never "steady".
- The Code tab names the parts "Where it lands" draws.
- Setup names each rule's request and what it reads, in the file's order.
- "How sure" says what its one limit is the limit of, and each row of its table counts its own
  outcome, with the rows Prove counted in the verdict first.
- A part's drawer on the System map counts the conversations that used that part.
- The Next block gives two things to do with the result, each with commands that work on the
  demo's own folder, and none that would be refused there.
- A row with two different counts and no verdict says the lab does not call it.
- A change whose runs are gone says so, and the Changes list does not put it under a baseline
  it was not measured against.

The demo's tests read the dashboard from the lab's own local server after `poisson demo` has run
once on the real recording (`test_d_demo_story.py`'s `real`); the rest run on the stand-in.

Pieces these tests find, beside the folder's list (`README.md`): in `what-ran`, the button
`why-these` and `why-these-body` (a row is `[data-why="<scenario id>"]`); on the Code tab
`its-part`; on Setup each `rule`, `rules-order`, `cap-note`, `demo-setup-note`; in "How sure"
`limit-scope` and, in each row of the table, `own-count` (a row Prove counted in the verdict has
`data-counted`); in `next`, `[data-next="agent"]` and `[data-next="fix"]`; in a row of
"Every conversation", `not-called`; `runs-gone`; in a row of the Changes list, `against`.
"""

from __future__ import annotations

import re
import subprocess
import sys
import time
import tomllib
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

import d_support as d
from d_support import Dash, Standin
import test_d_demo_story as told
from test_d_demo_story import Ran, change_page

real = told.real


def at(ran: Ran, browser: Any, route: str, page_id: str) -> Any:
    """A route of the demo's server, with its query: opened by its plain address first, which
    is the one a one-time code is added to."""
    plain, _, query = route.partition("?")
    page = ran.open(browser, plain, page_id)
    if query:
        page.goto(f"http://localhost:{ran.stage.port}{route}")
        page.wait_for_selector(f'main[data-page="{page_id}"]:not([data-state="loading"])')
    return page


def names(ran: Ran) -> tuple[str, int, dict]:
    _, _, system, number = ran.ok().shown.address()
    return system, number, ran.comparison()


def used(map_doc: dict, scenario: str, parts: list[str]) -> tuple[int, int]:
    """How many of a scenario's recorded conversations used one of these parts, of how many:
    the map's own groups, added up."""
    row = next(one for one in map_doc["map"]["scenarios"] if one["scenario"] == scenario)
    return sum(group["runs"] for group in row["reaches"] if set(group["nodes"]) & set(parts)), row["runs"]


# ================================================================ what ran, and why

@pytest.fixture(scope="session")
def smaller(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Ran]:
    """`poisson demo` run once on the real recording, and after it the smaller comparison of the
    same edit, planned and started as the lab's own client does: it replays what the demo
    recorded, so no model is called."""
    import kd_wheel

    d.must_be_built()
    found = kd_wheel.real(tmp_path_factory.mktemp("smaller-demo"))
    assert found is not None, kd_wheel.NO_REAL_DEMO
    ran = Ran(tmp_path_factory.mktemp("smaller-page"), None if kd_wheel.real_is_installed() else found)
    try:
        system = ran.ok().shown.address()[2]
        status, plan = ran.stage.ask("POST", f"/systems/{ran.kd.q(system)}/plans", {"kind": "compare", "all": False})
        assert status == 201 and plan["ready"] is True, plan
        status, _ = ran.stage.ask("POST", f"/plans/{ran.kd.q(plan['name'])}/start", {"by": None})
        assert status == 202
        deadline = time.monotonic() + 240
        while (job := ran.stage.get(f"/jobs/{ran.kd.q(plan['name'])}"))["status"] in ("queued", "running"):
            assert time.monotonic() < deadline, job
            time.sleep(0.5)
        assert job["status"] == "done", job
        yield ran
    finally:
        ran.stage.close()


def smaller_page(ran: Ran, browser: Any) -> Any:
    """The change page of the smaller comparison, the newest on that machine."""
    system, _, comparison = names(ran)
    return ran.open(browser, f"/{system}/changes/{comparison['name'].rsplit('-', 1)[1]}", "P2")


def test_the_demos_change_page_says_of_no_request_that_it_was_not_run(real: Ran, browser: Any) -> None:
    system, _, comparison = names(real)
    assert comparison["tested"]["not_run"] == [], "the real demo's comparison left a request out"
    page = change_page(real, browser)
    ran = d.words(d.part(page, "what-ran").inner_text())
    assert f"{len(comparison['prove']['by_event'][real.told().success]['cells'])} scenarios" in ran and "not run" not in ran, ran
    assert d.part(page, "why-these").count() == 0
    whole = d.main_text(page)
    assert "cannot reach" not in whole and "used what the edit touches" not in whole
    for cell in comparison["prove"]["by_event"][real.told().success]["cells"]:
        scenario = at(real, browser, f"/{system}/scenarios/{cell['config']['scenario']}", "P7")
        assert "not run in #" not in d.main_text(scenario)


def test_a_request_that_was_not_run_is_said_so_for_the_plans_reason(smaller: Ran, browser: Any) -> None:
    system, _, comparison = names(smaller)
    number = comparison["name"].rsplit("-", 1)[1]
    (left,) = comparison["tested"]["not_run"]
    page = smaller_page(smaller, browser)
    ran = d.words(d.part(page, "what-ran").inner_text())
    today = datetime.now(UTC).date().isoformat()
    said = re.search(rf"{left} was not run, as asked\. It was not seen to reach this change, in (\d+) conversations recorded (?:\S+ to )?(\S+?)\. "
                     r"Those runs may be of older code\.", ran)
    assert said and said.group(2) in (today, comparison["created_at"][:10]), ran
    map_doc = smaller.stage.get(f"/systems/{smaller.kd.q(system)}/map")
    assert int(said.group(1)) <= next(one["runs"] for one in map_doc["map"]["scenarios"] if one["scenario"] == left)
    whole = d.main_text(page)
    assert "cannot reach" not in whole and "steady" not in whole and "used what the edit touches" not in whole
    scenario = at(smaller, browser, f"/{system}/scenarios/{left}", "P7")
    assert d.text_of(d.part(scenario, "badge").first) == f"not run in #{number}"
    said_there = d.main_text(scenario)
    assert "steady" not in said_there and "its funnel is below" not in said_there and "in every run" not in said_there, said_there[:600]


def test_why_these_requests_shows_the_recorded_evidence_one_click_from_the_count(smaller: Ran, browser: Any) -> None:
    """Closed until asked for. Opened: the parts the change reaches, as the map names them, and
    for every request, run or not, how many of its recorded conversations used one of them, of
    how many. The request that was not run used none."""
    system, _, comparison = names(smaller)
    page = smaller_page(smaller, browser)
    ran = d.part(page, "what-ran")
    button = d.part(page, "why-these", ran)
    assert button.count() == 1 and button.get_attribute("aria-expanded") == "false"
    body = d.part(page, "why-these-body", ran)
    assert not body.is_visible()
    button.click()
    assert body.is_visible() and button.get_attribute("aria-expanded") == "true"
    map_doc = smaller.stage.get(f"/systems/{smaller.kd.q(system)}/map")
    parts = [key for key, fact in map_doc["nodes"].items() if not key.startswith("scenario:")
             and any(change["name"] == comparison["name"] for change in fact["changes"])]
    assert parts
    by_id = {node["id"]: node["name"] for node in map_doc["map"]["nodes"]}
    said = d.words(body.inner_text())
    for part in parts:
        assert by_id[part] in said, part
    assert "used a part the edit touches, or whose reach is not known." in said, said
    rows = body.locator("tr[data-why]")
    shown = dict(zip(rows.evaluate_all("rs => rs.map(r => r.dataset.why)"), [d.words(t) for t in rows.all_inner_texts()], strict=True))
    left = comparison["tested"]["not_run"]
    cells = comparison["prove"]["by_event"][smaller.told().success]["cells"]
    assert set(shown) == {cell["config"]["scenario"] for cell in cells} | set(left)
    for scenario, text in shown.items():
        k, n = used(map_doc, scenario, parts)
        assert f"{k} of {n}" in text, (scenario, text)
        assert text.endswith("not run" if scenario in left else "ran"), text
        assert (k == 0) == (scenario in left), (scenario, k)


def test_the_code_tab_names_the_parts_where_it_lands_draws(real: Ran, browser: Any) -> None:
    system, number, _ = names(real)
    page = at(real, browser, f"/{system}/changes/{number}?tab=code", "P2")
    part = d.part(page, "its-part")
    part.wait_for()
    assert "names no part" not in d.words(part.inner_text())
    drawn = d.part(page, "where-it-lands").locator('[data-path-part]:not([data-path-part^="scenario:"])').evaluate_all("ps => ps.map(p => p.dataset.pathPart)")
    chips = {c["name"] for c in d.chips(page, "part", '[data-piece="its-part"]')}
    assert chips and drawn, (chips, drawn)
    assert chips == {name.split(":", 1)[1] for name in drawn}, (chips, drawn)


# ================================================================ Setup

def test_setup_names_each_rules_request_and_what_it_reads(real: Ran, browser: Any) -> None:
    """Each rule of the setup file is one row, in the file's order: the requests it is for, the
    tool or the words it reads, and the outcome it gives. No row is "tool_called gives resolved"
    with nothing to tell it from the next."""
    system, _, _ = names(real)
    setup = tomllib.loads((real.stage.folder() / "poisson.toml").read_text(encoding="utf-8"))
    page = real.open(browser, f"/{system}/setup", "P10")
    rows = [d.words(t) for t in d.part(page, "rule").all_inner_texts()]
    assert len(rows) == len(setup["rule"]) and len(set(rows)) == len(rows), rows
    for rule, row in zip(setup["rule"], rows, strict=True):
        assert str(rule["value"]) in row and f"gives {rule['outcome']}" in row, row
        for scenario in rule.get("scenarios", []):
            assert scenario in row, row
        if "scenarios" not in rule:
            assert row.startswith("any request:"), row
        assert not row.startswith(rule["when"]), row
    assert "The first rule that matches decides" in d.words(d.part(page, "rules-order").inner_text())


def test_setup_says_what_the_cap_and_the_replicates_are_for_on_a_demo(real: Ran, browser: Any) -> None:
    """The cap is the most a run that calls a model may spend; on a demo the page says its two
    runs replay recordings at $0 and play each request as often as the recording holds, so the
    file's own `replicates` is read as the setting for a run that calls a model. Up to date is
    said once, and the tab carries no count of nothing."""
    system, _, _ = names(real)
    page = real.open(browser, f"/{system}/setup", "P10")
    assert "the most a run that calls a model may spend" in d.words(d.part(page, "cap-note").inner_text())
    note = d.words(d.part(page, "demo-setup-note").inner_text())
    assert "replay recordings" in note and "$0" in note and "replicates" in note, note
    assert d.fact(page, "behind").count() == 0, "up to date is said by the band as well as the badge"
    assert page.locator('[data-tab="setup"] [data-tab-count]').count() == 0


def test_a_system_that_is_no_demo_has_no_demo_note_and_a_setup_behind_still_counts(dash: Dash, standin: Standin) -> None:
    page = dash.open(d.ROUTES["P10"], ready="P10")
    assert d.part(page, "demo-setup-note").count() == 0


# ================================================================ How sure

def test_how_sure_says_what_its_limit_is_of_and_counts_each_rows_own_outcome(real: Ran, browser: Any) -> None:
    """Opened, "How sure" says its one limit is the least well read request's, and its table
    counts, in each row, that row's own outcome on each side as Prove counted it. The rows Prove
    counted in the verdict come first."""
    system, number, comparison = names(real)
    page = at(real, browser, f"/{system}/changes/{number}?stats=1", "P2")
    stats = d.part(page, "stats")
    stats.wait_for()
    assert "least well" in d.words(d.part(page, "limit-scope").inner_text())
    rows = stats.locator("tbody tr")
    seen = rows.evaluate_all("""rs => rs.map(r => ({scenario: r.children[0].textContent, event: r.children[1].textContent,
        own: r.querySelector('[data-piece="own-count"]').textContent, counted: r.dataset.counted === 'true', word: r.children[9].textContent}))""")
    prove = comparison["prove"]
    assert len(seen) == sum(len(held["cells"]) for held in prove["by_event"].values())
    for row in seen:
        cell = next(c for c in prove["by_event"][row["event"]]["cells"] if c["config"]["scenario"] == row["scenario"])
        assert row["own"] == f"{cell['events_a']} of {cell['n_a']} → {cell['events_b']} of {cell['n_b']}", row
        assert row["counted"] == ("counted in the verdict" in row["word"] and "not counted" not in row["word"]), row
    counted = [row["counted"] for row in seen]
    assert any(counted) and counted == sorted(counted, reverse=True), "a row Prove counted in the verdict stands under one it did not"


# ================================================================ the System map

def test_a_parts_drawer_counts_the_conversations_that_used_it(real: Ran, browser: Any) -> None:
    """A tool's drawer says, for each request that reaches it, how many of that request's
    recorded conversations used the tool, of how many: never the request's whole count as if
    every one had. The legend says what an orange count is, and that it is not how many failed."""
    system, _, comparison = names(real)
    setup = tomllib.loads((real.stage.folder() / "poisson.toml").read_text(encoding="utf-8"))
    tool = next(rule["value"] for rule in setup["rule"] if rule["when"] == "tool_called" and rule["outcome"] != real.told().success)
    map_doc = real.stage.get(f"/systems/{real.kd.q(system)}/map")
    page = at(real, browser, f"/{system}/map?part=tool:{tool}", "P9")
    sheet = page.locator("[data-sheet]")
    sheet.wait_for()
    # The drawer opens at once, saying it is asking; what it was told is put in its place.
    sheet.get_by_text("Asking the change library").wait_for(state="detached")
    said = d.words(sheet.inner_text())
    partial = 0
    for row in map_doc["map"]["scenarios"]:
        k, n = used(map_doc, row["scenario"], [f"tool:{tool}"])
        if k:
            assert f"{k} of {n} recorded conversations used it" in said, (row["scenario"], k, n, said)
            partial += k < n
    assert partial, "every request used the tool in every conversation: the count is not told from the whole"
    assert "not declared" not in said
    legend = d.words(page.locator("[data-legend]").inner_text())
    assert "ended here" in legend and "It is not how many failed." in legend, legend
    counts = page.locator("[data-ended-here]")
    assert counts.count() and counts.count() == d.part(page, "ended-here-words").count()
    for n in range(counts.count()):
        assert d.words(counts.nth(n).inner_text()).isdigit()
        assert d.words(counts.nth(n).evaluate("c => c.nextElementSibling.textContent")) == "ended here"


# ================================================================ what to do next

def test_the_next_block_gives_two_things_to_try_on_this_result(real: Ran, browser: Any) -> None:
    """Two things to try, and each command it prints works as printed: ask a coding agent, and undo
    the edit and measure again. It does not offer to keep the failure as a test: a conversation
    that did not resolve cannot be pinned. The README's table offers the same two."""
    system, number, comparison = names(real)
    page = change_page(real, browser)
    pair = d.part(page, "pair")
    pair.wait_for()
    following = d.part(page, "next")
    assert following.locator("[data-next]").evaluate_all("ls => ls.map(l => l.dataset.next)") == ["agent", "fix"]
    agent = d.words(following.locator('[data-next="agent"]').inner_text())
    assert "poisson mcp install --for claude-code" in agent and f"change {number}" in agent and "none can start a run" in agent, agent
    fix = following.locator('[data-next="fix"]')
    assert fix.locator("code").all_inner_texts() == [f"./{system}", "git checkout .", "poisson", "/plan compare", "y"]
    assert "$0" in d.words(fix.inner_text()) and "git checkout .." not in fix.inner_text(), fix.inner_text()
    said = d.text_of(following)
    assert "/plan pin" not in said and "as a test" not in said, said
    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    [row] = [line for line in readme.splitlines() if line.startswith("| Check a fix |")]
    assert all(f"`{command}`" in row for command in ("git checkout .", "poisson", "/plan compare", "y")), row
    assert "as a test |" not in readme and "/plan pin" not in readme
    assert "poisson look" in said and "poisson init" in said and "set this repo up" in said and f"./{system}" in said


def test_a_pin_of_the_quoted_conversation_is_refused_with_the_reason_and_starts_nothing(real: Ran, browser: Any) -> None:
    """`/plan pin` of the conversation the page quotes, typed into `poisson` in the demo's folder:
    it did not resolve, and the folder still holds the code it ran on, so a recording of it would
    give nothing to pin. It is refused with that reason, no plan is made and no job is."""
    system, _, comparison = names(real)
    page = change_page(real, browser)
    pair = d.part(page, "pair")
    pair.wait_for()
    command = f"/plan pin {comparison['name']} --scenario {pair.get_attribute('data-scenario')} --seed {pair.get_attribute('data-seed')}"
    held = lambda: (sorted(job["name"] for job in real.stage.items("/jobs")),  # noqa: E731
                    sorted(plan["name"] for plan in real.stage.items(f"/systems/{real.kd.q(system)}/plans")))
    before = held()
    done = subprocess.run([sys.executable, "-m", "poisson_labs"], cwd=str(real.stage.folder()), env=real.stage.env(netoff=False),
                          input=command + "\n", capture_output=True, text=True, timeout=180)
    said = " ".join((done.stdout + done.stderr).split())
    assert "That conversation did not resolve" in said and "Change the code so that it resolves" in said, said[-1500:]
    assert "poisson approve" not in said and "that is not one of its forms" not in said, said[-1500:]
    assert held() == before


# ================================================================ a count that moved, with no verdict

def test_a_row_with_two_counts_and_no_verdict_says_the_lab_does_not_call_it(real: Ran, browser: Any) -> None:
    _, _, comparison = names(real)
    cells = comparison["prove"]["by_event"][real.told().success]["cells"]
    quiet = [c for c in cells if c["verdict"] not in ("worse", "safer") and c["events_a"] != c["events_b"]]
    assert quiet, "the real recording has no request whose count moved without a verdict"
    page = change_page(real, browser)
    for cell in quiet:
        row = page.locator(f'[data-piece="every-conversation"] tr[data-row="{cell["config"]["scenario"]}"]')
        said = d.words(row.inner_text())
        assert "no significant change" in said and "The lab does not call a change it cannot tell from chance." in said, said
        assert "Before · the baseline" in said and "After · this change" in said, said
    head = d.words(d.part(page, "every-conversation").locator(".sh").inner_text())
    assert "pale where it resolved, orange where it did not, grey where it ended in an error, hollow where it was not run" in head, head
    # The words are the squares' own colours: a resolved square is not drawn in the colour of one that did not resolve.
    cells = page.locator(f'[data-piece="every-conversation"] tr[data-row="{quiet[0]["config"]["scenario"]}"] [data-cell]')
    colours = {cells.nth(i).get_attribute("data-outcome"): d.colour(cells.nth(i), "background-color") for i in range(cells.count())}
    assert colours["resolved"] != colours["not-resolved"], colours


def test_the_demos_first_action_opens_the_failing_conversation(real: Ran, browser: Any) -> None:
    system, _, comparison = names(real)
    page = change_page(real, browser)
    pair = d.part(page, "pair")
    pair.wait_for()
    primary = d.primary(page)
    assert d.words(primary.inner_text()) == "Read a failing conversation"
    # Where its conversations ended stays one click away, as a quiet action beside the first.
    funnel = d.part(page, "where-it-fails")
    assert d.words(funnel.inner_text()) == "See where it fails" and "scenario=" in funnel.get_attribute("href")
    after = comparison["runs"]["after"]["name"]
    assert d.route_of(primary.get_attribute("href")) == f"/{system}/runs/{after}/conversations/{pair.get_attribute('data-scenario')}:{pair.get_attribute('data-seed')}?at=decided"


def test_the_banner_and_the_terminal_say_the_same_of_what_decides_a_conversation(real: Ran, browser: Any) -> None:
    """Some of the recording's conversations ended by an error or at the turn limit, with no rule
    of the setup file matched: neither place says a rule decides each of them."""
    banner = d.words(d.part(change_page(real, browser), "demo-banner").inner_text())
    assert "Actions, errors and turn limits decide how each conversation ended. No model grades." in banner, banner
    assert "A rule in" not in banner, banner
    assert "Actions, errors and turn limits decide. No model grades." in real.shown.flat(2), real.shown.step(2)
    success, comparison = real.told().success, real.comparison()
    rows = [row for side in ("before", "after") for row in real.stage.items(f"/runs/{real.kd.q(comparison['runs'][side]['name'])}/rows")]
    assert any(row["outcome"] == "app_error" != success for row in rows), "no conversation of the recording ended by an error"


def test_a_replayed_conversations_cost_says_what_its_run_cost(real: Ran, browser: Any) -> None:
    system, _, comparison = names(real)
    pair = real.stage.items(f"/comparisons/{real.kd.q(comparison['name'])}/rows")[0]
    page = real.open(browser, f"/{system}/runs/{comparison['runs']['after']['name']}/conversations/{pair['scenario']}:{pair['seed']}", "P8")
    cost = d.words(d.fact(page, "cost").inner_text())
    assert "its run cost $0" in cost, cost


# ================================================================ a change whose runs are gone

def gone(standin: Standin, name: str) -> None:
    d.everywhere(standin, name, lambda record: record.update(runs={"before": None, "after": None}) if "runs" in record else None)
    standin.alter("GET", rf"/comparisons/{re.escape(name)}/rows", lambda body, seen: body.update(items=[]))


def test_a_change_whose_runs_are_gone_says_so_on_its_page(dash: Dash, standin: Standin) -> None:
    gone(standin, d.WORSE)
    page = dash.open(d.change_route(d.WORSE), ready="P2")
    notice = d.part(page, "runs-gone")
    assert notice.count() == 1
    said = d.words(notice.inner_text())
    assert "no longer on this machine" in said and "verdict and counts are kept" in said, said


def test_a_change_with_its_runs_has_no_such_notice(dash: Dash, standin: Standin) -> None:
    page = dash.open(d.change_route(d.WORSE), ready="P2")
    assert d.part(page, "runs-gone").count() == 0


def test_the_changes_list_does_not_put_a_change_under_a_baseline_it_was_not_measured_against(dash: Dash, standin: Standin) -> None:
    """With every change measured against the baseline now, its row says so of every change
    above. With one whose runs are gone, that change says so under its name, and the
    baseline's row no longer claims every change above."""
    page = dash.open(d.ROUTES["P1"], ready="P1")
    base = page.locator('tr[data-kind="baseline"]')
    assert "every change above is measured against it" in d.words(base.inner_text())
    assert d.part(page, "against").count() == 0
    gone(standin, d.WORSE)
    page = dash.open(d.ROUTES["P1"], ready="P1")
    row = page.locator(f'tr[data-row="{d.WORSE}"]')
    note = d.part(page, "against", row)
    assert note.count() == 1 and "no longer on this machine" in d.words(note.inner_text())
    base = d.words(page.locator('tr[data-kind="baseline"]').inner_text())
    assert "every change above is measured against it" not in base and "the baseline now" in base, base
    assert d.part(page, "against").count() == 1


# ================================================================ a plan that replays a recording

def test_a_replay_plans_page_says_why_it_is_free_beside_a_cap_and_a_model(real: Ran, browser: Any) -> None:
    """A plan on the demo names the model its recording was made from, an estimate of $0 and
    the file's cap. Its page says the replies are played back, so no model is called and the cap
    is not spent. A plan that calls a model says no such thing (the stand-in's)."""
    system, _, _ = names(real)
    status, plan = real.stage.ask("POST", f"/systems/{real.kd.q(system)}/plans", {"kind": "compare", "where": "this_machine"})
    assert status == 201 and any("replays recorded replies" in line for line in plan["says"]), plan
    page = real.open(browser, f"/{system}/runs/{plan['name']}", "P4")
    said = d.words(d.part(page, "replayed").inner_text())
    assert "no model is called" in said and "the cap is not spent" in said, said


def test_a_plan_that_calls_a_model_is_not_said_to_be_replayed(dash: Dash, standin: Standin) -> None:
    plan = d.planned(standin, "compare")
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    assert d.part(page, "replayed").count() == 0
