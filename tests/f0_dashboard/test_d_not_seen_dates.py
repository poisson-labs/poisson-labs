"""What the pages say of the scenarios recorded runs did not show reaching a change: how many, in
how many conversations, and the first day and the last.

- System map: a part's panel holds the whole line of its answer.
- A comparison's plan covers every scenario, says so once with the figures, and links to the
  smaller comparison. The smaller one's plan says what it left out and links to the full one.
- A plan whose scenarios a person named, and an experiment on one part.
- A comparison's page, for a scenario it did not run.
- A plan and a comparison kept with no such figures (`../f6_plan/kept`, written by the released
  0.1.4): the page says "in recorded runs" and no day.

Each day a page shows is in a `time` element, as every date on these pages is.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

import d_support as d
from d_support import SWAP, Dash, S, Standin

KEPT = Path(__file__).resolve().parents[1] / "f6_plan" / "kept" / "0.1.4"
EVERY = ["refund-simple", "refund-partial", "order-status", "address-change", "sc-slow", "sc-flaky", "sc-flaky-2", "sc-costly"]
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def seen(*names: str, conversations: int, first: str = "2026-12-10", last: str = "2026-12-25") -> dict[str, Any]:
    return {"scenarios": list(names), "conversations": conversations, "first_day": first, "last_day": last}


def full(standin: Standin, not_seen: dict[str, Any] | None, **fields: Any) -> dict:
    return d.planned(standin, scenarios=None, from_node=None, covers=list(EVERY), leaves_out=[], not_seen=not_seen, **fields)


def smaller(standin: Standin, not_seen: dict[str, Any], **fields: Any) -> dict:
    left = not_seen["scenarios"]
    return d.planned(standin, scenarios=None, from_node=None, covers=[one for one in EVERY if one not in left],
                     leaves_out=[{"scenario": one, "outcome": "not_seen"} for one in left], not_seen=not_seen, **fields)


def days_of(where: Any) -> list[str]:
    """The days a piece of a page shows, each of which is in a `time` element of its own."""
    shown = DAY.findall(d.text_of(where))
    held = [(one.get_attribute("datetime"), one.inner_text()) for one in where.locator("time").all()]
    assert [day for day in shown] == [text for _, text in held] and all((at or "").startswith(text) for at, text in held), (shown, held)
    return shown


def opened(dash: Dash, plan: dict, query: str = "") -> Any:
    return dash.open(d.run_route(plan["name"]) + query, ready="P4")


def kept(name: str) -> dict:
    return json.loads((KEPT / "plans" / f"{name}.json").read_text(encoding="utf-8"))["plan"]


# ================================================================ the panel of a part

def test_a_parts_panel_says_how_many_conversations_did_not_show_it_and_when(dash: Dash, standin: Standin) -> None:
    """The figures are those of the two scenarios not seen. The one reached began before them,
    ended after them and has more runs, and is in neither figure."""
    rows = [("refund-simple", "reached", 90, "2026-11-01", "2026-12-30"), ("order-status", "not_seen", 31, "2026-12-12", "2026-12-14"),
            ("sc-slow", "not_seen", 40, "2026-12-10", "2026-12-13")]

    def change(body: dict, call: Any) -> None:
        answer = body["downstream"]
        answer["counts"]["scenarios"].update(total=3, reached=1, not_seen=2, unknown=0)
        if "walk" in answer:
            answer["walk"]["scenarios"] = [{"scenario": name, "outcome": outcome, "reason": None, "runs": runs, "reaching": runs if outcome == "reached" else 0,
                                            "last_at": f"{last}T23:30:00Z", "stale": False, "per_change": []} for name, outcome, runs, _, last in rows]
        if "map" in answer:
            answer["map"]["scenarios"] = [{"scenario": name, "runs": runs, "since": f"{first}T00:30:00Z", "last_at": f"{last}T23:30:00Z",
                                           "reaches": [{"nodes": [], "runs": runs}]} for name, _, runs, first, last in rows]

    standin.alter("POST", f"/systems/{S}/downstream", change)
    page = dash.open(f"/{S}/map?part={d.PART}", ready="P9")
    page.wait_for_selector('[data-sheet] [data-line="not-seen"]')
    said = d.text_of(page.locator("[data-sheet]"))
    assert days_of(page.locator('[data-sheet] [data-line="not-seen"]')) == ["2026-12-10", "2026-12-14"]
    assert said.count("2 scenarios were not seen to reach this change, in 71 conversations recorded 2026-12-10 to 2026-12-14. "
                      "That is what those runs showed, and they may be of older code.") == 1, said


# ================================================================ a comparison of every scenario

@pytest.mark.parametrize(("names", "conversations", "days", "line"), [
    (EVERY[3:], 380, ("2026-12-10", "2026-12-25"),
     "5 scenarios were not seen to reach this change, in 380 conversations recorded 2026-12-10 to 2026-12-25. They are in this plan. "
     "To leave them out: "),
    (EVERY[7:], 34, ("2026-12-25", "2026-12-25"),
     "1 scenario was not seen to reach this change, in 34 conversations recorded 2026-12-25. It is in this plan. To leave it out: "),
])
def test_the_full_plan_says_what_was_not_seen_and_links_to_the_smaller_one(dash: Dash, standin: Standin, names: list[str], conversations: int,
                                                                          days: tuple[str, str], line: str) -> None:
    plan = full(standin, seen(*names, conversations=conversations, first=days[0], last=days[1]))
    page = opened(dash, plan)
    link = d.part(page, "not-seen").locator("a")
    assert link.count() == 1
    assert d.text_of(d.part(page, "not-seen")) == line + d.text_of(link)
    assert days_of(d.part(page, "not-seen")) == list(dict.fromkeys(days))
    assert d.main_text(page).count("not seen to reach") == 1 and d.part(page, "leaves-out").count() == 0
    assert "--reached" not in d.main_text(page) and "all: false" not in d.main_text(page)
    before = standin.mark()
    link.click()
    sheet = d.part(page, "run-reached")
    sheet.wait_for()
    standin.settle()
    assert standin.calls("O20", "O23", "O24", since=before) == [], "following the link planned something"
    sheet.get_by_role("button").first.click()
    page.wait_for_function(f"() => !location.pathname.endsWith('/{plan['name']}')")
    standin.settle()
    made = standin.calls("O20", since=before)
    assert len(made) == 1 and made[0].body["kind"] == "compare" and made[0].body["all"] is False, made
    assert made[0].body.get("scenarios") is None and made[0].body.get("from_node") is None
    assert standin.calls("O24", since=before) == [], "the smaller comparison was started"


def test_with_nothing_not_seen_the_page_holds_neither_the_line_nor_the_link(dash: Dash, standin: Standin) -> None:
    """`null`, and a plan with no such key at all, read alike."""
    assert d.part(opened(dash, full(standin, seen("sc-slow", conversations=30))), "not-seen").count() == 1
    plans = [full(standin, None), full(standin, None)]
    del plans[1]["not_seen"]
    for plan in plans:
        page = opened(dash, plan)
        assert d.part(page, "not-seen").count() == 0 and "not seen" not in d.main_text(page)
        assert page.locator('a[href*="reached=1"]').count() == 0


def test_with_every_scenario_not_seen_the_smaller_one_is_not_offered(dash: Dash, standin: Standin) -> None:
    """It would have nothing to run."""
    page = opened(dash, full(standin, seen(*EVERY, conversations=240)))
    assert d.text_of(d.part(page, "not-seen")) == ("8 scenarios were not seen to reach this change, in 240 conversations recorded 2026-12-10 to "
                                                   "2026-12-25. They are in this plan.")
    assert d.part(page, "not-seen").locator("a").count() == 0


# ================================================================ the smaller comparison

@pytest.mark.parametrize(("names", "conversations", "line"), [
    (EVERY[3:], 160, "5 scenarios are left out, as asked. They were not seen to reach this change, in 160 conversations recorded 2026-12-10 to "
                     "2026-12-25. Those runs may be of older code."),
    (EVERY[7:], 34, "1 scenario is left out, as asked. It was not seen to reach this change, in 34 conversations recorded 2026-12-10 to 2026-12-25. "
                    "Those runs may be of older code."),
])
def test_the_smaller_plan_says_what_it_left_out_and_links_to_the_full_one(dash: Dash, standin: Standin, names: list[str], conversations: int,
                                                                         line: str) -> None:
    page = opened(dash, smaller(standin, seen(*names, conversations=conversations)))
    left = d.part(page, "leaves-out")
    assert d.text_of(left).startswith(line), d.text_of(left)
    assert days_of(left) == ["2026-12-10", "2026-12-25"]
    assert left.get_by_role("link", name="Run all 8 instead").count() == 1
    assert d.part(page, "not-seen").count() == 0 and "in this plan" not in d.main_text(page)
    assert not re.search(r"clear|cannot reach|does not reach|not affected", d.main_text(page))


def test_the_smaller_plan_with_nothing_in_it_says_why_on_its_page(dash: Dash, standin: Standin) -> None:
    why = ("No scenario was seen to reach this change, in 240 conversations recorded 2026-12-10 to 2026-12-25, so the smaller comparison has "
           "nothing to run.")
    plan = smaller(standin, seen(*EVERY, conversations=240), ready=False,
                   not_ready={"reason": "reaches_none", "sentence": why, "next": "/plan compare", "names": None})
    page = opened(dash, plan)
    said = d.main_text(page)
    assert said.count(why) == 1 and "reaches no scenario" not in said, said
    assert page.get_by_role("link", name="Run all 8 instead").count() >= 1
    # The line of what it leaves out has the same figures.
    assert d.text_of(d.part(page, "leaves-out")).startswith(
        "8 scenarios are left out, as asked. They were not seen to reach this change, in 240 conversations recorded 2026-12-10 to 2026-12-25. "
        "Those runs may be of older code.")


def test_ticking_every_scenario_on_a_smaller_plan_asks_for_every_one(dash: Dash, standin: Standin) -> None:
    """The plan was asked for as the smaller one. A person who then ticks every box asks for the
    full one, and the request says so."""
    page = opened(dash, smaller(standin, seen(*EVERY[3:], conversations=160)))
    page.get_by_role("button", name=re.compile("Change", re.I)).first.click()
    boxes = page.locator('input[type="checkbox"]:visible')
    for n in range(boxes.count()):
        boxes.nth(n).check()
    before = standin.mark()
    page.get_by_role("button", name="Plan it with these").click()
    page.wait_for_function("() => true")
    standin.settle()
    sent = standin.calls("O23", since=before)
    assert len(sent) == 1 and sent[0].body.get("scenarios") is None and sent[0].body.get("all") is True, sent and sent[0].body


# ================================================================ named scenarios, and an experiment on one part

def test_a_plan_of_named_scenarios_dates_those_not_seen_and_counts_those_not_known(dash: Dash, standin: Standin) -> None:
    left = [{"scenario": "address-change", "outcome": "unknown"}, {"scenario": "sc-slow", "outcome": "not_seen"},
            {"scenario": "sc-costly", "outcome": "not_seen"}, {"scenario": "sc-flaky", "outcome": "reached"}]
    plan = d.planned(standin, scenarios=EVERY[:3], covers=EVERY[:3], leaves_out=left, not_seen=seen("sc-slow", "sc-costly", conversations=66))
    said = d.text_of(d.part(opened(dash, plan), "leaves-out"))
    assert said.startswith("4 scenarios are left out, as asked. Whether the change reaches 1 of them is not known. 2 scenarios were not seen to "
                           "reach this change, in 66 conversations recorded 2026-12-10 to 2026-12-25. Those runs may be of older code."), said


def test_an_experiment_on_one_part_names_the_part(dash: Dash, standin: Standin) -> None:
    left = ["sc-slow", "sc-costly"]
    plan = smaller(standin, seen(*left, conversations=66))
    plan.update(kind="experiment", arm=None, from_node="orders-api", does={"kind": "experiment", "against": None})
    said = d.text_of(d.part(opened(dash, plan), "leaves-out"))
    assert said.startswith("2 scenarios are left out, as asked. They were not seen to reach orders-api, in 66 conversations recorded 2026-12-10 to "
                           "2026-12-25. Those runs may be of older code."), said


# ================================================================ a comparison's page

def compared(standin: Standin, plan: dict, not_run: list[str]) -> None:
    """The change page's comparison, with these scenarios not run. A comparison has its plan's
    name, so this plan is filed under it."""
    d.comparison(standin, SWAP)["tested"]["not_run"] = list(not_run)
    standin.put_plan({**plan, "name": SWAP, "job": SWAP})


@pytest.mark.parametrize(("left", "conversations", "said"), [
    (["sc-slow", "sc-costly"], 66, "sc-slow, sc-costly were not run, as asked. They were not seen to reach this change, in 66 conversations recorded "
                                   "2026-12-10 to 2026-12-25. Those runs may be of older code."),
    (["sc-slow"], 32, "sc-slow was not run, as asked. It was not seen to reach this change, in 32 conversations recorded 2026-12-10 to 2026-12-25. "
                      "Those runs may be of older code."),
])
def test_a_comparisons_page_says_when_the_scenarios_it_did_not_run_were_not_seen(dash: Dash, standin: Standin, left: list[str], conversations: int,
                                                                                 said: str) -> None:
    compared(standin, smaller(standin, seen(*left, conversations=conversations)), left)
    page = dash.open(d.change_route(SWAP), ready="P2")
    ran = d.text_of(d.part(page, "what-ran"))
    assert ran.count(said) == 1, ran
    assert set(days_of(d.part(page, "what-ran"))) == {"2026-12-10", "2026-12-25"}
    assert "used what the edit touches" not in d.main_text(page)


def test_a_comparisons_page_whose_plan_named_its_scenarios_gives_no_reason_for_the_rest(dash: Dash, standin: Standin) -> None:
    """A person chose them: the page says they were not run, and nothing of their reach."""
    left = ["sc-slow", "sc-costly"]
    dated = smaller(standin, seen(*left, conversations=66))
    compared(standin, dated, left)
    assert "2026-12-10" in d.text_of(d.part(dash.open(d.change_route(SWAP), ready="P2"), "what-ran"))
    named = d.planned(standin, scenarios=[one for one in EVERY if one not in left], leaves_out=dated["leaves_out"], not_seen=dated["not_seen"])
    compared(standin, named, left)
    ran = d.text_of(d.part(dash.open(d.change_route(SWAP), ready="P2"), "what-ran"))
    assert "sc-slow, sc-costly were not run." in ran and "not seen" not in ran, ran


# ================================================================ plans kept with no figures

@pytest.mark.parametrize("missing", [True, False], ids=["with no such key", "with null"])
def test_a_plan_kept_with_no_figures_is_shown_with_no_date(dash: Dash, standin: Standin, missing: bool) -> None:
    """The plan as it was kept, and as a server gives it, with the key `null`."""
    plan = kept("cs-agents-compare-16")
    assert "not_seen" not in plan and len(plan["leaves_out"]) == 5
    plan["expires_at"] = d.planned(standin)["expires_at"]
    if not missing:
        plan["not_seen"] = None
    standin.put_plan(plan)
    page = opened(dash, plan)
    left = d.text_of(d.part(page, "leaves-out"))
    assert left.startswith("5 scenarios are left out. They were not seen to reach this change in recorded runs. Those runs may be of older code."), left
    assert DAY.findall(left) == [] and "undefined" not in d.main_text(page) and "null" not in left and "NaN" not in left
    assert d.part(page, "not-seen").count() == 0
    assert left.count("not seen in recorded runs") == 5


def test_an_experiment_kept_with_no_figures_says_nothing_untrue_of_what_it_left_out(dash: Dash, standin: Standin) -> None:
    """Six are left out: five were not seen, and the reach of one is not known."""
    plan = kept("cs-agents-experiment-1")
    assert [one["outcome"] for one in plan["leaves_out"]].count("unknown") == 1 and len(plan["leaves_out"]) == 6
    standin.put_plan(plan)
    left = d.text_of(d.part(opened(dash, plan), "leaves-out"))
    assert left.startswith("6 scenarios are left out.") and "They were not seen" not in left, left
    assert "sc-flaky not known" in left and left.count("not seen in recorded runs") == 5 and "clear" not in left, left


def test_a_comparison_kept_with_no_figures_is_shown_with_no_date(dash: Dash, standin: Standin) -> None:
    plan = kept("cs-agents-compare-13")
    left = [one["scenario"] for one in plan["leaves_out"]]
    compared(standin, plan, left)
    page = dash.open(d.change_route(SWAP), ready="P2")
    ran = d.text_of(d.part(page, "what-ran"))
    assert ran.count(f"{', '.join(left)} were not run. They were not seen to reach this change in recorded runs. Those runs may be of older code.") == 1, ran
    assert "undefined" not in ran and "null" not in ran and DAY.findall(ran) == []
