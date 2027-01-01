"""A folder named `env` or `venv` is looked at like any other, unless it is an environment.

An environment is told by what is in it: Python's own mark (`pyvenv.cfg`), conda's folder, or the
files that turn one on. Its packages are nobody's agent and are passed over, as they were.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f11_clients as c

pytestmark = pytest.mark.unit

TEXT = c.HEAD + "proxy = OpenAI(base_url=@A@)  # HERE\n"


@pytest.mark.parametrize("address", c.ADDRESSES)
@pytest.mark.parametrize("folder", ["env", "venv", "tools/env", "tools/venv"])
def test_a_folder_of_the_repos_own_is_looked_at(tmp_path: Path, folder: str, address: str) -> None:
    c.check(tmp_path, {f"{folder}/proxy.py": TEXT}, address)


@pytest.mark.parametrize("mark", ["pyvenv.cfg", "conda-meta/history", "bin/activate", "bin/python", "Scripts/activate", "Scripts/python.exe"])
@pytest.mark.parametrize("folder", ["env", "venv", "tools/venv"])
def test_an_environment_is_passed_over(tmp_path: Path, folder: str, mark: str) -> None:
    laid, _ = c.lay(tmp_path, {f"{folder}/lib/python3.11/proxy.py": TEXT, f"{folder}/{mark}": ""}, address=f'"{c.LOCAL}"')
    assert c.said(laid) is None


@pytest.mark.parametrize("folder", ["env/lib/site-packages", "node_modules/a", ".tools"])
def test_packages_and_hidden_folders_are_passed_over(tmp_path: Path, folder: str) -> None:
    laid, _ = c.lay(tmp_path, {f"{folder}/proxy.py": TEXT}, address=f'"{c.LOCAL}"')
    assert c.said(laid) is None
