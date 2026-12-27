"""Every git the lab starts, started one way.

A checkout's `.git/config` and `.gitattributes` are not the lab's own: they can name a program
for git to run (a file system monitor, a diff driver, a text converter). So every git is given
a short environment that holds no key, and a read is told to start none of those programs.

- The environment is `PATH`, `HOME`, `LANG` and `LC_ALL` of the lab's own, the three variables
  that say where git's configuration is read from when they are set, and what the caller adds.
  Nothing else the lab was started with is handed on: no provider key, no token, no keys folder.
- `core.fsmonitor` is off for every command, and `diff`, `show` and `log` run no external diff
  program and no text converter.
- git never asks at the terminal, takes no optional lock, and never fetches: in a partial clone
  a read of something the clone does not hold fails, where git would otherwise fetch it from
  the remote by itself.
- git follows no replacement of an object: a commit is read as every other clone has it.
- The variables that point git at a repository other than the folder it is run in (`GIT_DIR`
  and the like) are not handed on, to git or to any other program the lab starts.
- `git version`, which reads no checkout, is given the four variables and nothing more.

Nothing here decides which commands a caller may run; each caller keeps its own list.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from typing import Any

GIT = "git"
#: What of the lab's own environment a git is started with, each only when set.
HANDED_ON = ("PATH", "HOME", "LANG", "LC_ALL")
#: Where git reads its configuration from, when the lab's own environment says: handed on so
#: that a lab told to read no user or system configuration starts a git that reads none.
CONFIGURATION = ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM")
#: Set for every git: no question at the terminal, no lock taken as a side effect of a read, and
#: nothing fetched to fill in what a partial clone does not hold (git 2.44 and later read it). And
#: an object is read as itself: a replacement (`git replace`) is kept on this machine alone, and
#: with it one commit would hold other files here than in every other clone.
ALWAYS = {"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"}
#: Where a repository is, when it is not the folder git is run in. A git, or a tool that starts
#: one, handed any of these reads another repository than the one it was started in.
ELSEWHERE = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
             "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX")
#: Before the command, for every git: no program is started to watch the working tree.
NO_MONITOR = ("-c", "core.fsmonitor=false")
#: After the command, for the three that can show a diff: no program a checkout names is run.
NO_DIFF_PROGRAMS = ("--no-ext-diff", "--no-textconv")
SHOWS_DIFFS = ("diff", "show", "log")
#: git's own options that take the next word as their value.
_TAKES_A_WORD = ("-c", "-C", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env")
_VERSION = re.compile(rb"git version (\d+(?:\.\d+)+)")


def environment(more: Mapping[str, str] | None = None, *, own: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment a git is started with: the short one, then `more`. `own` stands for the
    lab's own environment, `os.environ` when not given."""
    source = os.environ if own is None else own
    env = {name: source[name] for name in (*HANDED_ON, *CONFIGURATION) if name in source}
    env.update(ALWAYS)
    env.update(more or {})
    return env


def verb_at(args: Sequence[str]) -> int | None:
    """Where the command stands among git's arguments: the first word that is no option of
    git's own and no value of one."""
    skip = False
    for index, arg in enumerate(args):
        if skip:
            skip = False
        elif arg in _TAKES_A_WORD:
            skip = True
        elif not arg.startswith("-"):
            return index
    return None


def command(args: Sequence[str], *, program: str = GIT) -> list[str]:
    """The command line of one git: the program, the monitor switched off, the arguments, and
    after a command that can show a diff the two options that keep it from running a program."""
    words = [str(arg) for arg in args]
    at = verb_at(words)
    if at is not None and words[at] in SHOWS_DIFFS:
        words[at + 1:at + 1] = NO_DIFF_PROGRAMS
    return [program, *NO_MONITOR, *words]


def run(args: Sequence[str], *, cwd: str | os.PathLike[str] | None = None, timeout: float | None = None,
        more: Mapping[str, str] | None = None, program: str = GIT, **given: Any) -> subprocess.CompletedProcess[Any]:
    """Run one git to its end, with its output captured and nothing to read. What
    `subprocess.run` raises is the caller's to catch: `OSError` with no git to start, and
    `subprocess.SubprocessError` at the time limit."""
    given.setdefault("capture_output", True)
    if "input" not in given:
        given.setdefault("stdin", subprocess.DEVNULL)
    return subprocess.run(command(args, program=program), cwd=None if cwd is None else os.fspath(cwd),  # noqa: S603 - an argument list, and no shell
                          env=environment(more), timeout=timeout, check=False, **given)


def start(args: Sequence[str], *, cwd: str | os.PathLike[str] | None = None, more: Mapping[str, str] | None = None,
          program: str = GIT, **given: Any) -> subprocess.Popen[bytes]:
    """Start one git and give it back running, for a caller that reads its output as it comes
    or may have to end it."""
    given.setdefault("stdin", subprocess.DEVNULL)
    return subprocess.Popen(command(args, program=program), cwd=None if cwd is None else os.fspath(cwd),  # noqa: S603 - an argument list, and no shell
                            env=environment(more), **given)


def version() -> str | None:
    """git's version as `git version` prints it, or `None` when there is no git or it prints
    something else."""
    if shutil.which(GIT) is None:
        return None
    # It reads no checkout and no configuration, so it is given the four variables alone:
    # enough to be found and to print one line.
    bare = {name: os.environ[name] for name in HANDED_ON if name in os.environ}
    try:
        done = subprocess.run([GIT, "version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=10, env=bare, check=False)  # noqa: S603, S607
    except (OSError, subprocess.SubprocessError):
        return None
    said = _VERSION.match(done.stdout)
    return said.group(1).decode("ascii") if said and done.returncode == 0 else None
