"""Real Prove (the `prove` lane): F11.9 and F11.69.

Both run real Prove from this interpreter's own install, always in a child process whose import
path holds the lab's source and nothing of this folder's: the stand-in `poisson_prove` that other
F11 tests put on this process's path never reaches them, in a whole-folder run as alone. Prove's
own documents and rows are read in a child too. Without real Prove 0.6.0 or later each fails and
says what it waits on. Even on real Prove no model is called and nothing is spent: the fixture
system's calls reach the loopback stand-in provider through the lab's gateway.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import f11_support as s
import f11_system as system

pytestmark = pytest.mark.prove
WAITS = "real Prove 0.6.0 or later installed for this interpreter (poisson-prove on PyPI)"
#: Replicates a side. Prove 0.6.0 refuses a sweep whose design cannot flag a change of its default
#: 0.20 (`--max-mde`) at q 0.05 and power 0.8, read with Fisher's test and, for a sweep that will be
#: paired, McNemar's, over 8 tests here (two scenarios times the declared events). With 2 a side the
#: paired test's smallest p is 0.5 and nothing can be flagged; the fewest replicates Prove 0.6.0
#: names for this spec are 171. Every conversation reaches the loopback stand-in provider, so the
#: count costs time and no money.
REPLICATES = 171

#: Asked in a child: which Prove this interpreter imports, with only the lab's source on the path.
_WHICH = ("import json, poisson_prove as p; print(json.dumps({'version': str(getattr(p, '__version__', '0')), "
          "'stand_in': bool(getattr(p, 'STAND_IN', False)), 'file': p.__file__}))")
#: Asked in a child: the rows of each run in a Prove store, as Prove reads them.
_ROWS = ("import json, sys; from poisson_prove.store import Store; store = Store(sys.argv[1]); "
         "print(json.dumps({run: json.loads(store.read(run, trace='full').to_json(orient='records')) for run in sys.argv[2:]}))")


def _lab_path() -> str:
    return str(Path(s.lab().__file__).resolve().parents[1])


def _child_env(env: dict[str, str] | None = None) -> dict[str, str]:
    """`env` (or a clean one) with the lab's source alone on the import path."""
    return {k: v for k, v in (env or s.clean_env()).items() if k != "PYTHONPATH"} | {"PYTHONPATH": _lab_path()}


def real_prove() -> list[str]:
    """The command that runs real Prove in a child of this interpreter, or a failure that says what this waits on."""
    out = subprocess.run([sys.executable, "-c", _WHICH], env=_child_env(), capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, f"waits on {WAITS}: {out.stderr.strip()[-300:]}"
    found = json.loads(out.stdout)
    version = tuple(int(part) for part in found["version"].split("+")[0].split(".")[:2] if part.isdigit())
    standins = str(Path(__file__).resolve().parent / "standins")
    assert not found["stand_in"] and not found["file"].startswith(standins) and version >= (0, 6), f"waits on {WAITS}: found {found}"
    return [sys.executable, "-m", "poisson_prove"]


def rows_of(bench: Any, *runs: str) -> dict[str, list[dict]]:
    out = subprocess.run([sys.executable, "-c", _ROWS, str(bench.store), *runs], env=_child_env(), capture_output=True, text=True,
                         timeout=600)
    assert out.returncode == 0, out.stderr[-800:]
    return json.loads(out.stdout)


def sweep(bench: Any, prove: list[str], session: Any, name: str, pair_with: str | None = None) -> str:
    spec = bench.spec(["order-status", "refund-partial"], replicates=REPLICATES)
    argv = [*prove, "sweep", str(spec), "--json", "--yes", "--name", name, "--store", str(bench.store), "--replicates", str(REPLICATES)]
    out = subprocess.run(argv + (["--pair-with", pair_with] if pair_with else []), cwd=str(bench.folder),
                         env=_child_env(bench.child_env(session)), capture_output=True, text=True, timeout=3600)
    assert out.returncode == 0, out.stderr[-800:]
    return json.loads(out.stdout)["run_id"]


@pytest.mark.waits(WAITS)
def test_f11_9_a_paired_comparison_has_the_baselines_seeds_on_real_prove(bench: Any) -> None:
    """F11.9: on real Prove, a baseline and a paired comparison of the same code give rows
    whose seeds match scenario by scenario and replicate by replicate, and Prove's own
    seed-match statement is true."""
    prove = real_prove()
    session = bench.gateway("live")
    base = sweep(bench, prove, session, "base")
    arm = sweep(bench, prove, session, "arm", pair_with=base)
    bench.close(session)
    read = rows_of(bench, base, arm)
    rows = {run: {(r["config"]["scenario"], r["replicate_index"]): r["seed"] for r in read[run]} for run in (base, arm)}
    assert rows[base] == rows[arm] and len(rows[arm]) == 2 * REPLICATES and all(seed is not None for seed in rows[arm].values())
    out = subprocess.run([*prove, "diff", base, arm, "--json", "--store", str(bench.store)], env=_child_env(), capture_output=True,
                         text=True, timeout=600)
    assert json.loads(out.stdout)["seed_identity_match"] is True, out.stderr[-800:]


@pytest.mark.waits(WAITS)
def test_f11_69_the_fixture_system_runs_under_real_prove_and_spends_nothing(bench: Any) -> None:
    """F11.69: on real Prove, a fixture system whose calls reach the stand-in provider through
    the gateway runs a baseline and a paired comparison under the job's own spec; rows carry
    `setup_sha256` and the system's id; no model is called and nothing is spent."""
    prove = real_prove()
    session = bench.gateway("live")
    with s.watching() as seen:
        base = sweep(bench, prove, session, "base")
        arm = sweep(bench, prove, session, "arm", pair_with=base)
    bench.close(session)
    assert not seen.left
    read = rows_of(bench, base, arm)
    for run in (base, arm):
        assert len(read[run]) == 2 * REPLICATES, (run, len(read[run]))
        for row in read[run]:
            assert row["meta"]["lab"]["setup_sha256"] == system.digest(bench.setup)
            assert row["meta"]["lab"]["fork_repo"] == system.SYSTEM_ID
    assert bench.provider.count() == 4 * REPLICATES, "every call went to the loopback stand-in, and nowhere else"
