"""Put first on the look's import path by its tests, this watches the look's own process and
every Python it starts, and changes nothing the look does unless a test asks:

- `KD_NETOFF_LOG`: the network is made to raise, as `../../netoff/sitecustomize.py` does it;
- `KD_LOOK_REQUESTS`: every HTTP request the process sends (the look's calls to its own local
  server) is written down: method, host, port, path, headers and body;
- `KD_LOOK_FAIL_ON=<pattern>`: the look's own first request whose `METHOD path` matches raises a
  `RuntimeError` in the look's own process, as a failure nobody expected would;
- `KD_LOOK_STDIN`: every read of standard input is written down, with what was read;
- `KD_LOOK_HOLD=<pattern>`: the look's own k-th request whose `METHOD path` matches leaves a file
  `held-<k>` in `$KD_LOOK_CONTROL` and waits, before it is sent, for as long as a file `hold-<k>`
  is there: a test looks at what is on the screen before the request the look is about to make.
- `KD_LOOK_ALTER=<file>`: a JSON list of `{"on": pattern, "set": {key: value}}`. The answer the
  look reads to each of its own requests whose `METHOD path` matches is given with those
  top-level keys set, as if the server had returned them. The server itself is not touched.
- `KD_LOOK_DROP={"on": pattern, "from": n, "times": k}`: of the look's own requests whose
  `METHOD path` matches, the n-th and the k - 1 after it get no answer: the connection is reset.
- `KD_LOOK_UNREAD={"on": pattern, "from": n, "times": k}`: the same requests reach the server, and
  the look reads a 503 in place of each answer. With `"once": path`, they are counted from when
  there is a file at that path.

Every request written down carries the time it was about to be sent (`at`, `time.time()`).

It reads no key and calls nothing. The stand-in Prove is the one installed beside the lab, as in
the contract tests' own children (`POISSON_STANDIN_BESIDE`).
"""

import json
import os
import sys

_NETOFF = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "netoff", "sitecustomize.py")
if os.environ.get("KD_NETOFF_LOG") and os.path.isfile(_NETOFF):
    with open(_NETOFF, encoding="utf-8") as _f:
        exec(compile(_f.read(), _NETOFF, "exec"), {"__name__": "kd_netoff", "__file__": _NETOFF})  # noqa: S102

_BESIDE = os.path.join(os.path.abspath(__file__).rsplit(os.sep, 5)[0], "contract", "standins", "site", "sitecustomize.py")
with open(_BESIDE, encoding="utf-8") as _f:
    exec(compile(_f.read(), _BESIDE, "exec"), {"__name__": "standin_beside", "__file__": _BESIDE})  # noqa: S102

#: Whether this process is the look itself (`python -m poisson_labs look …`, or the demo by its
#: own first word, `python -m poisson_labs demo …`), not a tool it started.
_ARGV = list(getattr(sys, "orig_argv", []))
_WORDS = _ARGV[_ARGV.index("poisson_labs") + 1:] if "poisson_labs" in _ARGV else []
_LOOK = "look" in _WORDS or _WORDS[:1] == ["demo"]
_REQUESTS = os.environ.get("KD_LOOK_REQUESTS")
_FAIL_ON = os.environ.get("KD_LOOK_FAIL_ON") if _LOOK else None
_STDIN = os.environ.get("KD_LOOK_STDIN") if _LOOK else None
_HOLD = os.environ.get("KD_LOOK_HOLD") if _LOOK else None
_CONTROL = os.environ.get("KD_LOOK_CONTROL")
_ALTER = os.environ.get("KD_LOOK_ALTER") if _LOOK else None
_DROP = json.loads(os.environ.get("KD_LOOK_DROP") or "null") if _LOOK else None
_UNREAD = json.loads(os.environ.get("KD_LOOK_UNREAD") or "null") if _LOOK else None


def _note(path, doc):
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(doc) + "\n")
    except OSError:
        pass


if _REQUESTS or _FAIL_ON or _HOLD or _ALTER or _DROP or _UNREAD:
    import http.client
    import re
    import time

    _real = http.client.HTTPConnection.request
    _count = [0]
    _failed = []
    _held = [0]
    _dropped = [0]

    def _request(self, method, url, body=None, headers=None, **more):
        _count[0] += 1
        self._kd_asked = f"{method} {url}"
        if _HOLD and _CONTROL and re.search(_HOLD, f"{method} {url}"):
            _held[0] += 1
            with open(os.path.join(_CONTROL, f"held-{_held[0]}"), "w", encoding="utf-8") as f:
                f.write(f"{method} {url}")
            while os.path.exists(os.path.join(_CONTROL, f"hold-{_held[0]}")):
                time.sleep(0.02)
        if _REQUESTS:
            text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else (body if isinstance(body, str) else None)
            _note(_REQUESTS, {"pid": os.getpid(), "look": _LOOK, "n": _count[0], "at": time.time(), "method": method, "host": self.host, "port": self.port, "path": url,
                              "headers": {str(k): str(v) for k, v in dict(headers or {}).items()}, "body": text})
        if _FAIL_ON and not _failed and re.search(_FAIL_ON, f"{method} {url}"):
            _failed.append(1)
            raise RuntimeError("planted: a failure the look did not expect")
        if _DROP and re.search(_DROP["on"], f"{method} {url}"):
            _dropped[0] += 1
            if _DROP["from"] <= _dropped[0] < _DROP["from"] + _DROP["times"]:
                raise ConnectionResetError(54, "Connection reset by peer")
        return _real(self, method, url, body=body, headers=headers or {}, **more)

    http.client.HTTPConnection.request = _request

if _ALTER:
    _answer = http.client.HTTPConnection.getresponse

    def _getresponse(self, *a, **k):
        reply = _answer(self, *a, **k)
        asked = getattr(self, "_kd_asked", "")
        try:
            with open(_ALTER, encoding="utf-8") as f:
                rules = [rule for rule in json.load(f) if re.search(rule["on"], asked)]
        except (OSError, ValueError):
            rules = []
        if rules:
            raw = reply.read()
            try:
                doc = json.loads(raw)
                for rule in rules:
                    doc.update(rule["set"])
                raw = json.dumps(doc).encode("utf-8")
            except (ValueError, AttributeError):
                pass
            reply.read = lambda *a, **k: raw
        return reply

    http.client.HTTPConnection.getresponse = _getresponse

if _UNREAD:
    _given = http.client.HTTPConnection.getresponse
    _unread = [0]

    def _getunread(self, *a, **k):
        reply = _given(self, *a, **k)
        if re.search(_UNREAD["on"], getattr(self, "_kd_asked", "")) and os.path.exists(_UNREAD.get("once", os.sep)):
            _unread[0] += 1
            if _UNREAD["from"] <= _unread[0] < _UNREAD["from"] + _UNREAD["times"]:
                reply.read()
                reply.status = 503
                reply.read = lambda *a, **k: b""
        return reply

    http.client.HTTPConnection.getresponse = _getunread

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
