"""D.41 to D.55: the funnel, from Trace's `steps`, and the waterfall, from Trace's named timings."""

from __future__ import annotations

import re
from typing import Any, Callable

import pytest

import d_support as d
from d_support import BASE, ROUTES, S, SWAP, SWAP_RUN, Dash, Standin

WHERE = f"/comparisons/{SWAP}/where"
NO_STEP_COUNTS = "The installed Trace does not print step counts. poisson doctor shows its version."
P2_OPEN = d.change_route(SWAP) + f"?scenario={d.SCENARIO}"


# ---------------------------------------------------------------- the funnel

def trace_steps(standin: Standin, scenario: str | None = d.SCENARIO) -> tuple[list[dict], list[dict]]:
    """Trace's own steps for the model swap, as held: this change's (`b`) and the baseline's (`a`).

    They are read wherever O37 carries Trace's document. With `max_mde_hr` asked it is Trace's
    `compare`; without it, as the pages ask, `compare` is null and each side carries its own
    run's `where` document, which the pages draw."""
    held = standin.where[(WHERE, scenario)][1]
    if isinstance(held.get("compare"), dict):
        return held["compare"]["steps"]["b"], held["compare"]["steps"]["a"]
    return held["after"]["where"]["steps"], held["before"]["where"]["steps"]


def alter_trace(standin: Standin, change: Callable[[dict], None]) -> None:
    """Change Trace's own documents wherever O37 or O36 carries them for the model swap."""
    def on_o37(body: dict, seen: Any) -> None:
        for doc in (body["compare"], body["before"]["where"], body["after"]["where"]):
            if isinstance(doc, dict):
                change(doc)

    def on_o36(body: dict, seen: Any) -> None:
        if isinstance(body.get("where"), dict):
            change(body["where"])

    standin.alter("GET", WHERE, on_o37)
    standin.alter("GET", rf"/runs/({SWAP_RUN}|{BASE})/where", on_o36)


def each_steps(doc: dict) -> list[list[dict]]:
    steps = doc.get("steps")
    if isinstance(steps, dict):
        return [steps["a"], steps["b"]]
    return [steps] if isinstance(steps, list) else []


def funnel_rows(page: Any) -> list[dict]:
    return page.locator('[data-piece="funnel"] [data-step]').evaluate_all(
        """rows => rows.map(r => { const t = n => { const e = r.querySelector(`[data-piece="${n}"]`); return e ? e.textContent.replace(/\\s+/g, ' ').trim() : null; };
              const name = r.querySelector('[data-piece="step-name"]');
              return {step: Number(r.dataset.step), name: t('step-name'), title: name ? name.getAttribute('title') : null,
                      reached: t('reached'), ended: t('ended'), baseline: t('baseline-reached'), bar: !!r.querySelector('[data-piece="bar"]')}; })""")


def first_number(text: str | None) -> int | None:
    found = d.numbers_in(text or "")
    return int(float(found[0])) if found else None


def counts(rows: list[dict]) -> list[tuple]:
    return [(r["step"], first_number(r["reached"]), first_number(r["ended"]), first_number(r["baseline"])) for r in rows]


@pytest.mark.parametrize("address", [ROUTES["P7"], P2_OPEN], ids=["on-a-scenario", "in-a-changes-opened-row"])
def test_d_41_the_funnel_has_one_row_per_entry_of_traces_steps(dash: Dash, standin: Standin, address: str) -> None:
    """D.41: the funnel has one row per entry of Trace's `steps`, from step 1 to the last, with
    that entry's `reached` and `ended_here`, and the baseline's `reached` at the same step."""
    change, baseline = trace_steps(standin)
    page = dash.open(address)
    assert d.part(page, "funnel-sheet").get_attribute("data-state") == "drawn"
    rows = funnel_rows(page)
    by_step = {e["step"]: e["reached"] for e in baseline}
    assert counts(rows) == [(e["step"], e["reached"], e["ended_here"], by_step.get(e["step"])) for e in change]
    assert all(r["bar"] for r in rows)
    assert all(str(e["ended_here"]) in r["ended"] and "ended here" in r["ended"] for r, e in zip(rows, change))
    asked = [r for r in standin.calls("O37") if r.path == WHERE]
    assert asked and all(r.query.get("scenario") in ([d.SCENARIO], None) for r in asked)


def test_d_41_the_contracts_own_steps_field_is_not_drawn(dash: Dash, standin: Standin) -> None:
    """D.41: with the contract's `steps` field beside the document altered, the funnel
    is unchanged."""
    page = dash.open(ROUTES["P7"], ready="P7")
    before = counts(funnel_rows(page))

    def change(body: dict, seen: Any) -> None:
        for side in ("before", "after"):
            body[side]["steps"] = [{"step": i, "name": f"planted-{i}", "reached": 900 + i, "ended_here": 800 + i} for i in range(9)]

    standin.alter("GET", WHERE, change)
    standin.alter("GET", rf"/runs/({SWAP_RUN}|{BASE})/where", lambda body, seen: body.update(
        steps=[{"step": i, "name": f"planted-{i}", "reached": 900 + i, "ended_here": 800 + i} for i in range(9)]))
    page = dash.open(ROUTES["P7"], ready="P7")
    assert counts(funnel_rows(page)) == before
    assert "planted-" not in d.main_text(page) and not re.search(r"\b[89]0\d\b", d.main_text(page))


def test_d_41_the_funnel_follows_traces_own_steps(dash: Dash, standin: Standin) -> None:
    """D.41: with Trace's own `steps` altered, the funnel follows them."""
    def change(doc: dict) -> None:
        for steps in each_steps(doc):
            steps[:] = steps[:3]
            for entry in steps:
                entry["reached"], entry["ended_here"] = 70 + entry["step"], 40 + entry["step"]

    alter_trace(standin, change)
    for address in (ROUTES["P7"], P2_OPEN):
        page = dash.open(address)
        assert counts(funnel_rows(page)) == [(1, 71, 41, 71), (2, 72, 42, 72), (3, 73, 43, 73)], address


