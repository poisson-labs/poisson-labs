"""No path of the machine in Trace's documents as the server serves them, or in a result record.

Real Trace writes the store it read into its document as the store was typed: `prove.store`,
and the `--store` of the command under `next`. The server serves that document (the where call
of a run and of a comparison) and puts it in the result record a preview shows, which says it
never holds a path on the machine. So the server gives Trace the store by its path from the
system's folder, where Trace runs, and takes the whole path of a store kept outside that
folder out of the document.

The frozen stand-in Trace prints one stored document whatever store it is given, so it cannot
show this. Here `trace_names_its_store.py` stands in front of it and names the store as real
Trace does; the last tests give the lines the server built to the real `poisson-trace` over a
real Prove store, and hold that it prints the store as typed.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from f0_support import Lab, q
from poisson_contract_tests import fixture as fixture_module
from poisson_contract_tests import wire
from test_f0_real_trace_scenario import TOOLS, real_store

HERE = Path(__file__).resolve().parent
SWAP = "cs-agents-compare-12"


def names_its_store(lab: Lab) -> None:
    command = lab.tools.bin / "poisson-trace"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "trace_names_its_store.py"}" "$@"\n', encoding="utf-8")
    command.chmod(0o755)


def store_in_the_folder(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put the system's store where Prove keeps it by default: `prove-runs` in the system's folder."""
    inside = lab.folder / "prove-runs"
    shutil.move(str(lab.tools.store), str(inside))
    monkeypatch.delenv("POISSON_PROVE_STORE")
    return inside


def machine_paths(lab: Lab, tmp: Path, *more: Path) -> list[str]:
    """Every path of this machine a served document could give away: the home folder, the
    system's folder, the store, the lab's home, and the folder all of them are under."""
    found = []
    for path in (Path.home(), tmp, lab.folder, lab.home, lab.tools.store, lab.tools.folder, *more):
        found += [str(path), os.path.realpath(path)]
    return sorted(set(found), key=len)


def held(raw: str | bytes, paths: list[str]) -> list[str]:
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    return [path for path in paths if path in text]


def served(lab: Lab) -> dict[str, Any]:
    """The where call of a run and of a comparison, and the preview of a comparison, of the
    baseline and of a run: each reply."""
    calls = {"a run's where": f"/runs/{q(lab.captured)}/where",
             "a comparison's where": f"/comparisons/{SWAP}/where?max_mde_hr=0.8",
             "a comparison's preview": f"/results/{SWAP}/preview",
             "the baseline's preview": f"/results/{q(lab.fx.baseline['name'])}/preview",
             "a run's preview": f"/results/{q(lab.captured)}/preview"}
    return {what: lab.api.get(path).must_be(200) for what, path in calls.items()}


def trace_documents(body: Any) -> list[dict[str, Any]]:
    """Every document of Trace's in a reply: a run's `where`, each side's, `compare`, and a
    record's `runs[].where`."""
    found = [body.get("where"), body.get("compare")]
    found += [(body.get(side) or {}).get("where") for side in ("before", "after")]
    found += [run.get("where") for run in body.get("runs") or []]
    return [d for d in found if isinstance(d, dict)]


