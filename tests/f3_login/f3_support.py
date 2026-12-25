"""What the tests of signing in share: a machine in one temporary folder, the tests' own clock, the
stand-in cloud on that clock, and readers of what a command printed, kept, started and asked.

Nothing here imports `poisson_labs`, so the tests collect before the cloud package exists.

Every command runs in a process of its own with `f3_site` round it: no connection leaves this
machine, no name is looked up, and the real keychain is never started. `Box.close` fails the test
when a process tried to start it, whatever came of that.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
for folder in (HERE, HERE.parent):
    if str(folder) not in sys.path:
        sys.path.append(str(folder))
import f3_keychain  # noqa: E402
from lab_ports import TEST_PORT_VARIABLE, lab_port  # noqa: E402
from poisson_contract_tests.cloud import MARK, Answer, Cloud, Request, Scripted  # noqa: E402

SITE, CALL = str(HERE / "f3_site"), str(HERE / "f3_call.py")
SRC = HERE.parents[1] / "src" / "poisson_labs"

ADDRESS = "POISSON_CLOUD_ADDRESS"
DEFAULT = "https://cloud.poissonlabs.ai"
SERVICE, ACCOUNT = "poisson-cloud-cli", "poisson-labs"
KEYCHAIN = "/usr/bin/security"
TEAM_LINE = "The team container is never signed in to Poisson Cloud."
START = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
#: The day a sign-in made at `START` ends, 30 days on.
ENDS = "2027-01-27"

SETUP = '[system]\nname = "cs-agents"\nid = "cs-agents-prod"\n'


def marked(text: str | bytes) -> bool:
    """Whether a text holds any part of a secret of the stand-in's: as it is, in hexadecimal, or in
    base 64 at any of its three offsets."""
    raw = text if isinstance(text, bytes) else text.encode("utf-8", "surrogateescape")
    mark = MARK.encode()
    forms = [mark, mark.hex().encode(), mark.hex().upper().encode()]
    # The first and the last characters of each form depend on what stands beside the mark.
    forms += [base64.b64encode(b"\0" * at + mark)[4 if at else 0 : -4] for at in range(3)]
    return any(form in raw for form in forms)


class Clock:
    """The tests' own clock: it stands still but for a command's `sleep`, which adds to it."""

    def __init__(self, file: Path) -> None:
        self.file = file
        file.write_text("0", encoding="utf-8")

    @property
    def passed(self) -> float:
        # A command may be writing it at this moment.
        for _ in range(50):
            held = self.file.read_text(encoding="utf-8")
            if held:
                return float(held)
            time.sleep(0.01)
        raise AssertionError("the clock's file is empty")

    def now(self) -> datetime:
        return START + timedelta(seconds=self.passed)

    def advance(self, seconds: float) -> None:
        self.file.write_text(repr(self.passed + seconds), encoding="utf-8")


class StandIn(Cloud):
    """The stand-in cloud, telling the time by the tests' clock."""

    def __init__(self, clock: Clock, **how: Any) -> None:
        self.clock = clock
        super().__init__(now=START, **how)

    def now(self) -> datetime:
        return self.clock.now()

    def calls(self) -> list[str | None]:
        return [one.call for one in self.requests]


# --- what a call of the stand-in's answers ---------------------------------------------------------


def pending_then(times: int, then: Callable[[], None]) -> list[Scripted]:
    """So many polls answered as usual, and one more before which `then` is done: a person who says
    yes in the browser while the command waits."""

    def usual(request: Request, answer: Callable[[], Answer]) -> Answer:
        return answer()

    def last(request: Request, answer: Callable[[], Answer]) -> Answer:
        then()
        return answer()

    return [usual] * times + [last]


def carried_out_and_lost() -> Scripted:
    """The call is carried out and its answer never arrives."""

    def lost(request: Request, answer: Callable[[], Answer]) -> Answer:
        answer()
        return Answer(0, hang_up=True)

    return lost


def document(status: int, body: Any) -> Scripted:
    return lambda request, answer: Answer(status, body)


# --- what a command did ----------------------------------------------------------------------------


@dataclass
class Ran:
    code: int
    out: str
    err: str
    events: list[dict[str, Any]] = field(default_factory=list, repr=False)

    @property
    def said(self) -> str:
        return self.out + self.err

    @property
    def lines(self) -> list[str]:
        """The lines that say something, standard output's first."""
        return [line for line in self.said.splitlines() if line.strip()]

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [event for event in self.events if event["kind"] == kind]

    @property
    def reached(self) -> set[tuple[str, int]]:
        """Every address of this machine's that was connected to."""
        return {(event["host"], event["port"]) for event in self.of("connected")}

    @property
    def refused(self) -> list[tuple[str, Any]]:
        """Every host and port outside this machine that was tried, by a name or a number."""
        return [(event["host"], event["port"]) for event in self.events if event["kind"] in ("refused", "looked up")]

    @property
    def programs(self) -> list[dict[str, Any]]:
        return self.of("program")

    @property
    def cloud_files(self) -> list[str]:
        """Every file under the cloud folder that was opened or changed."""
        return [event["path"] for event in self.of("cloud file")]


