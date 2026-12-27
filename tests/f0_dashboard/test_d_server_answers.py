"""The dashboard against what the local server answers at contract 1.2 (D.7, D.9 and P4's plan
facts):

- O24 carries `by`. The dashboard holds no person's name, so it is `by` with no name: what the
  lab's one client gives behind a team container's gate, and the unnamed "You" on a laptop.
- A plan's `leaves_out` is a list of `{scenario, outcome}`, `outcome` the change library's word
  for the scenario's reach, `null` where no reach was worked out.
- O40, for a row whose text was not captured, answers 200 with `captured: false`, `items: []`
  and `setting`, the setup key that turns text capture on.
- The recordings hold the server's own fixed sentences.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

import d_support as d
from d_support import ROUTES, S, SWAP_RUN, Dash, Standin

LEFT_OUT = [{"scenario": "address-change", "outcome": "unknown"}, {"scenario": "sc-slow", "outcome": "not_seen"},
            {"scenario": "sc-flaky", "outcome": "not_seen"}]
COVERS = ["refund-simple", "refund-partial", "order-status"]
NOT_CAPTURED = {"schema": "poisson.api.content/1", "captured": False, "items": [], "setting": "[capture] content"}


# ---------------------------------------------------------------- O24's `by`

def test_d_7_start_sends_by_with_no_name(dash: Dash, standin: Standin) -> None:
    """D.7, contract O24 `{by}`: Start's call carries `by`, with no name: the dashboard knows no
    person's name, and a team container refuses one."""
    plan = d.planned(standin)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    page.get_by_role("button", name="Start", exact=True).click()
    page.wait_for_function("() => document.querySelector('main').dataset.state !== 'planned'")
    standin.settle()
    started = standin.calls("O24")
    assert len(started) == 1
    assert started[0].body == {"by": None}, f"Start sent {started[0].body!r}"
    assert started[0].headers.get("content-type", "").startswith("application/json")


# ---------------------------------------------------------------- `leaves_out` as pairs

def left_out_plan(standin: Standin, leaves: list[dict], *, walk: bool = True) -> Any:
    if not walk:
        standin.answer("POST", f"/systems/{S}/downstream", 503, {"schema": "poisson.api.error/1", "error": "unavailable",
                                                                  "reason": "planted", "sentence": "Not answering.", "next": None})
    return d.planned(standin, scenarios=COVERS, covers=COVERS, leaves_out=leaves)


@pytest.mark.parametrize("walk", [True, False], ids=["with the walk", "with no walk"])
def test_p4_names_each_scenario_a_plan_leaves_out(dash: Dash, standin: Standin, walk: bool) -> None:
    """P4: each pair's scenario is named, as a chip, and the count is of pairs."""
    plan = left_out_plan(standin, LEFT_OUT, walk=walk)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    left = d.part(page, "leaves-out")
    assert left.count() == 1
    text = d.text_of(left)
    assert text.startswith("3 scenarios are left out"), text
    assert "object" not in text.lower() and "undefined" not in text
    for one in LEFT_OUT:
        assert one["scenario"] in text
    named = [c["name"] for c in d.chips(page, "scenario", scope='[data-piece="leaves-out"]')]
    assert named == [one["scenario"] for one in LEFT_OUT], named


@pytest.mark.parametrize("walk", [True, False], ids=["with the walk", "with no walk"])
def test_p4_counts_the_unknown_ones_from_each_pairs_own_outcome(dash: Dash, standin: Standin, walk: bool) -> None:
    """P4: a person named the scenarios. The page says how many that leaves out, and of how many
    of those the reach is not known: the pairs whose own outcome is `unknown`, whatever the walk
    holds."""
    plan = left_out_plan(standin, LEFT_OUT, walk=walk)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    assert d.words(d.text_of(d.part(page, "leaves-out"))).startswith(
        "3 scenarios are left out, as asked. Whether the change reaches 1 of them is not known.")


def test_p4_with_each_reach_known_none_is_said_to_be_clear_of_the_change(dash: Dash, standin: Standin) -> None:
    """P4: with each pair's outcome known and none `unknown`, the page says how many are left out
    and not that the change is clear of them: recorded runs did not show it reaching them, which
    is no proof that it does not."""
    plan = left_out_plan(standin, [one for one in LEFT_OUT if one["outcome"] != "unknown"], walk=False)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    text = d.words(d.text_of(d.part(page, "leaves-out")))
    assert text.startswith("2 scenarios are left out, as asked."), text
    assert "clear" not in text and "not known" not in text, text