def test_d_42_a_rows_name_is_its_most_common_label(dash: Dash, standin: Standin) -> None:
    """D.42: a row's name is the entry's most common label; with one label, that label alone."""
    change, _ = trace_steps(standin)
    page = dash.open(ROUTES["P7"], ready="P7")
    rows = funnel_rows(page)
    assert [r["name"] for r in rows] == [max(e["labels"], key=lambda label: label["count"])["label"] for e in change]
    assert not any("other" in r["name"] for r in rows)


def test_d_42_more_labels_read_and_n_others_with_the_list_in_the_title(dash: Dash, standin: Standin) -> None:
    """D.42: when more than one label has a count, the name is the first by count, ties by
    Trace's own order, with "and N others", and the title lists them with their counts."""
    def change(doc: dict) -> None:
        for steps in each_steps(doc):
            steps[1]["labels"] = [{"label": "planted_minor", "count": 2}, {"label": "planted_first", "count": 7},
                                  {"label": "planted_tied", "count": 7}]
            steps[2]["labels"] = [{"label": "planted_main", "count": 5}, {"label": "planted_one", "count": 1}, {"label": "planted_two", "count": 1}]

    alter_trace(standin, change)
    page = dash.open(ROUTES["P7"], ready="P7")
    rows = {r["step"]: r for r in funnel_rows(page)}
    assert rows[2]["name"] == "planted_first and 2 others"
    assert rows[3]["name"] == "planted_main and 2 others"
    for label, count in (("planted_minor", 2), ("planted_first", 7), ("planted_tied", 7)):
        assert re.search(rf"{label}\D{{0,4}}{count}\b", rows[2]["title"] or ""), rows[2]["title"]


LONG_NAME = "escalate_to_the_refunds_and_compensation_desk_after_identity_check_step_" + "x" * 8
DIGEST = "sha256:1e72c23de9b3ea59"


def test_d_42_a_name_of_80_characters_and_a_digest_are_shown_whole_and_the_bars_stay_in_view(dash: Dash, standin: Standin) -> None:
    """D.42: Trace names a step by the nearest step, tool, graph node or agent name, up to 80
    characters, and writes a longer or unprintable name as `sha256:` and 16 hex. The funnel
    shows either as Trace gives it, cut nowhere, and a long name wraps in its own cell: the
    table does not grow wider than its sheet, so no bar is pushed out of view."""
    assert len(LONG_NAME) == 80

    def change(doc: dict) -> None:
        for steps in each_steps(doc):
            steps[0]["labels"] = [{"label": LONG_NAME, "count": 9}]
            steps[1]["labels"] = [{"label": DIGEST, "count": 9}]
            steps[2]["labels"] = [{"label": LONG_NAME, "count": 5}, {"label": DIGEST, "count": 2}]

    alter_trace(standin, change)
    page = dash.open(ROUTES["P7"], ready="P7")
    rows = {r["step"]: r for r in funnel_rows(page)}
    assert rows[1]["name"] == LONG_NAME and rows[2]["name"] == DIGEST
    assert rows[3]["name"] == f"{LONG_NAME} and 1 other" and DIGEST in (rows[3]["title"] or "")
    box = page.locator('[data-piece="funnel-sheet"] .scroll').first.evaluate("e => [e.scrollWidth, e.clientWidth]")
    assert box[0] <= box[1] + 1, f"the funnel is {box[0]}px wide in a sheet of {box[1]}px"
    bars = page.locator('[data-piece="funnel"] [data-piece="bar"]').evaluate_all("es => es.map(e => e.getBoundingClientRect().width)")
    assert bars and min(bars) >= 120, bars


def planted_underscores(doc: dict) -> None:
    doc.update(_reached=[991, 992, 993], _timed_out=977, _half_step=9.75, _last_step=96, _how="planted-method", _planted="planted-underscore")
    for steps in each_steps(doc):
        for entry in steps:
            entry["_reached"], entry["_ended"] = 955, 944
    timings = doc.get("timings")
    for side in ([timings] if isinstance(timings, dict) and "items" in timings else list((timings or {}).values())):
        if isinstance(side, dict):
            side["_listed"] = 933
            for item in side.get("items") or []:
                item["_offset_ns"] = 922


@pytest.mark.parametrize("address", [ROUTES["P7"], P2_OPEN, ROUTES["P8"] + "?tab=timeline", ROUTES["P5"], d.change_route(SWAP)])
def test_d_43_underscore_keys_change_no_page(dash: Dash, standin: Standin, address: str) -> None:
    """D.43 (KT13): with underscore keys added to Trace's documents, and with every one taken
    away, each page is the same."""
    page = dash.open(address)
    plain = d.main_text(page)
    alter_trace(standin, planted_underscores)
    page = dash.open(address)
    assert d.main_text(page) == plain
    text = d.main_text(page)
    assert "planted" not in text and not re.search(r"\b9[2-9]\d\b", text)

    def strip(doc: Any) -> None:
        if isinstance(doc, dict):
            for key in [k for k in doc if k.startswith("_")]:
                del doc[key]
            for value in doc.values():
                strip(value)
        elif isinstance(doc, list):
            for value in doc:
                strip(value)

    alter_trace(standin, strip)
    page = dash.open(address)
    assert d.main_text(page) == plain


def test_d_43_no_served_script_reads_an_underscore_key() -> None:
    """D.43: no served script names one of Trace's internal keys."""
    for served, text in d.text_files().items():
        for key in ("_reached", "_timed_out", "_half_step", "_last_step", "_how"):
            assert key not in text, f"{served} names {key}"


