"""The editor that `e` opens on a block of the setup file, or on the file."""

from __future__ import annotations

import os
import shlex
import shutil

#: What git opens too for a person who has named no editor.
DEFAULT = "vi"


def command() -> list[str] | None:
    """The words that start the person's editor: `$VISUAL`, else `$EDITOR`, else `vi`. `None` where
    that program is not on this machine, or the variable cannot be read as a command."""
    try:
        words = shlex.split(os.environ.get("VISUAL") or os.environ.get("EDITOR") or DEFAULT)
    except ValueError:
        return None
    return words if words and shutil.which(words[0]) else None
