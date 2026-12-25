"""The shared client tests of signing in and sending (`poisson_contract_tests`, KT17 to KT30), run on the
lab's own command, chat and coding agent's server through `f3_clients`."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from f3_support import HERE
from poisson_contract_tests import catalogue

ROWS = [one for one in catalogue.ENTRIES if one.group == "K" and one.holds.startswith("(1.3)")]
CLIENTS = {"KT30": ("mcp",)}


@pytest.mark.parametrize("row,client", [(row.id, client) for row in ROWS for client in CLIENTS.get(row.id, ("cli", "chat"))])
def test_the_labs_clients_do_what_the_shared_tests_hold(row: str, client: str, tmp_path: Path) -> None:
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "pytest", "--pyargs", "poisson_contract_tests.tests", "-q", "--no-header", "--tb=short", "-p", "no:cacheprovider",
         "-o", "addopts=", "-c", os.devnull, "--rootdir", str(tmp_path), f"--basetemp={tmp_path / 'shared'}", "--contract-groups=K",
         f"--contract-client=f3_clients:{client}", "-k", f"test_{row}_"],
        capture_output=True, text=True, cwd=tmp_path, timeout=600,
        env={**os.environ, "PYTHONPATH": os.pathsep.join([str(HERE), os.environ.get("PYTHONPATH", "")]), "PYTEST_ADDOPTS": ""})
    assert done.returncode == 0 and " passed" in done.stdout and "skipped" not in done.stdout, done.stdout[-6000:] + done.stderr[-2000:]
