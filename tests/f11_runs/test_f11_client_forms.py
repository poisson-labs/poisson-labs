"""F11.37 for the forms a model client is written in, anywhere in the folder.

The recorder's look over the whole folder knows a model client by the class it is, not by how a
file spells it: `openai.Client` and `openai.AsyncClient`, `anthropic.Client` and
`anthropic.AsyncClient` (the names those packages also export their clients by), and any client
under the name a file imports it by, at the file's top or inside a function. A client built with
`**` arguments and no `base_url` of its own may be given any address by what is unpacked, so it
holds a plan back as `unset_address`, at its own line. Another package's `Client` is no model
client, and a client that reads the variable a run sets stays ready under any name.
"""

from __future__ import annotations

from typing import Any

import pytest

import f11_support as s

pytestmark = pytest.mark.server

ONE = ["order-status"]
LOCAL = "http://127.0.0.1:4000/v1"

#: A module the read follows: a top-level client that reads its own variable, and a function
#: that calls through it. Each case's file sits beside it; `# HERE` marks the line to cite.
READ = '''"""A second model call of the shop's agent. Made up."""

import os

from openai import OpenAI

client = OpenAI()


def summarize(text):
    """One line about a conversation."""
    reply = client.chat.completions.create(model="gpt-4.1-mini", messages=[{"role": "user", "content": text}])
    return reply.choices[0].message.content
'''

HEAD = '"""More of the shop\'s agent. Made up."""\n\nimport os\n\n'

CASES = {
    "openai-client-at-the-top": ("agent/extra.py", HEAD + f'''from openai import Client

proxy = Client(base_url="{LOCAL}")  # HERE
''', "fixed_address"),
    "openai-async-client-in-a-function": ("agent/extra.py", HEAD + f'''import openai


async def translate(text):
    local = openai.AsyncClient(base_url="{LOCAL}")  # HERE
    return await local.chat.completions.create(model="gpt-4.1-mini", messages=[{{"role": "user", "content": text}}])
''', "fixed_address"),
    "anthropic-client-in-a-function": ("agent/extra.py", HEAD + f'''import anthropic


def translate(text):
    local = anthropic.Client(base_url="{LOCAL}")  # HERE
    return local.messages.create(model="claude-sonnet-4-5", max_tokens=64, messages=[{{"role": "user", "content": text}}])
''', "fixed_address"),
    "anthropic-async-client-other-variable": ("agent/extra.py", HEAD + '''from anthropic import AsyncClient

proxy = AsyncClient(base_url=os.environ["LLM_BASE_URL"])  # HERE
''', "unset_address"),
    "as-name-at-the-top": ("agent/extra.py", HEAD + f'''from openai import AsyncOpenAI as ProxyOpenAI

proxy = ProxyOpenAI(base_url="{LOCAL}")  # HERE
''', "fixed_address"),
    "as-name-in-a-function": ("agent/extra.py", HEAD + f'''from openai import AsyncOpenAI as ProxyOpenAI


async def translate(text):
    local = ProxyOpenAI(base_url="{LOCAL}")  # HERE
    return await local.chat.completions.create(model="gpt-4.1-mini", messages=[{{"role": "user", "content": text}}])
''', "fixed_address"),
    "as-name-imported-in-a-function": ("agent/extra.py", HEAD + f'''

def translate(text):
    from anthropic import Anthropic as Model

    local = Model(base_url="{LOCAL}")  # HERE
    return local.messages.create(model="claude-sonnet-4-5", max_tokens=64, messages=[{{"role": "user", "content": text}}])
''', "fixed_address"),
    "module-as-name": ("scripts/eval_locally.py", HEAD + f'''import openai as provider

client = provider.Client(base_url="{LOCAL}")  # HERE
''', "fixed_address"),
    "unpacked-from-a-name": ("agent/extra.py", HEAD + f'''from openai import OpenAI

PROXY = {{"base_url": "{LOCAL}", "max_retries": 0}}


def translate(text):
    local = OpenAI(**PROXY)  # HERE
    return local.chat.completions.create(model="gpt-4.1-mini", messages=[{{"role": "user", "content": text}}])
''', "unset_address"),
    "unpacked-from-a-literal": ("agent/extra.py", HEAD + f'''from openai import OpenAI

proxy = OpenAI(**{{"base_url": "{LOCAL}"}})  # HERE
''', "unset_address"),
    "unpacked-into-a-client-name": ("tests/test_smoke.py", HEAD + '''from anthropic import Client


def test_the_local_model_answers(options):
    client = Client(max_retries=0, **options)  # HERE
    assert client.models.list()
''', "unset_address"),
}

