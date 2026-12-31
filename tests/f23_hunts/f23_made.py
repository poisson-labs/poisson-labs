"""Made-up files: a real hunt's files, written again with something in them that no real hunt of
the desk leaves. Break's own layout is kept, so Prove's reader and Break's reader read them as
they read a hunt's.

Each change is made to the files as they lie; `kept` puts a hunt back as it was once a test has
looked at it.
"""

from __future__ import annotations

import contextlib
import json
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

#: The columns of a stored row that hold JSON as text.
JSON_COLUMNS = ("config", "meta", "backend_meta")


def parts(run: Path) -> list[Path]:
    """The files a run's rows are in, in the order Prove wrote them."""
    return sorted((run / "episodes").glob("*.parquet"))


def edit_rows(run: Path, change: Callable[[int, dict[str, Any]], None]) -> int:
    """Write a run's rows again, each as `change(index, row)` leaves it. A row's `config`, `meta`
    and `backend_meta` are given as the documents they hold. How many rows there were."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    index = 0
    for part in parts(run):
        table = pq.read_table(part)
        rows = table.to_pylist()
        for row in rows:
            for column in JSON_COLUMNS:
                if isinstance(row.get(column), str):
                    row[column] = json.loads(row[column])
            change(index, row)
            for column in JSON_COLUMNS:
                if not isinstance(row.get(column), (str, type(None))):
                    row[column] = json.dumps(row[column], separators=(",", ":"), sort_keys=True)
            index += 1
        pq.write_table(pa.Table.from_pylist(rows, schema=table.schema), part)
    return index


def breaks(row: dict[str, Any]) -> dict[str, Any]:
    """Break's record on a row being edited."""
    held = row["meta"]["poisson_break"]
    assert isinstance(held, dict)
    return held


def edit_json(file: Path, change: Callable[[dict[str, Any]], None]) -> None:
    held = json.loads(file.read_text(encoding="utf-8"))
    change(held)
    file.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")


def edit_manifest(run: Path, change: Callable[[dict[str, Any]], None]) -> None:
    edit_json(run / "manifest.json", change)


def edit_hunt(hunt: Path, change: Callable[[dict[str, Any]], None]) -> None:
    edit_json(hunt / "hunt.json", change)


@contextlib.contextmanager
def kept(hunt: Path, aside: Path) -> Iterator[Path]:
    """A hunt's folder that a test may change: it is put back as it was, file for file, when the
    test is done with it. The spare copy lies in `aside`, outside Break's output folder, where
    nothing reads it as a hunt."""
    spare = aside / f"kept-apart-{hunt.name}"
    assert not spare.exists()
    shutil.copytree(hunt, spare, symlinks=True)
    try:
        yield hunt
    finally:
        shutil.rmtree(hunt, ignore_errors=True)
        shutil.move(str(spare), str(hunt))
