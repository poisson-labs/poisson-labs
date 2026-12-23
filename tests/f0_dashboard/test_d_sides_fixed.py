"""Before and After stay where they are, whichever side of a pair is opened.

A conversation's page is reached from either row of a change's squares: the baseline's
conversation or the change's. Before is always the baseline's and After the change's: in the
Transcript's two columns, in the Timeline's two halves, in the count of steps and in the two
outcomes. The side that was opened is marked, and is never renamed.

Held on a system that is no demo (the stand-in's model swap, opened from both sides), and on the
real recording for every link of the request the demo's edit made worse: each of its pairs,
opened from the baseline's square and from the change's.

Pieces these tests find, beside the folder's list (`README.md`): `side-line` (with `data-side`,
`before` or `after`, and the link `other-side`); in the band, `steps-sides`; in `transcript`, the
two column heads `[data-column="before"|"after"]`, the opened side's holding `opened`; a step of
the opened conversation is `[data-step]` and of the other side `[data-pair-step]`; `sides-ended`
under the grid; in `waterfall`, the halves `h3[data-half="before"|"after"]`, in that order, each
followed by its `[data-side]`.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

import d_support as d
from d_support import Dash, Standin
import test_d_demo_story as told
from test_d_demo_story import Ran

real = told.real


def held_fixed(page: Any, side: str, mine: dict, theirs: dict) -> None:
    """One opened conversation's page against its row (`mine`) and the other side's (`theirs`)."""
    docs = {side: mine, ("after" if side == "before" else "before"): theirs}
    line = d.part(page, "side-line")
    assert line.count() == 1 and line.get_attribute("data-side") == side
    said = d.words(line.inner_text())
    assert said.startswith("This is the Before side" if side == "before" else "This is the After side"), said
    assert d.words(d.part(page, "steps-sides").inner_text()) == f"Before {len(docs['before']['steps'])} · After {len(docs['after']['steps'])}"
    transcript = d.part(page, "transcript")
    transcript.locator("[data-step]").first.wait_for()
    heads = transcript.locator(".hd[data-column]")
    assert heads.evaluate_all("hs => hs.map(h => h.dataset.column)") == ["before", "after"]
    texts = [d.words(t) for t in heads.all_inner_texts()]
    assert texts[0].startswith("Before") and "baseline" in texts[0] and texts[1].startswith("After") and "change" in texts[1], texts
    marked = [d.part(page, "opened", heads.nth(i)).count() for i in range(2)]
    assert marked == ([1, 0] if side == "before" else [0, 1]), (side, marked)
    # The opened conversation's column holds its steps by name, and the other column the other's.
    lefts = {which: d.box(transcript.locator(f'.hd[data-column="{which}"]'))["x"] for which in ("before", "after")}
    assert lefts["before"] < lefts["after"]
    for which, attr in ((side, "data-step"), ("after" if side == "before" else "before", "data-pair-step")):
        cells = transcript.locator(f".three > [{attr}]")
        names = cells.evaluate_all("cs => cs.map(c => { const code = c.querySelector(':scope > div > code'); return code ? code.textContent : null; })")
        assert [n for n in names if n is not None] == [step["name"] for step in docs[which]["steps"]], (side, which)
        under = set(cells.evaluate_all("cs => cs.map(c => Math.round(c.getBoundingClientRect().x))"))
        assert under == {round(lefts[which])}, (side, which, under, lefts)
    ended = d.words(d.part(page, "sides-ended").inner_text())
    at = ended.index("After:")
    assert ended.startswith("Before:") and f"outcome {docs['before']['outcome']}" in ended[:at] and f"outcome {docs['after']['outcome']}" in ended[at:], ended
    assert "the baseline's" not in d.main_text(page) and "The baseline's" not in d.main_text(page)


def timeline_fixed(page: Any, side: str, mine: dict, theirs: dict) -> None:
    docs = {side: mine, ("after" if side == "before" else "before"): theirs}
    page.get_by_role("tab", name="Timeline").click()
    waterfall = d.part(page, "waterfall")
    waterfall.wait_for(timeout=90_000)                # Trace is asked for this conversation's timings, once
    halves = waterfall.locator("h3[data-half]")
    assert halves.evaluate_all("hs => hs.map(h => h.dataset.half)") == ["before", "after"]
    assert [d.part(page, "opened", halves.nth(i)).count() for i in range(2)] == ([1, 0] if side == "before" else [0, 1])
    order = waterfall.locator("h3[data-half], [data-side]").evaluate_all("es => es.map(e => e.dataset.half ? 'h:' + e.dataset.half : 's:' + e.dataset.side)")
    assert order == ["h:before", "s:before", "h:after", "s:after"], order
    for which in ("before", "after"):
        drawn = set(waterfall.locator(f'[data-side="{which}"] [data-span]').evaluate_all("ss => ss.map(s => s.dataset.span)"))
        assert drawn and drawn <= {span["id"] for span in docs[which]["spans"]}, (side, which)
    assert "did not run this conversation" not in d.text_of(d.part(page, "timeline"))


# ================================================================ a system that is no demo

def swap_pair(standin: Standin) -> tuple[dict, dict]:
    """The model swap's conversation and the baseline's of the same try: each row's document."""
    row = d.row_of(standin)
    after = d.clone(d.row_doc(standin, d.SWAP_RUN, row))
    before = d.clone(standin.get(f"/runs/{after['pair']['run']}/rows/{after['pair']['row']}"))
    return before, after


