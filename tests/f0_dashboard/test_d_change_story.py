"""The change page in the story's order, for every system (KD.69), and which of Prove's fields
says a row is counted in the verdict.

The page, top to bottom: the edit, what ran, what it did, where it lands, every conversation,
then the band of details. "How sure" is closed until asked for and holds the statistics, Prove's
sentences and the one detection limit. A system that is not a demo has no banner and no next
block. These run against the stand-in API, on its recorded system (`cs-agents`, no demo record).

Pieces found here, beside the folder's list (`README.md`): `edit` (each changed line
`[data-diff="add"|"del"]`, and `edit-more`, the "Show all" button), `what-ran`, `what-it-did`
(in it `pair`, with `data-scenario` and `data-seed`), `rest-line`, `how-sure` (the button, with
`aria-expanded`), `every-conversation` (a row is `[data-row="<scenario id>"]`, and `reason` in a
row is the sentence beside "no significant change"), `demo-banner`, `next`.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

import d_support as d
from d_support import ROUTES, Dash, Standin
from test_d_proves_documents import alter_prove, cell_of, stats_row

SMALL_ONE = "A run this size can miss a small one."
REASON = "at {n} a side, chance alone moves a count this far"
POINTS = re.compile(r"(\d+(?:\.\d+)?) points")
STORY = ["edit", "what-ran", "what-it-did", "every-conversation"]


def rest_line(n: int) -> str:
    return f"The other {n:,} showed no significant change. {SMALL_ONE}"


def worse_page(dash: Dash, query: str = "") -> Any:
    return dash.open(d.change_route(d.WORSE) + query, ready="P2")


def pairs_of(standin: Standin, name: str) -> list[dict]:
    """The pairs the stand-in answers for a comparison's rows, in its order."""
    held: list[dict] = []
    standin.alter("GET", rf"/comparisons/{re.escape(name)}/rows", lambda body, seen: held.extend(d.clone(body.get("items") or [])) or None)
    return held


def give_a_diff(standin: Standin, name: str, lines: int) -> list[str]:
    """Have the comparison's diff answer hold one file with `lines` added lines."""
    added = [f"+    step_{i} = {i}  # a made-up line" for i in range(lines)]
    text = "\n".join(["--- a/agent/tools.py", "+++ b/agent/tools.py", f"@@ -1,0 +1,{lines} @@", *added]) + "\n"

    def change(body: dict, seen: Any) -> None:
        body["files"] = [{"path": "agent/tools.py", "text": text}]

    standin.alter("GET", rf"/comparisons/{re.escape(name)}/diff", change)
    return [line[1:].split() for line in added]


# ================================================================ KD.69: what the page holds, and in what order

def test_kd_69_the_page_tells_the_story_in_order_and_has_no_banner_or_next_block(dash: Dash, standin: Standin) -> None:
    """KD.69: on a system that is not a demo the change page holds the edit, what ran, what it
    did and every conversation, each once and in that order from the top, with the band of
    details below them; and it holds no demo banner and no next block."""
    give_a_diff(standin, d.WORSE, 3)
    page = worse_page(dash)
    tops = []
    for name in STORY:
        assert d.part(page, name).count() == 1, f"the page holds {d.part(page, name).count()} of {name}"
        tops.append(d.box(d.part(page, name))["y"])
    assert tops == sorted(tops) and len(set(tops)) == len(tops), dict(zip(STORY, tops))
    assert d.box(d.part(page, "band").first)["y"] > tops[-1], "the band of details is above the conversations"
    assert d.part(page, "demo-banner").count() == 0 and d.part(page, "next").count() == 0
    assert "keyless demo" not in d.main_text(page).lower() and "This was a demo" not in d.main_text(page)


