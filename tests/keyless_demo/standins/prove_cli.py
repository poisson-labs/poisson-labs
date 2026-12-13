"""The keyless demo's stand-in for `poisson-prove`. It runs no model, reads no key, spends nothing.

`sweep` is the runs tests' stand-in (`tests/f11_runs/standins/prove_cli.py`), which really runs
the job's spec through the lab's rollout, with two things real Prove has and that stand-in leaves out:

- `--salt HEX` gives the run that salt (Prove at 00daf79: `--pair-with RUN`, or `--salt HEX`), so a
  run can be asked for the seeds a recording was made on. `--pair-with` still wins.
- the spec's `[declare]` lists are kept beside the run (`declare.json`), as Prove keeps what a run
  declared, so `diff` knows which outcome is the success.

`diff` is worked out here from the two runs' own rows, and never read from a file: the count of
conversations that ended in the success outcome, before and after, for each scenario both runs
hold; whether every conversation of the second run has the first run's seed
(`seed_identity_match`); and a limit for the scenarios that did not move. The arithmetic is a
STAND-IN for Prove's (a scenario is `worse` when fewer of its conversations ended in the success
outcome, `safer` when more, in Prove's own words for a success event; the limit is a made-up
function of the count), in the shape of
Prove's `diff/1` as `tests/f6_plan/f6p_backend.py` writes it down. Real Prove's own test and
its own limit are held by the tests that wait on Prove's release (README.md).

- `--max-mde=<v>` is the power gate's setting a run was let through at. It is kept in the run's
  manifest (`environment.max_mde_accepted`), and `diff` prints it as `threshold`, with
  `threshold_source` `recorded` when both runs kept the same one, `smaller` when they differ and
  `default` (0.2) when neither kept one, as Prove 0.5.0 does.

`check`, `runs` and every other verb are the loader's stand-in's, unchanged.

A test may script, in `$POISSON_STANDIN_HOME/kd.json`: `{"fresh_seeds": true}` (a paired sweep is
given a salt of its own, as a build that asked for no pairing would get); `{"limit": 0.3141}` (the
limit `diff` prints for the scenarios that did not move, so a test can see a surface follow
Prove's figure and not one of its own).
"""

from __future__ import annotations

import importlib.util
import json
import math
import os
import sys
import tomllib
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
F11 = HERE.parents[1] / "f11_runs" / "standins" / "prove_cli.py"
HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
DIFF_SCHEMA = "poisson-prove.diff/1"
DEFAULT_MAX_MDE = 0.2


