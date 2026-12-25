"""Under keyed tool names, what a row of a Break hunt is known by is keyed as a tool's name is.

Prove names a conversation's cell by a hash of its configuration, and a hunt's configuration holds the
condition's name, with a tool's name in it. The row's id and its seed are made from that hash. In a
keyed record a hunt's row holds the hash and the id under the partner's own key, and no seed; under
clear names, and for every other row, each is as it was.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest

import f0_planted as planted
from f0_support import Lab, holds
from test_f0_record_names import KEYED, NAMES_KEY, ROW, RUN, SETUP, hmac_of, hunted, run_part

ROW_ID = re.compile(r"row_[0-9a-hjkmnp-tv-z]{26}")
SALT = "7-search"


def cell(config: dict[str, Any]) -> str:
    """Prove's name for a cell: the first 16 characters of a hash of its configuration."""
    return hashlib.sha256(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def seed(config_hash: str, replicate: int) -> int:
    """The seed Prove gives a conversation."""
    return int.from_bytes(hashlib.sha256(f"{SALT}:{config_hash}:{replicate}".encode()).digest()[:4], "big")


def hunt(*conditions: str | None, case: str = "lost-4825") -> list[dict[str, Any]]:
    """The stored rows of a hunt, one for each condition, in the order Prove's reader gives them."""
    rows = []
    for index, condition in enumerate(conditions):
        row = hunted(case, condition, "issue_refund")
        row["config_hash"] = cell(row["config"])
        row["replicate_index"] = index if condition is None else 0
        row["seed"] = seed(row["config_hash"], row["replicate_index"])
        rows.append(row)
    return sorted(rows, key=lambda row: (row["config_hash"], row["replicate_index"]))


SEARCH = tuple(f"tool:issue_refund#{call}={fault}" for call in (1, 2, 3) for fault in ("lost_reply", "timeout"))


class _Lab:
    """Row ids as the server makes them."""

    def row_id(self, run_id: str, row: dict[str, Any]) -> str:
        from poisson_labs.server import _wire as wire

        return wire.derived_id("ins_test", "row", f"{run_id}/{row.get('config_hash')}/{row.get('replicate_index')}")


def part_of(monkeypatch: pytest.MonkeyPatch, folder: Path, stored: list[dict[str, Any]], form: str, names: Any = None) -> dict[str, Any]:
    from poisson_labs.server import _result as results
    from poisson_labs.server import _setup as setups
    from poisson_labs.server import _tools as tools

    monkeypatch.setenv("DESK_NAMES_KEY", NAMES_KEY)
    monkeypatch.setattr(tools, "rows", lambda folder, run_id: copy.deepcopy(stored))
    held = setups.Setup(SETUP + (KEYED if form == "keyed" else b""))
    return results.run_part(_Lab(), folder, held, copy.deepcopy(RUN), names or results.Names(held))


def plain_ids(row: dict[str, Any]) -> tuple[Any, ...]:
    return (_Lab().row_id("run-1", row), row["config_hash"], row["seed"])


def test_a_guess_is_confirmed_by_nothing_in_a_keyed_hunts_rows(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The cell, the id and the seed that a condition's name gives are in no keyed record. In a clear one
    each is there, which shows that they are worked out here as Prove and the server do."""
    stored = hunt(*SEARCH)
    clear, hidden = (part_of(monkeypatch, tmp_path, stored, form) for form in ("clear", "keyed"))
    for row in stored:
        for known in plain_ids(row):
            assert holds(clear, str(known)) or known in [one["seed"] for one in clear["rows"]]
            assert str(known) not in json.dumps(hidden)
    assert [row["seed"] for row in hidden["rows"]] == [None] * len(stored)


def test_a_keyed_hunts_rows_are_in_no_order_that_says_which_is_which(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Prove's reader sorts by the cell's hash. A keyed hunt's rows stand in the order of their keyed ids."""
    rows = part_of(monkeypatch, tmp_path, hunt(*SEARCH), "keyed")["rows"]
    assert [row["row"] for row in rows] == sorted(row["row"] for row in rows)
    clear = part_of(monkeypatch, tmp_path, hunt(*SEARCH), "clear")["rows"]
    assert [row["config_hash"] for row in clear] == sorted(row["config_hash"] for row in clear)


@pytest.mark.parametrize("conditions", [SEARCH, (None, None, None)], ids=["a search", "an arm"])
def test_a_keyed_hunts_ids_keep_their_form_and_are_the_same_each_time(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                                      conditions: tuple[str | None, ...]) -> None:
    stored = hunt(*conditions)
    rows = part_of(monkeypatch, tmp_path, stored, "keyed")["rows"]
    assert all(ROW_ID.fullmatch(row["row"]) for row in rows) and len({row["row"] for row in rows}) == len(stored)
    assert {row["config_hash"] for row in rows} == {hmac_of(row["config_hash"]) for row in stored}
    assert part_of(monkeypatch, tmp_path, stored, "keyed")["rows"] == rows
    monkeypatch.setattr("test_f0_record_hunt_ids.NAMES_KEY", "another-key")
    other = part_of(monkeypatch, tmp_path, stored, "keyed")["rows"]
    assert not {row["row"] for row in other} & {row["row"] for row in rows}
    assert not {row["config_hash"] for row in other} & {row["config_hash"] for row in rows}


def test_a_hunts_row_that_break_kept_nothing_on_is_keyed_with_the_rest_of_its_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stored = hunt(*SEARCH)
    stored[0]["meta"] = {}
    hidden = part_of(monkeypatch, tmp_path, stored, "keyed")
    for known in plain_ids(stored[0]):
        assert str(known) not in json.dumps(hidden)


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_every_other_row_is_as_it_was(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, form: str) -> None:
    """A row that is no hunt's under either form, and a hunt's row under clear names."""
    for stored in ([{**copy.deepcopy(ROW), "replicate_index": index} for index in range(3)], *([hunt(*SEARCH)] if form == "clear" else [])):
        rows = part_of(monkeypatch, tmp_path, stored, form)["rows"]
        assert [(row["row"], row["config_hash"], row["seed"]) for row in rows] == [plain_ids(row) for row in stored]


def test_a_document_names_a_hunts_cell_as_its_rows_do(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from poisson_labs.server import _result as results
    from poisson_labs.server import _setup as setups

    monkeypatch.setenv("DESK_NAMES_KEY", NAMES_KEY)
    names = results.Names(setups.Setup(SETUP + KEYED))
    stored = hunt(*SEARCH)
    rows = part_of(monkeypatch, tmp_path, stored, "keyed", names)["rows"]
    known, other = stored[0]["config_hash"], "ffffffffffffffff"
    said = names.document({"cells": [{"config_hash": known}, {"config_hash": other}], "sentence": f"cell {known}: 1 worse"})
    assert said["cells"][0]["config_hash"] in {row["config_hash"] for row in rows} and said["cells"][1]["config_hash"] == other
    assert known not in json.dumps(said)


def as_a_hunt(lab: Lab) -> list[dict[str, Any]]:
    """The comparison's later run, its rows written again as a hunt's."""
    kept = []

    def change(index: int, row: dict) -> None:
        made = hunted(row["config"]["scenario"], f"tool:zq_cancel_flight#{index + 1}=lost_reply", "zq_cancel_flight")
        row.update(config=made["config"], config_hash=cell(made["config"]), replicate_index=0)
        row["seed"] = seed(row["config_hash"], 0)
        row["meta"] = {**(row["meta"] or {}), **made["meta"]}
        kept.append(copy.deepcopy(row))

    planted.edit_rows(lab, planted.RUNS[1], change)
    lab.backend.restart()
    return kept


def test_a_served_hunts_record_is_keyed_and_the_dashboards_rows_are_not(labs: Any) -> None:
    lab: Lab = labs()
    stored, name = as_a_hunt(lab), lab.swap["after"]
    clear = planted.record(lab, name).json["runs"][0]["rows"]
    served = {row["config_hash"]: row for row in lab.rows(name)}
    assert {(row["row"], row["config_hash"], row["seed"]) for row in clear} == {(one["id"], one["config_hash"], one["seed"]) for one in served.values()}
    key = planted.keyed(lab)
    reply = planted.record(lab, name)
    for row in clear:
        assert not holds(reply.raw, row["row"]) and not holds(reply.raw, row["config_hash"]) and not holds(reply.raw, str(row["seed"]))
    assert not holds(reply.raw, "zq_cancel_flight")
    hidden = reply.json["runs"][0]["rows"]
    assert {row["config_hash"] for row in hidden} == {hmac_of(row["config_hash"], key) for row in stored}
    assert planted.record(lab, name).raw == reply.raw
    inside = planted.record(lab, lab.swap["name"]).json["runs"][1]["rows"]
    assert [(row["row"], row["config_hash"]) for row in inside] == [(row["row"], row["config_hash"]) for row in hidden]
    assert {row["config_hash"] for row in lab.rows(name)} == set(served)