def test_kd_69_the_edit_is_the_changes_diff_and_a_long_one_is_cut_at_40_lines(dash: Dash, standin: Standin) -> None:
    """KD.69: "The edit" shows the comparison's diff as the server gives it, added and removed
    lines only, under the file's name. A diff of more than 40 lines shows 40 and "Show all",
    which shows every line."""
    wanted = give_a_diff(standin, d.WORSE, 46)
    page = worse_page(dash)
    edit = d.part(page, "edit")
    assert "agent/tools.py" in d.text_of(edit)
    lines = edit.locator('[data-diff="add"]')
    assert lines.count() == 40 and edit.locator('[data-diff="del"]').count() == 0, lines.count()
    assert [t.lstrip("+").split() for t in lines.all_inner_texts()] == wanted[:40]
    more = d.part(page, "edit-more", edit)
    assert more.count() == 1 and d.words(more.inner_text()) == "Show all"
    more.click()
    assert [t.lstrip("+").split() for t in edit.locator('[data-diff="add"]').all_inner_texts()] == wanted


def test_kd_69_what_it_did_shows_the_pair_the_rows_give(dash: Dash, standin: Standin) -> None:
    """KD.69: "What it did" holds one pair: of the first scenario Prove called worse, in the
    comparison's own order, the first pair in the rows' order that ended in the success outcome
    before the change and not after it; with the server's own sentence of that scenario's counts
    before and after."""
    def ended_well_before(body: dict, seen: Any) -> None:
        # The recorded rows hold no conversation of the worse scenario that ended well before the
        # change: give it two, after one that did not.
        for pair in body.get("items") or []:
            if pair["scenario"] == "refund-simple" and pair["seed"] in (102, 103):
                pair["before"]["outcome"] = "resolved"

    standin.alter("GET", rf"/comparisons/{re.escape(d.WORSE)}/rows", ended_well_before)
    pairs = pairs_of(standin, d.WORSE)
    page = worse_page(dash)
    prove = d.comparison(standin, d.WORSE)["prove"]
    cells = prove["by_event"]["resolved"]["cells"]
    worse = [c for c in cells if c["verdict"] == "worse"]
    scenario = worse[0]["config"]["scenario"]
    first = next(p for p in pairs if p["scenario"] == scenario and p["before"]["outcome"] == "resolved" and p["after"]["outcome"] != "resolved")
    did = d.part(page, "what-it-did")
    pair = d.part(page, "pair", did)
    assert pair.count() == 1 and pair.get_attribute("data-scenario") == scenario and pair.get_attribute("data-seed") == str(first["seed"]), \
        (pair.get_attribute("data-scenario"), pair.get_attribute("data-seed"), scenario, first["seed"])
    said = d.text_of(did)
    assert f"{len(worse)} of {len(cells)} scenarios" in said, said
    counts = f"{scenario}: resolved fell from {worse[0]['events_a']} of {worse[0]['n_a']} to {worse[0]['events_b']} of {worse[0]['n_b']}."
    assert counts in said and any(line.startswith(counts) for line in d.wording(standin, d.WORSE)["lines"]), said


def test_kd_69_with_no_scenario_worse_it_holds_the_verdicts_sentence_and_no_pair(dash: Dash, standin: Standin) -> None:
    """KD.69: on a change where no scenario got worse, "What it did" holds the verdict's
    sentence and no conversation."""
    page = dash.open(d.change_route(d.NO_CHANGE), ready="P2")
    did = d.part(page, "what-it-did")
    assert did.count() == 1 and d.part(page, "pair", did).count() == 0
    assert d.words(d.comparison(standin, d.NO_CHANGE)["sentence"]) in d.text_of(did), d.text_of(did)


# ================================================================ KD.69: How sure

