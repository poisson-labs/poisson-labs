"""The image lane: real Docker, the image files, the sandbox.

Nothing here runs at import. A test of the image lane calls `lane()` first, after conftest has
imported `poisson_team`; until the image files, the sandbox maker and a Linux Docker Engine are
all there, `lane()` fails the test with one line naming what is missing.

What the run is given, by environment variable:

| variable | what it is |
|---|---|
| `POISSON_TEAM_IMAGES` | a folder holding `poisson-team-<tag>-linux-<cpu>.tar.gz`, each with `<file>.sha256`, for tags `…-t1` and `…-t2` |
| `POISSON_TEAM_SANDBOX_MAKER` | `examples/team-sandbox/make_sandbox.py` |
| `DOCKER_HOST` | the Docker Engine the containers run on: a Linux Docker Engine, as `docker` itself reads it |
| `POISSON_TEAM_REACH` | the address this machine reaches that engine's published ports at (default `127.0.0.1`) |
| `POISSON_TEAM_TEST_PORT` | the port the tests answer question 3 with (default `28443`) |
| `POISSON_TEAM_RESTART_DAEMON` | a command line that stops that engine's daemon as a power cut would and starts it again, for TC.15 only |

The Docker host's own files are read and written through short-lived containers of the same
image, with the host's `/` mounted at `/host`, so the lane works the same on a server and in a
Docker-in-Docker daemon. Every container and network the lane makes carries the label
`f14.tests=1` and is removed after the test.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import textwrap
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import f14_support as s
import pytest

LABEL = "f14.tests=1"
TEAM_FOLDER = "/srv/poisson-team"
CHECKOUT = f"/home/ops/{s.SYSTEM}"
SANDBOX = "/home/ops/team-sandbox"
OWNER = "1000:1000"
FILE = re.compile(r"^poisson-team-(?P<tag>.+)-linux-(?P<cpu>amd64|arm64)\.tar\.gz$")
CPU = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}


def docker(*args: str, input: bytes | str | None = None, timeout: float = 600, check: bool = False) -> subprocess.CompletedProcess:
    data = input.encode() if isinstance(input, str) else input
    done = subprocess.run(["docker", *args], input=data, capture_output=True, timeout=timeout)
    if check:
        assert done.returncode == 0, f"docker {' '.join(args)}: {done.stderr.decode(errors='replace')[-2000:]}"
    return done


def out(done: subprocess.CompletedProcess) -> str:
    return done.stdout.decode("utf-8", "replace")


class Lane:
    """The image lane's one Docker Engine, the image files and the sandbox maker."""

    _loaded: dict[str, str] = {}

    def __init__(self) -> None:
        folder = os.environ.get("POISSON_TEAM_IMAGES")
        maker = os.environ.get("POISSON_TEAM_SANDBOX_MAKER")
        if not folder or not Path(folder).is_dir():
            pytest.fail("waiting: the image files (POISSON_TEAM_IMAGES names no folder; team/image/make_image.py builds the image files)")
        if not maker or not Path(maker).is_file():
            pytest.fail("waiting: the sandbox maker (POISSON_TEAM_SANDBOX_MAKER names no file; it is examples/team-sandbox/make_sandbox.py)")
        info = docker("info", "--format", "{{json .}}", timeout=60)
        if info.returncode != 0:
            pytest.fail("the image lane needs a Docker Engine: `docker info` did not answer")
        doc = json.loads(out(info))
        if "docker desktop" in (doc.get("OperatingSystem") or "").lower() or doc.get("OSType") != "linux":
            pytest.fail("the image lane runs on a Linux Docker Engine: Docker Desktop shows a bind mount's files "
                        "as owned by their reader and refuses `-v P:P:ro`; point DOCKER_HOST at a Linux engine")
        self.cpu = CPU.get(doc.get("Architecture", ""), doc.get("Architecture", ""))
        self.folder, self.maker = Path(folder), Path(maker)
        self.files: dict[str, dict[str, Path]] = {}
        for f in sorted(self.folder.iterdir()):
            m = FILE.match(f.name)
            if m:
                self.files.setdefault(m.group("tag"), {})[m.group("cpu")] = f
        t1 = sorted(t for t in self.files if t.endswith("-t1"))
        t2 = sorted(t for t in self.files if t.endswith("-t2"))
        if not t1 or not t2:
            pytest.fail(f"waiting: {self.folder} holds no -t1 and -t2 image files: {sorted(self.files)}")
        self.tag1, self.tag2 = t1[-1], t2[-1]
        self.reach = os.environ.get("POISSON_TEAM_REACH", "127.0.0.1")
        self.port = int(os.environ.get("POISSON_TEAM_TEST_PORT", "28443"))

    def image(self, tag: str | None = None) -> str:
        return f"poisson-labs/team:{tag or self.tag1}"

    def load(self, tag: str | None = None, cpu: str | None = None) -> str:
        """`docker load -i` the file, after `sha256sum -c`'s check."""
        tag, cpu = tag or self.tag1, cpu or self.cpu
        f = self.files[tag].get(cpu)
        assert f is not None, f"no image file for {tag} on {cpu}"
        key = f"{tag}/{cpu}"
        if key not in self._loaded:
            want = (f.parent / (f.name + ".sha256")).read_text().split()[0]
            got = hashlib.sha256(f.read_bytes()).hexdigest()
            assert got == want, f"{f.name}: its sha256 is not the one handed over with it"
            docker("load", "-i", str(f), check=True, timeout=1800)
            self._loaded[key] = got
        return self.image(tag)

    # ---- the Docker host's own files

    def host(self, code: str, *args: str, input: bytes | str | None = None, user: str = "0:0") -> str:
        """Run Python as `user` in a container of the image with the host's `/` at `/host`."""
        done = docker("run", "--rm", "-i", "--label", LABEL, "--network", "none", "--user", user,
                      "--mount", "type=bind,src=/,dst=/host", "--entrypoint", "python", self.load(), "-c",
                      textwrap.dedent(code), *args, input=input, timeout=600)
        assert done.returncode == 0, f"on the Docker host: {done.stderr.decode(errors='replace')[-2000:]}"
        return out(done)

    def tree(self, path: str, skip: Sequence[str] = ()) -> dict[str, list[Any]]:
        """Every path under the host's `path`: its kind, mode, owner and sha256."""
        code = """
            import hashlib, json, os, stat, sys
            root, skip = "/host" + sys.argv[1], sys.argv[2:]
            found = {}
            if os.path.lexists(root):
                for d, dirs, files in os.walk(root):
                    rel_d = os.path.relpath(d, root)
                    if any(rel_d == x or rel_d.startswith(x + "/") for x in skip):
                        dirs[:] = []
                        continue
                    for n in dirs + files:
                        p = os.path.join(d, n); rel = os.path.relpath(p, root); i = os.lstat(p)
                        if any(rel == x or rel.startswith(x + "/") for x in skip):
                            continue
                        kind = "link" if stat.S_ISLNK(i.st_mode) else "dir" if stat.S_ISDIR(i.st_mode) else "file"
                        digest = hashlib.sha256(open(p, "rb").read()).hexdigest() if kind == "file" else None
                        found[rel] = [kind, stat.S_IMODE(i.st_mode), i.st_uid, i.st_gid, digest]
            print(json.dumps(found))
        """
        return json.loads(self.host(code, path, *skip))

    def read(self, path: str) -> bytes:
        code = "import sys; sys.stdout.buffer.write(open('/host' + sys.argv[1], 'rb').read())"
        done = docker("run", "--rm", "--label", LABEL, "--network", "none", "--user", "0:0", "--mount", "type=bind,src=/,dst=/host",
                      "--entrypoint", "python", self.load(), "-c", code, path)
        assert done.returncode == 0, done.stderr
        return done.stdout

    def write(self, path: str, data: bytes, mode: int = 0o644, owner: str = "0:0") -> None:
        code = """
            import os, sys
            p = "/host" + sys.argv[1]; os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(sys.stdin.buffer.read()); os.chmod(p, int(sys.argv[2], 8))
            u, g = sys.argv[3].split(":"); os.chown(p, int(u), int(g))
        """
        self.host(code, path, oct(mode)[2:], owner, input=data)

    def clean(self) -> None:
        """No `poisson-team` container, network or team folder, and no sandbox, before a test."""
        docker("rm", "-f", "poisson-team-lab", "poisson-team-edge")
        for f in out(docker("ps", "-aq", "--filter", f"label={LABEL}")).split():
            docker("rm", "-f", f)
        for n in ("poisson-team_inside", "poisson-team_outside"):
            docker("network", "rm", n)
        self.host("import shutil, sys\nfor p in sys.argv[1:]: shutil.rmtree('/host' + p, ignore_errors=True)", TEAM_FOLDER, "/home/ops")

    def sandbox(self) -> str:
        """The starting state: the sandbox checked out at `/home/ops/cs-agents`, owned by uid 1000
        (the maker writes FOLDER/cs-agents and FOLDER/fake-model)."""
        self.host("import os\nos.makedirs('/host/home/ops', exist_ok=True)\nos.chown('/host/home/ops', 1000, 1000)")
        self.write("/home/ops/.maker/make_sandbox.py", self.maker.read_bytes(), owner=OWNER)
        done = docker("run", "--rm", "--label", LABEL, "--network", "none", "--user", OWNER, "--mount", "type=bind,src=/home/ops,dst=/home/ops",
                      "--entrypoint", "python", self.load(), "/home/ops/.maker/make_sandbox.py", SANDBOX, timeout=600)
        assert done.returncode == 0, f"the sandbox maker failed: {done.stderr.decode(errors='replace')[-2000:]}"
        self.host("import os\nos.rename('/host' + %r, '/host' + %r)" % (SANDBOX + "/cs-agents", CHECKOUT))
        return CHECKOUT

    def fake_host(self) -> str:
        return self.read(SANDBOX + "/fake-model/host.txt").decode().strip()


