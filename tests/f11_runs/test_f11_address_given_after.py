"""A model client given its address after it is made.

`client.with_options(base_url=...)` and `client.copy(base_url=...)` give another client on that
address, `client.base_url = ...` changes the client's own, and `openai.base_url = ...` is the address
of the package's own client. Each is held to the rule of an address given as the client is made. An
attribute of that name on anything else is left alone.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f11_clients as c

pytestmark = pytest.mark.unit

MADE = c.HEAD + "proxy = OpenAI()\n"
DESK = "class Desk:\n    def __init__(self):\n        self.model = OpenAI()\n"
CASES = {
    "with_options": MADE + "other = proxy.with_options(base_url=@A@)  # HERE\n",
    "with_options in place": c.HEAD + "other = OpenAI().with_options(base_url=@A@)  # HERE\n",
    "with_options twice": MADE + "other = proxy.with_options(timeout=9).with_options(base_url=@A@)  # HERE\n",
    "with_options of a parameter": c.HEAD + "def make(proxy: OpenAI):\n    return proxy.with_options(base_url=@A@)  # HERE\n",
    "with_options of a parameter of no type": c.HEAD + "def make(proxy):\n    return proxy.with_options(base_url=@A@)  # HERE\n",
    "with_options of an attribute": c.HEAD + DESK + "\n    def make(self):\n        return self.model.with_options(base_url=@A@)  # HERE\n",
    "with_options of a function's client": c.HEAD + "def get():\n    return OpenAI()\n\n\nother = get().with_options(base_url=@A@)  # HERE\n",
    "with_options of another module's client": "import os\nfrom desk import client\n\nother = client.with_options(base_url=@A@)  # HERE\n",
    "copy": MADE + "other = proxy.copy(base_url=@A@)  # HERE\n",
    "the attribute": MADE + "proxy.base_url = @A@  # HERE\n",
    "the attribute in a function": MADE + "\n\ndef move():\n    proxy.base_url = @A@  # HERE\n",
    "the attribute of a with's client": c.HEAD + "with OpenAI() as held:\n    held.base_url = @A@  # HERE\n",
    "the attribute of an attribute": c.HEAD + DESK + "        self.model.base_url = @A@  # HERE\n",
    "the attribute of a subclass's own": c.HEAD + "class Local(OpenAI):\n    def move(self):\n        self.base_url = @A@  # HERE\n",
    "the package's": c.HEAD + "openai.base_url = @A@  # HERE\n",
    "the package's by another name": "import os\nimport openai as provider\n\n\ndef move():\n    provider.base_url = @A@  # HERE\n",
}
READY = {
    "with_options and no address": MADE + "other = proxy.with_options(timeout=9)\n",
    "with_options of another library's client": f'from groq import Groq\nfrom openai import OpenAI\n\nproxy = Groq()\nother = proxy.with_options(base_url="{c.LOCAL}")\n',
    "its own address, a path put after it": MADE + 'proxy.base_url = f"{proxy.base_url}v1/"\n',
    "an attribute of the repo's own class": f'import openai\n\n\nclass Orders:\n    def __init__(self):\n        self.base_url = "{c.LOCAL}"\n',
    "an attribute of an HTTP client": f'import httpx\nimport openai\n\norders = httpx.Client()\norders.base_url = "{c.LOCAL}"\n',
    "two classes that name theirs alike": "import httpx\nfrom openai import OpenAI\n\n\n" + DESK + "\n\nclass Orders:\n    def __init__(self):\n"
        f'        self.model = httpx.Client()\n        self.model.base_url = "{c.LOCAL}"\n',
}


@pytest.mark.parametrize("address", c.ADDRESSES)
@pytest.mark.parametrize("how", CASES)
def test_an_address_given_after_is_held_to_the_same_rule(tmp_path: Path, how: str, address: str) -> None:
    c.check(tmp_path, {"extra.py": CASES[how]}, address)


@pytest.mark.parametrize("address", c.ADDRESSES)
def test_an_anthropic_client_reads_its_own_variable(tmp_path: Path, address: str) -> None:
    text = "import os\nfrom anthropic import Anthropic\n\nproxy = Anthropic()\nother = proxy.with_options(base_url=@A@)  # HERE\n"
    c.check(tmp_path, {"extra.py": text}, address, "ANTHROPIC_BASE_URL")


@pytest.mark.parametrize("how", READY)
def test_what_is_no_address_of_a_model_client_holds_nothing_back(tmp_path: Path, how: str) -> None:
    folder, _ = c.lay(tmp_path, {"extra.py": READY[how]})
    assert c.said(folder) is None
