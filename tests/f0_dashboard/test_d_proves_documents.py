"""The statistics table and the baseline's page read Prove's documents as Prove prints them.

Prove's `diff/1` gives a cell `n_a` and `n_b`, `pairs` (under the paired test), `ci_lo` and `ci_hi`,
`q`, a `verdict` word, `holm` and `mde_power`; at the top, `q` is the level the comparison was read
at and `method_chosen` says who chose the method (`default` or `named`). A finished sweep's
`sweep/1` holds the run's own cells under `baseline.by_event.<event>.cells`. A page that looks for
other keys shows "not given" beside a value Prove gave.
"""

from __future__ import annotations

import re
from typing import Any, Callable

import d_support as d
from d_support import BASE, ROUTES, SWAP, Dash, Standin

EVENT = "resolved"
COLUMNS = ("scenario", "event", "pairs", "resolved", "rate", "interval", "p", "q", "fall", "prove")


def alter_prove(standin: Standin, change: Callable[[dict], None]) -> None:
    """Change the model swap's `diff/1` wherever the stand-in holds it."""
    def visit(record: dict) -> None:
        if isinstance(record.get("prove"), dict):
            change(record["prove"])

    d.everywhere(standin, SWAP, visit)


def cell_of(prove: dict, scenario: str = d.SCENARIO, event: str = EVENT) -> dict:
    return next(c for c in prove["by_event"][event]["cells"] if c["config"]["scenario"] == scenario)


def stats_rows(page: Any) -> list[dict[str, str]]:
    rows = d.part(page, "stats").locator("tbody tr")
    return [dict(zip(COLUMNS, (d.words(t) for t in rows.nth(i).locator("td").all_inner_texts()))) for i in range(rows.count())]


def stats_row(page: Any, scenario: str = d.SCENARIO, event: str = EVENT) -> dict[str, str]:
    return next(r for r in stats_rows(page) if r["scenario"] == scenario and r["event"] == event)


def legend(page: Any, key: str) -> str:
    return d.text_of(d.part(page, "stats").locator(f'[data-stat="{key}"]'))


def test_the_statistics_show_the_values_prove_gave_each_cell(dash: Dash, standin: Standin) -> None:
    """A row shows Prove's `pairs`, `ci_lo` to `ci_hi`, `q` and the cell's `verdict` word."""
    def change(prove: dict) -> None:
        prove["method"] = "mcnemar_bh"
        cell_of(prove).update(n_a=5, n_b=7, pairs=4, ci_lo=-0.125, ci_hi=0.875, q=0.031, verdict="higher", holm=True)

    alter_prove(standin, change)
    page = dash.open(ROUTES["P2"] + "?stats=1", ready="P2")
    row = stats_row(page)
    assert d.numbers_in(row["pairs"]) == ["4"], row
    assert "-0.125" in row["interval"].replace("−", "-") and "0.875" in row["interval"], row
    assert d.numbers_in(row["q"]) == ["0.031"], row
    assert "higher" in row["prove"], row


def test_two_separate_samples_show_each_sides_count(dash: Dash, standin: Standin) -> None:
    """Under a test of two separate samples there are no pairs: the row shows `n_a` and `n_b`."""
    def change(prove: dict) -> None:
        prove["method"] = "fisher_bh"
        for cell in prove["by_event"][EVENT]["cells"]:
            cell.update(n_a=5, n_b=7, pairs=None)

    alter_prove(standin, change)
    page = dash.open(ROUTES["P2"] + "?stats=1", ready="P2")
    assert d.numbers_in(stats_row(page)["pairs"]) == ["5", "7"]


def test_no_row_says_not_given_or_not_flagged_where_prove_gave_the_value(dash: Dash, standin: Standin) -> None:
    """Every cell of the fixture's document holds its counts, interval, `q` and `verdict`."""
    page = dash.open(ROUTES["P2"] + "?stats=1", ready="P2")
    rows = stats_rows(page)
    cells = [c for panel in d.comparison(standin)["prove"]["by_event"].values() for c in panel["cells"]]
    assert len(rows) == len(cells) and rows
    for row in rows:
        for column in ("pairs", "interval", "q", "prove"):
            assert "not given" not in row[column], row
        assert "not flagged" not in row["prove"], row


def test_a_cell_flagged_and_not_counted_shows_its_verdict_word(dash: Dash, standin: Standin) -> None:
    """A cell Prove flagged shows Prove's word for it, whether or not `holm` counts it in the verdict."""
    def change(prove: dict) -> None:
        cell_of(prove).update(verdict="higher", holm=False)

    alter_prove(standin, change)
    page = dash.open(ROUTES["P2"] + "?stats=1", ready="P2")
    shown = stats_row(page)["prove"]
    assert "higher" in shown and "not flagged" not in shown, shown


