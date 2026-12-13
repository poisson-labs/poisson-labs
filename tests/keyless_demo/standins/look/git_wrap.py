"""Put before the real `git` by a shim, this writes down each git command line the look's side
runs (its arguments, its working folder, and the two variables that switch optional locks and the
global settings), does what a test scripted, and then becomes the real git (one process, as git
itself is, so that whoever ends the command ends all of it).

`$1` is the test's control folder, `$2` the real git; the rest is git's own command line. `git.json` there may hold
`{"fail": "<verb>", "line": "<git's last line>"}` (that verb is refused, exit 128, and the real
git is not run) and `{"hold": "<verb>"}` (that verb waits while a file `hold-git` is there, having
left `arrived-git`).
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

TAKES = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env")


def verb_of(argv: list[str]) -> str | None:
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in TAKES and i + 1 < len(argv):
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            return a
    return None


def main() -> int:
    control, real, argv = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
    verb = verb_of(argv)
    with open(control / "git.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"argv": argv, "cwd": os.getcwd(), "verb": verb, "optional_locks": os.environ.get("GIT_OPTIONAL_LOCKS"),
                            "global": os.environ.get("GIT_CONFIG_GLOBAL"), "nosystem": os.environ.get("GIT_CONFIG_NOSYSTEM")}) + "\n")
    try:
        how = json.loads((control / "git.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        how = {}
    if how.get("hold") == verb:
        (control / "arrived-git").write_text(str(os.getpid()), encoding="utf-8")
        while (control / "hold-git").exists():
            time.sleep(0.05)
    if how.get("fail") == verb:
        sys.stderr.write(str(how.get("line") or "fatal: the planted refusal") + "\n")
        return 128
    os.execv(real, [real, *argv])
    return 0


if __name__ == "__main__":
    sys.exit(main())
