"""The fix plans' stand-in for the `poisson-trace` command. It reads no trace, calls no model and spends
nothing.

`fix-check OLD NEW --store S --event E [--event E …] --failing-from RUN --max-mde M --json` prints
the document a test chose (`data/f15/trace.json`: `{"document": <a file under documents/>, "exit":
<code>}`), byte for byte as the file holds it, and exits with that code. Trace's own codes
(Trace at 7ce655c): 0, an answer; 2, the answer *too small to tell*; 1, a refusal, whose sentence
is the last line on standard error and which prints no document.

Every other verb (`where`, `compare`) is handed to the server's own stand-in beside the loader,
so everything else the server asks of Trace is answered as it always was.

Every command line is written down with its working folder, in the loader's own record.
"""

from __future__ import annotations

import json
import os
import runpy
import sys
from pathlib import Path

HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
F15 = HOME / "data" / "f15"
TAKES = {"--store", "--event", "--failing-from", "--max-mde", "--inputs", "--alpha", "--seed", "--boot", "--config"}


def _record(argv: list[str]) -> None:
    with open(HOME / "commands.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"tool": "poisson-trace", "argv": argv, "cwd": os.getcwd()}) + "\n")


def fix_check(argv: list[str]) -> int:
    _record(argv)
    words, flags, given = [], set(), {}
    i = 1
    while i < len(argv):
        a = argv[i]
        name, eq, value = a.partition("=")
        if name in TAKES:
            if not eq:
                i += 1
                value = argv[i] if i < len(argv) else ""
            given.setdefault(name, []).append(value)
        elif a.startswith("--"):
            flags.add(a)
        else:
            words.append(a)
        i += 1
    if len(words) != 2:
        sys.stderr.write("error: fix-check takes two runs, the old one and the new one\n")
        return 2
    if "--json" not in flags:
        sys.stderr.write("error: the stand-in prints JSON only: pass --json\n")
        return 2
    if not given.get("--max-mde"):
        sys.stderr.write("error: fix-check needs --max-mde, the smallest drop it must be able to see\n")
        return 2
    how = json.loads((F15 / "trace.json").read_text(encoding="utf-8"))
    if how.get("stderr"):
        sys.stderr.write(how["stderr"])
    if how.get("document"):
        sys.stdout.buffer.write((F15 / "documents" / how["document"]).read_bytes())
        sys.stdout.flush()
    return int(how.get("exit", 0))


def main(argv: list[str]) -> int:
    if argv and argv[0] == "fix-check":
        return fix_check(argv)
    # Anything else is the loader's own stand-in's to answer; it writes its own record.
    theirs = os.environ["POISSON_F15_TRACE_STANDIN"]
    sys.argv = [theirs, *argv]
    try:
        runpy.run_path(theirs, run_name="__main__")
    except SystemExit as stop:
        return int(stop.code or 0)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
