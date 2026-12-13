"""The versions page's board names the store each of its `diff` lines read.

A board's `ran` lists Prove's `diff` of each pair it compared, joined by " · ". Each command runs
as printed when pasted on its own in the system's folder: it names with `--store` the system's
store as that folder sees it. No test world makes a board job yet, so the record is built here
from a board job's kept state, with the helpers that read versions and gaps stood in.
"""

from __future__ import annotations

import os
import shlex
from pathlib import Path
from typing import Any

import pytest


class _Lab:
    def __init__(self, plan: dict[str, Any]) -> None:
        self.plans = {"board-1": {"plan": plan}}

    def kept(self, held: dict[str, Any], name: str) -> Any:
        return ("", {}) if name.startswith("diff-") else None

    def record(self, schema: str, ident: str, name: str, created: Any, by: Any) -> dict[str, Any]:
        return {"schema": schema, "id": ident, "name": name}


@pytest.mark.parametrize("pairs, level", [([[1, 2]], None), ([[1, 2], [1, 3]], "0.05")], ids=["one-pair", "two-pairs"])
def test_each_boards_diff_line_names_the_systems_store(tmp_path: Path, monkeypatch: Any, pairs: list, level: Any) -> None:
    from poisson_labs.server import _tools as tools
    from poisson_labs.server import _versions as versions

    folder = (tmp_path / "agent").resolve()
    store = folder / "prove-runs"
    store.mkdir(parents=True)
    monkeypatch.setenv("POISSON_PROVE_STORE", str(store))
    monkeypatch.setattr(versions, "of_run", lambda *a, **k: (None, None))
    monkeypatch.setattr(versions, "board_id", lambda *a, **k: "board_x")
    monkeypatch.setattr(versions, "gap", lambda *a, **k: None)
    sides = sorted({n for pair in pairs for n in pair})
    plan = {"board": {"pairs": pairs, "level": level, "scenarios": ["s"]}, "sides": [{"side": n} for n in sides]}
    held = {"plan": "board-1", "job": {"name": "board-1", "created_at": None, "by": None, "started": None},
            "runs": [{"side": n, "prove_run": f"run-{n}", "name": f"r{n}"} for n in sides]}
    seen = versions.Seen(_Lab(plan), "agent", folder)
    seen.__dict__["runs"] = [{"prove": {"run_id": f"run-{n}"}, "episodes": 1, "cost_usd": "0.01"} for n in sides]
    seen.__dict__["tags"] = []
    record = versions.board_record(seen, held)
    commands = record["ran"].split(" · ")
    assert len(commands) == len(pairs), record["ran"]
    for (a, b), command in zip(pairs, commands):
        words = shlex.split(command)
        assert words[:4] == ["poisson-prove", "diff", f"run-{a}", f"run-{b}"] and "--json" in words, command
        assert words.count("--store") == 1, command
        named = words[words.index("--store") + 1]
        assert named == "prove-runs", "the store inside the folder is named from it"
        assert os.path.realpath(folder / named) == os.path.realpath(tools.store_of(folder))
        if len(pairs) > 1:
            assert words[words.index("--q") + 1] == level, command
