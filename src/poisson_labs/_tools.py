"""What one install brings beside the lab: the five tools and the demo.

`poisson doctor` reads each tool's state here, and every command the lab prints that installs
something is written here, in the form of the installer that made the environment.

- A floor, the demo's one version and the Python marker are read from the installed lab's own
  metadata at each run. No floor is written in this package.
- The tested-with versions are `poisson_labs._tested.TESTED`.
- Versions are compared by the reading below. The lab does not depend on `packaging`.
- A tool is never imported. Its version is its metadata's, and whether it starts is asked of its
  own script in this environment's script folder, with `--version` and nothing of the person's
  environment but six variables.
- Nothing here writes a file or opens a connection.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

LAB = "poisson-labs"
DEMO = "poisson-labs-demo"
DEMO_PACKAGE = "poisson_labs_demo"
DEMO_SCHEMA = "poisson.demo/1"
SDK = "mcp"
GRAPH = "poisson-graph"
#: The tools in the order of `doctor --json`'s `tools`.
TOOLS = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", GRAPH)
PRODUCT = {"poisson-prove": "Prove", "poisson-trace": "Trace", "poisson-tasks": "Tasks",
           "poisson-break": "Break", GRAPH: "Graph"}  # fmt: skip
#: The one marker a requirement of the lab may carry: the tool does not support Python 3.14.
MARKER = 'python_version < "3.14"'
#: Tasks' tokenizer among its installed files, and Tasks' own command that fetches it.
TOKENIZER = ("poisson_tasks", "data", "o200k_base.tiktoken")
TASKS = "poisson-tasks"
TASKS_SET_UP = "poisson tasks doctor --fix --yes"
#: What waits on the tokenizer, so that a person can tell whether the step is theirs to take now.
TASKS_NEEDS_IT = "only poisson tasks needs it: the demo, the dashboard and your coding agent's tools run without it"
#: How long a tool's version command may take. A first start may import numeric libraries.
START_SECONDS = 60
#: What a version command is started with, each only if set, and `NO_COLOR=1`.
_HANDED_ON = ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL")
#: A system's name that may be printed (the downstream layer's rule for a name).
_PLAIN = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
LAB_UNREADABLE = "its requirements could not be read"

# --- versions -------------------------------------------------------------------------------------

_VERSION = re.compile(r"(\d+(?:\.\d+)*)(?:(a|b|rc)(\d+))?(?:\.post(\d+))?(?:\.dev(\d+))?", re.ASCII)
_PRE = {"a": 0, "b": 1, "rc": 2}


def version_key(text: Any) -> tuple[Any, ...] | None:
    """A version's place in the order, or `None` for one outside the form `N(.N)*`, then `aN`,
    `bN` or `rcN`, then `.postN`, then `.devN`. The order is PEP 440's for these forms."""
    found = _VERSION.fullmatch(text) if isinstance(text, str) else None
    if found is None:
        return None
    release = [int(part) for part in found.group(1).split(".")]
    while len(release) > 1 and release[-1] == 0:
        release.pop()
    kind, number, post, dev = found.group(2), found.group(3), found.group(4), found.group(5)
    if kind is not None:
        pre = (_PRE[kind], int(number))
    elif post is None and dev is not None:
        pre = (-1, 0)  # a development release of the final one comes before its pre-releases
    else:
        pre = (3, 0)
    return (tuple(release), pre, -1 if post is None else int(post), (1, 0) if dev is None else (0, int(dev)))


def is_pre_release(text: Any) -> bool:
    found = _VERSION.fullmatch(text) if isinstance(text, str) else None
    return found is not None and (found.group(2) is not None or found.group(5) is not None)


def _release(text: str) -> list[int]:
    found = _VERSION.fullmatch(text)
    assert found is not None
    return [int(part) for part in found.group(1).split(".")]


def normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def installed(distribution: str) -> str | None:
    """A package's version from its installed metadata, or `None`. The package is not imported."""
    from importlib import metadata

    try:
        return metadata.version(distribution)
    except Exception:  # noqa: BLE001 - metadata that cannot be read names no version
        return None


# --- the lab's own requirements -------------------------------------------------------------------

_NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
_FLOOR = re.compile(rf"({_NAME})>=([^,;]+)")
_CAPPED = re.compile(rf"({_NAME})>=([^,;]+),<([^,;]+)")
_CAPPED_FIRST = re.compile(rf"({_NAME})<([^,;]+),>=([^,;]+)")
_EXACT = re.compile(rf"({_NAME})==([^,;]+)")
_LEADING_NAME = re.compile(rf"\s*({_NAME})")
_EXTRA = re.compile(r"\bextra\s*==")


@dataclass
class Lab:
    """The lab's requirements as its installed metadata writes them."""

    readable: bool = True
    floors: dict[str, str] = field(default_factory=dict)
    demo: str | None = None
    marked: set[str] = field(default_factory=set)
    names: list[str] = field(default_factory=list)


def lab_requirements() -> Lab:
    """Each floor, the demo's one version and the marked tools, from the installed lab's own
    metadata. The forms read are `NAME>=X`, the same with the Python marker, `NAME==X` for the
    demo and `NAME>=X,<Y` for the MCP SDK; a line an extra brings is skipped. Any other line,
    no metadata, or a tool or the demo with no line makes the whole unreadable."""
    from importlib import metadata

    lab = Lab()
    try:
        lines = metadata.requires(LAB)
    except Exception:  # noqa: BLE001 - no metadata, or metadata that cannot be read
        lines = None
    if lines is None:
        lab.readable = False
        return lab
    for line in lines:
        head, _, marker = line.partition(";")
        if _EXTRA.search(marker):
            continue
        named = _LEADING_NAME.match(head)
        if named is not None:
            lab.names.append(normal(named.group(1)))
        marker = " ".join(marker.replace("'", '"').split())
        spec = "".join(head.split())
        if marker not in ("", MARKER):
            lab.readable = False
            continue
        floor, capped, exact = _FLOOR.fullmatch(spec), _CAPPED.fullmatch(spec), _EXACT.fullmatch(spec)
        turned = _CAPPED_FIRST.fullmatch(spec)  # a built wheel's metadata writes the cap first
        if capped is None and turned is not None:
            capped = _CAPPED.fullmatch(f"{turned.group(1)}>={turned.group(3)},<{turned.group(2)}")
        if floor is not None and version_key(floor.group(2)) is not None and normal(floor.group(1)) != DEMO:
            name = normal(floor.group(1))
            lab.floors[name] = floor.group(2)
            if marker:
                lab.marked.add(name)
        elif (capped is not None and normal(capped.group(1)) == SDK and not marker
              and version_key(capped.group(2)) is not None and version_key(capped.group(3)) is not None):  # fmt: skip
            lab.floors[SDK] = capped.group(2)
        elif exact is not None and normal(exact.group(1)) == DEMO and not marker and version_key(exact.group(2)) is not None:
            lab.demo = exact.group(2)
        else:
            lab.readable = False
    if lab.demo is None or any(name not in lab.floors for name in TOOLS):
        lab.readable = False
    return lab


def tested() -> Mapping[str, Any]:
    """The versions this release was tested with."""
    try:
        from poisson_labs._tested import TESTED

        return TESTED if isinstance(TESTED, Mapping) else {}
    except Exception:  # noqa: BLE001 - doctor still answers without the table
        return {}


# --- the installer's form -------------------------------------------------------------------------


def installer() -> str:
    """What made this environment: `uv tool`, `uv`, `pip`, or `other`."""
    from importlib import metadata

    if os.path.exists(os.path.join(sys.prefix, "uv-receipt.toml")):
        return "uv tool"
    try:
        said = (metadata.distribution(LAB).read_text("INSTALLER") or "").strip()
    except Exception:  # noqa: BLE001 - no metadata names no installer
        said = ""
    return said if said in ("pip", "uv") else "other"


def ephemeral(prefix: str | None = None) -> bool:
    """Whether this environment is one `uvx` made to run a single command: it sits in uv's cache,
    it is no installed tool, and the next command typed will not find `poisson` on PATH."""
    import re

    where = prefix or sys.prefix
    if os.path.exists(os.path.join(where, "uv-receipt.toml")):
        return False
    return re.fullmatch(r"archive-v[0-9]+", os.path.basename(os.path.dirname(os.path.abspath(where)))) is not None


