"""An agent that makes its model client inside the function that calls it.

It is read like one whose client is at the top of the file: the same entry, model, tools and
setup file, with the line the client is made at. The rule on where a client takes its address from
is the same rule, so a run is held back wherever it was. Where the client is made in a way the
read does not follow, `poisson init` names the line of the call and what to change, and the change
it names gives an entry.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_address_read import ADDRESSES
from test_f9_model_default import lay

from poisson_labs.tape import _seam

CALLS = {
    "openai": ("OpenAI", "OPENAI_BASE_URL", 'chat.completions.create(model="gpt-4.1", messages=[{"role": "user", "content": message}])'),
    "anthropic": ("Anthropic", "ANTHROPIC_BASE_URL",
                  'messages.create(model="claude-sonnet-4-5", max_tokens=9, messages=[{"role": "user", "content": message}])'),
}
TOP = '''import os

from @MODULE@ import @CLASS@

client = @CLASS@()


def answer(message):
    client.@CALL@
    return {"status": "resolved"}
'''
#: Each way a function makes its own client: the file, `@CLASS@` the client's class.
MADE = {
    "bound to a name": '''import os

from @MODULE@ import @CLASS@


def answer(message):
    client = @CLASS@()
    client.@CALL@
    return {"status": "resolved"}
''',
    "bound with a type": '''import os

from @MODULE@ import @CLASS@


def answer(message: str) -> dict:
    client: @CLASS@ = @CLASS@()
    client.@CALL@
    return {"status": "resolved"}
''',
    "opened by a with": '''import os

from @MODULE@ import @CLASS@


def answer(message):
    with @CLASS@() as client:
        client.@CALL@
    return {"status": "resolved"}
''',
    "opened by an async with": '''import os

from @MODULE@ import Async@CLASS@


async def answer(message):
    async with Async@CLASS@() as client:
        await client.@CALL@
    return {"status": "resolved"}
''',
    "called where it is made": '''import os

from @MODULE@ import @CLASS@


def answer(message):
    @CLASS@().@CALL@
    return {"status": "resolved"}
''',
    "bound in a condition": '''import os

from @MODULE@ import @CLASS@


def answer(message):
    if (client := @CLASS@()) is not None:
        client.@CALL@
    return {"status": "resolved"}
''',
    "made in either branch": '''import os

from @MODULE@ import @CLASS@


def answer(message):
    if len(message) > 9:
        client = @CLASS@(timeout=60)
    else:
        client = @CLASS@()
    client.@CALL@
    return {"status": "resolved"}
''',
    "its class imported there": '''import os


def answer(message):
    from @MODULE@ import @CLASS@

    client = @CLASS@()
    client.@CALL@
    return {"status": "resolved"}
''',
    "its package imported there": '''import os


def answer(message):
    import @MODULE@ as maker

    client = maker.@CLASS@()
    client.@CALL@
    return {"status": "resolved"}
''',
}


def text_of(template: str, kind: str) -> str:
    name, _, call = CALLS[kind]
    return template.replace("@MODULE@", kind).replace("@CLASS@", name).replace("@CALL@", call)


def advice(proposal: dict) -> str:
    """What is said of the entry that was not found, after what was looked for."""
    [said] = [one for one in s.block(proposal, "system")["not_found"] if one["what"] == "entry"]
    first, _, rest = said["looked_for"].partition("message calls")
    assert first and s.ROUTE in said["route"]
    return rest


def entries(proposal: dict) -> list[str]:
    return [one["value"] for one in s.block(proposal, "system")["findings"] if one["what"] == "entry"]


@pytest.mark.parametrize("how", MADE)
@pytest.mark.parametrize("kind", CALLS)
def test_it_is_read_like_one_at_the_top_of_the_file(tmp_path: Path, kind: str, how: str) -> None:
    text = text_of(MADE[how], kind)
    proposal = s.propose(lay(tmp_path / "a" / "desk", text).folder)
    top = s.propose(lay(tmp_path / "b" / "desk", text_of(TOP, kind)).folder)
    assert entries(proposal) == ["desk:answer"]
    assert proposal["recordable"]["value"] is True
    # The two files are the same but for the lines they are cited at.
    assert re.sub(r"\.py:\d+", ".py", proposal["text"]) == re.sub(r"\.py:\d+", ".py", top["text"])
    [made] = [one for one in s.block(proposal, "system")["findings"] if one["what"] == "client"]
    name = CALLS[kind][0]
    lines = [i for i, line in enumerate(text.splitlines(), 1) if f"{name}(" in line]
    assert made["cited"] == [f"desk.py:{lines[0]}"]


# ---- where the client takes its address from


@pytest.mark.parametrize("address", sorted(ADDRESSES))
@pytest.mark.parametrize("kind", CALLS)
def test_the_address_rule_gives_the_word_it_gives_at_the_top(tmp_path: Path, kind: str, address: str) -> None:
    """The same argument, in a client at the top and in one made in the function, with the names it
    reads bound at the file's top: the same word, at the same argument's line."""
    args, bound, imports, want = ADDRESSES[address]
    own, other = CALLS[kind][1], CALLS["anthropic" if kind == "openai" else "openai"][1]
    args, bound = args.replace("OWN", own).replace("OTHER", other), bound.replace("OWN", own)
    name = CALLS[kind][0]
    head = f"import os\n{imports}\n" if imports else "import os\n"
    text = text_of(MADE["bound to a name"], kind).replace("import os\n", head, 1).replace(f"client = {name}()", f"client = {name}(\n        {args})")
    text = text.replace("\n\n\ndef ", f"\n\n{bound}\n\n\ndef ", 1)
    repo = lay(tmp_path / "desk", text)
    recordable = s.propose(repo.folder)["recordable"]
    assert (recordable["value"], recordable.get("why")) == (want is None, want)
    held = _seam.unrecordable(repo.folder)
    if want is None:
        assert held is None
        return
    line = f"desk.py:{repos.line_of(text, '        ' + args)}"
    assert recordable["cited"][0] == line
    assert held is not None and (held["why"], held["cite"], held["variable"]) == (want, line, own)
    assert (line, want, own) in _seam._looked(repo.folder), "the recorder's own look says otherwise"


@pytest.mark.parametrize("bound, args", [
    ('url = os.environ.get("OPENAI_BASE_URL")', "base_url=url"), ('url = "http://127.0.0.1:8000/v1"', "base_url=url"),
    ('options = {"timeout": 60}', "**options")])
def test_an_address_the_function_binds_itself_is_not_one_a_run_is_known_to_give(tmp_path: Path, bound: str, args: str) -> None:
    text = text_of(MADE["bound to a name"], "openai").replace("    client = OpenAI()", f"    {bound}\n    client = OpenAI({args})")
    repo = lay(tmp_path / "desk", text)
    recordable, line = s.propose(repo.folder)["recordable"], f"desk.py:{repos.line_of(text, '    client = ')}"
    assert (recordable["value"], recordable["why"], recordable["cited"]) == (False, "unset_address", [line])
    assert _seam._looked(repo.folder) == [(line, "unset_address", "OPENAI_BASE_URL")]


def test_a_name_the_function_binds_is_not_read_from_the_files_top(tmp_path: Path) -> None:
    """The file binds `URL` to the run's own variable, and the function binds it to another address."""
    text = text_of(MADE["bound to a name"], "openai").replace("\n\n\ndef ", '\n\nURL = os.getenv("OPENAI_BASE_URL")\n\n\ndef ', 1) \
        .replace("    client = OpenAI()", '    URL = "http://127.0.0.1:8000/v1"\n    client = OpenAI(base_url=URL)')
    recordable = s.propose(lay(tmp_path / "desk", text).folder)["recordable"]
    assert (recordable["value"], recordable["why"]) == (False, "unset_address")


