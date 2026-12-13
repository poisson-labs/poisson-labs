"""The read's `keys` names keys, never the variable a model's name is read from.

An OpenAI Agents SDK app reads its model's name from `OPENAI_DEFAULT_MODEL`, which a run sets to
the setup's `[model] requested`. It is read from the environment like a key, and it is not one:
a person has nothing secret to supply for it. The names in `keys` are the ones a run needs a
key for.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f9_desk as desk
import f9_support as s


@pytest.mark.parametrize("env_form", sorted(desk.ENV_FORMS))
def test_f9_keys_do_not_list_the_variable_the_models_name_is_read_from(tmp_path: Path, env_form: str) -> None:
    """The desk's agents read their model's name from the variable, in each form the read
    takes. The provider's key is listed; the model's variable is not."""
    repo = desk.desk(tmp_path / desk.SYSTEM, env_form=env_form)
    (agents,) = repo.folder.rglob("courier/agents.py")
    assert desk.MODEL_VARIABLE in agents.read_text(encoding="utf-8"), "the desk no longer reads its model from the variable"
    keys = s.propose(repo.folder)["keys"]
    assert "OPENAI_API_KEY" in keys, keys
    assert desk.MODEL_VARIABLE not in keys, f"keys lists a model's name as a key: {keys}"


def test_f9_keys_do_not_list_the_models_variable_from_a_dot_env_file(tmp_path: Path) -> None:
    """A `.env` that sets the model's variable beside a key gives the key's name alone."""
    repo = desk.desk(tmp_path / desk.SYSTEM)
    repo.write(".env", f"{desk.MODEL_VARIABLE}=gpt-4.1\nDESK_LEDGER_TOKEN=F9-ENV-VALUE-desk-41\n")
    proposal = s.propose(repo.folder)
    assert "DESK_LEDGER_TOKEN" in proposal["keys"], proposal["keys"]
    assert desk.MODEL_VARIABLE not in proposal["keys"], f"keys lists a model's name as a key: {proposal['keys']}"
