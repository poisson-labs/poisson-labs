"""The recorder reads the entry the way the setup does, before it lets a plan be made.

Some clients only the read of the entry can tell about: an agent on a model object that makes its
own calls (LiteLLM's, or a class of the repo's own) never reads the provider's variable, and nothing
in the folder looks like a client on a fixed address. The recorder asks that read itself.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_model_default import lay

from poisson_labs.tape import _seam

APP = '''from agents import Agent, Runner
from agents.extensions.models.litellm_model import LitellmModel

desk = Agent(name="desk", model=LitellmModel(model="gpt-4.1"))


def answer(message):
    Runner.run_sync(desk, message)
    return {"status": "resolved"}
'''
SECOND = '''

plain = Agent(name="plain", model="gpt-4.1")


def reply(message):
    Runner.run_sync(plain, message)
    return {"status": "resolved"}
'''


@pytest.mark.parametrize("text", [APP, APP + SECOND], ids=["one entry", "one of two entries"])
def test_an_agent_on_a_model_object_is_held_back(tmp_path: Path, text: str) -> None:
    repo = lay(tmp_path / "desk", text)
    line = f"desk.py:{repos.line_of(text, 'LitellmModel(')}"
    assert _seam._looked(repo.folder) == [], "the recorder's own look sees it too: the test holds nothing of the read"
    assert s.propose(repo.folder)["recordable"]["value"] is False
    held = _seam.unrecordable(repo.folder)
    assert held == {"why": "fixed_address", "cite": line, "variable": "OPENAI_BASE_URL"}
    assert _seam.Recorder().can_record(repo.folder) == (False, "cannot_record")
