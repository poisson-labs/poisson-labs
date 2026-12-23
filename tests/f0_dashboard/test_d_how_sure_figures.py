"""Opened, "How sure" is a table a person can read.

It showed Prove's figures as long as Prove gives them, such as 0.9999999999999999, and ran off
a window 1440 wide. A figure longer than four decimals is shown to three, with the whole figure,
as Prove gave it, in its title and in `data-figure`. A figure that three decimals would put on 0
or on 1 without its being 0 or 1 is shown as below or above the nearest figure of three
decimals. A p or a q is never rounded onto the level it is read at, or across it. The table
fits its sheet at a window 1440 wide and at 1024.

Held on the stand-in API in each engine.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

import d_support as d
from d_support import SWAP, Dash, Standin


LONG = {"rate_a": 0.9999999999999999, "rate_b": 0.03225806451612903, "ci_lo": -0.24705993650297076, "ci_hi": 0.17208467095648076,
        "p": 1.2e-12, "q": 0.0312345678, "mde_fall": 0.4721934576723451}


def long_figures(standin: Standin, **more: Any) -> None:
    def change(record: dict) -> None:
        prove = record.get("prove")
        if not isinstance(prove, dict):
            return
        prove["q"] = 0.05
        for held in prove["by_event"].values():
            for cell in held["cells"]:
                cell.update(LONG, **more)

    d.everywhere(standin, SWAP, change)


def stats(page: Any) -> Any:
    return d.part(page, "stats")


def figures(page: Any) -> list[dict]:
    return stats(page).locator("tbody [data-figure]").evaluate_all("fs => fs.map(f => ({shown: f.innerText.trim(), whole: f.dataset.figure, title: f.title}))")


def test_how_sure_shows_no_figure_longer_than_a_person_reads(dash: Dash, standin: Standin) -> None:
    """No figure in the table has more than four digits after its point, and each long one keeps
    its whole value, as Prove gave it, in its title."""
    long_figures(standin)
    page = dash.open(d.change_route(SWAP) + "?stats=1", ready="P2")
    text = d.text_of(stats(page).locator("tbody"))
    assert not re.search(r"\d\.\d{5,}", text), re.findall(r"\S*\d\.\d{5,}\S*", text)[:5]
    held = figures(page)
    for whole in (repr(LONG[key]) for key in ("rate_a", "rate_b", "ci_lo", "ci_hi", "q", "mde_fall")):
        mine = [one for one in held if one["whole"] == whole]
        assert mine and all(one["title"] == whole for one in mine), f"{whole} is not kept whole: {held[:6]}"


def test_a_figure_is_never_rounded_onto_0_or_1(dash: Dash, standin: Standin) -> None:
    """0.9999999999999999 is not shown as 1, nor 0.0000000000012 as 0: each reads as above or
    below the nearest figure of three decimals. An exact 0 or 1 still reads 0 or 1."""
    long_figures(standin)
    page = dash.open(d.change_route(SWAP) + "?stats=1", ready="P2")
    by = {one["whole"]: one["shown"] for one in figures(page)}
    assert by["0.9999999999999999"] == ">0.999", by["0.9999999999999999"]
    assert by["1.2e-12"] == "<0.001", by["1.2e-12"]
    long_figures(standin, rate_a=1, rate_b=0, p=1)
    page = dash.open(d.change_route(SWAP) + "?stats=1", ready="P2")
    rate = d.words(stats(page).locator("tbody tr").first.locator("td").nth(4).inner_text())
    assert rate == "1 → 0", rate


@pytest.mark.parametrize("q,reads", [(0.04996, "0.04996"), (0.0500004, "0.0500004"), (0.0312345678, "0.031"), (0.05, "0.05"), (0.7123456, "0.712")],
                         ids=["just under the level", "just over the level", "well under", "the level itself", "well over"])
def test_a_q_is_never_rounded_across_the_level_it_is_read_at(dash: Dash, standin: Standin, q: float, reads: str) -> None:
    """Read at q 0.05, a q of 0.04996 is not shown as 0.050: a figure that three decimals would
    put on the level, or on its other side, is shown with the decimals that keep it where it is."""
    long_figures(standin, q=q)
    page = dash.open(d.change_route(SWAP) + "?stats=1", ready="P2")
    shown = d.words(stats(page).locator("tbody tr").first.locator("td").nth(7).inner_text())
    assert shown == reads, shown
    assert (float(shown) < 0.05) == (q < 0.05) and (float(shown) == 0.05) == (q == 0.05)


@pytest.mark.parametrize("width", [1440, 1024])
def test_how_sure_cuts_no_column_off(dash: Dash, standin: Standin, width: int) -> None:
    """With Prove's long figures in every cell, the table is no wider than the space it has, at
    a window 1440 wide and at 1024, and the page does not scroll sideways."""
    long_figures(standin)
    page = dash.open(d.change_route(SWAP) + "?stats=1", ready="P2", width=width)
    sizes = stats(page).locator(".scroll").evaluate("box => [box.scrollWidth, box.clientWidth]")
    assert sizes[0] <= sizes[1] + 1, f"the table is {sizes[0]} wide in {sizes[1]} at a window of {width}"
    last = d.box(stats(page).locator("thead th").last)
    assert last["x"] + last["w"] <= width, last
    assert not d.scrolls_sideways(page)
