"""Write the result records contract 1.3's tests send (`fixture_1_3/files/records/`) and their block of the manifest
(`fixture_1_3/records.json`): each comparison of the fixture as O43 answers it, kept as a file, for a backend that
serves no O43 because it holds no checkout.

    PYTHONPATH="$PWD:$PWD/src" python contract-tests/tools/build_fixture_1_3.py      # from the lab's checkout

The bytes are the lab's local server's own answers, but for `pr`, which this sets: the six keys on the `worse`
comparison's record, as a pull request's check makes it, and `null` on every other. Rerun it when the published
format moves.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "src"))

from poisson_contract_tests import fixture as fixture_module  # noqa: E402
from poisson_contract_tests.loader import resolve  # noqa: E402
from poisson_contract_tests.plugin import TEST_INSTALL  # noqa: E402
from poisson_contract_tests.tests import result_files  # noqa: E402
from poisson_contract_tests.wire import Api, q  # noqa: E402

OUT = HERE / "src" / "poisson_contract_tests" / "fixture_1_3"
PR_KEYS = ("number", "branch", "commit", "base_branch", "base_commit", "url")


def main(spec: str = "tests.contract.local_server:loader") -> None:
    work = Path(tempfile.mkdtemp())
    try:
        fx = fixture_module.Fixture(fixture_module.build("base", work / "fixture"))
        (work / "backend").mkdir()
        backend = resolve(spec).start(fx.folder, work / "backend", {fx.environ_names["names_key"]: fx.markers["names_key"]})
        files, folder = {}, OUT / "files" / "records"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        try:
            api = Api(backend.address, backend.token, TEST_INSTALL)
            for comparison in fx.comparisons:
                name = comparison["name"]
                reply = api.get(f"/results/{q(name)}/preview")
                if reply.status == 404:  # older than the comparisons a local server keeps
                    continue
                record = json.loads(reply.must_be(200).raw)
                pr = result_files.pr(7)
                record["pr"] = {k: pr[k] for k in PR_KEYS} if comparison["role"] == "worse" else None
                (folder / f"{name}.json").write_bytes(json.dumps(record).encode())
                files[name] = f"records/{name}.json"
        finally:
            backend.close()
        doc = {"about": "The fixture's comparisons as result records, for C1 and C2 (contract 1.3). Written by tools/build_fixture_1_3.py.",
               "manifest": {"files": files}}
        (OUT / "records.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
