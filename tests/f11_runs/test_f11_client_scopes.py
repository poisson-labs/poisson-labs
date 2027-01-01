"""A client's name that one file imports from two packages.

`Client` is a class of `openai`, of `anthropic` and of `httpx`. Each call is read by the import that
holds where it stands: the function's own before the file's, and the last one made before it at the
file's top. An HTTP client on an address of its own is no model client, whatever else the file
imports.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f11_clients as c

pytestmark = pytest.mark.unit

HTTP = f'Client(base_url="{c.LOCAL}")'
CASES = {
    "the function's own over the file's": "import os\nfrom httpx import Client\n\n\n"
        "def make():\n    from openai import Client\n    return Client(base_url=@A@)  # HERE\n",
    "two functions": f"import os\n\n\ndef orders():\n    from httpx import Client\n    return {HTTP}\n\n\n"
        "def make():\n    from openai import Client\n    return Client(base_url=@A@)  # HERE\n",
    "a method": "import os\nfrom httpx import Client\n\n\nclass Desk:\n    def make(self):\n        from openai import Client\n"
        "        return Client(base_url=@A@)  # HERE\n",
    "imported again later": f"import os\nfrom httpx import Client\n\norders = {HTTP}\n\nfrom openai import Client\n\nproxy = Client(base_url=@A@)  # HERE\n",
}
READY = {
    "the function's own over the file's": f"from openai import Client\n\n\ndef orders():\n    from httpx import Client\n    return {HTTP}\n",
    "two functions": f"def make():\n    from openai import Client\n    return Client()\n\n\ndef orders():\n    from httpx import Client\n    return {HTTP}\n",
    "imported again later": f"from openai import Client\n\nproxy = Client()\n\nfrom httpx import Client\n\norders = {HTTP}\n",
    "imported first": f"from httpx import Client\n\norders = {HTTP}\n\nfrom openai import Client\n\nproxy = Client()\n",
    "called by a client's name": f'from httpx import Client as OpenAI\n\norders = OpenAI(base_url="{c.LOCAL}")\n',
}


@pytest.mark.parametrize("address", c.ADDRESSES)
@pytest.mark.parametrize("where", CASES)
def test_a_model_client_is_read_by_the_import_that_holds(tmp_path: Path, where: str, address: str) -> None:
    c.check(tmp_path, {"extra.py": CASES[where]}, address)


@pytest.mark.parametrize("where", READY)
def test_an_http_client_beside_a_model_client_holds_nothing_back(tmp_path: Path, where: str) -> None:
    folder, _ = c.lay(tmp_path, {"extra.py": READY[where]})
    assert c.said(folder) is None
