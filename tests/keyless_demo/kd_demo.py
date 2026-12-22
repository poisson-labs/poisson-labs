"""`poisson demo` in these tests: the six steps at a terminal 92 columns wide, or with none.

A `Stage` is one person's machine round the command: a home folder whose path holds a made-up
user name, a folder of the person's inside it where the command is run, the lab's local server
on a port of this test's own, and four stand-ins first on `PATH` or named in the environment:

- Prove: this folder's stand-in (`standins/look/prove_cli.py`), or the installed `poisson-prove`
  where a test reads what only real Prove keeps (the replies' text);
- the browser: the script `BROWSER` names, which writes down each address it is given and when,
  and opens nothing;
- the keychain: a `security` that writes down how it was asked and holds no key;
- the request spy of `standins/look/spy`, which writes down each request the command sends to
  its own server and can hold one, or change what the command reads of an answer, so that a test
  sees what the command does when the plan the server returns is not the demo's free replay.

Nothing here calls a model or reads a key. The server a run leaves up is stopped when the stage
closes.
"""

from __future__ import annotations

import fcntl
import json
import os
import pty
import re
import shutil
import struct
import subprocess
import sys
import termios
import time
import tomllib
from pathlib import Path
from typing import Any, Mapping, Sequence

import kd_look as lk
import kd_support as s

if str(s.REPO / "tests") not in sys.path:
    sys.path.insert(0, str(s.REPO / "tests"))           # the port helper the test folders share
import lab_ports  # noqa: E402

COLUMNS = 92
#: The made-up user whose home the command runs under. No line the command prints may hold it.
USER = "kdmarkeruser"

# ---- the screen's fixed words
OPENING = "Poisson Labs answers one question: did my change break my agent?"
RECORDED, NOT_RECORDED = "Recorded", "Not recorded"
HEADINGS = {
    1: "Put the sample agent on this machine",
    2: "Read the agent's code to find out how to run it",
    3: "Run the agent as it is",
    4: "Change the agent",
    5: "Play the same conversations again, on the edited agent",
    6: "What the edit did",
}
CLOSING = "Check it, then try your own"
LOOK = "Look:"
READ_FROM_THE_CODE = "Read from the code:"
A_SETUP_FILE_SAYS = "Code cannot say two things, so a setup file says them."
STARTS_AT, MODEL_CALLED, TOOLS_USED = "where a conversation starts", "the model it calls", "the tools it can use"
ASKED_FOR, COUNTS_AS = "what customers ask for", "what counts as"
BASELINE = "This is the baseline."
SMALL_ONE = "A run this size can miss a small one."
HOW_SURE_IS_AT = 'How sure this is, in numbers: "How sure" on the page below, or /stats in `poisson`.'
READ_ONE_BELOW = "Open the page below to read one of them."
OPENING_IT = "(opening in your browser)"
OPEN_IT = "Open it in a browser"
STILL_UP = "The dashboard is running. Stop it with `poisson down`."
FOREGROUND = "Dashboard running. Ctrl-C stops it."
ALREADY_RUN = "This demo has already run in ./{folder}. Here is its result again."
STOPPED_AT = "The demo stopped at step {n}. Nothing after it ran."
SET_THIS_REPO_UP = '"set this repo up"'
PLAN_MADE = "A plan was made. Nothing has run and nothing has been spent."

#: A terminal's escape codes. A carriage return is no escape code: it is how a line is redrawn.
ESCAPES = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()][A-Za-z0-9]|\x1b[=>]")
HEADING = re.compile(r"^── (?:(\d) of 6 ── )?(.+?) ─+$")
ADDRESS = re.compile(r"http://localhost:(\d+)/([A-Za-z0-9_.-]+)/changes/(\d+)")
PLAN_MADE_AT = r"POST \S*/systems/[^/]+/plans$"
PLAN_STARTED_AT = r"POST \S*/plans/[^/]+/start$"


# ---------------------------------------------------------------- what was printed