@pytest.mark.parametrize("address", [ROUTES["P7"], P2_OPEN], ids=["on-a-scenario", "in-a-changes-opened-row"])
def test_d_44_what_trace_cannot_say_is_under_every_funnel(dash: Dash, standin: Standin, address: str) -> None:
    """D.44: the document's `cannot_say` lines are under the funnel, as given."""
    planted = ["Planted: Trace places where a run ended, not why.", "Planted: it cannot say the tool call caused it."]
    alter_trace(standin, lambda doc: doc.update(cannot_say=list(planted)))
    page = dash.open(address)
    sheet = d.part(page, "funnel-sheet")
    assert [d.words(t) for t in d.part(page, "cannot-say", sheet).all_inner_texts()] == planted
    funnel, said = d.box(d.part(page, "funnel", sheet)), d.box(d.part(page, "cannot-say", sheet).first)
    assert said["y"] >= funnel["y"] + funnel["h"] - 1, "the lines are not under the funnel"


def test_d_44_the_excluded_line_shows_only_when_the_count_is_above_0(dash: Dash, standin: Standin) -> None:
    """D.44: the line saying how many conversations are not on Trace's step clock shows only
    when `run.placement.excluded` is above 0."""
    page = dash.open(ROUTES["P7"], ready="P7")
    assert d.part(page, "excluded").count() == 0 and "step clock" not in d.main_text(page)

    def change(doc: dict) -> None:
        for run in ([doc["run"]] if "run" in doc else []) + [r for r in (doc.get("runs") or {}).values() if isinstance(r, dict)]:
            if "placement" in run:
                run["placement"]["excluded"] = {**{k: 0 for k in run["placement"]["excluded"]}, "no trace": 2}

    alter_trace(standin, change)
    for address in (ROUTES["P7"], P2_OPEN):
        page = dash.open(address)
        assert d.text_of(d.part(page, "excluded")) == "2 conversations are not on Trace's step clock and are not counted here."


def test_d_45_with_no_steps_key_the_sheet_says_trace_prints_no_step_counts(dash: Dash, standin: Standin) -> None:
    """D.45: with Trace's `steps` key absent, the funnel sheet says the installed Trace does not
    print step counts, and draws no bars from anything else."""
    alter_trace(standin, lambda doc: doc.pop("steps", None))
    for address in (ROUTES["P7"], P2_OPEN):
        page = dash.open(address)
        sheet = d.part(page, "funnel-sheet")
        assert sheet.get_attribute("data-state") == "no-step-counts"
        assert NO_STEP_COUNTS in d.text_of(sheet)
        assert d.part(page, "funnel").count() == 0 and page.locator("main [data-step]").count() == 0
        assert d.part(page, "bar", sheet).count() == 0


def test_d_45_empty_steps_are_the_not_captured_state_never_an_empty_funnel(dash: Dash, standin: Standin) -> None:
    """D.45: with `steps: []`, the sheet is the "steps not captured" state."""
    def change(doc: dict) -> None:
        doc["steps"] = {"a": [], "b": []} if isinstance(doc.get("steps"), dict) else []

    alter_trace(standin, change)
    for address in (ROUTES["P7"], P2_OPEN):
        page = dash.open(address)
        sheet = d.part(page, "funnel-sheet")
        assert sheet.get_attribute("data-state") == "not-captured"
        assert d.part(page, "funnel").count() == 0 and page.locator("main [data-step]").count() == 0
        assert "Unknown" in d.text_of(sheet)


def test_d_46_the_two_funnels_show_the_same_counts(dash: Dash, standin: Standin) -> None:
    """D.46: for the same change and scenario, the funnel on P7 and the one in P2's opened row
    show the same rows, names and counts."""
    for scenario in ("refund-simple", "order-status"):
        on_scenario = funnel_rows(dash.open(f"/{S}/scenarios/{scenario}?change=12", ready="P7"))
        in_change = funnel_rows(dash.open(d.change_route(SWAP) + f"?scenario={scenario}", ready="P2"))
        strip = lambda rows: [(r["step"], r["name"], r["reached"], r["ended"], r["baseline"]) for r in rows]  # noqa: E731
        assert on_scenario and strip(on_scenario) == strip(in_change), scenario


def test_d_46_each_funnel_is_its_own_scenarios(dash: Dash, standin: Standin) -> None:
    """D.46: the funnel is asked for and drawn for the one scenario: with Trace's steps for one
    scenario altered, that scenario's two funnels follow and another scenario's do not."""
    def change(body: dict, seen: Any) -> None:
        if seen.one("scenario") == "order-status":
            for side in ("a", "b") if isinstance(body.get("compare"), dict) else ():
                for entry in body["compare"]["steps"][side]:
                    entry["reached"] = 50 + entry["step"]
            for side in ("before", "after"):
                for entry in body[side]["where"]["steps"]:
                    entry["reached"] = 50 + entry["step"]

    standin.alter("GET", WHERE, change)
    for address in (f"/{S}/scenarios/order-status", d.change_route(SWAP) + "?scenario=order-status"):
        assert [c[1] for c in counts(funnel_rows(dash.open(address)))] == [51, 52, 53, 54, 55], address
    change_steps, _ = trace_steps(standin)
    for address in (ROUTES["P7"], P2_OPEN):
        assert [c[1] for c in counts(funnel_rows(dash.open(address)))] == [e["reached"] for e in change_steps], address


