"""`poisson look`: a read of a repo through a copy, and the keyless demo run from a folder of its own.

`poisson look [--work FOLDER] [DIR]` copies the folder into a work folder, starts the lab's local
server on a home folder inside that work folder, and prints three parts: the system map, what is
downstream of the last change, and a baseline's dry-run plan. It writes nothing in the folder it
looks at, imports none of its code, asks no question, reads no input and starts no run. Of a
folder inside a larger repo it reads that folder, as `poisson init --dir` does: its files, its
edits and what the last commit changed in it, and nothing of the rest. Where the folder has a
`poisson.toml` of its own that loads, all three are read from it. Where it has none, or one that
does not load, setup's proposal is written in the copy and they are read from that.

`poisson demo`, also `poisson look --demo`, lays the installed demo down in a folder of its own
inside the folder it is run in, and tells it in six steps (`demo_story`): the folder, the read of
its code, a baseline on its recorded replies, the demo's one edit, the same conversations again,
and what the edit did. A run that is the demo's own free replay starts by itself; any other plan
is printed and starts only on a `y` typed at a terminal. The folder stays, registered with the
lab on this machine and with its runs recorded, and the lab's local server is left running with
the result's page opened in a browser.

`poisson demo --work FOLDER` is the same demo as a throwaway: it is laid down inside the work
folder, with a lab home of its own there, and nothing of it is kept. No browser is opened.

A work folder is removed before the command ends, however it ends, and nothing the command
started is left running.

Exit codes: 0 shown; 1 refused; 2 the command line is wrong; 3 an unexpected failure; 130 stopped
with Ctrl-C.
"""

from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from poisson_labs import _environments as environments
from poisson_labs import _git as gits
from poisson_labs.demo_story import START_OVER, STILL_UP, UP_AGAIN

USAGE = "poisson look [--work FOLDER] [DIR] | poisson look --demo [--work FOLDER] [--no-open]"
DEMO_USAGE = "poisson demo [--work FOLDER] [--no-open]"
HELP = f"""poisson look [--work FOLDER] [DIR]
poisson look --demo [--work FOLDER] [--no-open]

  Reads DIR (this folder, when none is given) through a copy and prints its system map, what is
  downstream of your last change, and a baseline's dry-run plan. All three are read from DIR's
  own poisson.toml where it has one that loads, and from a proposed one where it has not.
  Nothing in DIR is written, none of its code is run, no key is read and nothing is spent.

  --demo         the same as poisson demo: a sample agent laid down in a folder of its own
                 inside this one, run on recorded replies before and after one edit, in six
                 steps, and the result opened in your browser. The folder stays, with its
                 runs: delete it when you are done with it.
  --no-open      with --demo: no browser is opened, and the result's address is printed.
  --work FOLDER  the folder the look keeps its copy and its files in. It must be outside DIR and
                 empty or not there yet. It is removed before the command ends. Without it a
                 look at a repo makes one under the system's temporary folder. With --demo it
                 makes the demo a throwaway: laid down in FOLDER and removed with it.
  --help, -h     this text.

usage: {USAGE}
"""
DEMO_HELP = f"""poisson demo [--work FOLDER] [--no-open]

  Shows what Poisson Labs does, on a sample agent: an airline's customer support bot. Six steps,
  a minute or two: it puts the agent's code in a folder of its own inside this one, reads the
  code, runs the agent on recorded replies, makes one edit to it, plays the same conversations
  again, and shows what the edit did. Then it opens the result in your browser.

  No key is read, no model is called, nothing leaves this machine and nothing is spent.
  The folder stays, with its runs: delete it when you are done with it.

  --no-open      no browser is opened, and the result's address is printed.
  --work FOLDER  makes the demo a throwaway: laid down in FOLDER, which must be empty or not
                 there yet, and removed with it before the command ends. No browser is opened.
  --help, -h     this text.

usage: {DEMO_USAGE}
"""

# --- what it says: every sentence is fixed, and holds no name read from a file --------------------

THROUGH_A_COPY = "Read through a copy of this folder. Nothing in the folder was written."
PROPOSED = "The map and the plan are read from a proposed poisson.toml that no one has accepted. It was written in the copy only."
OWN = "The map and the plan are read from this folder's own poisson.toml."
NOT_LOADED = ("This folder's poisson.toml could not be read, so the map and the plan are read from a proposed one. It was written in the "
              "copy only.")
NOT_A_CHECKOUT = "This folder is not a git checkout, so it has no last change to follow."
NO_COMMIT = "This repo has no commit yet, so it has no last change to follow."
ONE_COMMIT = "This repo has one commit and no edits since, so there is no earlier version to compare with."
EDITS = "Your last change: {n} files edited since the last commit."
ONE_EDIT = "Your last change: 1 file edited since the last commit."
#: Said under the look's downstream answer, which counts runs and reads a setup file in the copy.
OF_THE_COPY = ("These lines are about the look's copy. Runs recorded in your folder, and a setup file accepted there, are not counted "
               "here.")
LAST_COMMIT = "Your last change: the last commit, {n} files."
NOT_IN_LAST_COMMIT = "The last commit changed nothing in this folder and nothing in it is edited since, so there is no last change to follow."
NOT_FOUND = "The read did not find how your agent is called, so there is no map to follow and no plan to price."
NO_COPY = "The look could not make its copy of this folder, so it read nothing."
READ_STOPPED = "The read stopped at its limit of {limit} files (too_many_files). What follows is built from what was read."
THEN_A_COMPARISON = "A comparison of a change then runs the same {n} conversations again, on the change."
NOTHING_RUNS = "Nothing runs from a look. To run it, install and set up: the plan is built again on the file you accept."
#: Said in place of the plan's own sentences where nothing measured gives it a size or a price.
NO_PLAN = "No plan was made: nothing has been measured here, so the size and the price are not known."
NOTHING_RUNS_YET = "Nothing runs from a look. To run it, install and set up: the plan is built on the file you accept."
REMOVED = "Removed the look's temporary folder."
RUN_IT = "Run it? [y/N] "
#: A throwaway demo leaves no page and no folder to ask about: its last step names the command that does.
HOW_SURE_THROWAWAY = "How sure this is, in numbers: run `poisson demo` without --work. It keeps the folder and opens its page."
NEEDS_A_TERMINAL = "The demo's runs start only when a person types y at a terminal. Run poisson demo in your own terminal."
#: The demo that stays: what is said of a folder found there already, and how the command ends.
ELSEWHERE = "The demo is already laid down on this machine, in another folder. Run this there, or delete that folder and run it again here."
#: The demo's folder is there and cannot be played: another version of the demo laid it, or the
#: person made it their own. The folder is left as it is, and the lines after `ASIDE` are typed as printed.
OF_ANOTHER = ("This folder is from {which} version of the demo. Its recorded replies are not on this machine any more, so it cannot be "
              "played again. Nothing in it was changed.")
NOT_THE_DEMO_NOW = "This folder has the demo's name and is not the demo. Nothing in it was changed."
KEEPS = "What you ran in it stays in it. The dashboard shows those conversations only while the folder has the name it has now."
ASIDE = "For a fresh demo, which is free, rename the folder and run the demo again:"
#: A server that was running before the lab was upgraded lays the demo it was started with. It is
#: started again as this version, as `poisson up` does. These are for one that is not: a later
#: version's, one that does not say it holds its home, and any at all with nothing installed here.
OLD_SERVER = "The lab's local server is still running from another version of Poisson Labs. Stop it, then run the demo again:"
OLD_SERVER_TOO = "The lab's local server is still running from another version of Poisson Labs. The second line below stops it."
THE_SAME_COMMAND = "then the command you just ran, again"
#: Said under the line that an old server is left because a run is going on.
THEN_AGAIN = "Then run the demo again:"
NOT_LAID_HERE = ("This folder was not laid down by the demo on this machine, and its poisson.toml has not been accepted by a person as it "
                 f"stands. {START_OVER}")