class Shown:
    """What one run printed, by its parts: the opening, each step's lines under its heading, and
    the closing. A line a redraw wrote over is read as its last state."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.lines = [last_state(line) for line in text.replace("\r\n", "\n").split("\n")]
        self.headings: list[tuple[int | None, str, int]] = []
        for at, line in enumerate(self.lines):
            found = HEADING.match(line)
            if found:
                self.headings.append((int(found.group(1)) if found.group(1) else None, found.group(2), at))
        first = self.headings[0][2] if self.headings else len(self.lines)
        self.opening = self.lines[:first]
        self.steps: dict[int, list[str]] = {}
        self.closing: list[str] = []
        for k, (number, title, at) in enumerate(self.headings):
            end = self.headings[k + 1][2] if k + 1 < len(self.headings) else len(self.lines)
            if number is not None:
                self.steps.setdefault(number, self.lines[at + 1:end])
            elif title == CLOSING:
                self.closing = self.lines[at + 1:end]

    def step(self, number: int) -> str:
        assert number in self.steps, f"step {number} of 6 has no heading:\n{self.text[-2500:]}"
        return "\n".join(self.steps[number])

    def flat(self, number: int | None = None) -> str:
        """A step's words (or the whole screen's) on one line, as a wrapped sentence is read."""
        return " ".join((self.step(number) if number is not None else "\n".join(self.lines)).split())

    def address(self) -> tuple[str, int, str, int]:
        """The change page's address as the closing prints it: the address, its port, the system
        and the change's number."""
        found = ADDRESS.search("\n".join(self.closing))
        assert found, "the closing gives no address of the change's page:\n" + "\n".join(self.closing)
        return found.group(0), int(found.group(1)), found.group(2), int(found.group(3))


def last_state(line: str) -> str:
    """A printed line as it stands on the screen after every redraw of it."""
    parts = [part for part in line.split("\r") if part.strip()]
    return (parts[-1] if parts else "").rstrip()


def widths(text: str) -> list[tuple[int, str]]:
    """Every stretch of a line a terminal drew, with its width: a redraw is each of its states."""
    out = []
    for line in ESCAPES.sub("", text).replace("\r\n", "\n").split("\n"):
        for part in line.split("\r"):
            out.append((len(part.rstrip()), part.rstrip()))
    return out


def between(lines: Sequence[str], start: str, end: str | None = None) -> list[str]:
    """The lines after the one that holds `start`, up to the one that holds `end` (or the end)."""
    at = next((i for i, line in enumerate(lines) if start in line), None)
    assert at is not None, f"no line holds {start!r}:\n" + "\n".join(lines)
    rest = list(lines[at + 1:])
    if end is not None:
        stop = next((i for i, line in enumerate(rest) if end in line), len(rest))
        rest = rest[:stop]
    return rest


def words(text: str) -> list[str]:
    return text.split()


# ---------------------------------------------------------------- a terminal 92 columns wide

class Screen(s.Terminal):
    """The command at a pseudo-terminal of a given width, in plain lines."""

    def __init__(self, argv: Sequence[str], cwd: Path, env: Mapping[str, str], columns: int = COLUMNS) -> None:
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 50, columns, 0, 0))
        self.child = subprocess.Popen(list(argv), cwd=str(cwd),
                                      env={**env, "NO_COLOR": "1", "TERM": "dumb", "COLUMNS": str(columns), "LINES": "50"},
                                      stdin=slave, stdout=slave, stderr=slave, start_new_session=True, close_fds=True)
        os.close(slave)
        self.raw = b""
        self.started = time.monotonic()

    def read_for(self, seconds: float) -> None:
        """Read what is printed in the next `seconds`."""
        self.until("\x00never\x00", seconds)

    @property
    def drawn(self) -> str:
        """What was printed with its redraws kept: escape codes out, carriage returns in."""
        return ESCAPES.sub("", self.raw.decode("utf-8", "replace"))

    def shown(self) -> Shown:
        return Shown(self.drawn)


# ---------------------------------------------------------------- the machine round one run

SECURITY = '''#!{python}
import json, os, sys, time
with open({log!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps({{"at": time.time(), "argv": sys.argv[1:], "cwd": os.getcwd()}}) + "\\n")
sys.exit(44)
'''
ASK = '''
import json, sys
from poisson_labs.server import client
lab = client.find("cli")
if lab is None:
    print(json.dumps({"status": None, "body": None}))
    raise SystemExit(0)
given = json.loads(sys.argv[1])
reply = lab.call(given["method"], given["path"], given.get("body"), headers=given.get("headers"))
print(json.dumps({"status": reply.status, "body": reply.body}))
'''


def real_prove() -> str:
    """The installed `poisson-prove`: on `PATH`, or beside this run's Python."""
    found = shutil.which("poisson-prove") or str(Path(sys.executable).parent / "poisson-prove")
    assert Path(found).is_file(), "Prove is not installed in this environment: the test reads what real Prove keeps of a conversation"
    return found