def _f11() -> Any:
    spec = importlib.util.spec_from_file_location("f11_prove_cli", F11)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _how() -> dict:
    try:
        return json.loads((HOME / "kd.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _rows(store: Path, run: str) -> list[dict]:
    file = store / run / "rows.jsonl"
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()] if file.is_file() else []


def _find(store: Path, word: str) -> str | None:
    """A run by its id, or by its name."""
    if (store / word / "manifest.json").is_file():
        return word
    for folder in sorted(store.iterdir()) if store.is_dir() else []:
        try:
            if json.loads((folder / "manifest.json").read_text(encoding="utf-8")).get("run_name") == word:
                return folder.name
        except (OSError, ValueError):
            continue
    return None


def limit_of(n: int) -> float:
    """STAND-IN for Prove's limit on a scenario that did not move: a made-up function of the
    conversations each side ran. It only has to be the same for the same counts."""
    return round(min(1.0, 0.75 / math.sqrt(max(n, 1))), 4)


def diff(f11: Any, argv: list[str]) -> int:
    frozen = f11._frozen()
    frozen._record("poisson-prove")
    opts, words = frozen._options(argv)
    names = [w for w in words if w != "diff"]
    if len(names) != 2:
        return f11._refuse(2, "diff takes two runs")
    store = frozen._store(opts)
    a, b = (_find(store, name) for name in names)
    for name, found in zip(names, (a, b)):
        if found is None:
            return f11._refuse(1, f'no run "{name}" in the store')
    try:
        declared = json.loads((store / b / "declare.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        declared = {}
    success = (declared.get("successes") or ["resolved"])[0]
    before, after = _rows(store, a), _rows(store, b)
    first = {(r["config_hash"], r["replicate_index"]): r for r in before}
    seeds_match = bool(after) and all((r["config_hash"], r["replicate_index"]) in first
                                      and first[(r["config_hash"], r["replicate_index"])]["seed"] == r["seed"] for r in after)
    cells, order = [], []
    for row in after:
        if row["config_hash"] not in order:
            order.append(row["config_hash"])
    for ch in order:
        rows_a = [r for r in before if r["config_hash"] == ch and r["outcome"] is not None]
        rows_b = [r for r in after if r["config_hash"] == ch and r["outcome"] is not None]
        if not rows_a or not rows_b:
            continue
        events_a, events_b = (sum(1 for r in rows if r["outcome"] == success) for rows in (rows_a, rows_b))
        rate_a, rate_b = events_a / len(rows_a), events_b / len(rows_b)
        word = "worse" if rate_b < rate_a else ("safer" if rate_b > rate_a else "unchanged")
        moved = word != "unchanged"
        cells.append({"config_hash": ch, "config": rows_b[0]["config"], "verdict": word, "events_a": events_a,
                      "n_a": len(rows_a), "events_b": events_b, "n_b": len(rows_b),
                      "pairs": min(len(rows_a), len(rows_b)) if seeds_match else None,
                      "p": 0.01 if moved else 0.9, "q": 0.02 if moved else 0.9, "holm": False,
                      "mde": _how().get("limit") or limit_of(min(len(rows_a), len(rows_b)))})
    worse = sum(1 for c in cells if c["verdict"] == "worse")
    better = sum(1 for c in cells if c["verdict"] == "safer")
    still = [c for c in cells if c["verdict"] == "unchanged"]
    if not cells:
        verdict, sentence = "too small to tell", "No scenario was run on both sides."
    elif worse and better:
        verdict, sentence = "trade", f"{success}: {better} safer, {worse} worse"
    elif worse:
        verdict, sentence = "worse", f"{success}: 0 safer, {worse} worse"
    elif better:
        verdict, sentence = "safer", f"{success}: {better} safer, 0 worse"
    else:
        verdict, sentence = "no significant change", "No scenario moved by more than this comparison could catch."
    doc = {"schema": DIFF_SCHEMA, "verdict": verdict,
           "sentence": sentence + (" (paired test on shared seeds)" if seeds_match else " (the runs do not share their seeds)"),
           "method": "mcnemar_bh", "method_chosen": "default", "seed_identity_match": seeds_match, "unpaired_analysis": not seeds_match,
           "q": 0.05, "n_tests": len(cells), "non_event": None, "events": [success],
           "by_event": {success: {"event": success, "kind": "success", "n_safer": better, "n_worse": worse, "n_unchanged": len(still),
                                  "n_higher": better, "n_lower": worse,
                                  "max_mde_unchanged": max((c["mde"] for c in still), default=None), "cells": cells}},
           "runs": {"a": a, "b": b}, **_threshold(store, a, b), "next": []}
    f11._print("diff", json.dumps(doc, indent=2) + "\n")
    return 0


def _threshold(store: Path, a: str, b: str) -> dict:
    """The gate's setting the two runs were let through at, as Prove's `diff` states it."""
    kept = []
    for run in (a, b):
        try:
            manifest = json.loads((store / run / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            manifest = {}
        kept.append((manifest.get("environment") or {}).get("max_mde_accepted"))
    held = [k for k in kept if k is not None]
    if not held:
        return {"threshold": DEFAULT_MAX_MDE, "threshold_source": "default"}
    return {"threshold": min(held), "threshold_source": "recorded" if len(held) == 2 and held[0] == held[1] else "smaller"}


def sweep(f11: Any, argv: list[str]) -> int:
    frozen = f11._frozen()
    opts, words = frozen._options(argv)
    salt = opts.get("--salt")
    how = _how()
    if isinstance(salt, str) and salt:
        f11._salt = lambda: salt
    if how.get("fresh_seeds") and opts.get("--pair-with"):
        # a sweep that asked for pairing is run as if it had asked for none
        cut = argv.index("--pair-with")
        argv = argv[:cut] + argv[cut + 2:]
        opts, words = frozen._options(argv)
    store = frozen._store(opts)
    before = {p.name for p in store.iterdir()} if store.is_dir() else set()
    code = f11.main(argv)
    made = sorted({p.name for p in store.iterdir()} - before) if store.is_dir() else []
    spec = next((Path(w) for w in words if w != "sweep" and Path(w).is_file()), None)
    if made and spec is not None:
        try:
            declared = tomllib.loads(spec.read_text(encoding="utf-8")).get("declare") or {}
        except (OSError, tomllib.TOMLDecodeError):
            declared = {}
        for run in made:
            (store / run / "declare.json").write_text(json.dumps(declared), encoding="utf-8")
    given = opts.get("--max-mde")
    if isinstance(given, str) and given:
        for run in made:
            file = store / run / "manifest.json"
            try:
                manifest = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            manifest["environment"] = {**(manifest.get("environment") or {}), "max_mde_accepted": float(given)}
            file.write_text(json.dumps(manifest), encoding="utf-8")
    return code


def main(argv: list[str]) -> int:
    f11 = _f11()
    rest = [a for a in argv]
    lead: list[str] = []
    while rest and rest[0].startswith("--"):
        lead.append(rest.pop(0))
        if lead[-1] == "--store" and rest:
            lead.append(rest.pop(0))
    if rest and rest[0] == "sweep":
        return sweep(f11, list(argv))
    if rest and rest[0] == "diff":
        return diff(f11, lead + rest)
    return f11.main(list(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
