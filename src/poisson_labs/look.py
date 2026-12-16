"""`poisson look`: a read of a repo through a copy, and the keyless demo run from a folder of its own.

`poisson look [--work FOLDER] [DIR]` copies the folder into a work folder, starts the lab's local
server on a home folder inside that work folder, and prints three parts: the system map, what is
downstream of the last change, and a baseline's dry-run plan. It writes nothing in the folder it
looks at, imports none of its code, asks no question, reads no input and starts no run.

`poisson look --demo` lays the installed demo down in a folder of its own inside the folder it is
run in, and runs it on its recorded replies: a baseline, then a comparison of the demo's one edit.
Each run starts only on a `y` typed at a terminal. The folder stays, registered with the lab on
this machine and with its runs recorded, so `poisson up` and a coding agent have a system to act
on; the command says where it is and that deleting it removes it.

`poisson look --demo --work FOLDER` is the same demo as a throwaway: it is laid down inside the
work folder, with a lab home of its own there, and nothing of it is kept.

A work folder is removed before the command ends, however it ends, and nothing the command
started is left running.

Exit codes: 0 shown; 1 refused; 2 the command line is wrong; 3 an unexpected failure; 130 stopped
with Ctrl-C.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from poisson_labs import _git as gits

USAGE = "poisson look [--work FOLDER] [DIR] | poisson look --demo [--work FOLDER]"
HELP = f"""poisson look [--work FOLDER] [DIR]
poisson look --demo [--work FOLDER]

  Reads DIR (this folder, when none is given) through a copy and prints its system map, what is
  downstream of your last change, and a baseline's dry-run plan. Nothing in DIR is written, none
  of its code is run, no key is read and nothing is spent.

  --demo         lays the keyless airline demo down in a folder of its own inside this one and
                 runs it on recorded replies. Each run asks first, at a terminal. The folder
                 stays, with its runs, for poisson up and your coding agent: delete it when you
                 are done with it.
  --work FOLDER  the folder the look keeps its copy and its files in. It must be outside DIR and
                 empty or not there yet. It is removed before the command ends. Without it a
                 look at a repo makes one under the system's temporary folder. With --demo it
                 makes the demo a throwaway: laid down in FOLDER and removed with it.
  --help, -h     this text.

