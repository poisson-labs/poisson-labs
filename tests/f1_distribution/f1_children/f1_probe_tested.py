"""Import `poisson_labs._tested` and say what that did beyond importing `poisson_labs` (F1.30).

    python -I -S -B f1_probe_tested.py FOLDER

FOLDER holds the package (an unpacked wheel). Prints one JSON object: the modules the import
loaded, every environment variable it read, every file it opened but its own source, every
connection it tried, and `TESTED`.
"""

import json
import os
import sys

folder = os.path.realpath(sys.argv[1])
sys.dont_write_bytecode = True
sys.path.insert(0, folder)
import poisson_labs  # noqa: E402

seen = {"opened": [], "connections": [], "environment": []}
own = os.path.join(folder, "poisson_labs", "_tested.py")
real_get = os.environ.__class__.__getitem__
watching = False


def hook(event, args):
    if not watching:
        return
    if event == "open" and not isinstance(args[0], int):
        path = os.path.realpath(os.fsdecode(args[0]))
        if path != own and not (path.endswith(".pyc") and os.path.basename(path).startswith("_tested.")):
            seen["opened"].append(path)
    elif event.startswith("socket."):
        seen["connections"].append(event)


class Watched(dict):
    def __getitem__(self, key):
        seen["environment"].append(str(key))
        return dict.__getitem__(self, key)

    def get(self, key, default=None):
        seen["environment"].append(str(key))
        return dict.get(self, key, default)


sys.addaudithook(hook)
os.environ = Watched(os.environ)
before = set(sys.modules)
watching = True
import poisson_labs._tested as tested  # noqa: E402

watching = False
print(json.dumps({"loaded": sorted(set(sys.modules) - before), "tested": tested.TESTED, **seen}, default=list))
