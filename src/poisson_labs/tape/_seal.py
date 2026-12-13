"""Sealing a recorded side from its Prove rows, and checking a replay against its tapes.

Sealing is given the rows; it opens no file of Prove's store. It changes no exchange.
"""

from __future__ import annotations

import datetime
import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from . import _format as fmt


def _outcome(row: Mapping[str, Any]) -> str | None:
    """A row's outcome, or `None` for a row that errored (a missing value in any form)."""
    value = row.get("outcome")
    return value if isinstance(value, str) and value else None


def _spans(row: Mapping[str, Any]) -> list[Mapping[str, Any]] | None:
    """The spans of a row's stored trace, or `None` for a row with no captured trace."""
    meta = row.get("meta")
    for trace in ((meta.get("trace") if isinstance(meta, Mapping) else None), row.get("trace")):
        if isinstance(trace, Mapping) and isinstance(trace.get("spans"), (list, tuple)):
            return [span for span in trace["spans"] if isinstance(span, Mapping)]
    return None


def _number(value: Any) -> Any:
    """A row's `t` as JSON holds it: a number, or `None` for a missing value."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, float) and value != value:
        return None
    return value if isinstance(value, (int, float)) else None


def _by_cell(rows: Iterable[Mapping[str, Any]]) -> dict[tuple[Any, Any], Mapping[str, Any]]:
    out: dict[tuple[Any, Any], Mapping[str, Any]] = {}
    for row in rows:
        if isinstance(row, Mapping):
            seed = row.get("seed")
            out[(row.get("config_hash"), int(seed) if isinstance(seed, (int, float)) and seed == seed else seed)] = row
    return out


def seal(*, folder: str | os.PathLike[str], side: str, rows: Iterable[Mapping[str, Any]] | None, run: str | None,
         salt: str | None = None) -> dict[str, Any]:
    """Seal a closed side's tapes from its Prove rows.

    `folder` is the job's folder and `side` the side, whose tapes are in
    `<folder>/tapes/<side>/`. `rows` are the side's Prove rows as records (each with
    `config_hash`, `seed`, `outcome`, `t` and its stored trace under `meta["trace"]`); `run` is
    the side's Prove run id and `salt` that run's salt, both read by the caller.

    Each tape is matched to its row by its header's `config_hash` and `seed`. A tape whose row
    has an outcome gets the row's `outcome`, its `t` and the fingerprint of its stored trace in
    its header; a tape whose row errored, or that has no row, is removed. With `rows=None` (the
    rows could not be read) no header is rewritten and no tape removed. The side's
    `manifest.json` is then completed (the run's id and salt, the time, each tape's SHA-256 and
    size as sealed) and the side's entries written into `<folder>/tapes.json`, another side's
    kept. Sealing again with the same rows changes no byte of a tape.

    Returns `{"tapes": [the side's entries of tapes.json, by file name], "removed": <count>}`.
    """
    job = Path(folder)
    home = job / "tapes" / side
    by_cell = None if rows is None else _by_cell(rows)
    removed = 0
    entries: list[dict[str, Any]] = []
    for tape in fmt.tapes_in(home):
        try:
            header, exchanges = fmt.read_tape(tape)
        except fmt.TapeError:
            continue
        if by_cell is not None:
            row = by_cell.get((header.get("config_hash"), header.get("seed")))
            outcome = None if row is None else _outcome(row)
            if row is None or outcome is None:
                tape.unlink()
                removed += 1
                continue
            spans = _spans(row)
            sealed = {**header, "outcome": outcome, "t": _number(row.get("t")),
                      "fingerprint": None if spans is None else fmt.fingerprint(spans)}
            if sealed != header:
                fmt.write_tape(tape, sealed, exchanges)
                header = sealed
        entries.append({"side": side, "file": tape.name, "sha256": fmt.sha256_of(tape), "bytes": tape.stat().st_size,
                        "scenario": header.get("scenario"), "config_hash": header.get("config_hash"),
                        "seed": header.get("seed"), "run": run})

    held = fmt.read_json(home / fmt.MANIFEST_NAME)
    manifest: dict[str, Any] = {key: None for key in fmt.MANIFEST_KEYS}
    manifest.update({"model_map": {}, "prove_run_ids": []})
    if isinstance(held, Mapping):
        manifest.update({key: held[key] for key in fmt.MANIFEST_KEYS if key in held})
    runs = [one for one in manifest.get("prove_run_ids") or [] if isinstance(one, str)]
    if run is not None and run not in runs:
        runs.append(run)
    manifest.update({"prove_run_ids": runs, "run_salt": salt if salt is not None else manifest.get("run_salt"),
                     "created_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "tapes": [{"file": entry["file"], "sha256": entry["sha256"], "bytes": entry["bytes"]} for entry in entries]})
    if manifest.get("run") is None:
        manifest["run"] = job.name
    if home.is_dir():
        fmt.write_json(home / fmt.MANIFEST_NAME, manifest)

    listed = fmt.read_json(job / fmt.TAPES_NAME)
    others = [dict(entry) for entry in (listed.get("tapes") or [] if isinstance(listed, Mapping) else [])
              if isinstance(entry, Mapping) and entry.get("side") != side]
    everything = sorted([*others, *entries], key=lambda entry: (str(entry.get("side")), str(entry.get("file"))))
    fmt.write_json(job / fmt.TAPES_NAME, {"schema": fmt.TAPES_SCHEMA, "tapes": everything})
    return {"tapes": entries, "removed": removed}


def faithful(*, folder: str | os.PathLike[str], tapes: str | os.PathLike[str], rows: Iterable[Mapping[str, Any]]) -> int:
    """Count the replayed conversations whose trace differs in shape from their recording's, and
    write the count into `<folder>/replay.json` as `unfaithful`.

    `tapes` is the side folder the replay played from and `rows` the replaying run's Prove rows
    as records. Each row with an outcome and a captured trace is matched to its tape by
    `config_hash` and `seed`, and its trace's fingerprint compared with the tape's header's. A
    header whose fingerprint is `null` is not compared. The file's other four keys keep their
    values and their order. A difference fails nothing.
    """
    headers: dict[tuple[Any, Any], Mapping[str, Any]] = {}
    for tape in fmt.tapes_in(tapes):
        try:
            header, _ = fmt.read_tape(tape)
        except fmt.TapeError:
            continue
        headers[(header.get("config_hash"), header.get("seed"))] = header
    differ = 0
    for cell, row in _by_cell(rows).items():
        header = headers.get(cell)
        spans = _spans(row)
        if header is None or header.get("fingerprint") is None or spans is None or _outcome(row) is None:
            continue
        if fmt.fingerprint(spans) != header["fingerprint"]:
            differ += 1
    path = Path(folder) / fmt.REPLAY_NAME
    held = fmt.read_json(path)
    held = held if isinstance(held, Mapping) else {}
    fmt.write_json(path, {"schema": held.get("schema", fmt.REPLAY_SCHEMA), "misses": held.get("misses", []),
                          "unconsumed": held.get("unconsumed", []), "judge_served": bool(held.get("judge_served", False)),
                          "unfaithful": differ})
    return differ
