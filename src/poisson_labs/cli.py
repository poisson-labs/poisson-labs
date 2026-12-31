"""The lab's front door: the `poisson` command.

Among its commands are `version`, `doctor`, `mcp` and `mcp install`. The last two are the MCP
server's: their words are matched whole here and everything after them is handed over as typed.
`up` and `down` start and stop the lab's local server; what they do is
`poisson_labs.server.command`'s. `poisson` typed alone, or with `--dir FOLDER`, opens the
terminal chat (`poisson_labs.chat`); the commands are listed in `poisson --help`, which
`poisson help` prints too.

- Commands and flags are whole words. Nothing is matched by prefix or by likeness.
- A word the command does not know gets one line and exit 2, the same for a typo and for a name
  a later version adds. Nothing that does not work yet is named anywhere.
- `version` and `poisson` alone load neither the MCP SDK nor poisson-graph. The chat is
  imported only when `poisson` alone is typed.
- `doctor` reads, and changes nothing. It starts `git version` and each installed tool's own
  `--version` command, and nothing else. When the local server's address file is there, it asks
  that loopback address whether the server answers. Nothing else here starts a program or opens
  a connection, but for `up` and `down`, and the three commands of `poisson_labs.cloud`.
- `login`, `logout` and `cloud` are that package's, and are commands only where `_cloud_is_open`
  says so. Everywhere else each is a word the command does not know.
- `prove`, `trace`, `tasks`, `break` and `graph` hand everything after the word to that tool's
  own script in this environment, unchanged. The lab's process is replaced, so the output, the
  terminal, the signals and the exit code are the tool's. Before it hands over, the lab loads
  nothing more, reads nothing but whether the script is there, and prints nothing.

Exit codes: 0 done; 1 answered, and something is wrong; 2 the command line is wrong; 3 an
unexpected failure; 130 stopped with Ctrl-C.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Mapping, Sequence
from typing import Any

from poisson_labs import __version__

# --- what it says ---------------------------------------------------------------------------------

HELP = """poisson [--help | -h] [--version]
poisson version [--json]
poisson doctor [--json] [--dir FOLDER]
poisson up [--port N] [--foreground]
poisson down
poisson init [--dir FOLDER]
poisson setup [--dir FOLDER]
poisson approve NAME [--cap AMOUNT]
poisson github setup
poisson github run
poisson open FILE
poisson look [--work FOLDER] [DIR]
poisson look --demo [--work FOLDER] [--no-open]
poisson demo [--work FOLDER] [--no-open]
poisson pin verify NAME [--path DIR]
poisson results preview NAME
poisson results format
poisson results write
poisson mcp [--dir FOLDER] [--setup FILE]
poisson mcp install --for claude-code | codex | cursor | generic
                    [--here NAME] [--repo NAME=FOLDER ...] [--accept] [--repair] [--skill] [--dir FOLDER]
poisson prove | trace | tasks | break | graph ...

  version       the versions.
  doctor        what is installed, and whether this folder is ready.
  up            starts the lab's local server on this machine.
  down          stops it.
  init          sets this repo up: proposes a poisson.toml, and writes it once you accept it.
  setup         shows what poisson.toml is behind this repo, and writes what you accept.
  approve       shows a plan by its name, and starts it only on a y you type.
  github setup  writes this repo's Poisson workflow file, once you have read it and typed y.
  github run    the Poisson workflow's one step, on your own runner. It runs nowhere else.
  open          opens a pull request check's result file on this machine.
  look          reads a repo through a copy and shows its map and a dry-run plan. It writes nothing there.
  demo          the keyless demo: a sample agent, one edit to it, and what the edit did, on
                recorded replies. Six steps, a minute or two, no key and $0.
  look --demo   the same as poisson demo.
  pin verify    runs a pinned test on your code and on the code before your change, and says
                whether it tells the two apart.
  results       preview NAME prints the result record of one comparison, baseline or run: what
                the lab would send for it if sending were on, built on this machine and sent
                nowhere. format prints what that record holds. write puts the record of each run
                of one Break hunt into a folder, each a file: poisson results --help says how.
  mcp           serves the lab's tools to a coding agent. A coding agent starts it.
  mcp install   adds the lab's tools to a coding agent for this repo: downstream, systems, verdict,
                where_runs_die, evidence, setup, plan, job, fix_check, pin and pins.

  poisson prove …      Prove's own commands (poisson-prove)
  poisson trace …      Trace's own commands (poisson-trace)
  poisson tasks …      Tasks's own commands (poisson-tasks)
  poisson break …      Break's own commands (poisson-break)
  poisson graph …      Graph's own commands (poisson-graph)

  --help, -h    after any command, that command's help.
  --version     the same as poisson version.

  poisson                                  open the chat
  poisson mcp install --for claude-code    add the lab's tools to your coding agent
  poisson doctor                           what is installed, and whether this folder is ready
  poisson version                          the versions
  poisson --help
"""

USAGE = {
    "version": "poisson version [--json]",
    "doctor": "poisson doctor [--json] [--dir FOLDER]",
    "up": "poisson up [--port N] [--foreground]",
    "down": "poisson down",
    "github": "poisson github setup | poisson github run",
    "open": "poisson open FILE",
    "pin": "poisson pin verify NAME [--path DIR]",
    "results": "poisson results preview NAME | poisson results format | poisson results write --hunt NAME --to FOLDER",
}
HELPS = {
    "version": f"""{USAGE["version"]}

Prints the version of poisson-labs.

  --json   one JSON document and nothing else: the versions of poisson-labs, poisson-graph,
           the mcp sdk, python, the four other tools and the demo. A package that is not
           installed is null.
""",
    "doctor": f"""{USAGE["doctor"]}

Says what is installed, and whether this folder is ready for the downstream tool.
It reads, and changes nothing, and goes nowhere beyond this machine. It exits 1 when a tool,
the demo or a package the lab needs is missing or does not work.

  --json         one JSON document and nothing else, holding the same facts.
  --dir FOLDER   the folder to work from, in place of the current folder.
""",
    "up": f"""{USAGE["up"]}

