"""How the tests of signing in start the lab's command: `poisson_labs.cli:main` with the arguments
of the command line, in a process of its own.

    python f3_call.py login
"""

from __future__ import annotations

import sys

if __name__ == "__main__":
    from poisson_labs.cli import main

    raise SystemExit(main(sys.argv[1:]))
