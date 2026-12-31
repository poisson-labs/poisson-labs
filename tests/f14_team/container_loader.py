"""The container loader for the shared contract tests (TC.25).

    python -m pytest --pyargs poisson_contract_tests.tests --contract-loader=container_loader:loader

with `tests/f14_team` on PYTHONPATH and the image lane's variables set (image_lane.py). For each
test it starts a container of the team image: read-only root, the image's own user (the caller's
uid and gid, as the team's checkouts' owner), `/tmp` in memory, no network. The run's temporary
folder (pytest's basetemp, which holds each test's own folder: the fixture, the work folder, the
stand-in tools' folder and any folder a test makes, as OT118's) is mounted read-write, and the
fixture folder and `tests/contract/` read-only, each at its own path, so a path is the same on this
machine and in the container: the run is on the Docker host itself, or shares its working folder
with it at the same path.

Inside, `tests/contract/local_server.py`'s own `Backend` runs over the image's F0, unpatched,
with the loader's clock, audit hook and stand-ins, and with the laptop loader's own switches
(`engines=local_server.built_engines(), families=True`), as the laptop's loader runs it in process.
It is driven over the container's standard input and output, one JSON line a call. This machine
reaches F0's loopback port through a relay: a listener on this machine's loopback on the same
port number, each connection carried by `docker exec -i` into the container's loopback, so F0's
Host check holds. The members beyond the contract's five (`root`, `files_touched`, `outbound`,
`reach`, `tool_commands`, `pages`, `written`, `tokens`, `wording_calls`, `session`, `unhealthy`,
`fail_after`) come over the same channel;
`wording_calls` gives each call of the stand-in wording model as its text, one item a call.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
from pathlib import Path
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
CONTRACT = HERE.parents[0] / "contract"
LAB_PYTHON = "/opt/poisson/lab/bin/python"

AGENT = r"""
import json, os, sys, threading
sys.path.insert(0, sys.argv[1])
import local_server
fixture, work, environ, port = sys.argv[2], sys.argv[3], json.loads(sys.argv[4]), int(sys.argv[5])
local_server.WATCH.install()
local_server.WATCH.test_thread = threading.get_ident()
b = local_server.Backend(local_server.Path(fixture), local_server.Path(work), environ, serve=False,
                         engines=local_server.built_engines(), families=True)
b.port = port
b._stand_in()
b._serve()
def reply(value):
    sys.stdout.write(json.dumps(value) + "\n"); sys.stdout.flush()
reply({"address": b.address, "token": b.token, "limits": b.limits, "written": b.written, "tokens": dict(b.tokens), "root": str(b.root)})
for line in sys.stdin:
    ask = json.loads(line)
    what = ask["call"]
    try:
        if what == "restart": b.restart(); reply({"address": b.address, "token": b.token})
        elif what == "advance": b.advance(ask["seconds"]); reply(None)
        elif what == "outbound": reply(list(b.outbound()))
        elif what == "reach": b.reach(ask["host"], ask["port"]); reply(None)
        elif what == "files_touched": reply([str(p) for p in b.files_touched()])
        elif what == "tool_commands": reply([list(c) for c in b.tool_commands()])
        elif what == "pages": reply(list(b.pages))
        elif what == "wording_calls": reply([repr(one) for one in b.wording_calls()])
        elif what == "session": reply(list(b.session(ask["role"])))
        elif what == "unhealthy": b.unhealthy(); reply(None)
        elif what == "fail_after": b.fail_after(ask["conversations"]); reply(None)
        elif what == "close": b.close(); reply(None); break
    except Exception as e:
        reply({"error": repr(e)})
"""

RELAY = r"""
import socket, sys, threading
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])))
def back():
    while True:
        d = s.recv(65536)
        if not d: break
        sys.stdout.buffer.write(d); sys.stdout.buffer.flush()
t = threading.Thread(target=back, daemon=True); t.start()
while True:
    d = sys.stdin.buffer.read1(65536)
    if not d: break
    s.sendall(d)
