"""The stand-in for `poisson_prove.store.Store`: `Store(root).read(run, trace="full")`.

Real Prove returns a pandas DataFrame of fourteen columns, sorted by `(config_hash,
replicate_index)`: `run_id, config_hash, config, seed, replicate_index, outcome, t, horizon,
confidence, meta, error, wall_time, backend_meta, case_id`, with the trace under
`meta["trace"]` as `Trace.to_dict()` writes it. The lab reads the frame only through
`to_dict("records")`, so this stand-in returns an object with that one
method and needs no pandas.

Every call is recorded in `CALLS`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Literal

COLUMNS = ("run_id", "config_hash", "config", "seed", "replicate_index", "outcome", "t", "horizon",
           "confidence", "meta", "error", "wall_time", "backend_meta", "case_id")

#: Every `read` since the process started: `(root, run_id, trace)`.
CALLS: list[tuple[str, str, str | None]] = []


class Frame:
    """What `read` returns: the rows, reachable through `to_dict("records")` alone."""

    def __init__(self, rows: list[dict]):
        self._rows = rows

    def to_dict(self, orient: str = "dict") -> list[dict]:
        if orient != "records":
            raise ValueError('the stand-in frame is read through to_dict("records") only')
        return json.loads(json.dumps(self._rows))

    def __len__(self) -> int:
        return len(self._rows)


class Store:
    def __init__(self, root: Path | str) -> None:
        self._root = Path(root)

    def runs(self) -> list[str]:
        return sorted(p.name for p in self._root.iterdir() if (p / "manifest.json").is_file()) if self._root.is_dir() else []

    def read(self, run_id: str, *, meta: bool = True, keys: Iterable[tuple[str, int]] | None = None,
             trace: Literal["full", "envelope", "none"] | None = None) -> Frame:
        CALLS.append((str(self._root), run_id, trace))
        if trace not in (None, "full", "envelope", "none"):
            raise ValueError(f"trace={trace!r} is not full, envelope or none")
        folder = self._root / run_id
        if not (folder / "manifest.json").is_file():
            raise FileNotFoundError(f"no run {run_id!r} in {self._root}")
        rows: list[dict[str, Any]] = []
        file = folder / "rows.jsonl"
        if file.is_file():
            for line in file.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    rows.append({k: row.get(k) for k in COLUMNS})
        if keys is not None:
            wanted = {(h, int(r)) for h, r in keys}
            rows = [r for r in rows if (r["config_hash"], r["replicate_index"]) in wanted]
        if trace == "none" or (trace is None and not meta):
            for r in rows:
                r["meta"] = {k: v for k, v in (r["meta"] or {}).items() if k != "trace"}
        rows.sort(key=lambda r: (r["config_hash"], r["replicate_index"]))
        return Frame(rows)
