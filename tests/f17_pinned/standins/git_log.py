"""Writes down one git command line and its working folder, for `World.watch_git`. The real git
is run by the wrapper beside it, after this."""

import json
import os
import sys

with open(sys.argv[1], "a", encoding="utf-8") as log:
    log.write(json.dumps({"argv": sys.argv[2:], "cwd": os.getcwd()}) + "\n")