class Stage:
    def __init__(self, tmp: Path, demo: Any = None, *, prove: str = "stand-in", python: str | None = None,
                 more_path: Sequence[str] = ()) -> None:
        self.tmp = Path(tmp)
        self.demo = demo
        self.home = self.tmp / "Users" / USER
        self.looker = lk.Looker(self.tmp / "stage", home=self.home, demo=demo)
        self.control = self.looker.control
        self.cwd = self.home / "projects"
        self.cwd.mkdir(parents=True)
        self.port = lab_ports.lab_port()
        self.python = python or sys.executable
        self.more_path = list(more_path)
        self.prove = prove
        if prove == "real":
            self.looker._shim("poisson-prove", f'exec "{real_prove()}" "$@"')
        self.opened_log, self.opener = self.looker.opened_log, self.looker.opener
        self.security_log = self.control / "security.jsonl"
        keychain = self.looker.bin / "security"
        keychain.write_text(SECURITY.format(python=sys.executable, log=str(self.security_log)), encoding="utf-8")
        keychain.chmod(0o755)
        self.screens: list[Screen] = []

    def opens(self, works: bool) -> None:
        """Whether the stand-in browser says it opened the address (exit 0) or failed to."""
        self.looker.opens(works)

    # ---- the person's environment
    def env(self, *, netoff: bool = True, display: bool = True, **more: str) -> dict[str, str]:
        env = self.looker.env(netoff=netoff)
        path = [str(lk.SPY), *([str(self.demo.site)] if self.demo is not None else []),
                *([] if self.prove == "real" else [str(s.F11_SITE)]), s.lab_src(), *self.more_path]
        for name in [k for k in env if k.startswith("SSH_") or k in ("DISPLAY", "WAYLAND_DISPLAY", "BROWSER")]:
            del env[name]
        env.update({"PYTHONPATH": os.pathsep.join(path), "USER": USER, "LOGNAME": USER, "BROWSER": f"{self.opener} %s",
                    lab_ports.TEST_PORT_VARIABLE: str(self.port)})
        if display:
            env["DISPLAY"] = ":77"                  # a display, as a desktop session has one: Linux opens no browser without
        env.update(more)
        return env

    def argv(self, *args: str) -> list[str]:
        return [self.python, "-m", "poisson_labs", "demo", *args]

    # ---- running it
    def screen(self, *args: str, env: Mapping[str, str] | None = None, columns: int = COLUMNS, cwd: Path | None = None) -> Screen:
        """The command at a terminal, left running for the test to read."""
        screen = Screen(self.argv(*args), cwd or self.cwd, dict(env or self.env()), columns)
        self.screens.append(screen)
        return screen

    def run(self, *args: str, env: Mapping[str, str] | None = None, seconds: float = 240.0) -> tuple[int | None, Shown]:
        """The command at a terminal, run to its end."""
        screen = self.screen(*args, env=env)
        code = screen.end(seconds)
        return code, screen.shown()

    def piped(self, *args: str, env: Mapping[str, str] | None = None, stdin: str | None = None, seconds: float = 240.0) -> Any:
        """The command with no terminal: its output to files, its input nothing or a pipe."""
        child = self.looker.start(cwd=self.cwd, env=dict(env or self.env()), stdin=stdin,
                                  shell=" ".join(_quoted(a) for a in self.argv(*args)))
        return self.looker.finish(child, seconds)

    # ---- holding the command at a request, and changing what it reads of an answer
    def hold(self, pattern: str, *which: int) -> dict[str, str]:
        """The environment that makes the command wait before its k-th request matching
        `pattern`, for each k in `which`, until `release(k)`."""
        for k in which:
            (self.control / f"hold-{k}").write_text("", encoding="utf-8")
        return {"KD_LOOK_HOLD": pattern}

    def held(self, k: int, screen: Screen, seconds: float = 180.0) -> None:
        """Wait until the command is about to send its k-th held request, reading the screen."""
        deadline = time.monotonic() + seconds
        while not (self.control / f"held-{k}").exists():
            assert time.monotonic() < deadline, f"the command did not reach its held request {k}:\n{screen.text[-2500:]}"
            if screen.child.poll() is not None:
                screen.read_for(0.3)
                assert (self.control / f"held-{k}").exists(), f"the command ended before its held request {k}:\n{screen.text[-2500:]}"
            screen.read_for(0.1)
        screen.read_for(0.5)

    def release(self, k: int) -> None:
        (self.control / f"hold-{k}").unlink(missing_ok=True)

    def alter(self, pattern: str, **keys: Any) -> dict[str, str]:
        """The environment in which the command reads the answer to each request matching
        `pattern` with these top-level keys set as given."""
        file = self.control / "alter.json"
        held = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else []
        held.append({"on": pattern, "set": keys})
        file.write_text(json.dumps(held), encoding="utf-8")
        return {"KD_LOOK_ALTER": str(file)}

    # ---- what was written down
    def opened(self) -> list[dict]:
        return self.looker._lines(self.opened_log)

    def keychain_asks(self) -> list[dict]:
        return self.looker._lines(self.security_log)

    def requests(self, pattern: str | None = None) -> list[dict]:
        """The command's own requests to its server, in order (those matching `pattern`)."""
        mine = [{k: v for k, v in r.items() if k != "headers"} for r in self.looker.requests() if r["look"]]     # a header holds the session's token
        return [r for r in mine if pattern is None or re.search(pattern, f'{r["method"]} {r["path"]}')]

    def stdin_reads(self) -> list[dict]:
        return self.looker.stdin_reads()

    def lab_home(self) -> Path:
        return self.home / ".poisson" / "lab"

    def jobs(self) -> list[str]:
        """Every job the server made, by its folder in the lab's home."""
        root = self.lab_home() / "jobs"
        return sorted(p.name for p in root.iterdir() if p.is_dir()) if root.is_dir() else []

    def folder(self) -> Path:
        """Where the demo was laid: the one folder in the person's folder with a demo record."""
        found = [p.parent.parent.parent for p in self.cwd.glob("*/.poisson/lab/demo.json")]
        assert len(found) == 1, f"the demo is laid once under {self.cwd}: {found}"
        return found[0]

    # ---- asking the server the run left up
    def ask(self, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int | None, Any]:
        """One call to the local server of this stage's home, as the lab's own client makes it."""
        env = self.env(netoff=False)
        env["PYTHONPATH"] = os.pathsep.join(p for p in env["PYTHONPATH"].split(os.pathsep) if p != str(lk.SPY))
        given = json.dumps({"method": method, "path": path, "body": body, "headers": headers})
        done = subprocess.run([sys.executable, "-c", ASK, given], env=env, cwd=str(self.cwd), capture_output=True, text=True, timeout=60)
        assert done.returncode == 0, done.stderr[-2000:]
        answer = json.loads(done.stdout.strip().splitlines()[-1])
        return answer["status"], answer["body"]

    def get(self, path: str, **headers: str) -> Any:
        status, body = self.ask("GET", path, headers=headers or None)
        assert status == 200, f"GET {path} answered {status}: {body}"
        return body

    def items(self, path: str) -> list[dict]:
        """Every item of a list, in the server's order: each page of it, walked by its cursor."""
        found: list[dict] = []
        cursor = None
        while True:
            join = "&" if "?" in path else "?"
            page = self.get(f"{path}{join}limit=200" + (f"&cursor={q(cursor)}" if cursor else ""))
            found += page["items"]
            cursor = page.get("next_cursor")
            if not cursor:
                return found

    def content(self, run: str, row: str) -> dict:
        return self.get(f"/runs/{q(run)}/rows/{q(row)}/content", **{"X-Poisson-Content": "yes"})

    def server_up(self) -> bool:
        return lk.port_listens(self.port)

    def page(self, address: str) -> tuple[int, str]:
        """What the address answers a browser that asks for the page."""
        import urllib.error
        import urllib.request

        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(urllib.request.Request(address, headers={"Accept": "text/html"}), timeout=10) as reply:
                return reply.status, reply.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            return error.code, ""
        except OSError:
            return 0, ""

    def down(self) -> None:
        if self.server_up():
            subprocess.run([sys.executable, "-m", "poisson_labs", "down"], env=self.env(netoff=False), cwd=str(self.cwd),
                           capture_output=True, text=True, timeout=60, check=False)

    def close(self) -> None:
        for k in range(1, 9):
            self.release(k)
        for screen in self.screens:
            if screen.child.poll() is None:
                screen.end(0.1)
        self.down()
        self.looker.close()


