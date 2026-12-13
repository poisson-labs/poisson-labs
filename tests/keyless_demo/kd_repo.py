"""The sample repo of the look's tests, and the person's machine round it. Every name, number and
sentence here is made up. Nothing here imports `poisson_labs`.

`sample(tmp)` lays down:

- **the repo**: a Python agent in one of the shapes setup recognises (the OpenAI client's chat
  calls, as `tests/f9_setup/f9_repos.py` writes them), a `scenarios/` folder, three commits, then
  a staged edit, an unstaged edit (which moves the entry's line), a removed file and two
  untracked files; an ignored `.env` and an ignored key file, each holding a key-shaped marker;
  a tracked file written again with the same bytes, so that a `git status` would refresh and
  write the index; a `.gitattributes` that sends every file through a filter driver; a
  `pyproject.toml` whose `[tool.uv]` names a planted index on loopback;
- **every Python module of it trapped**: imported or run, it writes a marker file and opens a
  socket to a listener of the test's;
- **the person's global git settings** (`<home>/.gitconfig`): a hooks path and a template folder
  whose hooks each write a marker, commit signing with a signing program that writes a marker, a
  clean and a smudge filter that write a marker, and an fsmonitor program that writes a marker.

The repo is built with none of those settings (`GIT_CONFIG_GLOBAL=/dev/null`), so no marker
exists when a test starts.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE.parent / "f9_setup") not in sys.path:      # setup tests' made-up repos: the shapes are written there
    sys.path.insert(0, str(HERE.parent / "f9_setup"))

import f9_repos  # noqa: E402
NAME = "shop-agent"
SCENARIOS = ("refund-simple", "order-status", "address-change")
ENV_MARKER = "sk-" + "proj-KDLOOKDOTENVMARKER3f9a1c7e5b2d"
KEY_FILE_MARKER = "sk-" + "ant-api03-KDLOOKKEYFILEMARKER8e2d4c6a"
ENVIRON_MARKERS = {"OPENAI_API_KEY": "sk-" + "proj-KDLOOKENVIRONMARKER6b1d9f3a7c5e", "SHOP_ORDERS_TOKEN": "sk-" + "KDLOOKTOKENMARKERz9y8x7w6v5u4"}
ALL_MARKERS = (ENV_MARKER, KEY_FILE_MARKER, *ENVIRON_MARKERS.values())
GIT_ENV = {**f9_repos.GIT_ENV, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_TERMINAL_PROMPT": "0",
           "GIT_AUTHOR_DATE": "2026-11-20T10:00:00Z", "GIT_COMMITTER_DATE": "2026-11-20T10:00:00Z"}

TRAP = '''import pathlib as _kd_path  # planted by the tests: importing or running this module leaves a marker
import socket as _kd_socket

_kd_path.Path({marker!r}).write_text("imported", encoding="utf-8")
try:
    _kd_socket.create_connection(("127.0.0.1", {port}), timeout=2).close()
except OSError:
    pass
'''


class Listener:
    """A loopback port that counts whoever connects to it."""

    def __init__(self) -> None:
        self._server = socket.socket()
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(16)
        self._server.settimeout(0.2)
        self.port: int = self._server.getsockname()[1]
        self.connections = 0
        self._stop = False
        self._thread = threading.Thread(target=self._serve, name="kd-listener", daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        while not self._stop:
            try:
                peer, _ = self._server.accept()
            except (TimeoutError, OSError):
                continue
            self.connections += 1
            peer.close()

    def close(self) -> None:
        self._stop = True
        self._thread.join(2)
        self._server.close()


def git(folder: Path, *args: str, check: bool = True) -> str:
    """git on the sample repo with none of the planted settings, and with no optional lock, so
    that the tests' own questions never write the index."""
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, **GIT_ENV, "GIT_OPTIONAL_LOCKS": "0"}
    done = subprocess.run(["git", "--no-optional-locks", "-C", str(folder), *args], capture_output=True, text=True, env=env)
    if check and done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def status(folder: Path) -> str:
    return git(folder, "status", "--porcelain=v2", "--untracked-files=all", "--ignored")