def test_opened_from_the_changes_side_before_is_the_baselines(dash: Dash, standin: Standin) -> None:
    before, after = swap_pair(standin)
    page = dash.open(d.conversation_route(), ready="P8")
    held_fixed(page, "after", after, before)
    timeline_fixed(page, "after", after, before)


def test_opened_from_the_baselines_side_before_is_still_the_baselines(dash: Dash, standin: Standin) -> None:
    """The same pair opened from the baseline's row: the columns, the halves, the counts and the
    outcomes stand where they stood, and the mark of the opened side has moved."""
    before, after = swap_pair(standin)
    assert before["pair"]["run"] == d.SWAP_RUN, "the baseline's row is paired with another change in the fixture"
    page = dash.open(d.conversation_route(after["pair"]["run"], before["scenario"], before["seed"]), ready="P8")
    held_fixed(page, "before", before, after)
    timeline_fixed(page, "before", before, after)


def test_a_conversation_with_no_other_side_names_no_side(dash: Dash, standin: Standin) -> None:
    """A conversation that is no side of a pair has no Before and no After."""
    row = d.row_of(standin)
    d.row_doc(standin, d.SWAP_RUN, row)["pair"] = None
    page = dash.open(d.conversation_route(), ready="P8")
    d.part(page, "transcript").locator("[data-step]").first.wait_for()
    assert d.part(page, "side-line").count() == 0 and d.part(page, "steps-sides").count() == 0 and d.part(page, "sides-ended").count() == 0
    assert d.part(page, "transcript").locator(".hd[data-column]").evaluate_all("hs => hs.map(h => h.dataset.column)") == ["this", "pair"]


def test_the_step_named_in_the_address_is_marked(dash: Dash, standin: Standin) -> None:
    """`?step=N` marks the N-th step of the opened conversation, counted from 1 as the page counts."""
    page = dash.open(d.conversation_route(step="2"), ready="P8")
    transcript = d.part(page, "transcript")
    transcript.locator("[data-step]").first.wait_for()
    assert transcript.locator('[data-marked="true"]').evaluate_all("cs => cs.map(c => c.dataset.step)") == ["1"]


# ================================================================ every link of the demo's worse request

def test_all_62_links_of_the_request_the_edit_made_worse_keep_their_sides(real: Ran, browser: Any) -> None:
    """On the real recording, the request Prove called worse: each of its pairs opened from the
    baseline's square and from the change's. On every one of those pages Before is the
    baseline's conversation and After the change's, in the Transcript, the step counts and the
    outcomes; the Timeline is held on the first and the last pair from both sides."""
    comparison = real.ok().comparison()
    # The Timeline asks Trace. The stage's PATH holds the tools a test names: Trace is named here.
    trace = shutil.which("poisson-trace") or str(Path(sys.executable).parent / "poisson-trace")
    assert Path(trace).is_file(), "Trace is not installed in this environment: the Timeline is drawn from its timings"
    real.stage.looker._shim("poisson-trace", f'exec "{trace}" "$@"')
    scenario, _ = real.kd.picked_pair(real.stage, comparison, real.told().success)
    pairs = [p for p in real.stage.items(f"/comparisons/{real.kd.q(comparison['name'])}/rows") if p["scenario"] == scenario]
    runs = {side: comparison["runs"][side]["name"] for side in ("before", "after")}
    system = real.shown.address()[2]
    assert len(pairs) * 2 == 62, len(pairs)
    for n, pair in enumerate(pairs):
        docs = {side: real.stage.get(f"/runs/{real.kd.q(runs[side])}/rows/{real.kd.q(pair[side]['row'])}") for side in ("before", "after")}
        for side, other in (("before", "after"), ("after", "before")):
            page = real.open(browser, f"/{system}/runs/{runs[side]}/conversations/{scenario}:{pair['seed']}", "P8")
            try:
                held_fixed(page, side, docs[side], docs[other])
                if n in (0, len(pairs) - 1):
                    timeline_fixed(page, side, docs[side], docs[other])
            finally:
                page.context.close()
