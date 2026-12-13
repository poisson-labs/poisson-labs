"""The `poisson-break` command where F17's tests put one: it writes its command line down in the
tools' `commands.jsonl` and refuses, exit 2. No Break command runs in F17 (Break is read through
`poisson_break.reapply`, never run as a command), so a build that runs one is seen doing it."""

import json
import os
import sys
from pathlib import Path

if __name__ == "__main__":
    with open(Path(os.environ.get("POISSON_STANDIN_HOME", ".")) / "commands.jsonl", "a", encoding="utf-8") as out:
        out.write(json.dumps({"tool": "poisson-break", "argv": sys.argv[1:], "cwd": os.getcwd()}) + "\n")
    sys.stderr.write("error: F17's tests run no Break command\n")
    sys.exit(2)
