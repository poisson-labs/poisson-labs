"""Every page gives the same answer to "what got worse?" as the server's line above it: the same
conversations counted, the same scenario quoted, and `worse` wherever a scenario got worse.

`plant` lays a scenario's conversations over a recorded change, with Prove's cells of them, so the
counts on the page and the counts in Prove's document are of the same conversations. An outcome of
`None` is a conversation that ended in an error.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

import d_support as d
import test_d_experiment_result as experiments
from d_support import ROUTES, Dash, Standin

WORSE, SWAP = d.WORSE, d.SWAP
ONE, TWO = "refund-simple", "refund-partial"
R, E, W = "resolved", "escalated", "wrong_refund"
Pairs = list[tuple[str | None, str | None]]


def cell(prove: dict, event: str, scenario: str) -> dict:
    return next(one for one in prove["by_event"][event]["cells"] if one["config"]["scenario"] == scenario)


def plant(standin: Standin, name: str, scenario: str, pairs: Pairs, words: dict[str, str] | None = None, *, uncounted: bool = False) -> None:
    """These conversations of `scenario`, before and after, and Prove's cell of each outcome. `words`
    holds the word of an outcome that moved; every other is `unchanged`."""
    given = words or {}
    rows = standin.lists[f"/comparisons/{name}/rows"]["items"]
    mine = next(one for one in rows if one["scenario"] == scenario)
    planted = []
    for n, ends in enumerate(pairs):
        one = d.clone(mine)
        one["seed"] = 101 + n
        for side, outcome in zip(("before", "after"), ends, strict=True):
            one[side].update(outcome=outcome, row=f"row_{side}{scenario}{n}", replicate=n)
        planted.append(one)
    rows[:] = [one for one in rows if one["scenario"] != scenario] + planted
    both = [(a, b) for a, b in pairs if a is not None and b is not None]
    gave = [[one for one in side if one is not None] for side in zip(*pairs)]

    def lay(record: dict) -> None:
        prove = record.get("prove")
        if not isinstance(prove, dict):
            return
        for event in prove["by_event"]:
            held = cell(prove, event, scenario)
            a, b = (sum(one[n] == event for one in both) for n in (0, 1))
            word = given.get(event, "unchanged")
            held.update(events_a=gave[0].count(event), n_a=len(gave[0]), events_b=gave[1].count(event), n_b=len(gave[1]), pairs=len(both), verdict=word,
                        holm=word != "unchanged" and not uncounted, holm_one_sided=word != "unchanged" and not uncounted,
                        direction="higher" if b > a else "lower" if b < a else "unchanged")
            for side, events in (("a", a), ("b", b)):
                held[f"rate_{side}"] = held[f"events_{side}"] / max(1, held[f"n_{side}"])
                held[f"share_{side}"] = {"value": events / len(both)} if both else None
        coverage = [one for one in prove.get("coverage") or [] if one["config"]["scenario"] != scenario]
        lost = {f"no_outcome_{side}": sum(one[n] is None for one in pairs) for n, side in enumerate("ab")}
        prove["coverage"] = [*coverage, {"config": {"scenario": scenario}, "rows_a": len(pairs), "rows_b": len(pairs), **lost}]
        if not both:
            for panel in prove["by_event"].values():
                panel["cells"] = [one for one in panel["cells"] if one["config"]["scenario"] != scenario]

    d.everywhere(standin, name, lay)


def quiet(standin: Standin, name: str) -> None:
    """The change, with no scenario of it marked."""
    def still(record: dict) -> None:
        if isinstance(record.get("prove"), dict):
            for panel in record["prove"]["by_event"].values():
                for one in panel["cells"]:
                    one.update(verdict="unchanged", holm=False, holm_one_sided=False)

    d.everywhere(standin, name, still)


def verdict(standin: Standin, name: str, word: str) -> None:
    def said(record: dict) -> None:
        record["verdict"] = word
        if isinstance(record.get("prove"), dict):
            record["prove"]["verdict"] = word

    d.everywhere(standin, name, said)


def row_of(page: Any, scenario: str) -> Any:
    return page.locator(f'main tr[data-row="{scenario}"]').first


def words_of(place: Any) -> str:
    return " ".join(d.text_of(place).split())


def drawn(place: Any, side: str = "after") -> list[tuple[str, str]]:
    cells = place.locator(f'[data-piece="cells"][data-side="{side}"] [data-cell]')
    return [(cells.nth(n).get_attribute("data-outcome"), (cells.nth(n).get_attribute("title") or "").partition(": ")[2]) for n in range(cells.count())]


# ---------------------------------------------------------------- conversations that ended in an error

#: Of six conversations a side, two gave no result after the change. Of the four pairs, resolved rose
#: from 2 to 3; of each side's own it is 4 of 6, then 3 of 4.
LOST: Pairs = [(R, None), (R, None), (R, R), (R, R), (E, R), (E, E)]


def test_a_changes_page_counts_the_conversations_that_gave_a_result_on_both_sides(dash: Dash, standin: Standin) -> None:
    quiet(standin, WORSE)
    plant(standin, WORSE, ONE, LOST, {R: "safer"})
    row = row_of(dash.open(d.change_route(WORSE), ready="P2"), ONE)
    said = words_of(row)
    assert "the baseline · 2 of 4 resolved" in said and "this change · 3 of 4 resolved" in said, said
    assert words_of(row.locator('[data-piece="moved"]')) == "1 more resolved"


def test_a_conversation_that_ended_in_an_error_is_drawn_and_named_as_that(dash: Dash, standin: Standin) -> None:
    quiet(standin, WORSE)
    plant(standin, WORSE, ONE, LOST)
    row = row_of(dash.open(d.change_route(WORSE), ready="P2"), ONE)
    assert drawn(row) == [("error", "an error"), ("error", "an error"), ("resolved", R), ("resolved", R), ("resolved", R), ("not-resolved", E)]
    cells = row.locator('[data-piece="cells"][data-side="after"] [data-cell]')
    colours = {drawn(row)[n][0]: d.colour(cells.nth(n), "background-color") for n in range(cells.count())}
    assert len(set(colours.values())) == 3, colours
    assert cells.first.get_attribute("href"), "it can still be opened"


def test_the_line_over_the_squares_says_what_each_colour_is(dash: Dash, standin: Standin) -> None:
    quiet(standin, WORSE)
    plant(standin, WORSE, ONE, LOST)
    page = dash.open(d.change_route(WORSE), ready="P2")
    head = words_of(d.part(page, "every-conversation").locator(".sh"))
    assert "pale where it resolved, orange where it did not, grey where it ended in an error, hollow where it was not run" in head, head
    square = row_of(page, ONE).locator('[data-cell][data-outcome="error"]').first
    assert d.colour(square, "background-color") == d.TOKENS["light"]["neutral"], "it is not grey"


def test_a_conversation_on_one_side_alone_is_not_counted_where_prove_compared_pairs(dash: Dash, standin: Standin) -> None:
    """No conversation ended in an error. Two of the baseline's have no other side: 2 to 1 of 3 pairs
    and, of each side's own, 4 of 5 then 1 of 3."""
    for name in (WORSE, SWAP):
        quiet(standin, name)
        plant(standin, name, ONE, [(R, R), (R, E), (E, E)], {R: "worse"})
        rows = standin.lists[f"/comparisons/{name}/rows"]["items"]
        for n in (3, 4):
            alone = d.clone(next(one for one in rows if one["scenario"] == ONE))
            alone.update(seed=101 + n, after=None)
            alone["before"].update(row=f"row_before{ONE}{n}", replicate=n, outcome=R)
            rows.append(alone)
    said = words_of(row_of(dash.open(d.change_route(WORSE), ready="P2"), ONE))
    assert "the baseline · 2 of 3 resolved" in said and "this change · 1 of 3 resolved" in said, said
    assert "2 of 3 → 1 of 3 resolved" in words_of(row_of(dash.open(ROUTES["P6"], ready="P6"), ONE))
    page = dash.open(ROUTES["P7"], ready="P7")
    assert "1 of 3 resolved · the baseline 2 of 3 resolved" in words_of(d.fact(page, "resolved"))


