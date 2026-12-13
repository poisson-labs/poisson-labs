"""The setup skill `poisson mcp install --skill` writes.

One Markdown file, `SKILL.md` beside this module, the same bytes in the wheel and on disk. It is
written inside the project only, at the client's own project skill folder, as each client's
documentation names it:

    claude-code  .claude/skills/poisson-setup/SKILL.md
    codex        .agents/skills/poisson-setup/SKILL.md
    cursor       .cursor/skills/poisson-setup/SKILL.md

A client with no project skill folder (`generic`) is given the text to print, and nothing is
written. The same bytes again are "already installed"; other bytes are refused unless `--repair`.
"""

from __future__ import annotations

import os
from importlib import resources
from pathlib import Path

NAME = "poisson-setup"
PATHS: dict[str, tuple[str, ...]] = {
    "claude-code": (".claude", "skills", NAME, "SKILL.md"),
    "codex": (".agents", "skills", NAME, "SKILL.md"),
    "cursor": (".cursor", "skills", NAME, "SKILL.md"),
}


def data() -> bytes:
    """The skill's bytes, as the wheel carries them."""
    return (resources.files(__name__) / "SKILL.md").read_bytes()


def path_for(top: str | os.PathLike[str], client: str) -> Path | None:
    parts = PATHS.get(client)
    return None if parts is None else Path(top).joinpath(*parts)


def state(top: str | os.PathLike[str], client: str) -> str:
    """`"absent"`, `"same"` or `"different"`: what is at the client's skill path now."""
    file = path_for(top, client)
    if file is None:
        return "absent"
    try:
        with open(file, "rb") as handle:
            held = handle.read()
    except FileNotFoundError:
        return "absent"
    return "same" if held == data() else "different"


def write(top: str | os.PathLike[str], client: str) -> Path:
    """Write the skill's bytes at the client's skill path, through one rename in its folder."""
    file = path_for(top, client)
    assert file is not None
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(f".{file.name}.{os.getpid()}.tmp")
    with open(temporary, "wb") as handle:
        handle.write(data())
    os.replace(temporary, file)
    return file