def q(name: str) -> str:
    import urllib.parse

    return urllib.parse.quote(str(name), safe="")


def _quoted(word: str) -> str:
    import shlex

    return shlex.quote(word)


# ---------------------------------------------------------------- what the demo's own files say

class Told:
    """What a demo's own files say, for holding the screen to them: its manifest and the setup
    file of its repo, with the line each table starts on."""

    def __init__(self, built: Any) -> None:
        self.built = built
        self.manifest = built.manifest
        self.system = str(self.manifest["system"])
        self.file = str(self.manifest["change"]["file"])
        self.label = str(self.manifest["change"]["label"])
        self.setup_text = (built.root / "repo" / "poisson.toml").read_text(encoding="utf-8")
        self.setup = tomllib.loads(self.setup_text)
        self.scenarios = list(self.setup["scenarios"])
        self.rules = list(self.setup["rule"])
        self.success = str(self.setup["outcomes"]["success"])
        self.replicates = int(self.manifest["replicates"])

    def line_of(self, table: str, n: int = 0) -> int:
        """The 1-based line the n-th `[[table]]` starts on."""
        at = [i + 1 for i, line in enumerate(self.setup_text.splitlines()) if line.strip() == f"[[{table}]]"]
        return at[n]

    def scenario(self, name: str) -> dict:
        return next(one for one in self.scenarios if one["id"] == name)

    def goal_as_printed(self, name: str) -> str:
        """A scenario's goal as step 3 prints it: a leading "The customer" reads "a customer"."""
        goal = str(self.scenario(name)["goal"])
        return "a customer" + goal[len("The customer"):] if goal.startswith("The customer") else goal

    def deciding_rule(self, scenario: str, outcome: str) -> tuple[dict, int]:
        """The first rule of the setup file that gives `outcome` to a conversation of `scenario`,
        and the line it starts on."""
        for n, rule in enumerate(self.rules):
            if rule["outcome"] == outcome and scenario in rule.get("scenarios", [scenario]):
                return rule, self.line_of("rule", n)
        raise AssertionError(f"no rule of the setup file gives {outcome} to {scenario}")


