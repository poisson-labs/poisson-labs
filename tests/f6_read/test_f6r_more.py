"""More read-tool tests: four cases the other files left unheld.

Mistakes planted one at a time in a throwaway copy of the code showed five that the other files
did not catch, for four reasons. Each test here closes one: F6.80, F6.91, F6.92 and F6.108.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import f5_documents as d
import f6r_support as s
from f6r_backend import worse_world
from f6r_support import Lab

SCENARIO = "refund_request"
NEWEST = "cs-agents-compare-3"
ARM = "cs-agents-arm-3"
LOOPBACK = ("127.0.0.1", "::1", "localhost")


def test_f6_80_nothing_is_tried_at_an_address_that_is_not_loopback(lab: Lab) -> None:
    """F6.80: loopback only. With an address file that names another machine, no connection
    is tried there and its name is not looked up either: no network event of any kind names an
    address that is not this machine's."""
    lab.serve_address("http://192.0.2.7:7878/api/v1")
    made = lab.one("systems", {}, env={"F6R_LOOPBACK_ONLY": "1"})
    assert made.doc["result"] == "unavailable"
    assert [event for event in lab.net() if str(event.get("to")) not in LOOPBACK] == [], lab.net()
    assert "192.0.2.7" not in made.text


def _measured(lab: Lab, length: int) -> tuple[int, Any]:
    """The whole form's size for a newest change whose label is `length` characters, and what
    the server returns for it with `brief` left out."""
    lab.world.comparisons[d.SYSTEM][0]["label"] = "x" * length
    whole, left_out = lab.ask(("verdict", {"brief": False}), ("verdict", {}), sent=True)
    return whole.measured, left_out.doc


def test_f6_91_the_limit_is_thirty_thousand_bytes(tmp_path: Path) -> None:
    """F6.91: the limit is 30,000 bytes of the larger of the text block and the structured
    content as sent. A verdict is padded, through its change's label, to within a few bytes of
    the limit on each side: at or under it the whole form is returned; one step of the padding
    over it, the trimmed form."""
    lab = Lab(tmp_path, worse_world())
    try:
        first, _ = _measured(lab, 100)
        second, _ = _measured(lab, 200)
        per_character = (second - first) // 100
        assert 1 <= per_character <= 8 and (second - first) % 100 == 0, "the size grows evenly with the label"
        assert first < s.LIMIT, "the small world's verdict is under the limit"
        under = 100 + (s.LIMIT - first) // per_character
        size, doc = _measured(lab, under)
        assert s.LIMIT - per_character < size <= s.LIMIT
        assert doc["trimmed"] is None and doc["comparison"]["prove"] is not None, f"{size} bytes is within the limit: the whole form"
        size, doc = _measured(lab, under + 1)
        assert s.LIMIT < size <= s.LIMIT + per_character
        assert doc["trimmed"] is not None and doc["trimmed"]["whole_bytes"] == size, f"{size} bytes is over the limit: the trimmed form"
        assert "prove" not in doc["comparison"]
    finally:
        lab.close()


def test_f6_92_text_the_server_did_not_cut_is_cut_by_the_tool_and_said(tmp_path: Path) -> None:
    """F6.92: the 20,000 bytes are of the whole result. Three texts of 9,000 bytes each are
    each under O40's `max_bytes`, so the server cuts none of them; the tool cuts what goes past
    20,000, marks that item `truncated`, and says F5's cut line."""
    world = worse_world()
    row = next(r for r in world.rows[ARM] if r["seed"] == 105 and r["scenario"] == SCENARIO)
    pair = next(r for r in world.rows["cs-agents-base-1"] if r["seed"] == 105 and r["scenario"] == SCENARIO)
    world.content[row["id"]] = [(0, "prompt", "a" * 9_000), (1, "output", "b" * 9_000), (2, "output", "c" * 9_000)]
    world.content[pair["id"]] = [(0, "output", "d" * 500)]
    lab = Lab(tmp_path, world)
    try:
        doc = lab.one("evidence", {"scenario": SCENARIO, "seed": 105, "content": True}).doc
        items = doc["lists"]["content"]["items"]
        assert sum(len(item["text"].encode("utf-8")) for item in items) <= s.CONTENT_MAX
        assert any(item["truncated"] for item in items) and all(item["text"] != "" for item in items)
        whole = {"a": 9_000, "b": 9_000, "c": 9_000, "d": 500}
        for item in items:
            assert item["truncated"] is (len(item["text"]) < whole[item["text"][0]])
        assert "The text was cut at 20,000 bytes." in s.sentences(doc["answer"])
    finally:
        lab.close()


def test_f6_108_each_conversation_carries_o38s_own_facts(lab: Lab) -> None:
    """F6.108: each conversation carries O38's facts: the tools it called, the rule that decided it,
    its error's type and its cost are O38's row's, not left out and not another row's."""
    for n, row in enumerate(r for r in lab.world.rows[ARM] if r["scenario"] == SCENARIO):
        row.update(rule=f"rule-{n}", error_type=f"Error{n}", cost_usd=f"0.{n:02d}", tools_called=[f"tool_{n}", "close"])
    _, o38 = lab.direct(f"/runs/{ARM}/rows", scenario=SCENARIO)
    facts = {row["seed"]: row for row in o38["items"]}
    lab.forget()
    for given in ({"scenario": SCENARIO}, {"scenario": SCENARIO, "outcome": "resolved"}, {"scenario": SCENARIO, "run": ARM}):
        items = lab.one("evidence", given).doc["lists"]["conversations"]["items"]
        assert items
        for item in items:
            fact = facts[item["seed"]]
            assert fact["rule"] is not None and fact["error_type"] is not None and fact["cost_usd"] is not None
            assert (item["tools"], item["rule"], item["error_type"], item["cost_usd"]) == (
                fact["tools_called"], fact["rule"], fact["error_type"], fact["cost_usd"])