class Box:
    """One machine: a home folder with a project in it, a `PATH` folder, a keychain of its own, the
    clock, and the harness's own files."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        for name in ("home", "bin", "tmp", "state", "harness"):
            folder = self.root / name
            folder.mkdir(parents=True)
            setattr(self, name, folder)
        self.home: Path
        self.bin: Path
        self.tmp: Path
        self.state: Path
        self.harness: Path
        self.project = self.home / "work" / "cs-agents"
        self.project.mkdir(parents=True)
        git = shutil.which("git")
        if git is not None:
            (self.bin / "git").symlink_to(git)
        # The stand-in keychain stands apart from `PATH`: the cloud package is told where it is by the
        # one name it has for that program.
        (self.harness / "keychain-bin").mkdir()
        self.keychain = f3_keychain.install(self.harness / "keychain-bin", self.harness / "keychain")
        self.security = str(self.keychain.command)
        self.clock = Clock(self.harness / "clock")
        self.log = self.harness / "log.jsonl"
        self.log.touch()
        self.lab_port = lab_port()
        self._server = False
        self._stands: list[Any] = []

    # the stand-ins

    def cloud(self, **how: Any) -> StandIn:
        made = StandIn(self.clock, **how)
        self._stands.append(made)
        return made

    def holds(self, stand: Any) -> Any:
        self._stands.append(stand)
        return stand

    def no_keychain(self) -> None:
        """A machine with no keychain program at the place the cloud package names."""
        self.security = str(self.harness / "no-such-program")

    # what is kept

    @property
    def cloud_folder(self) -> Path:
        return self.home / ".poisson" / "cloud"

    @property
    def account_file(self) -> Path:
        return self.cloud_folder / "account.json"

    @property
    def token_file(self) -> Path:
        return self.cloud_folder / "token.cli"

    def account(self) -> dict[str, Any]:
        return json.loads(self.account_file.read_text(encoding="utf-8"))

    def token(self) -> str | None:
        """The terminal's token, wherever this machine keeps it, and never in both places."""
        kept = self.keychain.items()
        in_keychain = kept.get((SERVICE, ACCOUNT))
        assert set(kept) <= {(SERVICE, ACCOUNT)}, f"the keychain holds more than the terminal's token: {sorted(kept)}"
        in_file = self.token_file.read_text(encoding="utf-8").rstrip("\n") if self.token_file.exists() else None
        assert in_keychain is None or in_file is None, "the token is kept in both places"
        return in_keychain or in_file

    def nothing_kept(self) -> None:
        """No token file, no keychain item, no account file."""
        assert self.keychain.items() == {}, "an item is left in the keychain"
        assert not self.token_file.exists(), "a token file is left"
        assert not self.account_file.exists(), "an account file is left"

    def files(self) -> dict[str, bytes]:
        """Every file on this machine but the harness's own."""
        held = {}
        for top in (self.home, self.tmp, self.state):
            for at, _, names in os.walk(top):
                for name in names:
                    path = Path(at) / name
                    if path.is_file():
                        held[str(path.relative_to(self.root))] = path.read_bytes()
        return held

    def marked_files(self) -> list[str]:
        """The files that hold a secret of the stand-in's."""
        return sorted(name for name, raw in self.files().items() if marked(raw))

    # the lab's own server

    def system(self, text: str = SETUP) -> Path:
        """The project as a system of the lab's: registered with the real local server, which stays
        up until the test ends."""
        file = self.project / "poisson.toml"
        file.write_text(text, encoding="utf-8")
        self._server = True
        up = self.run("up")
        assert up.code == 0 and "registered" in up.out, up.said
        return file

    # running

    def environ(self, extra: Mapping[str, str | None] | None = None) -> dict[str, str]:
        env: dict[str, str | None] = {
            "HOME": str(self.home), "PATH": str(self.bin), "TMPDIR": str(self.tmp), "XDG_STATE_HOME": str(self.state),
            "TERM": "xterm-256color", "TZ": "UTC", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": os.pathsep.join(one for one in (SITE, str(SRC.parent), os.environ.get("PYTHONPATH", "")) if one),
            "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "VECLIB_MAXIMUM_THREADS": "1",
            "F3_LOG": str(self.log), "F3_CLOCK": str(self.clock.file), "F3_START": START.isoformat(),
            "F3_SECURITY": self.security, TEST_PORT_VARIABLE: str(self.lab_port),
        }
        env.update(extra or {})
        return {name: value for name, value in env.items() if value is not None}

    def start(self, *args: str, cwd: Path | None = None, env: Mapping[str, str | None] | None = None,
              at: Cloud | str | None = None) -> subprocess.Popen[bytes]:
        given: dict[str, str | None] = dict(env or {})
        if at is not None:
            given.setdefault(ADDRESS, at if isinstance(at, str) else at.address)
        return subprocess.Popen([sys.executable, CALL, *args], cwd=str(cwd or self.project), env=self.environ(given),  # noqa: S603
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def run(self, *args: str, typed: str = "", cwd: Path | None = None, env: Mapping[str, str | None] | None = None,
            at: Cloud | str | None = None) -> Ran:
        """`poisson ARGS`, run to its end. `at` is the cloud address a person set where they typed
        it: a stand-in's, or a text."""
        before = self.log.stat().st_size
        child = self.start(*args, cwd=cwd, env=env, at=at)
        try:
            out, err = child.communicate(typed.encode("utf-8"), timeout=90)
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate()
            raise
        return Ran(child.returncode, out.decode("utf-8"), err.decode("utf-8"), self.events(before))

    def events(self, since: int = 0) -> list[dict[str, Any]]:
        with self.log.open("rb") as held:
            held.seek(since)
            return [json.loads(line) for line in held.read().splitlines()]

    def signed_in(self, cloud: Cloud, *args: str, member: str = "member", **how: Any) -> Ran:
        """A sign-in the person approves at once, made at this stand-in."""
        cloud.approve_next = member
        ran = self.run("login", *args, at=how.pop("address", cloud), **how)
        cloud.approve_next = None
        assert ran.code == 0, f"the sign-in did not work:\n{ran.said}"
        assert self.token() is not None and self.account_file.is_file(), "a sign-in that worked keeps its token and its account"
        return ran

    # the end

    def close(self) -> None:
        if self._server:
            self.run("down")
        for stand in self._stands:
            stand.close()
        tried = [event for event in self.events() if event["kind"] == "real keychain"]
        assert tried == [], f"the real keychain's program was started: {tried}"


# --- what a person reads ---------------------------------------------------------------------------


def shown(address: str) -> str:
    """A cloud address as the lab prints it: without the contract's path."""
    return address.removesuffix("/api/v1")


def signing_in(address: str, *, default: bool = False) -> str:
    return f"Signing in to Poisson Cloud at {shown(address)}" + ("" if default else f" (set by {ADDRESS})")


def waiting(uri: str, code: str, minutes: int = 5) -> str:
    """The screen while the person types the code, after its first line."""
    return (f"\n\n  open   {uri}\n  type   {code}\n\n"
            f"Waiting for you to approve in the browser. The code works for {minutes} minutes. Ctrl-C stops.\n")


KEPT_IN_KEYCHAIN = "in the keychain"
KEPT_IN_FILES = "in ~/.poisson/cloud, readable only by you"


def signed_in_as(name: str, team: str, *, ends: str = ENDS, kept: str = KEPT_IN_KEYCHAIN) -> str:
    return (f"Signed in as {name}, team {team}.\nThis sign-in ends on {ends}. Run poisson login again then.\n"
            f"Its token is kept {kept}. It is not shown.\n\nSigning in sends nothing.\n")


#: Who can end a sign-in this machine has no token for, and where.
END_IT = "An admin, or you, can end it on Poisson Cloud's Tokens page."
#: What follows where the answer to a poll was not one the lab could read: the person may have
#: approved it, and the lab cannot know.
MAY_BE_VALID = f"If you approved it in the browser, a sign-in may still be valid there. {END_IT}"


#: While the lab asks after the code has run out, because an answer to a poll was lost.
STILL_ASKING = ("The code has run out, but an answer from Poisson Cloud was lost on the way. Asking for up to 5 more minutes whether a "
                "sign-in was made. Ctrl-C stops.")


def not_read(until: str | None = ENDS) -> str:
    """The first line of a sign-in over a kept one that cannot be read, by the day it ends where
    the account beside it still says so."""
    stays = f"It may stay valid on Poisson Cloud until {until}." if until else "It may still be valid on Poisson Cloud."
    return f"The sign-in kept on this machine could not be read, so it is removed. {stays} {END_IT}"


def out_unread(until: str | None = ENDS) -> str:
    """What signing out says of a kept sign-in that cannot be read."""
    return ("Signed out on this machine: what was kept of the sign-in is removed. It could not be read, so Poisson Cloud was not asked "
            f"to end it, and it may stay valid there{f' until {until}' if until else ''}. {END_IT}")


def host_port(address: str) -> tuple[str, int]:
    parts = urllib.parse.urlsplit(address)
    assert parts.hostname is not None and parts.port is not None
    return parts.hostname, parts.port


def words(ran: Ran | Sequence[str]) -> str:
    """What was said, each run of spaces and line breaks made one space."""
    return " ".join((ran.said if isinstance(ran, Ran) else "\n".join(ran)).split())
