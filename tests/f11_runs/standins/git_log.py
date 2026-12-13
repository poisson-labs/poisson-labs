"""Write one git command line and its working folder down, for F11's watch on git. The real
git runs after this, from the same shell line."""

import json
import os
import sys

with open(sys.argv[1], "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[2:], "cwd": os.getcwd()}) + "\n")