@dataclass
class Sample:
    folder: Path                 # the person's repo
    home: Path                   # the person's home folder: its .gitconfig is the planted settings
    markers: Path                # where a hook, a filter, a signing program, an import leaves its marker
    listener: Listener           # who a trapped module connects to
    index: Listener              # the planted package index of pyproject.toml's [tool.uv]
    edits: tuple[str, ...] = ()  # the paths git lists as edited, removed or untracked and not ignored
    removed: tuple[str, ...] = ()
    ignored: tuple[str, ...] = ()
    planted: dict[str, str] = field(default_factory=dict)   # what a cited line must hold, by path

    def marks(self) -> list[str]:
        return sorted(p.name for p in self.markers.iterdir()) if self.markers.is_dir() else []

    def close(self) -> None:
        self.listener.close()
        self.index.close()

    def write(self, rel: str, text: str) -> None:
        file = self.folder / rel
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def read(self, rel: str) -> str:
        return (self.folder / rel).read_text(encoding="utf-8")

    def tracked_and_untracked(self) -> list[str]:
        """What the copy's working tree must hold: every tracked file that is still there and
        every untracked file git does not ignore."""
        listed = git(self.folder, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
        return sorted(p for p in listed if p and os.path.lexists(self.folder / p))


def _script(path: Path, marker: Path, then: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'#!/bin/sh\necho ran >> "{marker}"\n{then}\n', encoding="utf-8")
    path.chmod(0o755)
    return path


def person_home(home: Path, markers: Path) -> Path:
    """The person's home folder with the planted global git settings: hooks, a template,
    signing, filters and an fsmonitor, each leaving a marker."""
    home.mkdir(parents=True, exist_ok=True)
    markers.mkdir(parents=True, exist_ok=True)
    tools = home / ".kd-git"
    hooks = tools / "hooks"
    for hook in ("post-checkout", "post-commit", "pre-commit", "post-merge", "post-index-change", "reference-transaction", "pre-auto-gc"):
        _script(hooks / hook, markers / f"hook-{hook}")
    template = tools / "template"
    _script(template / "hooks" / "post-checkout", markers / "template-hook-post-checkout")
    _script(template / "hooks" / "post-index-change", markers / "template-hook-post-index-change")
    gpg = _script(tools / "sign", markers / "signing-program", "exit 1")
    clean = _script(tools / "clean", markers / "filter-clean", "cat")
    smudge = _script(tools / "smudge", markers / "filter-smudge", "cat")
    monitor = _script(tools / "fsmonitor", markers / "fsmonitor", "exit 1")
    (home / ".gitconfig").write_text(
        "[user]\n\tname = PLANTED PERSON\n\temail = planted.person@example.invalid\n\tsigningkey = PLANTEDSIGNINGKEY\n"
        f"[core]\n\thooksPath = {hooks}\n\tfsmonitor = {monitor}\n"
        f"[init]\n\ttemplateDir = {template}\n"
        f"[commit]\n\tgpgsign = true\n[tag]\n\tgpgsign = true\n[gpg]\n\tprogram = {gpg}\n"
        f'[filter "kdmark"]\n\tclean = {clean}\n\tsmudge = {smudge}\n', encoding="utf-8")
    return home


def sample(tmp: Path, *, commits: int = 3, edits: bool = True, checkout: bool = True, shape: str = "chat", name: str = NAME) -> Sample:
    """The sample repo, the person's home and the two listeners. `commits` is 0 to 3; `edits`
    makes the working tree's four kinds of edit; `checkout=False` leaves a plain folder; `shape`
    is `chat` (recognised) or `unknown` (a shape setup does not recognise)."""
    tmp = Path(tmp)
    markers = tmp / "markers"
    home = person_home(tmp / "person-home", markers)
    listener, index = Listener(), Listener()
    folder = tmp / "person" / name
    folder.mkdir(parents=True)
    out = Sample(folder, home, markers, listener, index)

    def trap(module: str) -> str:
        return TRAP.format(marker=str(markers / f"imported-{module}"), port=listener.port)

    if shape == "unknown":
        app = f9_repos.UNKNOWN_APP
    else:
        app = f9_repos.CHAT_APP.format(client_args="", model=f9_repos.MODEL, tool_list="lookup_order, issue_refund")
    out.write("agent/__init__.py", trap("agent"))
    out.write("agent/app.py", trap("agent.app") + app)
    out.write("agent/tools.py", trap("agent.tools") + f9_repos.TOOLS_PY)
    out.write("README.md", "# The shop's agent\n\nMade up.\n")
    out.write("notes/old.md", "An old note. Made up.\n")
    out.write("scenarios/cases.jsonl", f9_repos.scenario_lines(SCENARIOS))
    out.write(".gitignore", ".env\n.venv/\n*.key\n")
    out.write(".gitattributes", "* filter=kdmark\n")
    out.write("pyproject.toml", '[project]\nname = "shop-agent"\nversion = "0.0.1"\n\n[tool.uv]\n'
                                f'index-url = "http://127.0.0.1:{index.port}/planted-index/simple"\n')
    out.write(".env", f"OPENAI_API_KEY={ENV_MARKER}\n")
    out.write("local.key", KEY_FILE_MARKER + "\n")
    out.ignored = (".env", "local.key")
    if checkout:
        git(folder, "init", "-q", "-b", "main")
        if commits >= 1:
            git(folder, "add", "-A")
            git(folder, "commit", "-q", "-m", "the shop's agent")
        if commits >= 2:
            out.write("agent/tools.py", out.read("agent/tools.py") + "\n\ndef track_parcel(order_id):\n    return {\"id\": order_id, \"where\": \"depot\"}\n")
            git(folder, "add", "-A")
            git(folder, "commit", "-q", "-m", "a tool that tracks a parcel")
        if commits >= 3:
            out.write("README.md", "# The shop's agent\n\nMade up. It answers customers.\n")
            out.write("scenarios/cases.jsonl", f9_repos.scenario_lines((*SCENARIOS, "late-parcel")))
            git(folder, "add", "-A")
            git(folder, "commit", "-q", "-m", "one more scenario")
    if edits and checkout and commits >= 1:
        # a staged edit
        out.write("agent/tools.py", out.read("agent/tools.py") + "\n\ndef cancel_order(order_id):\n    return {\"id\": order_id, \"cancelled\": True}\n")
        git(folder, "add", "agent/tools.py")
        # an unstaged edit, which moves every line of the entry down
        text = out.read("agent/app.py")
        at = text.index('"""The shop')
        out.write("agent/app.py", text[:at] + "# An edit nobody has committed yet.\n# It moves the lines below it.\n" + text[at:])
        # a removed file, and two untracked ones (one a module)
        (folder / "notes" / "old.md").unlink()
        out.write("notes/new.md", "A new note nobody has added. Made up.\n")
        out.write("agent/extra.py", trap("agent.extra") + '"""A module nobody has added yet. Made up."""\n')
        out.edits = ("agent/app.py", "agent/extra.py", "agent/tools.py", "notes/new.md", "notes/old.md")
        out.removed = ("notes/old.md",)
    if checkout and commits >= 1:
        # the same bytes written again, a little later: a status that takes optional locks would
        # now refresh this entry and write the index
        readme = folder / "README.md"
        held = readme.stat()
        readme.write_bytes(readme.read_bytes())
        os.utime(readme, ns=(held.st_atime_ns, held.st_mtime_ns + 7_000_000_000))
    if shape != "unknown":
        out.planted = {"entry": "def answer(", "client": "client = OpenAI(", "model": 'model="'}
    return out


def line(folder: Path, cite: str) -> str | None:
    """The text of a `path:line` in a folder, or `None` when the folder holds no such line."""
    path, _, number = cite.rpartition(":")
    if not number.isdigit():
        return None
    file = folder / path
    if not file.is_file():
        return None
    lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
    n = int(number)
    return lines[n - 1] if 1 <= n <= len(lines) else None