def test_the_legend_shows_the_level_the_method_and_the_power(dash: Dash, standin: Standin) -> None:
    """Under the table: `q` is the level, `method_chosen` says who chose the method, the power is
    the cells' `mde_power`, and the two runs are `runs`. The contract fixture's `diff/1` is Prove
    0.5.0's layout, which has no `runs` (Prove prints it from 0.6.0, the lab's floor), so the test
    lays the two runs as Prove prints them, as it lays the other three."""
    def change(prove: dict) -> None:
        prove["q"] = 0.1
        prove["method_chosen"] = "named"
        prove["runs"] = {"a": "prove-run-base-1", "b": "prove-run-arm-12"}
        for panel in prove["by_event"].values():
            for cell in panel["cells"]:
                cell["mde_power"] = 0.9

    alter_prove(standin, change)
    page = dash.open(ROUTES["P2"] + "?stats=1", ready="P2")
    assert d.numbers_in(legend(page, "level")) == ["0.1"], legend(page, "level")
    assert "named" in legend(page, "method") and "0.1" not in legend(page, "method")
    assert d.numbers_in(legend(page, "power")) == ["0.9"], legend(page, "power")
    assert "prove-run-base-1" in legend(page, "runs") and "prove-run-arm-12" in legend(page, "runs"), legend(page, "runs")
    assert "not given" not in d.text_of(d.part(page, "stats").locator(".legendrow"))


def test_the_legend_says_when_prove_chose_the_method(dash: Dash, standin: Standin) -> None:
    page = dash.open(ROUTES["P2"] + "?stats=1", ready="P2")
    assert d.comparison(standin)["prove"]["method_chosen"] == "default"
    assert "default" in legend(page, "method")


# ---------------------------------------------------------------- the baseline's page

def test_the_baselines_page_lists_the_scenarios_of_proves_own_cells(dash: Dash, standin: Standin) -> None:
    """A scenario Prove's finished sweep holds a cell for is listed, though no conversation of it is."""
    held = standin.get(f"/systems/{d.S}/baseline")["prove"]["baseline"]["by_event"]
    assert all(any(c["config"]["scenario"] == "address-change" for c in panel["cells"]) for panel in held.values())
    listed = standin.lists[f"/runs/{BASE}/rows"]
    listed["items"] = [item for item in listed["items"] if item["scenario"] != "address-change"]
    page = dash.open(ROUTES["P5"], ready="P5")
    row = page.locator('main [data-row="address-change"]')
    assert row.count() == 1, "a scenario of Prove's cells is not listed"
    assert "none listed" in d.text_of(row)
    assert "4 scenarios" in d.text_of(d.fact(page, "simulated"))


def test_a_baseline_document_with_no_cells_lists_the_scenarios_of_its_conversations(dash: Dash, standin: Standin) -> None:
    """Prove 0.5.0's finished sweep holds no `baseline`: the page lists the scenarios its conversations ran."""
    def older(body: dict, seen: Any) -> None:
        body["prove"].pop("baseline", None)

    standin.alter("GET", f"/systems/{d.S}/baseline", older)
    page = dash.open(ROUTES["P5"], ready="P5")
    ran = {row["scenario"] for row in d.rows_of(standin, BASE)}
    assert sorted(page.locator("main tbody [data-row]").evaluate_all("rs => rs.map(r => r.dataset.row)")) == sorted(ran)


# ---------------------------------------------------------------- a cell's word

STEADY = "address-change"                     # no comparison of the fixture moved it: every cell of it is `unchanged`


def test_a_scenario_whose_cells_prove_calls_unchanged_is_steady(dash: Dash, standin: Standin) -> None:
    """Prove gives every cell a word, and `unchanged` is its word for a cell that did not move:
    the scenario's badge reads "no significant change" with the number of the newest change that
    was read, and no change is named as having moved it."""
    for name in [c["name"] for c in standin.lists[f"/systems/{d.S}/comparisons"]["items"]]:
        prove = d.comparison(standin, name).get("prove")
        for panel in (prove or {}).get("by_event", {}).values():
            assert all(c["verdict"] == "unchanged" for c in panel["cells"] if c["config"]["scenario"] == STEADY)
    page = dash.open(f"/{d.S}/scenarios/{STEADY}", ready="P7")
    assert re.fullmatch(r"no significant change in #\d+", d.text_of(d.part(page, "badge").first))
    assert "moved it" not in d.main_text(page)


def test_a_scenario_moved_in_a_later_event_reads_that_cells_word(dash: Dash, standin: Standin) -> None:
    """The word is the first cell of the scenario that moved, in the order of Prove's events: an
    `unchanged` cell of an earlier event does not hide it."""
    def change(prove: dict) -> None:
        events = list(prove["by_event"])
        for event in events:
            cell_of(prove, STEADY, event)["verdict"] = "unchanged"
        cell_of(prove, STEADY, events[-1]).update(verdict="worse", holm=True)

    alter_prove(standin, change)
    page = dash.open(f"/{d.S}/scenarios/{STEADY}", ready="P7")
    badge = d.part(page, "badge").first
    assert d.text_of(badge) == "worse in #12" and badge.get_attribute("data-tone") == "worse"