def test_p4_with_no_reach_worked_out_it_says_only_how_many(dash: Dash, standin: Standin) -> None:
    """P4: a pair's outcome is `null` where no reach was worked out. With every
    outcome `null` and no walk, the page says how many, and nothing of their reach."""
    plan = left_out_plan(standin, [{**one, "outcome": None} for one in LEFT_OUT], walk=False)
    page = dash.open(d.run_route(plan["name"]), ready="P4")
    text = d.words(d.text_of(d.part(page, "leaves-out")))
    assert text.startswith("3 scenarios are left out"), text
    assert "unknown" not in text and "not known" not in text and "not seen" not in text and "clear" not in text and "object" not in text.lower()


# ---------------------------------------------------------------- O40 for text not captured

def not_captured_row(standin: Standin) -> None:
    """The run says nothing of its text (`captured.text` not known), and O40 answers as the
    server does for a row whose text was not captured."""
    d.everywhere(standin, SWAP_RUN, lambda record: record["captured"].update(text=None) if "captured" in record else None)
    standin.answer("GET", r"/runs/[^/]+/rows/[^/]+/content", 200, NOT_CAPTURED)


def test_d_9_o40s_not_captured_answer_is_the_no_text_state(dash: Dash, standin: Standin) -> None:
    """D.9: O40's 200 with `captured: false` is text not captured: the
    Transcript says so and names O40's `setting`, and never says the text was read."""
    not_captured_row(standin)
    page = dash.open(ROUTES["P8"], ready="P8")
    box = d.part(page, "transcript")
    page.wait_for_function("() => !document.querySelector('[data-piece=\"transcript\"]').textContent.includes('Reading the text')")
    assert box.get_attribute("data-state") == "no-text"
    text = d.text_of(box)
    assert "Text was not captured for this run" in text and "[capture] content" in text
    assert "this text is read from your own disk" not in text
    assert sorted(r.path for r in standin.calls("O40")) == sorted(d.text_paths(standin))      # each side of the pair, once


def test_d_9_copy_as_text_says_text_was_not_captured(dash: Dash, standin: Standin) -> None:
    """Where text was not captured, Copy as text copies steps, tools and outcomes
    and says so; O40's 200 with `captured: false` is that case."""
    not_captured_row(standin)
    page = dash.open(ROUTES["P8"], ready="P8")
    page.wait_for_function("() => document.querySelector('[data-piece=\"transcript\"]').dataset.state === 'no-text'"
                           " && !document.querySelector('[data-piece=\"transcript\"]').textContent.includes('Reading the text')")
    page.get_by_role("button", name="Copy as text", exact=True).click()
    page.wait_for_function("() => window.__copied.length > 0")
    copied = dash.copied()[-1]
    assert "Text was not captured or not read" in copied


# ---------------------------------------------------------------- the recordings' fixed sentences

def cloud_features(value: Any, out: list[dict]) -> list[dict]:
    if isinstance(value, dict):
        if value.get("schema") == "poisson.api.cloud_feature/1":
            out.append(value)
        for one in value.values():
            cloud_features(one, out)
    elif isinstance(value, list):
        for one in value:
            cloud_features(one, out)
    return out


@pytest.mark.parametrize("scene", ["base", "behind", "worded"])
def test_the_recorded_cloud_sentences_are_the_servers(scene: str) -> None:
    """A Poisson Cloud feature's sentence is the server's fixed one, so the recordings the pages
    are driven against hold the server's own."""
    from poisson_labs.server import _wire

    held = json.loads((d.HERE / "standin" / "recorded" / f"{scene}.json").read_text())
    found = cloud_features(held, [])
    for one in found:
        assert one["sentence"] == _wire.CLOUD_SENTENCES[one["feature"]], f"{scene}: {one['feature']} reads {one['sentence']!r}"
    if scene == "base":
        assert any(one["feature"] == "timeline" for one in found), "the base scene holds no timeline feature"