Starts the lab's local server on this machine, on the loopback address, and prints its address,
a link that opens it in your browser, and how to stop it. It opens no browser. Run in a folder
that holds a poisson.toml, it also makes that folder a system of the lab. Run again while the
server is up, it starts nothing and prints a new link.

  --port N       the port to listen on, in place of 7878.
  --foreground   serve in this terminal until Ctrl-C, in place of the background.
""",
    "github": f"""{USAGE["github"]}

The Poisson workflow's two commands. Each has its own help.
""",
    "github setup": """poisson github setup

Run in a system's folder of a git checkout. It asks five things, shows the workflow file it would
write as a diff, and writes .github/workflows/poisson.yml only on a y you type. It commits
nothing, makes no call and needs no server.
""",
    "github run": """poisson github run

The Poisson workflow's one step. It runs only inside a workflow run GitHub confirms, on your own
runner, and posts a commit status, a summary and a result file. Typed anywhere else it does
nothing.
""",
    "open": f"""{USAGE["open"]}

Opens a pull request check's result file (poisson-result.zip, from the workflow run's Artifacts)
in the lab's local server on this machine, and prints the link to its page. It starts the server
when it is down. Nothing is sent anywhere.
""",
    "pin": f"""{USAGE["pin"]}

Runs a pinned test, by its name, on your code and on the code before your change, and says
whether it tells the two apart. It exits 0 only when it does. It starts the lab's local server
when it is down.

  --path DIR   the folder of your repo the pin was copied to, in place of tests/poisson.
""",
    "results": f"""{USAGE["results"]}

A result record is what the lab would send for one comparison, baseline or run if sending
results were on. The lab's local server builds it on this machine and never sends it.

  preview NAME   prints that record for one result, by its name (a comparison's, the baseline's
                 or a run's), as one JSON document, exactly as the server builds it. It starts
                 the lab's local server when it is down. Nothing is sent.
  format         prints the record's format: every field, what it is and where it comes from, and
                 what is never in it. It needs no server. The server serves the same text at
                 /api/v1/results/format and, as a page, at /api/v1/results/format.html.
  write          writes the record of each run of one Break hunt into a folder, one file each, as
                 the server builds it. Run it in the system's folder. Nothing is sent.
    --hunt NAME    the hunt, by the name Break gave it
    --to FOLDER    the folder, made if it is not there. A file that is there and holds something
                   else is left, and then nothing is written.
""",
    "down": f"""{USAGE["down"]}

Stops the lab's local server. A run in progress is stopped as Ctrl-C would stop it, and what
had finished is kept. Plans, runs and every system's files are left as they are.
""",
}

COMMANDS = "approve, break, demo, doctor, down, github, graph, init, look, mcp, open, pin, prove, results, setup, tasks, trace, up, version"
#: A tool's word, and the tool's own script it stands for.
TOOL_WORDS = {"prove": "poisson-prove", "trace": "poisson-trace", "tasks": "poisson-tasks",
              "break": "poisson-break", "graph": "poisson-graph"}  # fmt: skip
OPTIONS = "--help, -h, --version"
#: The commands of `poisson_labs.cloud`, and what the help says of them in a version that names them.
CLOUD_WORDS = ("login", "logout", "cloud")
CLOUD_HELP = """
  login         signs you in to Poisson Cloud. You approve it in your browser.
  logout        signs you out, and removes the sign-in from this machine.
  cloud         says whether you are signed in, and what an admin needs to add this folder's system.
"""
#: `poisson production …` is not a command of this version and is not listed. Whatever follows
#: the word, it answers the line the server's production paths give (`server._production.NOT_YET`).
PRODUCTION_NOT_YET = "Reading production traces is not available yet."
#: Set in a team container's `lab` container, to the team's name.
TEAM_VARIABLE = "POISSON_TEAM"
NEVER_SIGNED_IN = "The team container is never signed in to Poisson Cloud."
UNEXPECTED = "poisson: stopped on a failure it did not expect.\n"
CANNOT_START = (
    "poisson: this command could not be started. run poisson doctor to see what is missing.\n"
)

#: A word typed is repeated only when it is 1 to 32 lowercase letters, digits or hyphens.
_SHOWN = re.compile(r"[a-z0-9-]{1,32}")
_SHOWN_OPTION = re.compile(r"(?=.{1,32}$)-{1,2}[a-z0-9][a-z0-9-]*")


class _WrongLine(Exception):
    """The command line is wrong: exit 2. The message is the one line said."""


def _say(text: str) -> None:
    """Write a result to standard output. Where a character cannot be shown, it is replaced
    and the rest is still said."""
    try:
        sys.stdout.write(text)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        sys.stdout.write(text.encode(encoding, "replace").decode(encoding))


# --- the command line -----------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    """The `poisson` command. Called with no argument it reads the command line, as the console
    script and `python -m poisson_labs` call it. Returns the exit code."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in TOOL_WORDS:
        return _through(args[0], args[1:])
    # The MCP server's two commands parse their own flags, print their own help and give their
    # own exit codes. `poisson mcp` stops on Ctrl-C through its own handler, so nothing here
    # wraps either call. Each module is imported only when its command is typed.
    if args[:2] == ["mcp", "install"]:
        try:
            from poisson_labs import mcp_install
        except ImportError:
            sys.stderr.write(CANNOT_START)
            return 3
        return mcp_install.main(args[2:])
    if args[:1] == ["mcp"]:
        try:
            from poisson_labs import mcp_server
        except ImportError:
            sys.stderr.write(CANNOT_START)
            return 3
        return mcp_server.main(args[1:])
    try:
        code = _own(args)
        sys.stdout.flush()
        return code
    except _WrongLine as wrong:
        sys.stderr.write(f"{wrong}\n")
        return 2
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        # The reader went away (`poisson doctor | head -1`). There is nobody left to tell.
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError, AttributeError):
            pass
        return 0
    except Exception:  # noqa: BLE001 - one fixed line, and nothing from the machine
        try:
            sys.stderr.write(UNEXPECTED)
        except (OSError, ValueError):
            pass
        return 3


