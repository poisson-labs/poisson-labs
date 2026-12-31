"""`poisson mcp install`: writes the lab's MCP server into a coding agent's config for one
project, and keeps the lab's record of the checkout through the downstream layer.

- It writes only inside the project. Nothing in the home folder is written, and a config path
  that leads out of the project is refused.
- The entry's command is the plain word `poisson`, and no entry for a named client holds a path
  from this machine, a key or an `env` block, so the file can be committed and shared.
- A file that is already there is never overwritten silently: other servers are kept, an equal
  entry changes not one byte, a differing one is refused unless `--repair` is given, and a file
  that cannot be read is refused and none of it is shown.
- Codex's file is only ever appended to. The lab ships no TOML writer.
- Every write is a temporary file and one rename in the same folder. A new file's rename fails
  where a file has appeared since install looked, and that file is left as it is.
- It runs no program, commits nothing and adds nothing to an ignore list.

The downstream layer is reached only through the public names of `poisson_labs.downstream`.
"""

from __future__ import annotations

import ctypes
import errno
import hashlib
import json
import os
import shlex
import shutil
import stat
import sys
import sysconfig
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from poisson_labs import __version__
from poisson_labs import downstream as f7
from poisson_labs import setup_skill

SERVER = "poisson"
SETUP_NAME = "poisson.toml"

# --- the clients ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Client:
    """One coding agent: where its config sits under the project's top, how it is found on this
    machine, and the arguments its entry carries after the command."""

    word: str
    name: str
    file: tuple[str, ...]
    program: str
    home: str
    args: tuple[str, ...]
    toml: bool = False

    @property
    def shown(self) -> str:
        return "/".join(self.file)


CLIENTS: dict[str, Client] = {
    "claude-code": Client("claude-code", "Claude Code", (".mcp.json",), "claude", ".claude", ("mcp",)),
    # Cursor fills in the folder that holds `.cursor/mcp.json`.
    "cursor": Client(
        "cursor", "Cursor", (".cursor", "mcp.json"), "cursor", ".cursor",
        ("mcp", "--dir", "${workspaceFolder}"),
    ),  # fmt: skip
    # Codex starts a project's server in the session's folder, so its entry carries no folder.
    "codex": Client("codex", "Codex", (".codex", "config.toml"), "codex", ".codex", ("mcp",), toml=True),
}
GENERIC = "generic"
#: Where the downstream layer keeps the record of a checkout, beside its setup file.
RECORD_FOLDER = (".poisson", "lab")
FOR_WORDS = (*CLIENTS, GENERIC)

# --- what it says --------------------------------------------------------------------------------

LINE_2 = "    it can read results. it cannot start a run or spend."
LINE_3 = (
    "    answers go to your coding agent on this machine. "
    "what its model provider sees is that agent's own setting."
)
NO_SETUP = "    no poisson.toml found here. the downstream tool will say so until there is one."
NO_NAME = (
    "    this checkout has no repo name yet. "
    "add --here NAME to ask about files and uncommitted changes."
)
#: Recording the file accepts no run: a run waits for a person at `poisson approve`.
TOOK = (
    "    recorded poisson.toml as it stands, for the change map and poisson doctor. "
    "a run is accepted at poisson approve."
)
CHANGED = "    poisson.toml has changed since it was recorded. run poisson mcp install --accept."
UNCOMMITTED = "    {file} is new and uncommitted. commit it, or it counts as a change to this repo."
APPROVE = "    claude code will ask you to approve the server the first time."
TRUST = "    codex reads {file} only once you trust this project in codex."
TRY = '    try  ask {name}: "what\'s downstream of the file I just changed?"'
NOT_ON_PATH = (
    "    `poisson` is not on your PATH outside this environment, so your coding agent may not "
    "find it. install it where it can: uv tool install poisson-labs=={version}"
)
#: Said when `--accept` wrote a fresh record over one that could not be read.
REPLACED = (
    "    the old record of this checkout could not be read, and a new one was written. nothing "
    "of the old one is kept unless --here and --repo are given again."
)
#: Said beside the downstream layer's refusal of a record that cannot be read, before `--accept`
#: is given.
WOULD_REPLACE = (
    "    --accept writes a new record. nothing of the old one is kept unless --here and --repo "
    "are given again."
)