def lane() -> Lane:
    return Lane()


def fingerprint_in(lane: Lane, text: str) -> bool:
    """Whether `text` names the SHA-256 fingerprint of the team's certificate."""
    import ssl
    der = ssl.PEM_cert_to_DER_cert(lane.read(f"{TEAM_FOLDER}/data/tls/cert.pem").decode())
    return hashlib.sha256(der).hexdigest() in s.hex_runs(text)


# ---------------------------------------------------------------- a deploy on the Docker host

def deploy_line(lane: Lane, verb: str, *args: str, tag: str | None = None, socket: bool = True, tty: bool = True,
                mounts: Sequence[str] = ()) -> list[str]:
    """The deploy line, with another word in place of `deploy`, on the Docker host."""
    line = ["docker", "run", "--rm", "-i"] + (["-t"] if tty else []) + ["--label", LABEL]
    if socket:
        line += ["-v", "/var/run/docker.sock:/var/run/docker.sock"]
    line += ["-v", f"{TEAM_FOLDER}:{TEAM_FOLDER}"]           # deploy's line: -v makes the folder
    for m in mounts:
        line += ["--mount", f"type=bind,src={m},dst={m},readonly"]
    line += [lane.load(tag), verb, "--folder", TEAM_FOLDER, *args]
    return line


