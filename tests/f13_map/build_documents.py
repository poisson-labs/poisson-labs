"""Makes `documents/`: the change library's own documents for the page tests of the system map.

    PYTHONPATH="$PWD/src" python tests/f13_map/build_documents.py

The contract fixture's map and downstream envelopes are made up, in a shape of their own. The
page is handed what poisson-graph prints, so the page tests stand on that. This script builds
the downstream sandbox (`examples/downstream-sandbox/make_sandbox.py`) twice, with recorded runs
and without, asks the real library what is downstream of every part through the lab's own
downstream layer (`poisson_labs.downstream.answer`), and keeps each envelope as printed:

    documents/runs/<part's name>.json       the sandbox with its 48 made-up runs
    documents/no_runs/<part's name>.json    the sandbox with no run recorded

The map and `declared` that O18 carries are read out of an envelope by the stand-in, so they
are never a second copy. Nothing here runs an agent, a model or a key. It needs `git`,
`poisson-graph` 0.1.0 and the lab's package on the path. The output is committed with the
script; run it again only when the library's printed shape changes, and commit both together.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MAKER = REPO / "examples" / "downstream-sandbox" / "make_sandbox.py"
OUT = HERE / "documents"
NOW = datetime(2026, 11, 20, 9, 30, tzinfo=timezone.utc)


def build(root: Path, with_runs: bool) -> dict[str, str]:
    from poisson_labs.downstream import Answered, Question, answer, write_registration

    args = [sys.executable, str(MAKER), str(root)] + (["--with-runs"] if with_runs else [])
    subprocess.run(args, check=True, capture_output=True, text=True)
    home = root / "cs-agents"
    write_registration(home / "poisson.toml", here="cs-agents", accept=True, now=NOW,
                       repos={"pricing-service": root / "pricing-service", "booking-service": root / "booking-service"})

    def ask(name: str) -> str:
        got = answer(project=str(home), setup=None, now=NOW,
                     question=Question(ask="node", node=name, change_kind=None, files=(), since=None, base=None, head=None, repo=None))
        assert isinstance(got, Answered), (name, got)
        assert str(root) not in got.envelope, "an envelope holds a path of this machine"
        return got.envelope

    first = json.loads(ask("pricing"))
    names = [n["name"] for n in first["map"]["nodes"] if n["kind"] != "scenario"]
    return {name: ask(name) for name in names}


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    for kind, with_runs in (("runs", True), ("no_runs", False)):
        with tempfile.TemporaryDirectory() as tmp:
            made = build(Path(tmp) / "sandbox", with_runs)
        folder = OUT / kind
        folder.mkdir(parents=True)
        for name, text in sorted(made.items()):
            (folder / f"{name}.json").write_text(text + "\n", encoding="utf-8")
        print(f"{kind}: {len(made)} envelopes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
