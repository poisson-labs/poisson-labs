"""What a finished experiment, its two sides and a finished smoke show: in the Runs table and on
their own pages.

- An experiment's row is of kind "experiment" and its Result is Prove's verdict word for it. Its
  page shows that word with Prove's sentence, and for each scenario how many of each side's
  conversations ended on the setup's success, with Prove's word for the scenario.
- Each side's row is of kind "experiment, side a" or "experiment, side b", carries the side's own
  cost, and its Result names the experiment it is a side of.
- A smoke is read for no change, and its Result says how its conversations ended.

The records are planted in the stand-in as the local server serves them.
"""

from __future__ import annotations

from typing import Any

import d_support as d
import pytest
from d_support import S, SWAP, SWAP_RUN, Dash, Standin

NAME = f"{S}-experiment-6"
SENTENCE = "Planted: 1 of 2 scenarios got worse from side a to side b."
SCENARIOS = ["refund-simple", "order-status"]


def planned(standin: Standin, kind: str, name: str, **fields: Any) -> dict:
    """A plan of a kind the recording holds none of: a comparison's plan, filed under the kind
    and the name given."""
    plan = d.planned(standin, "compare")
    items = standin.lists[f"/systems/{S}/plans"]["items"]
    items[:] = [p for p in items if p["name"] != plan["name"]]
    del standin.one[("GET", "/plans/" + plan["name"])]
    plan.update(kind=kind, name=name, arm=None, approve_with={"command": f"poisson approve {name}", "url": "{origin}" + f"/{S}/runs/{name}"})
    plan.update(fields)
    return standin.put_plan(plan)


def experiment(standin: Standin, verdict: str | None = "worse", stopped: str | None = None) -> dict:
    """A finished experiment as the server holds one: its plan, its done job with Prove's word,
    its two runs with their own costs and conversations, and its record."""
    runs = standin.lists[f"/systems/{S}/runs"]["items"]
    template = next(r for r in runs if r["name"] == SWAP_RUN)
    rows = d.rows_of(standin, SWAP_RUN)
    head = {k: v for k, v in standin.lists[f"/runs/{SWAP_RUN}/rows"].items() if k != "items"}
    success = standin.get(f"/systems/{S}/setup")["parsed"]["outcomes"]["success"]
    for side, cost in (("a", "1.25"), ("b", "0.75")):
        run = d.clone(template)
        run.update(name=f"{NAME}-{side}", id=f"run_standin{side * 22}", role=side, cost_usd=cost, episodes=4,
                   created_at="2026-11-16T11:30:00Z", started=d.started("cli", plan=NAME, at="2026-11-16T11:00:00Z"))
        runs.insert(0, run)
        standin.put(f"/runs/{run['name']}", run)
        mine = []
        for scenario in SCENARIOS:
            for seed, row in enumerate([r for r in rows if r["scenario"] == scenario][:2] or d.clone(rows[:2])):
                one = d.clone(row)
                # Side a resolves every conversation; side b resolves none of refund-simple's.
                resolved = side == "a" or scenario != "refund-simple"
                one.update(id=f"row_{side}{scenario}{seed}", scenario=scenario, seed=200 + seed, replicate=seed,
                           outcome=success if resolved else "wrong_refund")
                mine.append(one)
        standin.lists[f"/runs/{run['name']}/rows"] = {**head, "items": mine}
    plan = planned(standin, "experiment", NAME, episodes=8, scenarios=list(SCENARIOS), covers=list(SCENARIOS), leaves_out=[])
    result = {"kind": "experiment", "id": "exp_standin0000000000000006", "name": NAME, "verdict": verdict, "sentence": SENTENCE if verdict else None}
    job = d.job_for(standin, plan, "done" if stopped is None else "stopped", done=8, result=result,
                    stop_reason=stopped)
    job["progress"]["spent_usd"] = "2.00"
    prove = d.clone(d.comparison(standin, SWAP)["prove"])
    for panel in prove["by_event"].values():
        for cell in panel["cells"]:
            if cell["config"]["scenario"] == "refund-simple":
                cell["verdict"] = "worse"
    record = {"schema": "poisson.api.experiment/1", "id": result["id"], "name": NAME, "system": S, "plan": NAME,
              "created_at": "2026-11-16T11:30:00Z", "started": job["started"], "question": None,
              "arms": {"a": {"kind": "ref", "ref": "main", "model": None}, "b": {"kind": "working_tree", "ref": None, "model": None}},
              "runs": {side: {"run": f"{NAME}-{side}", "commit": template["commit"]} for side in ("a", "b")},
              "scenarios": list(SCENARIOS), "max_mde": "0.50", "replicates": 2, "verdict": verdict,
              "sentence": SENTENCE if verdict else None, "prove": prove if verdict else None,
              "tested": {"scenarios": 2, "conversations": 8, "cost_usd": "2.00", "not_run": []}, "stopped": stopped, "ran": None,
              "not_read": None}
    # The experiment's own call is one contract 1.2 added: the stand-in answers it as planted.
    standin.answer("GET", f"/experiments/{NAME}", 200, record)
    return record


