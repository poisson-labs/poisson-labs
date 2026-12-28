"""The engine that says which agent a folder holds, asked as the server asks it, and the
programs it starts while it answers."""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import f11_world

from poisson_labs.server import engines

#: The git commands that may be asked while a version is worked out.
READS = {"rev-parse", "ls-files", "ls-tree", "cat-file"}


def said(folder: Path) -> Any:
    """The engine's answer for a folder: the document, or a word."""
    assert engines.identity is not None, "the server has no engine that says which agent a folder holds"
    return engines.identity(folder)


def identity(folder: Path) -> dict[str, Any]:
    held = said(folder)
    assert isinstance(held, dict), f"the folder has no agent version: {held}"
    return held


@contextmanager
def started() -> Iterator[list[list[str]]]:
    """Every program this thread starts, by its command line."""
    ran: list[list[str]] = []
    on, thread = [True], threading.get_ident()

    def hook(event: str, args: tuple[Any, ...]) -> None:
        if on and event == "subprocess.Popen" and threading.get_ident() == thread:
            ran.append([os.fsdecode(one) for one in args[1]])
        elif on and event in ("os.system", "os.posix_spawn", "os.exec") and threading.get_ident() == thread:
            ran.append([event, str(args[0])])

    sys.addaudithook(hook)
    try:
        yield ran
    finally:
        on.clear()


def verbs(ran: list[list[str]]) -> list[str | None]:
    """The git command of each line. A line that is not git's is the test's failure."""
    for argv in ran:
        assert os.path.basename(argv[0]) == "git", f"another program was started: {argv}"
    return [f11_world.git_verb(argv[1:], "")[0] for argv in ran]
