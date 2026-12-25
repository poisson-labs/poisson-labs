"""Several reads of finished runs at one moment, and the few runs' rows the server keeps.

Requests are answered side by side, and each reads and changes the same small set of kept rows.
The set is made here to take a moment to walk, so that a read that changes it in the middle of
another's walk does so every time and not once in many.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

import f0_support  # noqa: F401 - puts the lab's source on the path, as every file of this folder does

READERS = 8


class Slow(dict):  # type: ignore[type-arg]
    """A dictionary whose walk takes a moment to begin."""

    def __iter__(self) -> Iterator[Any]:
        walk = super().__iter__()
        time.sleep(0.02)
        return iter([next(walk)])


def lab_of(home: Path, monkeypatch: pytest.MonkeyPatch, read: Any) -> Any:
    from poisson_labs.server import _lab as labs
    from poisson_labs.server import _tools as tools

    monkeypatch.setattr(tools, "rows", read)
    monkeypatch.setattr(labs, "run_state", lambda folder, run_id: ("unchanged", run_id))
    lab = labs.Lab(home, 0, lambda: datetime.now(timezone.utc))
    lab._rows_kept = Slow()
    return lab


def side_by_side(work: Any) -> list[BaseException]:
    """`work(n)` in each of the readers at once: what any of them raised."""
    raised: list[BaseException] = []

    def one(n: int) -> None:
        try:
            work(n)
        except BaseException as error:  # noqa: BLE001 - given to the test
            raised.append(error)

    threads = [threading.Thread(target=one, args=(n,)) for n in range(READERS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert not any(thread.is_alive() for thread in threads), "a read never ended"
    return raised


def test_reads_of_many_runs_side_by_side_each_get_their_own_rows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lab = lab_of(tmp_path / "home", monkeypatch, lambda folder, run_id: [{"run": run_id}])

    def work(n: int) -> None:
        for turn in range(12):
            run = f"run-{(n + turn) % 11}"
            assert lab.stored_rows(tmp_path, {"run_id": run, "status": "complete"}) == [{"run": run}]

    assert side_by_side(work) == []
    assert len(lab._rows_kept) == lab.ROWS_KEPT


def test_no_read_waits_for_another_to_leave_the_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """All the readers are inside the store's reader at one moment: nothing is held there."""
    inside = threading.Barrier(READERS, timeout=10)

    def read(folder: Path, run_id: str) -> list[dict[str, Any]]:
        inside.wait()
        return [{"run": run_id}]

    lab = lab_of(tmp_path / "home", monkeypatch, read)
    assert side_by_side(lambda n: lab.stored_rows(tmp_path, {"run_id": f"run-{n}", "status": "complete"})) == []