def test_the_scenarios_page_counts_as_the_server_does(dash: Dash, standin: Standin) -> None:
    quiet(standin, SWAP)
    plant(standin, SWAP, ONE, LOST, {R: "safer"})
    row = row_of(dash.open(ROUTES["P6"], ready="P6"), ONE)
    assert "2 of 4 → 3 of 4 resolved" in words_of(row), words_of(row)
    assert ("error", "an error") in drawn(row)
    assert "3 of 4" in (row.locator('[data-piece="across"]').get_attribute("aria-label") or "")


def test_a_scenarios_page_counts_as_the_server_does(dash: Dash, standin: Standin) -> None:
    quiet(standin, SWAP)
    plant(standin, SWAP, ONE, LOST, {R: "safer"})
    page = dash.open(ROUTES["P7"], ready="P7")
    assert "3 of 4 resolved · the baseline 2 of 4 resolved" in words_of(d.fact(page, "resolved"))
    assert "1 of 4" in words_of(d.fact(page, "not-resolved"))
    row = page.locator(f'main tr[data-row="{SWAP}"]').first
    assert "3 of 4 resolved" in words_of(row) and "1 more resolved" in words_of(row), words_of(row)
    failed = page.locator("main .sheet", has_text="The conversations that did not resolve").last
    assert "not recorded" not in words_of(failed) and failed.locator("tbody tr").count() == 1