def test_kd_69_how_sure_is_closed_and_the_words_sentence_stands_outside_it(dash: Dash, standin: Standin) -> None:
    """KD.69: as the page opens, "How sure" is a closed button, the statistics are not shown, no
    figure of a limit and no outcome-by-outcome line is on the page, nothing says "Show the
    statistics", and the sentence that a run this size can miss a small change is shown beside
    the count of the scenarios with no verdict, in the server's words."""
    page = worse_page(dash)
    toggle = d.part(page, "how-sure")
    assert toggle.count() == 1 and d.words(toggle.inner_text()) == "How sure" and toggle.get_attribute("aria-expanded") == "false"
    assert d.part(page, "stats").count() == 0 and d.part(page, "stats-toggle").count() == 0
    text = d.main_text(page)
    assert not d.LIMIT_SENTENCE.search(text) and not POINTS.search(text), POINTS.search(text)
    assert "Show the statistics" not in text and "0 safer," not in text, text
    cells = d.comparison(standin, d.WORSE)["prove"]["by_event"]["resolved"]["cells"]
    unchanged = [c for c in cells if c["verdict"] not in ("worse", "safer")]
    assert d.text_of(d.part(page, "rest-line")) == rest_line(len(unchanged))
    assert rest_line(len(unchanged)) in d.wording(standin, d.WORSE)["lines"]
    held = d.comparison(standin, d.WORSE)["verdict"]
    assert held in [d.words(t) for t in d.part(page, "badge").all_inner_texts()], "the closed page does not show the verdict's word"
    assert text.count("not run.") <= 1


def test_kd_69_opened_how_sure_holds_proves_sentences_the_one_limit_and_the_table(dash: Dash, standin: Standin) -> None:
    """KD.69: opened, "How sure" shows the statistics: the server's fixed lines for the change
    with the limit sentence among them once, the outcome-by-outcome line, and the table, a row
    for each cell of Prove's document. The button then says it is open."""
    page = worse_page(dash)
    d.part(page, "how-sure").click()
    stats = d.part(page, "stats")
    stats.wait_for()
    assert d.part(page, "how-sure").get_attribute("aria-expanded") == "true"
    said = d.text_of(stats)
    lines = d.wording(standin, d.WORSE)["lines"]
    limit = next(line for line in lines if d.LIMIT_SENTENCE.fullmatch(line))
    assert said.count(limit) == 1 and len(d.LIMIT_SENTENCE.findall(d.main_text(page))) <= 1 and limit in d.main_text(page)
    comparison = d.comparison(standin, d.WORSE)
    assert d.words(comparison["sentence"]) in said, said
    cells = [c for panel in comparison["prove"]["by_event"].values() for c in panel["cells"]]
    assert stats.locator("tbody tr").count() == len(cells)
    assert query_opens_it(dash)


def query_opens_it(dash: Dash) -> bool:
    """`?stats=1` in the address opens "How sure" as the page loads."""
    page = worse_page(dash, "?stats=1")
    return d.part(page, "stats").count() == 1 and d.part(page, "how-sure").get_attribute("aria-expanded") == "true"


# ================================================================ KD.69: the reason beside "no significant change"

def test_kd_69_the_reason_stands_beside_two_different_counts_with_no_verdict(dash: Dash, standin: Standin) -> None:
    """KD.69: a scenario whose two counts differ and that Prove gave no verdict has the sentence
    "at {n} a side, chance alone moves a count this far" beside "no significant change", with
    the row's own count of conversations a side and no other figure. A row with equal counts
    has no such sentence, and neither has a row Prove called worse."""
    def change(prove: dict) -> None:
        cell_of(prove, "order-status", "resolved").update(events_a=1, events_b=2, n_a=3, n_b=3, verdict="unchanged")
        cell_of(prove, "address-change", "resolved").update(events_a=1, events_b=1, n_a=3, n_b=3, verdict="unchanged")

    d.everywhere(standin, d.WORSE, lambda record: change(record["prove"]) if isinstance(record.get("prove"), dict) else None)
    page = worse_page(dash)
    every = d.part(page, "every-conversation")
    moved = every.locator('[data-row="order-status"]')
    reason = d.part(page, "reason", moved)
    assert reason.count() == 1 and d.words(reason.inner_text()) == REASON.format(n=3), d.text_of(moved)
    assert "no significant change" in d.text_of(moved)
    assert d.part(page, "reason", every.locator('[data-row="address-change"]')).count() == 0
    assert d.part(page, "reason", every.locator('[data-row="refund-simple"]')).count() == 0
    assert d.part(page, "reason").count() == 1


# ================================================================ KD.69: one limit for a change

def figure(text: str) -> str:
    found = POINTS.findall(text)
    assert found, f"no figure in points in: {text}"
    return found[0]


