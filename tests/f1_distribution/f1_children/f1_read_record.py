"""Read the lab's record of a checkout through F7's public name (F1.18).

    python f1_read_record.py SETUP_FILE

Run by the Python of the environment the wheel is installed in. Prints one JSON value.
"""

from __future__ import annotations

import json
import sys

from poisson_labs.downstream import read_registration

read = read_registration(sys.argv[1])
if read is None:
    print("null")
else:
    at = read.accepted_at
    print(json.dumps({
        "here": read.here,
        "repos": {name: str(folder) for name, folder in read.repos.items()},
        "setup_sha256": read.setup_sha256,
        "accepted_at": None if at is None else at.isoformat(),
        "utc_offset_seconds": None if at is None or at.utcoffset() is None else at.utcoffset().total_seconds(),
    }))  # fmt: skip