def test_a_baselines_conversation_that_ended_in_an_error_is_named_as_that(dash: Dash, standin: Standin) -> None:
    held = next(one for one in d.rows_of(standin, d.BASE) if one["scenario"] == ONE)
    held["outcome"] = None
    row = row_of(dash.open(ROUTES["P6"], ready="P6"), ONE)
    assert ("error", "an error") in drawn(row, "before")


@pytest.mark.parametrize("pairs", [[(R, None)] * 3, [(R, None), (None, R)]], ids=["none after", "none in common"])
def test_a_scenario_with_nothing_to_compare_has_no_count_and_no_word(dash: Dash, standin: Standin, pairs: Pairs) -> None:
    """It ran, so it is not said to be not run; and it is not among those with no significant change."""
    quiet(standin, SWAP)
    plant(standin, SWAP, ONE, pairs)
    for name in ("P2", "P6"):
        page = dash.open(d.change_route(SWAP) if name == "P2" else ROUTES[name], ready=name)
        said = words_of(row_of(page, ONE))
        assert "not counted" in said and "no word for this scenario" in said, said
        assert "no significant change" not in said and "not run" not in said and "0 of 0" not in said, said
    page = dash.open(ROUTES["P7"], ready="P7")
    said = words_of(page.locator(f'main tr[data-row="{SWAP}"]').first)
    assert "no word for this scenario" in said and "not run" not in said, said


def test_moved_and_fell_are_of_the_same_counts(dash: Dash, standin: Standin) -> None:
    """Prove marks a rise it does not count: 2 to 3 of 4 pairs. Of each side's own, 5 of 7 then 3 of
    5 is a fall."""
    quiet(standin, WORSE)
    plant(standin, WORSE, ONE, [(R, None), (R, None), (R, None), (R, R), (R, R), (E, R), (E, E), (None, E)], {R: "safer"}, uncounted=True)
    row = row_of(dash.open(d.change_route(WORSE), ready="P2"), ONE)
    assert words_of(row.locator('[data-piece="moved"]')) == "1 more resolved"
    assert words_of(row.locator('[data-piece="unclear"]')) == "resolved rose, but not clearly enough to count as safer."


