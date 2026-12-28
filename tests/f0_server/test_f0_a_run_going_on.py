"""The conversations of a run that is not finished, read as it goes on.

Prove writes a run in parts, each put in place whole and never changed after. A look at the run reads
the conversations finished since the last look, and none when there are none, however many pages of
the list the look is made of. The store here is a stand-in that keeps the same parts and counts
what it is asked to read whole.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import f0_support  # noqa: F401 - puts the lab's source on the path, as every file of this folder does

RUN = "a-run"


class Parts:
    """A run's parts on the disk, and a reader of them."""

    def __init__(self, folder: Path) -> None:
        from poisson_labs.server import _tools as tools

        self.folder = folder
        self.run = Path(tools.store_of(folder)) / RUN
        (self.run / "episodes").mkdir(parents=True)
        (self.run / "manifest.json").write_text("{}", encoding="utf-8")
        self.whole: list[int] = []          # how many conversations each whole read decoded

    def add(self, *replicates: int, outcome: str = "resolved") -> Path:
        part = self.run / "episodes" / f"part-{len(list((self.run / 'episodes').iterdir())):05d}.parquet"
        part.write_text(json.dumps([{"config_hash": "c", "replicate_index": n, "seed": n, "outcome": outcome, "meta": {}} for n in replicates]),
                        encoding="utf-8")
        return part

    def module(self) -> Any:
        parts = self

        class Store:
            def __init__(self, root: Any) -> None:
                pass

            def read(self, run_id: str, *, meta: bool = True, keys: Any = None, trace: str | None = None) -> Any:
                rows = [row for part in sorted((parts.run / "episodes").glob("*.parquet")) for row in json.loads(part.read_text(encoding="utf-8"))]
                if keys is not None:
                    wanted = set(keys)
                    rows = [row for row in rows if (row["config_hash"], row["replicate_index"]) in wanted]
                if trace == "full":
                    parts.whole.append(len(rows))
                rows.sort(key=lambda row: (row["config_hash"], row["replicate_index"]))
                return SimpleNamespace(to_dict=lambda how: rows)

        return SimpleNamespace(Store=Store)


@pytest.fixture
def going(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from poisson_labs.server import _lab as labs

    monkeypatch.delenv("POISSON_PROVE_STORE", raising=False)
    parts = Parts(tmp_path / "app")
    monkeypatch.setitem(sys.modules, "poisson_prove.store", parts.module())
    lab = labs.Lab(tmp_path / "home", 0, lambda: datetime.now(timezone.utc))

    def look(status: str | None = None) -> list[tuple[int, str]]:
        entry = {"run_id": RUN} if status is None else {"run_id": RUN, "status": status}
        return [(served["replicate"], served["outcome"]) for _, served in lab.rows(parts.folder, {"prove": entry})]

    parts.lab, parts.look = lab, look
    return parts


@pytest.mark.parametrize("status", [None, "partial"], ids=["in flight", "stopped"])
def test_a_look_reads_what_finished_since_the_last(going: Any, status: str | None) -> None:
    going.add(0, 1, 3)
    for _ in range(3):
        assert [n for n, _ in going.look(status)] == [0, 1, 3]
    assert going.whole == [3]
    going.add(2, 4)
    for _ in range(3):
        assert [n for n, _ in going.look(status)] == [0, 1, 2, 3, 4], "in the reader's order"
    assert going.whole == [3, 2]


def test_a_run_with_none_finished_is_looked_at_again(going: Any) -> None:
    assert going.look() == []
    going.add(0)
    assert going.look() == [(0, "resolved")]


@pytest.mark.parametrize("how", ["changed", "taken away"])
def test_a_part_that_is_not_as_it_was_is_read_again(going: Any, how: str) -> None:
    part = going.add(0, 1)
    going.add(2)
    assert len(going.look()) == 3
    if how == "changed":
        part.write_text(json.dumps([{"config_hash": "c", "replicate_index": 0, "seed": 0, "outcome": "unresolved", "meta": {}}]), encoding="utf-8")
        assert going.look() == [(0, "unresolved"), (2, "resolved")]
    else:
        part.unlink()
        assert going.look() == [(2, "resolved")]


def test_a_part_being_written_is_none_yet(going: Any) -> None:
    going.add(0)
    assert len(going.look()) == 1
    (going.run / "episodes" / "append-1-ab.parquet.tmp").write_text("half", encoding="utf-8")
    assert len(going.look()) == 1 and going.whole == [1]


def test_the_list_of_runs_reads_a_stopped_run_once(going: Any) -> None:
    going.add(0, 1)
    entry = {"run_id": RUN, "status": "partial"}
    assert [going.lab.rows_read(going.folder, entry)["rows"] for _ in range(3)] == [2, 2, 2]
    assert going.whole == [2]
    going.add(2)
    assert going.lab.rows_read(going.folder, entry)["rows"] == 3


def test_what_is_said_of_a_conversation_is_worked_out_once(going: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    said: list[int] = []
    real = going.lab.row_record
    monkeypatch.setattr(going.lab, "row_record", lambda run_id, row: said.append(row["seed"]) or real(run_id, row))
    going.add(0, 1)
    going.look()
    going.add(2)
    for _ in range(3):
        going.look()
    assert said == [0, 1, 2]


@pytest.mark.parametrize("asked, read", [({}, 0), ({"step": ["resolved"]}, 0), ({"step": ["1"]}, 3)], ids=["the list", "a step by its name", "a step by its number"])
def test_the_steps_of_a_conversation_are_read_only_for_a_step_by_its_number(going: Any, monkeypatch: pytest.MonkeyPatch, asked: dict[str, Any], read: int) -> None:
    from poisson_labs.server import _calls as calls
    from poisson_labs.server import _tools as tools

    monkeypatch.setattr(going.lab, "run", lambda run: ("s", going.folder, {"prove": {"run_id": RUN}}))
    seen: list[Any] = []
    real = tools.steps_of
    going.add(0, 1, 2)
    going.look()                    # what is said of each conversation is worked out here
    monkeypatch.setattr(tools, "steps_of", lambda spans: seen.append(spans) or real(spans))
    status, _ = calls.o38(going.lab, calls.Request("GET", f"/api/v1/runs/{RUN}/rows", [], asked, {}, b"", "cli"), RUN)
    assert status == 200 and len(seen) == read
