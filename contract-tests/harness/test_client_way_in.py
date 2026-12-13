"""The client's way in: the interface's own checks, the folder of the
client's layout, and the planted checks of `proofs_way_in.py`.

The loader checks run in subprocesses against the throwaway backend's own way in, eight at a time,
once for the whole module.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import pytest

import proof_full
import proofs_way_in
from poisson_contract_tests import client_folder, loader
from poisson_contract_tests.wire import PROJECT_NAME

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "src"
CHECKS = "poisson_contract_tests.loader_checks"


def run_checks(plant: str = "", only: str = "", way_in: str | None = "proof_full:client_way_in") -> tuple[dict[str, int], str]:
    """Run the loader checks and give (how many passed, failed, errored and were skipped; the report)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PCT_") and not k.startswith("POISSON_CONTRACT_")}
    env.update(PYTHONPATH=os.pathsep.join([str(SRC), str(HERE)]), PCT_PLANT=plant)
    args = [sys.executable, "-m", "pytest", "--pyargs", CHECKS, "-p", "no:cacheprovider", "-p", "no:randomly", "-o", "addopts=",
            "--rootdir", str(SRC), "-c", os.devnull, "-q", "-rs"]
    args += [f"--contract-client-loader={way_in}"] if way_in else []
    args += ["-k", only] if only else []
    done = subprocess.run(args, capture_output=True, text=True, env=env, cwd=HERE, timeout=600)
    text = done.stdout + done.stderr
    summary = text.strip().splitlines()[-1] if text.strip() else ""
    return {word: int(m.group(1)) if (m := re.search(rf"(\d+) {word}", summary)) else 0
            for word in ("passed", "failed", "error", "skipped")}, text


@pytest.fixture(scope="module")
def answers() -> dict:
    rows = [("", "")] + [(plant, check) for plant, check, _ in proofs_way_in.PROOFS]
    with ThreadPoolExecutor(8) as pool:
        return dict(zip(rows, pool.map(lambda row: run_checks(*row), rows)))


# ---------------------------------------------------------------- the checks, and their planted checks

def test_the_throwaway_backends_way_in_passes_every_loader_check(answers):
    counts, text = answers[("", "")]
    assert counts == {"passed": len(proofs_way_in.CHECKS), "failed": 0, "error": 0, "skipped": 0}, text[-3000:]
    for name in proofs_way_in.CHECKS:
        assert f"def {name}(" in (SRC / "poisson_contract_tests" / "loader_checks" / "test_client_way_in.py").read_text()


def test_every_loader_check_has_a_plant_and_every_plant_is_named_once():
    plants = [plant for plant, _, _ in proofs_way_in.PROOFS]
    assert len(plants) == len(set(plants)) and all(what for _, _, what in proofs_way_in.PROOFS)
    assert {check for _, check, _ in proofs_way_in.PROOFS} == set(proofs_way_in.CHECKS)
    source = (HERE / "proof_full.py").read_text()
    for plant in plants:
        assert f'planted("{plant}")' in source, f"the throwaway backend has no plant {plant}"


@pytest.mark.parametrize("plant, check, what", proofs_way_in.PROOFS, ids=[p[0] for p in proofs_way_in.PROOFS])
def test_the_loader_check_fails_the_planted_way_in(plant, check, what, answers):
    counts, text = answers[(plant, check)]
    assert counts["failed"] + counts["error"] == 1 and counts["passed"] == 0, f"{check} with {plant} ({what}): {counts}\n{text[-2500:]}"


def test_a_loader_check_with_no_way_in_is_an_error_not_a_pass():
    counts, text = run_checks(only=proofs_way_in.HANDS, way_in=None)
    assert counts["error"] == 1 and counts["passed"] == 0 and "--contract-client-loader" in text


def test_the_loader_checks_are_not_contract_tests():
    """They are in no group and no catalogue row, and the shared tests' own collection never takes them in."""
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(SRC), str(HERE)])}
    done = subprocess.run([sys.executable, "-m", "pytest", "--pyargs", "poisson_contract_tests.tests", "-p", "no:cacheprovider",
                           "-o", "addopts=", "--rootdir", str(SRC), "-c", os.devnull, "--collect-only", "-q"],
                          capture_output=True, text=True, env=env, cwd=HERE)
    assert "test_client_way_in" not in done.stdout and "loader_checks" not in done.stdout


