"""The `docker` command and the Docker socket, faked for deploy's tests.

Run as the program `docker` (`FakeDocker` in f14_support.py puts it first on PATH), it keeps
every command line in `$FAKE_DOCKER_STATE/commands.jsonl` and answers what deploy needs:

    docker info                      the daemon's host name, `settings.json`'s `host_name`
    docker version                   a Linux Docker Engine 28.3.2
    docker image inspect REF         the image's tag and a made-up image ID
    docker run [...] IMAGE [ARGS]    runs the image's command here, on this machine: the image's
                                     entrypoint is `poisson-team` (the line ends `IMAGE deploy`),
                                     so ARGS go to `python -m poisson_team`, or to the program
                                     `--entrypoint` names. Mounts are this machine's own paths,
                                     the same on both sides, so nothing is mapped. With
                                     `settings.json`'s `ports_as_root`, the image's `_port N`
                                     answers as it would as root in its container: a port the
                                     system refuses this user is free unless something listens
    docker compose ... up|ps|stop|start|down|restart|config
                                     the two containers of compose.yaml, kept in `containers.json`.
                                     A container is given a file mounted into it as Docker gives
                                     it: the file that was at the path when the container last
                                     started. `up` starts a container that is not running or whose
                                     compose.yaml changed, and leaves a running one alone. A
                                     container keeps the time it last started (`State.StartedAt`,
                                     as Docker writes it: UTC, to the nanosecond), and the
                                     compose project it was started under (`-p`, else the
                                     compose file's folder name, as Compose names it), which
                                     `docker inspect` gives as its label; `restart` restarts
                                     only the containers of its own project. With
                                     `settings.json`'s `restart_fails`, `compose restart` exits 1;
                                     with `restart_noop` it exits 0 and restarts nothing. A
                                     container marked `started_unreadable` in containers.json
                                     gives a start time that cannot be read, and one marked
                                     `started_unreadable_reads: N` the next N times it is read
    docker exec poisson-team-edge cat /team/egress.txt
                                     the hosts list as the edge container holds it
    docker inspect NAME              a container's state and health (`settings.json`'s `health`)
    docker logs [--tail N] NAME      thirty numbered lines

Anything else exits 125 with one line naming it, so a test that meets it fails and says why.
As a module, `serve_socket` answers the Engine API's reads on a Unix socket: `/_ping`, `/version`,
`/info`, `/images/{name}/json`, `/containers/json`, `/containers/{name}/json`, each call kept in
`api.jsonl`.
"""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import re
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

ENGINE = "28.3.2"
#: What Docker gives as the start time of a container that never started.
ZERO_TIME = "0001-01-01T00:00:00Z"
LOG_LINES = [f"lab log line {n:02d}" for n in range(1, 31)]


def _state() -> Path:
    return Path(os.environ["FAKE_DOCKER_STATE"])


def _settings(state: Path) -> dict[str, Any]:
    try:
        return json.loads((state / "settings.json").read_text())
    except (OSError, ValueError):
        return {}


def image_id(tag: str) -> str:
    return "sha256:" + hashlib.sha256(("fake image " + tag).encode()).hexdigest()


def _containers(state: Path) -> dict[str, Any]:
    try:
        return json.loads((state / "containers.json").read_text())
    except (OSError, ValueError):
        return {}


def _save_containers(state: Path, held: dict[str, Any]) -> None:
    (state / "containers.json").write_text(json.dumps(held, indent=1))


def _info(state: Path) -> dict[str, Any]:
    s = _settings(state)
    return {"Name": s.get("host_name", "lab-host-1"), "OSType": "linux", "OperatingSystem": "Debian GNU/Linux 13 (trixie)",
            "Architecture": "x86_64", "ServerVersion": ENGINE, "ID": "FAKE", "Containers": len(_containers(state))}


def _image(state: Path, ref: str) -> dict[str, Any] | None:
    s = _settings(state)
    tag = s.get("image", "")
    images = {tag: image_id(tag), image_id(tag): image_id(tag)}
    for extra in s.get("images", []):
        images[extra] = image_id(extra)
        images[image_id(extra)] = image_id(extra)
    if ref not in images:
        return None
    return {"Id": images[ref], "RepoTags": [ref] if not ref.startswith("sha256:") else [tag], "RepoDigests": [],
            "Config": {"Env": [f"POISSON_TEAM_IMAGE={tag}"], "Entrypoint": ["poisson-team"]}, "Os": "linux",
            "Architecture": "amd64"}