def row(page: Any, name: str) -> list[str]:
    cells = page.locator(f'tr[data-row="{name}"] td')
    return [d.text_of(cells.nth(i)) for i in range(cells.count())]


# ---------------------------------------------------------------- the Runs table

def test_an_experiments_row_says_its_kind_and_proves_word(dash: Dash, standin: Standin) -> None:
    experiment(standin)
    page = dash.open(f"/{S}/runs", ready="P3")
    _, _, kind, result, conversations, _, cost, *_ = row(page, NAME)
    assert kind == "experiment" and result == "worse", (kind, result)
    assert conversations == "8" and cost == "$2.00", (conversations, cost)
    badge = d.part(page, "badge", page.locator(f'tr[data-row="{NAME}"] [data-piece="found"]'))
    assert badge.get_attribute("data-tone") == "worse"


def test_each_sides_row_says_its_kind_its_own_cost_and_its_experiment(dash: Dash, standin: Standin) -> None:
    experiment(standin)
    page = dash.open(f"/{S}/runs", ready="P3")
    for side, cost in (("a", "$1.25"), ("b", "$0.75")):
        _, _, kind, result, conversations, time, shown, *_ = row(page, f"{NAME}-{side}")
        assert kind == f"experiment, side {side}", kind
        assert f"side {side} of" in result and "experiment-6" in result and "no change" not in result, result
        assert shown == cost and conversations == "4", (shown, conversations)
        assert "not recorded" not in time, time
        link = page.locator(f'tr[data-row="{NAME}-{side}"] [data-piece="side-of"] a')
        assert d.route_of(link.get_attribute("href")) == f"/{S}/runs/{NAME}"


def test_no_kind_the_lab_writes_reads_unknown(dash: Dash, standin: Standin) -> None:
    """A fix check, its two sides, a pin recording and a pin check each have words of their own."""
    experiment(standin)
    runs = standin.lists[f"/systems/{S}/runs"]["items"]
    for n, role in enumerate(("old", "new")):
        run = d.clone(runs[0])
        run.update(name=f"{S}-fix-{n}", role=role)
        runs.insert(0, run)
    for kind in ("fix", "pin", "pin_check"):
        planned(standin, kind, f"{S}-{kind.replace('_', '')}-9")
    page = dash.open(f"/{S}/runs", ready="P3")
    kinds = page.locator("tbody tr td:nth-child(3)").evaluate_all("cells => cells.map(c => c.textContent.trim())")
    assert "unknown" not in kinds, kinds
    assert {"fix check", "fix check, the old code", "fix check, the change", "pin recording", "pin check"} <= set(kinds), kinds


def test_a_finished_smokes_row_says_how_its_conversations_ended(dash: Dash, standin: Standin) -> None:
    said = "1 of 2 conversations ended resolved; 1 of 2 conversations ended wrong_refund."
    smoke = next(r for r in standin.lists[f"/systems/{S}/runs"]["items"] if r["role"] == "smoke")
    plan = planned(standin, "smoke", smoke["name"], episodes=2)
    d.job_for(standin, plan, "done", done=2, result={"kind": "run", "id": smoke["id"], "name": smoke["name"], "sentence": said})
    page = dash.open(f"/{S}/runs", ready="P3")
    _, _, kind, result, *_ = row(page, smoke["name"])
    assert kind == "a smoke of 2 conversations" and result == said, (kind, result)


def test_a_smoke_with_no_sentence_is_not_said_to_be_no_change(dash: Dash, standin: Standin) -> None:
    smoke = next(r for r in standin.lists[f"/systems/{S}/runs"]["items"] if r["role"] == "smoke")
    page = dash.open(f"/{S}/runs", ready="P3")
    _, _, _, result, *_ = row(page, smoke["name"])
    assert result == "not read for a change", result


# ---------------------------------------------------------------- the experiment's page