def test_d_46_an_opened_row_shows_how_its_conversations_ended(dash: Dash, standin: Standin) -> None:
    """D.46: opening a funnel row shows how they ended, from `ends`, zeros left out."""
    change, _ = trace_steps(standin)
    entry = next(e for e in change if e["ended_here"])
    page = dash.open(ROUTES["P7"], ready="P7")
    row = page.locator(f'[data-piece="funnel"] [data-step="{entry["step"]}"]')
    assert d.part(page, "ends", row).count() == 0
    row.locator("[aria-expanded]").first.click()
    ends = d.text_of(d.part(page, "ends", row))
    for word, count in entry["ends"].items():
        if count:
            assert re.search(rf"{count}\D{{0,3}}{word}|{word}\D{{0,3}}{count}", ends), f"{word}: {count} is not in {ends!r}"
        else:
            assert word not in ends, f"a zero is shown: {word}"


# ---------------------------------------------------------------- the waterfall

ERR = ("order-status", 104)                 # the conversation of the model swap's run that ended in an error


def timing_key(standin: Standin, scenario: str = d.SCENARIO, seed: int = d.SEED) -> tuple[dict, str]:
    row = d.row_of(standin, SWAP_RUN, scenario, seed)
    return row, f"{row['config_hash']}:{row['replicate']}"


def items(standin: Standin, scenario: str = d.SCENARIO, seed: int = d.SEED) -> tuple[dict, dict]:
    """Trace's `timings` items for a conversation of the model swap: this change's and the baseline's.
    Read from Trace's `compare` where O37 carries one, else from each side's own `where`
    document, as `trace_steps` reads the steps."""
    _, key = timing_key(standin, scenario, seed)
    answer = standin.timings[(WHERE, key)]
    if isinstance(answer.get("compare"), dict):
        held = answer["compare"]["timings"]
        return held["b"]["items"][0], held["a"]["items"][0]
    return answer["after"]["where"]["timings"]["items"][0], answer["before"]["where"]["timings"]["items"][0]


def alter_timings(standin: Standin, change: Callable[[dict, str], None]) -> None:
    """Change Trace's `timings` wherever a call carries them: `change(side, "a" or "b")`."""
    def on_o37(body: dict, seen: Any) -> None:
        compare = body.get("compare")
        if isinstance(compare, dict) and isinstance(compare.get("timings"), dict):
            for side in ("a", "b"):
                change(compare["timings"][side], side)
        for side, key in (("a", "before"), ("b", "after")):
            where = body[key].get("where")
            if isinstance(where, dict) and isinstance(where.get("timings"), dict):
                change(where["timings"], side)

    standin.alter("GET", WHERE, on_o37)


def timeline(dash: Dash, scenario: str = d.SCENARIO, seed: int = d.SEED) -> Any:
    page = dash.open(d.conversation_route(scenario=scenario, seed=seed, tab="timeline"), ready="P8")
    d.part(page, "timeline").wait_for()
    return page


def spans(page: Any, side: str) -> list[dict]:
    return page.locator(f'[data-piece="waterfall"] [data-side="{side}"] [data-span]').evaluate_all(
        """rows => rows.map(r => { const bar = r.querySelector('[data-piece="bar"]'); const b = bar.getBoundingClientRect();
              const t = n => { const e = r.querySelector(`[data-piece="${n}"]`); return e ? e.textContent.replace(/\\s+/g, ' ').trim() : null; };
              return {id: r.dataset.span, depth: Number(r.dataset.depth), kind: r.dataset.kind, name: t('span-name'), duration: t('duration'),
                      error: t('error-type'), message: t('error-message'), x: b.left, w: b.width, y: r.getBoundingClientRect().top,
                      open: bar.hasAttribute('data-open'), label: bar.getAttribute('title') || bar.getAttribute('aria-label') || '',
                      indent: (r.querySelector('[data-piece="span-name"]') || r).getBoundingClientRect().left}; })""")


def test_d_47_opening_timeline_asks_for_this_conversations_timings_once(dash: Dash, standin: Standin) -> None:
    """D.47: opening Timeline sends O37 with `timings_of` for this conversation's `config_hash`
    and `replicate`, once; going back and forth between the tabs does not send it again."""
    _, key = timing_key(standin)
    page = dash.open(ROUTES["P8"], ready="P8")
    assert [r for r in standin.calls("O36", "O37") if "timings_of" in r.query] == [], "the timings were asked before Timeline was opened"
    page.get_by_role("tab", name="Timeline").click()
    d.part(page, "waterfall").wait_for()
    standin.settle()
    page.get_by_role("tab", name="Transcript").click()
    page.get_by_role("tab", name="Timeline").click()
    d.part(page, "waterfall").wait_for()
    standin.settle()
    asked = [r for r in standin.calls("O36", "O37") if "timings_of" in r.query]
    assert [(r.call, r.path, r.query["timings_of"]) for r in asked] == [("O37", WHERE, [key])]


def test_d_47_a_run_with_no_comparison_asks_o36(dash: Dash, standin: Standin) -> None:
    """D.47: for a conversation of a run with no comparison, the timings are asked through O36."""
    row = d.row_of(standin, BASE, d.SCENARIO, d.SEED)
    d.row_doc(standin, BASE, row)["pair"] = None
    page = dash.open(d.conversation_route(run=BASE, tab="timeline"), ready="P8")
    d.part(page, "timeline").wait_for()
    standin.settle()
    asked = [r for r in standin.calls("O36", "O37") if "timings_of" in r.query]
    assert [(r.call, r.path, r.query["timings_of"]) for r in asked] == [("O36", f"/runs/{BASE}/where", [f"{row['config_hash']}:{row['replicate']}"])]


