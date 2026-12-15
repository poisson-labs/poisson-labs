"""Say whether a change touches what the team image jobs test.

    git diff --name-only BASE HEAD | python .github/lanes/team_image_paths.py

Reads changed paths on standard input, one a line, as git prints them from the top of the
checkout. Prints each path that bears on the team image or its lane under the line
`team image: yes`, or `team image: no` alone, and exits 0 either way.

CI runs the team image jobs on a pull request only when this says yes: they build the image for
two CPU types and run its lane on a Docker Engine of its own, which costs far more runner time
than a folder's tests, and most pull requests change nothing the image holds.

The image is made from the lab's own wheel (`src/`, `pyproject.toml`, `README.md` with its
tested-with table, the licence files), from `team/`, and, in the build CI makes, from the shared
contract tests' stand-in tools and fixture (`tests/contract/`, `contract-tests/`). Its lane is
`tests/f14_team`, which serves the fixture through the loader in `tests/contract/` and lays its
systems down with the sandbox makers in `examples/`. The workflow and the scripts beside this
one decide how all of it is run.
"""

from __future__ import annotations

import sys

#: A folder, with its trailing slash, holds every path below it; any other entry is one file.
PATHS = (
    "team/",
    "src/",
    "tests/f14_team/",
    "tests/contract/",
    "contract-tests/",
    "examples/team-sandbox/",
    "examples/downstream-sandbox/",
    ".github/workflows/ci.yml",
    ".github/lanes/",
    "pyproject.toml",
    "README.md",
    "LICENSE",
    "NOTICE",
)


def bears(path: str) -> bool:
    """Whether one changed path is among what the team image jobs test."""
    return any(path.startswith(held) if held.endswith("/") else path == held for held in PATHS)


def main() -> int:
    found = [path for path in (line.strip() for line in sys.stdin) if path and bears(path)]
    print(f"team image: {'yes' if found else 'no'}")
    for path in found:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