def _cloud_is_open() -> bool:
    """Whether `login`, `logout` and `cloud` are commands here: this version names them, an address
    is set, or a sign-in is kept, which `logout` must be able to end."""
    from poisson_labs import _released

    if _released.CLOUD or os.environ.get("POISSON_CLOUD_ADDRESS"):
        return True
    from poisson_labs.cloud import _keep

    return _keep.kept()


def _help() -> str:
    from poisson_labs import _released

    return HELP + (CLOUD_HELP if _released.CLOUD else "")


def _own(args: list[str]) -> int:
    """Everything that is not the MCP server's."""
    if not args:
        return _chat(None)
    word, rest = args[0], args[1:]
    if word == "login" and os.environ.get(TEAM_VARIABLE):
        # Inside a team container `login` is refused, whatever follows the word. Nothing is
        # read, asked or stored.
        raise _WrongLine(NEVER_SIGNED_IN)
    if word in CLOUD_WORDS and _cloud_is_open():
        if os.environ.get(TEAM_VARIABLE):
            raise _WrongLine(NEVER_SIGNED_IN)
        from poisson_labs.cloud import _commands
        from poisson_labs.server import client as lab_client

        _commands.find_server = lab_client.find
        try:
            return _commands.main(word, rest, _say)
        except _commands.WrongLine as wrong:
            raise _WrongLine(str(wrong)) from None
    wants_help = any(one in ("--help", "-h") for one in args)
    if word in ("--help", "-h", "--version", "help"):
        if wants_help:
            _say(_help())
            return 0
        if rest:
            raise _WrongLine(
                f"poisson {word}: an argument was given that it does not take. usage: poisson {word}"
            )
        if word == "help":  # what `poisson --help` prints, and never the chat
            _say(_help())
            return 0
        return _version(False)
    if word == "--dir" or word.startswith("--dir="):
        if wants_help:
            _say(_help())
            return 0
        return _chat(_alone_dir(args))
    if word in ("version", "doctor"):
        if wants_help:
            _say(HELPS[word])
            return 0
        asked = _flags(word, rest)
        if word == "version":
            return _version("--json" in asked)
        return _doctor("--json" in asked, asked.get("--dir"))
    if word in ("init", "setup", "approve"):
        # The three setup commands.
        from poisson_labs import setup_cli

        try:
            return setup_cli.main(word, rest)
        except setup_cli.WrongLine as wrong:
            raise _WrongLine(str(wrong)) from None
    if word == "github":
        if wants_help:
            _say(HELPS[f"github {rest[0]}"] if rest and rest[0] in ("setup", "run") else HELPS[word])
            return 0
        if not rest or rest[0] not in ("setup", "run"):
            raise _WrongLine(f"poisson github: setup or run. usage: {USAGE['github']}")
        from poisson_labs import github

        return github.main(rest[0], rest[1:])
    if word == "open":
        if wants_help:
            _say(HELPS[word])
            return 0
        from poisson_labs.github import _open

        return _open.main(rest)
    if word == "demo":
        # The keyless demo: `poisson look --demo` under a word of its own, with a help of its own.
        from poisson_labs import look

        if wants_help:
            sys.stdout.write(look.DEMO_HELP)
            return 0
        return look.main(["--demo", *rest], called="demo")
    if word == "look":
        # The look parses its own flags and prints its own help. It ends through its own
        # `finally`, whatever stops it.
        from poisson_labs import look

        return look.main(rest)
    if word in ("up", "down"):
        if wants_help:
            _say(HELPS[word])
            return 0
        port, foreground = _server_flags(word, rest)
        from poisson_labs.server import command

        return command.up(port, foreground) if word == "up" else command.down()
    if word == "results":
        if wants_help:
            _say(HELPS[word])
            return 0
        from poisson_labs import result_cli

        try:
            return result_cli.main(rest)
        except result_cli.WrongLine as wrong:
            raise _WrongLine(str(wrong)) from None
    if word in ("pin", "production"):
        # `poisson pin verify` and `poisson production …`. A version that does not read
        # production traces answers the one line for the second, whatever follows the word.
        from poisson_labs import pin_cli

        if word == "pin" and wants_help:
            _say(HELPS[word])
            return 0
        if word == "production" and not pin_cli.production_available():
            raise _WrongLine(PRODUCTION_NOT_YET)

        try:
            return pin_cli.main(word, rest)
        except pin_cli.WrongLine as wrong:
            raise _WrongLine(str(wrong)) from None
    if word.startswith("-"):
        if _SHOWN_OPTION.fullmatch(word):
            raise _WrongLine(f'poisson: no option "{word}" here. the options are: {OPTIONS}')
        raise _WrongLine(f"poisson: no such option. the options are: {OPTIONS}")
    if _SHOWN.fullmatch(word):
        raise _WrongLine(f'poisson: no command "{word}" in this version. the commands are: {COMMANDS}')
    raise _WrongLine(f"poisson: no such command. the commands are: {COMMANDS}")


def _flags(command: str, rest: Sequence[str]) -> dict[str, str]:
    """The flags of `version` or `doctor` as typed: `--json`, and for `doctor` `--dir FOLDER`
    or `--dir=FOLDER`, once."""

    def wrong(what: str) -> _WrongLine:
        return _WrongLine(f"poisson {command}: {what}. usage: {USAGE[command]}")

    found: dict[str, str] = {}
    words = list(rest)
    while words:
        name, equals, value = words.pop(0).partition("=")
        if name == "--json":
            if equals:
                raise wrong("--json takes no value")
            found[name] = ""
            continue
        if name != "--dir" or command != "doctor":
            raise wrong(f"an argument was given that poisson {command} does not take")
        if name in found:
            raise wrong("--dir was given twice")
        if not equals:
            if not words:
                raise wrong("--dir needs a value")
            value = words.pop(0)
        if not value:
            raise wrong("--dir needs a value")
        found[name] = value
    return found