# ---------------------------------------------------------------- the interface

class _Five:
    address, token, limits = "http://127.0.0.1:1/api/v1", "t", {"tenants": 1, "tokens": 1}

    def restart(self): ...
    def advance(self, seconds): ...
    def close(self): ...


def test_a_backend_of_the_clients_way_in_has_the_five_plant_and_close():
    with pytest.raises(TypeError, match="plant"):
        loader.check_client_backend(_Five())

    class Whole(_Five):
        limits = {"tenants": 1, "tokens": 1, "projects": 1}  # the client's tests ask only that both words are there

        def plant(self, *, gateway_run, cost_usd, seconds_ago=0): ...

    loader.check_client_backend(Whole())
    loader.check_backend(_Five())  # the package's own way in is as it was: no `plant` is asked of it


def test_the_way_in_is_resolved_as_a_function_and_never_called():
    sys.path.insert(0, str(HERE))
    try:
        assert loader.resolve_function("proof_full:client_way_in") is proof_full.client_way_in
        with pytest.raises(ValueError):
            loader.resolve_function("proof_full")
        with pytest.raises(TypeError):
            loader.resolve_function("proof_full:IMPLEMENTED")
    finally:
        sys.path.remove(str(HERE))


def test_the_loader_interface_only_gained_names():
    """Additions only: every earlier name of the interface is still there, with `start` as it was."""
    for name in ("KINDS", "GROUPS_FOR", "Backend", "Observed", "Loader", "need", "resolve", "check_loader", "check_backend"):
        assert hasattr(loader, name), name
    for name in ("CLIENT_FILES", "CLIENT_CLOCK", "ClientBackend", "ClientLoad", "resolve_function", "check_client_backend"):
        assert hasattr(loader, name), name
    assert loader.Loader.start.__code__.co_varnames[:4] == ("self", "fixture", "work", "environ")
    assert not hasattr(loader.Backend, "plant")


# ---------------------------------------------------------------- the folder of the client's layout

def test_the_clients_folder_holds_the_eight_files_and_its_knobs_make_other_folders(tmp_path):
    plain = client_folder.ClientFolder(client_folder.build(tmp_path / "plain"))
    assert sorted(p.relative_to(plain.folder).as_posix() for p in plain.folder.rglob("*") if p.is_file()) == sorted(loader.CLIENT_FILES)
    assert (plain.cap("tenant"), plain.cap("sweep_cap"), plain.cap("change")) == (Decimal("500.00"), Decimal("200.00"), Decimal("23.00"))
    assert plain.project == plain.settings["project"] == "cs-agents" and PROJECT_NAME.match(plain.project)
    assert plain.ledger_total() == Decimal("4.00") and plain.tenant_left() == Decimal("196.00") and plain.lease_hours == 12
    assert plain.alerts == ["change"] and len(plain.clones) == 2 and len(plain.settings) == 23
    assert all(set(line) == {"ts", "run", "model", "cost_usd"} for line in plain.ledger)
    other = client_folder.ClientFolder(client_folder.build(
        tmp_path / "other", change_cap=None, tenant_cap="5.00", sweep_cap=None, lease_hours=1, alerts=(),
        ledger=(("cs-agents-compare-4", "0.50"),), project="cs-returns"))
    assert (other.cap("tenant"), other.cap("sweep_cap"), other.cap("change")) == (Decimal("5.00"), None, None)
    assert other.project == other.settings["project"] == "cs-returns" and other.lease_hours == other.settings["lease_hours"] == 1
    assert other.alerts == [] and other.tenant_left() == Decimal("0.50") and len(other.ledger) == 3
    assert all(str(other.now.year) + "-11-" in line["ts"] for line in other.ledger), "a line is outside the clock's month"
    with pytest.raises(AssertionError, match="lacks"):
        client_folder.ClientFolder(tmp_path)
