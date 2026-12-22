"""The one command and its verbs.

    docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock \\
      -v /srv/poisson-team:/srv/poisson-team poisson-labs/team:<tag> deploy

`deploy` asks nine questions, one line each with its default in brackets, shows the
three files it would write as unified diffs and the month's cap in words, and writes only on a
typed `y`. Then it starts the service through the server's own Docker and waits for the `lab`
container's health. `--files-only` writes the same files without the socket and prints the one
`docker compose` line. `stop`, `start`, `upgrade`, `remove [--delete-data]` and `status` are
the same line with another word.

What deploy learns inside its container: the server's host name from `docker
info`; whether a port is free, by a `--network host` run of the same image; the image by its
image ID. Each checkout is read by a run of the same image with the checkout mounted read-only
at its own path, as root, with git told the checkout is safe (git
otherwise refuses a checkout another user owns). With `--files-only` each checkout is read from
deploy's own file system: the team adds a read-only mount per checkout to the line.
"""

from __future__ import annotations

import difflib
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from . import DEFAULT_FOLDER, EDGE_CONTAINER, GATE_PORT, LAB_CONTAINER, PROJECT, PROXY_PORT
from . import _common as common
from . import _docker as docker
from . import _tls as tls
from . import login as logins

NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
HOST = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
VARIABLE = re.compile(r"^[A-Z_][A-Z0-9_]*$")
PACKAGE_HOSTS = ("pypi.org", "files.pythonhosted.org")
MODEL_HOSTS = {"OPENAI_API_KEY": "api.openai.com", "ANTHROPIC_API_KEY": "api.anthropic.com"}
HEALTH_SECONDS = 120
EDGE_SECONDS = 30
#: Said under a restart line printed without the socket, which cannot read the project the edge
#: runs in: the line names the one deploy starts the containers under.
OTHER_PROJECT = ("  That line names poisson-team, the project deploy starts the containers under. Containers started under "
                 "another project (as `docker compose up -d` in the team folder does, under the folder's name) restart with "
                 "that name after -p.")
DATA_SCHEMA = "poisson.team.data/1"
TOML_SCHEMA = "poisson.team.toml/1"
NOTHING = "Nothing was written."
ALREADY = "This team is already deployed: nothing changed, and nothing was restarted."
TEMPLATE_NAME = "compose.template.yaml"
PINS = Path(os.environ.get("POISSON_TEAM_PINS", "/opt/poisson/pins.toml"))
STORE = "prove-runs"


class Refused(Exception):
    """An answer refused, with the one line that says why."""


# ---------------------------------------------------------------- the answers


@dataclass
class Checkout:
    path: str
    system: str
    key: str | None
    owner: tuple[int, int]
    shallow: bool = False


@dataclass
class Answers:
    name: str = ""
    address: str = ""
    port: int = 443
    https: int = 1
    checkouts: list[Checkout] = field(default_factory=list)
    keys: dict[str, str] = field(default_factory=dict)          # key name -> the file in import/ to copy
    hosts: list[str] = field(default_factory=list)
    cap: str = ""
    passphrase: str | None = None                                # None: keep the one there
    made: bool = False


def slug(text: str) -> str:
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9]+", "-", text.lower())).strip("-")


def address_ok(text: str) -> bool:
    if not text or "://" in text or "/" in text or any(c.isspace() for c in text):
        return False
    try:
        ipaddress.ip_address(text.strip("[]"))
        return True
    except ValueError:
        return bool(HOST.match(text))


def public_address(address: str, port: int) -> str:
    host = f"[{address}]" if ":" in address else address
    return f"https://{host}" + ("" if port == 443 else f":{port}")


# ---------------------------------------------------------------- the team folder as it is


@dataclass
class Current:
    toml: dict[str, Any]
    files: dict[str, str]

    @property
    def deployed(self) -> bool:
        return bool(self.toml)


def read_current(folder: Path) -> Current:
    files = {}
    for name in ("team.toml", "compose.yaml", "egress.txt"):
        try:
            files[name] = (folder / name).read_text(encoding="utf-8")
        except OSError:
            pass
    toml: dict[str, Any] = {}
    if "team.toml" in files:
        try:
            toml = tomllib.loads(files["team.toml"])
        except tomllib.TOMLDecodeError:
            toml = {}
    return Current(toml, files)


# ---------------------------------------------------------------- reading a checkout


def _git_environment() -> dict[str, str]:
    """What git is started with to read a checkout: the short environment every git of the lab's
    is given, which holds no key, and no system configuration. Where the lab's package is not
    installed beside this one (`--files-only` on a machine without it), the same few variables."""
    try:
        from poisson_labs import _git as gits
    except ImportError:
        env = {name: os.environ[name] for name in ("PATH", "HOME", "LANG", "LC_ALL") if name in os.environ}
        return {**env, "GIT_CONFIG_NOSYSTEM": "1", "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"}
    return gits.environment({"GIT_CONFIG_NOSYSTEM": "1"})


