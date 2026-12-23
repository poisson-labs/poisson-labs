"""The pair on a change's page answers one customer message on both sides, and shows what the
deciding tool call gave back.

`test_kd_same_turn.py` (the keyless demo's folder) holds the rule on the terminal's side: both
sides of a pair are quoted in the same customer turn, the first in which their steps differ. The
page works the same rule in its own code (`PL.sameTurn`). Here the two are held to one answer on
every pair of the real recording, each fed the very documents the page read; and the page's own
pair is held to that answer.

These tests read the dashboard from the lab's own local server after `poisson demo` has run once
on the real recording, as `test_d_demo_story.py`'s `real` does.

Pieces these tests find, beside the folder's list (`README.md`): `pair` carries `data-turn`, the
customer turn it quotes, counted from 0; each side's `reply` carries `data-step`, the step it was
written at; `ended` says how the whole conversation ended; `tool-result`, under the `tool-call` a
setup rule decided the conversation by, holds what that call gave back (`tool-result-text`, whole
in its `title`).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import d_support as d
import test_d_demo_story as told
from test_d_demo_story import Ran, change_page, plain

TESTS = Path(__file__).resolve().parents[1]
if str(TESTS / "keyless_demo") not in sys.path:
    sys.path.append(str(TESTS / "keyless_demo"))

#: `poisson demo` run once on the real recording, its server left up.
real = told.real

#: In the page: read both rows of each pair as the page reads them, and give back what was read
#: and what the page's rule makes of it.
READ_AND_TELL = """async ([pairs, runs]) => {
  const enc = encodeURIComponent;
  const one = async (side, row) => {
    const at = `/runs/${enc(runs[side])}/rows/${enc(row)}`;
    const [doc, content] = await Promise.all([
      window.PL.call(null, "GET", at),
      window.PL.call(null, "GET", `${at}/content`, { content: true, query: { max_bytes: 20000 } })]);
    return { doc, content };
  };
  const out = [];
  for (const pair of pairs) {
    const [before, after] = await Promise.all([one("before", pair.before.row), one("after", pair.after.row)]);
    out.push({ before, after, told: window.PL.sameTurn(before, after) });
  }
  return out;
}"""


def story() -> Any:
    import kd_support

    return kd_support.lab("poisson_labs.demo_story")


def shown_pair(page: Any) -> Any:
    shown = d.part(page, "pair")
    d.part(page, "reply", shown.locator('[data-side="after"]')).wait_for()
    return shown


def picked(ran: Ran) -> tuple[dict, dict]:
    comparison = ran.comparison()
    _, pair = ran.kd.picked_pair(ran.stage, comparison, ran.told().success)
    return comparison, pair


def test_the_page_and_the_terminal_work_one_rule_on_every_pair_of_the_real_recording(real: Ran, browser: Any) -> None:
    """Every pair of every request the change ran, read as the page reads it: the page's rule
    and the terminal's give the same turn, the same two replies with the steps they were written
    at, the same customer message, the same tools with what each gave back, and the same count
    of customer messages."""
    page = change_page(real, browser)
    shown_pair(page)
    comparison = real.comparison()
    pairs = [p for p in real.stage.items(f"/comparisons/{real.kd.q(comparison['name'])}/rows") if p.get("before") and p.get("after")]
    assert len(pairs) >= 90, len(pairs)
    runs = {side: comparison["runs"][side]["name"] for side in ("before", "after")}
    read = page.evaluate(READ_AND_TELL, [pairs, runs])
    assert len(read) == len(pairs)
    turns = set()
    for pair, got in zip(pairs, read, strict=True):
        mine = story().same_turn((got["before"]["doc"], got["before"]["content"]), (got["after"]["doc"], got["after"]["content"]))
        assert got["told"] == mine, (pair["scenario"], pair["seed"], got["told"], mine)
        turns.add(mine["turn"])
    assert len(turns) > 1, "every pair of the recording parts in the same turn: the rule is not exercised past it"


def test_the_pages_pair_is_one_customer_turn_and_its_outcome_is_the_whole_conversations(real: Ran, browser: Any) -> None:
    """The change page's pair: each side's reply is the one the rule gives for the same turn, at
    the step it gives; the outcome under it is said of the whole conversation, with how many
    customer messages that conversation had; and the terminal's two quotes of that run are cut
    from these replies."""
    comparison, pair = picked(real)
    page = change_page(real, browser)
    shown = shown_pair(page)
    assert shown.get_attribute("data-seed") == str(pair["seed"])
    runs = {side: comparison["runs"][side]["name"] for side in ("before", "after")}
    got = page.evaluate(READ_AND_TELL, [[pair], runs])[0]["told"]
    assert shown.get_attribute("data-turn") == str(got["turn"])
    lines = real.ok().shown.steps[6]
    for label, side in (("Before", "before"), ("After", "after")):
        half = shown.locator(f'[data-side="{side}"]')
        reply = d.part(page, "reply", half)
        assert reply.count() == 1 and reply.get_attribute("data-step") == str(got[side]["step"]), side
        assert plain(reply.inner_text()) == plain(got[side]["reply"]), side
        ended = d.words(d.part(page, "ended", half).inner_text())
        assert ended.startswith("The whole conversation") and ended.endswith(f"ended: {pair[side]['outcome']}"), ended
        if got[side]["turns"] > 1:
            assert f"({got[side]['turns']} customer messages)" in ended, ended
        quote = real.kd.quoted_after(lines, label)
        for piece in [part.strip() for part in quote.split("…") if part.strip()]:
            assert piece in plain(reply.inner_text()), (label, piece)
        calls = d.part(page, "tool-call", half).evaluate_all("cs => cs.map(c => c.dataset.tool)")
        assert calls == [tool["name"] for tool in got[side]["tools"]], (side, calls)


def test_the_deciding_calls_own_result_stands_under_it_and_is_called_sample_data(real: Ran, browser: Any) -> None:
    """Under the tool call the setup's rule decided the conversation by, the page shows what
    that call gave back, as the recording holds it, and says on a demo that it is the sample
    tool's own output. No other call has a result under it, and the Before side has none."""
    comparison, pair = picked(real)
    page = change_page(real, browser)
    shown = shown_pair(page)
    runs = {side: comparison["runs"][side]["name"] for side in ("before", "after")}
    got = page.evaluate(READ_AND_TELL, [[pair], runs])[0]["told"]
    after = shown.locator('[data-side="after"]')
    flagged = d.part(page, "tool-call", after).locator("xpath=self::*[@data-flag]")
    assert flagged.count() == 1 and flagged.get_attribute("data-flag") == pair["after"]["outcome"]
    name = flagged.get_attribute("data-tool")
    wanted = next(tool["result"] for tool in got["after"]["tools"] if tool["name"] == name)
    assert wanted, "the recording holds no result for the deciding call"
    result = d.part(page, "tool-result", after)
    assert result.count() == 1 and result.get_attribute("data-tool") == name
    assert d.part(page, "tool-result", shown.locator('[data-side="before"]')).count() == 0
    text = d.part(page, "tool-result-text", result)
    assert d.words(text.get_attribute("title")) == d.words(wanted)
    seen = d.words(text.inner_text()).rstrip("… ").strip()
    assert seen and d.words(wanted).startswith(seen), seen
    assert "sample tool’s own output" in d.words(result.inner_text()) and "sample data" in d.words(result.inner_text())
    order = after.locator('[data-piece="tool-call"][data-flag], [data-piece="tool-result"], [data-piece="reply"]').evaluate_all("es => es.map(e => e.dataset.piece)")
    assert order == ["tool-call", "tool-result", "reply"], order
