"""Runs a command and keeps a copy of every byte it writes.

    python f6_tee.py OUT ERR COMMAND [ARG ...]

Standard input is the command's own. Every byte the command writes to standard output is passed
on unchanged and also appended to OUT; its standard error goes to ERR. F6.3 reads both files:
an MCP client shows a test the messages it parsed, not the bytes that came down the pipe.
"""

from __future__ import annotations

import os
import subprocess
import sys


def main() -> int:
    out_path, err_path, *command = sys.argv[1:]
    with open(out_path, "ab", buffering=0) as out, open(err_path, "ab", buffering=0) as err:
        child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=err)
        assert child.stdout is not None
        while True:
            chunk = os.read(child.stdout.fileno(), 65536)
            if not chunk:
                break
            out.write(chunk)
            os.write(1, chunk)
        return child.wait()


if __name__ == "__main__":
    raise SystemExit(main())