def _container_doc(name: str, held: dict[str, Any], health: str) -> dict[str, Any]:
    running = held.get("status") == "running"
    return {"Id": hashlib.sha256(name.encode()).hexdigest(), "Name": "/" + name,
            "State": {"Status": held.get("status", "exited"), "Running": running,
                      "StartedAt": "not a time" if held.get("started_unreadable") else held.get("started_at", ZERO_TIME),
                      "Health": {"Status": health if running else "unhealthy"}},
            "Config": {"Image": held.get("image"), "Labels": {"com.docker.compose.project": held.get("project", "poisson-team")}},
            "Image": held.get("image")}


def _format(doc: Any, fmt: str | None) -> str:
    """The few Go templates deploy may give: `{{json .}}`, `{{json .X}}` and `{{.X.Y}}`."""
    if not fmt:
        return json.dumps([doc], indent=1)
    out = fmt
    for m in re.finditer(r"\{\{\s*(json\s+)?\.([A-Za-z0-9_.]*)\s*\}\}", fmt):
        value: Any = doc
        for part in [p for p in m.group(2).split(".") if p]:
            value = value.get(part) if isinstance(value, dict) else None
        text = json.dumps(value) if m.group(1) else ("" if value is None else str(value) if not isinstance(value, (dict, list)) else json.dumps(value))
        out = out.replace(m.group(0), text)
    return out


def _option(args: list[str], *names: str) -> str | None:
    for i, a in enumerate(args):
        for n in names:
            if a == n and i + 1 < len(args):
                return args[i + 1]
            if a.startswith(n + "="):
                return a.split("=", 1)[1]
    return None


#: `docker run`'s options that take a value.
RUN_VALUED = {"-v", "--volume", "--mount", "-e", "--env", "--network", "--net", "-u", "--user", "-w", "--workdir",
              "--entrypoint", "--name", "--env-file", "-p", "--publish", "--add-host", "--label", "-l", "--platform",
              "--pull", "--tmpfs", "--cap-drop", "--cap-add", "--security-opt", "--hostname", "-h"}


def _run(state: Path, args: list[str]) -> int:
    i, env, entrypoint, workdir = 0, {}, None, None
    while i < len(args) and args[i].startswith("-"):
        a = args[i]
        name, eq, value = a.partition("=")
        if name in RUN_VALUED:
            if not eq:
                i += 1
                value = args[i] if i < len(args) else ""
            if name in ("-e", "--env"):
                k, _, v = value.partition("=")
                env[k] = v if _ else os.environ.get(k, "")
            elif name == "--entrypoint":
                entrypoint = value
            elif name in ("-w", "--workdir"):
                workdir = value
        i += 1
    if i >= len(args):
        print("docker: 'run' requires an image", file=sys.stderr)
        return 125
    image, rest = args[i], args[i + 1:]
    if _image(state, image) is None:
        print(f"Unable to find image '{image}' locally", file=sys.stderr)
        return 125
    if entrypoint in (None, "poisson-team") and rest[:1] == ["_port"] and _settings(state).get("ports_as_root"):
        return _port_as_root(rest[1:])
    if entrypoint in (None, "poisson-team"):
        argv = [sys.executable, "-m", "poisson_team", *rest]
    elif entrypoint in ("python", "python3", "/usr/local/bin/python", "/usr/local/bin/python3"):
        argv = [sys.executable, *rest]
    else:
        argv = [entrypoint, *rest]
    environ = {**os.environ, **env}
    done = subprocess.run(argv, env=environ, cwd=workdir or None)
    return done.returncode


def _port_as_root(rest: list[str]) -> int:
    """The image's `_port N` as root in its container answers it: 0 when the port is free, 1 when
    it is held. Here, as a user the system refuses a low port, a refused bind is read as free
    unless a listener answers on the port."""
    try:
        port = int(rest[0])
    except (ValueError, IndexError):
        return 1
    try:
        with socket.socket() as one:
            one.bind(("0.0.0.0", port))
        return 0
    except PermissionError:
        pass
    except OSError:
        return 1
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
        return 1
    except OSError:
        return 0