NOT_THE_DEMOS = f"This folder holds changes that are not the demo's, so its recorded replies do not cover it. {START_OVER}"
EDIT_UNDONE = f"The demo's edit was undone before it was measured, so there is no result to show. {START_OVER}"
NO_SERVER = "The lab's local server could not be started, so the demo was not laid down. No sample folder was made."
#: How long a read of the lab's server that got no answer is asked again, in seconds.
PATIENCE = 10.0
SILENT = "The lab's local server stopped answering, so this command stopped. Run the same command again."
#: The port the server usually takes is held by another program: the demo starts its own on a free one.
PORT_MOVED = "Port {wanted} is in use by another program on this machine, so the dashboard is on port {port} this time."
STAYS = "The demo stays in its folder, with the runs made in it. It is yours: delete the folder when you are done with it."
INSTALL_FIRST = "To go on from here, install Poisson Labs:"
SEE_IT = "To see its runs in the dashboard, and to ask your coding agent about it:"
OWN_AGENT = "To measure your own agent, set it up from its repo:"
DID_NOT_FINISH = "The run did not finish, so there is nothing to show for it."
NOT_READ = "The repo could not be read."
NO_FOLDER = "poisson look: that is not a folder."
WORK_INSIDE = "poisson look: the work folder is inside the folder it looks at. Give one outside it. Nothing was written."
WORK_TAKEN = "poisson look: the work folder is there and is not an empty folder. Nothing was written."
WORK_NOT_MADE = "poisson look: the work folder could not be made. Nothing was written."
PARTS = ("system map", "downstream of your last change", "dry-run plan")

SETUP = "poisson.toml"
#: What the copy's git never lists as an edit of the copy: a setup file the look put there, and
#: what the lab and Prove keep there.
EXCLUDED = (SETUP, ".poisson/", "prove-runs/")
#: Every git command on the folder looked at runs with these: no index refresh is written, and no
#: monitor is started.
SOURCE_FLAGS = ("--no-optional-locks", "--no-pager", "-c", "core.fsmonitor=false")
STOPPED_BY_SIGNAL = 143


class _WrongLine(Exception):
    """The command line is wrong: exit 2."""


def _again(installed: bool, *, stop: bool) -> list[str]:
    """The lines to type that run the demo again, after stopping the server when it is another version's."""
    return [*(["    poisson down"] if stop else []), "    poisson demo" if installed else f"    {THE_SAME_COMMAND}"]


def _another_version(lab: Any) -> bool:
    """Whether the server that is running is not this version of the lab."""
    from poisson_labs import __version__

    got = lab.get("/contract")
    backend = got.body.get("backend") if got.ok and isinstance(got.body, dict) else None
    version = backend.get("version") if isinstance(backend, dict) else None
    return isinstance(version, str) and version != __version__


def _aside(folder: Path, said: str, installed: bool, *, stop: bool) -> list[str]:
    """What is said of a folder that stands where the demo goes and cannot be played: why, where
    it is, and the commands that give a fresh demo and keep the folder."""
    n = 1
    while os.path.lexists(f"{folder}-{n}"):
        n += 1
    return [said, f"  {'demo':<9} {folder}", KEEPS, *([OLD_SERVER_TOO] if stop else []), ASIDE,
            f"    {shlex.join(['mv', str(folder), f'{folder}-{n}'])}", *_again(installed, stop=stop)]


class _Refused(Exception):
    """The look is refused, or cannot go on: exit 1. The lines are what is said."""

    def __init__(self, *lines: str) -> None:
        super().__init__(*lines)
        self.lines = lines


class _Stopped(BaseException):
    """The command was asked to end by a signal."""


class _Silent(_Refused, OSError):
    """The lab's local server gave no answer. An `OSError` still, as a call that got none is
    wherever one is made."""


class _Patient:
    """The lab's local server, as this command calls it. A read that got no answer is asked again
    for `PATIENCE` seconds: a run takes minutes and is asked after many times, and one connection
    lost on a busy machine is not the end of it. A call that starts or makes something is sent
    once, as whether the server took it is not known."""

    def __init__(self, lab: Any) -> None:
        self._lab = lab

    def __getattr__(self, name: str) -> Any:
        return getattr(self._lab, name)

    def get(self, path: str, **options: Any) -> Any:
        until: float | None = None
        while True:
            try:
                return self._lab.get(path, **options)
            except OSError:
                now = time.monotonic()
                until = now + PATIENCE if until is None else until
                if now >= until:
                    raise _Silent(SILENT) from None
                time.sleep(0.2)

    def post(self, path: str, body: dict[str, Any] | None = None, **options: Any) -> Any:
        try:
            return self._lab.post(path, body, **options)
        except OSError:
            raise _Silent(SILENT) from None


def _say(text: str = "") -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _data(label: str, value: object) -> None:
    """A data line: a name, a path, a citation or a commit, never part of a sentence."""
    _say(f"  {label:<9} {value}")


def _clock() -> datetime:
    return datetime.now(UTC)


# --- the command line -----------------------------------------------------------------------------


def _parse(args: Sequence[str]) -> tuple[bool, str | None, str | None, bool]:
    """`(demo, work, dir, no_open)` as typed. Any other flag is no flag of the look."""
    demo, work, folder, no_open = False, None, None, False
    rest = list(args)
    while rest:
        word = rest.pop(0)
        if word == "--no-open":
            no_open = True
        elif word == "--demo":
            if demo:
                raise _WrongLine(f"poisson look: --demo was given twice. usage: {USAGE}")
            demo = True
        elif word == "--work" or word.startswith("--work="):
            if work is not None:
                raise _WrongLine(f"poisson look: --work was given twice. usage: {USAGE}")
            if word == "--work":
                if not rest:
                    raise _WrongLine(f"poisson look: --work needs a folder. usage: {USAGE}")
                work = rest.pop(0)
            else:
                work = word[len("--work="):]
            if not work:
                raise _WrongLine(f"poisson look: --work needs a folder. usage: {USAGE}")
        elif word.startswith("-") and word != "-":
            raise _WrongLine(f"poisson look: no such option here. usage: {USAGE}")
        elif folder is None:
            folder = word
        else:
            raise _WrongLine(f"poisson look: one folder at most. usage: {USAGE}")
    if demo and folder is not None:
        raise _WrongLine(f"poisson look: --demo takes no folder. usage: {USAGE}")
    if no_open and not demo:
        raise _WrongLine(f"poisson look: --no-open goes with --demo. usage: {USAGE}")
    return demo, work, folder, no_open