def _lab_is_pre() -> bool:
    import poisson_labs

    return is_pre_release(getattr(poisson_labs, "__version__", None))


class Commands:
    """Every command the lab prints that installs something, in one installer's form. `--pre`
    (uv's `--prerelease allow`) is in a command exactly when it installs the lab itself and the
    lab's own version is a pre-release."""

    def __init__(self, made_by: str | None = None, pre: bool | None = None) -> None:
        made_by = installer() if made_by is None else made_by
        #: `pip`, `uv`, `uv tool` or `other`; `other` is given pip's form.
        self.made_by = made_by
        self.form = made_by if made_by in ("uv", "uv tool") else "pip"
        self.pre = _lab_is_pre() if pre is None else pre

    def lab(self, *, flags: str = "--upgrade", reinstall: bool = False, python: bool = False) -> str:
        """The command that installs `poisson-labs` itself."""
        pre = self.pre
        if self.form == "uv tool":
            return ("uv tool install --force" + (" --reinstall" if reinstall else "") + (" --python 3.13" if python else "")
                    + (" --prerelease allow" if pre else "") + " poisson-labs")  # fmt: skip
        if python:
            if self.form == "pip":
                return "python3.13 -m venv .venv-poisson && .venv-poisson/bin/pip install" + (" --pre" if pre else "") + " poisson-labs"
            return ("uv venv --python 3.13 .venv-poisson && uv pip install --python .venv-poisson"
                    + (" --prerelease allow" if pre else "") + " poisson-labs")  # fmt: skip
        flag = (" --pre" if self.form == "pip" else " --prerelease allow") if pre else ""
        return f"{'pip' if self.form == 'pip' else 'uv pip'} install {flags}{flag} poisson-labs"

    def one(self, arguments: str, *, reinstall: bool = False) -> str:
        """A command that installs one requirement: pip's arguments, `uv pip`'s the same, and in
        a `uv tool` environment the tool's own reinstall."""
        if self.form == "uv tool":
            return self.lab(reinstall=reinstall)
        return f"{'pip' if self.form == 'pip' else 'uv pip'} install {arguments}"

    def with_packages(self, requirements: Sequence[str]) -> str:
        """A command that adds packages beside the lab, such as a framework's capture package.
        A `uv tool` environment takes them only with the tool itself."""
        quoted = [f'"{one}"' for one in requirements]
        if self.form == "uv tool":
            return ("uv tool install --force" + (" --prerelease allow" if self.pre else "")
                    + "".join(f" --with {one}" for one in quoted) + " poisson-labs")  # fmt: skip
        return f"{'pip' if self.form == 'pip' else 'uv pip'} install " + " ".join(quoted)


def _pin(name: str, op: str, version: str) -> str:
    return f'"{name}{op}{version}"'


# --- a tool's own requirements, checked against what is installed ---------------------------------

_CLAUSE = re.compile(r"(~=|==|!=|>=|<=|>|<)(.+)")


def _meets(found: str, op: str, wanted: str) -> bool:
    have, want = version_key(found), version_key(wanted)
    assert have is not None and want is not None
    if op == "==":
        return have == want
    if op == "!=":
        return have != want
    if op == ">=":
        return have >= want
    if op == "<=":
        return have <= want
    if op == ">":
        return have > want
    if op == "<":
        return have < want
    prefix = _release(wanted)[:-1]  # ~=: at or above it, and the same but for its last part
    return have >= want and (_release(found) + [0] * len(prefix))[: len(prefix)] == prefix