def test_a_finished_experiments_page_shows_proves_word_and_each_sides_counts(dash: Dash, standin: Standin) -> None:
    experiment(standin)
    page = dash.open(f"/{S}/runs/{NAME}", ready="P4")
    assert d.state(page) == "done"
    found = d.part(page, "experiment-result")
    assert found.count() == 1, d.main_text(page)[:600]
    line = d.part(page, "verdict-line", found)
    assert d.text_of(d.part(page, "badge", line).first) == "worse"
    assert d.text_of(d.part(page, "sentence", line)) == d.words(SENTENCE)
    success = standin.get(f"/systems/{S}/setup")["parsed"]["outcomes"]["success"]
    counts = {}
    for scenario in SCENARIOS:
        tr = found.locator(f'tr[data-row="{scenario}"]')
        counts[scenario] = [d.text_of(tr.locator(f'td[data-side="{side}"] [data-piece="count"]')) for side in ("a", "b")]
        assert tr.locator('td[data-side="a"] [data-cell]').count() == 2 and tr.locator('td[data-side="b"] [data-cell]').count() == 2
    assert counts == {"refund-simple": [f"2 of 2 {success}", f"0 of 2 {success}"],
                      "order-status": [f"2 of 2 {success}", f"2 of 2 {success}"]}, counts
    assert d.text_of(found.locator('tr[data-row="refund-simple"] [data-piece="word"]')) == "worse"
    head = d.text_of(found.locator("thead"))
    assert "the code at main" in head and "your working tree" in head and f"{NAME}-a" in head and f"{NAME}-b" in head, head


def test_an_experiment_its_cap_stopped_says_it_has_no_verdict(dash: Dash, standin: Standin) -> None:
    experiment(standin, verdict=None, stopped="cap")
    page = dash.open(f"/{S}/runs/{NAME}", ready="P4")
    found = d.part(page, "experiment-result")
    assert found.count() == 1 and "no verdict" in d.text_of(d.part(page, "verdict-line", found))
    assert "stopped at its cap" in d.text_of(d.part(page, "sentence", found))


def test_a_plan_that_is_no_experiment_shows_no_experiment_result(dash: Dash, standin: Standin) -> None:
    plan = d.planned(standin, "compare")
    page = dash.open(f"/{S}/runs/{plan['name']}", ready="P4")
    assert d.part(page, "experiment-result").count() == 0


# ---------------------------------------------------------------- a side's own page, and a smoke's

def test_a_sides_page_names_its_experiment(dash: Dash, standin: Standin) -> None:
    experiment(standin)
    page = dash.open(f"/{S}/runs/{NAME}-b", ready="P4")
    said = d.part(page, "side-of")
    assert said.count() == 1 and "side b of" in d.text_of(said), d.main_text(page)[:500]
    assert d.route_of(said.locator("a").get_attribute("href")) == f"/{S}/runs/{NAME}"
    assert "experiment, side b" in d.main_text(page) and "$0.75" in d.main_text(page)


def test_a_smokes_page_says_how_its_conversations_ended(dash: Dash, standin: Standin) -> None:
    smoke = next(r for r in standin.lists[f"/systems/{S}/runs"]["items"] if r["role"] == "smoke")
    head = {k: v for k, v in standin.lists[f"/runs/{SWAP_RUN}/rows"].items() if k != "items"}
    rows = [dict(d.clone(one), id=f"row_smoke{n}", outcome="forbidden_action") for n, one in enumerate(d.rows_of(standin, SWAP_RUN)[:2])]
    standin.lists[f"/runs/{smoke['name']}/rows"] = {**head, "items": rows}
    page = dash.open(f"/{S}/runs/{smoke['name']}", ready="P4")
    noun = "conversation" if len(rows) == 1 else "conversations"
    assert d.text_of(d.part(page, "ended")) == f"{len(rows)} of {len(rows)} {noun} ended forbidden_action."
    assert "no change" not in d.main_text(page).replace("not read for a change", "")


@pytest.mark.parametrize("about", ["any-answer", "call-limit"])
def test_what_more_the_result_says_is_under_it(dash: Dash, standin: Standin, about: str) -> None:
    """In the words every other result has, and not under one that says nothing of it."""
    from poisson_labs import words

    record = experiment(standin)
    said = {"any-answer": words.ANY_ANSWER, "call-limit": words.call_limit(20)}[about]
    page = dash.open(f"/{S}/runs/{NAME}", ready="P4")
    assert page.query_selector_all(f"[data-piece={about}]") == []
    if about == "any-answer":
        record["any_answer"] = True
    else:
        standin.get(f"/jobs/{NAME}")["result"]["call_limit"] = said
    page = dash.open(f"/{S}/runs/{NAME}", ready="P4")
    assert [d.text_of(one) for one in page.query_selector_all(f"[data-piece=experiment-result] [data-piece={about}]")] == [said]
