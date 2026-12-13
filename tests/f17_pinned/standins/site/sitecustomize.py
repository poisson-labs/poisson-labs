"""What F17's tests put round a child process that may call `poisson_labs.pinned.check`.

- `POISSON_F17_SEAMS`, the folder `f17_seams.py` is in: the stand-ins behind `check`'s seams.
- `POISSON_F17_NO_NETWORK`: a connection to an address that is not this machine's, and looking a
  name up, raise.

Each does nothing when its variable is not set. The lab's code cannot tell it is there."""

import os
import sys

_folder = os.environ.get("POISSON_F17_SEAMS")
if _folder:
    if _folder not in sys.path:
        sys.path.append(_folder)
    try:
        import f17_seams

        f17_seams.hook()
    except Exception:  # noqa: BLE001 - a child still starts
        pass

if os.environ.get("POISSON_F17_NO_NETWORK"):
    import socket

    def _here(host):
        if isinstance(host, bytes):
            host = host.decode("ascii", "replace")
        return host is None or (isinstance(host, str) and (host.strip("[]").lower() in ("localhost", "::1", "") or host.startswith("127.")))

    _real = socket.socket

    class _Guarded(_real):
        def connect(self, address):
            if self.family in (socket.AF_INET, socket.AF_INET6) and not _here(address[0] if isinstance(address, tuple) else address):
                raise OSError("F17's tests let no call leave this machine")
            return super().connect(address)

    socket.socket = _Guarded
    _lookup = socket.getaddrinfo

    def _getaddrinfo(host, *args, **kwargs):
        if not _here(host):
            raise OSError("F17's tests let no call leave this machine")
        return _lookup(host, *args, **kwargs)

    socket.getaddrinfo = _getaddrinfo