def reader_findings(folder: Path, scratch: Path) -> dict[str, dict]:
    """What the setup reader finds in a laid folder with its `poisson.toml` set aside, by what
    each finding is of (the first of each kind). The reader gives each tool as a finding of its
    own: `tools` is their names, in the reader's order, when it found any."""
    reader = s.lab("poisson_labs.setup")
    copy = scratch / "as-the-reader-sees-it"
    shutil.copytree(folder, copy, ignore=shutil.ignore_patterns("poisson.toml", ".poisson", ".git", "prove-runs", "__pycache__"))
    out: dict[str, dict] = {}
    for block in reader.propose(copy)["blocks"]:
        for finding in block["findings"]:
            out.setdefault(str(finding["what"]), finding)
            if finding["what"] == "tool":
                held = out.setdefault("tools", {"what": "tools", "value": [], "cited": []})
                held["value"].append(str(finding["value"]))
                held["cited"] += list(finding["cited"])
    return out


def picked_pair(stage: Stage, comparison: dict, success: str) -> tuple[str, dict] | None:
    """The conversation step 6 and the page show: of the first scenario Prove called worse, in the
    comparison's own order, the first pair in the run's row order whose baseline conversation
    ended in the success outcome and whose other side did not."""
    cells = comparison["prove"]["by_event"][success]["cells"]
    worse = [cell["config"]["scenario"] for cell in cells if cell["verdict"] == "worse"]
    if not worse:
        return None
    for pair in stage.items(f"/comparisons/{q(comparison['name'])}/rows"):
        if pair["scenario"] == worse[0] and pair["before"]["outcome"] == success and pair["after"]["outcome"] != success:
            return worse[0], pair
    return worse[0], {}


def replies(content: dict) -> str:
    """Every text a row's content holds that the agent's side wrote, on one line, with Markdown's
    bold marks taken out as the screen takes them out."""
    said = [item["content"]["text"] for item in content.get("items", []) if item.get("role") == "output"]
    return " ".join(" ".join(said).replace("**", "").split())


def quoted_after(lines: Sequence[str], label: str) -> str:
    """The quote that follows `label` in step 6 (Customer, Before or After): the text between its
    first and last double quote, across the lines it wraps over."""
    at = next((i for i, line in enumerate(lines) if line.strip().startswith(label)), None)
    assert at is not None, f"step 6 holds no {label} line:\n" + "\n".join(lines)
    text = lines[at].strip()[len(label):].strip()
    more = at + 1
    while text.count('"') < 2 and more < len(lines) and lines[more].strip():
        text += " " + lines[more].strip()
        more += 1
    assert text.count('"') >= 2, f"the {label} line quotes nothing:\n" + "\n".join(lines)
    return " ".join(text[text.index('"') + 1:text.rindex('"')].split())


def make_fixture() -> Any:
    import pytest

    @pytest.fixture
    def stages(tmp_path: Path) -> Any:
        """Make a `Stage`. `None` when the lab's modules are not there."""
        made: list[Stage] = []

        def make(demo: Any, **options: Any) -> Any:
            if not lk.built():
                return None
            one = Stage(tmp_path / f"s{len(made)}", demo, **options)
            made.append(one)
            return one

        yield make
        for one in made:
            one.close()

    return stages
