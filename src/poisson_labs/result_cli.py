"""`poisson results preview NAME` and `poisson results format`: what a result record holds.

A result record is what the lab would send to Poisson Cloud for one comparison, baseline or run.
The lab's local server builds it on this machine, by allowlist, and never sends it. These two
commands are how a person reads it: `preview` prints the record of one named result exactly as
the server builds it, and `format` prints the record's published format, every field with what
it is and where it comes from, and what never leaves.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from urllib.parse import quote

USAGE = "poisson results preview NAME | poisson results format"
NOT_REACHED = "The lab's local server could not be reached. Run poisson up, then try again."


class WrongLine(Exception):
    """The command line is wrong: the message is the one line said."""


def main(rest: Sequence[str]) -> int:
    args = list(rest)
    if args == ["format"]:
        # The format is the same text the server serves at /api/v1/results/format, and needs
        # no server to print.
        from poisson_labs.server import _result

        sys.stdout.write(_result.format_markdown())
        return 0
    if len(args) != 2 or args[0] != "preview" or args[1].startswith("-"):
        raise WrongLine(f"poisson results: preview NAME, or format. usage: {USAGE}")
    from poisson_labs.server import client as lab_client

    lab = lab_client.started("cli", tell=lambda line: sys.stderr.write(f"poisson results: {line}\n"))
    if lab is None:
        sys.stderr.write(f"poisson results: {NOT_REACHED}\n")
        return 1
    try:
        reply = lab.get(f"/results/{quote(args[1], safe='')}/preview")
    except OSError:
        sys.stderr.write(f"poisson results: {NOT_REACHED}\n")
        return 1
    if not reply.ok or not reply.text:
        sys.stderr.write(f"poisson results: {reply.sentence()}\n")
        return 1
    # The record as the server built it, character for character: nothing is sent anywhere.
    sys.stdout.write(reply.text if reply.text.endswith("\n") else reply.text + "\n")
    return 0
