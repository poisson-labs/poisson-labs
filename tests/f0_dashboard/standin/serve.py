"""Serve the stand-in API by hand, to look at the dashboard in a browser.

    PYTHONPATH=src python tests/f0_dashboard/standin/serve.py [--scene base|behind|worded] [--port 7879] [--files FOLDER]

It prints a link with a one-time code. Nothing is written and nothing is spent. Ctrl-C stops it.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import api  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scene", default="base", choices=("base", "behind", "worded"))
    parser.add_argument("--port", type=int, default=7879)
    parser.add_argument("--files", type=Path, default=None, help="the dashboard's folder; default the package's own")
    args = parser.parse_args()
    files = args.files
    if files is None:
        import poisson_labs

        files = Path(poisson_labs.__file__).resolve().parent / "dashboard"
    standin = api.Standin(files, args.scene, args.port).start()
    print(f"the stand-in serves {files} at {standin.origin}")
    print(f"open {standin.origin}/?code={standin.code()}")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        standin.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