def _server_flags(command: str, rest: Sequence[str]) -> tuple[int | None, bool]:
    """The flags of `up` as typed: `--port N` or `--port=N`, once, and `--foreground`. `down`
    takes nothing."""

    def wrong(what: str) -> _WrongLine:
        return _WrongLine(f"poisson {command}: {what}. usage: {USAGE[command]}")

    port: int | None = None
    foreground = False
    words = list(rest)
    while words:
        name, equals, value = words.pop(0).partition("=")
        if command == "up" and name == "--foreground":
            if equals:
                raise wrong("--foreground takes no value")
            foreground = True
            continue
        if command != "up" or name != "--port":
            raise wrong(f"an argument was given that poisson {command} does not take")
        if port is not None:
            raise wrong("--port was given twice")
        if not equals:
            if not words:
                raise wrong("--port needs a value")
            value = words.pop(0)
        if not (value.isascii() and value.isdigit()) or not 1 <= int(value) <= 65535:
            raise wrong("--port is a whole number from 1 to 65535")
        port = int(value)
    return port, foreground


# --- poisson alone, and version -------------------------------------------------------------------


ALONE_USAGE = "poisson [--dir FOLDER]"


def _alone_dir(args: Sequence[str]) -> str:
    """The folder of `poisson --dir FOLDER` or `poisson --dir=FOLDER`: the one flag `poisson`
    alone takes, once, with nothing after it."""

    def wrong(what: str) -> _WrongLine:
        return _WrongLine(f"poisson: {what}. usage: {ALONE_USAGE}")

    words = list(args)
    _, equals, value = words.pop(0).partition("=")
    if not equals:
        if not words:
            raise wrong("--dir needs a value")
        value = words.pop(0)
    if not value:
        raise wrong("--dir needs a value")
    if words:
        if words[0] == "--dir" or words[0].startswith("--dir="):
            raise wrong("--dir was given twice")
        raise wrong("an argument was given that poisson alone does not take")
    return value


def _chat(folder: str | None) -> int:
    """`poisson` typed alone: the terminal chat, acting in the folder it was typed in, or
    in the one `--dir` names."""
    start = os.getcwd() if folder is None else os.path.abspath(folder)
    if not os.path.isdir(start):
        raise _WrongLine("poisson: the folder given by --dir is not a folder that exists.")
    from poisson_labs import chat

    return chat.main(start)


def _installed(distribution: str) -> str | None:
    """A package's version from its installed metadata, or `None`. The package is not imported."""
    from importlib import metadata

    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def _version(as_json: bool) -> int:
    if not as_json:
        _say(f"poisson-labs {__version__}\n")
        return 0
    import json
    import platform

    document = {
        "schema": "poisson.cli.version/1",
        "poisson_labs": __version__,
        "poisson_graph": _installed("poisson-graph"),
        "mcp": _installed("mcp"),
        "python": platform.python_version(),
        "poisson_prove": _installed("poisson-prove"),
        "poisson_trace": _installed("poisson-trace"),
        "poisson_tasks": _installed("poisson-tasks"),
        "poisson_break": _installed("poisson-break"),
        "poisson_labs_demo": _installed("poisson-labs-demo"),
    }
    _say(json.dumps(document) + "\n")
    return 0


# --- a tool's word --------------------------------------------------------------------------------


#: Break's commands that run the agent and keep the runs, and what Break reads the version from.
HUNT_VERBS = ("hunt", "confirm", "recheck", "rate")
VERSION_VARIABLE = "POISSON_AGENT_VERSION"


def _hand_version(rest: Sequence[str]) -> None:
    """Before Break runs the agent, in a folder that holds both setup files: put the folder's agent
    version in the environment Break starts in, for Break to write on each run it makes. With none
    to hand over, one line on stderr says why. The hunt goes on whatever happens here."""
    # Each of Break's options that may stand before its verb is a word by itself.
    verb = next((word for word in rest if not word.startswith("-")), None)
    # With any of these three it prints and runs nothing.
    if verb not in HUNT_VERBS or any(word in rest for word in ("-h", "--help", "--version")):
        return
    if not all(os.path.isfile(name) for name in (SETUP_NAME, "break.toml")):
        return
    os.environ.pop(VERSION_VARIABLE, None)
    try:
        from pathlib import Path

        from poisson_labs.server import _versions

        digest, line = _versions.for_hunt(Path.cwd(), rest)
    except Exception:  # noqa: BLE001 - trouble of the lab's own is no reason to stop a hunt
        digest, line = None, "This hunt's runs will have no agent version."
    if digest is not None:
        os.environ[VERSION_VARIABLE] = digest
        return
    try:
        sys.stderr.write(f"{line}\n")
    except (OSError, ValueError):
        pass


def _through(word: str, rest: Sequence[str]) -> int:
    """`poisson prove ARGS…` is `poisson-prove ARGS…`: this process is replaced by the tool's own
    script from this environment's script folder, never one found on PATH, with every word
    after the tool's word as typed. When the tool cannot be run, one line says why and what
    installs it, in the form of the installer that made this environment."""
    import sysconfig

    name = TOOL_WORDS[word]
    script = os.path.join(sysconfig.get_path("scripts"), name)
    there = os.path.lexists(script)
    if there:
        if word == "break":
            _hand_version(rest)
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except (OSError, ValueError):
            pass
        try:
            os.execv(script, [script, *rest])  # noqa: S606 - an argument list, and no shell
        except (OSError, ValueError):
            pass
    try:
        from poisson_labs import _tools

        lab, commands = _tools.lab_requirements(), _tools.Commands()
        floor, found = lab.floors.get(name), _tools.installed(name)
        if there:
            pin = f'"{name}=={found}"' if found is not None and _tools.version_key(found) is not None else (
                f'"{name}>={floor}"' if floor else name)  # fmt: skip
            line = f"poisson: {word} could not be started. run: " + commands.one("--force-reinstall " + pin, reinstall=True)
        elif name in lab.marked and sys.version_info >= (3, 14):
            import platform

            line = (f"poisson: {word} needs Python 3.11 to 3.13, and this is {platform.python_version()}. run: "
                    + commands.lab(python=True))  # fmt: skip
        else:
            line = f"poisson: {word} is not installed here. run: " + commands.one(f'"{name}>={floor}"' if floor else name)
    except Exception:  # noqa: BLE001 - one fixed line, and nothing from the machine
        line = f"poisson: {word} could not be started. run poisson doctor to see what is missing."
    sys.stderr.write(line + "\n")
    return 1