def test_a_client_made_in_two_branches_is_held_back_by_either(tmp_path: Path) -> None:
    text = text_of(MADE["made in either branch"], "openai").replace("OpenAI(timeout=60)", 'OpenAI(base_url="http://127.0.0.1:8000/v1")')
    recordable = s.propose(lay(tmp_path / "desk", text).folder)["recordable"]
    assert (recordable["value"], recordable["why"], recordable["cited"]) == (False, "fixed_address", [f"desk.py:{repos.line_of(text, 'base_url=')}"])


# ---- a client that is still not followed

CALL = CALLS["openai"][2]
#: Each file whose call is seen and whose client is not followed, because of where it is made.
PLACE = {
    "a function of the file's gives it": f'''from openai import OpenAI


def get_client():
    return OpenAI()


def answer(message):
    client = get_client()
    client.{CALL}
    return {{"status": "resolved"}}
''',
    "it is made at the first call": f'''from openai import OpenAI

client = None


def answer(message):
    global client
    if client is None:
        client = OpenAI()
    client.{CALL}
    return {{"status": "resolved"}}
''',
    "it may be given": f'''from openai import OpenAI


def answer(message, client=None):
    client = client or OpenAI()
    client.{CALL}
    return {{"status": "resolved"}}
''',
    "an object holds it": f'''from types import SimpleNamespace

from openai import OpenAI

held = SimpleNamespace(client=OpenAI())


def answer(message):
    held.client.{CALL}
    return {{"status": "resolved"}}
''',
    "the package's own is used": f'''import openai


def answer(message):
    openai.{CALL}
    return {{"status": "resolved"}}
''',
}
#: Each one that another call makes or wraps.
WRAPPED = {
    "wrapped at the top": f'''from openai import OpenAI
from watcher import watch

client = watch(OpenAI())


def answer(message):
    client.{CALL}
    return {{"status": "resolved"}}
''',
    "wrapped in the function": f'''from openai import OpenAI
from watcher import watch


def answer(message):
    client = watch(OpenAI())
    client.{CALL}
    return {{"status": "resolved"}}
''',
    "made at the top by a function": f'''from openai import OpenAI


def get_client():
    return OpenAI()


client = get_client()


def answer(message):
    client.{CALL}
    return {{"status": "resolved"}}
''',
    "changed in the call": f'''from openai import OpenAI

client = OpenAI()


def answer(message):
    client.with_options(timeout=9).{CALL}
    return {{"status": "resolved"}}
''',
}
#: Each one whose call is not in a function at the top of a file.
ELSEWHERE = {
    "a class": f'''from openai import OpenAI


class Desk:
    def __init__(self):
        self.client = OpenAI()

    def answer(self, message):
        self.client.{CALL}
        return {{"status": "resolved"}}


def answer(message):
    return Desk().answer(message)
''',
    "a function in a function": f'''from openai import OpenAI

client = OpenAI()


def answer(message):
    def ask():
        return client.{CALL}

    ask()
    return {{"status": "resolved"}}
''',
    "no function": f'''from openai import OpenAI

client = OpenAI()
message = input()
client.{CALL}
''',
}
MAKE = " calls the model, and makes its client in a way this read does not follow. Make the client at the top of the file."
ALONE = (" calls the model on a client that another call makes or wraps, which this read does not follow. "
         "Make the client at the top of the file with OpenAI(...) alone.")
