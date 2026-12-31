"""The setup skill `poisson mcp install --skill` writes.

One Markdown file, `SKILL.md` beside this module, the same bytes in the wheel and on disk. It is
written inside the project only, at the client's own project skill folder, as each client's
documentation names it, and only where every folder of that path is inside the project too:

    claude-code  .claude/skills/poisson-setup/SKILL.md
    codex        .agents/skills/poisson-setup/SKILL.md
    cursor       .cursor/skills/poisson-setup/SKILL.md

A client with no project skill folder (`generic`) is given the text to print, and nothing is
written. The same bytes again are "already installed"; other bytes are refused unless `--repair`.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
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


def outside(top: str | os.PathLike[str], parts: Sequence[str], *, below: str | os.PathLike[str] | None = None) -> str | None:
    """The first of a path's parts that is not inside the project, written from its first part
    with `/`; `None` when each of them is. The path starts at the project's top, or at the folder
    `below`. A part that is not there yet is inside when the ones above it are."""
    real = os.path.realpath(top)
    at = os.fspath(top if below is None else below)
    for n, part in enumerate(parts, start=1):
        at = os.path.join(at, part)
        if not (os.path.realpath(at) + os.sep).startswith(real.rstrip(os.sep) + os.sep):
            return "/".join(parts[:n])
    return None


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
    """Write the skill's bytes at the client's skill path, through one rename in its folder. A
    path that is not inside the project raises `OSError`, and nothing is written."""
    file = path_for(top, client)
    assert file is not None
    if outside(top, PATHS[client]) is not None:
        raise OSError("the skill's path is not inside the project")
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(f".{file.name}.{os.getpid()}.tmp")
    with open(temporary, "wb") as handle:
        handle.write(data())
    os.replace(temporary, file)
    return file