# --- doctor ---------------------------------------------------------------------------------------

SETUP_NAME = "poisson.toml"
RECORD = (".poisson", "lab", "registration.json")
RUNS = (".poisson", "upstream", "layer.json")
#: A coding agent's word and its config under the top of the checkout.
AGENTS = {
    "claude-code": (".mcp.json",),
    "cursor": (".cursor", "mcp.json"),
    "codex": (".codex", "config.toml"),
}

GIT_OLD = (
    "questions about files and parts by name work; uncommitted changes and pull requests need "
    "git 2.24 or later"
)
GIT_NO_PARTIAL = "a partial clone is not read on this git"
SDK_NEEDED = "poisson-labs needs version 2"
OTHER_FIRST = "another package's poisson comes first, so typing poisson may not run this one"
CHANGED = "poisson.toml has changed since · poisson mcp install --accept"
READY = 'ready  ask your coding agent: "what\'s downstream of the file I just changed?"'
#: The next step, by what is in the way. The first that applies is the one said.
NEXT = {
    "graph": "poisson-graph with its downstream package is needed. run: {graph}",
    "sdk": "the mcp sdk at version 2 is needed. run: {sdk}",
    # The line names both ways on: the demo, which needs no setup, and setting this repo up.
    "not_found": (
        "no poisson.toml here. run poisson demo to see the lab on a recorded demo, or poisson init to set this repo up. "
        'the README\'s section "What it reads, and what it never does" says what it is'
    ),
    "unreadable": "poisson.toml could not be read as TOML. put it right, then run poisson doctor again",
    "no_name": "poisson.toml has no [system].name. add one, then run poisson doctor again",
    "refused": "poisson.toml cannot be loaded for a run: {problem} put it right, then run poisson doctor again",
    "does_not_run": "{does_not_run} put it right, then run poisson doctor again",
    "elsewhere": (
        "another folder is already a system under this poisson.toml's [system] name, so nothing is read or planned "
        "from here. give this folder's poisson.toml a [system] name of its own and run poisson up in it, or work in "
        "the folder that is registered"
    ),
    "damaged": "the record of this checkout could not be read. run: poisson mcp install --accept",
    "newer": "the record of this checkout was written by a newer poisson-labs. run: {lab}",
    "lab": "poisson-labs could not be read. run: {lab_again}",
    "agent": "{file} could not be read. put it right, then run poisson doctor again",
    # The two things a run needs that are not in the repo.
    "capture": "the package that records this agent's steps is not installed. run: {capture}",
    "capture_unknown": (
        "no installed package provides {names}, which [capture] instrument in poisson.toml names. install the one that "
        "does, then run poisson doctor again"
    ),
    "key": "the key {name} was not found. set it in your shell or in this folder's .env, then run poisson doctor again",
}


def _run_setup(table: Any) -> bool:
    """Whether a setup file is one a run reads: it says so with its `schema`, or holds an
    `[entry]`. A file that only declares what depends on what, for the downstream tool, is not:
    no run is planned from it, and the loader's rules are not its rules."""
    if not isinstance(table, dict):
        return False
    schema = table.get("schema")
    return (isinstance(schema, str) and schema.startswith("poisson.setup/")) or isinstance(table.get("entry"), dict)


def _run_refusal(data: bytes, name: str, folder: str) -> dict[str, Any] | None:
    """The first thing the setup check says is wrong with a run's setup file, `{line, sentence}`,
    or `None` when a run can load it: the check the server makes before it accepts a file, which
    holds the text to the loader a run uses. It reads the text alone, starts no program, and
    its sentences hold no value of the file's. A check that cannot be made refuses nothing."""
    try:
        from pathlib import Path

        from poisson_labs.server import _setup as setups

        found = setups.Setup(data).checked(name, folder=Path(folder))
    except Exception:  # noqa: BLE001 - doctor still answers without the check
        return None
    for one in found:
        line, sentence = one.get("line"), one.get("sentence")
        if isinstance(sentence, str) and sentence:
            return {"line": line if isinstance(line, int) and not isinstance(line, bool) else None, "sentence": sentence}
    return None


def _does_not_run(data: bytes, folder: str) -> str | None:
    """What a plan says of a setup file that passes the check and that no run can use, or `None`. A
    look that cannot be made says nothing."""
    try:
        from pathlib import Path

        from poisson_labs.server import _stands as stands

        return stands.held_back(Path(folder), data)
    except Exception:  # noqa: BLE001 - doctor still answers without the look
        return None


