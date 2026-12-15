"""A handoff between agents is not one of a conversation's tool calls in the result record.

The OpenAI Agents SDK's instrumentation stores a handoff as a span of kind `tool`. It carries no
attribute that names a tool, and its input is the name of the agent handing off. The runs file
already leaves it out of the tools a conversation called; the result record's `tools_called`
leaves it out by the same rule. The span is still counted in `span_kinds`, which counts what was
stored.

In process, on the record's own builder: the stored rows are given to it as Prove's reader
would give them, with the attributes a handoff is told by.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

HANDOFF = "transfer_to_refunds_agent"
SETUP = b'[system]\nname = "desk"\nid = "desk"\n[capture]\ninstrument = ["openai_agents"]\n'


def span(span_id: str, parent: str | None, kind: str, name: str, start: int, attrs: dict[str, Any]) -> dict[str, Any]:
    return {"span_id": span_id, "parent_id": parent, "kind": kind, "name": name, "start_ns": start, "end_ns": start + 1,
            "error": None, "attrs": attrs}


ROW = {
    "run_id": "run-1", "config_hash": "abc", "config": {"scenario": "refund"}, "replicate_index": 0, "seed": 7,
    "outcome": "resolved", "t": 3.0, "horizon": 12.0, "error": None,
    "meta": {"trace": {"spans": [
        span("a", None, "agent", "Triage Agent", 1, {}),
        span("b", "a", "tool", "lookup_order", 2, {"tool.name": "lookup_order", "input.value": '{"order": "A1"}'}),
        span("c", "a", "tool", HANDOFF, 3, {"input.value": "Triage Agent", "output.value": "Refunds Agent"}),
        span("d", None, "agent", "Refunds Agent", 4, {}),
        span("e", "d", "tool", "issue_refund", 5, {"gen_ai.tool.name": "issue_refund"}),
    ]}},
}


class _Lab:
    def row_id(self, run_id: str, row: dict[str, Any]) -> str:
        return "row-1"


@pytest.mark.parametrize("keyed", [False, True])
def test_a_handoff_is_left_out_of_tools_called_and_each_tool_call_is_kept(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                                          keyed: bool) -> None:
    from poisson_labs.server import _result as results
    from poisson_labs.server import _setup as setups
    from poisson_labs.server import _tools as tools

    monkeypatch.setattr(tools, "rows", lambda folder, run_id: [ROW])
    text = SETUP + (b'[cloud]\ntool_names = "keyed"\nkey_env = "DESK_NAMES_KEY"\n' if keyed else b"")
    monkeypatch.setenv("DESK_NAMES_KEY", "f0-result-handoffs-key")
    setup = setups.Setup(text)
    names = results.Names(setup)
    assert names.keyed is keyed
    run = {"name": "desk-base-1", "role": "baseline", "started": None, "captured": {"steps": False},
           "prove": {"run_id": "run-1", "mode": "live", "model": "gpt-4.1", "pinned_date": None, "status": "complete", "tally": None}}
    (row,) = results.run_part(_Lab(), tmp_path, setup, run, names)["rows"]
    assert row["tools_called"] == [names.tool("lookup_order"), names.tool("issue_refund")], row["tools_called"]
    assert names.tool(HANDOFF) not in row["tools_called"]
    assert row["span_kinds"] == {"agent": 2, "tool": 3}, row["span_kinds"]


def test_the_record_the_row_and_the_runs_file_read_tool_calls_by_one_rule(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Which stored spans are tool calls is said in one place. The result record, a row's answer
    and the runs file each give the same calls, and each follows when that one place changes."""
    from poisson_labs.runs import _store as stores
    from poisson_labs.server import _lab as labs
    from poisson_labs.server import _result as results
    from poisson_labs.server import _setup as setups
    from poisson_labs.server import _tools as tools

    monkeypatch.setattr(tools, "rows", lambda folder, run_id: [ROW])
    setup = setups.Setup(SETUP)
    run = {"name": "desk-base-1", "role": "baseline", "started": None, "captured": {"steps": False},
           "prove": {"run_id": "run-1", "mode": "live", "model": "gpt-4.1", "pinned_date": None, "status": "complete", "tally": None}}
    spans = ROW["meta"]["trace"]["spans"]

    def read() -> list[list[str]]:
        (held,) = results.run_part(_Lab(), tmp_path, setup, run, results.Names(setup))["rows"]
        return [held["tools_called"], labs.Lab.row_record(_Lab(), "run-1", ROW)["tools_called"], list(stores.tools_of(spans))]

    assert read() == [["lookup_order", "issue_refund"]] * 3
    monkeypatch.setattr(stores, "tool_calls", lambda spans: [])
    assert read() == [[], [], []]
