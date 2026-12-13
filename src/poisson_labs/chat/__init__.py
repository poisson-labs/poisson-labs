"""The lab's terminal chat: what `poisson` typed alone opens.

A conversation about a developer's system, in the terminal's own scrollback. It always lists
six commands: `/downstream`, `/model`, `/learn`, `/doctor`, `/help` and `/exit`. Free text gets
the closest command when there is no model, and with one, one call to choose a command and one
to word a sentence under the tool's lines. The commands that read results, plan runs and set
the send setting are listed once the lab's local server answers for them.

How it opens:

- standard input and output both a terminal that takes colour: the chat, drawn;
- standard input a terminal, and output a pipe, `NO_COLOR` set or `TERM=dumb`: the same facts
  in plain lines, with no escape sequence of any kind;
- standard input not a terminal: script mode. Each line read is one turn, answered in plain
  lines, and the end of input ends the chat.

It depends on the standard library only. The words layer, the model access and the downstream
layer are imported when a session needs them, never when this module is.
"""

from __future__ import annotations

import os
import sys

__all__ = ["main"]


def _terminal(stream: object) -> bool:
    try:
        return bool(stream.isatty())  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        return False


def main(folder: str) -> int:
    """Open the chat acting in `folder`, an absolute path. Gives the exit code: 0 when it was
    left with `/exit`, Ctrl-D or the end of input, 130 when it was left with Ctrl-C."""
    from ._screen import Drawn, Plain, Writer
    from ._session import Session

    environ = os.environ
    writer = Writer()
    typed = _terminal(sys.stdin)
    colour = _terminal(sys.stdout) and not environ.get("NO_COLOR") and environ.get("TERM", "dumb") not in ("dumb", "")
    out = Drawn(writer, environ) if typed and colour else Plain(writer, script=not typed)
    return Session(folder, out, environ).run()
