"""A pin's check is started with one environment, whichever way it is run: no key, and nothing
that puts the folder it checks on the import path.

There are two ways in. `poisson pin verify` and `POST /pins/{pin}/verify` start a Python that
calls `check` in the folder (`check_environment`), and a developer's own test calls `check`,
which starts the Python the conversation runs in (`_child_environ`). Both drop every variable
shaped like a key, every variable the folder's `poisson.toml` names for a host, the model client
or the cloud, and every `PYTHONPATH` entry that is the folder or inside it, however the entry
reaches it. Other absolute entries are kept.
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

SETUP = """[system]
name = "cs-agents"

[[hosts]]
name = "crm"
url = "https://crm.example.com"
env = "CRM_AUTH"
"""


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "poisson.toml").write_text(SETUP, encoding="utf-8")
    elsewhere = tmp_path / "site-extra"
    elsewhere.mkdir()
    link = tmp_path / "repo-link"
    link.symlink_to(repo, target_is_directory=True)
    path = [str(repo), str(repo / "src"), str(link), str(elsewhere), ".", "relative/dir"]
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(path))
    monkeypatch.setenv("CRM_AUTH", "planted-crm-credential")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-PLANTED-0000")
    monkeypatch.setenv("SRP_PLAIN", "kept")
    return {"repo": repo, "elsewhere": elsewhere}


def held(env: dict[str, str], found: dict[str, Any]) -> None:
    assert "CRM_AUTH" not in env, "a variable the setup names for a host reached the check"
    assert "OPENAI_API_KEY" not in env
    assert env.get("SRP_PLAIN") == "kept"
    entries = [entry for entry in env.get("PYTHONPATH", "").split(os.pathsep) if entry]
    assert entries == [str(found["elsewhere"])], f"PYTHONPATH reaching the check: {entries}"


def test_the_servers_check_drops_the_setups_variables_and_the_folder_from_the_import_path(folder: dict[str, Any]) -> None:
    pinjob = importlib.import_module("poisson_labs.server._pinjob")
    held(pinjob.check_environment(folder["repo"]), folder)


def test_check_called_from_a_developers_test_drops_the_same(folder: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    check = importlib.import_module("poisson_labs.pinned._check")
    monkeypatch.chdir(folder["repo"])
    env = check._child_environ(SimpleNamespace(environ={}), folder["repo"] / "poisson.toml")
    held(env, folder)


def test_both_ways_in_give_one_environment(folder: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pinjob = importlib.import_module("poisson_labs.server._pinjob")
    check = importlib.import_module("poisson_labs.pinned._check")
    monkeypatch.chdir(folder["repo"])
    server = pinjob.check_environment(folder["repo"])
    child = check._child_environ(SimpleNamespace(environ={}), folder["repo"] / "poisson.toml")
    child.pop(check.SETUP_VARIABLE, None)
    assert child == server


def test_the_code_before_is_checked_without_the_folder_on_the_import_path(folder: dict[str, Any], tmp_path: Path) -> None:
    """The code before is checked in an export outside the folder. Its check drops the entries
    that are the folder, or inside it, as well as the export's own."""
    pinjob = importlib.import_module("poisson_labs.server._pinjob")
    export = tmp_path / "jobs" / "pin-1" / "export"
    export.mkdir(parents=True)
    held(pinjob.check_environment(export, folder["repo"]), folder)


MODEL_KEY_SETUP = """[system]
name = "cs-agents"

[model]
client = "openai"
key_env = "MODEL_AUTH"

[[hosts]]
name = "openai"
url = "https://api.openai.com"
env = "OPENAI_AUTH"
"""


def test_every_variable_the_setup_names_for_a_models_key_is_dropped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A file with a provider's `[[hosts]]` row and an older `[model] key_env` names two
    variables a model's key may be read from: both are dropped, whatever their names."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "poisson.toml").write_text(MODEL_KEY_SETUP, encoding="utf-8")
    monkeypatch.setenv("MODEL_AUTH", "planted-model-credential")
    monkeypatch.setenv("OPENAI_AUTH", "planted-host-credential")
    check = importlib.import_module("poisson_labs.pinned._check")
    env = check.check_environ(repo)
    assert "MODEL_AUTH" not in env and "OPENAI_AUTH" not in env, sorted(n for n in env if n.endswith("_AUTH"))

