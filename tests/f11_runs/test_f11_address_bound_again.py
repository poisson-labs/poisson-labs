"""A client's address kept in a name that the file binds more than once.

The address is the one the name can hold where the client is made: a binding inside an `if`, a
`try`, a `with` or a `for` at the file's top counts, and so does one by unpacking, or by the function
the client is made in. A binding that never runs in a run does not: what stands in when the run's own
variable is empty, and what only a person's own hand runs.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f11_clients as c

pytestmark = pytest.mark.unit

URL = 'URL = os.getenv("OPENAI_BASE_URL")\n'
MADE = "\nproxy = OpenAI(base_url=URL)  # HERE\n"
AGAIN = {
    "if": URL + 'if os.getenv("DEV"):\n    URL = @A@\n' + MADE,
    "else": 'if os.getenv("DEV"):\n    URL = None\nelse:\n    URL = @A@\n' + MADE,
    "elif": URL + 'if os.getenv("A"):\n    pass\nelif os.getenv("B"):\n    URL = @A@\n' + MADE,
    "try": URL + "try:\n    import local_settings\n    URL = @A@\nexcept ImportError:\n    pass\n" + MADE,
    "except": URL + "try:\n    import local_settings\nexcept ImportError:\n    URL = @A@\n" + MADE,
    "finally": URL + "try:\n    import local_settings\nfinally:\n    URL = @A@\n" + MADE,
    "with": URL + 'with open("notes.txt") as held:\n    URL = @A@\n' + MADE,
    "for": URL + "for one in (1, 2):\n    URL = @A@\n" + MADE,
    "while": URL + 'while os.getenv("DEV"):\n    URL = @A@\n' + MADE,
    "match": URL + 'match os.getenv("DEV"):\n    case "1":\n        URL = @A@\n' + MADE,
    "unpacking": URL + 'URL, KEY = @A@, "k"\n' + MADE,
    "read by a function": URL + 'if os.getenv("DEV"):\n    URL = @A@\n\n\ndef make():\n    return OpenAI(base_url=URL)  # HERE\n',
}
#: Names no run is known to give an address to.
UNKNOWN = {
    "a loop's own name": URL + f'for URL in ("{c.LOCAL}",):\n    pass\n' + MADE,
    "a parameter": URL + "\n\ndef make(URL):\n    return OpenAI(base_url=URL)  # HERE\n",
    "bound again in the function": URL + f'\n\ndef make():\n    URL = "{c.LOCAL}"\n    return OpenAI(base_url=URL)  # HERE\n',
}
READY = {
    "where the variable is empty": URL + f'if not URL:\n    URL = "{c.LOCAL}"\n' + MADE,
    "where the variable is not there": URL + f'if URL is None:\n    URL = "{c.LOCAL}"\n' + MADE,
    "else of the variable": 'if "OPENAI_BASE_URL" in os.environ:\n    URL = os.environ["OPENAI_BASE_URL"]\n'
                            f'else:\n    URL = "{c.LOCAL}"\n' + MADE,
    "except KeyError": f'try:\n    URL = os.environ["OPENAI_BASE_URL"]\nexcept KeyError:\n    URL = "{c.LOCAL}"\n' + MADE,
    "run by hand": URL + f'\n\ndef make():\n    return OpenAI(base_url=URL)\n\n\nif __name__ == "__main__":\n    URL = "{c.LOCAL}"\n    make()\n',
    "its slash taken off": URL + 'if URL.endswith("/"):\n    URL = URL.rstrip("/")\n' + MADE,
    "the other branch": URL + f'if os.getenv("DEV"):\n    URL = "{c.LOCAL}"\nelse:\n    proxy = OpenAI(base_url=URL)\n',
    "after the client is made": URL + MADE + f'if os.getenv("DEV"):\n    URL = "{c.LOCAL}"\n',
    "bound to the same in the function": URL + "\n\ndef make():\n    URL = os.getenv(\"OPENAI_BASE_URL\")\n    return OpenAI(base_url=URL)\n",
}


@pytest.mark.parametrize("address", c.ADDRESSES)
@pytest.mark.parametrize("where", AGAIN)
def test_an_address_bound_again_is_read(tmp_path: Path, where: str, address: str) -> None:
    c.check(tmp_path, {"extra.py": c.HEAD + AGAIN[where]}, address)


@pytest.mark.parametrize("where", UNKNOWN)
def test_a_name_no_run_is_known_to_set_is_held_back(tmp_path: Path, where: str) -> None:
    folder, cite = c.lay(tmp_path, {"extra.py": c.HEAD + UNKNOWN[where]})
    assert c.said(folder) == ("unset_address", cite, "OPENAI_BASE_URL")


@pytest.mark.parametrize("where", READY)
def test_a_binding_no_run_reaches_holds_nothing_back(tmp_path: Path, where: str) -> None:
    folder, _ = c.lay(tmp_path, {"extra.py": c.HEAD + READY[where]})
    assert c.said(folder) is None


@pytest.mark.parametrize("address", c.ADDRESSES)
def test_the_setup_says_the_same_of_the_entrys_own_client(tmp_path: Path, address: str) -> None:
    """The proposal `poisson init` shows, and the file that binds the address in another module."""
    from poisson_labs import setup

    given, why = c.ADDRESSES[address]
    bound = c.HEAD + URL + f'if os.getenv("DEV"):\n    URL = {given}\n'
    made = c.ENTRY.replace("OpenAI()", "OpenAI(base_url=URL)")
    for folder, files in (("one", {"desk.py": bound + made}), ("two", {"desk.py": "from places import URL\n" + made, "places.py": bound})):
        laid, _ = c.lay(tmp_path / folder, files)
        recordable = setup.propose(laid)["recordable"]
        assert (recordable["value"], recordable.get("why")) == (why is None, why), (folder, recordable)