def answers(lane: Lane, **values: Any) -> s.Answers:
    base = {"name": s.TEAM_NAME, "address": lane.reach, "port": str(lane.port), "https": "1", "passphrase": s.PASSPHRASE,
            "cap": "5.00"}
    base.update(values)
    checkouts = base.pop("checkouts", [CHECKOUT])
    keys = base.pop("keys", None)
    return s.Answers(Path(TEAM_FOLDER), checkouts, keys=keys, **base)


def run(lane: Lane, verb: str, *args: str, script: s.Answers | None = None, confirm: str | None = "y", tag: str | None = None,
        typed: Sequence[str] = (), timeout: float = 600, socket: bool = True) -> tuple[s.Term, int]:
    term = s.Term(deploy_line(lane, verb, *args, tag=tag, socket=socket), env=dict(os.environ))
    try:
        if script is not None:
            script.run(term)
            if confirm is not None:
                term.line(confirm)
        for line in typed:
            term.line(line)
        code = term.wait(timeout)
    finally:
        term.close()
    return term, code


def deployed(lane: Lane, **values: Any) -> tuple[s.Term, int]:
    term, code = run(lane, "deploy", script=answers(lane, **values))
    assert code == 0, f"deploy failed ({code}):\n{term.transcript[-4000:]}"
    return term, code


