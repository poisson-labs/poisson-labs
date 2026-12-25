"""git on a machine whose own attributes file holds a rule.

git reads the machine's attributes file from the place it was built with, which no test may write.
This stands in for it: the file is named just before the command, where nothing the caller said
before it can take it back, unless the caller switched the machine's file off as git's own
documentation says to (`GIT_ATTR_NOSYSTEM`).

    git_machine.py <the real git> <the machine's attributes file> <git's arguments>
"""

from __future__ import annotations

import os
import sys

TAKES_A_WORD = ("-c", "-C", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env")


def main(argv: list[str]) -> None:
    git, attributes, words = argv[0], argv[1], argv[2:]
    if os.environ.get("GIT_ATTR_NOSYSTEM", "").lower() not in ("1", "true", "yes", "on"):
        at = 0
        while at < len(words) and words[at].startswith("-"):
            at += 2 if words[at] in TAKES_A_WORD else 1
        words[at:at] = ["-c", f"core.attributesFile={attributes}"]
    os.execv(git, [git, *words])


if __name__ == "__main__":
    main(sys.argv[1:])
