"""`poisson results preview NAME` and `poisson results format`: what a result record holds.

A result record is what the lab would send to Poisson Cloud for one comparison, baseline or run.
The lab's local server builds it on this machine, by allowlist, and never sends it. These two
commands are how a person reads it: `preview` prints the record of one named result exactly as
the server builds it, from this folder's own system, and `format` prints the record's published format, every field with what
it is and where it comes from, and what never leaves.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from urllib.parse import quote

USAGE = "poisson results preview NAME | poisson results format"
NOT_REACHED = "The lab's local server could not be reached. Run poisson up, then try again."
NOT_KNOWN = "This folder's system is not on the local server yet. Run poisson setup, then try again."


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
    # The result is the one of the system this folder is in. In a folder of no system there is
    # none to ask with, and the server finds the result by its name or id alone.
    from poisson_labs import cli

    setup = cli._find_setup(os.getcwd())
    system = None if setup is None else lab.system_of(os.path.dirname(setup))
    if setup is not None and system is None:
        sys.stderr.write(f"poisson results: {NOT_KNOWN}\n")
        return 1
    asked = "" if system is None else f"?system={quote(system, safe='')}"
    try:
        reply = lab.get(f"/results/{quote(args[1], safe='')}/preview{asked}")
    except OSError:
        sys.stderr.write(f"poisson results: {NOT_REACHED}\n")
        return 1
    if not reply.ok or not reply.text:
        sys.stderr.write(f"poisson results: {reply.sentence()}\n")
        return 1
    # The record as the server built it, character for character: nothing is sent anywhere.
    sys.stdout.write(reply.text if reply.text.endswith("\n") else reply.text + "\n")
    return 0
