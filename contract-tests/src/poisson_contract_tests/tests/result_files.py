"""Result files (`poisson.result_file/1`, contract 1.2) and C22.15's bundle, made from the
fixture for the tests that send or read one. Standard library only, and byte for byte the same on every run:
`tools/build_fixture_1_2.py` writes the fixture's two result files with it.

A result file is a zip whose root, or one top-level folder, holds `manifest.json` (`schema`, `made_at`,
`lab_version`, `contract`, `system`, `comparison`, `status`, `pr`, `run`, `started_by`, `text`, `files`), and
beside it the files the GitHub check reads. It holds no prompt or output unless `text` is true.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import zipfile
from typing import Any

SCHEMA = "poisson.result_file/1"
#: The one `pr` shape: the result file's manifest, a trigger block and a record's `started.pr` use it.
PR_KEYS = ("number", "branch", "commit", "base_branch", "base_commit", "title", "url", "merge_base")
#: A pull request's head, in the fixture's made-up commits' form.
HEAD = "7c2e9a4b1d6f8e0a3c5b7d9f1e2a4c6b8d0f2e4a"
BASE = "3f9a1c7e5b2d4a6c8e0f1b3d5a7c9e2f4b6d8a0c"
#: Every file of a result file is written at this instant, so the zip's bytes do not move.
STAMP = (2026, 11, 16, 12, 0, 0)
ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"


def pr(number: int, commit: str = HEAD, **over: Any) -> dict:
    """A pull request in the one `pr` shape."""
    block = {"number": number, "branch": f"change-{number}", "commit": commit, "base_branch": "main", "base_commit": BASE,
             "title": f"Change {number}", "url": f"https://github.example.invalid/cs-agents/pull/{number}", "merge_base": BASE}
    block.update(over)
    return block


def _id(kind: str, *parts: str) -> str:
    n = int.from_bytes(hashlib.sha256("/".join(parts).encode()).digest()[:17], "big")
    out = ""
    for _ in range(26):
        out = ALPHABET[n % 32] + out
        n //= 32
    return f"{kind}_{out}"


def _rows(fx: Any, run: str, as_run: str) -> list[dict]:
    return [{"id": _id("row", as_run, r["tool_id"]), "scenario": r["scenario"], "replicate": r["replicate"], "seed": r["seed"],
             "outcome": r["outcome"], "ended_at": r["ended_at"], "tools_called": r["tools_called"], "rule": r["rule"],
             "error_type": r["error_type"], "cost_usd": r["cost_usd"]} for r in fx.rows(run)]


def files(fx: Any, role: str = "model_swap", *, comparison: str | None = None, number: int | None = None, commit: str = HEAD,
          text: bool = False, made_at: str | None = None, attempt: int = 1) -> dict[str, bytes]:
    """The files of one result, by path: the manifest last made, the comparison of the fixture's `role` as its
    machine served it (Prove's `diff/1` whole inside), the two runs, their rows, the pairs, and with `text` each
    captured row's prompts and outputs."""
    c = fx.comparison(role)
    name = comparison or c["name"]
    n = name.rsplit("-", 1)[-1]
    before, after = f"{fx.system}-base-{n}", f"{fx.system}-arm-{n}"
    diff = fx.doc(c["diff"])
    out: dict[str, bytes] = {}

    def put(path: str, value: Any) -> None:
        out[path] = value if isinstance(value, bytes) else (json.dumps(value, indent=1) + "\n").encode()

    put("comparison.json", {"schema": "poisson.api.comparison/1", "id": _id("cmp", name), "name": name, "label": c["label"],
                            "verdict": c["verdict"] if c["read"] else None, "sentence": c["sentence"] if c["read"] else None,
                            "not_read": c["not_read"], "arm": c["arm"], "files": c["files"],
                            "runs": {"before": before, "after": after}, "prove": diff})
    put("check.json", {"schema": "poisson.api.check/1", "check": fx.doc(c["check"]), "fail_on": ["worse"]})
    sides = {"before": (c["before"], before), "after": (c["after"], after)}
    rows = {}
    for side, (run, as_run) in sides.items():
        put(f"runs/{side}.json", {"schema": "poisson.api.run/1", "name": as_run, "role": "baseline" if side == "before" else "arm",
                                  "prove": fx.prove_runs_entry(run)})
        rows[side] = _rows(fx, run, as_run)
        out[f"rows/{side}.jsonl"] = "".join(json.dumps(r) + "\n" for r in rows[side]).encode()
    keys = sorted({(r["scenario"], r["seed"]) for side in rows.values() for r in side})
    by = {side: {(r["scenario"], r["seed"]): r for r in rows[side]} for side in rows}
    out["pairs.jsonl"] = "".join(json.dumps({"scenario": sc, "seed": seed, **{side: ({"row": by[side][(sc, seed)]["id"],
                                 "outcome": by[side][(sc, seed)]["outcome"]} if (sc, seed) in by[side] else None) for side in by}}) + "\n"
                                 for sc, seed in keys).encode()
    put("where.json", {"schema": "poisson.api.where_pair/1", "before": {"captured": False, "setting": "[capture] instrument",
                       "where": None, "steps": None}, "after": {"captured": False, "setting": "[capture] instrument", "where": None,
                       "steps": None}, "compare": None})
    out["summary.md"] = f"# {name}\n\nThe verdict is in `comparison.json`.\n".encode()
    if text:
        for side, (run, as_run) in sides.items():
            for r in fx.rows(run):
                content = r.get("content")
                if not content:
                    continue
                items = [{"step": None, "span_id": None, "role": role_, "content": {"untrusted": True, "text": t, "truncated": False}}
                         for role_, texts in (("prompt", content.get("prompts") or []), ("output", content.get("outputs") or []))
                         for t in texts]
                put(f"content/{_id('row', as_run, r['tool_id'])}.json", {"schema": "poisson.api.content/1", "captured": True, "items": items})
    listed = [{"path": p, "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for p, b in sorted(out.items())]
    manifest = {"schema": SCHEMA, "made_at": made_at or fx.manifest["clock"]["now"], "lab_version": "0.1.0a1", "contract": "1.2",
                "system": {"slug": fx.system, "name": fx.system}, "comparison": name,
                "status": {"state": "success", "description": f"{c['verdict']}: {c['sentence']}" if c["read"] else "not read", "reason": None},
                "pr": pr(number, commit) if number is not None else None, "run": {"event": "pull_request", "id": str(1000 + int(n) if n.isdigit() else 1000),
                "attempt": attempt}, "started_by": "action", "text": text, "files": listed}
    put("manifest.json", manifest)
    return out


def zipped(found: dict[str, bytes], folder: str | None = None) -> bytes:
    """The files as a zip, each at `STAMP`, stored, in name order (the manifest among them): the same bytes on every run.
    `folder` puts them in one top-level folder, as GitHub's artifact zip of `poisson-result/` does."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as z:
        for path in sorted(found):
            info = zipfile.ZipInfo(f"{folder}/{path}" if folder else path, STAMP)
            info.external_attr = 0o644 << 16
            z.writestr(info, found[path])
    return buffer.getvalue()


def result_file(fx: Any, role: str = "model_swap", **kw: Any) -> bytes:
    return zipped(files(fx, role, **kw))


#: How C22.15's JSON body carries the result file, a zip (GAPS.md, D27): its bytes as standard
#: base64 text (RFC 4648, section 4, with padding).
def as_text(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def trigger(fx: Any, number: int | None, *, kind: str = "ci", commit: str = HEAD, started_at: str | None = None, **pr_over: Any) -> dict:
    """TRG1.36's six-key trigger block for a reported check, its `pr` in the one `pr` shape."""
    return {"kind": kind, "by": "action", "started_at": started_at or fx.manifest["clock"]["now"], "schedule": None,
            "pr": pr(number, commit, **pr_over) if number is not None else None, "change_set": None}


def bundle(fx: Any, role: str = "worse", number: int | None = 7, *, kind: str = "ci", commit: str = HEAD, cost_usd: str | None = "0.10",
           attempt: int = 1, block: dict | None = None) -> dict:
    """C22.15's `poisson.api.ci_run/1`: `{schema, trigger, result_file, cost_usd}`. Prove's `diff/1` is read
    from inside the result file; no viewpair is sent."""
    found = files(fx, role, number=number, commit=commit, attempt=attempt)
    return {"schema": "poisson.api.ci_run/1", "trigger": block or trigger(fx, number, kind=kind, commit=commit),
            "result_file": as_text(zipped(found)), "cost_usd": cost_usd}