def test_kd_69_one_limit_is_shown_for_a_change_and_it_is_the_same_on_its_three_pages(dash: Dash, standin: Standin) -> None:
    """KD.69: the newest change's limit is one figure: the comparison's own, as the server words
    it. The change page shows it (inside "How sure") and no other, though the plan the run came
    from held another; the Changes list for that change shows the same. The scenario's page, which
    has no "How sure", states none where something moved. Where nothing moved the change page shows
    it once, outside "How sure"."""
    def other_limit(body: dict, seen: Any) -> None:
        if isinstance(body, dict):
            sweep = body.setdefault("sweep", {}) if isinstance(body.get("sweep", {}), dict) else {}
            sweep["design_mde"] = {**(sweep.get("design_mde") or {}), "mde": 0.111}
            body["sweep"] = sweep

    standin.alter("GET", rf"/plans/{re.escape(d.SWAP)}", other_limit)
    limit = next(line for line in d.wording(standin, d.SWAP)["lines"] if d.LIMIT_SENTENCE.fullmatch(line))
    wanted = figure(limit)
    page = dash.open(ROUTES["P2"] + "?stats=1", ready="P2")
    on_change = POINTS.findall(" ".join(line for line in re.split(r"(?<=\.)\s", d.main_text(page)) if "This run catches a change of" in line))
    assert on_change == [wanted], on_change
    assert "11.1 points" not in d.main_text(page)
    listed = dash.open(ROUTES["P1"], ready="P1")
    assert float(figure(d.text_of(d.fact(listed, "smallest-change")))) == float(wanted), d.text_of(d.fact(listed, "smallest-change"))
    scenario = dash.open(ROUTES["P7"] + f"?change={d.number_of(d.SWAP)}", ready="P7")
    assert not d.LIMIT_SENTENCE.search(d.main_text(scenario)), d.main_text(scenario)[:600]
    still = next(line for line in d.wording(standin, d.NO_CHANGE)["lines"] if d.LIMIT_SENTENCE.fullmatch(line))
    page = dash.open(d.change_route(d.NO_CHANGE), ready="P2")
    shown = list(d.LIMIT_SENTENCE.finditer(d.main_text(page)))
    assert [figure(m.group(0)) for m in shown] == [figure(still)], d.main_text(page)[:600]


# ================================================================ which field says a row is counted in the verdict

@pytest.mark.parametrize("holm, one_sided, counted", [(True, False, False), (False, True, True)])
def test_a_row_is_counted_in_the_verdict_by_holm_one_sided_where_the_cell_has_it(
        dash: Dash, standin: Standin, holm: bool, one_sided: bool, counted: bool) -> None:
    """Prove counts a row in a comparison's verdict by `holm_one_sided` (Holm over both
    directions of every row). Where a cell holds it, the statistics table says "counted in the
    verdict" by that field, whatever the cell's older two-sided `holm` says: Prove writes
    documents in which the two differ."""
    def change(prove: dict) -> None:
        cell_of(prove).update(verdict="higher", holm=holm, holm_one_sided=one_sided,
                              holm_one_sided_direction="higher" if one_sided else None)

    alter_prove(standin, change)
    page = dash.open(ROUTES["P2"] + "?stats=1", ready="P2")
    shown = stats_row(page)["prove"]
    assert ("not counted in the verdict" in shown) is (not counted) and ("counted in the verdict" in shown), shown


@pytest.mark.parametrize("holm", [True, False])
def test_a_document_without_holm_one_sided_is_read_by_holm(dash: Dash, standin: Standin, holm: bool) -> None:
    """A document written before Prove had `holm_one_sided` holds only `holm`: the table reads
    that."""
    def change(prove: dict) -> None:
        cell = cell_of(prove)
        cell.update(verdict="higher", holm=holm)
        for key in ("holm_one_sided", "q_holm_one_sided", "holm_one_sided_direction"):
            cell.pop(key, None)

    alter_prove(standin, change)
    page = dash.open(ROUTES["P2"] + "?stats=1", ready="P2")
    shown = stats_row(page)["prove"]
    assert ("not counted in the verdict" in shown) is (not holm) and "counted in the verdict" in shown, shown
