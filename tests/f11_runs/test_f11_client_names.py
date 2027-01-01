"""A model client reached by another name than its own.

A subclass, a name it is assigned to, `functools.partial`, `getattr` with the name written out,
`from openai import *`, and a name one of the repo's own modules gives it: each is the client it is,
and its address is held to the same rule. A class built on a client may give the address itself, or
take it from whoever makes one; then it is read where one is made.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f11_clients as c

LOCAL_CLASS = "class Local(OpenAI):\n"
CASES = {
    "a subclass": {"extra.py": c.HEAD + LOCAL_CLASS + "    pass\n\n\nproxy = Local(base_url=@A@)  # HERE\n"},
    "a subclass of a subclass": {"extra.py": c.HEAD + "class Base(openai.AsyncClient):\n    pass\n\n\nclass Local(Base):\n    pass\n\n\n"
                                 "def make():\n    return Local(base_url=@A@)  # HERE\n"},
    "a subclass that gives it": {"extra.py": c.HEAD + LOCAL_CLASS + "    def __init__(self, **more):\n"
                                 "        super().__init__(base_url=@A@, **more)  # HERE\n"},
    "a subclass that fills it in": {"extra.py": c.HEAD + LOCAL_CLASS + "    def __init__(self, base_url=None, **more):\n"
                                    "        if base_url is None:\n            base_url = @A@  # HERE\n"
                                    "        super().__init__(base_url=base_url, **more)\n"},
    "a subclass's default": {"extra.py": c.HEAD + LOCAL_CLASS + "    def __init__(self, base_url=@A@, **more):  # HERE\n"
                             "        super().__init__(base_url=base_url, **more)\n\n\nproxy = Local()\n"},
    "a subclass's argument of another name": {"extra.py": c.HEAD + LOCAL_CLASS + "    def __init__(self, url):\n"
                                              "        super().__init__(base_url=url)\n\n\nproxy = Local(@A@)  # HERE\n"},
    "a subclass in another module": {"kit/clients.py": "from openai import OpenAI\n\n\n" + LOCAL_CLASS + "    pass\n",
                                     "extra.py": "import os\nfrom kit.clients import Local\n\nproxy = Local(base_url=@A@)  # HERE\n"},
    "assigned": {"extra.py": c.HEAD + "Model = OpenAI\nproxy = Model(base_url=@A@)  # HERE\n"},
    "assigned in a function": {"extra.py": c.HEAD + "def make():\n    Model = openai.OpenAI\n    return Model(base_url=@A@)  # HERE\n"},
    "one of two": {"extra.py": c.HEAD + 'Model = AsyncOpenAI if os.getenv("FAST") else OpenAI\nproxy = Model(base_url=@A@)  # HERE\n'},
    "imported in either branch": {"extra.py": 'import os\n\nif os.getenv("FAST"):\n    from openai import Client\nelse:\n'
                                  "    from httpx import Client\n\nproxy = Client(base_url=@A@)  # HERE\n"},
    "partial": {"extra.py": c.HEAD + "make = functools.partial(OpenAI, base_url=@A@)  # HERE\n"},
    "a partial's call": {"extra.py": c.HEAD + "make = functools.partial(OpenAI, timeout=9)\nproxy = make(base_url=@A@)  # HERE\n"},
    "getattr": {"extra.py": c.HEAD + 'proxy = getattr(openai, "OpenAI")(base_url=@A@)  # HERE\n'},
    "getattr assigned": {"extra.py": c.HEAD + 'Model = getattr(openai, "Client")\nproxy = Model(base_url=@A@)  # HERE\n'},
    "import *": {"extra.py": "import os\nfrom openai import *\n\nproxy = Client(base_url=@A@)  # HERE\n"},
    "renamed by another module": {"clients.py": "from openai import OpenAI as Model\n",
                                  "extra.py": "import os\nfrom clients import Model\n\nproxy = Model(base_url=@A@)  # HERE\n"},
    "through a package": {"kit/__init__.py": "from .inner import (\n    Model,\n)\n", "kit/inner.py": "from openai import OpenAI as Model\n",
                          "extra.py": "import os\nfrom kit import Model\n\nproxy = Model(base_url=@A@)  # HERE\n"},
}
ANTHROPIC = {
    "a subclass": "import os\nimport anthropic\n\n\nclass Local(anthropic.Anthropic):\n    pass\n\n\nproxy = Local(base_url=@A@)  # HERE\n",
    "import *": "import os\nfrom anthropic import *\n\n\ndef make():\n    return AsyncClient(base_url=@A@)  # HERE\n",
}
READY = {
    "a subclass that passes on what it is given": c.HEAD + LOCAL_CLASS + "    def __init__(self, *args, **more):\n"
        "        super().__init__(*args, **more)\n\n\nproxy = Local()\n",
    "a subclass that falls back to the run's": c.HEAD + LOCAL_CLASS + "    def __init__(self, base_url=None):\n"
        '        super().__init__(base_url=base_url or os.getenv("OPENAI_BASE_URL"))\n\n\nproxy = Local()\n',
    "a default nobody uses": c.HEAD + LOCAL_CLASS + f'    def __init__(self, base_url="{c.LOCAL}"):\n'
        '        super().__init__(base_url=base_url)\n\n\nproxy = Local(base_url=os.environ["OPENAI_BASE_URL"])\n',
    "a subclass of an HTTP client": f'import httpx\nimport openai\n\n\nclass Orders(httpx.Client):\n    pass\n\n\norders = Orders(base_url="{c.LOCAL}")\n',
    "a partial of an HTTP client": f'import functools\nimport httpx\nimport openai\n\nmake = functools.partial(httpx.Client, base_url="{c.LOCAL}")\n',
    "another import * after it": f'from openai import *\nfrom httpx import *\n\norders = Client(base_url="{c.LOCAL}")\n',
}


@pytest.mark.unit
@pytest.mark.parametrize("address", c.ADDRESSES)
@pytest.mark.parametrize("how", CASES)
def test_a_client_by_another_name_is_the_client_it_is(tmp_path: Path, how: str, address: str) -> None:
    c.check(tmp_path, CASES[how], address)


@pytest.mark.unit
@pytest.mark.parametrize("address", c.ADDRESSES)
@pytest.mark.parametrize("how", ANTHROPIC)
def test_an_anthropic_client_reads_its_own_variable(tmp_path: Path, how: str, address: str) -> None:
    c.check(tmp_path, {"extra.py": ANTHROPIC[how]}, address, "ANTHROPIC_BASE_URL")


@pytest.mark.unit
@pytest.mark.parametrize("how", READY)
def test_what_gives_no_address_of_its_own_holds_nothing_back(tmp_path: Path, how: str) -> None:
    folder, _ = c.lay(tmp_path, {"extra.py": READY[how]})
    assert c.said(folder) is None


@pytest.mark.unit
def test_every_file_that_can_reach_a_client_is_read(tmp_path: Path) -> None:
    """The files left unread are those that name no model package and import from none that does."""
    from poisson_labs.tape._clients import near

    texts = {"a.py": "from openai import OpenAI as Model\n", "b.py": "x = 1; from a import Model as Other\n", "c.py": "from b import \\\n    Other\n",
             "kit/__init__.py": "from .c import (  # a note\n    Other,\n)\n", "d.py": "import kit\n", "e.py": "import json\n", "f.py": "# a b c\n"}
    assert near(texts) == ["a.py", "b.py", "c.py", "kit/__init__.py", "d.py"]


@pytest.mark.server
@pytest.mark.parametrize("address", ["the-runs-variable", "written-out"])
def test_a_plan_says_what_the_look_says(world: Any, address: str) -> None:
    given, why = c.ADDRESSES[address]
    text = CASES["a subclass"]["extra.py"].replace("@A@", given)
    (world.folder / "agent" / "extra.py").write_text(text, encoding="utf-8")
    world.commit("add a client")
    plan = world.planned(kind="baseline", scenarios=["order-status"])
    if why is None:
        assert plan["ready"] is True, plan["not_ready"]
        return
    line = next(number for number, one in enumerate(text.splitlines(), start=1) if one.endswith("# HERE"))
    assert plan["ready"] is False and (plan["not_ready"]["reason"], plan["not_ready"]["why"]) == ("cannot_record", why)
    assert plan["not_ready"]["cite"] == f"agent/extra.py:{line}" and plan["not_ready"]["cite"] in plan["not_ready"]["sentence"]
