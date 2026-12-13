"""Put first on the look's import path by its tests, this watches the look's own process and
every Python it starts, and changes nothing the look does unless a test asks:

- `KD_NETOFF_LOG`: the network is made to raise, as `../../netoff/sitecustomize.py` does it;
- `KD_LOOK_REQUESTS`: every HTTP request the process sends (the look's calls to its own local
  server) is written down: method, host, port, path, headers and body;
- `KD_LOOK_FAIL_ON=<pattern>`: the look's own first request whose `METHOD path` matches raises a
  `RuntimeError` in the look's own process, as a failure nobody expected would;
- `KD_LOOK_STDIN`: every read of standard input is written down, with what was read.

It reads no key and calls nothing.
"""

import json
import os
import sys

_NETOFF = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "netoff", "sitecustomize.py")
if os.environ.get("KD_NETOFF_LOG") and os.path.isfile(_NETOFF):
    with open(_NETOFF, encoding="utf-8") as _f:
        exec(compile(_f.read(), _NETOFF, "exec"), {"__name__": "kd_netoff", "__file__": _NETOFF})  # noqa: S102

#: Whether this process is the look itself (`python -m poisson_labs look …`), not a tool it started.
_LOOK = "poisson_labs" in getattr(sys, "orig_argv", []) and "look" in getattr(sys, "orig_argv", [])
_REQUESTS = os.environ.get("KD_LOOK_REQUESTS")
_FAIL_ON = os.environ.get("KD_LOOK_FAIL_ON") if _LOOK else None
_STDIN = os.environ.get("KD_LOOK_STDIN") if _LOOK else None


def _note(path, doc):
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(doc) + "\n")
    except OSError:
        pass


if _REQUESTS or _FAIL_ON:
    import http.client
    import re

    _real = http.client.HTTPConnection.request
    _count = [0]
    _failed = []

    def _request(self, method, url, body=None, headers=None, **more):
        _count[0] += 1
        if _REQUESTS:
            text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else (body if isinstance(body, str) else None)
            _note(_REQUESTS, {"pid": os.getpid(), "look": _LOOK, "n": _count[0], "method": method, "host": self.host, "port": self.port, "path": url,
                              "headers": {str(k): str(v) for k, v in dict(headers or {}).items()}, "body": text})
        if _FAIL_ON and not _failed and re.search(_FAIL_ON, f"{method} {url}"):
            _failed.append(1)
            raise RuntimeError("planted: a failure the look did not expect")
        return _real(self, method, url, body=body, headers=headers or {}, **more)

    http.client.HTTPConnection.request = _request

if _STDIN:
    class _Watched:
        def __init__(self, real):
            self._real = real

        def _seen(self, how, got):
            _note(_STDIN, {"pid": os.getpid(), "how": how, "got": got if isinstance(got, str) else repr(got)})
            return got

        def read(self, *a):
            return self._seen("read", self._real.read(*a))

        def readline(self, *a):
            return self._seen("readline", self._real.readline(*a))

        def readlines(self, *a):
            return self._seen("readlines", self._real.readlines(*a))

        def __iter__(self):
            for line in self._real:
                yield self._seen("iter", line)

        def __next__(self):
            return self._seen("next", next(self._real))

        def __getattr__(self, name):
            return getattr(self._real, name)

    if sys.stdin is not None:
        sys.stdin = _Watched(sys.stdin)
