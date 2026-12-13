"""Make `tools/trace/`: Trace's own `where/1` and `compare/1` documents for the fixture's captured runs.

Run from `contract-tests/`, with `poisson-trace` (0.5.0) and the `poisson-prove` it needs (0.7.1)
installed, after `tools/build_fixture.py` has written the capture rows:

    python tools/build_fixture.py
    python tools/build_trace.py
    python tools/build_fixture.py

Until 1.2.5 the fixture's two kinds of Trace document were worked out in `build_fixture.py`
from the rows, with made-up sentences, bands and test figures. From 1.2.5 they are what the
real tool prints: this script writes the fixture's captured runs into a real Prove store, with
Prove's own writer, and runs the commands a backend runs, each with the failures the fixture's
setup file lists (`[outcomes] failure`) named as `--event`:

    poisson-trace where <run> --event wrong_refund --event escalated --json --by step --store store
    poisson-trace compare <before> <after> --event wrong_refund --event escalated --json --by step \
        --max-mde-hr 1.5 --store store

Each document is kept as printed, byte for byte, under `tools/trace/`.

What goes into the store, from `capture/<run>/rows.json` and the manifest:

- the run's id and name (`tool_id`, `name`), its `created_at`, the target and time unit the
  fixture's setup file names, and what a run of this system declares: the fixture's steps, its
  outcomes, which of them are failures and which the success. Real `where/1` carries a
  `declared` block for a run that declares its steps.
- one row a conversation: its scenario as the config, its seed and replicate, its outcome, the
  number of tools it called as `t`, and its spans, each written by Prove's own `Span`: the id,
  parent, kind, name and times of the fixture's span, and the step's name as its step name. No
  text of a conversation is stored: neither document holds any.
- a conversation the fixture gives both an outcome and an error type is stored with its
  outcome: Prove's row holds one or the other, and the fixture's own step counts read the
  outcome.

`build_fixture.py` copies `tools/trace/` into the fixture, adds the planted underscore keys
after Trace's own, and stays standard library only. `harness/test_real_trace.py` holds the two
together: the fixture's documents less their underscore keys are the kept ones, and, with the
tools installed, a fresh run of this script prints each kept document byte for byte. The
fixture's `trace/timings/` documents are still worked out by `build_fixture.py`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build_fixture as B  # noqa: E402

OUT = HERE / "trace"
MAX_MDE_HR = "1.5"
#: Where every made-up conversation starts, in nanoseconds; row `i` starts `i` minutes later.
EPOCH_NS = 1_793_275_200_000_000_000
MS = 1_000_000


def failures() -> list[str]:
    """The fixture's `[outcomes] failure`, in the setup file's order."""
    import tomllib

    held = tomllib.loads(B.poisson_toml())["outcomes"]["failure"]
    return [held] if isinstance(held, str) else list(held)


def events() -> list[str]:
    return [word for name in failures() for word in ("--event", name)]


def write_store(root: Path, fixture: Path) -> dict[str, str]:
    """The fixture's captured runs in a real Prove store at `root`; each run's name and its id."""
    from poisson_prove.store import EpisodeRecord, RunManifest, Store, config_hash
    from poisson_prove.trace import Declaration, Span, Trace

    manifest = json.loads((fixture / "fixture.json").read_text(encoding="utf-8"))
    system = manifest["system"]
    outcomes = system["outcomes"]
    named = [outcomes["success"], *failures()]
    declared = Declaration(steps=tuple(sorted(system["steps"])), outcomes=tuple(sorted(set(named))),
                           failures=tuple(sorted(failures())), successes=(outcomes["success"],))
    store = Store(root)
    ids: dict[str, str] = {}
    for run in manifest["prove"]["runs"]:
        if not run["where"]:
            continue
        ids[run["name"]] = run["tool_id"]
        store.create_run(RunManifest(run_id=run["tool_id"], target_id="agent.app:answer", t_unit="tool_calls", run_salt="contract-fixture",
                                     axis_types={"scenario": "categorical"}, backend="local", environment={},
                                     created_at=run["created_at"], declared=declared, name=run["name"]))
        records = []
        for i, row in enumerate(json.loads((fixture / run["rows"]).read_text(encoding="utf-8"))["rows"]):
            start = EPOCH_NS + i * 60_000 * MS
            parents = {s["parent"] for s in row["spans"] if s["parent"] is not None}
            spans = tuple(Span(span_id=s["id"], parent_id=s["parent"], kind=s["kind"], name=s["name"], start_ns=start + s["start_ms"] * MS,
                               end_ns=start + (s["start_ms"] + s["duration_ms"]) * MS, error=s.get("error_type"),
                               step_name=s["name"] if s["id"] not in parents else None) for s in row["spans"])
            config = {"scenario": row["scenario"]}
            records.append(EpisodeRecord(run_id=run["tool_id"], config_hash=config_hash(config), config=config, seed=row["seed"],
                                         replicate_index=row["replicate"], outcome=row["outcome"], t=float(len(row["tools_called"])),
                                         horizon=12.0, confidence=None, meta={"trace": Trace(spans=spans, source="record").to_dict()},
                                         error=None, wall_time=1.5, backend_meta={}))
        store.append(run["tool_id"], records)
        store.mark_complete(run["tool_id"])
    return ids


def trace(folder: Path, *words: str) -> str:
    """One `poisson-trace` command run in `folder`, its document as printed."""
    env = {k: v for k, v in os.environ.items() if k not in ("COLUMNS", "LINES")}
    done = subprocess.run([sys.executable, "-m", "poisson_trace", *words], cwd=folder, env=env, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise SystemExit(f"poisson-trace {' '.join(words)} exited {done.returncode}:\n{done.stderr}")
    return done.stdout


def ask_all(folder: Path, fixture: Path | None = None) -> dict[str, str]:
    """Every kept document, by its path under `tools/trace/`, as the real tool prints it for the
    fixture's rows. `folder` is an empty scratch folder; the store is made inside it."""
    fixture = fixture or B.OUT
    manifest = json.loads((fixture / "fixture.json").read_text(encoding="utf-8"))
    ids = write_store(folder / "store", fixture)
    made: dict[str, str] = {}
    for name, run_id in ids.items():
        made[f"where/{name}.json"] = trace(folder, "where", run_id, *events(), "--json", "--by", "step", "--store", "store")
    for comparison in manifest["prove"]["comparisons"]:
        if comparison["before"] in ids and comparison["after"] in ids:
            made[f"compare/{comparison['name']}.json"] = trace(
                folder, "compare", ids[comparison["before"]], ids[comparison["after"]], *events(), "--json", "--by", "step",
                "--max-mde-hr", MAX_MDE_HR, "--store", "store")
    return made


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        made = ask_all(Path(tmp).resolve())
    if OUT.exists():
        shutil.rmtree(OUT)
    for rel, text in made.items():
        path = OUT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    print(f"wrote {len(made)} documents under {OUT}")


if __name__ == "__main__":
    main()