usage: {USAGE}
"""

# --- what it says: every sentence is fixed, and holds no name read from a file --------------------

THROUGH_A_COPY = "Read through a copy of this folder. Nothing in the folder was written."
PROPOSED = "The map and the plan are read from a proposed poisson.toml that no one has accepted. It was written in the copy only."
NOT_A_CHECKOUT = "This folder is not a git checkout, so it has no last change to follow."
NO_COMMIT = "This repo has no commit yet, so it has no last change to follow."
ONE_COMMIT = "This repo has one commit and no edits since, so there is no earlier version to compare with."
EDITS = "Your last change: {n} files edited since the last commit."
LAST_COMMIT = "Your last change: the last commit, {n} files."
NOT_FOUND = "The read did not find how your agent is called, so there is no map to follow and no plan to price."
NO_COPY = "The look could not make its copy of this folder, so it read nothing."
READ_STOPPED = "The read stopped at its limit of {limit} files (too_many_files). What follows is built from what was read."
THEN_A_COMPARISON = "A comparison of a change then runs the same {n} conversations again, on the change."
NOTHING_RUNS = "Nothing runs from a look. To run it, install and set up: the plan is built again on the file you accept."
REMOVED = "Removed the look's temporary folder."
RUN_IT = "Run it? [y/N] "
NEEDS_A_TERMINAL = "The demo's runs start only when a person types y at a terminal. Run poisson look --demo in your own terminal."
#: The demo that stays: what is said of a folder found there already, and how the command ends.
ELSEWHERE = "The demo is already laid down on this machine, in another folder. Run this there, or delete that folder and run it again here."
ALREADY_RUN = "The demo has already been run in this folder: its baseline and its comparison are recorded. Nothing more was run."
BASELINE_KEPT = "The demo's baseline is already recorded in this folder, so this goes on from the comparison."
NOT_THE_DEMOS = ("This folder holds changes that are not the demo's, so its recorded replies do not cover it. Delete the folder and run "
                 "this again to start from the beginning.")
NO_SERVER = "The lab's local server could not be started, so the demo was not laid down. Nothing was written."
STAYS = "The demo stays in its folder, with the runs made in it. It is yours: delete the folder when you are done with it."
INSTALL_FIRST = "To go on from here, install Poisson Labs:"
SEE_IT = "To see its runs in the dashboard, and to ask your coding agent about it:"
OWN_AGENT = "To measure your own agent, set it up from its repo:"
RESOLVED = "{k} of {n} conversations resolved."
DID_NOT_FINISH = "The run did not finish, so there is nothing to show for it."
NOT_READ = "The repo could not be read."
NO_FOLDER = "poisson look: that is not a folder."
WORK_INSIDE = "poisson look: the work folder is inside the folder it looks at. Give one outside it. Nothing was written."
WORK_TAKEN = "poisson look: the work folder is there and is not an empty folder. Nothing was written."
WORK_NOT_MADE = "poisson look: the work folder could not be made. Nothing was written."
PARTS = ("system map", "downstream of your last change", "dry-run plan")

#: What the copy's git never lists as an edit of the copy: the look's proposed file and what the
#: lab and Prove keep there.
EXCLUDED = ("poisson.toml", ".poisson/", "prove-runs/")
#: Every git command on the folder looked at runs with these: no index refresh is written, and no
#: monitor is started.
SOURCE_FLAGS = ("--no-optional-locks", "--no-pager", "-c", "core.fsmonitor=false")
STOPPED_BY_SIGNAL = 143
#: The lines of a comparison's answer the demo prints: Prove's word and counts, and the limit.
#: When it was measured and on which commit differ from one run to the next, and are left out.
SHOWN = frozenset({"verdict", "no_success", "moved", "more_moved", "others", "limit", "let_through", "not_run", "not_compared", "stopped"})


class _WrongLine(Exception):
    """The command line is wrong: exit 2."""


class _Refused(Exception):
    """The look is refused, or cannot go on: exit 1. The lines are what is said."""

    def __init__(self, *lines: str) -> None:
        super().__init__(*lines)
        self.lines = lines


class _Stopped(BaseException):
    """The command was asked to end by a signal."""


def _say(text: str = "") -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _data(label: str, value: object) -> None:
    """A data line: a name, a path, a citation or a commit, never part of a sentence."""
    _say(f"  {label:<9} {value}")


def _clock() -> datetime:
    return datetime.now(UTC)


# --- the command line -----------------------------------------------------------------------------


def _parse(args: Sequence[str]) -> tuple[bool, str | None, str | None]:
    """`(demo, work, dir)` as typed. Any other flag is no flag of the look."""
    demo, work, folder = False, None, None
    rest = list(args)
    while rest:
        word = rest.pop(0)
        if word == "--demo":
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
    return demo, work, folder


def main(args: Sequence[str]) -> int:
    if any(word in ("--help", "-h") for word in args):
        sys.stdout.write(HELP)
        return 0
    try:
        demo, work, folder = _parse(args)
    except _WrongLine as wrong:
        sys.stderr.write(f"{wrong}\n")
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
            code = look.demo(work) if demo else look.repo(work, folder)
        except _Refused as refused:
            for line in refused.lines:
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
        #: The demo's folder, once laid down to stay; whether the server it runs on was found
        #: running, and so is not this command's to stop; and the job being waited for.
        self.kept: Path | None = None
        self.borrowed = False
        self.job: str | None = None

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
            elif self.kept is not None:
                sys.stdout.write(_stays(self.kept))
                sys.stdout.flush()
        finally:
            signal.signal(signal.SIGINT, signal.default_int_handler)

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
        self.lab = client.Lab(self.running.port, files.read_token(home) or "", files.ensure_install(home), "cli", home)
        return self.lab

    def _job(self, name: str, *, progress: bool = False) -> dict[str, Any]:
        """A job, waited for to its end. With `progress`, one line is redrawn in place as it runs."""
        drawn = None
        try:
            while True:
                held = self.lab.get(f"/jobs/{quote(name, safe='')}", timeout=60.0)
                body = held.body if held.ok and isinstance(held.body, dict) else {}
                status = body.get("status")
                if progress and status in ("queued", "running"):
                    at = body.get("progress") if isinstance(body.get("progress"), dict) else {}
                    done, total = at.get("episodes_done"), at.get("episodes_total")
                    line = f"  running   {done if isinstance(done, int) else 0} of {total} conversations" if isinstance(total, int) \
                        else "  running"
                    if line != drawn:
                        sys.stdout.write(("\r" if drawn is not None else "") + line)
                        sys.stdout.flush()
                        drawn = line
                if status not in ("queued", "running"):
                    return body
                time.sleep(0.2)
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
        source = top or folder
        work = self._take_work(work_given, source)
        copy = work / "copy"
        stopped_at = None
        if top is not None:
            head, edits, last = self._clone(top, work, copy)
        else:
            head, edits, last = None, None, None
            stopped_at = self._walk(source, copy)

        lab = self._serve()
        made = lab.post("/systems", {"dir": str(copy)})
        if not made.ok or not isinstance(made.body, dict):
            raise _Refused(made.sentence())
        name = quote(str(made.body["name"]), safe="")
        proposal = self._proposal(lab, name)

        _data("folder", source)
        _data("commit", head or "none")
        entry = [m for b in proposal.get("blocks") or [] if isinstance(b, dict) and b.get("block") == "system"
                 for m in b.get("not_found") or [] if isinstance(m, dict) and m.get("what") == "entry"]
        if entry:
            for missing in entry:
                _not_found(missing)
            _say(NOT_FOUND)
            return 0
        (copy / "poisson.toml").write_text(str(proposal["text"]), encoding="utf-8")
        if (copy / ".git").is_dir():
            exclude = copy / ".git" / "info" / "exclude"
            exclude.parent.mkdir(parents=True, exist_ok=True)
            with open(exclude, "a", encoding="utf-8") as handle:
                handle.write("\n" + "".join(f"{one}\n" for one in EXCLUDED))
        _say(THROUGH_A_COPY)
        _say(PROPOSED)
        read = proposal.get("read") if isinstance(proposal.get("read"), dict) else {}
        limit = read.get("limit") if read.get("stopped") == "too_many_files" else stopped_at
        if limit is not None:
            _say(READ_STOPPED.format(limit=limit))

        _say()
        _say(PARTS[0])
        self._map(lab, name, proposal)
        _say()
        _say(PARTS[1])
        self._downstream(copy, top is not None, head, edits, last)
        _say()
        _say(PARTS[2])
        self._plan(lab, name)
        _say()
        return 0

    def _clone(self, top: Path, work: Path, copy: Path) -> tuple[str | None, int, bool]:
        """The copy of a checkout: a shared clone at the folder's commit, with the working tree's
        edits copied in. Returns the commit, how many files are edited since it, and whether
        there is a commit before it."""
        code, out = self._source(top, "rev-parse", "--verify", "HEAD")
        head = out.strip() if code == 0 and out.strip() else None
        last = head is not None and self._source(top, "rev-parse", "--verify", "HEAD~1")[0] == 0
        code, out = self._source(top, "config", "--get-regexp", r"^filter\.")
        filters = sorted({line.split()[0].split(".")[1] for line in out.splitlines()
                          if line.startswith("filter.") and line.split()[0].count(".") == 2}) if code == 0 else []
        listed: list[tuple[str, str]] = []
        if head is not None:
            code, out = self._source(top, "diff-index", "--name-status", "-z", "--no-renames", "HEAD", filters=filters)
            fields = out.split("\x00") if code == 0 else []
            listed += [(fields[i], fields[i + 1]) for i in range(0, len(fields) - 1, 2) if fields[i] and fields[i + 1]]
            code, out = self._source(top, "ls-files", "--others", "--exclude-standard", "-z", filters=filters)
        else:
            code, out = self._source(top, "ls-files", "--cached", "--others", "--exclude-standard", "-z", filters=filters)
        listed += [("?", path) for path in out.split("\x00") if path] if code == 0 else []

        empty = work / "empty"
        empty.mkdir()
        env = self._copy_env()
        code, _, err = self._git(["clone", "--shared", "--no-tags", "--quiet", f"--template={empty}", "-c", f"core.hooksPath={empty}",
                                  str(top), str(copy)], cwd=work, env=env)
        if code != 0 or not copy.is_dir():
            raise _Refused(NO_COPY, *_last_line(err))
        if head is not None:
            code, out, _ = self._git(["rev-parse", "--verify", "HEAD"], cwd=copy, env=env)
            if code != 0 or out.strip() != head:
                code, _, err = self._git(["checkout", "--quiet", "--detach", head], cwd=copy, env=env)
                if code != 0:
                    raise _Refused(NO_COPY, *_last_line(err))
        edits = 0
        real, held = os.path.realpath(top), os.path.realpath(copy)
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

    def _downstream(self, copy: Path, checkout: bool, head: str | None, edits: int | None, last: bool | None) -> None:
        """What is downstream of the last change, as the lab's own downstream answer words it."""
        from poisson_labs import downstream, words

        if not checkout:
            _say(NOT_A_CHECKOUT)
            return
        if head is None:
            _say(NO_COMMIT)
            return
        if edits:
            _say(EDITS.format(n=edits))
            since = "HEAD"
        elif last:
            code, out, _ = self._git(["diff", "--name-only", "-z", "HEAD~1", "HEAD"], cwd=copy, env=self._copy_env())
            _say(LAST_COMMIT.format(n=len([one for one in out.split("\x00") if one]) if code == 0 else 0))
            since = "HEAD~1"
        else:
            _say(ONE_COMMIT)
            return
        question = downstream.Question(ask="working_tree", node=None, change_kind=None, files=(), since=since, base=None, head=None, repo=None)
        answered = downstream.answer(project=str(copy), setup=None, question=question, now=_clock())
        if isinstance(answered, downstream.Refused):
            _say(answered.sentence)
            return
        answer = words.downstream(answered, label="your last change")
        for line in answer.lines:
            if line.text:
                _say(line.text)
        for row in answer.rows:
            _data(row.label, " ".join(row.values))

    # ---- part 3

    def _plan(self, lab: Any, name: str) -> None:
        """A baseline's plan for the copy, in the plan's own sentences. Every figure is Prove's."""
        made = lab.post(f"/systems/{name}/plans", {"kind": "baseline", "where": "this_machine"})
        if made.status != 201 or not isinstance(made.body, dict):
            _say(made.sentence())
            return
        plan = made.body
        for line in _plan_sentences(plan, compare=False):
            _say(line)
        episodes = plan.get("episodes")
        if isinstance(episodes, int) and not isinstance(episodes, bool):
            _say(THEN_A_COMPARISON.format(n=episodes))
        _say(NOTHING_RUNS)

    # ================================================================ the demo through the look

    def demo(self, work_given: str | None) -> int:
        from poisson_labs import demo as demos
        from poisson_labs import words

        if work_given is None:
            lab, name, folder, begin = self._lay_to_stay()
        else:
            work = self._take_work(work_given, None)
            lab = self._serve()
            laid = lab.post("/systems", {"demo": True, "dir": str(work)})
            if not laid.ok or not isinstance(laid.body, dict):
                raise _Refused(laid.sentence())
            system = str(laid.body["name"])
            name = quote(system, safe="")
            folder = work / system
            _data("demo", folder)
            begin = "baseline"
        if begin is None:
            return 0

        if begin == "baseline":
            plan = self._demo_plan(lab, name, "baseline")
            if not sys.stdin.isatty():
                _say(NEEDS_A_TERMINAL)
                return 0
            ended = self._ask_and_run(lab, plan)
            if ended is None:
                return 0
            if ended.get("status") != "done":
                raise _Refused(DID_NOT_FINISH)
            run = ended["result"].get("name") if isinstance(ended.get("result"), dict) else None
            counted = self._resolved(lab, run, folder) if isinstance(run, str) else None
            if counted is not None:
                _say(RESOLVED.format(k=counted[0], n=counted[1]))
            if self.kept is not None:
                # The folder is at hand, and its own record says whether the edit was made: what
                # the server says of it also counts runs of a copy deleted since.
                found, held = demos.of(folder), demos.record(folder) or {}
                edited = ({"label": found.label, "file": found.file}
                          if found is not None and held.get("change_applied_at") and demos.side_of(folder, found) == "change" else None)
                apply = {"command": found.apply_command()} if found is not None and edited is None else None
            else:
                shown = lab.get(f"/systems/{name}")
                said = (shown.body.get("demo") or {}) if shown.ok and isinstance(shown.body, dict) else {}
                edited, apply = said.get("edited"), said.get("apply")
            if isinstance(edited, dict):
                _say(demos.MADE_EDIT.format(label=edited.get("label"), file=edited.get("file")))
            elif isinstance(apply, dict):
                _say(demos.NOT_MADE.format(command=apply.get("command")))
                return 0
        elif not sys.stdin.isatty():
            _say(NEEDS_A_TERMINAL)
            return 0

        plan = self._demo_plan(lab, name, "compare")
        ended = self._ask_and_run(lab, plan)
        if ended is None:
            return 0
        if ended.get("status") != "done":
            raise _Refused(DID_NOT_FINISH)
        named = ended["result"].get("name") if isinstance(ended.get("result"), dict) else None
        got = lab.get(f"/comparisons/{quote(str(named), safe='')}")
        if not got.ok or not isinstance(got.body, dict):
            raise _Refused(got.sentence())
        answer = words.verdict(got.body)
        _say()
        if answer.word:
            _say(answer.word)
        for line in answer.lines:
            if line.text and line.about in SHOWN:
                _say(line.text)
        _, panel = words.event_of(got.body.get("prove"))
        for cell in (panel.get("cells") or []) if isinstance(panel, dict) else []:
            config = cell.get("config") if isinstance(cell, dict) else None
            if isinstance(config, dict) and cell.get("verdict") == answer.word and isinstance(config.get("scenario"), str):
                _data(str(answer.word), config["scenario"])
        _say()
        return 0

    def _lay_to_stay(self) -> tuple[Any, str, Path, str | None]:
        """The demo laid down to stay, in a folder named for its system inside the folder the
        command runs in, and registered with the lab on this machine. A copy already there is
        used as it is. Gives the server, the system's name for a path, the folder, and where the
        demo goes on from: its baseline, its comparison, or `None` when both are recorded."""
        from poisson_labs import demo as demos

        here = Path(os.path.abspath(os.getcwd()))
        if demos.of(here) is not None and (here / demos.SETUP_NAME).is_file():
            here = here.parent                  # run again from inside the demo's own folder
        lab = self._serve_home()
        laid = lab.post("/systems", {"demo": True, "dir": str(here)})
        if not laid.ok or not isinstance(laid.body, dict) or not isinstance(laid.body.get("name"), str):
            found = demos.installed()
            other = lab.folders().get(found.system) if found is not None and laid.status == 409 else None
            if other is not None and other.is_dir():
                raise _Refused(ELSEWHERE, f"  {'demo':<9} {other}")
            raise _Refused(laid.sentence())
        system = str(laid.body["name"])
        folder = lab.folders().get(system) or here / system
        self.kept = folder
        _data("demo", folder)
        found, held = demos.of(folder), demos.record(folder) or {}
        side = demos.side_of(folder, found) if found is not None else None
        applied = held.get("change_applied_at")
        if applied is None and side == "base":
            return lab, quote(system, safe=""), folder, "baseline"
        if applied is None or side != "change":
            raise _Refused(NOT_THE_DEMOS)
        latest = laid.body.get("latest") if isinstance(laid.body.get("latest"), dict) else {}
        if isinstance(latest.get("created_at"), str) and latest["created_at"] >= applied:
            _say(ALREADY_RUN)
            return lab, quote(system, safe=""), folder, None
        _say(BASELINE_KEPT)
        return lab, quote(system, safe=""), folder, "compare"

    def _serve_home(self) -> Any:
        """The lab's local server on the person's own lab home: the one that is running, or one
        served by this command for as long as it runs."""
        from poisson_labs import server
        from poisson_labs.server import _files as files
        from poisson_labs.server import client, command

        found = client.find("cli")
        if found is not None:
            self.lab, self.borrowed = found, True
            return found
        home = client.home_folder()
        try:
            files.make_home(home)
            command.bind_engines()
            self.running = server.serve(home=home, port=0, clock=_clock)
        except OSError:
            raise _Refused(NO_SERVER) from None
        self.lab = client.Lab(self.running.port, files.read_token(home) or "", files.ensure_install(home), "cli", home)
        return self.lab

    def _demo_plan(self, lab: Any, name: str, kind: str) -> dict[str, Any]:
        made = lab.post(f"/systems/{name}/plans", {"kind": kind, "where": "this_machine"})
        if made.status != 201 or not isinstance(made.body, dict):
            raise _Refused(made.sentence())
        plan = made.body
        _say()
        for line in _plan_sentences(plan, compare=kind == "compare"):
            _say(line)
        if not plan.get("ready"):
            raise _Refused(str((plan.get("not_ready") or {}).get("sentence") or ""))
        return plan

    def _ask_and_run(self, lab: Any, plan: Mapping[str, Any]) -> dict[str, Any] | None:
        """`Run it? [y/N]`, read from the terminal. On `y` the plan is started and waited for;
        on anything else nothing more is run."""
        sys.stdout.write(RUN_IT)
        sys.stdout.flush()
        typed = sys.stdin.readline()
        if typed.strip() != "y":
            if not typed.endswith("\n"):
                _say()
            return None
        started = lab.post(f"/plans/{quote(str(plan['name']), safe='')}/start", lab.decided_by())
        if started.status != 202 or not isinstance(started.body, dict):
            raise _Refused(started.sentence())
        self.job = str(started.body["name"])
        ended = self._job(self.job, progress=True)
        self.job = None
        return ended

    def _resolved(self, lab: Any, run: str, folder: Path) -> tuple[int, int] | None:
        """How many of a run's conversations ended in the outcome the demo's setup file counts as
        resolved: a count of the run's own rows."""
        import tomllib

        try:
            setup = tomllib.loads((folder / "poisson.toml").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        success = (setup.get("outcomes") or {}).get("success")
        wanted = set(success) if isinstance(success, list) else {success}
        k = n = 0
        cursor = None
        while True:
            page = lab.get(f"/runs/{quote(run, safe='')}/rows?limit=200" + (f"&cursor={quote(cursor, safe='')}" if cursor else ""))
            if not page.ok or not isinstance(page.body, dict):
                return None
            items = page.body.get("items") or []
            n += len(items)
            k += sum(1 for row in items if isinstance(row, dict) and row.get("outcome") in wanted)
            cursor = page.body.get("next_cursor")
            if not isinstance(cursor, str) or not items:
                return k, n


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


def _stays(folder: Path, installed: bool | None = None) -> str:
    """How a demo that stays ends: where it is, that it is the person's to delete, and the next
    commands, each as it is typed."""
    import shlex

    from poisson_labs import _tools

    if installed is None:
        installed = not _tools.ephemeral()
    lines = ["", STAYS, f"  {'demo':<9} {folder}", ""]
    if not installed:
        lines += [INSTALL_FIRST, "", "    pip install poisson-labs", ""]
    lines += [SEE_IT, "", f"    cd {shlex.quote(str(folder))}", "    poisson up", "    poisson mcp install --for claude-code", "",
              OWN_AGENT, "", "    poisson init", ""]
    return "\n".join(lines) + "\n"


def _last_line(err: str) -> list[str]:
    """Git's last line, as a data line."""
    said = [line.strip() for line in err.splitlines() if line.strip()]
    return [f"  git       {said[-1]}"] if said else []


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


def _plan_sentences(plan: Mapping[str, Any], *, compare: bool) -> list[str]:
    from poisson_labs import mcp_plan

    return mcp_plan.plan_sentences(plan, default_compare=compare)