s.shutdown(socket.SHUT_WR); t.join(30)
"""


def _image() -> str:
    import image_lane as il
    lane = il.Lane()
    return lane.load()


def _free_port() -> int:
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        return one.getsockname()[1]


class Relay:
    """127.0.0.1:port on this machine, carried into the container's loopback."""

    def __init__(self, container: str, port: int) -> None:
        self.container, self.port = container, port
        self.server = socket.socket()
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("127.0.0.1", port))
        self.server.listen(64)
        self.closed = False
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while not self.closed:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self._carry, args=(conn,), daemon=True).start()

    def _carry(self, conn: socket.socket) -> None:
        proc = subprocess.Popen(["docker", "exec", "-i", self.container, LAB_PYTHON, "-c", RELAY, str(self.port)],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

        def back() -> None:
            assert proc.stdout is not None
            try:
                while True:
                    data = proc.stdout.read1(65536)
                    if not data:
                        break
                    conn.sendall(data)
            except OSError:
                pass
            finally:
                try:
                    conn.shutdown(socket.SHUT_WR)
                except OSError:
                    pass

        t = threading.Thread(target=back, daemon=True)
        t.start()
        assert proc.stdin is not None
        try:
            while True:
                data = conn.recv(65536)
                if not data:
                    break
                proc.stdin.write(data)
                proc.stdin.flush()
        except OSError:
            pass
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass
            t.join(60)
            proc.wait(30)
            conn.close()

    def close(self) -> None:
        self.closed = True
        # `shutdown()` wakes the thread waiting in `accept()` on Linux, where `close()` alone
        # leaves it waiting, on a descriptor number a later socket is given.
        for end in (lambda: self.server.shutdown(socket.SHUT_RDWR), self.server.close):
            try:
                end()
            except OSError:
                pass


class ContainerBackend:
    """LOADER.md's `backend`, for the F0 inside a container of the team image."""

    def __init__(self, fixture: Path, work: Path, environ: Mapping[str, str]) -> None:
        image = _image()
        self.port = _free_port()
        self.name = f"f14-loader-{os.getpid()}-{self.port}"
        user = f"{os.getuid()}:{os.getgid()}"
        mounts = []
        # The run's temporary folder: the plugin gives each test its own folder (`tmp_path`) holding
        # `fixture/` and the work folder, under the run's basetemp (OT118).
        run_temp = Path(work).resolve().parent.parent
        for path, ro in ((run_temp, False), (Path(fixture).resolve(), True), (CONTRACT.resolve(), True)):
            mounts += ["--mount", f"type=bind,src={path},dst={path}" + (",readonly" if ro else "")]
        self.proc = subprocess.Popen(["docker", "run", "--rm", "-i", "--name", self.name, "--label", "f14.tests=1", "--network", "none",
                                      "--read-only", "--tmpfs", "/tmp", "--user", user, "-e", "HOME=/tmp", *mounts,
                                      "--entrypoint", LAB_PYTHON, image, "-c", AGENT, str(CONTRACT.resolve()), str(Path(fixture).resolve()),
                                      str(Path(work).resolve()), json.dumps(dict(environ)), str(self.port)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        first = self._read()
        if not isinstance(first, dict) or "address" not in first:
            raise RuntimeError(f"the container's backend did not start: {first}")
        self.address, self.token, self.limits = first["address"], first["token"], first["limits"]
        self.written, self.tokens = first["written"], first["tokens"]
        self.root = Path(first["root"])
        self.relay = Relay(self.name, self.port)
        self._lock = threading.Lock()

    def _read(self) -> Any:
        assert self.proc.stdout is not None
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("the container's backend ended")
        return json.loads(line)

    def _ask(self, call: str, **more: Any) -> Any:
        with self._lock:
            assert self.proc.stdin is not None
            self.proc.stdin.write(json.dumps({"call": call, **more}) + "\n")
            self.proc.stdin.flush()
            got = self._read()
        if isinstance(got, dict) and "error" in got and len(got) == 1:
            raise RuntimeError(got["error"])
        return got

    def restart(self) -> None:
        got = self._ask("restart")
        self.address, self.token = got["address"], got["token"]

    def advance(self, seconds: int) -> None:
        self._ask("advance", seconds=seconds)

    def outbound(self) -> Sequence[str]:
        return self._ask("outbound")

    def reach(self, host: str, port: int) -> None:
        self._ask("reach", host=host, port=port)

    def files_touched(self) -> Sequence[Path]:
        return [Path(p) for p in self._ask("files_touched")]

    def tool_commands(self) -> Sequence[Sequence[str]]:
        return self._ask("tool_commands")

    @property
    def pages(self) -> Sequence[str]:
        return self._ask("pages")

    def wording_calls(self) -> list[Any]:
        return self._ask("wording_calls")

    def session(self, role: str) -> tuple[str, str]:
        cookie, member = self._ask("session", role=role)
        return cookie, member

    def unhealthy(self) -> None:
        self._ask("unhealthy")

    def fail_after(self, conversations: int | None) -> None:
        self._ask("fail_after", conversations=conversations)

    def close(self) -> None:
        try:
            self._ask("close")
        except Exception:
            pass
        self.relay.close()
        try:
            self.proc.wait(60)
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)


class Loader:
    name = "team-container"
    kind = "local"

    def start(self, fixture: Path, work: Path, environ: Mapping[str, str]) -> ContainerBackend:
        return ContainerBackend(fixture, work, environ)


loader = Loader()