# ---------------------------------------------------------------- clients on the `outside` network

CLIENT = r"""
import http.client, json, os, socket, ssl, sys, urllib.parse
req = json.load(sys.stdin)
ctx = ssl.create_default_context(cadata=req["cert"])
jar = dict(req.get("cookies") or {})
outs = []
for one in req["calls"]:
    raw = socket.create_connection(("poisson-team-edge", 8443), timeout=60)
    sock = ctx.wrap_socket(raw, server_hostname=req["address"])
    h = {"Host": req["host"], "Connection": "close"}
    body = None
    if one.get("form") is not None:
        body = urllib.parse.urlencode(one["form"]).encode(); h["Content-Type"] = "application/x-www-form-urlencoded"
    if one.get("json") is not None:
        body = json.dumps(one["json"]).encode(); h["Content-Type"] = "application/json"; h["Idempotency-Key"] = one.get("key") or "f14-" + os.urandom(8).hex()
    if one["path"].startswith("/api/"):
        h.update({"X-Poisson-Client": "dashboard", "X-Poisson-Contract": "1.1"})
    if one["method"] not in ("GET", "HEAD"):
        h["Origin"] = req["origin"]
    if jar:
        h["Cookie"] = "; ".join(k + "=" + v for k, v in jar.items())
    lines = [one["method"] + " " + one["path"] + " HTTP/1.1"] + [k + ": " + v for k, v in h.items()]
    if body is not None or one["method"] not in ("GET", "HEAD"):
        lines.append("Content-Length: " + str(len(body or b"")))
    sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode() + (body or b""))
    r = http.client.HTTPResponse(sock, method=one["method"]); r.begin(); data = r.read()
    for k, v in r.getheaders():
        if k.lower() == "set-cookie":
            n, _, val = v.split(";")[0].partition("=")
            if "max-age=0" in v.lower(): jar.pop(n, None)
            else: jar[n] = val
    outs.append({"status": r.status, "headers": r.getheaders(), "body": data.decode("latin-1")})
    sock.close()
print(json.dumps({"answers": outs, "cookies": jar, "address": socket.gethostbyname(socket.gethostname())}))
"""