def test_d_48_one_row_per_span_each_under_its_parent(dash: Dash, standin: Standin) -> None:
    """D.48: the waterfall has one row per entry of the item's `steps` and `parents`, each once,
    indented under the row its `parent_id` names, in start order."""
    page = timeline(dash)
    assert d.part(page, "timeline").get_attribute("data-state") == "drawn"
    for side, item in zip(("after", "before"), items(standin)):
        entries = item["parents"] + item["steps"]
        rows = spans(page, side)
        assert sorted(r["id"] for r in rows) == sorted(e["span_id"] for e in entries), side
        by_id = {r["id"]: r for r in rows}
        order = [r["id"] for r in rows]
        for entry in entries:
            row, parent = by_id[entry["span_id"]], entry["parent_id"]
            assert row["kind"] == entry["kind"]
            if parent is None:
                assert row["depth"] == 0
            else:
                assert row["depth"] == by_id[parent]["depth"] + 1
                assert order.index(parent) < order.index(entry["span_id"]), "a row is above its parent"
                assert row["indent"] > by_id[parent]["indent"], "a row is not indented under its parent"
        children = [e["span_id"] for e in sorted(item["steps"], key=lambda e: e["offset_ns"])]
        assert [i for i in order if i in children] == children, "rows are not in start order"


def test_d_48_both_sides_are_on_one_axis_before_above_after(dash: Dash, standin: Standin) -> None:
    """D.48: Before, the baseline, is drawn above After, this change, whichever of the two was
    opened; and both on one axis: the same place for time zero and the same width for the same
    time."""
    page = timeline(dash)
    after, before = spans(page, "after"), spans(page, "before")
    assert max(r["y"] for r in before) < min(r["y"] for r in after), "the baseline is not above this change"
    b_item, a_item = items(standin)
    scale = {}
    for name, rows, item in (("after", after, b_item), ("before", before, a_item)):
        by_id = {r["id"]: r for r in rows}
        root = item["parents"][0]
        scale[name] = by_id[root["span_id"]]["w"] / root["duration_ns"]
        assert root["offset_ns"] == 0
        scale[name + "-origin"] = by_id[root["span_id"]]["x"]
    assert abs(scale["after-origin"] - scale["before-origin"]) <= 1, "the two sides do not start at the same place"
    assert abs(scale["after"] - scale["before"]) / scale["after"] < 0.02, "the two sides are not drawn to one scale"


def geometry_matches(rows: list[dict], item: dict) -> None:
    entries = {e["span_id"]: e for e in item["parents"] + item["steps"]}
    by_id = {r["id"]: r for r in rows}
    root = next(e for e in item["parents"] if e["parent_id"] is None)
    per_ns = by_id[root["span_id"]]["w"] / root["duration_ns"]
    origin = by_id[root["span_id"]]["x"] - root["offset_ns"] * per_ns
    for span_id, entry in entries.items():
        if entry["duration_ns"] is None:
            continue
        row = by_id[span_id]
        assert abs(row["x"] - (origin + entry["offset_ns"] * per_ns)) <= 1.5, f"{span_id} does not start at its offset_ns"
        assert abs(row["w"] - entry["duration_ns"] * per_ns) <= 1.5, f"{span_id} is not duration_ns long"


def test_d_49_each_bar_starts_at_offset_ns_and_is_duration_ns_long(dash: Dash, standin: Standin) -> None:
    """D.49: each bar's start and length follow Trace's `offset_ns` and `duration_ns`, and the
    number after it is Trace's duration."""
    page = timeline(dash)
    for side, item in zip(("after", "before"), items(standin)):
        rows = spans(page, side)
        geometry_matches(rows, item)
        by_id = {r["id"]: r for r in rows}
        for entry in item["steps"]:
            shown = d.numbers_in(by_id[entry["span_id"]]["duration"] or "")
            assert shown, f"no duration after {entry['span_id']}'s bar"
            ms = entry["duration_ns"] / 1e6
            assert any(abs(float(n) - v) < 0.6 for n in shown for v in (ms, ms / 1000)), f"{by_id[entry['span_id']]['duration']!r} is not {ms} ms"


def test_d_49_the_drawing_uses_no_time_from_o39(dash: Dash, standin: Standin) -> None:
    """D.49: with O39's `start_ms` and `duration_ms` altered, the drawing is unchanged;
    with Trace's own altered, it follows."""
    page = timeline(dash)
    plain = [(r["id"], round(r["x"]), round(r["w"]), r["duration"]) for side in ("after", "before") for r in spans(page, side)]

    def skew(body: dict, seen: Any) -> None:
        for n, span in enumerate(body.get("spans") or []):
            span["start_ms"], span["duration_ms"] = 5000 + 911 * n, 7000 + 133 * n

    standin.alter("GET", r"/runs/[^/]+/rows/[^/]+", skew)
    page = timeline(dash)
    assert [(r["id"], round(r["x"]), round(r["w"]), r["duration"]) for side in ("after", "before") for r in spans(page, side)] == plain

    def stretch(side: dict, which: str) -> None:
        for item in side.get("items") or []:
            for entry in item["steps"]:
                if entry["step"] == 2:
                    entry["offset_ns"], entry["duration_ns"] = 700_000_000, 150_000_000

    alter_timings(standin, stretch)
    page = timeline(dash)
    moved_b, moved_a = items(standin)
    for item in (moved_b, moved_a):
        for entry in item["steps"]:
            if entry["step"] == 2:
                entry.update(offset_ns=700_000_000, duration_ns=150_000_000)
    geometry_matches(spans(page, "after"), moved_b)
    geometry_matches(spans(page, "before"), moved_a)


def test_d_50_a_spans_name_is_o39s_for_the_same_id(dash: Dash, standin: Standin) -> None:
    """D.50: a span's name is O39's for the same id, not Trace's label."""
    row, _ = timing_key(standin)
    doc = d.row_doc(standin, SWAP_RUN, row)
    names = {s["id"]: s["name"] for s in doc["spans"]}
    b_item, _ = items(standin)
    labels = {e["span_id"]: e["label"] for e in b_item["steps"]}
    assert any(names[i] != labels[i] for i in labels), "the fixture's names and labels are the same; the test would hold nothing"
    page = timeline(dash)
    for r in spans(page, "after"):
        assert r["name"] == names[r["id"]], f"{r['id']} is named {r['name']!r}"
    pair = doc["pair"]
    other = {s["id"]: s["name"] for s in standin.get(f"/runs/{pair['run']}/rows/{pair['row']}")["spans"]}
    for r in spans(page, "before"):
        assert r["name"] == other[r["id"]]