def fits(name: str, among: Sequence[str], versions: Mapping[str, str | None]) -> tuple[tuple[str, str, str | None] | None, list[str]]:
    """A tool's own requirements that name one of the lab's requirements and carry no marker,
    checked against what is installed. Returns the first that is not met, as the entry, the
    package it names and that package's installed version, and the entries in a form that is
    not read, which are left unchecked."""
    from importlib import metadata

    try:
        entries = metadata.requires(name) or []
    except Exception:  # noqa: BLE001
        entries = []
    unmet: tuple[str, str, str | None] | None = None
    unchecked: list[str] = []
    for entry in entries:
        if ";" in entry:
            continue
        named = _LEADING_NAME.match(entry)
        if named is None:
            continue
        other = normal(named.group(1))
        if other not in among or other == normal(name):
            continue
        rest = "".join(entry[named.end():].split())
        clauses = [_CLAUSE.fullmatch(part) for part in rest.split(",")] if rest else []
        if any(clause is None or version_key(clause.group(2)) is None for clause in clauses) or any(
            clause.group(1) == "~=" and len(_release(clause.group(2))) < 2 for clause in clauses if clause is not None
        ):
            unchecked.append(entry)
            continue
        if unmet is not None:
            continue
        found = versions.get(other)
        if found is None:
            unmet = (entry.strip(), other, None)
        elif version_key(found) is not None and not all(_meets(found, c.group(1), c.group(2)) for c in clauses if c is not None):
            unmet = (entry.strip(), other, found)
    return unmet, unchecked


# --- whether a tool starts ------------------------------------------------------------------------


def script_folder() -> str:
    import sysconfig

    return sysconfig.get_path("scripts")


