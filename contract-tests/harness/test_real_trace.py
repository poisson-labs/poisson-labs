"""The fixture's `where/1` and `compare/1` are what the real `poisson-trace` prints for the fixture's own
rows (1.2.5), kept under `tools/trace/` by `tools/build_trace.py`.

The first two tests need nothing but the package. The last needs `poisson-trace` installed (with the
`poisson-prove` it requires); where it is not, it is skipped and says so. It runs no agent, no model and no key.

A Trace document names the Prove whose store it read, under `prove.version`. The kept documents hold the
version they were taken under; the last test reads that one value as the installed Prove's, so the kept
documents are not retaken at each Prove release. Every other byte is compared as kept.
"""

from __future__ import annotations

import importlib.metadata
import json
import sys
from pathlib import Path

import pytest

from poisson_contract_tests import fixture as fixture_module

HERE = Path(__file__).resolve().parent
SOURCE = fixture_module.SOURCE
KEPT = HERE.parent / "tools" / "trace"


def exact(text: str) -> object:
    """A document with every number kept as its digits were written."""
    return json.loads(text, parse_float=lambda s: ("float", s), parse_int=lambda s: ("int", s))


def pairs() -> list[tuple[str, Path, Path]]:
    manifest = json.loads((SOURCE / "fixture.json").read_text(encoding="utf-8"))
    found = [(f"where/{run['name']}.json", SOURCE / run["where"]) for run in manifest["prove"]["runs"] if run["where"]]
    found += [(f"compare/{name}.json", SOURCE / rel) for name, rel in manifest["trace"]["compare"].items()]
    return [(rel, path, KEPT / rel) for rel, path in found]


def test_every_trace_document_of_the_fixture_has_a_kept_one_and_no_other_is_kept():
    assert sorted(rel for rel, _, _ in pairs()) == sorted(p.relative_to(KEPT).as_posix() for p in KEPT.rglob("*.json"))
    assert len(pairs()) == 3


@pytest.mark.parametrize("rel", [rel for rel, _, _ in pairs()])
def test_a_fixture_document_is_the_kept_one_with_the_planted_keys_after_it(rel):
    """Key for key in Trace's order, and every number digit for digit; the only keys the fixture adds are the
    planted underscore keys, after Trace's last. Trace prints no underscore key of its own."""
    _, served, kept = next(p for p in pairs() if p[0] == rel)
    fixture_doc, printed = exact(served.read_text(encoding="utf-8")), exact(kept.read_text(encoding="utf-8"))
    public = [k for k in fixture_doc if not k.startswith("_")]
    assert not [k for k in printed if k.startswith("_")]
    assert public == list(printed) == list(fixture_doc)[: len(public)]
    assert {k: fixture_doc[k] for k in public} == printed
    assert [k for k in fixture_doc if k.startswith("_")], "the planted underscore keys are gone"
    assert printed["cannot_say"]
    if rel.startswith("where/"):
        assert printed["schema"] == "poisson-trace.where/1" and "declared" in printed
    else:
        assert printed["schema"] == "poisson-trace.compare/1"


def under_installed_prove(kept: str, installed: str) -> str:
    """The kept document's text with its one `prove.version` value written as the installed Prove's."""
    was = json.loads(kept)["prove"]["version"]
    line = f'"version": {json.dumps(was)}'
    assert kept.count(line) == 1, "the kept document writes a version in more than one place"
    return kept.replace(line, f'"version": {json.dumps(installed)}')


def test_the_kept_version_is_read_as_the_installed_one_and_nothing_else_is():
    """The one value replaced is `prove.version`; a kept document under its own version is itself."""
    for _, _, kept in pairs():
        text = kept.read_text(encoding="utf-8")
        was = json.loads(text)["prove"]["version"]
        assert under_installed_prove(text, was) == text
        moved = under_installed_prove(text, "9.9.9")
        assert json.loads(moved)["prove"]["version"] == "9.9.9"
        assert {k: v for k, v in json.loads(moved).items() if k != "prove"} == {k: v for k, v in json.loads(text).items() if k != "prove"}
        assert {k: v for k, v in json.loads(moved)["prove"].items() if k != "version"} == {k: v for k, v in json.loads(text)["prove"].items() if k != "version"}
        assert len(moved.splitlines()) == len(text.splitlines())


def test_the_kept_documents_are_what_the_real_tool_prints_for_the_fixtures_rows(tmp_path):
    """The fixture's captured runs written into a real Prove store, and the real `where` and `compare` run on
    them with the setup's failures as `--event`: each kept document, byte for byte, but for the version of
    Prove it names, which is the installed one's."""
    pytest.importorskip("poisson_trace", reason="poisson-trace is not installed, so the real tool was not asked")
    store = pytest.importorskip("poisson_prove.store", reason="poisson-prove is not installed, so no real store was made")
    if not hasattr(store, "RunManifest"):
        pytest.skip("the poisson_prove on the path is a stand-in, so no real store was made")
    sys.path.insert(0, str(HERE.parent / "tools"))
    try:
        import build_trace
    finally:
        sys.path.pop(0)
    made = build_trace.ask_all(tmp_path.resolve(), SOURCE)
    assert sorted(made) == sorted(rel for rel, _, _ in pairs())
    installed = importlib.metadata.version("poisson-prove")
    for rel, text in made.items():
        assert json.loads(text)["prove"]["version"] == installed, f"{rel} does not name the installed poisson-prove"
        assert under_installed_prove((KEPT / rel).read_text(encoding="utf-8"), installed) == text, f"the kept {rel} is not what poisson-trace prints"