#: Said when the skill or the record of the checkout would not be inside the project.
LEADS_OUT = "{path} leads out of this project, so nothing was written."
#: Said when the only repo above the folder is the home folder, kept in git.
HOME_ABOVE = (
    "this folder is in no repo of its own, and the repo above it is your home folder, so nothing was written. "
    "run git init here, then run this again."
)

USAGE = (
    "poisson mcp install --for claude-code | codex | cursor | generic "
    "[--here NAME] [--repo NAME=FOLDER ...] [--accept] [--repair] [--skill] [--dir FOLDER]"
)
HELP = f"""{USAGE}

Adds the lab's tools to a coding agent for this repo, and records this checkout.
It writes only inside this repo.

The tools your coding agent can then call: downstream, systems, verdict, where_runs_die,
evidence, setup, plan, job, fix_check, pin and pins. None of them can start a run or spend.

  --for CLIENT        claude-code, codex or cursor: write that agent's config in this repo.
                      generic: print the command and the entry, and write no config.
                      May be left out when --here, --repo or --accept is given.
  --here NAME         the repo this checkout is, by the name poisson.toml gives it.
  --repo NAME=FOLDER  where another repo poisson.toml names is on this machine. May be repeated.
  --accept            record poisson.toml as it stands now, for the change map and poisson
                      doctor. a run is accepted at poisson approve.
  --repair            replace a "poisson" entry that differs from the one install writes,
                      or a setup skill that differs from the one install writes.
  --skill             also write the setup skill, which teaches your coding agent to write and
                      check poisson.toml, in the agent's project skill folder.
  --dir FOLDER        the folder to work from, in place of the current folder.
"""


class _WrongLine(Exception):
    """The command line is wrong: exit 2. The message is the one line said."""


class _Refusal(Exception):
    """Install refuses and changes nothing: exit 1. The message is what is said, and it holds
    nothing read from a file."""


# --- the command line -----------------------------------------------------------------------------


@dataclass
class _Asked:
    client: str | None = None
    here: str | None = None
    repos: dict[str, str] = field(default_factory=dict)
    accept: bool = False
    repair: bool = False
    skill: bool = False
    folder: str | None = None


def _parse(args: Sequence[str]) -> _Asked:
    asked = _Asked()
    seen: set[str] = set()
    rest = list(args)
    while rest:
        word = rest.pop(0)
        name, equals, value = word.partition("=")
        if name in ("--accept", "--repair", "--skill"):
            if equals:
                raise _WrongLine(f"{name} takes no value")
            setattr(asked, name[2:], True)
            continue
        if name not in ("--for", "--here", "--repo", "--dir"):
            raise _WrongLine("an argument was given that poisson mcp install does not take")
        if not equals:
            if not rest:
                raise _WrongLine(f"{name} needs a value")
            value = rest.pop(0)
        if not value:
            raise _WrongLine(f"{name} needs a value")
        if name == "--repo":
            repo, split, place = value.partition("=")
            if not split or not repo or not place:
                raise _WrongLine("--repo needs NAME=FOLDER")
            if repo in asked.repos:
                raise _WrongLine("--repo was given the same name twice")
            # Read against the current folder, which is where the command was typed.
            asked.repos[repo] = os.path.abspath(place)
            continue
        if name in seen:
            raise _WrongLine(f"{name} was given twice")
        seen.add(name)
        if name == "--for":
            if value not in FOR_WORDS:
                raise _WrongLine("--for takes one of: " + ", ".join(FOR_WORDS))
            asked.client = value
        elif name == "--here":
            asked.here = value
        else:
            asked.folder = value
    if asked.client is None and not (asked.here is not None or asked.repos or asked.accept):
        raise _WrongLine("--for is missing. give --for claude-code, codex, cursor or generic")
    if asked.skill and asked.client is None:
        raise _WrongLine("--skill needs --for: the skill is written for one coding agent")
    return asked


# --- where things are ----------------------------------------------------------------------------


def project_top(start: str) -> str:
    """The nearest folder at or above `start` that holds a `.git` entry (a folder, or a
    worktree's file); with none, `start` itself."""
    at = start
    while True:
        if os.path.lexists(os.path.join(at, ".git")):
            return at
        above = os.path.dirname(at)
        if above == at:
            return start
        at = above


def _is_home(folder: str) -> bool:
    """Whether a folder is the home folder of whoever runs this."""
    home = os.path.expanduser("~")
    try:
        return os.path.isabs(home) and os.path.samefile(folder, home)
    except OSError:
        return False


