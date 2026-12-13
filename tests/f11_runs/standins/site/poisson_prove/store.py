"""The stand-in for `poisson_prove.store`: `config_hash(cfg)`, and `Store(root)` with `read`
(as the loader's stand-in gives it, through `to_dict("records")` alone) and `manifest(run)`,
whose `run_salt` and `created_at` the lab reads. Every call is recorded.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterable, Literal, Mapping

COLUMNS = ("run_id", "config_hash", "config", "seed", "replicate_index", "outcome", "t", "horizon",
           "confidence", "meta", "error", "wall_time", "backend_meta", "case_id")
#: Every `read` since the process started: `(root, run_id, trace)`.
CALLS: list[tuple[str, str, str | None]] = []
#: Every `manifest` asked: `(root, run_id)`.
MANIFESTS: list[tuple[str, str]] = []


#: Set while this reader itself is reading the store, so that a test can tell the reader's own
#: opening of a store file from the lab's (F11.6).
_READING = threading.local()


def reading() -> bool:
    return bool(getattr(_READING, "depth", 0))


@contextlib.contextmanager
def _in_reader():
    _READING.depth = getattr(_READING, "depth", 0) + 1
    try:
        yield
    finally:
        _READING.depth -= 1


def config_hash(cfg: Mapping[str, Any]) -> str:
    """Prove's hash of one cell: here, sixteen hex of the canonical JSON of its config."""
    text = json.dumps(dict(cfg), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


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

    def manifest(self, run_id: str) -> Any:
        MANIFESTS.append((str(self._root), run_id))
        with _in_reader():
            file = self._root / run_id / "manifest.json"
            if not file.is_file():
                raise FileNotFoundError(f"no run {run_id!r} in {self._root}")
            doc = json.loads(file.read_text(encoding="utf-8"))
        return SimpleNamespace(run_id=doc.get("run_id"), run_name=doc.get("run_name"), created_at=doc.get("created_at"),
                               run_salt=doc.get("run_salt"), stopped_by=doc.get("stopped_by"))

    def read(self, run_id: str, *, meta: bool = True, keys: Iterable[tuple[str, int]] | None = None,
             trace: Literal["full", "envelope", "none"] | None = None) -> Frame:
        CALLS.append((str(self._root), run_id, trace))
        if trace not in (None, "full", "envelope", "none"):
            raise ValueError(f"trace={trace!r} is not full, envelope or none")
        folder = self._root / run_id
        rows: list[dict[str, Any]] = []
        with _in_reader():
            if not (folder / "manifest.json").is_file():
                raise FileNotFoundError(f"no run {run_id!r} in {self._root}")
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
