"""A fixed reply, or a status, that the code keeps in a name at the top of the file.

`HAND_OVER = "..."` with `return HAND_OVER` gives the same proposal as the text in place. A name
bound twice, added to, given a value by a function, or put together as the code runs is not guessed.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import f9_support as s
from test_f9_model_default import lay

HEAD = "from openai import OpenAI\n\nclient = OpenAI()\n"
CALL = '    reply = client.chat.completions.create(model="gpt-4.1", messages=[{"role": "user", "content": message}])\n'
WORDS = "I could not finish that."
BODIES = {
    "a reply": "    if reply.choices:\n        return reply.choices[0].message.content\n    return @R@\n",
    "two replies": '    if not reply.choices:\n        return "Sorry, something went wrong."\n    return @R@\n',
    "a status": '    if reply.choices:\n        return {"status": "resolved"}\n    return {"status": @R@, "text": "no"}\n',
}
BOUND = {"plain": f'GAVE_UP = "{WORDS}"\n', "with a type": f'from typing import Final\n\nGAVE_UP: Final = "{WORDS}"\n',
         "over two lines": 'GAVE_UP = (\n    "I could not "\n    "finish that."\n)\n'}
NOT_ONE_TEXT = {
    "bound twice": f'GAVE_UP = "{WORDS}"\nGAVE_UP = "Ask a person."\n',
    "bound again in an if": f'import os\n\nGAVE_UP = "{WORDS}"\nif os.getenv("SHORT"):\n    GAVE_UP = "No."\n',
    "added to": f'GAVE_UP = "{WORDS}"\nGAVE_UP += " Sorry."\n',
    "given a value by a function": f'GAVE_UP = "{WORDS}"\n\n\ndef say(words):\n    global GAVE_UP\n    GAVE_UP = words\n',
    "a loop's name": f'for GAVE_UP in ("{WORDS}",):\n    pass\n',
    "put together": f'NAME = "Ada"\nGAVE_UP = f"{{NAME}}: {WORDS}"\n',
    "read from the machine": f'import os\n\nGAVE_UP = os.getenv("GAVE_UP", "{WORDS}")\n',
    "imported": "from words import GAVE_UP\n",
}


def text(bound: str, body: str, reply: str = "GAVE_UP", inside: str = "") -> str:
    return f"{HEAD}{bound}\n\ndef answer(message):\n{inside}{CALL}{BODIES[body].replace('@R@', reply)}"


def read(folder: Path, agent: str) -> dict:
    return s.propose(lay(folder / "desk", agent).folder)


def outcomes(proposal: dict) -> tuple:
    block = s.block(proposal, "outcomes")
    return re.sub(r":\d+", "", str(block)), re.sub(r"\.py:\d+", ".py", proposal["text"])


@pytest.mark.parametrize("bound", BOUND)
@pytest.mark.parametrize("body", BODIES)
def test_the_name_gives_what_the_text_in_place_gives(tmp_path: Path, body: str, bound: str) -> None:
    named, placed = read(tmp_path / "a", text(BOUND[bound], body)), read(tmp_path / "b", text(BOUND[bound], body, f'"{WORDS}"'))
    assert WORDS in [one["value"] for one in s.block(named, "outcomes")["findings"]]
    assert outcomes(named) == outcomes(placed)


@pytest.mark.parametrize("bound", NOT_ONE_TEXT)
@pytest.mark.parametrize("body", BODIES)
def test_a_name_of_more_than_one_text_is_not_guessed(tmp_path: Path, body: str, bound: str) -> None:
    proposal = read(tmp_path, text(NOT_ONE_TEXT[bound], body))
    said = [one["value"] for one in s.block(proposal, "outcomes")["findings"]]
    assert WORDS not in said and "No." not in said and "Ask a person." not in said, said


@pytest.mark.parametrize("inside", ["    GAVE_UP = message\n", "    from words import GAVE_UP\n"])
def test_a_name_of_the_functions_own_is_not_the_files(tmp_path: Path, inside: str) -> None:
    proposal = read(tmp_path, text(BOUND["plain"], "a reply", inside=inside))
    assert WORDS not in [one["value"] for one in s.block(proposal, "outcomes")["findings"]]


@pytest.mark.parametrize("command", ["init", "look"])
def test_the_screen_shows_the_reply(served, tmp_path: Path, command: str) -> None:
    lab = served()
    repo = lay(tmp_path / "desk", text(BOUND["plain"], "a reply"))
    line = ["init", "--dir", str(repo.folder)] if command == "init" else ["look", str(repo.folder)]
    said = s.plain(s.poisson(*line, env=lab.environ(), cwd=repo.folder).stdout)
    assert command == "look" or WORDS in " ".join(said.split()), said
    assert "a status the entry returns as text" not in " ".join(said.split()), said