def _inside(top: str, path: str) -> bool:
    return path.startswith(top.rstrip(os.sep) + os.sep)


def _program_on_path(program: str, *, without: str | None = None) -> bool:
    """Whether a program that can be run is on PATH, with one folder left out. Nothing is run."""
    folders = [one for one in os.environ.get("PATH", "").split(os.pathsep) if one]
    if without is not None:
        left_out = os.path.realpath(without)
        folders = [one for one in folders if os.path.realpath(one) != left_out]
    if not folders:
        return False
    return shutil.which(program, path=os.pathsep.join(folders)) is not None


def client_is_here(client: Client) -> bool:
    """Whether the coding agent is on this machine: its program is on PATH, or its folder is in
    the home folder. The home folder is read and never written."""
    if _program_on_path(client.program):
        return True
    home = os.path.expanduser("~")
    return os.path.isabs(home) and os.path.isdir(os.path.join(home, client.home))


def poisson_is_found_elsewhere() -> bool:
    """Whether a `poisson` that can be run is on PATH once this environment's own script folder
    is taken off it: what a coding agent started outside this environment would find."""
    return _program_on_path(SERVER, without=sysconfig.get_path("scripts"))


# --- the entry -----------------------------------------------------------------------------------


def entry_for(args: Sequence[str]) -> dict[str, Any]:
    """The `poisson` entry: the command first, then its arguments. No path, key or `env`."""
    return {"command": SERVER, "args": list(args)}


def _toml_text(value: str) -> str:
    """A text as a TOML basic string."""
    out = ['"']
    for char in value:
        if char == '"':
            out.append('\\"')
        elif char == "\\":
            out.append("\\\\")
        elif ord(char) < 0x20 or ord(char) == 0x7F:
            out.append(f"\\u{ord(char):04x}")
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


def codex_table(entry: Mapping[str, Any]) -> str:
    """Codex's table for the entry, as text: three lines, each ended."""
    args = ", ".join(_toml_text(arg) for arg in entry["args"])
    return f"[mcp_servers.{SERVER}]\ncommand = {_toml_text(entry['command'])}\nargs = [{args}]\n"


def json_snippet(entry: Mapping[str, Any]) -> str:
    return json.dumps({"mcpServers": {SERVER: entry}}, indent=2)


# --- a client's file: what to do with it ---------------------------------------------------------


@dataclass
class _Plan:
    """What install will do with a client's file. `text` is the whole new file, or `None` when
    not one byte is to change."""

    did: str  # "created", "added", "repaired" or "already"
    path: str
    text: bytes | None = None
    mode: int | None = None


def _not_readable(client: Client, what: str) -> _Refusal:
    return _Refusal(
        f"{client.shown} {what}, so it was left as it is. nothing was changed. "
        "fix it by hand, then run this again."
    )


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    made: dict[str, Any] = {}
    for key, value in pairs:
        if key in made:
            raise ValueError("a key is written twice")
        made[key] = value
    return made


def _no_constants(word: str) -> Any:
    raise ValueError("not a JSON number")


