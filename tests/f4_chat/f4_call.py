"""One of the three ways F4's tests start `poisson`: `poisson_labs.cli:main` called with an
argument list.

    python f4_call.py --dir FOLDER

The exit code is the value `main` returns, or the code it exits with.
"""

from __future__ import annotations

import sys

if __name__ == "__main__":
    from poisson_labs.cli import main

    raise SystemExit(main(sys.argv[1:]))