def _run_lacks(whole: Mapping[str, Any], system: str, folder: str, server: Mapping[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """What a run of this folder needs and does not find on this machine: the instrumentors with no
    package, as a plan gives them (`{names, next}`), and the names of the keys. A plan is held back
    for the same two. Each is looked for by itself: a look that cannot be made finds nothing
    missing, and takes nothing from what the other found."""
    try:
        from poisson_labs.server import _runs as runs

        capture = runs.capture_missing(whole)
    except Exception:  # noqa: BLE001 - doctor still answers without the look
        capture = None
    try:
        lacking = _keys_lacking(folder)
    except Exception:  # noqa: BLE001 - doctor still answers without the look
        return capture, []
    if lacking and server.get("state") == "running":
        found = _keys_the_server_finds(system)
        lacking = [name for name in lacking if name not in found]
    return capture, lacking


def _keys_lacking(folder: str) -> list[str]:
    """The keys a live run of this folder needs that this shell finds nowhere, by name. A demo
    folder's recorded replies need none. Where a key is gets looked at and never its value."""
    from pathlib import Path

    from poisson_labs import demo
    from poisson_labs.chat import _keys as keys
    from poisson_labs.server import _runs as runs

    if demo.of(Path(folder)) is not None:
        return []
    harness, _ = runs.load_harness(Path(folder))
    return [name for name in runs.live_keys(harness) if keys.where(name, folder, os.environ) is None] if harness is not None else []


def _keys_the_server_finds(system: str) -> set[str]:
    """The keys a run of this system needs that the running server finds, by name: a run is given
    the server's. None when it does not answer, so what this shell did not find stays not found."""
    try:
        from urllib.parse import quote

        from poisson_labs.server import client

        lab = client.find("cli")
        told = lab.get(f"/keys?system={quote(system, safe='')}", timeout=5.0) if lab is not None else None
        return {str(one["name"]) for one in told.body["keys"] if one["found"] is True} if told is not None and told.ok else set()
    except Exception:  # noqa: BLE001 - whatever stops the answer, the server has said nothing
        return set()


def _elsewhere(name: str, folder: str) -> bool:
    """Whether the lab on this machine holds a system of this name in another folder, as for a
    second clone of a folder that is already a system. Read from the lab's own record."""
    try:
        from poisson_labs import mcp_read

        return mcp_read.registered_elsewhere(name, folder)
    except Exception:  # noqa: BLE001 - doctor still answers without the lab's record
        return False


def _git() -> str | None:
    """git's version, from the one program `doctor` starts, or `None` when there is no git. It
    is started as every git of the lab's is: with enough to be found and to print one line, and
    nothing else of the environment `poisson` was run in, so no key in the shell reaches it."""
    from poisson_labs import _git as gits

    return gits.version()


def _server() -> dict[str, Any]:
    """The local server's state: read from its address file, and asked of the loopback
    address that file names. Nothing is started and nothing is written."""
    try:
        from poisson_labs.server import _probe

        return _probe.state()
    except Exception:  # noqa: BLE001 - doctor still answers when the server's state cannot be asked
        return {"state": "stopped", "address": None, "started_at": None, "contract": None, "version": None}


def _server_line(found: Mapping[str, Any]) -> str:
    try:
        from poisson_labs.server import _probe

        return _probe.line(dict(found))
    except Exception:  # noqa: BLE001
        return "stopped · poisson up"


def _older(version: str, than: tuple[int, int]) -> bool:
    return tuple(int(part) for part in version.split(".")[:2]) < than


def _top(start: str) -> str | None:
    """The top of the checkout: the nearest folder at or above `start` holding a `.git` entry."""
    at = start
    while not os.path.lexists(os.path.join(at, ".git")):
        above = os.path.dirname(at)
        if above == at:
            return None
        at = above
    return at


def _find_setup(start: str) -> str | None:
    """`poisson.toml` here, or the nearest one above up to the top of the checkout; in no
    checkout, only here. This is the downstream layer's rule, kept for when that layer cannot be
    imported."""
    top = _top(start)
    at = start
    while True:
        candidate = os.path.join(at, SETUP_NAME)
        if os.path.isfile(candidate):
            return candidate
        if top is None or at == top:
            return None
        at = os.path.dirname(at)


def _read_record(setup: str) -> Mapping[str, Any] | str | None:
    """The lab's record beside a setup file, read from the file itself: its fields, `None`
    when there is none, or `damaged` or `newer` for one that cannot be read. This is for when
    the downstream layer cannot be imported."""
    import json
    from datetime import datetime, timedelta

    try:
        with open(os.path.join(os.path.dirname(setup), *RECORD), "rb") as handle:
            data = handle.read()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        return "damaged"
    try:
        held = json.loads(data.decode("utf-8"))
        major = int(re.fullmatch(r"poisson\.lab\.registration/(0|[1-9][0-9]{0,8})", held["schema"]).group(1))  # type: ignore[union-attr]
        if major > 1:
            return "newer"
        here, repos = held["here"], held["repos"]
        digest, accepted = held["setup_sha256"], held["accepted_at"]
        at = None if accepted is None else datetime.fromisoformat(accepted)
        well_formed = (
            major == 1
            and (here is None or isinstance(here, str))
            and isinstance(repos, dict)
            and all(isinstance(where, str) for where in repos.values())
            and (digest is None or isinstance(digest, str))
            and (at is None or at.utcoffset() == timedelta(0))
        )
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return "damaged"
    if not well_formed:
        return "damaged"
    return {"here": here, "repos": repos, "setup_sha256": digest, "accepted_at": at}


def _record(setup: str, f7: Any) -> Mapping[str, Any] | str | None:
    """The lab's record, through the downstream layer when it can be imported."""
    if f7 is None:
        return _read_record(setup)
    read = f7.read_registration(setup)
    if read is None:
        return None
    if not hasattr(read, "accepted_at"):  # a `Refused`
        return "newer" if getattr(read, "reason", None) == "newer_format" else "damaged"
    return {
        "here": read.here,
        "repos": dict(read.repos),
        "setup_sha256": read.setup_sha256,
        "accepted_at": read.accepted_at,
    }


def _agent(top: str, client: str) -> bool | None:
    """Whether a coding agent's config in this project holds a `poisson` server, or `None`
    when the file is there and cannot be read."""
    import json
    import tomllib

    path = os.path.join(top, *AGENTS[client])
    if not os.path.lexists(path):
        return False
    try:
        with open(path, "rb") as handle:
            data = handle.read()
        if client == "codex":
            servers = tomllib.loads(data.decode("utf-8")).get("mcp_servers", {})
        else:
            servers = json.loads(data.decode("utf-8-sig")).get("mcpServers", {})
    except (OSError, ValueError, AttributeError, RecursionError):
        return None
    return "poisson" in servers if isinstance(servers, dict) else None


def _other_poisson_first() -> bool:
    """Whether the first `poisson` on PATH is not the script in this Python environment's own
    script folder. With no `poisson` on PATH at all, it is not."""
    import shutil
    import sysconfig

    first = shutil.which("poisson")
    if first is None:
        return False
    try:
        return not os.path.samefile(first, os.path.join(sysconfig.get_path("scripts"), "poisson"))
    except OSError:
        return True


def _facts(start: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Everything `doctor` reports about what is installed and about the folder `start`: the
    document of `--json`, and what the screen says beside it."""
    import hashlib
    import platform
    import tomllib
    from datetime import UTC, datetime

    from poisson_labs import _tools

    graph, sdk = _installed("poisson-graph"), _installed("mcp")
    try:
        import poisson_graph.downstream  # noqa: F401

        downstream = True
    except Exception:  # noqa: BLE001 - whatever stops the import, it cannot be imported
        downstream = False
    f7: Any = None
    try:
        from poisson_labs import downstream as f7
    except Exception:  # noqa: BLE001, S110 - doctor still answers without the downstream layer
        pass

    home = os.path.expanduser("~").rstrip(os.sep)
    if start == home:
        shown = "~"
    elif os.path.isabs(home) and start.startswith(home + os.sep):
        shown = "~" + start[len(home) :]
    else:
        shown = start

    if f7 is None:
        setup = _find_setup(start)
    else:
        found = f7.find_setup(project=start, setup=None)
        setup = None if found is None else os.fspath(found)

    state, system, above, data = "not_found", None, 0, None
    refusal, does_not_run, elsewhere = None, None, False
    capture: dict[str, Any] | None = None
    keys: list[str] = []
    server = _server()
    if setup is not None:
        below = os.path.relpath(start, os.path.dirname(setup))
        above = 0 if below == os.curdir else len(below.split(os.sep))
        state = "unreadable"
        try:
            with open(setup, "rb") as handle:
                data = handle.read()
            whole = tomllib.loads(data.decode("utf-8"))
            table = whole.get("system")
            state = "found"
            name = table.get("name") if isinstance(table, dict) else None
            if isinstance(name, str) and name.strip() and name.isprintable():
                system = name
        except (OSError, ValueError, RecursionError):
            pass
        if system is not None and data is not None:
            # A file a run reads is held to the loader a run uses: one it refuses fails to load
            # for every plan, so the folder is not ready with it.
            if _run_setup(whole):
                refusal = _run_refusal(data, system, os.path.dirname(setup))
                does_not_run = _does_not_run(data, os.path.dirname(setup)) if refusal is None else None
                state = "found" if refusal is None and does_not_run is None else "refused"
                if state == "found":
                    capture, keys = _run_lacks(whole, system, os.path.dirname(setup), server)
            elsewhere = _elsewhere(system, os.path.dirname(setup))

    record = None if setup is None else _record(setup, f7)
    held: Mapping[str, Any] = record if isinstance(record, Mapping) else {}
    # With no name recorded, the name `poisson mcp install` says this checkout has: the one the
    # downstream layer gives it from poisson.toml.
    unrecorded = None
    if setup is not None and f7 is not None and not isinstance(record, str) and held.get("here") is None:
        try:
            from poisson_labs import mcp_install

            named = mcp_install.checkout_name(setup, start, datetime.now(UTC))
            unrecorded = named[0] if named is not None and named[1] == "agent_repo" else None
        except Exception:  # noqa: BLE001, S110 - doctor still answers without it
            pass
    at = held.get("accepted_at")
    changed = None
    if at is not None:
        changed = data is None or hashlib.sha256(data).hexdigest() != held.get("setup_sha256")
    top = _top(start) or start
    agents = {client: _agent(top, client) for client in AGENTS}
    broken = [client for client, has in agents.items() if has is None]

    failed = (
        "graph" if graph is None or not downstream
        else "sdk" if sdk is None or sdk.split(".")[0] != "2"
        else None
    )  # fmt: skip
    lab, commands = _tools.lab_requirements(), _tools.Commands()
    tools = _tools.tools(lab, commands, start)
    demo = _tools.demo(lab, commands)
    # The first failure, in the order of the screen's lines: the two packages the downstream
    # tool needs, the lab's own requirements, Prove, Trace, Tasks, Break, the rest of Graph's
    # states, the demo. A tool that is newer than tested, or Tasks not set up, is not one.
    step = None
    if failed is None:
        if not lab.readable:
            failed = "lab"
        else:
            order = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "poisson-graph")
            step = next((tools[name].step for name in order if tools[name].failed), None) or demo.step
            failed = None if step is None else "installed"
    in_the_way = (
        failed
        or (state if state not in ("found", "refused") else None)
        or (None if system is not None else "no_name")
        or (None if state != "refused" else "refused" if does_not_run is None else "does_not_run")
        or ("elsewhere" if elsewhere else None)
        or (record if isinstance(record, str) else None)
        or ("agent" if broken else None)
        or (None if capture is None else "capture" if capture["next"] else "capture_unknown")
        or ("key" if keys else None)
    )
    document: dict[str, Any] = {
        "schema": "poisson.cli.doctor/1",
        "ready": in_the_way is None,
        "poisson_labs": __version__,
        "python": platform.python_version(),
        "poisson_graph": graph,
        "downstream": downstream,
        "mcp": sdk,
        "git": _git(),
        "server": server,
        "folder": shown,
        "poisson_toml": state,
        "system": system,
        "here": held.get("here"),
        "repos": [
            {"name": name, "folder_missing": not os.path.isdir(where)}
            for name, where in held.get("repos", {}).items()
        ],
        "accepted_at": None if at is None else at.astimezone(UTC).replace(tzinfo=None).isoformat() + "Z",
        "changed_since": changed,
        "recorded_runs": setup is not None and os.path.isfile(os.path.join(os.path.dirname(setup), *RUNS)),
        "coding_agents": {client: bool(has) for client, has in agents.items()},
        "other_poisson_first": _other_poisson_first(),
        "tools": {name: tools[name].entry() for name in _tools.TOOLS},
        "demo": demo.entry(),
        "installer": commands.made_by,
        # Each only where a run of this folder needs what is not here.
        **({"capture_missing": capture["names"]} if capture is not None else {}),
        **({"keys_missing": keys} if keys else {}),
    }
    screen = {
        "failed": failed is not None,
        "in_the_way": in_the_way,
        "above": above,
        "record": record,
        "unrecorded_name": unrecorded,
        "accepted_on": None if at is None else at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "broken_agents": broken,
        "refusal": refusal,
        "does_not_run": does_not_run,
        "elsewhere": elsewhere,
        "lab_unreadable": not lab.readable,
        "tools": {name: tools[name].value for name in _tools.TOOLS},
        "demo": demo.value,
        "step": step,
        "commands": {
            "graph": commands.one("--upgrade poisson-graph"),
            "sdk": commands.one('"mcp>=2.3,<3"'),
            "lab": commands.lab(),
            "lab_again": commands.lab(flags="--force-reinstall", reinstall=True),
            "capture": capture["next"] if capture is not None else None,
            "names": ", ".join(capture["names"]) if capture is not None else "",
            "name": keys[0] if keys else "",
        },
    }
    return document, screen


def _screen(doc: Mapping[str, Any], more: Mapping[str, Any]) -> str:
    """`doctor`'s screen: `label  value` lines, and the one next step last."""
    lines: list[str] = []

    def line(label: str, value: str) -> None:
        lines.append(f"{label:<18}{value}")

    line("poisson labs", doc["poisson_labs"] + (" · its requirements could not be read" if more["lab_unreadable"] else ""))
    line("python", doc["python"])
    if doc["poisson_graph"] is None:
        line("poisson-graph", "not installed")
    else:
        line("poisson-graph", f"{more['tools']['poisson-graph']}   downstream: {'yes' if doc['downstream'] else 'no'}")
    for name in ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break"):
        line(name, more["tools"][name])
    line("the demo", more["demo"])
    if doc["mcp"] is None or doc["mcp"].split(".")[0] != "2":
        line("mcp sdk", f"{doc['mcp'] or 'not installed'} · {SDK_NEEDED}")
    else:
        line("mcp sdk", doc["mcp"])
    git = doc["git"]
    if git is None or _older(git, (2, 24)):
        line("git", f"{git or 'not found'} · {GIT_OLD}")
    elif _older(git, (2, 44)):
        line("git", f"{git} · {GIT_NO_PARTIAL}")
    else:
        line("git", git)
    line("local server", _server_line(doc["server"]))
    if doc["other_poisson_first"]:
        line("poisson on PATH", OTHER_FIRST)
    lines.append("")

    line("this folder", doc["folder"])
    state, above = doc["poisson_toml"], more["above"]
    where = "found" if not above else f"found {above} folder{'' if above == 1 else 's'} above"
    if state == "not_found":
        line("poisson.toml", "not found here")
    elif state == "unreadable":
        line("poisson.toml", f"{where}, could not be read as TOML")
    elif doc["system"] is None:
        line("poisson.toml", f"{where} · no [system].name")
    elif more["does_not_run"] is not None:
        line("poisson.toml", f"{where} · system {doc['system']} · it does not run as it stands")
    elif state == "refused":
        line("poisson.toml", f"{where} · system {doc['system']} · a run cannot load it: {_problem(more['refusal'])}")
    else:
        line("poisson.toml", f"{where} · system {doc['system']}")
    if state != "not_found":
        # The record and the runs are kept beside the setup file; with none, there is no beside.
        if more["record"] == "damaged":
            line("this checkout", f"the record could not be read ({'/'.join(RECORD)})")
        elif more["record"] == "newer":
            line("this checkout", "the record was written by a newer poisson-labs")
        else:
            others = ", ".join(
                repo["name"] + (" (folder missing)" if repo["folder_missing"] else "")
                for repo in doc["repos"]
                if repo["name"] != doc["here"]
            )
            name = doc["here"] or (
                f"{more['unrecorded_name']} · the repo poisson.toml puts the agent in · poisson mcp install --here NAME records another"
                if more["unrecorded_name"] else "no repo name yet · poisson mcp install --here NAME")
            if more["elsewhere"]:
                name = f"not registered · another folder is already a system under this poisson.toml's [system] name · {name}"
            line("this checkout", name + (f" · other repos here: {others}" if others else ""))
        if isinstance(more["record"], str):
            line("accepted", "not known")
        elif more["accepted_on"] is None:
            line("accepted", "not yet · poisson mcp install")
        else:
            line("accepted", f"{more['accepted_on']} · {CHANGED if doc['changed_since'] else 'unchanged since'}")
        line("recorded runs", f"found ({'/'.join(RUNS)})" if doc["recorded_runs"] else "none yet")
    agents = []
    for client, has in doc["coding_agents"].items():
        file = "/".join(AGENTS[client])
        if client in more["broken_agents"]:
            agents.append(f"{client}: could not be read ({file})")
        else:
            # What was looked at is the agent's config in this folder, never the agent itself.
            agents.append(f"{client}: poisson added ({file})" if has else f"{client}: poisson not added here")
    line("coding agents", "   ".join(agents))
    lines.append("")

    if doc["ready"]:
        lines.append(READY)
    else:
        file = "/".join(AGENTS[more["broken_agents"][0]]) if more["broken_agents"] else ""
        if more["in_the_way"] == "installed":
            lines.append("not ready  " + more["step"])
        else:
            lines.append("not ready  " + NEXT[more["in_the_way"]].format(file=file, problem=_problem(more["refusal"]),
                                                                                         does_not_run=more["does_not_run"], **more["commands"]))
    return "\n".join(lines) + "\n"


def _problem(refusal: Mapping[str, Any] | None) -> str:
    """A refusal of the setup file as the screen says it: its line, then the check's sentence."""
    if refusal is None:
        return ""
    at = f"line {refusal['line']}: " if refusal.get("line") is not None else ""
    sentence = str(refusal["sentence"])
    return at + (sentence if sentence.endswith(".") else sentence + ".")


def _doctor(as_json: bool, folder: str | None) -> int:
    start = os.getcwd() if folder is None else os.path.abspath(folder)
    if not os.path.isdir(start):
        raise _WrongLine("poisson doctor: the folder given by --dir is not a folder that exists.")
    document, more = _facts(start)
    if as_json:
        import json

        _say(json.dumps(document) + "\n")
    else:
        _say(_screen(document, more))
    return 1 if more["failed"] else 0