def _plan_json(client: Client, path: str, entry: dict[str, Any], repair: bool) -> _Plan:
    try:
        with open(path, "rb") as handle:
            old = handle.read()
        mode = stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        text = json.dumps({"mcpServers": {SERVER: entry}}, indent=2) + "\n"
        return _Plan("created", path, text.encode("utf-8"))
    except OSError:
        raise _not_readable(client, "could not be read") from None
    rounded: list[str] = []

    def number(word: str) -> float:
        value = float(word)
        try:
            exact = Decimal(word) == Decimal(repr(value))
        except ArithmeticError:
            exact = False
        if not exact:
            rounded.append(word)
        return value

    try:
        held = json.loads(
            old.decode("utf-8-sig"), object_pairs_hook=_no_duplicates, parse_constant=_no_constants, parse_float=number
        )
    except (ValueError, RecursionError):
        raise _not_readable(client, "could not be read as JSON") from None
    if not isinstance(held, dict):
        raise _not_readable(client, "does not hold a JSON object")
    servers = held.get("mcpServers", {})
    if not isinstance(servers, dict):
        raise _not_readable(client, 'holds an "mcpServers" that is not a table')

    if SERVER in servers:
        if servers[SERVER] == entry:
            return _Plan("already", path)
        if not repair:
            raise _Refusal(
                f'{client.shown} already holds a "{SERVER}" entry that is not the one install '
                "writes. nothing was changed. to replace that one entry and nothing else, run "
                "this again with --repair."
            )
        did = "repaired"
    else:
        did = "added"
    servers[SERVER] = entry  # a new key goes last; a replaced one keeps its place
    held["mcpServers"] = servers
    written = b""
    try:
        text = json.dumps(held, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        same = not rounded and json.loads(text) == held
        written = text.encode("utf-8")
    except (ValueError, RecursionError):
        same = False
    if not same:
        # Writing it again would not give back what it holds.
        raise _Refusal(
            f"{client.shown} holds a value install cannot write again unchanged, so it was left as it is. "
            f"nothing was changed.\nto add it by hand, put this in {client.shown}:\n\n"
            + "".join(f"    {line}\n" for line in json_snippet(entry).splitlines())
        )
    return _Plan(did, path, written, mode)


def _plan_codex(client: Client, path: str, entry: dict[str, Any], repair: bool) -> _Plan:
    table = codex_table(entry)
    by_hand = (
        f"to add it by hand, put this in {client.shown}:\n\n"
        + "".join(f"    {line}\n" for line in table.splitlines())
    )
    try:
        with open(path, "rb") as handle:
            old = handle.read()
        mode = stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        return _Plan("created", path, table.encode("utf-8"))
    except OSError:
        raise _not_readable(client, "could not be read") from None
    try:
        was = tomllib.loads(old.decode("utf-8"))
    except (ValueError, RecursionError):
        raise _not_readable(client, "could not be read as TOML") from None
    servers = was.get("mcp_servers", {})
    if not isinstance(servers, dict):
        raise _not_readable(client, 'holds an "mcp_servers" that is not a table')

    if SERVER in servers:
        if servers[SERVER] == entry:
            return _Plan("already", path)
        no_repair = " --repair does not apply to codex's file: install only ever adds to it." if repair else ""
        raise _Refusal(
            f"{client.shown} already holds a [mcp_servers.{SERVER}] table that is not the one "
            f"install writes. nothing was changed.{no_repair}\n{by_hand}"
        )
    if not old:
        gap = b""
    elif old.endswith(b"\n"):
        gap = b"\n"
    else:
        gap = b"\n\n"
    new = old + gap + table.encode("utf-8")
    # The file is only ever added to, and the result must hold all it held, and the table.
    try:
        now = tomllib.loads(new.decode("utf-8"))
    except (ValueError, RecursionError):
        now = None
    if now != {**was, "mcp_servers": {**servers, SERVER: entry}}:
        raise _Refusal(
            f"{client.shown} is written in a way a table cannot be added to at its end. nothing "
            f"was changed.\n{by_hand}"
        )
    return _Plan("added", path, new, mode)


def _plan(client: Client, top: str, entry: dict[str, Any], repair: bool) -> _Plan:
    """Read a client's file under the project's top and decide, writing nothing."""
    real_top = os.path.realpath(top)
    path = os.path.realpath(os.path.join(top, *client.file))
    if not _inside(real_top, path):
        raise _Refusal(
            f"{client.shown} leads out of this repo, so it was left alone. nothing was changed. "
            "install writes only inside the repo."
        )
    if os.path.isdir(path):
        raise _not_readable(client, "is a folder")
    if client.toml:
        return _plan_codex(client, path, entry, repair)
    return _plan_json(client, path, entry, repair)


def _stays_inside(top: str, parts: Sequence[str], *, below: str | None = None) -> None:
    """Refuse a path of the lab's own that is not inside the project. Nothing is written."""
    path = setup_skill.outside(top, parts, below=below)
    if path is not None:
        raise _Refusal(LEADS_OUT.format(path=path))


class _Appeared(OSError):
    """A file is there now where install was to make a new one."""


#: What the exclusive rename answers on a disk or a system that has none.
_NO_SUCH_RENAME = (errno.ENOTSUP, errno.EOPNOTSUPP, errno.EINVAL, errno.ENOSYS)


def _rename_new(source: str, target: str) -> None:
    """Rename a file to a name nothing has. Where anything has it, a link to nothing too, this
    fails and changes nothing. Python's own rename replaces what is there."""
    sys.audit("os.rename", source, target, -1, -1)          # as `os.rename` does: this is one
    library, old, new = ctypes.CDLL(None, use_errno=True), os.fsencode(source), os.fsencode(target)
    try:
        if sys.platform == "darwin":
            failed = library.renamex_np(old, new, ctypes.c_uint(4))                 # RENAME_EXCL
        else:
            failed = library.renameat2(-100, old, -100, new, ctypes.c_uint(1))      # AT_FDCWD, RENAME_NOREPLACE
    except AttributeError:
        raise OSError(errno.ENOSYS, "the system has no such rename") from None
    if failed:
        raise OSError(ctypes.get_errno(), "not renamed")


def _make_new(path: str, text: bytes) -> None:
    """A new file written in place, for a disk with no exclusive rename. It fails where anything
    is, and a file only partly written is removed."""
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        with open(handle, "wb") as file:
            file.write(text)
    except BaseException:
        os.unlink(path)
        raise


def _write(plan: _Plan) -> None:
    """The whole file through a temporary file and one rename in the same folder, so a stopped
    install leaves the old file whole. A new file is made only where nothing is: `_Appeared` when
    something is there by now. Only a temporary file made here is removed."""
    assert plan.text is not None
    folder, name = os.path.split(plan.path)
    if not os.path.isdir(folder):
        os.mkdir(folder)
    temporary = os.path.join(folder, f".{name}.{os.getpid()}.tmp")
    handle = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        try:
            os.write(handle, plan.text)
        finally:
            os.close(handle)
        if plan.mode is not None:
            os.chmod(temporary, plan.mode)
        if plan.did != "created":
            os.replace(temporary, plan.path)
            return
        try:
            try:
                _rename_new(temporary, plan.path)
            except OSError as error:
                if error.errno not in _NO_SUCH_RENAME:
                    raise
                _make_new(plan.path, plan.text)
                os.unlink(temporary)
        except FileExistsError:
            raise _Appeared from None
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


# --- the lab's record, through the downstream layer ----------------------------------------------


def _digest(setup: str) -> str | None:
    try:
        with open(setup, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except OSError:
        return None


def _refused_by_f7(refused: Any) -> tuple[int, str]:
    """The downstream layer's refusal as an exit code and what is said: its fixed sentence and its
    next step. A
    question or a write that is itself wrong is the command line's mistake."""
    said = refused.sentence if refused.next is None else f"{refused.sentence}\n    next  {refused.next}"
    return (1 if refused.error == "refused" else 2), said


def _asked_of_checkout(setup: str, start: str, now: datetime) -> Any:
    """The downstream layer's answer to where the setup file itself lies: its document's `asked`
    holds the name it gives this checkout. The answer as it is when it is a refusal."""
    question = f7.Question(
        ask="files",
        node=None,
        change_kind=None,
        files=(setup,),
        since=None,
        base=None,
        head=None,
        repo=None,
    )
    return f7.answer(project=start, setup=setup, question=question, now=now)


def checkout_name(setup: str, start: str, now: datetime) -> tuple[str, str | None] | None:
    """The name this checkout is known by, and where the name is from: `repos` or `home` when the
    lab's record of the checkout gives it, `agent_repo` when no record does and it is the repo
    poisson.toml puts the agent in. `None` when the checkout has no name, or cannot be asked.
    `poisson mcp install` and `poisson doctor` both say this name."""
    try:
        found = _asked_of_checkout(setup, start, now)
        if not isinstance(found, f7.Answered):
            return None
        asked = json.loads(found.envelope)["asked"]
        home, home_from = asked["home"], asked.get("home_from")
    except Exception:  # noqa: BLE001 - whatever stops the question, there is no name to say
        return None
    return (home, home_from if isinstance(home_from, str) else None) if isinstance(home, str) else None


def _checkout_lines(setup: str, start: str, now: datetime, others: Sequence[str]) -> list[str]:
    """The checkout line, from the downstream layer's answer and not from the lab's own reasoning:
    the downstream layer is asked where the setup file itself lies, and `asked.home` is read from
    its document."""
    found = _asked_of_checkout(setup, start, now)
    if not isinstance(found, f7.Answered):
        said = [f"    the downstream tool will say this until it is put right: {found.sentence}"]
        if found.next is not None:
            said.append(f"    next  {found.next}")
        return said
    try:
        asked = json.loads(found.envelope)["asked"]
        home = asked["home"]
        declared = [repo["declared"] for repo in asked["repos"] if repo["repo"] == home]
    except (ValueError, KeyError, TypeError):
        return []
    if not isinstance(home, str):
        return [NO_NAME]
    line = f"    this checkout is {home}."
    if asked.get("home_from") == "agent_repo":
        # No record names it: said, so that the doctor's line and this one are read the same way.
        line += " no record names it: it is the repo poisson.toml puts the agent in. --here NAME records another."
    if declared and declared[0] is False:
        line += f" {home} is not a repo poisson.toml names, so files here will read 'not known'."
    names = sorted(name for name in others if name != home)
    if names:
        line += " other repos here: " + ", ".join(names) + "."
    return [line]


# --- the command ----------------------------------------------------------------------------------


def _run(asked: _Asked) -> int:
    out: list[str] = []
    start = os.getcwd() if asked.folder is None else os.path.abspath(asked.folder)
    if not os.path.isdir(start):
        raise _WrongLine("the folder given by --dir is not a folder that exists")
    top = project_top(start)
    if _is_home(top) and not _is_home(start):
        # A home folder kept in git is the project only of a command run in it.
        raise _Refusal(HOME_ABOVE)
    found = f7.find_setup(project=start, setup=None)
    setup = None if found is None else os.fspath(found)
    records = asked.here is not None or bool(asked.repos) or asked.accept
    if setup is None and records:
        raise _WrongLine(
            "no poisson.toml was found here, so there is nowhere to keep --here, --repo or --accept"
        )
    now = datetime.now(UTC)

    # 1. Work out everything, and refuse, before anything is written.
    client = CLIENTS.get(asked.client or "")
    args: list[str] = []
    plan: _Plan | None = None
    if asked.client is not None:
        args = ["mcp"] if client is None else list(client.args)
        if asked.client == GENERIC:
            args += ["--dir", top]
        if setup is not None:
            below = os.path.relpath(os.path.realpath(setup), os.path.realpath(top))
            if below != SETUP_NAME and not below.startswith(os.pardir):
                args += ["--setup", below.replace(os.sep, "/")]
    entry = entry_for(args)
    # The setup skill, decided here so a refusal leaves everything as it was: first that it is
    # inside the project, before any file on its path is read.
    if asked.skill and asked.client in setup_skill.PATHS:
        _stays_inside(top, setup_skill.PATHS[asked.client])
    if client is not None and client_is_here(client):
        plan = _plan(client, top, entry, asked.repair)

    skill_state: str | None = None
    if asked.skill and asked.client in setup_skill.PATHS and plan is not None:
        skill_state = setup_skill.state(top, asked.client)
        if skill_state == "different" and not asked.repair:
            shown = "/".join(setup_skill.PATHS[asked.client])
            raise _Refusal(f"{shown} holds a skill that differs from the one install writes. nothing was changed. "
                           "run this again with --repair to put it back as install writes it.")

    record: Any = None
    accept = asked.accept
    replaced = False
    if setup is not None:
        record = f7.read_registration(setup)
        if isinstance(record, f7.Refused):
            if not (record.reason == "record_damaged" and asked.accept):
                code, said = _refused_by_f7(record)
                sys.stderr.write(f"no  {said}\n")
                if record.reason == "record_damaged":
                    sys.stderr.write(WOULD_REPLACE + "\n")
                return code
            replaced, record = True, None
        # The first install in a checkout records the setup file as it stands.
        accept = accept or record is None or record.accepted_at is None
        if accept or records:
            _stays_inside(top, RECORD_FOLDER, below=os.path.dirname(setup))

    # 2. The lab's record, which the downstream layer writes.
    if setup is not None and (accept or records):
        written = f7.write_registration(
            setup, here=asked.here, repos=dict(asked.repos), accept=accept, now=now
        )
        if isinstance(written, f7.Refused):
            code, said = _refused_by_f7(written)
            sys.stderr.write(f"no  {said}\n")
            return code
        record = written

    # 3. The client's file.
    if plan is not None and plan.text is not None:
        try:
            _write(plan)
        except _Appeared:
            assert client is not None
            raise _Refusal(f"{client.shown} appeared while this ran, so it was left as it is. "
                           "run this again to add the server to it.") from None
        except OSError:
            assert client is not None
            raise _Refusal(f"{client.shown} could not be written. it is as it was.") from None

    if skill_state in ("absent", "different"):
        try:
            setup_skill.write(top, str(asked.client))
        except OSError:
            raise _Refusal("the setup skill could not be written. nothing else was changed by it.") from None

    # 4. What happened.
    if asked.client is None:
        out.append("ok  recorded this checkout for poisson (.poisson/lab/)")
    elif client is None:
        out.append(f'ok  the "{SERVER}" server, for a coding agent you set up by hand. no file was written.')
    elif plan is None:
        out.append(
            f"ok  {client.name} was not found on this machine, so no file was written. "
            f'the "{SERVER}" server goes in {client.shown} in this repo, as below.'
            + (f" the setup skill would go to {'/'.join(setup_skill.PATHS[client.word])}." if asked.skill else "")
        )
    elif plan.did == "already":
        out.append(f'ok  the "{SERVER}" server is already installed for {client.name} in this repo ({client.shown})')
    elif plan.did == "repaired":
        out.append(f'ok  put the "{SERVER}" entry back as install writes it, for {client.name} in this repo ({client.shown})')
    else:
        out.append(f'ok  added the "{SERVER}" server to {client.name} for this repo ({client.shown})')
    if asked.client is not None:
        out += [LINE_2, LINE_3]
    if setup is None:
        out.append(NO_SETUP)
    else:
        others = () if record is None else tuple(record.repos)
        out += _checkout_lines(setup, start, now, others)
        if replaced:
            out.append(REPLACED)
        if accept:
            out.append(TOOK)
        elif record is not None and record.setup_sha256 != _digest(setup):
            out.append(CHANGED)
    if client is not None and plan is not None and plan.did == "created":
        out.append(UNCOMMITTED.format(file=client.shown))
    if client is not None and client.toml:
        out.append(TRUST.format(file=client.shown))
    if client is not None and plan is not None and client.word == "claude-code" and plan.did != "already":
        out.append(APPROVE)
    if asked.client is not None and not poisson_is_found_elsewhere():
        out.append(NOT_ON_PATH.format(version=__version__))
    if asked.skill and asked.client is not None:
        shown = "/".join(setup_skill.PATHS.get(asked.client, ()))
        if skill_state == "same":
            out.append(f"ok  the setup skill is already installed ({shown})")
        elif skill_state == "different":
            out.append(f"ok  put the setup skill back as install writes it ({shown})")
        elif skill_state == "absent":
            out.append(f"ok  wrote the setup skill ({shown})")
    if asked.client is not None and client is None:
        out.append("    command  " + " ".join(shlex.quote(word) for word in (SERVER, *args)))
        out.append("    entry    " + json.dumps(entry))
    elif client is not None and plan is None:
        snippet = codex_table(entry) if client.toml else json_snippet(entry)
        out.append("")
        out += [f"    {line}" for line in snippet.splitlines()]
        out.append("")
    elif client is not None:
        out.append(TRY.format(name=client.name))
    if asked.skill and asked.client is not None and asked.client not in setup_skill.PATHS:
        out.append("    this agent has no project skill folder Poisson knows, so the setup skill was not written. "
                   "give it to your agent as it is:")
        out.append("")
        out.append(setup_skill.data().decode("utf-8").rstrip("\n"))
    sys.stdout.write("\n".join(out) + "\n")
    return 0


def main(argv: Sequence[str]) -> int:
    """`poisson mcp install`, with the arguments after `install`. Returns the exit code: 0 done,
    1 refused with nothing changed, 2 the command line is wrong, 3 a failure it did not expect.
    Whatever happens, what is said holds nothing read from a file and no path."""
    args = list(argv)
    if any(word in ("--help", "-h") for word in args):
        sys.stdout.write(HELP)
        return 0
    try:
        return _run(_parse(args))
    except _WrongLine as wrong:
        sys.stderr.write(f"poisson mcp install: {wrong}. usage: {USAGE}\n")
        return 2
    except _Refusal as refusal:
        sys.stderr.write(f"no  {refusal}\n")
        return 1
    except OSError:
        sys.stderr.write(
            "poisson mcp install: a file or folder here could not be read or written. it stopped there.\n"
        )
        return 3
    except Exception:  # noqa: BLE001 - one fixed line, and nothing from the machine
        sys.stderr.write("poisson mcp install: stopped on a failure it did not expect.\n")
        return 3
