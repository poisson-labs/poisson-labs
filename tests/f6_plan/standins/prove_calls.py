"""The loader's stand-in for `poisson-prove`, with what each scenario's conversations called laid
by a test.

The loader's own gives every conversation the same one tool. Here `calls.json`, in the stand-in
tools' data folder, names each scenario's tools, and a sweep's rows are kept with those. `null`
for a scenario keeps its rows with no captured steps, so what they called is not known.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "contract" / "standins"))

import prove_cli  # noqa: E402


def lay(row: dict, calls: dict) -> dict:
    scenario = row["config"]["scenario"]
    if scenario not in calls or not row["meta"]:
        return row
    if calls[scenario] is None:
        return {**row, "meta": {}}
    spans = [span for span in row["meta"]["trace"]["spans"] if span["kind"] != "tool"]
    root, at = spans[0]["span_id"], spans[-1]["end_ns"]
    for n, tool in enumerate(calls[scenario]):
        spans.append(prove_cli._span(f"{root}-t{n}", root, "tool", tool, at + 1_000 * (n + 1), at + 1_000 * (n + 2)))
    return {**row, "meta": {"trace": {**row["meta"]["trace"], "spans": spans}}}


def main(argv: list[str]) -> int:
    store = prove_cli._store(prove_cli._options(argv)[0])
    before = set(store.glob("*/rows.jsonl"))
    code = prove_cli.main(argv)
    calls = json.loads((prove_cli.DATA / "calls.json").read_text(encoding="utf-8"))
    for file in set(store.glob("*/rows.jsonl")) - before:
        rows = [lay(json.loads(line), calls) for line in file.read_text(encoding="utf-8").splitlines()]
        file.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
