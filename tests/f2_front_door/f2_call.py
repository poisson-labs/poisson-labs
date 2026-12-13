"""One of the three ways F2's tests start the command: `poisson_labs.cli:main` called with an
argument list.

    python f2_call.py doctor --json

The exit code is the value `main` returns, or the code it exits with.
"""

from __future__ import annotations

import sys

if __name__ == "__main__":
    from poisson_labs.cli import main

    raise SystemExit(main(sys.argv[1:]))
