"""A stand-in for `uvx`, for running the prompt's own commands as the prompt writes them with no
package index: it takes uvx's options as written (`--isolated`, `--no-config`, `--from SPEC`),
writes down what it was given and the two uv variables it was run under, and runs the lab's own
`poisson` from this test run's Python. It installs nothing, fetches nothing and writes nowhere
but the test's control folder (`$KD_LOOK_CONTROL/uvx.jsonl`). It is not uv: what real uv writes,
and where, is the fresh-machine test's to measure (KD.50).
"""

from __future__ import annotations

import json
import os
import sys


def main() -> int:
    argv = sys.argv[1:]
    seen = {"argv": list(argv), "cwd": os.getcwd(), "UV_CACHE_DIR": os.environ.get("UV_CACHE_DIR"),
            "UV_PYTHON_INSTALL_DIR": os.environ.get("UV_PYTHON_INSTALL_DIR"), "pid": os.getpid()}
    control = os.environ.get("KD_LOOK_CONTROL")
    if control:
        with open(os.path.join(control, "uvx.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(seen) + "\n")
    if argv == ["--version"]:
        sys.stdout.write("uvx 0.0.0 (a stand-in)\n")
        return 0
    rest, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a in ("--isolated", "--no-config"):
            i += 1
        elif a == "--from" and i + 1 < len(argv):
            i += 2
        else:
            rest = argv[i:]
            break
    if rest[:1] != ["poisson"]:
        sys.stderr.write("the stand-in uvx runs poisson only\n")
        return 2
    os.execv(sys.executable, [sys.executable, "-m", "poisson_labs", *rest[1:]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