class Outside:
    """A client in a container of the team image on the `outside` network: its own
    address, its own cookie jar, reaching the edge as a person's machine would."""

    def __init__(self, lane: Lane, name: str) -> None:
        self.lane, self.name = lane, name
        self.cookies: dict[str, str] = {}
        self.address: str | None = None
        self.cert = lane.read(f"{TEAM_FOLDER}/data/tls/cert.pem").decode()
        # One machine is one long-lived container, so it keeps its address from call to call; a
        # second client of the same name is the same machine (a new browser on it).
        self.container = f"f14-client-{name}"
        if docker("inspect", self.container).returncode != 0:
            docker("run", "-d", "--label", LABEL, "--name", self.container, "--network", "poisson-team_outside",
                   "--entrypoint", "sleep", lane.load(), "infinity", check=True)

    def calls(self, *calls: Mapping[str, Any]) -> list[dict[str, Any]]:
        origin = f"https://{self.lane.reach}" + ("" if self.lane.port == 443 else f":{self.lane.port}")
        req = {"cert": self.cert, "address": self.lane.reach, "host": origin.split("//")[1], "origin": origin,
               "cookies": self.cookies, "calls": list(calls)}
        done = docker("exec", "-i", self.container, "python", "-c", CLIENT, input=json.dumps(req), timeout=600)
        assert done.returncode == 0, done.stderr.decode(errors="replace")[-2000:]
        got = json.loads(out(done))
        self.cookies, self.address = got["cookies"], got["address"]
        return got["answers"]

    def get(self, path: str) -> dict[str, Any]:
        return self.calls({"method": "GET", "path": path})[0]

    def sign_in(self, passphrase: str = s.PASSPHRASE) -> dict[str, Any]:
        return self.calls({"method": "POST", "path": "/_team/login", "form": {"passphrase": passphrase}})[0]


def lab_exec(*argv: str, user: str | None = None, input: str | None = None, timeout: float = 300) -> subprocess.CompletedProcess:
    """Run a program in the `lab` container. Its input is attached only when there is something to
    send: Docker loses the end of an empty one now and then, and a program that reads it waits for good."""
    return docker("exec", *(["-i"] if input else []), *(["--user", user] if user else []), "poisson-team-lab", *argv,
                  input=input, timeout=timeout)


def f0(path: str, method: str = "GET", body: Any = None, client: str = "cli") -> tuple[int, Any]:
    """One call of F0's API on the `lab` container's loopback, as the `cli` client (the
    server's terminal), with F0's own token read inside the container."""
    code = r"""
import http.client, json, os, sys, secrets
home = os.environ.get("POISSON_LAB_HOME", "/data/lab")
token = open(home + "/service.token").read().strip(); install = open(home + "/install").read().strip()
method, path, client = sys.argv[1], sys.argv[2], sys.argv[3]; body = sys.stdin.read()
c = http.client.HTTPConnection("127.0.0.1", 7878, timeout=120)
h = {"Host": "127.0.0.1:7878", "Authorization": "Bearer " + token, "X-Poisson-Client": client, "X-Poisson-Contract": "1.1",
     "X-Poisson-Install": install, "Content-Type": "application/json", "Idempotency-Key": "f14-" + secrets.token_hex(6)}
c.request(method, "/api/v1" + path, body=body.encode() if body else None, headers=h)
r = c.getresponse(); print(json.dumps({"status": r.status, "body": r.read().decode()}))
"""
    done = lab_exec("python", "-c", code, method, path, client, input=json.dumps(body) if body is not None else "")
    assert done.returncode == 0, done.stderr.decode(errors="replace")
    got = json.loads(out(done))
    try:
        return got["status"], json.loads(got["body"])
    except ValueError:
        return got["status"], got["body"]


#: The lab's own rules for a finished conversation's line, shared with the contract tests' worlds.
MEASURED = Path(__file__).resolve().parents[1] / "contract" / "measured.py"
MEASURE_JOB = f"{s.SYSTEM}-measured-1"
ON_RECORD = r"""
import json, os, sys, types
from datetime import datetime, timezone
from pathlib import Path
measured = types.ModuleType("measured"); exec(compile(sys.stdin.read(), "measured.py", "exec"), measured.__dict__)
home, folder, system, name = Path(os.environ.get("POISSON_LAB_HOME", "/data/lab")), Path(sys.argv[1]), sys.argv[2], sys.argv[3]
install = (home / "install").read_text().strip()
at = datetime.now(timezone.utc).replace(microsecond=0)
assert measured.file_job(home=home, store=home / "jobs" / name / "store", folder=folder, install=install, system=system,
                         name=name, at=at, plan=False, laid=False), "the setup file cannot be read"
record = home / "jobs" / name / "job.json"
held = json.loads(record.read_text()); held["runs"] = []
record.write_text(json.dumps(held, indent=2) + "\n")
laid = measured.lines(folder, at=at)
assert laid, "no scenario to measure"
measured.write(home / "jobs" / name, laid)
print(len(laid))
"""