def starts(names: Sequence[str], versions: Mapping[str, str | None], folder: str) -> dict[str, tuple[str, str]]:
    """Each tool's own script in this environment's script folder, run with `--version`, all at
    the same time. For each: `ok`, `start` (it did not start, failed, or printed another name),
    `time` (no answer in time) or `version` (it printed another version, which is given)."""
    import subprocess
    import threading

    given = {name: os.environ[name] for name in _HANDED_ON if name in os.environ}
    given["NO_COLOR"] = "1"
    scripts = script_folder()
    running: dict[str, Any] = {}
    said: dict[str, tuple[str, str]] = {}
    for name in names:
        try:
            running[name] = subprocess.Popen(  # noqa: S603 - an argument list, and no shell
                [os.path.join(scripts, name), "--version"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, env=given, cwd=folder,
            )  # fmt: skip
        except (OSError, ValueError):
            said[name] = ("start", "")
    # Each answer is read as it comes, so one tool that hangs costs the others nothing: all five
    # are waited for at once, and the whole takes one wait at most.
    outs: dict[str, Any] = {}

    def read(name: str, child: Any) -> None:
        try:
            outs[name] = child.communicate(timeout=START_SECONDS)[0]
        except subprocess.TimeoutExpired:
            child.kill()
            try:
                child.communicate(timeout=5)
            except (subprocess.TimeoutExpired, OSError, ValueError):
                pass
            outs[name] = None
        except (OSError, ValueError):
            outs[name] = b""

    readers = [threading.Thread(target=read, args=item, daemon=True) for item in running.items()]
    for reader in readers:
        reader.start()
    for reader in readers:
        reader.join(START_SECONDS + 10)
    for name, child in running.items():
        out = outs.get(name)
        if out is None:
            said[name] = ("time", "")
            continue
        words = out.decode("utf-8", "replace").split("\n", 1)[0].split()
        version = versions.get(name)
        if child.returncode != 0 or len(words) < 2 or words[0] != name:
            said[name] = ("start", "")
        elif words[1] == version or (version_key(words[1]) is not None and version_key(words[1]) == version_key(version)):
            said[name] = ("ok", "")
        elif version_key(words[1]) is not None:
            said[name] = ("version", words[1])
        else:
            said[name] = ("start", "")
    return said


def _tokenizer_there() -> bool:
    """Whether Tasks' tokenizer file is among its installed files. It is looked for, not opened."""
    from importlib import metadata

    try:
        return os.path.isfile(os.fspath(metadata.distribution(TASKS).locate_file("/".join(TOKENIZER))))
    except Exception:  # noqa: BLE001
        return False


# --- the five tools -------------------------------------------------------------------------------

FAILING = ("wrong_python", "missing", "unreadable_version", "too_old", "no_fit", "no_start")
READY = ("newer_than_tested", "ok")


@dataclass
class Tool:
    name: str
    version: str | None
    floor: str | None
    tested: str | None
    state: str = "ok"
    unchecked: list[str] = field(default_factory=list)
    #: The words after the tool's label on doctor's screen.
    value: str = ""
    #: The text after `not ready`, and the one command in it; `None` when the tool is ready.
    step: str | None = None
    next: str | None = None

    @property
    def ready(self) -> bool:
        return self.state in READY

    @property
    def failed(self) -> bool:
        return self.state in FAILING

    def entry(self) -> dict[str, Any]:
        return {"version": self.version, "floor": self.floor, "tested": self.tested, "state": self.state,
                "unchecked": list(self.unchecked), "ready": self.ready, "next": self.next}  # fmt: skip


def _python() -> str:
    import platform

    return platform.python_version()


def tools(lab: Lab, commands: Commands, folder: str) -> dict[str, Tool]:
    """Each tool's state: the first that applies of left out by this Python, missing, a version
    that cannot be read, too old, not fitting beside the others, not starting, for Tasks not set
    up, newer than tested, and ok."""
    table = tested()
    versions: dict[str, str | None] = {name: installed(name) for name in {*lab.names, *TOOLS, DEMO, SDK}}
    found: dict[str, Tool] = {}
    to_start: list[str] = []
    left_out = [name for name in TOOLS if name in lab.marked and sys.version_info >= (3, 14)]
    for name in TOOLS:
        held = table.get(name)
        tool = Tool(name, versions[name], lab.floors.get(name), held if isinstance(held, str) else None)
        found[name] = tool
        floor = tool.floor
        if name in left_out:
            tool.state, tool.version = "wrong_python", None
            tool.value = f"not installed · {PRODUCT[name]} needs Python 3.11 to 3.13, and this is {_python()}"
            who = " and ".join(left_out)
            tool.next = commands.lab(python=True)
            tool.step = f"{who} {'need' if len(left_out) > 1 else 'needs'} Python 3.11 to 3.13. run: {tool.next}"
        elif tool.version is None:
            tool.state = "missing"
            tool.value = "not installed" + (f" · poisson-labs needs {floor} or later" if floor else "")
            tool.next = commands.one(_pin(name, ">=", floor) if floor else name)
            tool.step = f"{name} is needed. run: {tool.next}"
        elif version_key(tool.version) is None:
            tool.state = "unreadable_version"
            tool.value = "a version that could not be read"
            tool.next = commands.one("--force-reinstall " + (_pin(name, ">=", floor) if floor else name), reinstall=True)
            tool.step = f"{name}'s version could not be read. run: {tool.next}"
        elif floor is not None and version_key(tool.version) < version_key(floor):  # type: ignore[operator]
            tool.state = "too_old"
            tool.value = f"{tool.version} · poisson-labs needs {floor} or later"
            tool.next = commands.one("--upgrade " + _pin(name, ">=", floor))
            tool.step = f"{name} {floor} or later is needed. run: {tool.next}"
        else:
            unmet, tool.unchecked = fits(name, lab.names, versions)
            if unmet is not None:
                entry, other, other_found = unmet
                tool.state = "no_fit"
                tool.next = commands.lab()
                if other_found is None:
                    tool.value = f"{tool.version} · it needs {entry}, and {other} is not installed"
                    tool.step = f"{name} {tool.version} does not fit without {other}. run: {tool.next}"
                else:
                    tool.value = f"{tool.version} · it needs {entry}, and {other_found} is installed"
                    tool.step = f"{name} {tool.version} does not fit beside {other} {other_found}. run: {tool.next}"
            else:
                to_start.append(name)
    answered = starts(to_start, versions, folder) if to_start else {}
    for name in to_start:
        tool = found[name]
        how, said = answered.get(name, ("start", ""))
        if how != "ok":
            tail = {"start": "its command did not start", "time": f"its command did not answer in {START_SECONDS} seconds",
                    "version": f"its command answered with another version ({said})"}[how]  # fmt: skip
            tool.state = "no_start"
            tool.value = f"{tool.version} · {tail}"
            tool.next = commands.one("--force-reinstall " + _pin(name, "==", str(tool.version)), reinstall=True)
            tool.step = f"{name} {tool.version} does not start. run: {tool.next}"
            continue
        tool.value = str(tool.version)
        if tool.tested is not None and version_key(tool.tested) is not None and version_key(tool.version) > version_key(tool.tested):  # type: ignore[operator]
            tool.state = "newer_than_tested"
            tool.value += f" · newer than this poisson-labs was tested with ({tool.tested})"
        if name == TASKS and not _tokenizer_there():
            tool.state = "not_set_up"           # the one with a step left, so it is the state; the line says both
            tool.next = TASKS_SET_UP
            tool.value += f" · its tokenizer is not fetched yet. {TASKS_NEEDS_IT}. run: {TASKS_SET_UP}"
    return found


# --- the demo -------------------------------------------------------------------------------------


@dataclass
class Demo:
    version: str | None
    needs: str | None
    state: str = "ok"
    system: str | None = None
    value: str = ""
    step: str | None = None

    def entry(self) -> dict[str, Any]:
        return {"version": self.version, "needs": self.needs, "state": self.state, "system": self.system}


def _demo_folder() -> str | None:
    """Where Python would import the demo's package from. The package is not imported."""
    import importlib.util

    try:
        spec = importlib.util.find_spec(DEMO_PACKAGE)
    except Exception:  # noqa: BLE001
        return None
    places = list(spec.submodule_search_locations or []) if spec is not None else []
    return places[0] if places else None


def demo(lab: Lab, commands: Commands) -> Demo:
    """The demo's state: installed at the one version the lab requires, its manifest read, and
    every tape the manifest names present as a file. No tape is opened."""
    import json

    found = Demo(installed(DEMO), lab.demo)
    needs = lab.demo
    pin = _pin(DEMO, "==", needs) if needs else DEMO
    if found.version is None:
        found.state = "missing"
        found.value = "not installed" + (f" · poisson-labs needs poisson-labs-demo {needs}" if needs else "")
        found.step = "the demo is needed. run: " + commands.one(pin)
        return found
    if needs is not None and (version_key(found.version) is None or version_key(found.version) != version_key(needs)):
        found.state = "wrong_version"
        shown = found.version if version_key(found.version) is not None else "a version that could not be read"
        found.value = f"{shown} · poisson-labs needs exactly {needs}"
        found.step = f"the demo {needs} is needed. run: " + commands.one(pin)
        return found
    again = "the demo could not be read. run: " + commands.one("--force-reinstall " + pin, reinstall=True)
    shown = found.version if version_key(found.version) is not None else "a version that could not be read"
    folder = _demo_folder()
    manifest: Any = None
    if folder is not None:
        try:
            with open(os.path.join(folder, "demo.json"), "rb") as handle:
                manifest = json.loads(handle.read().decode("utf-8"))
        except (OSError, ValueError, RecursionError):
            manifest = None
    named: list[str] | None = None
    if isinstance(manifest, dict) and manifest.get("schema") == DEMO_SCHEMA and isinstance(manifest.get("sides"), dict):
        named = []
        for side, held in manifest["sides"].items():
            tapes = held.get("tapes") if isinstance(held, dict) else None
            if not isinstance(side, str) or not isinstance(tapes, list):
                named = None
                break
            for tape in tapes:
                file = tape.get("file") if isinstance(tape, dict) else None
                if not isinstance(file, str) or not file or os.path.basename(file) != file or not _PLAIN_SIDE.fullmatch(side):
                    named = None
                    break
                named.append(os.path.join(str(folder), "tapes", side, file))
            if named is None:
                break
    if named is None:
        found.state = "unreadable"
        found.value = f"{shown} · its manifest could not be read"
        found.step = again
        return found
    system = manifest.get("system")
    found.system = system if isinstance(system, str) and _PLAIN.fullmatch(system) else None
    missing = sum(not os.path.isfile(path) for path in named)
    if missing:
        found.state = "incomplete"
        found.value = f"{shown} · {missing} of {len(named)} recorded replies are missing"
        found.step = again
        return found
    found.value = f"{shown} · {found.system}, every recorded reply present" if found.system else f"{shown} · every recorded reply present"
    return found


_PLAIN_SIDE = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
