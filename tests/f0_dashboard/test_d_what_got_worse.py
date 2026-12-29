"""The change's page answers "did my change make it worse?" first, in the words every other surface says.

The server words what a change found (`POST /wording`), and the chat, the terminal, the coding
agent's tool and a pull request say the same lines. The page shows the first of them under its title,
each other where it belongs, and words none of its own. The limit of the run is in the answer only
where nothing moved, or the run was too small to tell; else it stands under "How sure".

Pieces, beside the folder's list (`README.md`): `answer`, the first finding, under the title and in
the changes list's newest row; in "What it did", `back` for a scenario an earlier change made worse,
`moved-line` for each that moved, `finding` for any other, `rest-line` and `limit-line`; `same-file`,
the setup file both sides read the same, closed; `unclear`, a row Prove marked and did not count.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

import d_support as d
from d_support import Dash, Standin
from test_d_facts import lines_shown, sure
from test_d_proves_documents import cell_of

ANSWER = {d.WORSE: '2 of 4 scenarios got worse after "change 9": refund-simple and refund-partial'}
PROVE = Path(__file__).parents[1] / "f5_words" / "documents" / "prove" / "0.7.5"
LIMIT = re.compile(r"at least 4 times in 5")
FELL = "refund-simple: resolved fell from 3 of 3 to 0 of 3. How sure: fairly sure."


def lines_of(standin: Standin, name: str) -> list[str]:
    return [d.words(line) for line in d.wording(standin, name)["lines"]]


def change(dash: Dash, name: str = d.WORSE, query: str = "") -> Any:
    return dash.open(d.change_route(name) + query, ready="P2")


def pieces(page: Any, piece: str) -> list[str]:
    return [d.words(one) for one in d.part(page, piece).all_inner_texts()]


def a_diff(standin: Standin, name: str, files: list[tuple[str, int]], same: bool) -> None:
    """The comparison's diff holds these files, each with so many added lines, and its two runs
    read `same` setup file or two different ones."""
    def diff(body: dict, seen: Any) -> None:
        body["files"] = [{"path": path, "text": "\n".join([f"--- a/{path}", f"+++ b/{path}", f"@@ -0,0 +1,{n} @@",
                                                           *(f"+{path} line {i}" for i in range(n))]) + "\n"} for path, n in files]

    def runs(body: dict, seen: Any) -> None:
        body["runs"]["before"]["setup_sha256"] = "a" * 64
        body["runs"]["after"]["setup_sha256"] = ("a" if same else "b") * 64

    standin.alter("GET", rf"/comparisons/{re.escape(name)}/diff", diff)
    standin.alter("GET", rf"/comparisons/{re.escape(name)}", runs)


# ---------------------------------------------------------------- the answer

def test_the_answer_is_under_the_title_and_above_the_edit(dash: Dash, standin: Standin) -> None:
    a_diff(standin, d.WORSE, [("prompts/desk.md", 2), ("poisson.toml", 60)], same=True)
    page = change(dash)
    answer = d.part(page, "answer")
    assert answer.count() == 1 and d.text_of(answer) == ANSWER[d.WORSE] == lines_of(standin, d.WORSE)[0]
    held, edit = d.box(answer), d.box(d.part(page, "edit"))
    assert held["y"] + held["h"] <= edit["y"] and held["y"] + held["h"] < 450, "the answer is not at the top of the first screen"


@pytest.mark.parametrize("name", [d.WORSE, d.SWAP, d.NO_CHANGE, f"{d.S}-compare-4", f"{d.S}-compare-7"])
def test_each_finding_is_on_the_page_as_the_server_words_it(dash: Dash, standin: Standin, name: str) -> None:
    """Every line up to when it was measured, whole; and the limit only where nothing moved."""
    given = lines_of(standin, name)
    findings = given[:next(i for i, line in enumerate(given) if line.startswith("This is change #"))]
    moved = d.comparison(standin, name)["verdict"] not in ("no significant change", "too small to tell")
    page = change(dash, name)
    did = d.text_of(d.part(page, "what-it-did"))
    for line in findings:
        assert (line in did) is not (moved and LIMIT.search(line) is not None), (line, did)
    assert d.part(page, "limit-line").count() == (0 if moved else 1)


def test_a_scenario_that_is_back_is_said_first_with_the_change_that_broke_it(dash: Dash, standin: Standin) -> None:
    page = change(dash, d.SWAP)
    back = d.part(page, "back")
    assert pieces(page, "back") == ["refund-simple is back: resolved 3 of 3, as many as the baseline. It was 0 of 3 in change #9."]
    assert back.locator("a", has_text="change #9").get_attribute("href").endswith(d.change_route(d.WORSE))
    assert d.box(back)["y"] < d.box(d.part(page, "headline"))["y"]


@pytest.mark.parametrize("state", ["is not worse here", "is not clearly back", "is still worse"])
def test_a_scenario_that_is_not_back_has_the_same_place_and_the_answer_keeps_its_own(dash: Dash, standin: Standin, state: str) -> None:
    """Whatever the first line says of a scenario an earlier change broke, it is no headline: the
    line after it is the answer."""
    line = f"refund-simple {state}: resolved 2 of 3, against the baseline's 3. It was 0 of 3 in change #9."
    rest = [one for one in lines_of(standin, d.SWAP) if " is back: " not in one]
    d.set_wording(standin, d.SWAP, lines=[line, *rest])
    page = change(dash, d.SWAP)
    assert pieces(page, "back") == [line] and d.part(page, "back").get_attribute("data-scenario") == "refund-simple"
    assert d.text_of(d.part(page, "headline")) == rest[0]


def test_the_limit_is_under_how_sure_whole(dash: Dash, standin: Standin) -> None:
    page = dash.open(sure(d.WORSE), ready="P2")
    assert lines_shown(page) == lines_of(standin, d.WORSE)
    assert sum(1 for line in lines_shown(page) if LIMIT.search(line)) == 1


def test_with_no_line_of_the_servers_proves_sentence_stands_in(dash: Dash, standin: Standin) -> None:
    d.set_wording(standin, d.WORSE, lines=None)
    page = change(dash)
    assert d.text_of(d.part(page, "headline")) == d.words(d.comparison(standin, d.WORSE)["sentence"])
    assert d.part(page, "answer").count() == 0


# ---------------------------------------------------------------- the edit

def test_a_setup_file_both_sides_read_the_same_is_last_and_closed(dash: Dash, standin: Standin) -> None:
    a_diff(standin, d.WORSE, [("poisson.toml", 60), ("prompts/desk.md", 2)], same=True)
    page = change(dash)
    edit = d.part(page, "edit")
    assert edit.locator(".editfile").all_inner_texts() == ["prompts/desk.md"]
    kept = d.part(page, "same-file", edit)
    assert d.text_of(kept.locator("summary")) == "poisson.toml, the same before and after this edit"
    assert kept.get_attribute("open") is None and d.part(page, "edit-more", edit).count() == 0
    assert "prompts/desk.md line 1" in d.text_of(edit)
    kept.locator("summary").click()
    assert "poisson.toml line 59" in d.text_of(kept), "opened, it is there whole"


@pytest.mark.parametrize(("files", "same"), [
    ([("poisson.toml", 3), ("prompts/desk.md", 2)], False),
    ([("agents/desk/poisson.toml", 3), ("agents/shop/poisson.toml", 2)], True),
], ids=["edited", "two of them"])
def test_a_setup_file_that_may_have_moved_is_shown_as_any_file(dash: Dash, standin: Standin, files: list, same: bool) -> None:
    a_diff(standin, d.WORSE, files, same=same)
    page = change(dash)
    assert d.part(page, "same-file").count() == 0
    assert d.part(page, "edit").locator(".editfile").all_inner_texts() == [path for path, _ in files]


# ---------------------------------------------------------------- one count, one word for a scenario

def test_a_row_prove_marked_and_did_not_count_is_not_said_to_be_worse(dash: Dash, standin: Standin) -> None:
    """Prove marks each row by one rule and counts by a stricter one. The page's count, its rows
    and its pair are of the counted ones, as the headline is."""
    def marked(prove: dict) -> None:
        cell = cell_of(prove, "order-status")
        cell.update(verdict="worse", events_a=3, events_b=1)
        for key in ("holm", "holm_one_sided"):
            if key in cell:
                cell[key] = False

    d.everywhere(standin, d.WORSE, lambda record: marked(record["prove"]) if isinstance(record.get("prove"), dict) else None)
    page = change(dash)
    assert pieces(page, "unclear") == ["resolved fell, but not clearly enough to count as worse."]
    row = d.part(page, "every-conversation").locator("tr, .row", has=page.locator('[data-piece="unclear"]')).first
    assert "order-status" in d.text_of(row)
    assert "no significant change: resolved fell, but not clearly enough to count as worse." in d.text_of(row)


def test_what_ran_counts_a_scenario_that_gave_no_result(dash: Dash, standin: Standin) -> None:
    """Every conversation of three scenarios ended in an error after the edit. They ran, so "What
    ran" counts them, with the conversations each had, and not the pairs Prove was left with."""
    held = json.loads((PROVE / "lost_conditions.json").read_text(encoding="utf-8"))["diff"]
    asked = [one["config"]["scenario"] for one in held["coverage"]]
    assert len(asked) == 4 and len(next(iter(held["by_event"].values()))["cells"]) == 1

    def lay(body: dict, seen: Any) -> None:
        body["prove"], body["scenarios"] = held, {"asked": asked, "ran": asked, "not_run": []}

    standin.alter("GET", rf"/comparisons/{re.escape(d.WORSE)}", lay)
    assert d.text_of(d.part(change(dash), "what-ran")).endswith("before and after: 4 scenarios, 182 each.")


def test_the_page_says_scenarios(dash: Dash, standin: Standin) -> None:
    for name in (d.WORSE, d.NO_CHANGE):
        page = change(dash, name, "?stats=1")
        assert not re.search(r"\brequests?\b", d.main_text(page)), d.main_text(page)


# ---------------------------------------------------------------- the list of changes

def test_with_every_scenario_moved_the_smallest_change_it_could_catch_is_not_known(dash: Dash, standin: Standin) -> None:
    """The limit is over the scenarios that did not move, so where all did there is none to state."""
    def every_one_moved(doc: dict) -> None:
        for panel in ((doc.get("prove") or {}).get("by_event") or {}).values():
            panel["max_mde_unchanged"] = None

    d.everywhere(standin, d.SWAP, every_one_moved)
    page = dash.open(d.ROUTES["P1"], ready="P1")
    assert d.text_of(d.part(page, "value", d.fact(page, "smallest-change"))) == "not known"


def test_the_newest_change_says_its_answer_in_the_list(dash: Dash, standin: Standin) -> None:
    page = dash.open(d.ROUTES["P1"], ready="P1")
    d.part(page, "answer").first.wait_for()
    newest = lines_of(standin, d.SWAP)
    assert pieces(page, "answer") == [newest[0]]
