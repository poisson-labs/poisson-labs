"""A record is found however old its comparison is.

The fixture's system has twelve comparisons, so two are past the ten the server lists. Each one's
record is answered, by its name, by its own id and, with its system named, by the record's id; and
a row of its run says which conversation it is paired with. The lists hold ten as before, and a
comparison past them is still not fetched as a comparison.
"""

from __future__ import annotations

from typing import Any

import pytest

from f0_support import Lab, q
from test_f0_contract_1_3 import copied


def ids(lab: Lab, made: dict) -> tuple[str, str]:
    """The comparison's id and its record's, as the server makes them from the install and Prove's run ids."""
    import local_server

    tool_id = {run["name"]: run["tool_id"] for run in lab.fx.runs}
    own = local_server.derived_id(lab.fx.install, "cmp", local_server.own_id_of_comparison(tool_id[made["before"]], tool_id[made["after"]]))
    return own, local_server.derived_id(lab.fx.install, "res", own)


def test_every_comparisons_record_is_answered_however_old(lab: Lab) -> None:
    made = lab.fx.comparisons_newest_first
    assert len(made) == 12
    for one in made:
        own, record = ids(lab, one)
        plain = lab.api.get(f"/results/{q(one['name'])}/preview").must_be(200)
        assert (plain.json["kind"], plain.json["name"], plain.json["id"]) == ("comparison", one["name"], record)
        assert lab.api.get(f"/results/{q(own)}/preview").must_be(200).raw == plain.raw
        for key in (one["name"], own, record):
            assert lab.api.get(f"/results/{q(key)}/preview", query={"system": lab.fx.system}).must_be(200).raw == plain.raw, key
        lab.api.get(f"/results/{q(record)}/preview").must_be_error(404, "not_found")


def test_an_older_comparisons_record_is_no_other_systems(lab: Lab) -> None:
    other = copied(lab)["name"]
    for one in lab.fx.comparisons_newest_first[10:]:
        for key in (one["name"], *ids(lab, one)):
            lab.api.get(f"/results/{q(key)}/preview", query={"system": other}).must_be_error(404, "not_found")


@pytest.mark.parametrize("place", [0, 9, 10, 11])
def test_a_row_of_any_comparisons_run_says_its_pair(lab: Lab, place: int) -> None:
    one = lab.fx.comparisons_newest_first[place]
    rows = lab.rows(one["after"])
    assert rows
    for row in rows[:3]:
        pair = lab.one_row(one["after"], row["id"])["pair"]
        assert pair is not None, f"a row of {one['after']} has no pair"
        assert pair["run"] == one["before"]
        theirs = lab.one_row(one["before"], pair["row"])
        assert (theirs["config_hash"], theirs["replicate"]) == (row["config_hash"], row["replicate"])


def test_the_lists_hold_ten_and_an_older_comparison_is_not_fetched(lab: Lab) -> None:
    made: list[Any] = lab.fx.comparisons_newest_first
    assert [one["name"] for one in lab.api.items(f"/systems/{lab.s}/comparisons")] == [one["name"] for one in made[:10]]
    for one in made[10:]:
        lab.api.get(f"/comparisons/{q(one['name'])}").must_be_error(404, "not_found")
