"""`poisson results preview NAME`, `poisson results format` and `poisson results write`: what a
result record holds.

A result record is what the lab would send to Poisson Cloud for one comparison, baseline or run.
The lab's local server builds it on this machine, by allowlist, and never sends it. These
commands are how a person reads it: `preview` prints the record of one named result exactly as
the server builds it, from this folder's own system, and `format` prints the record's published format, every field with what
it is and where it comes from, and what never leaves. `write` puts the record of each run of one
Break hunt into a folder, each a file, for a program that reads records from files.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import quote

USAGE = "poisson results preview NAME | poisson results format | poisson results write --hunt NAME --to FOLDER"
WRONG = f"poisson results: preview NAME, format, or write --hunt NAME --to FOLDER. usage: {USAGE}"
NOT_REACHED = "The lab's local server could not be reached. Run poisson up, then try again."
NOT_KNOWN = "This folder's system is not on the local server yet. Run poisson setup, then try again."
NO_SETUP = "This folder holds no poisson.toml."
CUT_SHORT = "This version of Break does not record whether a command on a hunt was cut short. The command's exit code says it."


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
    if args[:1] == ["write"]:
        return write(*_hunt_and_folder(args[1:]))
    if len(args) != 2 or args[0] != "preview" or args[1].startswith("-"):
        raise WrongLine(WRONG)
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


def _hunt_and_folder(args: list[str]) -> tuple[str, str]:
    """The values of `--hunt` and `--to`: each there once, in either order, and nothing beside them. A
    word that begins with a dash is an option and no value; after an equals sign it is as written."""
    held: dict[str, str] = {}
    words = iter(args)
    for word in words:
        option, given, value = word.partition("=")
        value = value if given else next(words, "")
        if option not in ("--hunt", "--to") or option in held or not value or (not given and value.startswith("-")):
            raise WrongLine(WRONG)
        held[option] = value
    if len(held) != 2:
        raise WrongLine(WRONG)
    return held["--hunt"], held["--to"]


def _no(line: str) -> int:
    sys.stderr.write(f"poisson results: {line}\n")
    return 1


def write(hunt_name: str, to: str) -> int:
    """The record of each run of one hunt, each a file whose bytes are the server's answer. Every
    record is fetched, and every file that is there is looked at, before one is written. A hunt that
    is not whole is written as it is: only the command that ran it knows how it ended."""
    from poisson_labs import cli
    from poisson_labs.runs import _hunts as hunts
    from poisson_labs.server import _wire as wire
    from poisson_labs.server import client as lab_client

    setup = cli._find_setup(os.getcwd())
    if setup is None:
        return _no(NO_SETUP)
    folder = Path(setup).parent
    hunt = hunts.hunt_named(folder, hunt_name)
    if hunt is None:
        return _no(f"there is no hunt named {hunt_name} in {hunts.output_name(folder)}.")
    found, unread = hunts.runs_of(hunt)
    if unread:
        # A run with no manifest to read has no name to ask the server by, and nor has a store.
        return _no(f"{unread[0]}: {wire.SENTENCES['refused', 'hunt_damaged']}")
    if not found:
        return _no(f"the hunt {hunt_name} holds no run yet.")
    lab = lab_client.started("cli", tell=lambda line: sys.stderr.write(f"poisson results: {line}\n"))
    if lab is None:
        return _no(NOT_REACHED)
    system = lab.system_of(folder)
    if system is None:
        return _no(NOT_KNOWN)
    records: dict[str, bytes] = {}
    said: dict[str, str] = {}
    # In the order Break runs its stages.
    for run in sorted(found, key=lambda one: (hunts.STAGES.index(one.stage) if one.stage else len(hunts.STAGES), one.prove_id)):
        name = run.name(system)
        try:
            # The hunt is named: a copy of its folder holds runs of the same names.
            reply = lab.get(f"/results/{quote(name, safe='')}/preview?system={quote(system, safe='')}&hunt={quote(hunt.name, safe='')}")
        except OSError:
            return _no(NOT_REACHED)
        if not reply.ok:
            return _no(f"{run.prove_id}: {reply.sentence()}")
        (record,) = reply.body["runs"]
        records[f"{name}.json"] = reply.raw
        said[f"{name}.json"] = f"{record['hunt']['stage']}, {_counted(len(record['rows']), 'run')}"
    there = set()
    try:
        for file, data in records.items():
            path = Path(to, file)
            if os.path.lexists(path):
                if not path.is_file() or path.read_bytes() != data:
                    return _no(f"{os.path.join(to, file)} is there and holds something else. Nothing was written. Give another folder.")
                there.add(file)
        _put(Path(to), {file: data for file, data in records.items() if file not in there})
    except (OSError, ValueError):
        return _no(f"{to} is not a folder that can be written to. Nothing was written. Give another folder.")
    sys.stdout.write(f"wrote {_counted(len(records) - len(there), 'record')} to {to}\n")
    for file, line in said.items():
        sys.stdout.write(f"  {file}   {line}{', already there' if file in there else ''}\n")
    sys.stdout.write(f"{CUT_SHORT}\n")
    return 0


def _counted(number: int, what: str) -> str:
    return f"{number} {what}{'' if number == 1 else 's'}"


def _put(folder: Path, records: dict[str, bytes]) -> None:
    """Write each file whole: all of them under hidden names first, then each moved into place. No
    file of these is there before. A write that fails leaves none of them; one that is ended part
    way leaves no part of a record under a record's name, and the next one writes over the hidden
    files it left."""
    folder.mkdir(parents=True, exist_ok=True)
    parts = {folder / f".{file}.part": folder / file for file in records}
    moved: list[Path] = []
    try:
        for part, data in zip(parts, records.values(), strict=True):
            part.write_bytes(data)
        for part, file in parts.items():
            os.replace(part, file)
            moved.append(file)
    except OSError:
        for file in moved:
            file.unlink(missing_ok=True)
        raise
    finally:
        for part in parts:
            part.unlink(missing_ok=True)