def test_how_sure_counts_the_pairs_its_test_is_of(dash: Dash, standin: Standin) -> None:
    quiet(standin, WORSE)
    plant(standin, WORSE, ONE, LOST, {R: "safer"})
    page = dash.open(d.change_route(WORSE) + "?stats=1", ready="P2")
    row = d.part(page, "stats").locator("tbody tr", has_text=ONE).filter(has_text=R).first
    assert words_of(row.locator('[data-piece="own-count"]')) == "2 of 4 → 3 of 4"
    assert "0.5 → 0.75" in words_of(row), words_of(row)


# ---------------------------------------------------------------- a scenario that got worse on any outcome

BOTH: Pairs = [(E, R), (E, R), (E, W), (E, W), (R, W), (R, R)]     # resolved 2 to 3, wrong_refund 0 to 3


def test_a_scenario_that_got_worse_on_any_outcome_has_no_badge_safer(dash: Dash, standin: Standin) -> None:
    quiet(standin, SWAP)
    plant(standin, SWAP, ONE, BOTH, {R: "safer", W: "worse"})
    for name, place in (("P2", f'main tr[data-row="{ONE}"]'), ("P6", f'main tr[data-row="{ONE}"]'), ("P7", f'main tr[data-row="{SWAP}"]')):
        page = dash.open(d.change_route(SWAP) if name == "P2" else ROUTES[name], ready=name)
        badges = [" ".join(one.split()) for one in page.locator(place).first.locator(".badge").all_inner_texts()]
        assert any("worse" in one for one in badges) and not any("safer" in one for one in badges), (name, badges)
    page = dash.open(ROUTES["P1"], ready="P1")
    strip = page.locator(f'[data-row="{SWAP}"] [data-piece="strip"] i[title^="{ONE}:"]').first
    assert strip.get_attribute("title") == f"{ONE}: worse" and strip.get_attribute("data-tone") == "worse"


# ---------------------------------------------------------------- the quoted conversation, and the button

def test_the_quote_and_the_button_are_of_the_first_scenario_counted(dash: Dash, standin: Standin) -> None:
    """Prove marks two scenarios worse and counts the second."""
    quiet(standin, WORSE)
    plant(standin, WORSE, ONE, [(R, E), (R, R), (R, R)], {R: "worse"}, uncounted=True)
    plant(standin, WORSE, TWO, [(R, R), (R, E), (R, E)], {R: "worse"})
    page = dash.open(d.change_route(WORSE), ready="P2")
    quoted = d.part(page, "pair")
    assert (quoted.get_attribute("data-scenario"), quoted.get_attribute("data-seed")) == (TWO, "102")
    button = page.locator("main a", has_text="Read a failing conversation").first.get_attribute("href") or ""
    assert button == d.part(page, "open-conversation").get_attribute("href") and TWO in button


def test_a_scenario_worse_on_another_outcome_is_quoted_by_a_conversation_that_ended_in_it(dash: Dash, standin: Standin) -> None:
    """`resolved` held. `wrong_refund` rose: the pair quoted is one that ended in it, and neither one
    that stopped resolving nor one that ended in an error."""
    quiet(standin, WORSE)
    plant(standin, WORSE, TWO, [(R, E), (R, None), (E, R), (E, W), (E, W)], {W: "worse"})
    page = dash.open(d.change_route(WORSE), ready="P2")
    quoted = d.part(page, "pair")
    assert quoted.count() == 1, "nothing is quoted"
    assert (quoted.get_attribute("data-scenario"), quoted.get_attribute("data-seed")) == (TWO, "104")
    button = page.locator("main a", has_text="Read a failing conversation").first.get_attribute("href")
    assert button == d.part(page, "open-conversation").get_attribute("href")


# ---------------------------------------------------------------- a run that was too small

