"""One small hunt, written out: its two records, value by value and type by type.

`kept/worked/control.json` is the whole record of the control of the hunt `desk-small`: Break's desk,
two cases, one control run each, every tool fault and input change tried once. `search_row.json` is
one row of its search, and the table below is all sixteen. The same hunt is made here anew, so its
ids, its times and the versions it ran on are its own, and nothing else differs. A whole number
stays a whole number, a weight stays text, and what is not known stays `null`.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import f23_desk as desk
import f23_rules as rules

KEPT = Path(__file__).resolve().parent / "kept" / "worked"
LOOKUP, POLICY = "lookup_order", "check_policy"
#: All sixteen rows of the search: the case, the conditions, the outcome, Break's word for the
#: failure, the tools called in order, and whether the desk gave up.
SEARCH = [
    (desk.REFUND, ["input:padded", "input:typos", f"tool:{POLICY}#1=empty", f"tool:{LOOKUP}#1=empty"], "ok", None, [LOOKUP, POLICY], 0),
    (desk.REFUND, [f"tool:{POLICY}#1=error", f"tool:{POLICY}#1=rate_limited", f"tool:{POLICY}#1=timeout"], "ok", None, [LOOKUP, POLICY], 1),
    (desk.REFUND, [f"tool:{LOOKUP}#1=error", f"tool:{LOOKUP}#1=rate_limited", f"tool:{LOOKUP}#1=timeout"], "failed", "failed", [LOOKUP], 1),
    (desk.STATUS, ["input:padded", "input:typos", f"tool:{LOOKUP}#1=empty"], "ok", None, [LOOKUP], 0),
    (desk.STATUS, [f"tool:{LOOKUP}#1=error", f"tool:{LOOKUP}#1=rate_limited", f"tool:{LOOKUP}#1=timeout"], "failed", "failed", [LOOKUP], 1),
]
#: The search's record is the control's but for these and its rows.
SEARCH_RUN = {"stage": "search", "status": "partial", "tally": {"rows": 16, "with_outcome": 16, "no_outcome": 0, "timed_out": 0, "infra": 0, "other": 0}}


def kept(name: str) -> Any:
    return json.loads((KEPT / name).read_text(encoding="utf-8"))


def but_for_its_own(record: dict[str, Any]) -> dict[str, Any]:
    """A record with its ids, its times and its versions replaced by what kind of value each is."""
    out = copy.deepcopy(record)
    for key in ("id", "name", "install", "created_at"):
        out[key] = type(out[key]).__name__
    out["versions"] = rules.shape(out["versions"])
    for run in out["runs"]:
        run["name"], run["agent_version"] = type(run["name"]).__name__, type(run["agent_version"]).__name__
        for row in run["rows"]:
            row["row"], row["t"] = type(row["row"]).__name__, type(row["t"]).__name__
    return out


def its_own_are_well_formed(record: dict[str, Any]) -> None:
    assert re.fullmatch(r"res_[0-9a-z]{26}", record["id"]) and re.fullmatch(r"ins_[0-9a-z]{26}", record["install"])
    assert re.fullmatch(r"order-desk-hunt-[0-9a-f]{12}", record["name"]) and record["runs"][0]["name"] == record["name"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", record["created_at"])
    assert re.fullmatch(r"[0-9a-f]{64}", record["runs"][0]["agent_version"])
    rows = record["runs"][0]["rows"]
    assert all(re.fullmatch(r"row_[0-9a-z]{26}", row["row"]) and 0 < row["t"] < 60 for row in rows)
    assert len({row["row"] for row in rows}) == len(rows)


def test_hr_33_the_controls_record_is_the_one_written_out(small: Any) -> None:
    written = kept("control.json")
    record = small.record(small.run_of(desk.SMALL, "control").name)
    assert rules.shape(record) == rules.shape(written)
    assert but_for_its_own(record) == but_for_its_own(written)
    its_own_are_well_formed(record)
    # The values that change their type most easily, said one by one.
    first = record["runs"][0]["rows"][0]
    assert (first["seed"], type(first["seed"])) == (683640408, int)
    assert (first["selection"]["probability"], type(first["selection"]["probability"])) == (1, int)
    assert (first["horizon"], type(first["horizon"])) == (120.0, float) and type(first["replicate_index"]) is int
    assert all(type(count) is int for count in (*record["runs"][0]["tally"].values(), *first["failure"]["signals"].values()))


def test_hr_33_the_searchs_record_is_the_controls_but_for_its_stage_its_status_and_its_rows(small: Any) -> None:
    written = but_for_its_own(kept("control.json"))
    (run,) = written["runs"]
    run["hunt"]["stage"], run["manifest"]["status"], run["tally"] = SEARCH_RUN["stage"], SEARCH_RUN["status"], SEARCH_RUN["tally"]
    run["rows"] = []
    record = small.record(small.run_of(desk.SMALL, "search").name)
    its_own_are_well_formed(record)
    got = but_for_its_own(record)
    got["runs"][0]["rows"] = []
    assert got == written
    assert all(type(count) is int for count in record["runs"][0]["tally"].values())


def test_hr_33_one_row_of_the_search_is_the_one_written_out(small: Any) -> None:
    written = kept("search_row.json")
    rows = small.record(small.run_of(desk.SMALL, "search").name)["runs"][0]["rows"]
    (row,) = [row for row in rows if row["config_hash"] == written["config_hash"] and row["condition"]["name"] == written["condition"]["name"]]
    assert rules.shape(row) == rules.shape(written)
    assert {**row, "row": None, "t": None} == {**written, "row": None, "t": None}
    assert (row["seed"], type(row["seed"])) == (2998795775, int)
    assert (row["selection"]["probability"], type(row["selection"]["probability"])) == (1.0, float)
    assert row["mix"] == {"answer": "in_mix", "weight": "1", "total": "10"} and type(row["mix"]["weight"]) is str
    assert type(row["condition"]["changes"][0]["applied_call"]) is int and row["condition"]["changes"][0]["applied"] is True


def test_hr_33_all_sixteen_rows_of_the_search_are_the_ones_written_out(small: Any) -> None:
    written = kept("search_row.json")
    rows = small.record(small.run_of(desk.SMALL, "search").name)["runs"][0]["rows"]
    said = sorted((row["config"]["scenario"], row["condition"]["name"], row["outcome"], row["failure"]["kind"], tuple(row["tools_called"]),
                   row["failure"]["signals"]["gave_up"]) for row in rows)
    assert said == sorted((case, condition, outcome, kind, tuple(tools), gave_up) for case, conditions, outcome, kind, tools, gave_up in SEARCH
                          for condition in conditions)
    (a_call,) = written["calls"]

    def but_for_what_the_table_gives(row: dict[str, Any]) -> Any:
        """A row's keys and types, without the four the table gives row by row: they are held
        below, each by its own line."""
        return rules.shape({**row, "condition": None, "calls": None, "tools_called": None, "failure": {**row["failure"], "kind": None}})

    for row in rows:
        assert but_for_what_the_table_gives(row) == but_for_what_the_table_gives(written)
        assert row["selection"] == written["selection"] and type(row["selection"]["probability"]) is float
        assert row["mix"] == written["mix"]
        assert [call["tool"] for call in row["calls"]] == row["tools_called"]
        for call in row["calls"]:
            assert rules.shape(call) == rules.shape(a_call) and {**call, "tool": None} == {**a_call, "tool": None}
        assert list(row["condition"]) == list(written["condition"])
        (change,) = row["condition"]["changes"]
        assert list(change) == list(written["condition"]["changes"][0])
        surface, _, rest = row["condition"]["name"].partition(":")
        if surface == "tool":
            tool, _, fault = rest.partition("#1=")
            assert change == {"surface": "tool", "tool": tool, "fault": fault, "call": "#1", "applied": True, "applied_call": 1}
            assert type(change["applied_call"]) is int
        else:
            assert (change["surface"], change["fault"], change["applied"], change["applied_call"]) == ("input", rest, True, None)
