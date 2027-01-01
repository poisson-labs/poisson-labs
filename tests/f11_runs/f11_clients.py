"""Small made-up folders for the forms a model client is written in, and what the lab says of each.

A case is a file's text with `@A@` where the client's address stands and `# HERE` at the end of the
line to cite. Each is tried with the variable a run sets, which stays ready, and with an address
written out and another variable, which hold a plan back at that line. Beside every case lies an
entry the setup read follows, on a client that is ready, so the answer is the recorder's own look.
Nothing of a folder is run.
"""

from __future__ import annotations

from pathlib import Path

LOCAL = "http://127.0.0.1:4000/v1"
#: Each address, and the word it gives; `OPENAI` stands for the client's own variable.
ADDRESSES = {
    "the-runs-variable": ('os.environ["OPENAI_BASE_URL"]', None),
    "none": ("None", None),
    "written-out": (f'"{LOCAL}"', "fixed_address"),
    "another-variable": ('os.getenv("LLM_BASE_URL")', "unset_address"),
}
HEAD = "import functools\nimport os\n\nimport openai\nfrom openai import AsyncOpenAI, OpenAI\n\n"
ENTRY = '''from openai import OpenAI

client = OpenAI()


def answer(message):
    client.chat.completions.create(model="gpt-4.1", messages=[{"role": "user", "content": message}])
    return {"status": "resolved"}
'''


def lay(folder: Path, files: dict[str, str], variable: str = "OPENAI_BASE_URL", address: str = "") -> tuple[Path, str | None]:
    """The folder a case's files are laid in, and the line it marks."""
    cite = None
    for rel, text in {"desk.py": ENTRY, **files}.items():
        text = text.replace("@A@", address.replace("OPENAI_BASE_URL", variable))
        path = folder / "desk" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        cite = next((f"{rel}:{number}" for number, line in enumerate(text.splitlines(), start=1) if line.endswith("# HERE")), cite)
    return folder / "desk", cite


def said(folder: Path) -> tuple[str | None, str | None, str | None] | None:
    """Why a plan on the folder is held back, the line and the variable to read, or `None` when it is
    not. Every way the recorder is asked says the same."""
    from poisson_labs.tape import recorder, unrecordable

    held = unrecordable(folder)
    assert recorder.can_record(folder) == ((True, None) if held is None else (False, "cannot_record"))
    assert recorder.cited(folder) == (None if held is None else held["cite"])
    return None if held is None else (held["why"], held["cite"], held["variable"])


def check(folder: Path, files: dict[str, str], address: str, variable: str = "OPENAI_BASE_URL") -> None:
    """One case with one address: held back at its line by the address's word, or ready."""
    given, why = ADDRESSES[address]
    laid, cite = lay(folder, files, variable, given)
    assert cite is not None
    assert said(laid) == (None if why is None else (why, cite, variable))