def main(args: Sequence[str], called: str = "look") -> int:
    """`poisson look`, and `poisson demo` (`called` is the first word typed), which is the look
    with `--demo` and says its own name where the command line is wrong."""
    if any(word in ("--help", "-h") for word in args):
        sys.stdout.write(HELP)
        return 0
    try:
        demo, work, folder, no_open = _parse(args)
    except _WrongLine as wrong:
        said = str(wrong)
        if called == "demo":
            said = said.replace("poisson look: --demo takes no folder", "poisson demo: it takes no folder")
            said = said.replace("poisson look:", "poisson demo:").replace(f"usage: {USAGE}", f"usage: {DEMO_USAGE}")
        sys.stderr.write(f"{said}\n")
        return 2
    look = _Look()
    held = {number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGHUP)}

    def stop(number: int, frame: object) -> None:
        raise _Stopped

    for number in held:
        signal.signal(number, stop)
    code = 0
    try:
        try:
            code = look.demo(work, no_open) if demo else look.repo(work, folder)
        except _Refused as refused:
            for line in refused.lines:
                if line:
                    _say(line)
            code = 1
        except _Stopped:
            code = STOPPED_BY_SIGNAL
        finally:
            look.end()
    except _Stopped:
        code = STOPPED_BY_SIGNAL
    finally:
        for number, handler in held.items():
            signal.signal(number, handler)
    return code


# --- processes ------------------------------------------------------------------------------------