MOVE = " calls the model from a place this read does not look. Make the call in a function at the top of the file."
SAID = [*[(how, text, MAKE) for how, text in PLACE.items()], *[(how, text, ALONE) for how, text in WRAPPED.items()],
        *[(how, text, MOVE) for how, text in ELSEWHERE.items()]]


@pytest.mark.parametrize("how, text, said", SAID, ids=[how for how, _, _ in SAID])
def test_the_line_and_what_to_change_there_are_named(tmp_path: Path, how: str, text: str, said: str) -> None:
    proposal = s.propose(lay(tmp_path / "desk", text).folder)
    assert entries(proposal) == []
    assert advice(proposal) == f". desk.py:{repos.line_of(text, CALL.split('(')[0])}{said}"


@pytest.mark.parametrize("how, text, said", SAID, ids=[how for how, _, _ in SAID])
def test_what_it_names_gives_an_entry(tmp_path: Path, how: str, text: str, said: str) -> None:
    """The change made as the sentence says it, and nothing else of the file touched."""
    if said is MOVE:
        text = text.replace("def answer(", "def wrapped(") + f'\n\ndef answer(message):\n    OpenAI().{CALL}\n    return {{"status": "resolved"}}\n'
    else:
        [line] = [one for one in text.splitlines() if CALL in one]
        made = "OpenAI()" if "import OpenAI" in text else "openai.OpenAI()"
        text = text.replace(line, f"    made.{CALL}").replace("\n\ndef ", f"\n\nmade = {made}\n\n\ndef ", 1)
    assert "desk:answer" in entries(s.propose(lay(tmp_path / "desk", text).folder)), text