def test_a_run_too_small_for_its_errors_points_at_them(dash: Dash, standin: Standin) -> None:
    """The chat's next step for it is `/where` with the scenario that lost the conversation."""
    verdict(standin, d.TOO_SMALL, "too small to tell")
    quiet(standin, d.TOO_SMALL)
    scenario = standin.lists[f"/comparisons/{d.TOO_SMALL}/rows"]["items"][0]["scenario"]
    plant(standin, d.TOO_SMALL, scenario, [(R, R), (E, E), (R, None)])
    page = dash.open(d.change_route(d.TOO_SMALL), ready="P2")
    assert page.locator("main", has_text="Plan a larger run").count() == 0
    link = page.locator("main a", has_text="See where it fails").first
    assert (link.get_attribute("href") or "").endswith(f"?tab=scenarios&scenario={scenario}")


def test_a_run_too_small_that_lost_none_points_at_a_larger_one(dash: Dash, standin: Standin) -> None:
    quiet(standin, d.TOO_SMALL)
    scenario = standin.lists[f"/comparisons/{d.TOO_SMALL}/rows"]["items"][0]["scenario"]
    plant(standin, d.TOO_SMALL, scenario, [(R, R), (E, E), (R, R)])
    page = dash.open(d.change_route(d.TOO_SMALL), ready="P2")
    assert page.locator("main button", has_text="Plan a larger run").count() == 1


# ---------------------------------------------------------------- an experiment's page

@pytest.mark.parametrize(("lost", "said"), [
    ({"b": [0]}, ["1 of 1 resolved", "0 of 1 resolved"]),
    ({"a": [0], "b": [1]}, ["not counted", "not counted"]),
], ids=["one side's", "none in common"])
def test_an_experiments_page_counts_the_conversations_that_gave_a_result_on_both_sides(
        dash: Dash, standin: Standin, lost: dict[str, list[int]], said: list[str]) -> None:
    """Each side ran two. `lost` are those that ended in an error."""
    experiments.experiment(standin)
    for side, at in lost.items():
        mine = [one for one in d.rows_of(standin, f"{experiments.NAME}-{side}") if one["scenario"] == ONE]
        for n in at:
            mine[n]["outcome"] = None
    page = dash.open(d.run_route(experiments.NAME), ready="P4")
    row = d.part(page, "sides").locator(f'tr[data-row="{ONE}"]')
    assert [words_of(row.locator(f'td[data-side="{side}"] [data-piece="count"]')) for side in "ab"] == said
    assert row.locator("[data-cell]").count() == 4, "each is drawn"


def word_in_an_experiment(dash: Dash, standin: Standin, marks: dict[str, tuple[str, bool]]) -> str:
    """The word beside `refund-simple`, where Prove gives each outcome this word, counted or not."""
    record = experiments.experiment(standin)
    for event, panel in record["prove"]["by_event"].items():
        panel["kind"] = "success" if event == R else "failure"
        for one in panel["cells"]:
            word, counts = marks.get(event, ("unchanged", False)) if one["config"]["scenario"] == ONE else ("unchanged", False)
            one.update(verdict=word, holm=counts, holm_one_sided=counts)
    page = dash.open(d.run_route(experiments.NAME))
    sides = d.part(page, "sides")
    sides.wait_for()
    return words_of(d.part(page, "word", sides.locator(f'tr[data-row="{ONE}"]')))


@pytest.mark.parametrize(("marks", "said"), [
    ({W: ("worse", True)}, "worse on wrong_refund"),
    ({R: ("safer", True), W: ("worse", True)}, "worse safer, worse on wrong_refund"),
    ({R: ("worse", True)}, "worse"),
    ({}, "unchanged"),
], ids=["on another outcome", "on one of two", "on the success", "nowhere"])
def test_an_experiment_gives_each_scenario_the_word_that_is_counted(dash: Dash, standin: Standin, marks: dict, said: str) -> None:
    assert word_in_an_experiment(dash, standin, marks) == said


def test_an_experiment_does_not_call_a_scenario_worse_by_a_mark_that_is_not_counted(dash: Dash, standin: Standin) -> None:
    said = word_in_an_experiment(dash, standin, {R: ("worse", False)})
    assert re.fullmatch(r"no significant change: resolved (fell|rose), but not clearly enough to count as worse\.", said), said
