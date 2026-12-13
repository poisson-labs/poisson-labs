"""Write the result files contract 1.2's tests read (`fixture_1_2/files/results/`) and their block of the manifest
(`fixture_1_2/results.json`). Standard library and this package only; the zips are the same bytes on every run.

    python tools/build_fixture_1_2.py          # from contract-tests/

Two results of the fixture's model-swap comparison, as another machine's run of the GitHub action wrote them
(`poisson.result_file/1`), each under a comparison name the fixture has not used:
`with-text.zip` holds the captured rows' prompts and outputs (`text: true`); `no-text.zip` holds none.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))

from poisson_contract_tests import fixture as fixture_module  # noqa: E402
from poisson_contract_tests.tests import result_files  # noqa: E402

OUT = HERE / "src" / "poisson_contract_tests" / "fixture_1_2"
RESULTS = {"with_text": ("results/with-text.zip", "cs-agents-compare-31", 31, True),
           "no_text": ("results/no-text.zip", "cs-agents-compare-32", 32, False)}


def main() -> None:
    work = Path(tempfile.mkdtemp())
    try:
        fx = fixture_module.Fixture(fixture_module.build("base", work / "fixture"))
        block = {}
        for key, (rel, name, number, text) in RESULTS.items():
            found = result_files.files(fx, "model_swap", comparison=name, number=number, text=text)
            data = result_files.zipped(found)
            target = OUT / "files" / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            joined = b"".join(found.values())
            for marker in ("prompt", "output"):
                assert (fx.markers[marker].encode() in joined) is text, f"{rel}: the {marker} marker is {'not ' if text else ''}there"
            manifest = json.loads(found["manifest.json"])
            rows = {side: [json.loads(line)["id"] for line in found[f"rows/{side}.jsonl"].decode().splitlines()]
                    for side in ("before", "after")}
            block[key] = {"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "comparison": name, "text": text,
                          "pr": manifest["pr"], "verdict": json.loads(found["comparison.json"])["verdict"],
                          "runs": json.loads(found["comparison.json"])["runs"], "rows": rows,
                          "content_rows": sorted(p.removeprefix("content/").removesuffix(".json") for p in found if p.startswith("content/")),
                          "from": "model_swap"}
        doc = {"about": "Contract 1.2's result files, for O42's import (OT114). Written by tools/build_fixture_1_2.py.",
               "manifest": block}
        (OUT / "results.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