def test_a_function_of_the_agents_own_file_is_named_before_a_tests(tmp_path: Path) -> None:
    repo = lay(tmp_path / "desk", PLACE["it may be given"])
    repo.write("a_test/test_desk.py", PLACE["a function of the file's gives it"])
    repo.write("a_test/__init__.py", "")
    assert "desk.py:6 calls the model" in advice(s.propose(repo.folder))


@pytest.mark.parametrize("text", [
    f'from groq import Groq\n\n\ndef answer(message):\n    client = Groq()\n    client.{CALL}\n',
    f'from groq import Groq\nfrom openai import OpenAI\n\nother = OpenAI()\nclient = Groq()\n\n\ndef answer(message):\n    client.{CALL}\n',
    f'from openai import OpenAI\nfrom watcher import client\n\nother = OpenAI()\n\n\ndef answer(message):\n    client.{CALL}\n',
    f'import openai\n\n\ndef answer(message):\n    client = openai.AzureOpenAI()\n    client.{CALL}\n',
    'from anthropic import Anthropic\nfrom twilio.rest import Client\n\n\ndef answer(message):\n    texts = Client()\n'
    '    texts.messages.create(body=message, to="+1")\n',
], ids=["another library's", "another library's beside it", "one another library holds", "another class of the package", "a text message"])
def test_nothing_is_said_of_a_call_whose_client_at_the_top_would_not_be_read(tmp_path: Path, text: str) -> None:
    proposal = s.propose(lay(tmp_path / "desk", text).folder)
    assert entries(proposal) == [] and advice(proposal) == ""


def test_nothing_is_said_where_an_entry_is_found(tmp_path: Path) -> None:
    repo = lay(tmp_path / "desk", text_of(TOP, "openai"))
    repo.write("other.py", PLACE["it may be given"])
    first = s.block(s.propose(repo.folder), "system")
    assert not [one for one in first["not_found"] if one["what"] == "entry"]


@pytest.mark.parametrize("command", ["init", "look"])
def test_the_screen_names_the_line(served, tmp_path: Path, command: str) -> None:
    lab = served()
    text = PLACE["a function of the file's gives it"]
    repo = lay(tmp_path / "desk", text)
    line = ["init", "--dir", str(repo.folder)] if command == "init" else ["look", str(repo.folder)]
    said = s.plain(s.poisson(*line, env=lab.environ(), cwd=repo.folder).stdout)
    assert f"desk.py:{repos.line_of(text, CALL.split('(')[0])}{MAKE}" in " ".join(said.split()), said


def test_the_written_file_loads_for_a_run(served, tmp_path: Path) -> None:
    lab = served()
    repo = lay(tmp_path / "desk", text_of(MADE["bound to a name"], "openai"))
    name = lab.register(repo.folder)["name"]
    lab.accept(name, s.accepted_text(s.propose(repo.folder))).must_be(200)