def test_d_50_a_span_o39_does_not_list_is_named_by_its_kind(dash: Dash, standin: Standin) -> None:
    """D.50: a span with no match in O39 is named by its kind alone."""
    row, _ = timing_key(standin)
    doc = d.row_doc(standin, SWAP_RUN, row)
    gone = doc["spans"][2]
    doc["spans"] = [s for s in doc["spans"] if s["id"] != gone["id"]]
    page = timeline(dash)
    by_id = {r["id"]: r for r in spans(page, "after")}
    assert by_id[gone["id"]]["name"] == gone["kind"]
    assert by_id[doc["spans"][1]["id"]]["name"] == doc["spans"][1]["name"]


def test_d_50_names_show_when_text_was_not_captured(dash: Dash, standin: Standin) -> None:
    """D.50: names and kinds are shown whether or not text was captured."""
    d.everywhere(standin, SWAP_RUN, lambda record: record["captured"].update(text=False) if "captured" in record else None)
    # O40 answers 200 for a row whose text was not captured, as the server does at contract 1.2.
    standin.answer("GET", r"/runs/[^/]+/rows/[^/]+/content", 200, {"schema": "poisson.api.content/1", "captured": False,
                                                                 "items": [], "setting": "[capture] content"})
    row, _ = timing_key(standin)
    names = {s["id"]: s["name"] for s in d.row_doc(standin, SWAP_RUN, row)["spans"]}
    page = timeline(dash)
    assert {r["id"]: r["name"] for r in spans(page, "after")} == names


def error_facts(standin: Standin) -> tuple[dict, dict[str, str]]:
    """The conversation that ended in an error: its O39 document, and the message O40 gives for
    each span an error item names."""
    row = d.row_of(standin, SWAP_RUN, *ERR)
    doc = d.row_doc(standin, SWAP_RUN, row)
    content = standin.get(f"/runs/{SWAP_RUN}/rows/{row['id']}/content")
    messages = {i["span_id"]: i["content"]["text"] for i in content["items"] if i["role"] == "error"}
    assert messages and all(messages)
    return doc, messages


def test_d_51_an_errors_bar_shows_its_type_name_and_no_message_before_the_text_is_read(dash: Dash, standin: Standin) -> None:
    """D.51: an error's bar shows O39's `error_type`. With no O40 call made, no
    message is anywhere in the page."""
    doc, messages = error_facts(standin)
    page = timeline(dash, *ERR)
    by_id = {r["id"]: r for r in spans(page, "after")}
    failed = [s for s in doc["spans"] if s["error_type"]]
    assert failed
    for span in failed:
        assert by_id[span["id"]]["error"] == span["error_type"]
        assert by_id[span["id"]]["message"] is None
    assert not [r for r in by_id.values() if r["error"] and r["id"] not in {s["id"] for s in failed}]
    assert standin.calls("O40") == []
    assert "upstream timed out" not in d.whole_text(page) and "PCT-" not in d.whole_text(page)
    orange = page.locator(f'[data-side="after"] [data-span="{failed[-1]["id"]}"] [data-piece="bar"]')
    assert d.colour(orange, "background-color") in (d.TOKENS["light"]["cell-fail"], d.TOKENS["light"]["worse"], d.TOKENS["light"]["worse-tint"])


def test_d_51_after_the_transcript_is_read_the_message_follows_the_bar_o40_names(dash: Dash, standin: Standin) -> None:
    """D.51: once the Transcript has been read and O40's error item names the span, the message
    follows that span's bar; a span O40 does not name has none."""
    doc, messages = error_facts(standin)

    def one_only(body: dict, seen: Any) -> None:          # O40 names the last failed span alone
        body["items"] = [i for i in body["items"] if i["role"] != "error" or i["span_id"] == last]

    last = [s["id"] for s in doc["spans"] if s["error_type"]][-1]
    assert last in messages and len(messages) > 1
    standin.alter("GET", r"/runs/[^/]+/rows/[^/]+/content", one_only)
    page = timeline(dash, *ERR)
    page.get_by_role("tab", name="Transcript").click()
    page.wait_for_function("() => (document.querySelector('[data-piece=\"transcript\"]') || {dataset: {}}).dataset.state === 'text'")
    standin.settle()
    assert len(standin.calls("O40")) == len(d.text_paths(standin, SWAP_RUN, d.row_of(standin, SWAP_RUN, *ERR)))     # each side shown, once
    page.get_by_role("tab", name="Timeline").click()
    d.part(page, "waterfall").wait_for()
    by_id = {r["id"]: r for r in spans(page, "after")}
    assert by_id[last]["message"] == d.words(messages[last])
    assert [r["id"] for r in by_id.values() if r["message"]] == [last], "a span O40 did not name has a message"
    row = page.locator(f'[data-side="after"] [data-span="{last}"]')
    assert d.box(d.part(page, "error-message", row))["x"] >= d.box(d.part(page, "bar", row))["r"] - 1, "the message is not after the bar"


def test_d_51_each_span_o40_names_gets_its_own_message(dash: Dash, standin: Standin) -> None:
    """D.51: with O40 naming two spans, each bar is followed by its own message."""
    doc, messages = error_facts(standin)
    page = timeline(dash, *ERR)
    page.get_by_role("tab", name="Transcript").click()
    page.wait_for_function("() => (document.querySelector('[data-piece=\"transcript\"]') || {dataset: {}}).dataset.state === 'text'")
    page.get_by_role("tab", name="Timeline").click()
    d.part(page, "waterfall").wait_for()
    assert {r["id"]: r["message"] for r in spans(page, "after") if r["message"]} == {k: d.words(v) for k, v in messages.items()}


