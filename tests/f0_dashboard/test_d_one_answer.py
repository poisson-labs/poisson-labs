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