def read_checkout(path: str) -> dict[str, Any]:
    """What deploy reads of a checkout: `poisson.toml`, the folder's owner, and git's
    `rev-parse` and `rev-parse --is-shallow-repository`, and nothing else. Run in a container
    of the image with the checkout mounted read-only (`_read`), or here with `--files-only`."""
    found: dict[str, Any] = {"path": path, "exists": os.path.lexists(path), "folder": os.path.isdir(path)}
    if not found["folder"]:
        return found
    info = os.stat(path)
    found["owner"] = [info.st_uid, info.st_gid]
    git = ["git", "-c", f"safe.directory={path}", "-c", f"safe.directory={os.path.realpath(path)}", "-C", path]
    env = _git_environment()
    top = subprocess.run([*git, "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=60, env=env)
    found["top"] = top.returncode == 0 and os.path.realpath(top.stdout.strip()) == os.path.realpath(path)
    shallow = subprocess.run([*git, "rev-parse", "--is-shallow-repository"], capture_output=True, text=True, timeout=60, env=env)
    found["shallow"] = shallow.stdout.strip() == "true"
    found["dubious"] = "dubious ownership" in (top.stderr or "")
    found["setup"] = os.path.isfile(os.path.join(path, "poisson.toml"))
    found["name"], found["key"] = None, None
    if found["setup"]:
        try:
            from poisson_labs.server import _setup as setups

            setup = setups.read(Path(path))
            name = setup.get("system", "name") if setup is not None else None
            found["name"] = name if isinstance(name, str) and name else None
            found["key"] = setup.model_key if setup is not None else None
        except Exception:  # noqa: BLE001 - a file that does not read names nothing
            found["name"] = None
    return found


# ---------------------------------------------------------------- the deploy run


class Deploy:
    def __init__(self, folder: Path, files_only: bool) -> None:
        self.folder = folder
        self.files_only = files_only
        self.image_tag = os.environ.get("POISSON_TEAM_IMAGE", "poisson-labs/team:unknown")
        self.image_id: str | None = None
        self.current = read_current(folder)
        self.imports = folder / "import"

    # ---- Docker, when there is a socket

    def image_ref(self) -> str:
        return self.image_id or self.image_tag

    def _run_image(self, *args: str, network: str = "none", mounts: tuple[str, ...] = ()) -> subprocess.CompletedProcess:
        line = ["run", "--rm", "--network", network]
        for m in mounts:
            line += ["--mount", f"type=bind,src={m},dst={m},readonly"]
        return docker.run(*line, self.image_ref(), *args, timeout=600)

    def port_free(self, port: int) -> bool:
        done = self._run_image("_port", str(port), network="host")
        return done.returncode == 0

    def read(self, path: str) -> dict[str, Any]:
        if self.files_only:
            return read_checkout(path)
        done = self._run_image("_read", path, mounts=(path,))
        try:
            return json.loads(docker.out(done))
        except ValueError:
            return {"path": path, "exists": False, "folder": False}

    # ---- the questions

    def named_host(self) -> str | None:
        """The server's host name as a default for the first two questions, when it is a name a
        person gave the server. A Docker engine that itself runs in a container reports that
        container's id, twelve hexadecimal characters, which names nothing a team would
        open or call itself: then no default is offered."""
        host = self.host or ""
        return None if re.fullmatch(r"[0-9a-f]{12}", host) else (host or None)

    def ask_name(self, a: Answers) -> None:
        held = self.current.toml.get("name")
        default = held if held else (None if self.files_only else (slug(self.named_host() or "") or None))
        while True:
            typed = common.ask("The team's name", default)
            if NAME.match(typed):
                a.name = typed
                return
            common.say("A name is lower-case letters and digits, with single hyphens between them.")

    def ask_address(self, a: Answers) -> None:
        held = self.current.toml.get("address")
        default = held if held else (None if self.files_only else (self.named_host() or None))
        while True:
            typed = common.ask("The address people will open: a host name or an IP address", default).strip()
            if not typed:
                common.say("An address is needed: a host name or an IP address.")
            elif not address_ok(typed):
                common.say("An address is a host name or an IP address, with no scheme and no path.")
            else:
                a.address = typed
                return

    def ask_port(self, a: Answers) -> None:
        held = self.current.toml.get("port")
        if held:
            default = str(held)
        elif self.files_only:
            default = "443"
        else:
            default = "443" if self.port_free(443) else "8443"
        while True:
            typed = common.ask("The port on this server", default).strip()
            if not typed.isdigit() or not 1 <= int(typed) <= 65535:
                common.say("A port is a number from 1 to 65535.")
                continue
            port = int(typed)
            if not self.files_only and port != held and not self.port_free(port):
                common.say(f"Port {port} is in use on this server.")
                continue
            a.port = port
            return

    def ask_https(self, a: Answers) -> None:
        held = self.current.toml.get("https")
        default = str(held) if held else "1"
        while True:
            typed = common.ask(f"HTTPS: 1 make a certificate for this address, 2 use mine (a certificate and key put in "
                               f"{self.imports}/), 3 my own HTTPS proxy is in front", default).strip()
            if typed not in ("1", "2", "3"):
                common.say("Answer 1, 2 or 3.")
                continue
            if typed == "2":
                why = tls.check_pair(self.imports / "cert.pem", self.imports / "key.pem", a.address)
                if why is not None:
                    common.say(why)
                    continue
            a.https = int(typed)
            return

    def ask_passphrase(self, a: Answers) -> None:
        a.passphrase, a.made = logins.ask_new(keep=self.current.deployed)

    def kept(self) -> list[Checkout]:
        out = []
        for row in self.current.toml.get("checkout") or []:
            if isinstance(row, dict) and isinstance(row.get("path"), str):
                owner = row.get("owner") or [0, 0]
                out.append(Checkout(row["path"], str(row.get("system") or ""), row.get("key") or None, (int(owner[0]), int(owner[1]))))
        return out

    def ask_checkouts(self, a: Answers) -> None:
        a.checkouts = self.kept()
        for one in a.checkouts:
            common.say(f"Kept: {one.path} ({one.system})")
        while True:
            typed = common.ask("Each checkout on this server, one absolute path a line; an empty line ends the list").strip()
            if typed == "":
                if not a.checkouts:
                    common.say("Give at least one checkout: the containers run as its owner.")
                    continue
                return
            try:
                a.checkouts.append(self.checkout(typed, a.checkouts))
            except Refused as why:
                common.say(str(why))

    def checkout(self, typed: str, held: list[Checkout]) -> Checkout:
        if not os.path.isabs(typed):
            raise Refused(f"{typed} is not an absolute path.")
        path = os.path.normpath(typed)
        found = self.read(path)
        if not found.get("exists"):
            if self.files_only:
                raise Refused(f"{path} cannot be seen here: add --mount type=bind,src={path},dst={path},readonly to the deploy line.")
            raise Refused(f"{path} is not a folder on this server.")
        if not found.get("folder"):
            raise Refused(f"{path} is not a folder.")
        if not found.get("top"):
            raise Refused(f"{path} is not the top of a git checkout.")
        if not found.get("setup"):
            raise Refused(f"{path} holds no poisson.toml.")
        if not found.get("name"):
            raise Refused(f"{path}'s poisson.toml names no [system] name.")
        owner = tuple(found.get("owner") or (0, 0))
        if owner[0] == 0:
            raise Refused(f"{path} is owned by root: the lab runs as the checkouts' owner, never as root.")
        if any(h.system == found["name"] for h in held):
            raise Refused(f"{path} is another checkout of system {found['name']}, which is listed already.")
        if any(h.path == path for h in held):
            raise Refused(f"{path} is listed already.")
        if held and held[0].owner != owner:
            raise Refused(f"{path} is owned by {owner[0]}:{owner[1]}, the other checkouts by {held[0].owner[0]}:{held[0].owner[1]}: "
                          "every checkout needs the one owner the lab runs as.")
        if found.get("shallow"):
            common.say(f"{path} is a shallow clone: what a pull request reaches is refused until it is a full clone.")
        return Checkout(path, found["name"], found.get("key"), (int(owner[0]), int(owner[1])), bool(found.get("shallow")))

    def key_names(self, a: Answers) -> list[str]:
        names: list[str] = []
        for one in a.checkouts:
            if one.key and VARIABLE.match(one.key) and one.key not in names:
                names.append(one.key)
        return names

    def held_keys(self) -> set[str]:
        folder = self.folder / "data" / "keys"
        try:
            return {p.name for p in folder.iterdir() if p.is_file()}
        except OSError:
            return set()

    def ask_keys(self, a: Answers) -> None:
        held = self.held_keys()
        for name in self.key_names(a):
            if name in held:
                continue
            while True:
                typed = common.ask(f"The key {name}: a file in {self.imports}/ holding it, or skip", "skip").strip()
                if typed == "skip":
                    break
                file = self.imports / typed
                if "/" in typed or typed in ("", ".", "..") or not file.is_file():
                    common.say(f"There is no file {typed} in {self.imports}/.")
                    continue
                if file.stat().st_size == 0 or not file.read_bytes().strip():
                    common.say(f"{file} is empty.")
                    continue
                a.keys[name] = typed
                break

    def ask_hosts(self, a: Answers) -> None:
        held = [h.strip() for h in self.current.files.get("egress.txt", "").splitlines() if h.strip()]
        if self.current.deployed:
            offered = held
        else:
            offered = [MODEL_HOSTS[n] for n in self.key_names(a) if n in MODEL_HOSTS] + list(PACKAGE_HOSTS)
        default = ", ".join(dict.fromkeys(offered))
        while True:
            typed = common.ask("The hosts the agents may reach", default if default else None)
            hosts, why = [], None
            for part in re.split(r"[,\s]+", typed.strip()):
                if not part:
                    continue
                host = part.lower().rstrip(".")
                if common.poisson_host(host):
                    why = f"{part} is a Poisson host: the team container never reaches one."
                    break
                if "://" in host or "/" in host or "*" in host or not address_ok(host):
                    why = f"{part} is not a host name: no scheme, no path, no wildcard."
                    break
                if host not in hosts:
                    hosts.append(host)
            if why:
                common.say(why)
                continue
            a.hosts = hosts
            return

    def ask_cap(self, a: Answers) -> bool:
        held = self.current.toml.get("month_cap_usd")
        while True:
            typed = common.ask("The most all runs together may spend in a calendar month, in dollars (UTC)", held or None).strip()
            if typed == "" and not held:
                return False
            value = common.money(typed)
            if value is None:
                common.say("A sum is digits, with up to six places after a point: 40 or 40.00.")
                continue
            if Decimal(value) == 0:
                common.say("The month's cap cannot be zero.")
                continue
            a.cap = value
            return True

    # ---- the files

    def owner(self, a: Answers) -> tuple[int, int]:
        return a.checkouts[0].owner

    def team_toml(self, a: Answers) -> str:
        lines = ["# The team container's answers, written by `poisson-team deploy`.",
                 "# No key's value and no passphrase is held here.",
                 f"schema = {json.dumps(TOML_SCHEMA)}",
                 f"name = {json.dumps(a.name)}",
                 f"address = {json.dumps(a.address)}",
                 f"port = {a.port}",
                 f"https = {a.https}",
                 f"month_cap_usd = {json.dumps(a.cap)}",
                 "",
                 "[image]",
                 f"tag = {json.dumps(self.image_tag)}",
                 f"digest = {json.dumps(self.image_id or '')}"]
        for one in a.checkouts:
            lines += ["", "[[checkout]]", f"path = {json.dumps(one.path)}", f"system = {json.dumps(one.system)}",
                      f"key = {json.dumps(one.key or '')}", f"owner = [{one.owner[0]}, {one.owner[1]}]"]
        held = sorted(self.held_keys() | set(a.keys))
        for name in held:
            lines += ["", "[[key]]", f"name = {json.dumps(name)}", f"copied_to = {json.dumps('data/keys/' + name)}"]
        return "\n".join(lines) + "\n"

    def compose_yaml(self, a: Answers) -> str:
        return render_compose(self.folder, a, self.image_ref())

    def egress(self, a: Answers) -> str:
        return "".join(h + "\n" for h in a.hosts)

    def tls_change(self, a: Answers) -> str | None:
        """What the screen says of the certificate, when deploy would change it."""
        tls_dir = self.folder / "data" / "tls"
        if a.https == 3:
            return None
        if a.https == 2:
            if self.current.toml.get("https") != 2 or self.current.toml.get("address") != a.address:
                return f"The certificate and key in {self.imports}/ will be copied into the team folder."
            return None
        cert = tls_dir / "cert.pem"
        if not cert.is_file():
            return "A certificate will be made for this address."
        if self.current.toml.get("https") != 1 or not tls.names_address(cert, a.address):
            return "A new certificate will be made for this address."
        left = tls.days_left(cert)
        if left is None or left < tls.RENEW_DAYS:
            return f"The certificate has {max(left or 0, 0)} days left: a new one will be made."
        return None

    # ---- the run

    def run(self) -> int:
        if not self.files_only and not docker.socket_answers():
            common.say("deploy needs the Docker socket: add -v /var/run/docker.sock:/var/run/docker.sock to the line, "
                       "or run deploy --files-only to write the files and start nothing.")
            return 2
        self.host = None
        if not self.files_only:
            self.image_id = docker.image_id(self.image_tag)
            self.host = docker.host_name()
        else:
            # Without asking Docker, a folder already on this image keeps the digest a deploy
            # with the socket recorded for it: the files are the same as that deploy wrote.
            image = self.current.toml.get("image") if isinstance(self.current.toml.get("image"), dict) else {}
            digest = image.get("digest")
            if image.get("tag") == self.image_tag and isinstance(digest, str) and digest.startswith("sha256:"):
                self.image_id = digest
        a = Answers()
        try:
            self.ask_name(a)
            self.ask_address(a)
            self.ask_port(a)
            self.ask_https(a)
            self.ask_passphrase(a)
            self.ask_checkouts(a)
            self.ask_keys(a)
            self.ask_hosts(a)
            if not self.ask_cap(a):
                common.say(NOTHING)
                return 0
        except common.Ended:
            common.say("")
            common.say(NOTHING)
            return 0
        new = {"team.toml": self.team_toml(a), "compose.yaml": self.compose_yaml(a), "egress.txt": self.egress(a)}
        notes = []
        certificate = self.tls_change(a)
        if certificate:
            notes.append(certificate)
        if a.passphrase is not None and self.current.deployed:
            notes.append("The team's passphrase will be changed: every session made before is refused from then.")
        for name, file in a.keys.items():
            notes.append(f"The key {name} will be copied from {self.imports}/{file}.")
        version = self.version_json()
        if self.current.deployed and not notes and all(self.current.files.get(n) == t for n, t in new.items()) \
                and self._version_held() == version:
            if self.files_only:
                # Nothing is restarted here. A list the running edge does not hold is said, with
                # the line that puts it in force; without the socket the edge cannot be read.
                lines = self.restart_said() or []
                common.say("This team is already deployed: no file changed." if lines and docker.socket_answers() else ALREADY)
                for one in lines:
                    common.say(one)
                return 0
            if edge_behind(self.folder):
                common.say("This team is already deployed: no file changed.")
                return 0 if hosts_in_force(self.folder) else 1
            common.say(ALREADY)
            return 0
        common.say("")
        for name, text in new.items():
            old = self.current.files.get(name)
            if old == text:
                continue
            before = old.splitlines() if old is not None else []
            for line in difflib.unified_diff(before, text.splitlines(), "/dev/null" if old is None else f"a/{name}", f"b/{name}",
                                             lineterm=""):
                common.say(line)
        for note in notes:
            common.say(note)
        common.say(f"All runs together may spend at most {common.dollars(a.cap)} a calendar month.")
        question = "Write it?" if self.files_only else "Write and start it?"
        if not sys.stdin.isatty():
            # With standard input not a terminal it prints the same, question and all,
            # reads no answer, and writes nothing.
            common.say(f"{question} [y/N] ")
            common.say("Standard input is not a terminal, so no answer is read.")
            common.say(NOTHING)
            return 2
        said = common.confirm(question)
        if not said:
            common.say(NOTHING)
            return 0
        made_cert = self.write(a, new, version)
        if self.files_only:
            return self.done_files_only(a, made_cert)
        return self.start(a, made_cert)

    def version_json(self) -> bytes:
        return common.dumps({"schema": DATA_SCHEMA, "written_by": self.image_tag})

    def _version_held(self) -> bytes | None:
        try:
            return (self.folder / "data" / "version.json").read_bytes()
        except OSError:
            return None

    def write(self, a: Answers, new: dict[str, str], version: bytes) -> bytes | None:
        """Exactly the team folder's paths, through a temporary file and one rename each."""
        owner = self.owner(a)
        folder, data = self.folder, self.folder / "data"
        folder.mkdir(parents=True, exist_ok=True)
        common.make_folder(data, 0o700, owner)
        for sub in ("tls", "gate", "keys"):
            common.make_folder(data / sub, 0o700, owner)
        gate = data / "gate"
        if not (gate / "secret").exists():
            import secrets
            common.write_atomic(gate / "secret", secrets.token_bytes(32), 0o600, owner)
        if a.passphrase is not None:
            logins.write(gate, logins.document(a.passphrase, common.now()), owner)
        made_cert = None
        if self.tls_change(a):
            if a.https == 2:
                cert, key = (self.imports / "cert.pem").read_bytes(), (self.imports / "key.pem").read_bytes()
            else:
                cert, key = tls.make(a.address)
                made_cert = cert
            common.write_atomic(data / "tls" / "key.pem", key, 0o600, owner)
            common.write_atomic(data / "tls" / "cert.pem", cert, 0o644, owner)
        held = self.held_keys()
        for name, file in a.keys.items():
            if name in held:
                continue                                  # copied once, never overwritten
            common.write_atomic(data / "keys" / name, (self.imports / file).read_bytes(), 0o600, owner)
        if self._version_held() != version:
            common.write_atomic(data / "version.json", version, 0o600, owner)
        # The list's file is written only when the list changes: a running edge is restarted
        # when the file is newer than its start, and a deploy that changes something else must
        # not end the tunnels it has open.
        if self.current.files.get("egress.txt") != new["egress.txt"] or not (folder / "egress.txt").is_file():
            common.write_atomic(folder / "egress.txt", new["egress.txt"].encode("utf-8"), 0o644)
        common.write_atomic(folder / "compose.yaml", new["compose.yaml"].encode("utf-8"), 0o644)
        common.write_atomic(folder / "team.toml", new["team.toml"].encode("utf-8"), 0o600)
        for name, file in a.keys.items():
            common.say(f"The key {name} is copied into the team folder. Delete {self.imports}/{file} now.")
        return made_cert

    def _said_after(self, a: Answers, made_cert: bytes | None) -> None:
        if a.https == 1:
            cert = (self.folder / "data" / "tls" / "cert.pem").read_bytes()
            common.say(f"The certificate's SHA-256 fingerprint is {tls.fingerprint(cert)}. Browsers warn until each machine "
                       "trusts it: check the fingerprint once, or install the certificate on the team's machines.")
            common.say(f"The certificate is the file {self.folder / 'data' / 'tls' / 'cert.pem'}; a browser shows the same "
                       "fingerprint under the warning's certificate details.")
        if a.made and a.passphrase:
            common.say(f"The team's passphrase is {a.passphrase}")
            common.say("It is shown only now. Pass it to the team your own way.")

    def done_files_only(self, a: Answers, made_cert: bytes | None) -> int:
        common.say(f"The files are written in {self.folder}.")
        self._said_after(a, made_cert)
        common.say("Start it with:")
        common.say("  " + docker.compose_line(str(self.folder), "up", "-d"))
        if self.current.deployed and self.current.files.get("egress.txt") != self.egress(a):
            common.say("The hosts list changed. A running edge container takes it when it is restarted:")
            if docker.socket_answers():
                common.say("  " + docker.compose_line(str(self.folder), "restart", docker.EDGE_SERVICE, project=docker.project_of()))
            else:
                common.say("  " + docker.compose_line(str(self.folder), "restart", docker.EDGE_SERVICE))
                common.say(OTHER_PROJECT)
        elif self.current.deployed:
            for one in self.restart_said() or []:
                common.say(one)
        return 0

    def restart_said(self) -> list[str] | None:
        """What `--files-only` says of a hosts list this deploy did not change: the restart line
        when a running edge does not hold the list on disk, or was started before the file was
        last written; the same line, said as something to check, when there is no socket to ask
        through; `None` when the edge holds it or is not running."""
        if not docker.socket_answers():
            line = "  " + docker.compose_line(str(self.folder), "restart", docker.EDGE_SERVICE)
            return ["Without the Docker socket deploy cannot see which hosts list a running edge container holds. If egress.txt "
                    "was changed since that container started, the list as written is in force once it is restarted:", line,
                    OTHER_PROJECT]
        line = "  " + docker.compose_line(str(self.folder), "restart", docker.EDGE_SERVICE, project=docker.project_of())
        if edge_behind(self.folder):
            return ["The running edge container does not hold the hosts list as it is written, or has tunnels open from before "
                    "it was written. The list is in force, and those tunnels are closed, when it is restarted:", line]
        return None

    def start(self, a: Answers, made_cert: bytes | None) -> int:
        line = docker.compose_line(str(self.folder), "up", "-d")
        common.say(line)
        done = docker.compose(str(self.folder), "up", "-d")
        if done.returncode != 0:
            common.say("docker compose could not start the service. The files stay; run start once it is fixed.")
            return 1
        if not hosts_in_force(self.folder):
            return 1
        if not wait_health():
            common.say(f"The lab did not report healthy in {HEALTH_SECONDS} seconds. Its log's last 20 lines:")
            sys.stdout.write(docker.logs(LAB_CONTAINER, 20))
            common.say("The files stay: fix what the log says, then run start.")
            return 1
        common.say(f"Open {public_address(a.address, a.port)}/ from any machine that can reach this server.")
        self._said_after(a, made_cert)
        for line in system_lines(self.folder, a.checkouts):
            common.say(line)
        for line in commands(self.folder, self.image_tag):
            common.say(line)
        return 0


def _hosts_written(folder: Path) -> str:
    try:
        return (folder / "egress.txt").read_text(encoding="utf-8")
    except OSError:
        return ""


def edge_behind(folder: Path) -> bool | None:
    """Whether the running edge container has to be restarted for `egress.txt`, as it is on disk,
    to be in force: `None` when no edge is running.

    Docker gives the edge the file that was at the path when the container started, so a new
    file put in its place is not the one the edge reads: the two lists differ. A file written in
    place is the one the edge reads, at every tunnel asked for, so the lists are equal; but a
    tunnel opened before the write stays open, to a host that may be off the list now. The file
    having changed since the edge's start is what shows that. Its change time says when, since
    no write sets it back: a copy that keeps its source's modification time (`cp -p`, `rsync
    -t`) does not. A change in the same instant as the start counts as after it, since times
    kept to the second cannot tell the two apart. An edge whose start time cannot be read is
    behind, since nothing then shows that it started after the file changed."""
    held = docker.edge_hosts()
    if held is None:
        return None
    if held != _hosts_written(folder):
        return True
    started = docker.started_ns()
    if started is None:
        return True                             # a start time that cannot be read cannot show the edge is newer
    try:
        written = (folder / "egress.txt").stat().st_ctime_ns
    except OSError:
        return False
    return written >= started


def hosts_in_force(folder: Path) -> bool:
    """Make the running edge container hold `egress.txt` as it is on disk, with no tunnel open
    from before the file was written, and say whether it does.

    After the containers are up, `edge_behind` says whether the edge reads another list than the
    file's or was started before the file was last written. If so the edge alone is restarted,
    which gives it the file as written and ends every tunnel it had open, and the list is read
    again. The `lab` container, and any job in it, is not touched. A list that is still not the
    file's ends the command with exit 1 and the list in force."""
    wanted = _hosts_written(folder)
    if edge_behind(folder) is False:
        return True
    # The edge is restarted under the compose project it runs in: a restart under another
    # project acts on nothing and still exits 0. The restart is taken as done only when the
    # edge's start time is new, since after an edit in place the lists were equal already.
    project = docker.project_of()
    before = docker.started_ns()
    common.say(docker.compose_line(str(folder), "restart", docker.EDGE_SERVICE, project=project))
    done = docker.compose(str(folder), "restart", docker.EDGE_SERVICE, project=project)
    deadline = time.monotonic() + EDGE_SECONDS
    while done.returncode == 0:
        now = docker.edge_hosts()
        after = docker.started_ns()
        # A restart counts when the edge now starts after the file last changed, and, where its
        # start before the restart was read, after that too: an old start read only now is not one.
        if now == wanted and after is not None and (before is None or after > before) and edge_behind(folder) is False:
            common.say("The edge container was restarted to take the hosts list as written: the list is in force now, "
                       "and tunnels that were open are closed.")
            return True
        if time.monotonic() >= deadline:
            break
        time.sleep(1)
    now = docker.edge_hosts()
    common.say("The hosts list as written is not in force: the edge container could not be restarted to take it.")
    common.say("The hosts it lets through now: " + (", ".join(now.split()) or "none") + "." if now is not None
               else "The edge container is not running.")
    common.say("The files stay. Run stop, then start, and the list as written is in force.")
    return False


def wait_health(seconds: float = HEALTH_SECONDS) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if docker.health() == "healthy":
            return True
        time.sleep(2)
    return False


def system_lines(folder: Path, checkouts: list[Checkout]) -> list[str]:
    """One line a system, registered or why not, from what the lab wrote."""
    try:
        held = common.read_json(folder / "data" / "envs" / "status.json")
        rows = {r["folder"]: r for r in held.get("systems", []) if isinstance(r, dict)}
    except (OSError, ValueError, KeyError, AttributeError):
        rows = {}
    width = max([len(c.system) for c in checkouts] + [10])
    out = []
    for one in checkouts:
        row = rows.get(one.path)
        if row is None:
            out.append(f"{one.system.ljust(width)}  not known yet: the lab has not said")
        elif row.get("state") == "registered":
            out.append(f"{one.system.ljust(width)}  registered")
        else:
            out.append(f"{one.system.ljust(width)}  not registered: {row.get('why') or 'the lab did not say why'}")
    return out


def deploy_line(folder: Path, image: str, verb: str) -> str:
    return f"docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock -v {folder}:{folder} {image} {verb}"


def commands(folder: Path, image: str) -> list[str]:
    """The verbs' commands, each the deploy line with another word, and Docker's own beside them."""
    return ["",
            "Stop it:            " + deploy_line(folder, image, "stop"),
            "Start it again:     " + deploy_line(folder, image, "start"),
            "Its state:          " + deploy_line(folder, image, "status"),
            "Upgrade:            the same line with the new image's tag, and upgrade",
            "Remove it:          " + deploy_line(folder, image, "remove") + "   (add --delete-data to delete the team folder)",
            "A new passphrase:   docker exec -it " + LAB_CONTAINER + " poisson-team login",
            f"With Docker alone:  docker compose -p {PROJECT} stop · docker compose -p {PROJECT} start · docker compose -p {PROJECT} down"]


# ---------------------------------------------------------------- compose.yaml


def template() -> str:
    """`team/compose.template.yaml`, beside the package in the repo and in the image."""
    here = Path(__file__).resolve()
    for candidate in (here.parents[2] / TEMPLATE_NAME, Path("/opt/poisson/team") / TEMPLATE_NAME):
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
    raise FileNotFoundError(TEMPLATE_NAME)


def render_compose(folder: Path, a: Answers, image: str) -> str:
    owner = a.checkouts[0].owner if a.checkouts else (0, 0)
    proxy = f"http://edge:{PROXY_PORT}"
    no_proxy = "127.0.0.1,localhost,::1"
    published = f"127.0.0.1:{a.port}:{GATE_PORT}" if a.https == 3 else f"{a.port}:{GATE_PORT}"
    volumes = "".join(f"      - type: bind\n        source: {json.dumps(c.path)}\n        target: {json.dumps(c.path)}\n" for c in a.checkouts)
    values = {
        "image": json.dumps(image), "user": json.dumps(f"{owner[0]}:{owner[1]}"), "data": json.dumps(str(folder / "data")),
        "egress": json.dumps(str(folder / "egress.txt")), "published": json.dumps(published),
        "proxy": json.dumps(proxy), "no_proxy": json.dumps(no_proxy), "name": json.dumps(a.name),
        "public": json.dumps(public_address(a.address, a.port)), "address": json.dumps(a.address),
        "port": json.dumps(str(a.port)), "https": json.dumps(str(a.https)), "cap": json.dumps(a.cap),
        "checkouts": json.dumps(json.dumps([c.path for c in a.checkouts])),
    }
    text = template()
    text = text.replace("{{checkout_volumes}}\n", volumes)
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


# ---------------------------------------------------------------- the verbs


def _folder_or_none(folder: Path) -> Current | None:
    current = read_current(folder)
    if not current.deployed:
        common.say(f"There is no team in {folder}: run deploy first.")
        return None
    return current


def _needs_socket() -> bool:
    if docker.socket_answers():
        return True
    common.say("This needs the Docker socket: add -v /var/run/docker.sock:/var/run/docker.sock to the line.")
    return False


def stop(folder: Path) -> int:
    if _folder_or_none(folder) is None or not _needs_socket():
        return 1
    done = docker.compose(str(folder), "stop")
    if done.returncode != 0:
        return 1
    common.say("Both containers are stopped. A job that was running is stopped by a person, and what had finished is kept.")
    return 0


def start(folder: Path) -> int:
    if _folder_or_none(folder) is None or not _needs_socket():
        return 1
    done = docker.compose(str(folder), "up", "-d")
    if done.returncode != 0:
        return 1
    if not hosts_in_force(folder):
        return 1
    if not wait_health():
        common.say(f"The lab did not report healthy in {HEALTH_SECONDS} seconds. Its log's last 20 lines:")
        sys.stdout.write(docker.logs(LAB_CONTAINER, 20))
        return 1
    common.say("Both containers are running.")
    return 0


def _checkouts(current: Current) -> list[str]:
    return [r["path"] for r in current.toml.get("checkout") or [] if isinstance(r, dict) and isinstance(r.get("path"), str)]


def remove(folder: Path, delete_data: bool) -> int:
    current = _folder_or_none(folder)
    if current is None or not _needs_socket():
        return 1
    name = str(current.toml.get("name") or "")
    if delete_data:
        try:
            typed = common.ask(f"This deletes {folder}, every record of the team container's. Type the team's name, {name}, to go on")
        except common.Ended:
            typed = None
        if typed != name:
            common.say("Nothing was deleted.")
            return 1
    done = docker.compose(str(folder), "down")
    if done.returncode != 0:
        common.say("docker compose could not remove the service. Nothing was deleted.")
        return 1
    if not delete_data:
        common.say(f"Both containers and their two networks are removed. Kept: the team folder {folder}, and every checkout:")
        for path in _checkouts(current):
            common.say(f"  {path}")
        common.say("Delete the team folder with remove --delete-data, or start the team again with deploy.")
        return 0
    for child in list(folder.iterdir()):
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    image = os.environ.get("POISSON_TEAM_IMAGE", "")
    ref = docker.image_id(image) or image
    gone = docker.run("run", "--rm", "--network", "none", "--mount", f"type=bind,src={folder.parent},dst={folder.parent}",
                      ref, "_rmdir", str(folder), timeout=120)
    if gone.returncode == 0:
        common.say(f"Both containers and their networks are removed, and {folder} is deleted.")
    else:
        common.say(f"Both containers and their networks are removed, and {folder} is emptied; delete the empty folder on the server.")
    for path in _checkouts(current):
        common.say(f"{path} is a checkout, and is not touched. The lab left .poisson/ and Prove's store, {STORE}/ (unless its "
                   "poisson.toml names another), in it: delete them or keep them.")
    return 0


def _version_key(tag: str) -> tuple[Any, ...] | None:
    """`<lab version>-t<n>`, ordered: the lab's version first, then n."""
    found = re.match(r"^(?:.*:)?(\d+(?:\.\d+)*)(?:(a|b|rc)(\d+))?(?:\.post\d+)?(?:\.dev\d+)?-t(\d+)$", tag)
    if found is None:
        return None
    release = tuple(int(x) for x in found.group(1).split("."))
    release = release + (0,) * (6 - len(release))
    pre = {"a": 0, "b": 1, "rc": 2, None: 3}[found.group(2)]
    return (release, pre, int(found.group(3) or 0), int(found.group(4)))


def read_pins(text: str) -> dict[str, str]:
    try:
        held = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return {}
    out: dict[str, str] = {}
    for pin in held.get("pin") or []:
        if isinstance(pin, dict) and isinstance(pin.get("name"), str):
            out.setdefault(pin["name"], str(pin.get("version")))
    return out


def running_jobs(folder: Path) -> list[str]:
    found = []
    for file in sorted((folder / "data" / "lab" / "jobs").glob("*/job.json")):
        try:
            job = common.read_json(file).get("job") or {}
        except (OSError, ValueError, AttributeError):
            continue
        if job.get("status") in ("queued", "running"):
            found.append(str(job.get("name")))
    return found


def upgrade(folder: Path, stop_jobs: bool) -> int:
    current = read_current(folder)
    if not current.deployed:
        common.say(f"There is no team in {folder}: run deploy first.")
        return 1
    new_tag = os.environ.get("POISSON_TEAM_IMAGE", "")
    try:
        old_tag = str(common.read_json(folder / "data" / "version.json").get("written_by") or "")
    except (OSError, ValueError, AttributeError):
        old_tag = str((current.toml.get("image") or {}).get("tag") or "")
    old_key, new_key = _version_key(old_tag), _version_key(new_tag)
    if old_key is not None and new_key is not None and new_key < old_key:
        common.say(f"This image, {new_tag}, is older than {old_tag}, which wrote this team folder: nothing was changed.")
        return 1
    if new_tag == old_tag:
        # No image to change. A hosts list changed by hand is still put in force, as `deploy`
        # and `start` do, when the containers run and the socket is there to ask through.
        if docker.socket_answers() and edge_behind(folder):
            if not hosts_in_force(folder):
                return 1
            common.say(f"This team folder is on {new_tag} already: no file was changed.")
            return 0
        common.say(f"This team folder is on {new_tag} already: nothing was changed.")
        return 0
    if not _needs_socket():
        return 1
    jobs = running_jobs(folder)
    if jobs and not stop_jobs:
        common.say(f"A job is running ({', '.join(jobs)}): run upgrade again once it ends, or with --stop-jobs to stop it.")
        return 1
    old_ref = str((current.toml.get("image") or {}).get("digest") or "") or old_tag
    old_pins = read_pins(docker.out(docker.run("run", "--rm", "--network", "none", "--entrypoint", "cat", old_ref,
                                                "/opt/poisson/pins.toml", timeout=300)))
    try:
        new_pins = read_pins(PINS.read_text(encoding="utf-8"))
    except OSError:
        new_pins = {}
    common.say(f"From {old_tag} to {new_tag}. The pins, old → new:")
    for name in sorted(set(old_pins) | set(new_pins)):
        common.say(f"  {name} {old_pins.get(name, '(none)')} → {new_pins.get(name, '(gone)')}")
    said = common.confirm("Upgrade?")
    if not said:
        common.say("Nothing was changed.")
        return 0
    d = Deploy(folder, files_only=False)
    d.image_id = docker.image_id(new_tag)
    a = answers_of(current)
    owner = a.checkouts[0].owner if a.checkouts else (0, 0)
    common.write_atomic(folder / "compose.yaml", d.compose_yaml(a).encode("utf-8"), 0o644)
    common.write_atomic(folder / "team.toml", d.team_toml(a).encode("utf-8"), 0o600)
    common.write_atomic(folder / "data" / "version.json", d.version_json(), 0o600, owner)
    common.say(docker.compose_line(str(folder), "up", "-d"))
    done = docker.compose(str(folder), "up", "-d")
    if done.returncode == 0 and not hosts_in_force(folder):
        return 1
    if done.returncode != 0 or not wait_health(600):
        common.say("The new image did not report healthy. Its log's last 20 lines:")
        sys.stdout.write(docker.logs(LAB_CONTAINER, 20))
        return 1
    common.say(f"Upgraded to {new_tag}.")
    for line in system_lines(folder, a.checkouts):
        common.say(line)
    return 0


def answers_of(current: Current) -> Answers:
    t = current.toml
    a = Answers(name=str(t.get("name") or ""), address=str(t.get("address") or ""), port=int(t.get("port") or 443),
                https=int(t.get("https") or 1), cap=str(t.get("month_cap_usd") or ""))
    for row in t.get("checkout") or []:
        if isinstance(row, dict) and isinstance(row.get("path"), str):
            owner = row.get("owner") or [0, 0]
            a.checkouts.append(Checkout(row["path"], str(row.get("system") or ""), row.get("key") or None, (int(owner[0]), int(owner[1]))))
    a.hosts = [h.strip() for h in current.files.get("egress.txt", "").splitlines() if h.strip()]
    return a


def status(folder: Path) -> int:
    """`status`: the containers' states, the image's tag and digest, the pins, each
    system's state, this month's spend against the cap, and the certificate's days left.
    Writes nothing."""
    current = _folder_or_none(folder)
    if current is None or not _needs_socket():
        return 1
    from . import gate

    t = current.toml
    image = t.get("image") or {}
    for name in (LAB_CONTAINER, EDGE_CONTAINER):
        found = docker.inspect(name)
        if found is None:
            common.say(f"{name}  not there")
            continue
        state = (found.get("State") or {})
        health = (state.get("Health") or {}).get("Status")
        common.say(f"{name}  {state.get('Status') or 'unknown'}" + (f", {health}" if health else ""))
    common.say(f"image  {image.get('tag') or '(not known)'}  {image.get('digest') or '(no digest)'}")
    pins = {}
    try:
        pins = read_pins(PINS.read_text(encoding="utf-8"))
    except OSError:
        pass
    for name, version in sorted(pins.items()):
        common.say(f"  {name} {version}")
    a = answers_of(current)
    for line in system_lines(folder, a.checkouts):
        common.say(line)
    jobs = []
    for file in sorted((folder / "data" / "lab" / "jobs").glob("*/job.json")):
        try:
            job = common.read_json(file).get("job")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(job, dict):
            jobs.append(job)
    spent, held = gate.month_figures(jobs, common.now())
    common.say(f"This month: {common.dollars(spent)} of {common.dollars(a.cap)} spent" +
               (f", {common.dollars(held)} held by runs going" if held else "") + ".")
    if a.https == 1:
        left = tls.days_left(folder / "data" / "tls" / "cert.pem")
        if left is not None:
            common.say(f"The certificate has {left} days left; deploy makes a new one once fewer than {tls.RENEW_DAYS} are left.")
    return 0


# ---------------------------------------------------------------- the command line


def main(verb: str, argv: list[str]) -> int:
    folder = Path(DEFAULT_FOLDER)
    flags = set()
    rest = list(argv)
    while rest:
        word = rest.pop(0)
        if word == "--folder" and rest:
            folder = Path(rest.pop(0))
        elif word.startswith("--folder="):
            folder = Path(word.split("=", 1)[1])
        elif word in ("--files-only", "--stop-jobs", "--delete-data"):
            flags.add(word)
        else:
            sys.stderr.write(f"poisson-team {verb}: {word} is not known.\n")
            return 2
    folder = Path(os.path.abspath(folder))
    if verb == "deploy":
        return Deploy(folder, "--files-only" in flags).run()
    if verb == "stop":
        return stop(folder)
    if verb == "start":
        return start(folder)
    if verb == "remove":
        return remove(folder, "--delete-data" in flags)
    if verb == "upgrade":
        return upgrade(folder, "--stop-jobs" in flags)
    if verb == "status":
        return status(folder)
    sys.stderr.write(f"poisson-team: {verb} is not a verb.\n")
    return 2
