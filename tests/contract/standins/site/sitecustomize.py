"""In a child process, the stand-in Prove and Trace are the ones installed beside the lab.

The lab looks for both in its own environment before it looks on `PATH`, and the environment the
tests run in holds the real ones. `POISSON_STANDIN_BESIDE` names the folder a rig put its
stand-ins in; `local_server.py` does the same for a server in the test's own process. It does
nothing when the variable is not set.
"""

import os
import sysconfig

_beside = os.environ.get("POISSON_STANDIN_BESIDE")
if _beside:
    _real = sysconfig.get_path

    def _get_path(name, *args, **kwargs):
        return _beside if name == "scripts" else _real(name, *args, **kwargs)

    sysconfig.get_path = _get_path