#: Files whose clients all take the address a run gives them, or are no model client.
READY = {
    "as-name-on-its-own-variable": ("agent/extra.py", HEAD + f'''from openai import OpenAI as ProxyOpenAI


def translate(text):
    local = ProxyOpenAI(base_url=os.getenv("OPENAI_BASE_URL", "{LOCAL}"))
    return local.chat.completions.create(model="gpt-4.1-mini", messages=[{{"role": "user", "content": text}}])
'''),
    "client-names-with-no-address": ("agent/extra.py", HEAD + '''import anthropic
from openai import AsyncClient, Client

first, second, third = Client(), AsyncClient(max_retries=0), anthropic.Client(base_url=os.environ["ANTHROPIC_BASE_URL"])
'''),
    "another-packages-client": ("agent/extra.py", HEAD + f'''import httpx
from httpx import Client

orders = Client(base_url="{LOCAL}")


async def stock():
    async with httpx.AsyncClient(base_url="{LOCAL}") as http:
        return await http.get("/stock")
'''),
    "unpacked-beside-its-own-variable": ("agent/extra.py", HEAD + '''from openai import OpenAI

OPTIONS = {"max_retries": 0}
proxy = OpenAI(**OPTIONS, base_url=os.environ["OPENAI_BASE_URL"])
'''),
}


def lay(world: Any, path: str, text: str) -> str | None:
    """Lay a file into the world's system beside the module the read follows, commit both, and
    give back the line to cite, when the file marks one."""
    (world.folder / "agent" / "summary.py").write_text(READ, encoding="utf-8")
    target = world.folder / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    world.commit(f"add {path}")
    number = next((n for n, line in enumerate(text.splitlines(), start=1) if line.rstrip().endswith("# HERE")), None)
    return None if number is None else f"{path}:{number}"


@pytest.mark.parametrize("case", sorted(CASES))
def test_f11_37_a_client_under_any_of_its_names_holds_back_a_plan(world: Any, case: str) -> None:
    """F11.37: beside a client the read finds recordable, a client written as `Client` or
    `AsyncClient`, imported under another name, or built with `**` arguments, on an address a
    run does not set, holds back a live plan: `cannot_record`, its word and its line; the
    recorder says the same."""
    path, text, why = CASES[case]
    cite = lay(world, path, text)
    plan = world.planned(kind="baseline", scenarios=ONE)
    not_ready = plan["not_ready"]
    assert plan["ready"] is False and not_ready["reason"] == "cannot_record", not_ready
    assert (not_ready.get("why"), not_ready.get("cite")) == (why, cite), not_ready
    assert cite in not_ready["sentence"], not_ready
    assert s.recorder().can_record(world.folder) == (False, "cannot_record")


@pytest.mark.parametrize("case", sorted(READY))
def test_f11_37_a_client_on_the_runs_address_stays_ready_under_any_name(world: Any, case: str) -> None:
    """F11.37: the look holds nothing back for a client that reads its own variable or has no
    address, whatever name it is built by, nor for another package's `Client`."""
    lay(world, *READY[case])
    plan = world.planned(kind="baseline", scenarios=ONE)
    assert plan["ready"] is True, plan["not_ready"]
    assert s.recorder().can_record(world.folder) == (True, None)
