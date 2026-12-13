"""From the contract fixture's `capture/<run>/rows.json` to what Prove's `Store.read` answers.

The fixture's rows are a format of its own. Prove's reader gives one
record per conversation with fourteen columns and the trace under `meta["trace"]`. This is the
one place the two are joined, for the loader and for the Trace-layout documents alike.

What does not cross, because Prove stores no such thing: the fixture's
`rule` and `cost_usd` of a row. What a run without a stored trace cannot say, and so is lost
for the fixture's uncaptured run: `ended_at`, `tools_called`, its steps.

Where the fixture's text goes, since it names no span for it: each prompt is the input of the
conversation's model spans in order; the first output is the first model span's output and the
others are the last step's (or the root span's, when the last step is that model span); the
error message is in the error string of the row and of the span the fixture marks as failed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

#: Where every made-up conversation starts, in nanoseconds; row `i` starts `i` minutes later.
EPOCH_NS = 1_793_275_200_000_000_000
MS = 1_000_000


def config_hashes(fixture: Path) -> dict[str, str]:
    """The `config_hash` of each scenario, as the fixture's own `diff` documents write it."""
    manifest = json.loads((fixture / "fixture.json").read_text(encoding="utf-8"))
    found: dict[str, str] = {}
    for comparison in manifest["prove"]["comparisons"]:
        doc = json.loads((fixture / comparison["diff"]).read_text(encoding="utf-8"))
        for event in (doc.get("by_event") or {}).values():
            for cell in event.get("cells", []):
                found.setdefault(cell["config"]["scenario"], cell["config_hash"])
    for scenario in manifest["system"]["scenarios"]:
        found.setdefault(scenario, hashlib.sha256(f"scenario={scenario}".encode()).hexdigest()[:16])
    return found


def span_record(span_id: str, parent: str | None, kind: str, name: str, start_ns: int, end_ns: int | None,
                *, input: Any = None, output: Any = None, error: str | None = None) -> dict:
    """One span as Prove's `Span.to_dict` writes it: its 21 keys."""
    return {"span_id": span_id, "parent_id": parent, "kind": kind, "name": name, "start_ns": start_ns, "end_ns": end_ns,
            "input": input, "output": output, "tokens": None, "confidence": None, "error": error, "code": None,
            "attrs": {}, "operation": None, "step_name": None, "outcome": None, "outcome_by": None, "attempt": None,
            "gate": None, "truncated": None, "bytes_original": None}


def trace_record(spans: list[dict]) -> dict:
    return {"schema": "poisson-prove.trace/1", "source": "record", "source_version": None, "dropped": 0,
            "spans": spans, "truncated": None, "alias_map_version": None}


def error_text(row: dict) -> str | None:
    if not row.get("error_type"):
        return None
    message = (row.get("content") or {}).get("error_message") or "the call did not answer"
    return f"{row['error_type']}: {message}"


def leaves(spans: list[dict]) -> list[dict]:
    """A conversation's steps: its leaf spans in start order (Trace's rule)."""
    parents = {s["parent_id"] for s in spans if s["parent_id"] is not None}
    return sorted((s for s in spans if s["span_id"] not in parents), key=lambda s: (s["start_ns"], s["span_id"]))


def store_rows(fixture: Path, run: dict, hashes: dict[str, str] | None = None) -> list[dict]:
    """One run of the fixture's manifest as the reader's records. A run with no rows file has none."""
    if not run["rows"]:
        return []
    hashes = hashes or config_hashes(fixture)
    out = []
    for i, row in enumerate(json.loads((fixture / run["rows"]).read_text(encoding="utf-8"))["rows"]):
        start = EPOCH_NS + i * 60_000 * MS
        error = error_text(row)
        meta: dict = {}
        if row.get("spans"):
            spans = [span_record(s["id"], s["parent"], s["kind"], s["name"], start + s["start_ms"] * MS,
                                 None if s["duration_ms"] is None else start + (s["start_ms"] + s["duration_ms"]) * MS,
                                 error=error if s.get("error_type") else None) for s in row["spans"]]
            content = row.get("content") or {}
            steps = leaves(spans)
            models = [s for s in steps if s["kind"] == "llm"] or steps[:1]
            for k, prompt in enumerate(content.get("prompts") or []):
                models[min(k, len(models) - 1)]["input"] = prompt
            outputs = list(content.get("outputs") or [])
            if outputs:
                models[0]["output"] = outputs[0]
            if len(outputs) > 1:
                last = steps[-1] if steps[-1] is not models[0] else next(s for s in spans if s["parent_id"] is None)
                last["output"] = "\n".join(outputs[1:])
            meta = {"trace": trace_record(spans)}
        out.append({
            "run_id": run["tool_id"], "config_hash": hashes[row["scenario"]], "config": {"scenario": row["scenario"]},
            "seed": row["seed"], "replicate_index": row["replicate"], "outcome": row["outcome"],
            "t": float(len(row.get("tools_called") or [])), "horizon": 12.0, "confidence": None, "meta": meta,
            "error": error, "wall_time": 1.5, "backend_meta": {}, "case_id": row.get("tool_id"),
        })
    return out