def measured_on_record(timeout: float = 180) -> int:
    """Put one finished conversation of each scenario on record in the deployed lab, so a live
    plan is priced: a plan is ready only when its scenarios are measured, and the image's Prove
    is a stand-in that runs no conversation. The lines are laid in a filed smoke job with no
    run recorded, which the lab reads by its lines alone, by the contract tests' own rules
    (`tests/contract/measured.py`); the lab's container is then started again to read the job.
    Answers the number of lines laid."""
    done = lab_exec("python", "-c", ON_RECORD, CHECKOUT, s.SYSTEM, MEASURE_JOB, input=MEASURED.read_text(encoding="utf-8"))
    assert done.returncode == 0, done.stderr.decode(errors="replace")[-2000:]
    docker("restart", "poisson-team-lab", check=True, timeout=timeout)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = out(docker("inspect", "-f", "{{.State.Health.Status}}", "poisson-team-lab")).strip()
        if state == "healthy":
            hosts_agreed()
            return int(out(done).strip())
        time.sleep(1)
    raise AssertionError(f"the lab's container was not healthy again in {timeout} s")


def hosts_agreed() -> list[dict[str, str]]:
    """Agree to where the sandbox's `[[hosts]]` rows send their keys, as the person at the
    server's terminal does at `poisson approve`'s one question: the sandbox's model host is a
    stand-in, never a provider's own address, so a live plan waits for that yes. The accept
    carries the file as it stands and the rows that ask, and writes nothing in the checkout.
    Answers the rows agreed to."""
    if str(MEASURED.parent) not in sys.path:
        sys.path.insert(0, str(MEASURED.parent))
    import lab_hosts

    status, held = f0(f"/systems/{s.SYSTEM}/setup")
    assert status == 200, held
    asks = lab_hosts.asks(held["text"])
    if asks:
        status, said = f0(f"/systems/{s.SYSTEM}/setup", "PUT", {"text": held["text"], "agreed_hosts": asks})
        assert status == 200, said
    return asks


def wait_job(name: str, timeout: float = 600) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, job = f0(f"/jobs/{name}")
        if status == 200 and job["status"] in ("done", "stopped", "failed"):
            return job
        time.sleep(2)
    raise AssertionError(f"job {name} did not end in {timeout} s")


def containers(project: str = "poisson-team") -> dict[str, dict[str, Any]]:
    ids = out(docker("ps", "-aq", "--filter", f"label=com.docker.compose.project={project}")).split()
    found = {}
    for i in ids:
        doc = json.loads(out(docker("inspect", i)))[0]
        found[doc["Name"].lstrip("/")] = doc
    return found


def changed_outside_mounts(container: str) -> list[str]:
    """`docker diff`'s paths, less the mount points Docker makes in the container's own layer for
    its mounts and their parent folders: what a process inside changed, outside /data, the
    checkouts and /tmp."""
    doc = json.loads(out(docker("inspect", container)))[0]
    mounts = [m["Destination"].rstrip("/") for m in doc.get("Mounts", [])] + ["/tmp"]
    made = set()
    for m in mounts:
        parts = m.strip("/").split("/")
        for i in range(1, len(parts) + 1):
            made.add("/" + "/".join(parts[:i]))
    found = []
    for line in out(docker("diff", container)).splitlines():
        kind, _, path = line.partition(" ")
        if path in made or any(path.startswith(m + "/") for m in mounts):
            continue
        found.append(line)
    return found


def networks(project: str = "poisson-team") -> list[str]:
    return out(docker("network", "ls", "--filter", f"label=com.docker.compose.project={project}", "--format", "{{.Name}}")).split()