def _now() -> str:
    """The time now as Docker writes a container's start: RFC 3339, UTC, nine decimal places."""
    at = time.time_ns()
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(at // 10**9)) + f".{at % 10**9:09d}Z"


def _mounted(state: Path, name: str) -> Path:
    return state / f"mounted-{name}-egress.txt"


def _mount(state: Path, name: str, compose_text: str) -> None:
    """Give the edge container `egress.txt` as a bind mount of one file does: the file at the
    path now (a hard link to it)."""
    if not name.endswith("-edge"):
        return
    found = re.search(r"source:\s*['\"]?([^\s'\"]+/egress\.txt)", compose_text)
    link = _mounted(state, name)
    link.unlink(missing_ok=True)
    if found and os.path.isfile(found.group(1)):
        os.link(found.group(1), link)


def _exec(state: Path, args: list[str]) -> int:
    words = [a for a in args if not a.startswith("-")]
    held = _containers(state).get(words[0] if words else "")
    if held is None or held.get("status") != "running":
        print(f"Error response from daemon: container {words[:1]} is not running", file=sys.stderr)
        return 1
    if words[1:] == ["cat", "/team/egress.txt"] and _mounted(state, words[0]).is_file():
        sys.stdout.write(_mounted(state, words[0]).read_text())
        return 0
    print(f"fake docker: exec {' '.join(words[1:])} is not emulated", file=sys.stderr)
    return 125


def _compose(state: Path, args: list[str]) -> int:
    file = _option(args, "-f", "--file")
    words = [a for a in args if not a.startswith("-")]
    named_project = _option(args, "-p", "--project-name")
    skip = {v for v in (file, named_project) if v}
    words = [w for w in words if w not in skip]
    verb = words[0] if words else ""
    held = _containers(state)
    names = ["poisson-team-lab", "poisson-team-edge"]
    if file and os.path.exists(file):
        text = Path(file).read_text()
        found = re.findall(r"container_name:\s*['\"]?([A-Za-z0-9_.-]+)", text)
        names = found or names
        image = (re.findall(r"image:\s*['\"]?([^\s'\"]+)", text) or [""])[0]
    else:
        image, text = "", ""
    services = [w for w in words[1:] if not w.startswith("-")]
    chosen = [n for n in names if not services or n.rsplit("-", 1)[-1] in services]
    made_from = hashlib.sha256(text.encode()).hexdigest() if file and os.path.exists(file) else ""
    project = named_project or (os.path.basename(os.path.dirname(os.path.abspath(file))).lower() if file else "poisson-team")
    if verb == "up":
        for n in names:
            was = held.get(n) or {}
            started = was.get("started_at")
            if was.get("status") != "running" or was.get("made_from") != made_from:
                _mount(state, n, text)
                started = _now()
            held[n] = {"status": "running", "image": image, "made_from": made_from, "started_at": started,
                       "project": was.get("project", project) if was.get("status") == "running" and was.get("made_from") == made_from else project,
                       **({"started_unreadable": True} if was.get("started_unreadable") else {}),
                       **({"started_unreadable_reads": was["started_unreadable_reads"]} if was.get("started_unreadable_reads") else {})}
    elif verb in ("start", "restart"):
        if verb == "restart" and _settings(state).get("restart_fails"):
            print("Error response from daemon: Cannot restart container", file=sys.stderr)
            return 1
        if verb == "restart" and _settings(state).get("restart_noop"):
            return 0
        for n in chosen:
            if n in held and (verb != "restart" or held[n].get("project", "poisson-team") == project):
                if verb == "restart" or held[n]["status"] != "running":
                    _mount(state, n, text)
                    held[n]["started_at"] = _now()
                held[n]["status"] = "running"
    elif verb == "stop":
        for n in names:
            if n in held:
                held[n]["status"] = "exited"
    elif verb == "down":
        for n in names:
            held.pop(n, None)
    elif verb == "ps":
        rows = [{"Name": n, "Service": n.rsplit("-", 1)[-1], "State": h["status"],
                 "Health": _settings(state).get("health", "healthy") if h["status"] == "running" else "",
                 "Status": "Up" if h["status"] == "running" else "Exited"} for n, h in held.items()]
        print("\n".join(json.dumps(r) for r in rows) if "json" in " ".join(args) else "\n".join(r["Name"] for r in rows))
    elif verb == "config":
        print(Path(file).read_text() if file else "")
    elif verb == "version":
        print("Docker Compose version v2.38.2")
    else:
        print(f"fake docker: compose {verb} is not emulated", file=sys.stderr)
        return 125
    _save_containers(state, held)
    return 0


def main(argv: list[str]) -> int:
    state = _state()
    with open(state / "commands.jsonl", "a", encoding="utf-8") as log:
        log.write(json.dumps({"argv": argv, "at": time.time()}) + "\n")
    args = [a for a in argv]
    while args and args[0] in ("-H", "--host", "--context", "-c"):
        args = args[2:]
    if not args:
        return 0
    verb, rest = args[0], args[1:]
    settings = _settings(state)
    fmt = _option(rest, "-f", "--format")
    if verb == "info":
        print(_format(_info(state), fmt) if fmt else _info(state)["Name"])
        return 0
    if verb == "version":
        doc = {"Server": {"Version": ENGINE, "Os": "linux"}, "Client": {"Version": ENGINE}}
        print(_format(doc, fmt) if fmt else f"Server Version: {ENGINE}")
        return 0
    if verb == "image" and rest[:1] == ["inspect"] or verb == "inspect" and rest and _image(state, rest[-1]) is not None:
        ref = [a for a in (rest[1:] if verb == "image" else rest) if not a.startswith("-") and a != fmt][-1]
        doc = _image(state, ref)
        if doc is None:
            print(f"Error: No such image: {ref}", file=sys.stderr)
            return 1
        print(_format(doc, fmt))
        return 0
    if verb == "inspect":
        name = [a for a in rest if not a.startswith("-") and a != fmt][-1]
        every = _containers(state)
        held = every.get(name)
        if held is None:
            print(f"Error: No such object: {name}", file=sys.stderr)
            return 1
        # `started_unreadable_reads`: that many reads of the start time cannot be read, then it can.
        left = held.get("started_unreadable_reads", 0)
        if left and fmt and "StartedAt" in fmt:
            held = {**held, "started_unreadable": True}
            every[name]["started_unreadable_reads"] = left - 1
            _save_containers(state, every)
        print(_format(_container_doc(name, held, settings.get("health", "healthy")), fmt))
        return 0
    if verb == "logs":
        tail = _option(rest, "--tail", "-n")
        lines = LOG_LINES[-int(tail):] if tail and tail.isdigit() else LOG_LINES
        print("\n".join(lines))
        return 0
    if verb == "run":
        return _run(state, rest)
    if verb == "compose":
        return _compose(state, rest)
    if verb == "exec":
        return _exec(state, rest)
    if verb == "ps":
        held = _containers(state)
        print("\n".join(n for n, h in held.items() if h["status"] == "running" or "-a" in rest))
        return 0
    print(f"fake docker: {verb} is not emulated", file=sys.stderr)
    return 125


# ---------------------------------------------------------------- the socket

class _UnixHTTPServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def serve_socket(path: Path, state: Path) -> Any:
    """Answer the Engine API's reads on a Unix socket at `path`; returns an object with `close()`."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def address_string(self) -> str:  # a Unix socket has no peer address
            return "docker.sock"

        def log_message(self, *a: Any) -> None:
            pass

        def _send(self, status: int, doc: Any) -> None:
            body = json.dumps(doc).encode() if not isinstance(doc, bytes) else doc
            self.send_response(status)
            self.send_header("Content-Type", "application/json" if not isinstance(doc, bytes) else "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Api-Version", "1.51")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            raw = urllib.parse.urlsplit(self.path).path
            path = re.sub(r"^/v1\.\d+", "", raw)
            with open(state / "api.jsonl", "a", encoding="utf-8") as log:
                log.write(json.dumps({"method": "GET", "path": path}) + "\n")
            if path == "/_ping":
                return self._send(200, b"OK")
            if path == "/version":
                return self._send(200, {"Version": ENGINE, "ApiVersion": "1.51", "Os": "linux", "Arch": "amd64"})
            if path == "/info":
                return self._send(200, _info(state))
            m = re.fullmatch(r"/images/(.+)/json", path)
            if m:
                doc = _image(state, urllib.parse.unquote(m.group(1)))
                return self._send(200, doc) if doc else self._send(404, {"message": "No such image"})
            if path == "/containers/json":
                return self._send(200, [{"Names": ["/" + n], "State": h["status"]} for n, h in _containers(state).items()])
            m = re.fullmatch(r"/containers/([^/]+)/json", path)
            if m:
                held = _containers(state).get(m.group(1))
                if held is None:
                    return self._send(404, {"message": "No such container"})
                return self._send(200, _container_doc(m.group(1), held, _settings(state).get("health", "healthy")))
            return self._send(404, {"message": f"fake docker: {path} is not emulated"})

        do_HEAD = do_GET  # noqa: N815

    if path.exists():
        path.unlink()
    server = _UnixHTTPServer(str(path), Handler)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()

    class Running:
        def close(self) -> None:
            server.shutdown()
            server.server_close()
            try:
                path.unlink()
            except OSError:
                pass

    return Running()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