def test_d_51_a_message_o40_ties_to_no_span_stays_in_the_transcript(dash: Dash, standin: Standin) -> None:
    """D.51: with O40's error item lacking the span's id, the message is in the Transcript only."""
    doc, messages = error_facts(standin)

    def untie(body: dict, seen: Any) -> None:
        for item in body["items"]:
            if item["role"] == "error":
                item["span_id"] = None

    standin.alter("GET", r"/runs/[^/]+/rows/[^/]+/content", untie)
    page = timeline(dash, *ERR)
    page.get_by_role("tab", name="Transcript").click()
    page.wait_for_function("() => (document.querySelector('[data-piece=\"transcript\"]') || {dataset: {}}).dataset.state === 'text'")
    for text in messages.values():
        assert d.words(text) in d.text_of(d.part(page, "transcript"))
    page.get_by_role("tab", name="Timeline").click()
    d.part(page, "waterfall").wait_for()
    assert [r["id"] for r in spans(page, "after") if r["message"]] == []
    for text in messages.values():
        assert d.words(text) not in d.text_of(d.part(page, "timeline"))


def test_d_52_a_span_with_no_end_is_an_open_bar_titled_no_end_recorded(dash: Dash, standin: Standin) -> None:
    """D.52: a `null` duration is drawn as an open-ended bar to the conversation's end, titled
    "no end recorded"."""
    def unend(side: dict, which: str) -> None:
        if which == "b":
            for item in side.get("items") or []:
                item["steps"][-1]["duration_ns"] = None

    alter_timings(standin, unend)
    b_item, _ = items(standin)
    last, root = b_item["steps"][-1], b_item["parents"][0]
    page = timeline(dash)
    by_id = {r["id"]: r for r in spans(page, "after")}
    bar = by_id[last["span_id"]]
    assert bar["open"] and "no end recorded" in bar["label"]
    assert abs((bar["x"] + bar["w"]) - (by_id[root["span_id"]]["x"] + by_id[root["span_id"]]["w"])) <= 1.5, "the open bar does not run to the conversation's end"
    assert not d.numbers_in(bar["duration"] or ""), "a duration is shown for a span with no end"
    assert [r["id"] for r in by_id.values() if r["open"]] == [last["span_id"]]


def test_d_52_with_no_parents_the_rows_are_flat_and_one_line_says_so(dash: Dash, standin: Standin) -> None:
    """D.52: `parents: null` gives flat rows, and one line says the tree is not known."""
    page = timeline(dash)
    assert d.part(page, "tree-unknown").count() == 0

    def flatten(side: dict, which: str) -> None:
        for item in side.get("items") or []:
            item["parents"] = None

    alter_timings(standin, flatten)
    b_item, a_item = items(standin)
    page = timeline(dash)
    for side, item in (("after", b_item), ("before", a_item)):
        rows = spans(page, side)
        assert sorted(r["id"] for r in rows) == sorted(e["span_id"] for e in item["steps"])
        assert {r["depth"] for r in rows} == {0}
    assert d.part(page, "tree-unknown").count() == 1 and "not known" in d.text_of(d.part(page, "tree-unknown"))


def transcript_works(page: Any, standin: Standin) -> None:
    page.get_by_role("tab", name="Transcript").click()
    page.wait_for_function("() => (document.querySelector('[data-piece=\"transcript\"]') || {dataset: {}}).dataset.state === 'text'")
    standin.settle()
    # The text is read once for each side the Transcript shows: the conversation, and the other side of its pair.
    assert "PCT-PROMPT-MARKER" in d.text_of(d.part(page, "transcript")) and len(standin.calls("O40")) == len(d.text_paths(standin))


def test_d_53_a_conversation_trace_did_not_list_shows_why(dash: Dash, standin: Standin) -> None:
    """D.53: with the conversation in `not_listed`, Timeline shows the "timings not available"
    state with Trace's own `why`, and the Transcript still works."""
    row, key = timing_key(standin)
    why = "Planted: this conversation has no stored trace."

    def unlist(side: dict, which: str) -> None:
        side.update(items=[], listed=0, not_listed=[{"config_hash": row["config_hash"], "replicate_index": row["replicate"], "why": why}])

    alter_timings(standin, unlist)
    page = timeline(dash)
    panel = d.part(page, "timeline")
    assert panel.get_attribute("data-state") == "not-available" and why in d.text_of(panel)
    assert d.part(page, "waterfall").count() == 0 and page.locator("[data-span]").count() == 0
    transcript_works(page, standin)


def test_d_53_with_no_timings_at_all_timeline_says_so(dash: Dash, standin: Standin) -> None:
    """D.53: with Trace's answer carrying no `timings`, Timeline is the "timings not available"
    state, and the Transcript still works."""
    def drop(body: dict, seen: Any) -> None:
        for doc in (body.get("compare"), body["before"].get("where"), body["after"].get("where")):
            if isinstance(doc, dict):
                doc.pop("timings", None)

    standin.alter("GET", WHERE, drop)
    page = timeline(dash)
    assert d.part(page, "timeline").get_attribute("data-state") == "not-available"
    assert d.part(page, "waterfall").count() == 0
    transcript_works(page, standin)


def test_d_53_when_the_other_side_did_not_run_it_the_baselines_half_says_so(dash: Dash, standin: Standin) -> None:
    """D.53: when the other side did not run the conversation, the baseline's half says so, and
    this change's half is drawn."""
    row, key = timing_key(standin)

    def unlist(side: dict, which: str) -> None:
        if which == "a":
            side.update(items=[], listed=0, not_listed=[{"config_hash": row["config_hash"], "replicate_index": row["replicate"],
                                                         "why": "Planted: the baseline did not run this conversation."}])

    alter_timings(standin, unlist)
    d.row_doc(standin, SWAP_RUN, row)["pair"] = None
    page = timeline(dash)
    assert d.part(page, "timeline").get_attribute("data-state") == "drawn"
    assert spans(page, "after") and page.locator('[data-side="before"] [data-span]').count() == 0
    assert "did not run" in d.text_of(d.part(page, "timeline"))