def _parents() -> dict[int, int]:
    """Every process of this machine and its parent, as far as they can be read."""
    found: dict[int, int] = {}
    if os.path.isdir("/proc/self"):
        for name in os.listdir("/proc"):
            if not name.isdigit():
                continue
            try:
                with open(f"/proc/{name}/stat", encoding="utf-8", errors="replace") as handle:
                    found[int(name)] = int(handle.read().rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                continue
        return found
    ps = next((one for one in ("/bin/ps", "/usr/bin/ps") if os.path.isfile(one)), None)
    if ps is None:
        return found
    try:
        done = subprocess.run([ps, "-axo", "pid=,ppid="], stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False)  # noqa: S603
    except (OSError, subprocess.SubprocessError):
        return found
    for line in done.stdout.decode("ascii", "replace").splitlines():
        pair = line.split()
        if len(pair) == 2 and pair[0].isdigit() and pair[1].isdigit():
            found[int(pair[0])] = int(pair[1])
    return found


def _below(root: int) -> list[int]:
    """The processes started by this one, and by those."""
    parents = _parents()
    found: list[int] = []
    layer = [root]
    while layer:
        layer = [pid for pid, parent in parents.items() if parent in layer and pid != root and pid not in found]
        found += layer
    return found


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _end_children(patience: float = 5.0) -> None:
    """End every process this command started and has not waited for: asked first, then killed."""
    mine = os.getpid()
    for number in (signal.SIGTERM, signal.SIGKILL):
        left = _below(mine)
        if not left:
            return
        for pid in left:
            try:
                os.kill(pid, number)
            except OSError:
                pass
        deadline = time.monotonic() + patience
        while time.monotonic() < deadline:
            for pid in left:
                try:
                    os.waitpid(pid, os.WNOHANG)
                except OSError:
                    pass
            if not any(_alive(pid) for pid in left):
                break
            time.sleep(0.05)


def _removed(folder: Path) -> None:
    """The folder removed whole. A file a tool was still writing as it ended is tried again."""
    def writable(function: Callable[..., Any], path: str, error: object) -> None:
        try:
            os.chmod(os.path.dirname(path), 0o700)
            os.chmod(path, 0o700)
            function(path)
        except OSError:
            pass

    for _ in range(40):
        shutil.rmtree(folder, onerror=writable)
        if not os.path.lexists(folder):
            return
        time.sleep(0.1)


# --- one look -------------------------------------------------------------------------------------


class _Look:
    def __init__(self) -> None:
        self.work: Path | None = None
        self.running: Any = None
        self.lab: Any = None
        #: What git on the person's folder is given beyond the short environment every git of
        #: the lab's is started with: nothing. No key of the shell reaches it.
        self.theirs: dict[str, str] = {}
        self.child: subprocess.Popen[bytes] | None = None
        #: The demo's folder, once laid down to stay; whether the server it runs on is one that
        #: goes on after this command, so a run in hand is stopped by name; the job being waited
        #: for; whether the demo reached its closing lines; and whether the server this command
        #: started ends with it.
        self.kept: Path | None = None
        self.borrowed = False
        self.job: str | None = None
        self.closed = False
        self.stop_server = False
        self.port_moved: str | None = None
        self.result: str | None = None          # the comparison that measured the demo's edit, when there is one
        self.newer = False                      # whether another was made after it

    # ---- the end: in a `finally`, however the command ends

    def end(self) -> None:
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(number, signal.SIG_IGN)
        try:
            child = self.child
            if child is not None and child.poll() is None:
                child.kill()
                child.wait(10)
            if self.borrowed and self.job is not None:
                # A run started on a server that was already up is not ended with this command:
                # it is stopped by name, as `poisson down` stops one.
                try:
                    self.lab.post(f"/jobs/{quote(self.job, safe='')}/stop", self.lab.decided_by())
                except Exception:  # noqa: BLE001, S110 - the server may be gone; there is then no run to stop
                    pass
            if self.running is not None:
                # Whatever a call to the server was waiting on is ended first: the call holds the
                # server's lock until its tool ends. Then a run in hand is stopped as `poisson down`
                # stops one, and what that left is ended, so that closing waits on nothing.
                _end_children()
                self.running.lab.worker.close()
                _end_children()
                self.running.close()
            _end_children()
            if self.work is not None:
                _removed(self.work)
                _say(REMOVED)
                sys.stdout.write(_handoff())
                sys.stdout.flush()
            elif self.kept is not None and not self.closed:
                # Ended before its closing lines (stopped, or refused): the folder stays, and
                # the command says so.
                sys.stdout.write(_stays(self.kept, running=not self.stop_server and self._server_up()))
                sys.stdout.flush()
            if self.stop_server:
                _down_quietly()
        finally:
            signal.signal(signal.SIGINT, signal.default_int_handler)

    @staticmethod
    def _server_up() -> bool:
        from poisson_labs.server import client

        return client.find("cli") is not None

    # ---- git

    def _git(self, args: Sequence[str], *, cwd: Path, env: Mapping[str, str]) -> tuple[int, str, str]:
        """One git command, run to its end, in git's short environment with `env` added. When
        the look is stopped while it runs, it is ended."""
        try:
            self.child = gits.start(args, cwd=cwd, more=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError:
            return 127, "", ""
        child = self.child
        try:
            out, err = child.communicate()
            return child.returncode, out.decode("utf-8", "surrogateescape"), err.decode("utf-8", "replace")
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(10)
            self.child = None

    def _source(self, folder: Path, *args: str, filters: Sequence[str] = ()) -> tuple[int, str]:
        """A read of the folder looked at: no optional lock, no monitor, no filter program."""
        flags = [*SOURCE_FLAGS]
        for name in filters:
            flags += ["-c", f"filter.{name}.clean=", "-c", f"filter.{name}.process=", "-c", f"filter.{name}.required=false"]
        code, out, _ = self._git([*flags, *args], cwd=folder, env=self.theirs)
        return code, out

    def _copy_env(self) -> dict[str, str]:
        """What git in the copy is given beyond the short environment: no setting of the person's git."""
        return {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    # ---- the work folder

    def _take_work(self, given: str | None, outside: Path | None) -> Path:
        """The work folder, checked before anything is written and then made. It is this look's
        from here on: it is removed when the look ends."""
        def within(path: str, top: Path) -> bool:
            real, held = os.path.realpath(path), os.path.realpath(top)
            return real == held or real.startswith(held + os.sep)

        if given is None:
            if outside is not None and within(tempfile.gettempdir(), outside):
                raise _Refused(WORK_INSIDE)
            try:
                work = Path(tempfile.mkdtemp(prefix="poisson-look-"))
            except OSError:
                raise _Refused(WORK_NOT_MADE) from None
        else:
            work = Path(os.path.abspath(given))
            if outside is not None and within(str(work), outside):
                raise _Refused(WORK_INSIDE)
            if os.path.lexists(work):
                if not work.is_dir() or work.is_symlink() or os.listdir(work):
                    raise _Refused(WORK_TAKEN)
            else:
                try:
                    work.mkdir(parents=True)
                except OSError:
                    raise _Refused(WORK_NOT_MADE) from None
        self.work = work
        # Everything the look causes is kept under the work folder: its lab home is there, and no
        # setting of the person's git reaches a command run in the copy.
        os.environ["POISSON_LAB_HOME"] = str(work / "home")
        os.environ.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"})
        return work

    # ---- the look's own local server

    def _serve(self) -> Any:
        from poisson_labs import server
        from poisson_labs.server import _files as files
        from poisson_labs.server import client, command

        assert self.work is not None
        home = self.work / "home"
        files.make_home(home)
        command.bind_engines()
        self.running = server.serve(home=home, port=0, clock=_clock)
        self.lab = _Patient(client.Lab(self.running.port, files.read_token(home) or "", files.ensure_install(home), "cli", home))
        return self.lab

    def _job(self, name: str, *, progress: bool = False) -> dict[str, Any]:
        """A job, waited for to its end. With `progress`, one line is redrawn in place as it runs."""
        from poisson_labs import demo_story as story

        drawn = None
        try:
            while True:
                body = story.job_now(self.lab, name)
                status = body["status"]
                if progress and status in ("queued", "running"):
                    at = body.get("progress") if isinstance(body.get("progress"), dict) else {}
                    done, total = at.get("episodes_done"), at.get("episodes_total")
                    line = f"  running   {done if isinstance(done, int) else 0} of {total} conversations" if isinstance(total, int) \
                        else "  running"
                    if line != drawn:
                        sys.stdout.write(("\r" if drawn is not None else "") + line)
                        sys.stdout.flush()
                        drawn = line
                if status in story.JOB_ENDS:
                    return body
                time.sleep(0.2)
        except story.Unread as unread:
            raise _Refused(*unread.lines, SILENT) from None
        finally:
            if drawn is not None:
                _say()

    # ================================================================ the look on a repo

    def repo(self, work_given: str | None, dir_given: str | None) -> int:
        folder = Path(os.path.realpath(dir_given or os.getcwd()))
        if not folder.is_dir():
            raise _Refused(NO_FOLDER)
        code, out = self._source(folder, "rev-parse", "--show-toplevel")
        top = Path(os.path.realpath(out.strip())) if code == 0 and out.strip() else None
        # Where the folder is in its repo: "" for the top itself, and for a folder in no repo.
        place = self._source(folder, "rev-parse", "--show-prefix")[1].removesuffix("\n").rstrip("/") if top is not None else ""
        work = self._take_work(work_given, top or folder)
        copy = work / "copy"
        stopped_at = None
        if top is not None:
            head, edits, last = self._clone(top, work, copy, place)
        else:
            head, edits, last = None, None, None
            stopped_at = self._walk(folder, copy)
        root = copy / place                     # the folder's own place in the copy
        root.mkdir(parents=True, exist_ok=True)
        own, holds_one = _own_setup(folder)
        # The person's file as the copy holds it, but for one git leaves out and one kept elsewhere.
        theirs = own is not None and (root / SETUP).is_file() and not (root / SETUP).is_symlink()
        if not theirs:
            self._keep_theirs(copy, root)
            # Until the proposal is there the file holds the name alone, which the folder's own
            # file or its own name gives: the copy is in a folder of another name.
            self._put(root, own if own is not None else f'[system]\nname = "{_name_of(folder)}"\n'.encode())
        self._leave_out(copy, place, EXCLUDED[1:] if theirs else EXCLUDED)

        lab = self._serve()
        made = lab.post("/systems", {"dir": str(root)})
        if not made.ok or not isinstance(made.body, dict):
            raise _Refused(made.sentence())
        name = quote(str(made.body["name"]), safe="")
        proposal = self._proposal(lab, name) if own is None else {}

        _data("folder", folder if place else top or folder)
        _data("commit", head or "none")
        entry = [m for b in proposal.get("blocks") or [] if isinstance(b, dict) and b.get("block") == "system"
                 for m in b.get("not_found") or [] if isinstance(m, dict) and m.get("what") == "entry"]
        if entry:
            for missing in entry:
                _not_found(missing)
            _say(NOT_FOUND)
            return 0
        if own is None:
            self._put(root, str(proposal["text"]).encode("utf-8"))
        _say(THROUGH_A_COPY)
        _say(OWN if own is not None else NOT_LOADED if holds_one else PROPOSED)
        read = proposal.get("read") if isinstance(proposal.get("read"), dict) else {}
        limit = read.get("limit") if read.get("stopped") == "too_many_files" else stopped_at
        if limit is not None:
            _say(READ_STOPPED.format(limit=limit))

        _say()
        _say(PARTS[0])
        self._map(lab, name, proposal)
        _say()
        _say(PARTS[1])
        self._downstream(root, top is not None, head, edits, last, part=bool(place), theirs=theirs)
        _say()
        _say(PARTS[2])
        self._plan(lab, name)
        _say()
        return 0

    def _clone(self, top: Path, work: Path, copy: Path, place: str = "") -> tuple[str | None, int, bool]:
        """The copy of a checkout: a shared clone at the folder's commit, with the working tree's
        edits copied in. Returns the commit, how many files are edited since it, and whether
        there is a commit before it. With `place`, a folder's path from the checkout's top, the
        copy holds that folder alone, at that path, and the edits are the ones in it."""
        source = top / place
        only = ["--", "."] if place else []
        code, out = self._source(top, "rev-parse", "--verify", "HEAD")
        head = out.strip() if code == 0 and out.strip() else None
        last = head is not None and self._source(top, "rev-parse", "--verify", "HEAD~1")[0] == 0
        code, out = self._source(top, "config", "--get-regexp", r"^filter\.")
        filters = sorted({line.split()[0].split(".")[1] for line in out.splitlines()
                          if line.startswith("filter.") and line.split()[0].count(".") == 2}) if code == 0 else []
        listed: list[tuple[str, str]] = []
        if head is not None:
            code, out = self._source(source, "diff-index", "--name-status", "-z", "--no-renames", "HEAD", *only, filters=filters)
            fields = out.split("\x00") if code == 0 else []
            listed += [(fields[i], fields[i + 1]) for i in range(0, len(fields) - 1, 2) if fields[i] and fields[i + 1]]
            code, out = self._source(source, "ls-files", "--full-name", "--others", "--exclude-standard", "-z", *only, filters=filters)
        else:
            code, out = self._source(source, "ls-files", "--full-name", "--cached", "--others", "--exclude-standard", "-z", *only,
                                     filters=filters)
        listed += [("?", path) for path in out.split("\x00") if path] if code == 0 else []
        # What is installed in an environment, and what earlier runs left, is nobody's edit.
        installed = environments.in_checkout(top, top, [path for _, path in listed])
        kept = tuple(f"{place}/{one}" if place else one for one in EXCLUDED[1:])
        listed = [(status, path) for status, path in listed if not environments.within(path, installed) and not path.startswith(kept)]

        empty = work / "empty"
        empty.mkdir()
        env = self._copy_env()
        code, _, err = self._git(["clone", "--shared", "--no-tags", "--quiet", *(["--no-checkout"] if place else []), f"--template={empty}",
                                  "-c", f"core.hooksPath={empty}", str(top), str(copy)], cwd=work, env=env)
        if code != 0 or not copy.is_dir():
            raise _Refused(NO_COPY, *_last_line(err))
        if head is not None and place:
            self._only(copy, place, head, last)
        elif head is not None:
            code, out, _ = self._git(["rev-parse", "--verify", "HEAD"], cwd=copy, env=env)
            if code != 0 or out.strip() != head:
                code, _, err = self._git(["checkout", "--quiet", "--detach", head], cwd=copy, env=env)
                if code != 0:
                    raise _Refused(NO_COPY, *_last_line(err))
        edits = 0
        real, held = os.path.realpath(source), os.path.realpath(copy)
        for status, rel in listed:
            mine, theirs = copy / rel, top / rel
            if not (os.path.realpath(mine.parent) + os.sep).startswith(held + os.sep):
                continue
            if status == "D" or not os.path.lexists(theirs):
                if os.path.lexists(mine):
                    mine.unlink()
                    edits += 1
                continue
            if theirs.is_symlink():
                target = os.path.realpath(theirs)
                if os.path.isabs(os.readlink(theirs)) or not (target == real or target.startswith(real + os.sep)):
                    continue                    # a link that leaves the folder is not followed and not copied
                if os.path.lexists(mine):
                    if mine.is_symlink() and os.readlink(mine) == os.readlink(theirs):
                        continue
                    mine.unlink()
                mine.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(os.readlink(theirs), mine)
                edits += 1
                continue
            if not theirs.is_file():
                continue
            data = theirs.read_bytes()
            mode = theirs.stat().st_mode & 0o777
            if mine.is_file() and not mine.is_symlink() and mine.read_bytes() == data:
                if mine.stat().st_mode & 0o777 != mode:
                    os.chmod(mine, mode)
                continue                        # listed for its stat alone: the bytes are the commit's
            if os.path.lexists(mine):
                mine.unlink()
            mine.parent.mkdir(parents=True, exist_ok=True)
            mine.write_bytes(data)
            os.chmod(mine, mode)
            edits += 1
        return head, edits, last

    def _keep_theirs(self, copy: Path, root: Path) -> None:
        """The person's `poisson.toml` kept in the copy's index as they have it now, before the look
        puts another in its place: git goes on seeing what they changed of it, and nothing of the
        look's file."""
        if (copy / ".git").is_dir():
            for how in (("--add", "--remove"), ("--skip-worktree",)):       # the second says no where there is no such file
                self._git(["update-index", *how, "--", SETUP], cwd=root, env=self._copy_env())

    @staticmethod
    def _put(root: Path, data: bytes) -> None:
        """The copy's `poisson.toml` made a file of these bytes. What is there is replaced and never
        written into: it may be a name for a file outside the copy."""
        file = root / SETUP
        if os.path.lexists(file):
            file.unlink()
        file.write_bytes(data)

    @staticmethod
    def _leave_out(copy: Path, place: str, names: Sequence[str]) -> None:
        """What the copy's git is told to leave out of its edits: the setup file of the folder looked
        at and no other folder's, and what the tools keep wherever they keep it."""
        if not (copy / ".git").is_dir():
            return
        exclude = copy / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        at = "/" + "".join("\\" + letter if letter in "*?[\\" else letter for letter in f"{place}/" * bool(place))
        with open(exclude, "a", encoding="utf-8") as handle:
            handle.write("\n" + "".join(f"{at}{one}\n" if one == SETUP else f"{one}\n" for one in names))

    def _only(self, copy: Path, place: str, head: str, last: bool) -> None:
        """The clone made a repo of one folder: that folder as it was at the commit before the last,
        where there is one, and at the last, at the path it has in the whole repo. Nothing else
        the repo holds is in a commit of it, or is written out."""
        env = {**self._copy_env(), **{f"GIT_{who}_{what}": said for who in ("AUTHOR", "COMMITTER")
                                      for what, said in (("NAME", "poisson look"), ("EMAIL", "look@localhost"))}}

        def git(*args: str) -> str:
            code, out, err = self._git(args, cwd=copy, env=env)
            if code != 0:
                raise _Refused(NO_COPY, *_last_line(err))
            return out.strip()

        parent: list[str] = []
        for commit in (f"{head}~1", head) if last else (head,):
            git("read-tree", "--empty")
            # A commit from before there was such a folder, or with a file of its name, holds none of it.
            code, found, _ = self._git(["rev-parse", "--verify", "--quiet", f"{commit}:{place}"], cwd=copy, env=env)
            if code == 0 and git("cat-file", "-t", found.strip()) == "tree":
                git("read-tree", f"--prefix={place}/", found.strip())
            parent = ["-p", git("commit-tree", git("write-tree"), *parent, "-m", "One folder of the repo.")]
        git("update-ref", "--no-deref", "HEAD", parent[1])
        git("checkout-index", "--all", "--index")     # the index knows each file as it is written: none reads as edited

    def _walk(self, source: Path, copy: Path) -> int | None:
        """The copy of a folder that is no checkout: the files the reader's own walk takes, read
        and written in the copy. Returns the walk's limit when it stopped there."""
        from poisson_labs.setup import _listing as listing

        files = listing.listing(source)
        copy.mkdir()
        for rel in listing.inside(files):
            theirs = source / rel
            if listing.env_like(rel.rsplit("/", 1)[-1]) or theirs.is_symlink() or not theirs.is_file():
                continue
            mine = copy / rel
            mine.parent.mkdir(parents=True, exist_ok=True)
            mine.write_bytes(theirs.read_bytes())
            os.chmod(mine, theirs.stat().st_mode & 0o777)
        return listing.LIMIT if files.stopped == "too_many_files" else None

    def _proposal(self, lab: Any, name: str) -> dict[str, Any]:
        job = lab.post(f"/systems/{name}/setup/proposals")
        if job.status != 202 or not isinstance(job.body, dict):
            raise _Refused(job.sentence())
        ended = self._job(str(job.body["name"]))
        result = ended.get("result") if isinstance(ended.get("result"), dict) else {}
        proposal = result.get("proposal")
        if ended.get("status") != "done" or not isinstance(proposal, dict) or not isinstance(proposal.get("text"), str):
            raise _Refused(NOT_READ)
        return proposal

    # ---- part 1

    def _map(self, lab: Any, name: str, proposal: Mapping[str, Any]) -> None:
        """The change library's own map of the copy: each part that is no scenario by kind and
        name, with where it is declared, then the scenarios. Nothing is added to it."""
        got = lab.get(f"/systems/{name}/map")
        if not got.ok or not isinstance(got.body, dict):
            _say(got.sentence())
            return
        held = got.body.get("map") if isinstance(got.body.get("map"), dict) else {}
        nodes = [node for node in held.get("nodes") or [] if isinstance(node, dict)]
        cited = _citations(got.body.get("declared"))
        for node in nodes:
            if node.get("kind") == "scenario":
                continue
            _data(str(node.get("kind")), node.get("name") or node.get("id"))
            for cite in cited.get(str(node.get("id")), []):
                _say(f"            {cite}")
        for block in proposal.get("blocks") or []:
            for missing in (block.get("not_found") or []) if isinstance(block, dict) else []:
                if isinstance(missing, dict):
                    _not_found(missing)
        for node in nodes:
            if node.get("kind") == "scenario":
                _data("scenario", node.get("id") or node.get("name"))
                for cite in cited.get(str(node.get("id")), []):
                    _say(f"            {cite}")

    # ---- part 2

    def _downstream(self, copy: Path, checkout: bool, head: str | None, edits: int | None, last: bool | None, *, part: bool,
                    theirs: bool) -> None:
        """What is downstream of the last change, as the lab's own downstream answer words it.
        `part` is whether the copy is of one folder of its repo; `theirs`, whether its setup file is
        the person's own, whose map tables their change may edit."""
        from poisson_labs import downstream, words

        if not checkout:
            _say(NOT_A_CHECKOUT)
            return
        if head is None:
            _say(NO_COMMIT)
            return
        if edits:
            _say(ONE_EDIT if edits == 1 else EDITS.format(n=edits))
            since = "HEAD"
        elif last:
            code, out, _ = self._git(["diff", "--name-only", "-z", "HEAD~1", "HEAD"], cwd=copy, env=self._copy_env())
            files = len([one for one in out.split("\x00") if one]) if code == 0 else 0
            if part and code == 0 and not files:
                _say(NOT_IN_LAST_COMMIT)
                return
            _say(LAST_COMMIT.format(n=files))
            since = "HEAD~1"
        else:
            _say(ONE_COMMIT)
            return
        question = downstream.Question(ask="working_tree", node=None, change_kind=None, files=(), since=since, base=None, head=None, repo=None)
        answered = downstream.answer(project=str(copy), setup=None, question=question, now=_clock())
        if isinstance(answered, downstream.Refused):
            _say(answered.sentence)
            return
        if not theirs:
            # The tables on disk are the look's: a change of the person's own file is not one of them.
            lines = tuple(line for line in answered.words.lines if line.about != "declaration_changed")
            answered = replace(answered, words=replace(answered.words, lines=lines))
        answer = words.downstream(answered, label="your last change")
        for line in answer.lines:
            if line.text:
                _say(line.text)
        _say(OF_THE_COPY)
        for row in answer.rows:
            # One value a line: several on one line run each value's kind into the next one's name.
            for n, value in enumerate(row.values or [""]):
                _data(row.label if n == 0 else "", value)

    # ---- part 3

    def _plan(self, lab: Any, name: str) -> None:
        """A baseline's plan for the copy, in the plan's own sentences. Every figure is Prove's. With
        no figure at all there is no plan to show, and that is said instead."""
        made = lab.post(f"/systems/{name}/plans", {"kind": "baseline", "where": "this_machine"})
        if made.status != 201 or not isinstance(made.body, dict):
            _say(made.sentence())
            return
        plan = made.body
        if plan.get("episodes") is None and plan.get("estimate_usd") is None:
            _say(NO_PLAN)
            refused = plan.get("not_ready")
            if isinstance(refused, dict) and refused.get("reason") == "setup_invalid":
                _say(refused.get("sentence"))
            _say(NOTHING_RUNS_YET)
            return
        for line in _plan_sentences(plan):
            _say(_for_a_person(line))
        episodes = plan.get("episodes")
        if isinstance(episodes, int) and not isinstance(episodes, bool):
            _say(THEN_A_COMPARISON.format(n=episodes))
        _say(NOTHING_RUNS)

    # ================================================================ the demo through the look

    def demo(self, work_given: str | None, no_open: bool = False) -> int:
        from poisson_labs import _tools
        from poisson_labs import demo as demos
        from poisson_labs import demo_story as story
        from poisson_labs import words
        from poisson_labs.server import client

        tty = sys.stdin.isatty() and sys.stdout.isatty()
        screen = story.Screen(tty)
        installed = not _tools.ephemeral()
        found = demos.installed()
        story.Story.opening(screen, found.manifest if found is not None else None)

        cwd = Path(os.path.abspath(os.getcwd()))
        if work_given is None:
            lab, system, folder, begin, fresh = self._lay_to_stay(cwd, installed, screen)
            shown = story.relative(folder, cwd, system)
            if self.port_moved:
                screen.say()
                screen.para(self.port_moved, indent=0)
        else:
            work = self._take_work(work_given, None)
            lab = self._serve()
            laid = lab.post("/systems", {"demo": True, "dir": str(work)})
            if not laid.ok or not isinstance(laid.body, dict):
                raise _Refused(laid.sentence())
            system = str(laid.body["name"])
            folder, begin, fresh = work / system, "baseline", True
            shown = os.path.join(work_given, system)
        name = quote(system, safe="")
        # Run with nothing installed and no browser to open, the server ends with the command:
        # there is no page below to point at.
        no_page = work_given is None and not installed and self.stop_server and not _may_open(no_open, tty)
        tale = story.Story(screen, lab, _Host(self, lab, name), system=system, folder=folder, shown=shown,
                           how_sure=HOW_SURE_THROWAWAY if self.work is not None else None, no_page=no_page, installed=installed)

        def comparison_of(named: Any) -> dict[str, Any]:
            got = lab.get(f"/comparisons/{quote(str(named), safe='')}")
            if not got.ok or not isinstance(got.body, dict):
                raise _Refused(got.sentence(), story.STOPPED_AT.format(n=6))
            return got.body

        try:
            if begin is None:
                comparison = comparison_of(self.result)
                number = words.change_number(comparison.get("name"))
                if self.newer and number is not None:
                    # `/stats` alone is of the newest change, which is another.
                    tale.how_sure = tale.how_sure.replace("/stats", f"/stats {number}")
                screen.say()
                screen.para(story.ALREADY_RUN.format(folder=shown), indent=0)
            else:
                tale.step_1(done=not fresh)
                tale.step_2(done=not fresh)
                if begin == "baseline":
                    if tale.step_3() is None:
                        return 0
                else:
                    tale.step_3_done()
                tale.step_4()
                named = tale.step_5()
                if named is None:
                    return 0
                comparison = comparison_of(named)
            count, quoted = tale.step_6(comparison)
        except story.Unread as unread:
            screen.leave()
            raise _Refused(*unread.lines, SILENT) from None
        except story.Stop as stop:
            screen.leave()
            raise _Refused(*stop.lines) from None
        finally:
            screen.leave()
        if self.work is not None:
            return 0                    # a throwaway: its folder is removed as the command ends, and said so

        number = words.change_number(comparison.get("name"))
        page = f"/{name}/changes/{number if number is not None else quote(str(comparison.get('name')), safe='')}"
        address: str | None = f"http://localhost:{lab.port}{page}"
        opened = False
        if _may_open(no_open, tty):
            plain, opened = client.open_page(lab, page, one_browser=True)
            address = plain or address
        foreground = opened and not installed
        if not installed and not foreground and self.stop_server:
            address = None              # the server this command started ends with it: there is no page to give
        if address is not None and not opened:
            client.ask_for_the_page(lab.port, page)
        tale.closing(address, opened=opened, count=count, quoted=quoted, installed=installed,
                     stays_up=installed, foreground=foreground)
        self.closed = True
        screen.keep(folder)
        if foreground:
            # With nothing installed there is no `poisson down` to type afterwards: the command
            # stays for as long as the page is wanted, and its server ends with it.
            self.stop_server = True
            try:
                while True:
                    time.sleep(3600)
            except KeyboardInterrupt:
                _say()
        return 0

    def _lay_to_stay(self, cwd: Path, installed: bool, screen: Any) -> tuple[Any, str, Path, str | None, bool]:
        """The demo laid down to stay, in a folder named for its system inside the folder the
        command runs in, and registered with the lab on this machine. A copy already there is
        used as it is. Gives the server, the system's name, the folder, where the demo goes on
        from (its baseline, its comparison, or `None` when both are recorded), and whether this
        call laid the folder."""
        from poisson_labs import demo as demos
        from poisson_labs.server import _setup as setups

        here = cwd
        if (demos.of(here) is not None or demos.other_version(here) is not None) and (here / demos.SETUP_NAME).is_file():
            here = here.parent                  # run again from inside the demo's own folder
        found = demos.installed()
        there = found is not None and os.path.lexists(here / found.system)
        lab = self._serve_home(installed, screen)
        stop = _another_version(lab)
        for held in (here / found.system, lab.folders().get(found.system)) if found is not None else ():
            which = demos.other_version(held)
            if held is not None and which is not None:
                raise _Refused(*_aside(held, OF_ANOTHER.format(which=which), installed, stop=stop))
        if stop:
            raise _Refused(OLD_SERVER, *_again(installed, stop=stop))
        laid = lab.post("/systems", {"demo": True, "dir": str(here)})
        if not laid.ok or not isinstance(laid.body, dict) or not isinstance(laid.body.get("name"), str):
            other = lab.folders().get(found.system) if found is not None and laid.status == 409 else None
            if other is not None and other.is_dir() and demos.record(other) is None:
                raise _Refused(*_aside(other, NOT_THE_DEMO_NOW, installed, stop=stop))
            if other is not None and other.is_dir():
                raise _Refused(ELSEWHERE, f"  {'demo':<9} {other}")
            raise _Refused(laid.sentence())
        system = str(laid.body["name"])
        folder = lab.folders().get(system) or here / system
        # What the folder says of itself, that its runs and the edit are done, is of the home that
        # laid it. This home did when it says so, or when a person accepted the setup file here.
        if setups.demo_laid(lab.home, folder) is None and setups.read_setup_accepted(lab.home, folder) is None:
            raise _Refused(NOT_LAID_HERE, f"  {'demo':<9} {folder}", *([] if self.stop_server else [STILL_UP]))
        self.kept = folder
        found, held = demos.of(folder), demos.record(folder) or {}
        side = demos.side_of(folder, found) if found is not None else None
        applied = held.get("change_applied_at")
        if applied is None and side == "base":
            return lab, system, folder, "baseline", not there
        # The demo's own result is shown again whatever the folder holds now: its edit may be
        # undone, or another written over it, and neither changes what was measured.
        self.result, self.newer = self._own_result(lab, system, applied, side) if applied is not None else (None, False)
        if self.result is not None:
            return lab, system, folder, None, False
        if applied is None or side != "change":
            raise _Refused(EDIT_UNDONE if applied is not None and side == "base" else NOT_THE_DEMOS, f"  {'demo':<9} {folder}")
        return lab, system, folder, "compare", False

    @staticmethod
    def _own_result(lab: Any, system: str, applied: str, side: str | None) -> tuple[str | None, bool]:
        """The newest comparison that measured the demo's edit, by its name, and whether another
        was made after it; `(None, False)` when there is none. One that was not played on the
        demo's recorded replies says so, and is never the demo's. One an earlier version made
        does not say which of the demo's versions it ran: it is the demo's where the folder still
        holds the demo's edit, or where it is the first made since the edit. A list or a comparison
        that was not answered says nothing of that: the command stops, and says so."""
        from poisson_labs import demo_story as story

        try:
            listed = [one for one in story.all_items(lab, f"/systems/{quote(system, safe='')}/comparisons")
                      if str(one.get("created_at") or "") >= applied]
            for n, one in enumerate(listed):
                held = story.answered(lab.get(f"/comparisons/{quote(str(one.get('name')), safe='')}")).get("demo")
                ran = held.get("side") if isinstance(held, dict) else None
                if ran == "change" or (ran is None and (side == "change" or n == len(listed) - 1)):
                    return str(one["name"]), n > 0
        except story.Unread as unread:
            raise _Refused(*unread.lines, SILENT) from None
        return None, False

    def _serve_home(self, installed: bool, screen: Any) -> Any:
        """The lab's local server on the person's own lab home: the one that is running, or one
        started as `poisson up` starts it, which goes on after this command. One left running from
        before an upgrade is started again as this version, unless a run is going on. Run with
        nothing installed, a server this command started ends with it, and one found is left."""
        from poisson_labs.server import _probe, client

        said: list[str] = []
        began: list[int] = []           # the port of the server, when this command started it
        found = client.find("cli")
        if found is None:
            # The demo has no flag for a port, and a person who ran it with nothing installed has
            # no `poisson up --port` to type: when another program holds the usual port, the
            # server is started on a free one, and the command says so.
            wanted, free = client.a_free_port()
            found = client.started("cli", port=began.append, failed=said.append, on=free)
            tried = free if free is not None else wanted
            if found is None and tried is not None and _probe.listening(tried):
                # The port was free when it was looked at and another program has it now, as when
                # two demos are started in the same second: a free one is looked for once more.
                said.clear()
                wanted, free = client.a_free_port()
                found = client.started("cli", port=began.append, failed=said.append, on=free)
            if found is None:
                raise _Refused(NO_SERVER, *[line for line in said if line])
            self.stop_server = bool(began) and not installed
            if began and free is not None and wanted is not None:
                self.port_moved = PORT_MOVED.format(wanted=wanted, port=found.port)
        elif installed:
            told: list[str] = []
            found = client.current(_Patient(found), tell=told.append, failed=said.append)
            if found is None:
                raise _Refused(NO_SERVER, *[line for line in said if line])
            if told and _another_version(found):
                raise _Refused(*told, THEN_AGAIN, *_again(installed, stop=False))
            for line in told:
                screen.say()
                screen.para(line, indent=0)
        self.lab, self.borrowed = found if isinstance(found, _Patient) else _Patient(found), True
        return self.lab


class _Host:
    """What the demo's six steps ask of the command: git, the read of the folder's code, the job
    in hand, the question asked of a plan that is not the demo's free replay, and the demo's edit."""

    RUN_IT = RUN_IT
    DID_NOT_FINISH = DID_NOT_FINISH
    NEEDS_A_TERMINAL = NEEDS_A_TERMINAL

    def __init__(self, look: _Look, lab: Any, name: str) -> None:
        self.look, self.lab, self.name = look, lab, name

    def git(self, args: Sequence[str], folder: Path) -> tuple[int, str]:
        code, out, _ = self.look._git(list(args), cwd=folder, env=self.look._copy_env())
        return code, out

    def read(self, folder: Path) -> dict[str, Any]:
        """What the setup reader proposes for the folder's code alone: read through a copy that
        leaves out the setup file, so nothing it finds is taken from that file."""
        from poisson_labs import setup as reader

        scratch = Path(tempfile.mkdtemp(prefix="poisson-demo-read-"))
        try:
            copy = scratch / folder.name
            shutil.copytree(folder, copy, symlinks=True,
                            ignore=shutil.ignore_patterns("poisson.toml", ".poisson", ".git", "prove-runs", "__pycache__"))
            return reader.propose(copy)
        except Exception:  # noqa: BLE001 - a read that cannot be made found nothing, and the step says so
            return {}
        finally:
            _removed(scratch)

    def running(self, job: str | None) -> None:
        self.look.job = job

    def ask(self) -> str:
        sys.stdout.write(RUN_IT)
        sys.stdout.flush()
        typed = sys.stdin.readline()
        if not typed.endswith("\n"):
            _say()
        return typed

    @staticmethod
    def plan_sentences(plan: Mapping[str, Any]) -> list[str]:
        return [_for_a_person(line) for line in _plan_sentences(plan)]

    def is_the_demos(self, folder: Path) -> bool:
        """Whether the folder is the demo this lab laid, as it laid it, so that a run of it may
        start unasked: the lab's own home says the installed demo was laid there, and the folder
        holds that demo's files, with or without its one edit, and nothing else. What the folder
        says of itself is no part of the answer. The compiled files an earlier run left there
        are removed first."""
        from poisson_labs import demo as demos
        from poisson_labs.server import _setup as setups

        found = demos.of(folder)
        return (found is not None and setups.demo_laid(self.lab.home, folder) == found.version
                and demos.as_laid(folder, found) and demos.drop_compiled(folder))

    def edit(self, folder: Path) -> dict[str, Any] | None:
        """The demo's edit, when the folder holds it: its label and its file. `Unread` when the
        server was asked and gave no answer: that says nothing of the edit."""
        from poisson_labs import demo as demos
        from poisson_labs import demo_story as story

        if self.look.kept is not None:
            # The folder is at hand, and its own record says whether the edit was made: what
            # the server says of it also counts runs of a copy deleted since.
            found, held = demos.of(folder), demos.record(folder) or {}
            if found is not None and held.get("change_applied_at") and demos.side_of(folder, found) == "change":
                return {"label": found.label, "file": found.file}
            return None
        said = story.answered(self.lab.get(f"/systems/{self.name}")).get("demo") or {}
        return said["edited"] if isinstance(said.get("edited"), dict) else None

    def can_edit(self, folder: Path) -> bool:
        """Whether the demo's one edit can be made once the first run is done: git sees no change
        in the folder."""
        from poisson_labs import demo as demos

        return demos.clean(folder)

    def edit_not_made(self, folder: Path) -> str:
        from poisson_labs import demo as demos

        return f"{demos.EDIT_NOT_MADE} {START_OVER}"


def _for_a_person(line: str) -> str:
    """A plan's sentence as the look prints it. The plan's own sentences are written for a coding
    agent to pass on ("Tell the person before they approve", "plan.says names them"); here the
    person is the reader."""
    return (line.replace("; plan.says names them", "")
            .replace("Tell the person before they approve: to take the baseline on the last commit, they commit",
                     "To take the baseline on the last commit, commit")
            .replace("Tell the person before they approve: to measure those changes they set them aside, take",
                     "To measure those changes, set them aside, take"))


def _may_open(no_open: bool, tty: bool) -> bool:
    """Whether the demo opens a browser: at a terminal, on a machine with a screen of its own."""
    if no_open or not tty or os.environ.get("SSH_CONNECTION"):
        return False
    return not (sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")))


def _down_quietly() -> None:
    """The local server stopped as `poisson down` stops it, with nothing printed."""
    import contextlib
    import io

    from poisson_labs.server import command

    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        try:
            command.down()
        except Exception:  # noqa: BLE001, S110 - a server that is gone needs no stopping
            pass


# --- words shared by the two forms ----------------------------------------------------------------


#: The hand-off's two lines that tell a person to install the lab, and what an installed lab says
#: in their place.
_INSTALL_AND = "To measure your own agent, install Poisson Labs and set it up:"
_INSTALL_LINE = "    pip install poisson-labs\n"


def _handoff(installed: bool | None = None) -> str:
    """The hand-off. Run through uvx, with nothing installed, it is the text a coding agent
    quotes, which says to install the lab. A lab that is installed does not tell the person to
    install it: the same text without that line."""
    from importlib import resources

    from poisson_labs import _tools

    text = (resources.files("poisson_labs.for_agents") / "HANDOFF.txt").read_text(encoding="utf-8")
    if installed is None:
        installed = not _tools.ephemeral()
    if not installed:
        return text
    return text.replace(_INSTALL_AND, OWN_AGENT).replace(_INSTALL_LINE, "")


def _stays(folder: Path, installed: bool | None = None, *, running: bool = False) -> str:
    """How a demo that stays ends: where it is, that it is the person's to delete, that the
    server is `running` and how to stop it, and the next commands, each as it is typed."""
    import shlex

    from poisson_labs import _tools

    if installed is None:
        installed = not _tools.ephemeral()
    lines = ["", STAYS, f"  {'demo':<9} {folder}", ""]
    if not installed:
        lines += [INSTALL_FIRST, "", "    pip install poisson-labs", ""]
    elif running:
        lines += [f"{STILL_UP} {UP_AGAIN}", ""]
    lines += [SEE_IT, "", f"    cd {shlex.quote(str(folder))}", "    poisson up", "    poisson mcp install --for claude-code", "",
              OWN_AGENT, "", "    poisson init", ""]
    return "\n".join(lines) + "\n"


def _last_line(err: str) -> list[str]:
    """Git's last line, as a data line."""
    said = [line.strip() for line in err.splitlines() if line.strip()]
    return [f"  git       {said[-1]}"] if said else []


def _name_of(folder: Path) -> str:
    """The system's name as setup gives it: the one the folder's own `poisson.toml` holds, else the
    folder's own name."""
    from poisson_labs.setup import reads

    return reads.named(folder)


def _own_setup(folder: Path) -> tuple[bytes | None, bool]:
    """The folder's own `poisson.toml`, as its bytes, where it loads; and whether it has one at all.
    It loads when it names the system, the change library reads its map tables and the loader a run
    uses takes it. What a person still types may be missing: the cap, a persona, a goal. A file
    kept outside the folder is not read, as no file of it is."""
    from poisson_graph.map import check_setup

    from poisson_labs.server import _setup as setups

    file = folder / SETUP
    if not os.path.lexists(file):
        return None, False
    if not os.path.isfile(file) or not os.path.realpath(file).startswith(os.path.realpath(folder).rstrip(os.sep) + os.sep):
        return None, True
    try:
        data = file.read_bytes()
    except OSError:
        return None, True
    setup = setups.Setup(data)
    loads = setup.name is not None and not check_setup(data) and setup.loader_problem(folder) is None
    return (data if loads else None), True


def _not_found(missing: Mapping[str, Any]) -> None:
    """The reader's own line for what it did not find: what it looked for, and the other route."""
    _say(f"  not found  {missing.get('what')}: looked for {missing.get('looked_for')}")
    if missing.get("route"):
        _say(f"             {missing.get('route')}")


def _citations(declared: Any) -> dict[str, list[str]]:
    """Where each part of the map is declared, as `path:line`, by the part's id."""
    found: dict[str, list[str]] = {}

    def take(key: str, held: Any) -> None:
        if isinstance(held, list):
            for one in held:
                take(key, one)
        elif isinstance(held, str):
            if held not in found.setdefault(key, []):
                found[key].append(held)
        elif isinstance(held, dict):
            if isinstance(held.get("path"), str):
                line = held.get("line")
                take(key, f"{held['path']}:{line}" if isinstance(line, int) and not isinstance(line, bool) else held["path"])
            else:
                for inner in held.values():
                    take(key, inner)

    if isinstance(declared, dict):
        for key, held in declared.items():
            take(str(key), held)
    return found


def _plan_sentences(plan: Mapping[str, Any]) -> list[str]:
    from poisson_labs import mcp_plan

    return mcp_plan.plan_sentences(plan)
