"""A stand-in for `poisson-trace` that names its store as real Trace does.

The frozen stand-in beside the loader (`tests/contract/standins/trace_cli.py`) prints its stored
document for any `where` or `compare` command line, whatever store the line names. Real Trace
(0.2.0 onward) writes the store into the document as it was typed, twice: `prove.store`, and
the `--store` of the command under `next`. This one is put in front of the frozen stand-in by
`test_f0_no_machine_path.py`: it lets the frozen stand-in print, then writes the `--store` it
was given into those two places, and prints the document.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import re
import shlex
import sys
from pathlib import Path

FROZEN = Path(__file__).resolve().parents[1] / "contract" / "standins" / "trace_cli.py"


def _frozen() -> object:
    spec = importlib.util.spec_from_file_location("frozen_trace_cli", FROZEN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str]) -> int:
    frozen = _frozen()
    verb = next((a for a in argv if a in ("where", "compare")), None)
    store = next((argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--store"), None)
    if verb is None or store is None:
        return frozen.main(argv)
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = frozen.main(argv)
    if code != 0:
        sys.stdout.write(printed.getvalue())
        return code
    # The two places are rewritten in the text as printed, so that every number of the document
    # keeps the characters the frozen stand-in wrote.
    runs = [a for a in argv if not a.startswith("--") and a not in (verb, store)][:2]
    command = shlex.join(["poisson-trace", "compare" if verb == "where" else "fix-check", *runs, "--store", store])
    text = printed.getvalue()
    text, stores = re.subn(r'"store": "(?:[^"\\]|\\.)*"', lambda _: '"store": ' + json.dumps(store), text, count=1)
    text, nexts = re.subn(r'(?m)^  "next": "(?:[^"\\]|\\.)*"', lambda _: '  "next": ' + json.dumps(command), text, count=1)
    if (stores, nexts) != (1, 1):
        sys.stderr.write("the stored document has no `prove.store` and `next` to write the store into\n")
        return 3
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
