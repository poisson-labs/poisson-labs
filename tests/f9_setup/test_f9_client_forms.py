"""F9.41 for the forms a model client is written in.

The OpenAI and Anthropic packages export each client class under two names: `openai.Client` is
`openai.OpenAI`, `openai.AsyncClient` is `openai.AsyncOpenAI`, and `anthropic.Client` and
`anthropic.AsyncClient` are `anthropic.Anthropic` and `anthropic.AsyncAnthropic`. A file may
also import a client under a name of its own. The setup read takes each of these as the client
it is, and holds its address to the same rule as any other.

A client built with `**` arguments and no `base_url` of its own may be given any address by
what is unpacked, which the read does not follow: it is `unset_address`, cited at its own line.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s

LOCAL = "http://127.0.0.1:8000/v1"

APPS = {
    "openai": '''"""The shop's agent, on the OpenAI client. Made up."""

import os
@IMPORT@

@BOUND@
client = @BUILT@  # CLIENT


def answer(message):
    """Answer one customer message."""
    reply = client.chat.completions.create(model="gpt-4.1", messages=[{"role": "user", "content": message}])
    if reply.choices[0].finish_reason == "stop":
        return {"status": "resolved"}
    return {"status": "escalated"}
''',
    "anthropic": '''"""The shop's agent, on the Anthropic client. Made up."""

import os
@IMPORT@

@BOUND@
client = @BUILT@  # CLIENT


def answer(message):
    """Answer one customer message."""
    reply = client.messages.create(model="claude-sonnet-4-5", max_tokens=512, messages=[{"role": "user", "content": message}])
    if reply.stop_reason == "end_turn":
        return {"status": "resolved"}
    return {"status": "escalated"}
''',
}

#: Each form: the app's row, its import, a line bound before the client, the call that builds
#: the client, and the word the read must give (`None` for recordable).
FORMS = {
    "openai-client": ("openai", "from openai import Client", "", f'Client(base_url="{LOCAL}")', "fixed_address"),
    "openai-async-client": ("openai", "from openai import AsyncClient", "", f'AsyncClient(base_url="{LOCAL}")', "fixed_address"),
    "openai-module-client": ("openai", "import openai", "", 'openai.Client(base_url=os.environ["LLM_BASE_URL"])', "unset_address"),
    "anthropic-client": ("anthropic", "from anthropic import Client", "", f'Client(base_url="{LOCAL}")', "fixed_address"),
    "anthropic-async-client": ("anthropic", "import anthropic", "", f'anthropic.AsyncClient(base_url="{LOCAL}")', "fixed_address"),
    "anthropic-client-other-rows-variable": ("anthropic", "from anthropic import Client", "",
                                             'Client(base_url=os.getenv("OPENAI_BASE_URL"))', "unset_address"),
    "as-name": ("openai", "from openai import AsyncOpenAI as ProxyOpenAI", "", f'ProxyOpenAI(base_url="{LOCAL}")', "fixed_address"),
    "client-as-name": ("openai", "from openai import Client as Model", "", f'Model(base_url="{LOCAL}")', "fixed_address"),
    "module-as-name": ("anthropic", "import anthropic as provider", "", f'provider.Client(base_url="{LOCAL}")', "fixed_address"),
    "unpacked-name": ("openai", "from openai import OpenAI", f'PROXY = {{"base_url": "{LOCAL}"}}', "OpenAI(**PROXY)", "unset_address"),
    "unpacked-literal": ("openai", "from openai import OpenAI", "", f'OpenAI(**{{"base_url": "{LOCAL}"}})', "unset_address"),
    "unpacked-client": ("anthropic", "from anthropic import Client", "OPTIONS = settings()", "Client(max_retries=0, **OPTIONS)",
                        "unset_address"),
    "client-no-address": ("openai", "from openai import Client", "", "Client()", None),
    "async-client-own-variable": ("anthropic", "from anthropic import AsyncClient", "",
                                  f'AsyncClient(base_url=os.getenv("ANTHROPIC_BASE_URL", "{LOCAL}"))', None),
    "as-name-own-variable": ("openai", "from openai import OpenAI as ProxyOpenAI", "",
                             f'ProxyOpenAI(base_url=os.getenv("OPENAI_BASE_URL", "{LOCAL}"))', None),
    "unpacked-beside-own-variable": ("openai", "from openai import OpenAI", 'OPTIONS = {"max_retries": 0}',
                                     'OpenAI(**OPTIONS, base_url=os.environ["OPENAI_BASE_URL"])', None),
}


def lay(folder: Path, form: str) -> tuple[repos.Repo, str]:
    row, imported, bound, built, _ = FORMS[form]
    text = APPS[row].replace("@IMPORT@", imported).replace("@BOUND@", bound).replace("@BUILT@", built)
    repo = repos._lay(folder, row, text, env_file=False, scenarios=repos.SCENARIOS, checkout=True)
    return repo, f"agent/app.py:{repos.line_of(text, '# CLIENT')}"


@pytest.mark.parametrize("form", sorted(FORMS))
def test_f9_41_a_client_under_any_of_its_names_is_held_to_the_address_rule(tmp_path: Path, form: str) -> None:
    """F9.41: a client built as `Client` or `AsyncClient` of the OpenAI or Anthropic package, or
    under the name a file imports it by, is read as that client: recordable when it has no
    address or reads its own variable, and otherwise not, with its word and its line. A client
    built with `**` arguments and no `base_url` of its own is `unset_address`."""
    repo, client_line = lay(tmp_path / repos.SYSTEM, form)
    want = FORMS[form][4]
    recordable = s.propose(repo.folder)["recordable"]
    if want is None:
        assert recordable["value"] is True and "why" not in recordable, recordable
        assert client_line in recordable["cited"], (client_line, recordable)
        return
    assert recordable["value"] is False and recordable["which"] == "system", recordable
    assert recordable.get("why") == want, recordable
    assert recordable["cited"] == [client_line], (client_line, recordable)


def test_f9_41_another_packages_client_is_no_model_client(tmp_path: Path) -> None:
    """F9.41: `Client` of a package that is neither OpenAI's nor Anthropic's (an HTTP client on
    an address written in the code) is not read as a model client."""
    text = APPS["openai"].replace("@IMPORT@", "import httpx\nfrom httpx import Client\nfrom openai import OpenAI") \
        .replace("@BOUND@", f'orders = Client(base_url="{LOCAL}")\nstock = httpx.AsyncClient(base_url="{LOCAL}")').replace("@BUILT@", "OpenAI()")
    repo = repos._lay(tmp_path / repos.SYSTEM, "openai", text, env_file=False, scenarios=repos.SCENARIOS, checkout=True)
    recordable = s.propose(repo.folder)["recordable"]
    assert recordable["value"] is True and "why" not in recordable, recordable
