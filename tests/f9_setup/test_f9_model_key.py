"""The variable the agent's key is read from, for a client that is a framework.

A setup's `[model] client` may name a framework (`openai_agents`), and a framework's client
talks to a provider's host: the `[[hosts]]` row is named for the provider (`openai`), not for
the framework. The key's variable is that row's `env`. A client that is no framework is named
for its host, and its row is the one named like it.

The server reads that variable for its default list of the keys a system needs, so a system
whose client is a framework must show its key there as any other does.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f9_desk as desk
import f9_repos as repos
import f9_support as s

SETUPS = "poisson_labs.server._setup"
#: A variable no other system of the fixture names, so the list can only hold it for this one.
OWN = "PARCEL_DESK_MODEL_KEY"


def _file(tmp_path: Path, kind: str) -> tuple[Any, str]:
    repo = desk.desk(tmp_path / desk.SYSTEM) if kind == "desk" else repos.BUILDERS[kind](tmp_path / repos.SYSTEM)
    return repo, s.accepted_text(s.propose(repo.folder))


@pytest.mark.parametrize("kind, client, variable", [("agents", "openai_agents", "OPENAI_API_KEY"), ("desk", "openai_agents", "OPENAI_API_KEY"),
                                                    ("chat", "openai", "OPENAI_API_KEY"), ("anthropic", "anthropic", "ANTHROPIC_API_KEY")])
def test_the_keys_variable_is_the_host_row_of_the_clients_provider(tmp_path: Path, kind: str, client: str, variable: str) -> None:
    _, text = _file(tmp_path, kind)
    held = s.toml(text)
    assert held["model"]["client"] == client
    assert [row["env"] for row in held["hosts"]] == [variable], held["hosts"]
    assert s.lab(SETUPS).Setup(text.encode("utf-8")).model_key == variable


def test_a_frameworks_key_is_read_from_its_providers_row_whatever_the_variable_is_called(tmp_path: Path) -> None:
    """The row's own `env` is what is read: not a name made from the client's, and not another
    row's."""
    _, text = _file(tmp_path, "desk")
    assert text.count('env = "OPENAI_API_KEY"') == 1
    text = text.replace('env = "OPENAI_API_KEY"', f'env = "{OWN}"')
    text += '\n[[hosts]]\nname = "orders"\nurl = "https://orders.example.invalid"\nenv = "ORDERS_TOKEN"\nlocation = "header"\n' \
            'field = "x-token"\nformat = "{key}"\n'
    assert s.lab(SETUPS).Setup(text.encode("utf-8")).model_key == OWN


def test_a_client_with_no_host_row_of_its_provider_has_no_key_variable(tmp_path: Path) -> None:
    _, text = _file(tmp_path, "desk")
    text = text.replace('name = "openai"', 'name = "elsewhere"')
    assert s.lab(SETUPS).Setup(text.encode("utf-8")).model_key is None


def test_the_default_key_list_names_the_key_of_a_system_whose_client_is_a_framework(served, tmp_path: Path, monkeypatch: Any) -> None:
    """The server's list of keys names the variable of the framework's provider's row, says
    whether it was found, and never holds a value."""
    lab = served()
    repo, text = _file(tmp_path, "desk")
    name = lab.register(repo.folder)["name"]
    monkeypatch.delenv(OWN, raising=False)
    lab.accept(name, text.replace('env = "OPENAI_API_KEY"', f'env = "{OWN}"')).must_be(200)
    keys = {key["name"]: key for key in lab.api.get("/keys").must_be(200).json["keys"]}
    assert OWN in keys, sorted(keys)
    assert keys[OWN]["needed_for"] == "model" and keys[OWN]["where"] != "shell", keys[OWN]
    monkeypatch.setenv(OWN, "a-made-up-value-of-the-desk-key")
    again = lab.api.get("/keys").must_be(200)
    found = {key["name"]: key for key in again.json["keys"]}[OWN]
    assert found["found"] is True and found["where"] == "shell", found
    assert "a-made-up-value-of-the-desk-key" not in again.text