WAITING = re.compile(r"wait(ing|s|ed)?\s+(on|for)\s+the\s+(simulated\s+)?customer|customer\s+(replies|is\s+typing|wait)|time\s+waiting", re.I)


def test_d_54_nothing_says_or_draws_time_waiting_on_the_simulated_customer(dash: Dash, standin: Standin) -> None:
    """D.54: nothing on P8 says or draws time waiting on the simulated customer, on either tab;
    and no served file words it."""
    page = dash.open(ROUTES["P8"], ready="P8")
    assert not WAITING.search(d.whole_text(page))
    page.get_by_role("tab", name="Timeline").click()
    d.part(page, "waterfall").wait_for()
    assert not WAITING.search(d.whole_text(page))
    kinds = {r["kind"] for side in ("after", "before") for r in spans(page, side)}
    b_item, a_item = items(standin)
    assert kinds == {e["kind"] for item in (b_item, a_item) for e in item["steps"] + item["parents"]}, "a row was drawn that Trace did not give"
    titles = page.locator("[data-piece='waterfall'] [title], [data-piece='waterfall'] [aria-label]").evaluate_all(
        "es => es.map(e => (e.getAttribute('title') || '') + ' ' + (e.getAttribute('aria-label') || ''))")
    assert not [t for t in titles if WAITING.search(t)]
    for served, text in d.text_files().items():
        assert not WAITING.search(d.words(text)), f"{served} words the simulated customer's waiting time"


PLANTED = ('<img src="http://planted.invalid/x.png" onerror="window.__planted = 1">'
           '<script>window.__planted = 2</script><a href="http://planted.invalid/go" id="planted-link">follow me</a>'
           '<style>main { display: none }</style> &amp; ${7*7} {{7*7}}')


def test_d_55_content_is_set_as_text(dash: Dash, standin: Standin) -> None:
    """D.55: a planted string holding markup and a script shows as its own characters;
    nothing in it runs, and no request follows from it."""
    def plant(body: dict, seen: Any) -> None:
        for item in body["items"]:
            item["content"]["text"] = PLANTED + " " + item["role"]

    standin.alter("GET", r"/runs/[^/]+/rows/[^/]+/content", plant)
    page = dash.open(d.conversation_route(*([SWAP_RUN] + list(ERR))), ready="P8")
    page.wait_for_function("() => (document.querySelector('[data-piece=\"transcript\"]') || {dataset: {}}).dataset.state === 'text'")
    shown = [t for t in d.part(page, "content").all_text_contents()]
    assert shown and all(PLANTED in t for t in shown), "the string is not shown as its own characters"
    assert page.evaluate("() => window.__planted") is None
    assert page.locator("main img, main script, main style, #planted-link").count() == 0
    assert d.main(page).is_visible()
    page.get_by_role("tab", name="Timeline").click()
    d.part(page, "waterfall").wait_for()
    message = d.part(page, "error-message")
    assert message.count() >= 1 and all(PLANTED in text for text in message.all_text_contents())
    assert page.evaluate("() => window.__planted") is None and page.locator("main img, #planted-link").count() == 0
    assert dash.foreign == [] and not [u for u in dash.asked if "planted.invalid" in u]


def test_d_55_a_cut_string_says_so(dash: Dash, standin: Standin) -> None:
    """D.55: a truncated string says so and how it was cut."""
    def cut(body: dict, seen: Any) -> None:
        body["items"][0]["content"].update(text="Planted: the start of a long", truncated=True)

    standin.alter("GET", r"/runs/[^/]+/rows/[^/]+/content", cut)
    page = dash.open(ROUTES["P8"], ready="P8")
    page.wait_for_function("() => (document.querySelector('[data-piece=\"transcript\"]') || {dataset: {}}).dataset.state === 'text'")
    assert d.part(page, "truncated").count() == 1
    assert re.search(r"cut|truncated", d.text_of(d.part(page, "truncated")))


def test_d_55_they_part_here_marks_the_first_step_where_the_sides_part(dash: Dash, standin: Standin) -> None:
    """D.55: "They part here" marks the first step where the two sides part, and the Transcript
    says the text stays on this machine. In the recorded pair the baseline's `find_order` ended in
    an error and the change's did not: that is one step before the first whose names differ, which
    is the one O39's `pair.first_difference` names."""
    row, _ = timing_key(standin)
    after = d.row_doc(standin, SWAP_RUN, row)
    before = standin.get(f"/runs/{after['pair']['run']}/rows/{after['pair']['row']}")
    first = [step["name"] for step in after["steps"]].index("find_order")
    ends = [next(span["status"] for span in doc["spans"] if span["name"] == "find_order") for doc in (before, after)]
    assert ends[0] == "error" != ends[1] and before["steps"][first]["name"] == "find_order", ends
    assert after["pair"]["first_difference"] == first + 1
    page = dash.open(ROUTES["P8"], ready="P8")
    transcript = d.part(page, "transcript")
    mark = d.part(page, "they-part")
    assert mark.count() == 1 and "They part here" in d.text_of(mark)
    steps = transcript.locator("[data-step]").evaluate_all(
        "ss => ss.map(s => ({step: Number(s.dataset.step), marked: !!s.querySelector('[data-piece=\"they-part\"]')}))")
    assert [s["step"] for s in steps if s["marked"]] == [sorted({s["step"] for s in steps})[first]]
    assert "this text is read from your own disk and does not leave this machine" in d.main_text(page)
