"""A scenario's path counts every conversation that reached a part.

The map gives a scenario's recorded conversations in groups, one for each set of parts a
conversation went through, with how many conversations took that set. A part is in as many
groups as there are sets that hold it. The path showed, under a part, the count of the last
such group alone: "1 conversation reached it" under a tool that thirty-one had called. It shows
the sum over the groups that hold the part.
"""

from __future__ import annotations

import re

import d_support as d
from d_support import ROUTES, Dash, Standin


def test_a_part_in_several_groups_shows_the_conversations_of_all_of_them(dash: Dash, standin: Standin) -> None:
    held: dict = {}

    def groups(body: dict, seen: object) -> None:
        row = next(x for x in body["map"]["scenarios"] if x["scenario"] == d.SCENARIO)
        first = [node["id"] for node in body["map"]["nodes"] if node["kind"] in ("tool", "service")][:2]
        row["reaches"] = [{"nodes": [first[0]], "runs": 29}, {"nodes": first, "runs": 30}, {"nodes": [first[1]], "runs": 1}]
        held["parts"] = first

    standin.alter("GET", f"/systems/{d.S}/map", groups)
    page = dash.open(ROUTES["P7"], ready="P7")
    path = d.part(page, "path")
    said = {part: d.text_of(path.locator(f'[data-path-part="{part}"]')) for part in held["parts"]}
    counts = {part: int(re.search(r"(\d+) of \d+ recorded conversations? reached it", text).group(1)) for part, text in said.items()}
    assert counts == {held["parts"][0]: 59, held["parts"][1]: 31}, said


def test_a_scenario_the_change_did_not_run_is_not_said_to_have_resolved(dash: Dash, standin: Standin) -> None:
    """The change ran no conversation of the scenario. Its page does not say every conversation
    resolved in this change, or count 0 of 0: it says the change ran none, on the page and in
    the change's own table."""
    def rows(body: dict, seen: object) -> None:
        for item in body["items"]:
            if item["scenario"] == d.SCENARIO:
                item["after"] = None

    standin.alter("GET", f"/comparisons/{d.SWAP}/rows", rows)
    page = dash.open(ROUTES["P7"], ready="P7")
    text = d.main_text(page)
    assert "Every conversation of this scenario resolved in this change." not in text and "0 of 0" not in text, text[:1500]
    assert "This change ran no conversation of this scenario." in text
    assert d.text_of(d.part(page, "value", d.fact(page, "not-resolved"))) == "not run"
    page = dash.open(d.change_route(d.SWAP), ready="P2")
    row = d.text_of(page.locator(f'[data-piece="every-conversation"] tr[data-row="{d.SCENARIO}"]'))
    assert "0 of 0" not in row and "this change · not run" in row and "After" in row, row
