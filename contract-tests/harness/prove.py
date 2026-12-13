"""Run the planted checks against the tests as they stood and as they stand.

    python harness/prove.py --old <a checkout before the fix>/contract-tests [--only OT50] [--findings N,M]

`--old` is the `contract-tests` folder of a checkout of the commit the fix started from (for
example a `git worktree` of it). Without it only the new side runs. The table says, for each
proof, what each side answered and whether that is what the proof states. It exits 1 when any
row is not as stated. `--findings` picks rows by their label (`Proof.finding`).
"""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import proofs  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--old", type=Path, help="the contract-tests folder of a checkout before the fix")
    parser.add_argument("--only", help="test ids, comma-separated")
    parser.add_argument("--findings", help="finding numbers, comma-separated")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--show", action="store_true", help="print the report of every row that is not as stated")
    args = parser.parse_args()
    rows = proofs.PROOFS + proofs.good()
    if args.only:
        rows = [p for p in rows if p.test in args.only.split(",")]
    if args.findings:
        wanted = set(args.findings.split(","))
        rows = [p for p in rows if wanted & set(p.finding.split(","))]
    old_src = args.old / "src" if args.old else None

    def both(p: proofs.Proof):
        old = proofs.run(p, old_src) if old_src and p.kind != "good" else (None, "")
        return p, old, proofs.run(p, proofs.NEW)

    wrong = 0
    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(both, rows))
    print(f"{'finding':8} {'test':6} {'kind':6} {'old':8} {'new':8} {'':4} plant")
    for p, (old, old_text), (new, new_text) in results:
        ok = new == p.new and (old is None or p.old is None or old == p.old)
        wrong += 0 if ok else 1
        print(f"{p.finding:8} {p.test:6} {p.kind:6} {old or '-':8} {new:8} {'ok' if ok else 'NOT':4} {p.plant or '(none)'}: {p.what}")
        if not ok and args.show:
            print(("---- old\n" + old_text[-3000:] if p.old is not None and old not in (None, p.old) else "") + ("---- new\n" + new_text[-3000:] if new != p.new else ""))
    print(f"\n{len(results) - wrong} of {len(results)} as stated" + ("" if old_src else " (the new side only: no --old given)"))
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
