"""D.16 to D.25 and D.62: where each page's facts come from."""

from __future__ import annotations

import itertools
import re
from collections import Counter
from typing import Any

import pytest

import d_support as d
from d_support import BASE, ROUTES, S, SWAP, SWAP_RUN, WORSE, Dash, Standin

EIGHT = ("safer", "worse", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")
NEWER = "This result needs a newer version of the lab."
CATCH = "the smallest change Prove could catch here"


def sure(name: str) -> str:
    """A change's page with "How sure" open. The verdict's sheet (its badge, Prove's sentence,
    the server's lines with the limit, the model-worded sentence and what Prove left out) is
    inside it, and it is closed until asked for: `?stats=1` asks."""
    return d.change_route(name) + "?stats=1"


def verdict_line(page: Any) -> Any:
    return d.part(page, "verdict-line")


def lines_shown(page: Any) -> list[str]:
    return [d.words(t) for t in d.part(page, "line", verdict_line(page)).all_inner_texts()]


# ---------------------------------------------------------------- D.62

@pytest.mark.parametrize("name", [SWAP, WORSE, d.NO_CHANGE])
def test_d_62_the_verdict_line_shows_o41s_lines_as_given(dash: Dash, standin: Standin, name: str) -> None:
    """D.62: P2's verdict line shows O41's `lines` as given, each whole and in order, the one
    limit sentence among them."""
    given = d.wording(standin, name)["lines"]
    page = dash.open(sure(name), ready="P2")
    assert lines_shown(page) == [d.words(line) for line in given]
    assert sum(bool(d.LIMIT_SENTENCE.fullmatch(line)) for line in lines_shown(page)) == 1
    asked = [r.body for r in standin.calls("O41")]
    assert {"record": d.comparison(standin, name)["id"], "part": "verdict"} in asked


def test_d_62_the_page_follows_altered_lines(dash: Dash, standin: Standin) -> None:
    """D.62: with `lines` altered in the stand-in, the page shows the altered lines: it words no
    limit of its own and rounds nothing."""
    planted = ["2 of 9 scenarios got worse after \"planted\": a, b", "The other 7 showed no significant change. A run this size can miss a small one.",
               "This run catches a change of 16.9 points or more at least 4 times in 5, and can miss a smaller one."]
    d.set_wording(standin, SWAP, lines=planted)
    page = dash.open(sure(SWAP), ready="P2")
    assert lines_shown(page) == planted
    text = d.main_text(page)
    assert "63.7" not in text and "63.8" not in text and "64 points" not in text, "the page worded the limit from Prove's own figure"


def test_d_62_with_no_lines_no_limit_is_worded(dash: Dash, standin: Standin) -> None:
    """D.62: with `lines: null`, no limit is worded at all."""
    d.set_wording(standin, SWAP, lines=None)
    page = dash.open(sure(SWAP), ready="P2")
    assert lines_shown(page) == []
    text = d.text_of(verdict_line(page)).lower()
    assert "catches a change of" not in text and "could not have seen" not in text and "smaller than" not in text and "points" not in text


def test_d_62_no_served_file_holds_the_retired_limit_words() -> None:
    """D.62: no served file holds "did not move" or "would not have shown"."""
    for served, text in d.text_files().items():
        for words in ("did not move", "would not have shown"):
            assert words not in d.words(text).lower(), f"{served} holds {words!r}"


# ---------------------------------------------------------------- D.16

@pytest.mark.parametrize("name", [SWAP, WORSE, d.NO_CHANGE, d.TOO_SMALL, f"{S}-compare-7"])
def test_d_16_the_badge_and_the_sentence_are_o33s(dash: Dash, standin: Standin, name: str) -> None:
    """D.16: on P2 the badge's word and the verdict line's sentence equal O33's `verdict` and
    `sentence`."""
    held = d.comparison(standin, name)
    page = dash.open(sure(name), ready="P2")
    assert d.text_of(d.part(page, "badge", verdict_line(page))) == held["verdict"]
    assert d.text_of(d.part(page, "sentence", verdict_line(page))) == d.words(held["sentence"])
    assert "prove" in d.text_of(d.part(page, "tool", verdict_line(page))).lower()


def test_d_16_the_page_follows_an_altered_verdict_while_the_counts_stay(dash: Dash, standin: Standin) -> None:
    """D.16: with O33's `verdict` and `sentence` altered and every count left as it was,
    the page shows the altered word and sentence."""
    def change(body: dict, seen: Any) -> None:
        body["verdict"], body["sentence"] = "safer", "Planted: the verdict is the call's own field."

    standin.alter("GET", f"/comparisons/{WORSE}", change)
    page = dash.open(sure(WORSE), ready="P2")
    assert d.text_of(d.part(page, "badge", verdict_line(page))) == "safer"
    assert d.text_of(d.part(page, "sentence", verdict_line(page))) == "Planted: the verdict is the call's own field."
    assert d.part(page, "badge", verdict_line(page)).get_attribute("data-tone") == "safer"
    assert "worse" not in d.text_of(verdict_line(page)).replace("got worse", "")


# ---------------------------------------------------------------- D.17

def shown_numbers(page: Any) -> list[str]:
    """Every number in the page's own text, outside names, times and commands. A figure the
    page shortens for reading keeps the whole figure in `data-figure`: the whole figure is the
    number read here, and `test_d_how_sure_figures.py` holds each shortening to it."""
    text = page.evaluate("""() => {
        const copy = document.querySelector('main[data-page]').cloneNode(true);
        copy.querySelectorAll('[data-figure]').forEach(e => { e.textContent = e.dataset.figure; });
        copy.querySelectorAll('time, code, pre, [data-chip], [data-piece="title"], [data-piece="breadcrumb"], [data-piece="ran"], [data-line="ran"], [data-piece="paid-line"]')
            .forEach(e => e.remove());
        document.body.appendChild(copy); const t = copy.innerText; copy.remove(); return t; }""")
    return d.numbers_in(d.words(text))


def counts_in(value: Any, out: set[float]) -> None:
    """Counts of records: in every list of records, how many share each value of each field,
    and how many values each field takes."""
    if isinstance(value, dict):
        for v in value.values():
            counts_in(v, out)
    elif isinstance(value, list):
        records = [v for v in value if isinstance(v, dict)]
        keys = {k for r in records for k in r}
        for key in keys:
            flat = []
            for r in records:
                v = r.get(key)
                flat.append(v.get("outcome") if isinstance(v, dict) and "outcome" in v else v)
            tally = Counter(f for f in flat if isinstance(f, (str, int, bool)) or f is None)
            out.update(float(n) for n in tally.values())
            out.add(float(len(tally)))
            for other in keys - {key}:
                pairs = Counter((r.get(key), r.get(other)) for r in records
                                if isinstance(r.get(key), (str, int)) and isinstance(r.get(other), (str, int)))
                out.update(float(n) for n in pairs.values())
        for v in value:
            counts_in(v, out)


def unsourced(shown: list[str], answers: list[Any], address: str) -> list[str]:
    """The shown numbers that are found nowhere in the answers: not a field, not a number in a
    string, not a count of records, not a rate written in points, not a difference of two
    shown numbers that are themselves found."""
    have: set[float] = set()
    for answer in answers:
        d.every_number(answer, have)
        counts_in(answer, have)
    have |= {float(n) for n in d.numbers_in(address)}
    rates = [v for v in have if 0 <= v <= 1]

    def sourced(text: str) -> bool:
        n = float(text)
        places = len(text.split(".")[1]) if "." in text else 0
        if any(abs(n - v) < 1e-9 for v in have):
            return True
        return any(abs(v * 100 - n) < 10 ** -places + 1e-9 for v in rates)

    first = [n for n in shown if not sourced(n)]
    # A difference counts only between two numbers that are themselves found: otherwise any
    # number is "the difference" of itself and a 0 shown somewhere.
    values = sorted({float(n) for n in shown if sourced(n)})
    differences = {round(abs(a - b), 6) for a, b in itertools.combinations(values, 2)}
    return [n for n in first if round(float(n), 6) not in differences]


@pytest.mark.parametrize("address", [ROUTES["P1"], ROUTES["P2"], d.change_route(WORSE), ROUTES["P2"] + "?stats=1",
                                     ROUTES["P2"] + f"?scenario={d.SCENARIO}", ROUTES["P5"], ROUTES["P6"], ROUTES["P7"],
                                     ROUTES["P7"] + "?stats=1"])
def test_d_17_every_number_is_found_in_the_calls_answers(dash: Dash, standin: Standin, address: str) -> None:
    """D.17: every number on P1, P2, P5, P6 and P7 is found in the answers the page was given:
    as a field, a number a tool wrote in a sentence, a count of the records listed, a rate
    written in points, or a difference of two numbers shown. A time, an age or a duration is in
    a `time` element."""
    page = dash.open(address)
    shown = shown_numbers(page)
    assert shown, "the page shows no number at all"
    answers = [r.json for r in standin.calls() if r.status == 200]
    assert unsourced(shown, answers, address) == [], f"numbers on {address} that no answer holds"


def test_d_17_the_numbers_follow_the_answers(dash: Dash, standin: Standin) -> None:
    """D.17: a count altered in the stand-in is the count shown: O44's cells on a change."""
    def change(body: dict, seen: Any) -> None:
        for item in body["items"]:
            if item["scenario"] == "address-change" and item["after"]:
                item["after"]["outcome"] = "resolved"

    standin.alter("GET", f"/comparisons/{SWAP}/rows", change)
    page = dash.open(d.change_route(SWAP), ready="P2")
    cells = page.locator('[data-row="address-change"] [data-piece="cells"][data-side="after"] [data-cell]')
    assert cells.evaluate_all("cs => cs.map(c => c.dataset.outcome)") == ["resolved"] * 3
    assert re.search(r"\b3 of 3\b|\b3\s*/\s*3\b", d.text_of(page.locator('[data-row="address-change"]')))


# ---------------------------------------------------------------- D.18

def test_d_18_the_figure_is_worded_and_shown_only_after_a_comparison(dash: Dash, standin: Standin) -> None:
    """D.18: with a comparison, P5 shows "the smallest change Prove could catch here" for each
    scenario, from that comparison's `prove`, and names the comparison it came from."""
    page = dash.open(ROUTES["P5"], ready="P5")
    assert d.state(page) == "after-comparison" and CATCH in d.main_text(page)
    cells = d.comparison(standin, SWAP)["prove"]["by_event"]["wrong_refund"]["cells"]
    notes = {c["mde_rise_note"] for c in cells} | {c["mde_fall_note"] for c in cells}
    assert "no room" in notes and "no room" in d.main_text(page)
    assert "#12" in [c["name"] for c in d.chips(page, "change", "main")]


def test_d_18_before_a_comparison_there_is_no_per_scenario_figure(dash: Dash, standin: Standin) -> None:
    """D.18: P5 before a comparison shows no per-scenario figure and does not word one; nor does
    Changes before a baseline."""
    d.no_comparisons(standin)
    page = dash.open(ROUTES["P5"], ready="P5")
    assert d.state(page) == "before-comparison"
    text = d.main_text(page)
    assert CATCH not in text and "no room" not in text and "none detectable" not in text
    for row in page.locator("main [data-row]").all():
        assert not re.search(r"\d+(\.\d+)?\s*(points|pts)", d.text_of(row)), "a per-scenario figure is shown before any comparison"
    d.no_baseline(standin)
    page = dash.open(ROUTES["P1"], ready="P1")
    assert CATCH not in d.main_text(page)
    assert "known after a baseline" in d.text_of(d.fact(page, "smallest-change"))
    assert not d.numbers_in(d.text_of(d.fact(page, "smallest-change")))


def test_d_18_by_chance_is_in_no_served_file() -> None:
    """D.18 (KT14): "by chance" appears in no served file."""
    for served, text in d.text_files().items():
        if not served.lower().endswith(".txt"):
            assert "by chance" not in d.words(text).lower(), f"{served} holds 'by chance'"


# ---------------------------------------------------------------- D.19

def _no_family(record: dict) -> None:
    """The record as the server answers a `diff` document of no family it reads: `schema`."""
    if isinstance(record.get("prove"), dict):
        record["prove"]["schema"] = "acme.diff/2"
    if record.get("not_read"):
        record["not_read"] = {"reason": "schema", "found": "acme.diff/2"}


#: The sentence a server builds for Prove's `diff/2` and O33 carries as `not_read.sentence`, and a
#: second one no page could build from the record's other fields.
TOO_NEW = ('poisson-prove 0.7.0 printed poisson-prove.diff/2, and this poisson-labs reads poisson-prove.diff/1; '
           'a newer poisson-labs may read it. run: pip install "poisson-prove==0.6.0"')
TOO_NEW_OTHER = ('poisson-prove 9.8.7 printed poisson-prove.diff/2, and this poisson-labs reads poisson-prove.diff/1; '
                 'a newer poisson-labs may read it. run: pip install "poisson-prove==1.2.3"')


def _with_sentence(sentence: str) -> Any:
    """The record as a server answers it that builds the sentence: `not_read.sentence` holds it."""
    def change(record: dict) -> None:
        if record.get("not_read"):
            record["not_read"] = {**record["not_read"], "sentence": sentence}
    return change


def _without_sentence(record: dict) -> None:
    """The record as a server of contract tests 1.2.10 or older answers it: no `sentence` in
    `not_read`. The server now always sends one for `tool_too_new`, so the test lays this case
    itself, as it lays `schema`'s."""
    if record.get("not_read"):
        record["not_read"] = {k: v for k, v in record["not_read"].items() if k != "sentence"}


@pytest.mark.parametrize("name, reason, sentences",
                         [(d.NOT_READ, "tool_too_new", (TOO_NEW, TOO_NEW_OTHER)), (d.NOT_READ, "tool_too_new", (None,)),
                          (f"{S}-compare-11", "verdict_word", (None,)), (d.NOT_READ, "schema", (None,))],
                         ids=["a-newer-document", "a-newer-document-and-no-sentence", "a-word-outside-the-eight", "an-id-of-no-family"])
def test_d_19_a_comparison_that_is_not_read_shows_no_verdict_and_no_figure(dash: Dash, standin: Standin, name: str, reason: str,
                                                                           sentences: tuple[str | None, ...]) -> None:
    """D.19: a `not_read` comparison shows no verdict word and no figure. For Prove's `diff/2`, of
    the family the server reads at a higher major (`tool_too_new`), the page shows the sentence the
    server built, `not_read.sentence`, as given, and not that the result needs a newer version of
    the lab; with the sentence changed in the stand-in the page follows it. With no sentence (a
    server of contract tests 1.2.10 or older), for a word outside the eight (`verdict_word`) and
    for an id of no family the server reads (`schema`), it says the result needs a newer version
    of the lab."""
    if reason == "schema":
        d.everywhere(standin, name, _no_family)
    assert d.comparison(standin, name)["not_read"]["reason"] == reason
    for sentence in sentences:
        if sentence is not None:
            d.everywhere(standin, name, _with_sentence(sentence))
        elif reason == "tool_too_new":
            d.everywhere(standin, name, _without_sentence)
        page = dash.open(d.change_route(name), ready="P2")
        assert d.state(page) == "not-read"
        said = [d.words(t) for t in d.part(page, "not-read-line").all_inner_texts()]
        assert said == [sentence if sentence is not None else NEWER], said
        assert (NEWER in d.main_text(page)) == (sentence is None)
    badges = [d.words(t) for t in d.part(page, "badge").all_inner_texts()]
    found = d.comparison(standin, name)["not_read"]["found"]
    assert not [b for b in badges if b in EIGHT or found in b], f"a badge shows a verdict, or what the document said: {badges}"
    assert verdict_line(page).count() == 0 or not d.numbers_in(d.text_of(verdict_line(page)))
    text = d.main_text(page).lower()
    assert CATCH not in text and "catches a change of" not in text and "could not have seen" not in text and "better" not in text
    page = dash.open(ROUTES["P1"], ready="P1")
    row = page.locator(f'[data-row="{name}"]')
    assert not [b for b in d.part(page, "badge", row).all_inner_texts() if d.words(b) in EIGHT or d.words(b) == "better"]


# ---------------------------------------------------------------- D.20

def test_d_20_what_prove_left_out_is_listed_when_there_is_any(dash: Dash, standin: Standin) -> None:
    """D.20: `prove.left_out`, when not empty, is listed on P2."""
    standin.alter("GET", f"/comparisons/{SWAP}", lambda body, seen: body["prove"].update(left_out=["planted_outcome", "handed_off"]))
    page = dash.open(sure(SWAP), ready="P2")
    left = d.part(page, "left-out")
    assert left.count() == 1
    assert "planted_outcome" in d.text_of(left) and "handed_off" in d.text_of(left)


def test_d_20_with_nothing_left_out_nothing_is_said(dash: Dash, standin: Standin) -> None:
    """D.20: when `left_out` is absent, or empty, the page says nothing of it."""
    assert "left_out" not in d.comparison(standin, SWAP)["prove"]
    page = dash.open(d.change_route(SWAP), ready="P2")
    assert d.part(page, "left-out").count() == 0 and "left out" not in d.main_text(page).lower()
    standin.alter("GET", f"/comparisons/{WORSE}", lambda body, seen: body["prove"].update(left_out=[]))
    page = dash.open(d.change_route(WORSE), ready="P2")
    assert d.part(page, "left-out").count() == 0


# ---------------------------------------------------------------- D.21

def unprice(standin: Standin, *runs: str) -> None:
    for run in runs:
        d.everywhere(standin, run, lambda record: record.update(cost_usd=None))
    for name in [c["name"] for c in standin.lists[f"/systems/{S}/comparisons"]["items"]]:
        d.comparison(standin, name)["tested"]["cost_usd"] = None


@pytest.mark.parametrize("page_id", ["P1", "P2", "P3", "P5"])
def test_d_21_a_null_cost_reads_not_priced(dash: Dash, standin: Standin, page_id: str) -> None:
    """D.21: a `null` cost reads "not priced"; no page shows "$0" for it."""
    unprice(standin, SWAP_RUN, BASE)
    page = dash.open(ROUTES[page_id], ready=page_id)
    place = {"P1": page.locator(f'[data-row="{SWAP}"]'), "P2": d.fact(page, "cost"),
             "P3": page.locator(f'[data-row="{SWAP_RUN}"], [data-row="{SWAP}"]').first, "P5": d.fact(page, "cost")}[page_id]
    assert "not priced" in d.text_of(place)
    assert not re.search(r"\$0(\.0+)?(?!\.?\d)", d.main_text(page)), "a cost that is not known is shown as $0"


def test_d_21_a_cost_that_is_known_is_shown(dash: Dash, standin: Standin) -> None:
    """D.21: a cost the call gives is the cost shown."""
    d.everywhere(standin, SWAP_RUN, lambda record: record.update(cost_usd="7.31"))
    d.comparison(standin, SWAP)["tested"]["cost_usd"] = "7.31"
    page = dash.open(ROUTES["P2"], ready="P2")
    assert "$7.31" in d.text_of(d.fact(page, "cost")) and "not priced" not in d.text_of(d.fact(page, "cost"))


# ---------------------------------------------------------------- D.22

def test_d_22_cells_are_in_seed_order_and_the_two_sides_are_aligned(dash: Dash, standin: Standin) -> None:
    """D.22: a scenario's cells are in seed order, the baseline's and the change's for one seed
    at the same index; a seed one side did not run is an outlined cell on that side, titled
    "not run"."""
    pairs = [i for i in standin.lists[f"/comparisons/{SWAP}/rows"]["items"] if i["scenario"] == "order-status"]
    assert [(p["seed"], bool(p["before"]), bool(p["after"])) for p in pairs] == [(101, True, True), (102, True, True), (103, True, False), (104, False, True)]
    page = dash.open(d.change_route(SWAP), ready="P2")
    row = page.locator('[data-row="order-status"]')
    read = "cs => cs.map(c => ({seed: Number(c.dataset.seed), outcome: c.dataset.outcome, name: c.getAttribute('title') || c.getAttribute('aria-label') || '', x: c.getBoundingClientRect().left - c.closest('[data-piece=\"cells\"]').getBoundingClientRect().left}))"
    sides = {side: row.locator(f'[data-piece="cells"][data-side="{side}"] [data-cell]').evaluate_all(read) for side in ("before", "after")}
    success = standin.get(f"/systems/{S}/setup")["parsed"]["outcomes"]["success"]
    for side in ("before", "after"):
        assert [c["seed"] for c in sides[side]] == [101, 102, 103, 104], f"the {side} side is not in seed order"
        want = ["not-run" if p[side] is None else ("resolved" if p[side]["outcome"] == success else "not-resolved") for p in pairs]
        assert [c["outcome"] for c in sides[side]] == want
        assert all(c["name"] for c in sides[side]), "a cell has no text name"
    assert all(abs(a["x"] - b["x"]) <= 1 for a, b in zip(sides["before"], sides["after"])), "the two sides are not aligned by seed"
    assert "not run" in sides["before"][3]["name"] and "not run" in sides["after"][2]["name"]
    outlined = row.locator('[data-piece="cells"][data-side="after"] [data-cell][data-outcome="not-run"]')
    filled = row.locator('[data-piece="cells"][data-side="after"] [data-cell][data-outcome="not-resolved"]').first
    assert d.style(outlined, "background-color") != d.style(filled, "background-color")
    assert d.hex_of(d.style(outlined, "background-color")).endswith("00") or d.colour(outlined, "background-color") in (
        d.TOKENS["light"]["sheet"], d.TOKENS["light"]["ground"], d.TOKENS["light"]["well"]), "a cell that did not run is filled"


# ---------------------------------------------------------------- D.23

def test_d_23_with_no_model_sentence_nothing_says_a_model_worded_it(dash: Dash, standin: Standin) -> None:
    """D.23: with O41 answering `sentence: null`, no model-worded sentence and no "worded by"
    line is shown, and nothing says a model was missing."""
    assert d.wording(standin, SWAP)["sentence"] is None
    page = dash.open(sure(SWAP), ready="P2")
    assert d.part(page, "worded").count() == 0 and d.part(page, "worded-by").count() == 0
    text = d.main_text(page).lower()
    assert "worded by" not in text and "no model" not in text and "model is not" not in text
    assert lines_shown(page), "the tool's own lines are shown"


@pytest.mark.scene("worded")
def test_d_23_a_model_sentence_is_shown_with_who_worded_it(dash: Dash, standin: Standin) -> None:
    """D.23: with a sentence, it is shown with "worded by <model> on this machine" and whose
    the numbers are."""
    given = d.wording(standin, SWAP)
    assert given["sentence"] and given["worded_by"]["model"]
    page = dash.open(sure(SWAP), ready="P2")
    assert d.text_of(d.part(page, "worded")) == d.words(given["sentence"])
    by = d.text_of(d.part(page, "worded-by"))
    assert f"worded by {given['worded_by']['model']} on this machine" in by and "Prove" in by


@pytest.mark.scene("worded")
def test_d_23_a_sentence_the_guard_dropped_is_not_shown(dash: Dash, standin: Standin) -> None:
    """D.23: a comparison whose sentence came back `null` shows none, though a model is there."""
    dropped = next(name for name in (WORSE, d.NO_CHANGE, d.TOO_SMALL, d.NOT_READ) if d.wording(standin, name)["sentence"] is None)
    page = dash.open(d.change_route(dropped), ready="P2")
    assert d.part(page, "worded").count() == 0 and d.part(page, "worded-by").count() == 0


# ---------------------------------------------------------------- D.24

def every_ran(answers: list[Any]) -> set[str]:
    found: set[str] = set()

    def look(value: Any) -> None:
        if isinstance(value, dict):
            if isinstance(value.get("ran"), str):
                found.add(d.words(value["ran"]))
            for v in value.values():
                look(v)
        elif isinstance(value, list):
            for v in value:
                look(v)

    for answer in answers:
        look(answer)
    return found


RAN_PAGES = [ROUTES["P2"] + "?tab=run", ROUTES["P7"], ROUTES["P9"] + f"?part={d.PART}", "plan"]


@pytest.mark.parametrize("address", RAN_PAGES, ids=["a-change", "a-scenario", "a-part", "a-plan"])
def test_d_24_every_command_shown_is_the_calls_ran_and_copy_copies_it(dash: Dash, standin: Standin, address: str) -> None:
    """D.24: every `ran` row shows a call's `ran` whole, and its Copy puts that text on the
    clipboard."""
    if address == "plan":
        address = d.run_route(d.planned(standin)["name"])
    page = dash.open(address)
    rows = page.locator('[data-piece="ran"], [data-line="ran"]')        # the second is the map's own name for it
    assert rows.count() >= 1, "the page shows no command it ran"
    given = every_ran([r.json for r in standin.calls() if r.status in (200, 201)])
    for i in range(rows.count()):
        shown = d.words(rows.nth(i).locator("code").inner_text())
        assert shown in given, f"{shown!r} is not a `ran` of any answer"
        rows.nth(i).locator("button[data-copy]").click()
        page.wait_for_function("n => window.__copied.length > n", arg=i)
        assert d.words(dash.copied()[-1]) == shown


def test_d_24_an_altered_ran_is_the_one_shown(dash: Dash, standin: Standin) -> None:
    """D.24: the command shown is read from the call, not built by the page."""
    planted = "poisson-prove diff planted-a planted-b --json --planted"
    standin.alter("GET", f"/comparisons/{SWAP}", lambda body, seen: body.update(ran=planted))
    page = dash.open(ROUTES["P2"] + "?tab=run", ready="P2")
    assert planted in [d.words(t) for t in d.part(page, "ran").locator("code").all_inner_texts()]


# ---------------------------------------------------------------- D.25

def test_d_25_a_run_with_no_role_reads_not_recorded(dash: Dash, standin: Standin) -> None:
    """D.25: a run's `role: null` reads "not recorded" in the kind column, never empty."""
    name, job = f"{S}-arm-5", f"{S}-compare-5"
    d.everywhere(standin, name, lambda record: record.update(role=None) if "role" in record else None)
    for record in (name, job):          # its start is recorded, so only its kind can read "not recorded"
        d.everywhere(standin, record, lambda r: r.update(started=d.started(plan=job)) if "started" in r else None)
    page = dash.open(ROUTES["P3"], ready="P3")
    row = page.locator(f'[data-row="{name}"], [data-row="{job}"]').first
    text = d.text_of(row)
    assert "You · Start" in text, "the row does not show the start the test recorded"
    assert "not recorded" in text, "a run with no role does not read not recorded"
    assert not re.search(r"\b(comparison|baseline|one conversation)\b", text), "a run with no role is given a kind"
    other = d.text_of(page.locator(f'[data-row="{S}-arm-6"], [data-row="{S}-compare-6"]').first)
    assert "comparison" in other, "a run whose role is known does not read its kind"


def test_d_25_a_conversation_with_no_seed_is_named_by_its_try(dash: Dash, standin: Standin) -> None:
    """D.25: a `null` seed reads "seed not recorded", and the conversation is named by its
    replicate."""
    row = d.row_of(standin, SWAP_RUN, "refund-simple", 103)

    def unseed(record: dict) -> None:
        if record.get("id") == row["id"] or record.get("row") == row["id"]:
            record["seed"] = None

    for held in list(standin.lists.values()) + [a for _, a in standin.one.values()]:
        for item in (held.get("items", []) if isinstance(held, dict) else []):
            if isinstance(item, dict):
                unseed(item)
                if (item.get("after") or {}).get("row") == row["id"]:
                    item["seed"] = None
    d.row_doc(standin, SWAP_RUN, row)["seed"] = None
    page = dash.open(f"/{S}/runs/{SWAP_RUN}/conversations/{row['id']}", ready="P8")
    assert d.state(page) == "shown"
    text = d.main_text(page)
    assert "seed not recorded" in text
    assert re.search(r"\btry \d+\b", d.text_of(d.part(page, "title"))), "the conversation is named by its replicate"
    assert "seed 0" not in text and "seed null" not in text.lower()


def test_d_25_a_part_with_no_count_shows_none(dash: Dash, standin: Standin) -> None:
    """D.25: `ended_here: null` on a part shows no count, never 0."""
    def change(body: dict, seen: Any) -> None:
        for held in body["nodes"].values():
            held["ended_here"] = None

    standin.alter("GET", f"/systems/{S}/map", change)
    page = dash.open(ROUTES["P9"], ready="P9")
    parts = page.locator("[data-map] [data-part]")
    on_map = [n for n in standin.get(f"/systems/{S}/map")["map"]["nodes"] if n["kind"] != "scenario"]
    assert parts.count() == len(on_map) >= 4 and page.locator("[data-map] [data-ended-here]").count() == 0
    for text in parts.all_inner_texts():
        assert not re.search(r"\b0\b", text), f"a part with no count shows 0: {text!r}"
    assert not re.search(r"\b0 (ended|conversations ended)", d.main_text(page))


def test_d_25_setup_that_is_not_known_reads_not_known_on_changes(dash: Dash, standin: Standin) -> None:
    """D.25: `setup_behind: null` reads "not known" in the band of Changes, never 0 and never
    "up to date"."""
    assert standin.get(f"/systems/{S}")["setup_behind"] is None
    page = dash.open(ROUTES["P1"], ready="P1")
    text = d.text_of(d.fact(page, "setup"))
    assert "not known" in text and "up to date" not in text and not d.numbers_in(text)


def test_d_25_steps_that_were_not_captured_read_unknown_with_the_setting(dash: Dash, standin: Standin) -> None:
    """D.25: where steps were not captured, the page reads "Unknown" and names the setting that
    turns capture on, as the call gives it."""
    held = standin.where[(f"/comparisons/{WORSE}/where", None)][1]
    assert held["after"]["captured"] is False and held["after"]["setting"]
    page = dash.open(ROUTES["P7"] + "?change=9", ready="P7")
    sheet = d.part(page, "funnel-sheet")
    assert sheet.get_attribute("data-state") == "not-captured"
    assert "Unknown" in d.text_of(sheet) and held["after"]["setting"] in d.text_of(sheet)
    assert d.part(page, "funnel").count() == 0


def test_d_25_no_null_is_drawn_as_an_empty_cell(dash: Dash, standin: Standin) -> None:
    """D.25: on Runs, where the fixture's runs have no `started`, no cell of the table is empty
    and none reads 0 for what is not known."""
    page = dash.open(ROUTES["P3"], ready="P3")
    cells = page.locator("main [data-row] td").evaluate_all(
        "tds => tds.map(td => (td.innerText || '').trim() + [...td.querySelectorAll('[title],[aria-label]')].map(e => e.getAttribute('title') || e.getAttribute('aria-label')).join(''))")
    assert cells and all(cells), "a cell of the Runs table is empty"
    assert "not recorded" in d.main_text(page)