def test_with_the_store_in_the_systems_folder_no_reply_holds_a_path_of_the_machine(lab: Lab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    names_its_store(lab)
    store = store_in_the_folder(lab, monkeypatch)
    paths = machine_paths(lab, tmp_path, store)
    documents = 0
    for what, reply in served(lab).items():
        assert held(reply.raw, paths) == [], f"{what} holds a path of this machine"
        for document in trace_documents(reply.json):
            documents += 1
            assert document["prove"]["store"] == "prove-runs", f"{what}: Trace's document names the store {document['prove']['store']!r}"
            assert "--store prove-runs" in document["next"]
        if "ran" in reply.json:
            assert "--store prove-runs" in reply.json["ran"], f"{what}: the line that was run is {reply.json['ran']!r}"
    assert documents >= 5, "Trace's document was read in fewer replies than it is served in"
    ran = [r for r in lab.tools.records() if r["tool"] == "poisson-trace"]
    assert ran, "Trace was not run"
    for record in ran:
        argv = record["argv"]
        assert argv[argv.index("--store") + 1] == "prove-runs", f"Trace was given the store as {argv[argv.index('--store') + 1]!r}"
        assert os.path.realpath(record["cwd"]) == os.path.realpath(lab.folder), "Trace was not run in the system's folder"


def test_with_the_store_kept_outside_the_folder_trace_documents_name_it_by_its_folders_name(lab: Lab, tmp_path: Path) -> None:
    """The loader keeps the store outside the system's folder, as a system registered by the
    pull request check keeps it under the lab's home. Trace can only be given that store whole;
    the document served names the store folder alone. The line under `ran` is the server's own,
    and names the store so that it runs as printed."""
    names_its_store(lab)
    paths = machine_paths(lab, tmp_path)
    documents = 0
    for what, reply in served(lab).items():
        body = reply.json
        ran = body.get("ran")
        text = reply.raw.decode("utf-8")
        if ran is not None:
            assert text.count(json.dumps(ran)) == 1
            text = text.replace(json.dumps(ran), '""')
        assert held(text, paths) == [], f"{what} holds a path of this machine outside the line that was run"
        for document in trace_documents(body):
            documents += 1
            assert document["prove"]["store"] == lab.tools.store.name
            assert f"--store {lab.tools.store.name}" in document["next"]
        if ran is not None:
            assert str(lab.tools.store) in ran
    assert documents >= 5


def test_a_number_in_trace_document_keeps_the_characters_trace_wrote(lab: Lab) -> None:
    """Taking a path out of the document changes nothing else of it: every key is in its place
    and every number is served with the characters the tool printed."""
    names_its_store(lab)
    reply = lab.api.get(f"/runs/{q(lab.captured)}/where").must_be(200)
    printed = wire.loads_exact((fixture_module.SOURCE / "trace" / "where" / f"{lab.captured}.json").read_text(encoding="utf-8"))
    served_document = reply.exact["where"]
    assert served_document["prove"]["store"] == lab.tools.store.name
    printed["prove"]["store"], printed["next"] = served_document["prove"]["store"], served_document["next"]
    assert wire.same_document(served_document, printed)


# ---------------------------------------------------------------- the real Trace


@pytest.fixture(scope="module")
def real(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """The fixture's captured runs in a real Prove store at `prove-runs` in a folder, and a way
    to run the real Trace in that folder."""
    real_store()
    sys.path.insert(0, str(TOOLS))
    try:
        import build_trace
    finally:
        sys.path.pop(0)
    folder = tmp_path_factory.mktemp("real-trace-paths").resolve()
    build_trace.write_store(folder / "prove-runs", fixture_module.SOURCE)

    def run(words: list[str]) -> subprocess.CompletedProcess[str]:
        env = {k: v for k, v in os.environ.items() if k not in ("COLUMNS", "LINES")}
        return subprocess.run([sys.executable, "-m", "poisson_trace", *words], cwd=folder, env=env, capture_output=True,
                              text=True, encoding="utf-8", check=False)

    run.folder = folder  # type: ignore[attr-defined]
    return run


def test_the_lines_the_server_builds_give_the_real_trace_no_path_of_the_machine_to_print(lab: Lab, real: Any, tmp_path: Path,
                                                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """Each `where` and `compare` line the server builds for a system whose store is in its
    folder, run as built by the real tool in a folder that holds a real store at the same
    place: the document it prints names `prove-runs` and holds no path of the machine."""
    store_in_the_folder(lab, monkeypatch)
    served(lab)
    lines = [c for c in lab.ran("poisson-trace") if c[0] in ("where", "compare")]
    assert {c[0] for c in lines} == {"where", "compare"}
    paths = [str(real.folder), os.path.realpath(real.folder), str(Path.home()), os.path.realpath(Path.home())]
    for line in lines:
        done = real(line)
        assert done.returncode == 0, f"poisson-trace {' '.join(line)} exited {done.returncode}: {done.stderr}"
        document = json.loads(done.stdout)
        assert document["prove"]["store"] == "prove-runs"
        assert held(done.stdout, paths) == [], f"poisson-trace {line[0]} printed a path of this machine"


def test_the_real_trace_prints_the_store_as_it_was_typed(real: Any) -> None:
    """Why the server names the store from the system's folder: given a whole path, real Trace
    prints it, in `prove.store` and under `next`."""
    whole = str(real.folder / "prove-runs")
    done = real(["where", "prove-run-base-1", "--event", "wrong_refund", "--event", "escalated", "--json", "--by", "step", "--store", whole])
    assert done.returncode == 0, done.stderr
    document = json.loads(done.stdout)
    assert document["prove"]["store"] == whole
