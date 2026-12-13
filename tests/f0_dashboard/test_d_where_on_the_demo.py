"""What a scenario's page says of where its conversations ended, as the demo needs it.

- Under every funnel, Trace's `cannot_say` sentences stand under one line of the page's own,
  "What Trace cannot say": Trace's sentences say what it cannot say without saying that they
  do. With no sentence, there is no line.
- The path a scenario takes says "ended here" at the step its conversations ended at. When that
  step names no part of the system map (the demo's conversations end at an agent's model call,
  named by the agent, and its map holds services and tools), the path still shows it, in its
  Agents column, as plain text with its count.
- A conversation's page says which step it ended at by place: the last step, even when an
  earlier step bears the same name (an agent's model calls all bear the agent's name).
"""

from __future__ import annotations

import pytest

import d_support as d
from d_support import ROUTES, Dash, Standin
from test_d_trace import P2_OPEN, alter_trace

HEADING = "What Trace cannot say"


@pytest.mark.parametrize("address", [ROUTES["P7"], P2_OPEN], ids=["on-a-scenario", "in-a-changes-opened-row"])
def test_the_line_stands_above_traces_sentences_under_the_funnel(dash: Dash, standin: Standin, address: str) -> None:
    planted = ["Planted: Trace places where a run ended, not why.", "Planted: on one run, this is a description."]
    alter_trace(standin, lambda doc: doc.update(cannot_say=list(planted)))
    page = dash.open(address)
    sheet = d.part(page, "funnel-sheet")
    head = d.part(page, "cannot-say-heading", sheet)
    assert head.count() == 1 and d.words(head.inner_text()) == HEADING
    assert [d.words(t) for t in d.part(page, "cannot-say", sheet).all_inner_texts()] == planted
    funnel, line, first = d.box(d.part(page, "funnel", sheet)), d.box(head), d.box(d.part(page, "cannot-say", sheet).first)
    assert funnel["y"] + funnel["h"] - 1 <= line["y"] <= first["y"], "the line is not under the funnel and above the sentences"


def test_no_line_when_trace_gives_no_sentence(dash: Dash, standin: Standin) -> None:
    alter_trace(standin, lambda doc: doc.update(cannot_say=[]))
    page = dash.open(ROUTES["P7"])
    assert d.part(page, "cannot-say-heading").count() == 0 and HEADING not in d.main_text(page)


def failing_end_at(standin: Standin, name: str) -> list[int]:
    """Every pair of a change whose change side did not resolve ends at `name`; the seeds."""
    seeds: list[int] = []

    def change(body: dict, seen: object) -> None:
        for pair in body.get("items") or []:
            after = pair.get("after")
            if isinstance(after, dict) and after.get("outcome") not in (None, "resolved"):
                after["ended_at"] = name
                if pair.get("scenario") == d.SCENARIO:
                    seeds.append(pair["seed"])

    standin.alter("GET", r"/comparisons/[^/]+/rows", change)
    return seeds


def test_the_path_shows_an_ending_step_the_map_does_not_hold(dash: Dash, standin: Standin) -> None:
    failing_end_at(standin, "Planted Agent")
    page = dash.open(ROUTES["P7"], ready="P7")
    path = d.part(page, "path")
    assert path.get_attribute("data-state") != "unknown"
    ended = path.locator('[data-ended="true"]')
    texts = [d.words(t) for t in ended.all_inner_texts()]
    assert len(texts) == 1 and texts[0].startswith("Planted Agent") and texts[0].endswith("ended here"), texts
    n = int(d.numbers_in(texts[0])[0])
    assert n >= 1
    column = path.locator('[data-path-column="agent"]')
    assert column.count() == 1 and "Planted Agent" in d.text_of(column)
    assert ended.locator("a").count() == 0, "a part not on the map links nowhere"


def test_a_step_the_map_holds_is_marked_on_its_own_part(dash: Dash, standin: Standin) -> None:
    page = dash.open(ROUTES["P7"], ready="P7")
    parts = [p for p in d.part(page, "path").locator("[data-path-part]").evaluate_all("ps => ps.map(p => p.dataset.pathPart)")]
    assert parts, "the fixture's path draws no part"
    tool = next((p for p in parts if p.startswith("tool:")), None)
    if tool is None:
        pytest.skip("the fixture's path holds no tool")
    failing_end_at(standin, tool.split(":", 1)[1])
    page = dash.open(ROUTES["P7"], ready="P7")
    path = d.part(page, "path")
    marked = path.locator('[data-ended="true"]').evaluate_all("ps => ps.map(p => p.dataset.pathPart || null)")
    assert marked == [tool], marked


def test_a_conversation_ends_at_its_last_step_when_an_earlier_one_bears_its_name(dash: Dash, standin: Standin) -> None:
    held: dict = {}

    def same_names(body: dict, seen: object) -> None:
        steps = body.get("steps") or []
        assert len(steps) >= 3, "the fixture's conversation has fewer than three steps"
        for n, step in enumerate(steps):
            step["name"] = "Planted Agent" if n % 2 == 0 or n == len(steps) - 1 else f"planted_tool_{n}"
        body["ended_at"] = "Planted Agent"
        held["count"] = len(steps)

    standin.alter("GET", rf"/runs/{d.SWAP_RUN}/rows/[^/]+$", same_names)
    page = dash.open(ROUTES["P8"], ready="P8")
    count = held["count"]
    fact = d.words(page.locator('[data-fact="ended-at"] [data-piece="value"]').inner_text())
    assert fact == f"Planted Agent step {count}", fact
    assert f"Ended at step {count}: Planted Agent" in d.main_text(page)
