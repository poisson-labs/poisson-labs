"""The "one install" part of F2's tests (F2.23 to F2.48): one `pip install poisson-labs` brings
the five tools and the demo, and `poisson` checks them and hands words to them.

Two things live here.

1. **What is made up beside `poisson-graph` and `mcp`** (`fill`, called by `Box.world`): the four
   other tools and the demo as installed distributions, the lab's own metadata with its
   requirements, the lab's tested-with table, and a stand-in for each tool's script in the
   environment's script folder. With nothing asked, every one is healthy, so the frozen tests of
   `doctor` hold as they are.
2. **The texts `doctor` and the pass-through print** (each tool's value, the one next step in
   the installer's form, the line when a tool cannot be run) as functions, with the floor, the
   tested version and the installed one filled in. They are the only copy of those texts in the
   tests.

The frozen tests the one install replaces are listed in `f2_one_install_replaced.py`, which
takes them out of a run the way `f2_chat.py` does.

Nothing here imports `poisson_labs` at import time.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import signal
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from packaging.version import Version

# --- the five tools and the demo -----------------------------------------------------------------

UPSTREAM = "poisson-graph"
SDK = "mcp"
DEMO = "poisson-labs-demo"
DEMO_PACKAGE = "poisson_labs_demo"
#: A tool's own import package. `doctor` and `version` load none of them (F2.38).
#: Graph's are two: its command's, `poisson_graph.cli` (the script is
#: `poisson-graph = poisson_graph.cli:main`), and its git package, `poisson_graph.git`. Each is a
#: package inside `poisson_graph`: a module is one of these when it is the package or under it
#: (`tool_package`).
TOOL_PACKAGES = ("poisson_prove", "poisson_trace", "poisson_tasks", "poisson_break", "poisson_graph.git", "poisson_graph.cli")
LAB = "poisson-labs"


def tool_package(module: str) -> bool:
    """Whether a module is one of TOOL_PACKAGES or under one."""
    return any(module == package or module.startswith(package + ".") for package in TOOL_PACKAGES)

#: The tools in the order of `doctor`'s lines: Graph first, in the `poisson-graph` line's place.
LINE_ORDER = (UPSTREAM, "poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break")
#: The tools in the order of `--json`'s `tools` and of the tool words.
TOOLS = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", UPSTREAM)
WORDS = {"prove": "poisson-prove", "trace": "poisson-trace", "tasks": "poisson-tasks",
         "break": "poisson-break", "graph": UPSTREAM}  # fmt: skip
PRODUCT = {"poisson-prove": "Prove", "poisson-trace": "Trace", "poisson-tasks": "Tasks",
           "poisson-break": "Break", UPSTREAM: "Graph"}  # fmt: skip
#: The one requirement that carries `python_version < "3.14"`, and a pair made up for the words that
#: name more than one tool.
MARKED = ("poisson-tasks",)
TWO_MARKED = ("poisson-trace", "poisson-tasks")
MARKER = 'python_version < "3.14"'
#: The open harness's five requirements, each a floor and no cap, with the floor the lab writes.
HARNESS = {"opentelemetry-api": "1.45", "opentelemetry-sdk": "1.45", "httpx": "0.29", "requests": "2.34.2", "openai": "3.60"}
#: The lab's twelve requirements, in the order its metadata writes them.
TWELVE = (UPSTREAM, SDK, *HARNESS, "poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", DEMO)
#: The four extras' lines, after the twelve.
EXTRA_LINES = ('anthropic>=2.14.0; extra == "anthropic"', 'openai>=3.59.0; extra == "openai"',
               'deepeval>=4.3; extra == "deepeval"', 'ragas>=0.4; extra == "ragas"')  # fmt: skip
STATES = ("wrong_python", "missing", "unreadable_version", "too_old", "no_fit", "no_start",
          "newer_than_tested", "ok")  # fmt: skip
FAILING = STATES[:6]
#: Tasks has one state more: installed and starting, with its tokenizer file not fetched. It is
#: tried after `no_start` and before `newer_than_tested`, and it is not a failure.
NOT_SET_UP = "not_set_up"
TASKS_STATES = (*STATES[:6], NOT_SET_UP, *STATES[6:])
#: The states in which a tool's own entry says it is ready.
READY_STATES = ("newer_than_tested", "ok")
#: Tasks' tokenizer, among the files of its installed distribution, and Tasks' own command that fetches it.
TOKENIZER = ("poisson_tasks", "data", "o200k_base.tiktoken")
TASKS_SET_UP = "poisson tasks doctor --fix --yes"
DEMO_STATES = ("ok", "missing", "wrong_version", "unreadable", "incomplete")
INSTALLERS = ("pip", "uv", "uv tool", "other")
#: What `doctor --json` gains, after the 19 fields of `f2_support`, in this order.
ADDED_KEYS = ("tools", "demo", "installer")
TOOL_KEYS = ["version", "floor", "tested", "state", "unchecked", "ready", "next"]
DEMO_KEYS = ["version", "needs", "state", "system"]
#: What `version --json` gains.
VERSION_ADDED = ("poisson_prove", "poisson_trace", "poisson_tasks", "poisson_break", "poisson_labs_demo")

#: Every verb of the five tools' releases and `main` branches, read from each tool's own source.
#: F2.46: none is ever the lab's way into a tool.
TOOL_VERBS = {
    "poisson-prove": ("init", "sweep", "diff", "check", "report", "paired", "serve", "inspect", "runs", "ui", "where"),
    "poisson-trace": ("init", "runs", "name", "where", "compare", "fix-check", "changes", "import", "doctor",
                      "handover", "ui", "report"),
    "poisson-break": ("init", "doctor", "hunt", "confirm", "findings", "replay", "recheck", "catalog"),
    "poisson-tasks": ("init", "generate", "run", "card", "verify", "export", "doctor"),
    UPSTREAM: ("deploy", "downstream"),
}  # fmt: skip

#: The made-up world's versions. Odd numbers, as in `f2_support`, so one read from this machine
#: shows.
VERSIONS = {"poisson-prove": "0.9.3", "poisson-trace": "0.3.5", "poisson-tasks": "0.7.1", "poisson-break": "0.5.9"}
FLOORS = {UPSTREAM: "0.1.0", "poisson-prove": "0.5.1", "poisson-trace": "0.1.3", "poisson-tasks": "0.5.5",
          "poisson-break": "0.2.7"}  # fmt: skip
DEMO_VERSION = "0.1.7"
DEMO_SYSTEM = "airline-agents"
TAPES_A_SIDE = 6

S2 = sys.version_info >= (3, 14)
#: These tests are held on 3.11 to 3.13; on 3.14 only the tests of Python 3.14 run (F2.39 and its
#: lines).
not_on_3_14 = pytest.mark.skipif(S2, reason="held on Python 3.11 to 3.13; 3.14 runs its own tests")
only_on_3_14 = pytest.mark.skipif(not S2, reason="reached only on Python 3.14 or later")


def python_version() -> str:
    return platform.python_version()


def below(version: str) -> str:
    """A version lower than this one, in the tested-with table's form."""
    return "0.0.0.1" if version != "0.0.0.1" else "0.0.0.0.1"


def above(version: str) -> str:
    """A version higher than this one, in the tested-with table's form."""
    return f"{int(version.split('.')[0]) + 7}.0.2"


# --- what is made up ------------------------------------------------------------------------------


@dataclass
class Script:
    """A stand-in for a tool's script in the environment's script folder.

    `says` is the first line it prints (`None`: the tool's name and installed version, as the
    four tools print today). With `record`, each run is written to the harness's file with its
    arguments, its environment, its folder and what its standard input is."""

    says: str | None = None
    code: int = 0
    sleep: float = 0
    record: bool = False
    there: bool = True
    mode: int = 0o755
    interpreter: str | None = None


@dataclass
class Demo:
    """The demo as installed: its version, its manifest and how many of the tapes it names are
    missing. `manifest`: `ok`, `none`, `not json`, `another schema`, `a list`. `misplaced`: that
    many of a side's tapes lie in the demo's own folder, beside the manifest, in place of the
    side's folder."""

    version: str = DEMO_VERSION
    system: Any = DEMO_SYSTEM
    manifest: str = "ok"
    missing: int = 0
    a_side: int = TAPES_A_SIDE
    unreadable_tapes: bool = False
    misplaced: int = 0


def lab_requires(
    floors: Mapping[str, str] | None = None, *, demo: str = DEMO_VERSION, markers: Sequence[str] = MARKED
) -> list[str]:
    """The lab's `Requires-Dist` as its metadata writes it (F1.21), with made-up floors: sixteen
    lines, the twelve requirements and the four extras' four."""
    held = {**FLOORS, **(floors or {})}
    lines = [f"{UPSTREAM}>={held[UPSTREAM]}", "mcp>=2.3,<3"]
    lines += [f"{name}>={floor}" for name, floor in HARNESS.items()]
    for name in TOOLS[:4]:
        lines.append(f"{name}>={held[name]}" + (f"; {MARKER}" if name in markers else ""))
    lines.append(f"{DEMO}=={demo}")
    lines += EXTRA_LINES
    assert len(lines) == 16
    return lines


def _dist(folder: Path, name: str, version: str, requires: Sequence[str] = (), installer: str | None = None) -> Path:
    info = folder / f"{name.replace('-', '_')}-{version}.dist-info"
    info.mkdir(exist_ok=True)
    text = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"
    text += "".join(f"Requires-Dist: {line}\n" for line in requires)
    (info / "METADATA").write_text(text, encoding="utf-8")
    (info / "RECORD").write_text("", encoding="utf-8")
    if installer is not None:
        (info / "INSTALLER").write_text(installer + "\n", encoding="utf-8")
    return info


_RECORDING = """\
#!{python} -E
import json, os, sys, time
try:
    null = os.fstat(0).st_rdev == os.stat(os.devnull).st_rdev and os.fstat(0).st_ino == os.stat(os.devnull).st_ino
except OSError:
    null = None
with open({log!r}, "a", encoding="utf-8") as log:
    log.write(json.dumps({{"tool": {name!r}, "argv": sys.argv, "env": dict(os.environ), "cwd": os.getcwd(),
                          "stdin_null": null}}) + "\\n")
if {says!r}:
    print({says!r}, flush=True)
time.sleep({sleep!r})
sys.exit({code!r})
"""


def write_script(box: Any, name: str, version: str | None, script: Script | None) -> None:
    """Put a tool's stand-in script in the script folder, or take it away."""
    path = Path(box.env.scripts) / name
    path.unlink(missing_ok=True)
    script = script or Script()
    if version is None or not script.there:
        return
    says = f"{name} {version} (stand-in)" if script.says is None else script.says
    if script.record:
        text = _RECORDING.format(python=box.env.python, log=str(tool_log(box)), name=name, says=says,
                                 sleep=script.sleep, code=script.code)  # fmt: skip
    else:
        text = f"#!/bin/sh\nprintf '%s\\n' '{says}'\n"
        if script.sleep:
            text += f"exec /bin/sleep {script.sleep}\n"
        text += f"exit {script.code}\n"
    if script.interpreter is not None:
        text = f"#!{script.interpreter}\n" + text.split("\n", 1)[1]
    path.write_text(text, encoding="utf-8")
    path.chmod(script.mode)


def tool_log(box: Any) -> Path:
    return Path(box.harness) / "tools.jsonl"


def tool_runs(box: Any) -> list[dict[str, Any]]:
    """Each run of a recording stand-in since the log was last cleared."""
    log = tool_log(box)
    if not log.exists():
        return []
    runs = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    for run in runs:  # what Python itself adds to its own environment at start, on macOS and in the C locale
        for added in ("__CF_USER_TEXT_ENCODING", "LC_CTYPE"):
            run["env"].pop(added, None)
    return runs


def real_form() -> str:
    """The installer's form for the environment the tests themselves run in, when nothing is
    made up."""
    from importlib import metadata

    try:
        said = (metadata.distribution(LAB).read_text("INSTALLER") or "").strip()
    except metadata.PackageNotFoundError:
        said = ""
    return "uv" if said == "uv" else "pip"


def demo_folder(box: Any) -> Path:
    return Path(box.harness) / "installed" / DEMO_PACKAGE


def tape_name(at: int) -> str:
    """A tape's file name as the demo's manifest writes it: a bare name, the same on both sides."""
    return f"{at:016x}-{1171197225 + at}.jsonl.gz"


def _demo(folder: Path, demo: Demo) -> None:
    """The demo as its wheel lays it down: `demo.json` beside `tapes/base` and `tapes/change`. The
    manifest names each tape by its bare file name under its side, and each side's `tree` is an
    object, the change side's with the digest of its patch."""
    _dist(folder, DEMO, demo.version)
    package = folder / DEMO_PACKAGE
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    commit, patch = "0" * 40, hashlib.sha256(b"the planted change\n").hexdigest()
    sides: dict[str, Any] = {}
    left_out, misplaced = demo.missing, demo.misplaced
    for side in ("base", "change"):
        tapes = []
        (package / "tapes" / side).mkdir(parents=True)
        for at in range(demo.a_side):
            file = tape_name(at)
            body = f'{{"tape": "{side}-{at}"}}\n'.encode()
            tapes.append({"file": file, "sha256": hashlib.sha256(body).hexdigest()})
            if left_out:
                left_out -= 1
                continue
            where = package / "tapes" / side / file
            if misplaced:
                misplaced -= 1
                where = package / file
            where.write_bytes(body)
            if demo.unreadable_tapes:
                where.chmod(0)
        tree = {"commit": commit} if side == "base" else {"commit": commit, "patch_sha256": patch}
        sides[side] = {"tree": tree, "count": demo.a_side, "tapes": tapes}
    manifest = {
        "schema": "poisson.demo/1",
        "system": demo.system,
        "source": {"repo": "example/airline", "commit": commit},
        "scenarios": ["refund_request"],
        "replicates": demo.a_side,
        "sides": sides,
        "change": {"label": "a planted change", "file": "prompts/refunds.md", "patch_sha256": patch},
    }
    file = package / "demo.json"
    if demo.manifest == "ok":
        file.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    elif demo.manifest == "not json":
        file.write_text("F5MARK is not JSON {", encoding="utf-8")
    elif demo.manifest == "another schema":
        file.write_text(json.dumps({**manifest, "schema": "poisson.demo/2"}) + "\n", encoding="utf-8")
    elif demo.manifest == "a list":
        file.write_text("[]\n", encoding="utf-8")
    else:
        assert demo.manifest == "none", demo.manifest


_UNSET: Any = object()


def fill(
    box: Any,
    folder: Path,
    *,
    upstream: str | None,
    tools: Mapping[str, str | None] | None = None,
    floors: Mapping[str, str] | None = None,
    tested: Mapping[str, Any] | None = None,
    requires: Sequence[str] | None = None,
    lab: bool = True,
    installer: str | None = "pip",
    needs: Mapping[str, Sequence[str]] | None = None,
    scripts: Mapping[str, Script] | None = None,
    demo: Demo | None = _UNSET,
    demo_needs: str = DEMO_VERSION,
    markers: Sequence[str] = MARKED,
    tokenizer: bool | str = True,
) -> None:
    """Make up the one install's part of what is installed, in the folder `Box.world` just made.

    - `tools`: a tool's installed version, or `None` for not installed. Unnamed: `VERSIONS`.
    - `floors`: the floors the lab's metadata carries. Unnamed: `FLOORS`.
    - `tested`: the lab's tested-with table. Unnamed: each package's installed version.
    - `requires`: the lab's `Requires-Dist` lines whole, in place of `lab_requires`'s.
      `lab=False`: the lab has no installed metadata at all.
    - `installer`: what the lab's `INSTALLER` file says; `None` for no file.
    - `needs`: a tool's own `Requires-Dist` lines.
    - `scripts`: a tool's stand-in script. Unnamed: one that prints its name and version.
    - `demo`: the demo as installed, or `None`. `demo_needs`: the version the lab pins.
    - `tokenizer`: whether Tasks' tokenizer file is among its installed files. `"unreadable"`: it
      is there and cannot be opened. `"elsewhere"`: a file of its name lies in Tasks' package
      folder, outside `data/`.
    """
    installed: dict[str, str | None] = {**VERSIONS, **(tools or {}), UPSTREAM: upstream}
    held = {**FLOORS, **(floors or {})}
    for name in TOOLS:
        version = installed[name]
        if version is not None:
            _dist(folder, name, version, (needs or {}).get(name, ()))
            if name != UPSTREAM:  # the tool's own package, so that an import of it would be seen
                package = folder / name.replace("-", "_")
                package.mkdir()
                (package / "__init__.py").write_text(f"__version__ = {version!r}\n", encoding="utf-8")
            if name == "poisson-tasks" and tokenizer:
                file = folder.joinpath(*TOKENIZER) if tokenizer != "elsewhere" else folder / TOKENIZER[0] / TOKENIZER[-1]
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(b"a stand-in for the tokenizer file\n")
                if tokenizer == "unreadable":
                    file.chmod(0)
        write_script(box, name, version, (scripts or {}).get(name))
    if lab:
        lines = lab_requires(held, demo=demo_needs, markers=markers) if requires is None else list(requires)
        _dist(folder, LAB, _lab_version(), lines, installer)
    the_demo = Demo() if demo is _UNSET else demo
    if the_demo is not None:
        _demo(folder, the_demo)
    sdk = next((p.name.split("-")[1].removesuffix(".dist-info") for p in folder.glob("mcp-*.dist-info")), "2.6.1")
    # A tool that is not installed is tested with a version above its floor, so that a floor
    # read from the tested-with table in place of the metadata shows.
    table: dict[str, Any] = {name: (installed[name] if _readable(installed[name]) else above(held[name])) for name in TOOLS}
    table.update({SDK: sdk, DEMO: demo_needs, "opentelemetry-api": "1.46.1", "opentelemetry-sdk": "1.46.1",
                  "httpx": "0.29.0", "requests": "2.34.2", "openai": "3.65.0", "anthropic": "2.14.0",
                  "python": ("3.11", "3.12", "3.13")})  # fmt: skip
    table.update(tested or {})
    (folder / "_tested.py").write_text(
        '"""The made-up tested-with table of F2\'s tests."""\n\nTESTED = ' + repr(table) + "\n", encoding="utf-8"
    )


def as_built(box: Any) -> None:
    """Nothing is made up: every tool this Python really has installed answers with its real
    version from the script folder, and one it does not have has no script."""
    from importlib import metadata

    the_lab_as_installed()
    for name in TOOLS:
        try:
            version: str | None = metadata.version(name)
        except metadata.PackageNotFoundError:
            version = None
        write_script(box, name, version, None)


def the_lab_as_installed() -> None:
    """A test that makes nothing up reads the lab's own requirements from the Python that runs
    the tests. So that Python must hold the lab installed from the tree under test, and not a
    lab left there from another checkout or none at all: otherwise the test fails here, saying
    so, and never by what some other tree's requirements happen to be."""
    import tomllib
    from importlib import metadata

    import poisson_labs
    from packaging.requirements import Requirement

    fix = "install the tree under test into the Python that runs the tests: pip install --no-deps -e ."
    try:
        held = metadata.requires(LAB)
    except metadata.PackageNotFoundError:
        pytest.fail(f"poisson-labs is not installed in this Python, so nothing of it can be read as built; {fix}", pytrace=False)
    project = Path(poisson_labs.__file__).resolve().parents[2] / "pyproject.toml"
    if not project.is_file():
        return  # the package is not run from a source tree: what is installed is what is tested
    written = tomllib.loads(project.read_text(encoding="utf-8"))["project"]["dependencies"]
    plain = sorted(str(Requirement(line)) for line in held or [] if "extra ==" not in line)
    if plain != sorted(str(Requirement(line)) for line in written):
        pytest.fail(f"the poisson-labs installed in this Python is not the tree under test's ({project.parent}); {fix}", pytrace=False)


def _readable(version: str | None) -> bool:
    return version is not None and version.replace(".", "").isdigit()


def _lab_version() -> str:
    try:
        import poisson_labs

        return str(poisson_labs.__version__)
    except Exception:  # noqa: BLE001 - without the package there is no version to write
        return "0.0.0"


#: Whether the lab under test is a pre-release. A printed command that installs the lab itself
#: carries `--pre` (uv's `--prerelease allow`) exactly then.
LAB_PRE = Version(_lab_version()).is_prerelease


def fresh_env(box: Any, *, receipt: bool = False) -> None:
    """Give a box a Python environment of its own, so a test may change the script folder or
    the environment's top (uv's tool receipt) without touching the run's shared one. The
    world must be made (again) after this."""
    from f2_support import make_env

    box.env = make_env(box.root / "env5" / "env")
    if receipt:
        (box.env.top / "uv-receipt.toml").write_text(
            '[tool]\nrequirements = [{ name = "poisson-labs" }]\n', encoding="utf-8"
        )


def decoys(box: Any) -> Path:
    """Put a `poisson-NAME` for every tool first on PATH, each leaving a mark when it is run."""
    log = Path(box.harness) / "decoys.log"
    for name in TOOLS:
        decoy = Path(box.bin) / name
        decoy.write_text(f"#!/bin/sh\nprintf '%s %s\\n' '{name}' \"$*\" >> '{log}'\nprintf '%s\\n' '{name} 66.6.6'\n",
                         encoding="utf-8")  # fmt: skip
        decoy.chmod(0o755)
    return log


# --- the value of a line -------------------------------------------------------------------------


def tool_value(state: str, name: str, *, found: str | None = None, floor: str = "", tested: str = "",
               needs: str = "", other: str | None = None, other_name: str = "", why: str = "start",
               said: str = "") -> str:  # fmt: skip
    """The value of `doctor`'s line for one tool. Graph's `downstream:` part is not in it."""
    if state == "ok":
        return f"{found}"
    if state == "newer_than_tested":
        return f"{found} · newer than this poisson-labs was tested with ({tested})"
    if state == "missing":
        return f"not installed · poisson-labs needs {floor} or later"
    if state == "wrong_python":
        return f"not installed · {PRODUCT[name]} needs Python 3.11 to 3.13, and this is {python_version()}"
    if state == "unreadable_version":
        return "a version that could not be read"
    if state == "too_old":
        return f"{found} · poisson-labs needs {floor} or later"
    if state == NOT_SET_UP:
        return f"{found} · its tokenizer is not fetched yet. only poisson tasks needs it: the demo, the dashboard and your coding agent's tools run without it. run: {TASKS_SET_UP}"
    if state == "no_fit":
        if other is None:
            return f"{found} · it needs {needs}, and {other_name} is not installed"
        return f"{found} · it needs {needs}, and {other} is installed"
    assert state == "no_start", state
    tail = {"start": "its command did not start", "time": "its command did not answer in 60 seconds",
            "version": f"its command answered with another version ({said})"}[why]  # fmt: skip
    return f"{found} · {tail}"


def demo_value(state: str, *, found: str | None = None, needs: str = DEMO_VERSION, system: str | None = DEMO_SYSTEM,
               missing: int = 0, total: int = 2 * TAPES_A_SIDE) -> str:  # fmt: skip
    if state == "ok":
        return f"{found} · {system}, every recorded reply present" if system else f"{found} · every recorded reply present"
    if state == "missing":
        return f"not installed · poisson-labs needs poisson-labs-demo {needs}"
    if state == "wrong_version":
        return f"{found} · poisson-labs needs exactly {needs}"
    if state == "unreadable":
        return f"{found} · its manifest could not be read"
    assert state == "incomplete", state
    return f"{found} · {missing} of {total} recorded replies are missing"


LAB_UNREADABLE = "its requirements could not be read"

# --- the one next step, in the installer's form ---------------------------------------------------

FORMS = ("pip", "uv", "uv tool")
#: How a test makes each form: the lab's `INSTALLER`, and whether uv's receipt is there.
MADE_BY: dict[str, tuple[str | None, bool, str]] = {
    "INSTALLER says pip": ("pip", False, "pip"),
    "no INSTALLER": (None, False, "pip"),
    "INSTALLER says another word": ("conda", False, "pip"),
    "INSTALLER says uv": ("uv", False, "uv"),
    "uv's tool receipt": ("uv", True, "uv tool"),
    "uv's tool receipt beside an INSTALLER of pip": ("pip", True, "uv tool"),
}
JSON_INSTALLER = {"INSTALLER says pip": "pip", "no INSTALLER": "other", "INSTALLER says another word": "other",
                  "INSTALLER says uv": "uv", "uv's tool receipt": "uv tool",
                  "uv's tool receipt beside an INSTALLER of pip": "uv tool"}  # fmt: skip
#: The states whose `uv tool` form carries `--reinstall`, the lab's own among them.
REINSTALLS = ("unreadable_version", "no_start", "demo_unreadable", "demo_incomplete", "lab")


def lab_install(form: str, *, pre: bool, pip_flags: str = "--upgrade", reinstall: bool = False,
                python: bool = False) -> str:  # fmt: skip
    """The command that installs `poisson-labs` itself, in one of the three forms."""
    if form == "uv tool":
        return ("uv tool install --force" + (" --reinstall" if reinstall else "") + (" --python 3.13" if python else "")
                + (" --prerelease allow" if pre else "") + " poisson-labs")  # fmt: skip
    if python:
        if form == "pip":
            return ("python3.13 -m venv .venv-poisson && .venv-poisson/bin/pip install"
                    + (" --pre" if pre else "") + " poisson-labs")  # fmt: skip
        return ("uv venv --python 3.13 .venv-poisson && uv pip install --python .venv-poisson"
                + (" --prerelease allow" if pre else "") + " poisson-labs")  # fmt: skip
    flag = (" --pre" if form == "pip" else " --prerelease allow") if pre else ""
    return f"{'pip' if form == 'pip' else 'uv pip'} install {pip_flags}{flag} poisson-labs"


def _one(form: str, kind: str, pip_arguments: str, *, pre: bool) -> str:
    """A command that installs one requirement: pip's arguments, `uv pip`'s the same, and in a
    `uv tool` environment the tool's own reinstall."""
    if form == "uv tool":
        return lab_install(form, pre=pre, reinstall=kind in REINSTALLS)
    return f"{'pip' if form == 'pip' else 'uv pip'} install {pip_arguments}"


def _q(name: str, op: str, version: str) -> str:
    return f'"{name}{op}{version}"'


def step(kind: str, form: str = "pip", *, pre: bool = LAB_PRE, name: str = "", floor: str = "", found: str = "",
         other: str = "", other_found: str | None = None, both: Sequence[str] = (), needs: str = DEMO_VERSION) -> str:  # fmt: skip
    """The text after `not ready` and two spaces, for one of the three forms: each tool's and
    the demo's steps, and the three older lines that name a command (`upstream`, `sdk`,
    `newer`)."""
    if kind == "missing":
        return f"{name} is needed. run: " + _one(form, kind, _q(name, ">=", floor), pre=pre)
    if kind == "wrong_python":
        who = " and ".join(both)
        verb = "need" if len(both) > 1 else "needs"
        return f"{who} {verb} Python 3.11 to 3.13. run: {lab_install(form, pre=pre, python=True)}"
    if kind == "unreadable_version":
        return (f"{name}'s version could not be read. run: "
                + _one(form, kind, "--force-reinstall " + _q(name, ">=", floor), pre=pre))  # fmt: skip
    if kind == "too_old":
        return f"{name} {floor} or later is needed. run: " + _one(form, kind, "--upgrade " + _q(name, ">=", floor), pre=pre)
    if kind == "no_fit":
        beside = f"does not fit beside {other} {other_found}" if other_found is not None else f"does not fit without {other}"
        return f"{name} {found} {beside}. run: {lab_install(form, pre=pre)}"
    if kind == "no_start":
        return f"{name} {found} does not start. run: " + _one(form, kind, "--force-reinstall " + _q(name, "==", found), pre=pre)
    if kind == "demo_missing":
        return "the demo is needed. run: " + _one(form, kind, _q(DEMO, "==", needs), pre=pre)
    if kind == "demo_wrong_version":
        return f"the demo {needs} is needed. run: " + _one(form, kind, _q(DEMO, "==", needs), pre=pre)
    if kind in ("demo_unreadable", "demo_incomplete"):
        return "the demo could not be read. run: " + _one(form, kind, "--force-reinstall " + _q(DEMO, "==", needs), pre=pre)
    if kind == "lab":
        return ("poisson-labs could not be read. run: "
                + lab_install(form, pre=pre, pip_flags="--force-reinstall", reinstall=True))  # fmt: skip
    if kind == "upstream":  # the older lines, as `test_f2_doctor.py` has them
        return ("poisson-graph with its downstream package is needed. run: "
                + _one(form, kind, "--upgrade poisson-graph", pre=pre))  # fmt: skip
    if kind == "sdk":
        return "the mcp sdk at version 2 is needed. run: " + _one(form, kind, '"mcp>=2.3,<3"', pre=pre)
    assert kind == "newer", kind
    return "the record of this checkout was written by a newer poisson-labs. run: " + lab_install(form, pre=pre)


def tool_next(kind: str, form: str = "pip", **how: Any) -> str:
    """A tool's one command, as its entry in `doctor --json` holds it: the command of its step,
    in the installer's form."""
    return step(kind, form, **how).split(" run: ", 1)[1]


def tool_entry(version: str | None, floor: str | None, tested: str | None, state: str = "ok", *,
               unchecked: Sequence[str] = (), next: str | None = None) -> dict[str, Any]:  # fmt: skip
    """One tool's entry in `doctor --json`, its seven fields in order."""
    ready = state in READY_STATES
    assert (next is None) is ready, (state, next)
    return {"version": version, "floor": floor, "tested": tested, "state": state, "unchecked": list(unchecked),
            "ready": ready, "next": next}  # fmt: skip


def through_line(kind: str, word: str, form: str = "pip", *, pre: bool = LAB_PRE, floor: str = "", found: str | None = None) -> str:
    """The pass-through's line, on standard error, when a tool cannot be run."""
    name = WORDS[word]
    if kind == "missing":
        return f"poisson: {word} is not installed here. run: " + _one(form, "missing", _q(name, ">=", floor), pre=pre)
    if kind == "wrong_python":
        return (f"poisson: {word} needs Python 3.11 to 3.13, and this is {python_version()}. run: "
                + lab_install(form, pre=pre, python=True))  # fmt: skip
    assert kind == "no_start", kind
    pin = _q(name, "==", found) if found is not None else _q(name, ">=", floor)
    return f"poisson: {word} could not be started. run: " + _one(form, "no_start", "--force-reinstall " + pin, pre=pre)


#: `poisson --help`'s line for a tool word.
def help_line(word: str) -> str:
    return rf"^\s+poisson {word} …\s{{2,}}{PRODUCT[WORDS[word]]}'s own commands \({WORDS[word]}\)$"


# --- running a tool word, with the person's own standard input -------------------------------------

#: A stand-in tool for the pass-through: it writes down exactly what it was started with,
#: then does what the environment tells it, so the same file run directly and through the lab
#: can be compared byte for byte.
ECHO = """\
#!{python} -E
import json, os, signal, sys, time
record = {{"tool": {name!r}, "argv": sys.argv, "env": dict(os.environ), "cwd": os.getcwd(), "pid": os.getpid(),
          "tty": os.isatty(1)}}
if os.environ.get("F5_READ"):
    record["stdin"] = sys.stdin.buffer.read().decode("utf-8", "replace")
with open({log!r}, "a", encoding="utf-8") as log:
    log.write(json.dumps(record) + "\\n")
sys.stdout.write("out of {name}: " + json.dumps(sys.argv[1:]) + "\\n")
sys.stdout.write(os.environ.get("F5_OUT", ""))
sys.stdout.flush()
sys.stderr.write(os.environ.get("F5_ERR", ""))
sys.stderr.flush()
if os.environ.get("F5_WAIT"):
    def stop(*_):
        sys.stdout.write("{name} was interrupted\\n")
        sys.stdout.flush()
        os._exit(int(os.environ.get("F5_INT_EXIT", "130")))
    signal.signal(signal.SIGINT, stop)
    open(os.environ["F5_WAIT"], "w").close()
    time.sleep(60)
    os._exit(99)
sys.exit(int(os.environ.get("F5_EXIT", "0")))
"""


def echo_tools(box: Any) -> None:
    """Put the pass-through's stand-in in the script folder for all five tools."""
    for name in TOOLS:
        path = Path(box.env.scripts) / name
        path.unlink(missing_ok=True)
        path.write_text(ECHO.format(python=box.env.python, name=name, log=str(tool_log(box))), encoding="utf-8")
        path.chmod(0o755)


@dataclass
class Through:
    code: int
    out: bytes
    err: bytes
    took: float = 0.0
    runs: list[dict[str, Any]] = field(default_factory=list)
    pid: int = 0


def run_bytes(box: Any, command: Sequence[str], *, env: Mapping[str, str] | None = None, given: bytes | None = None,
              cwd: Path | None = None, interrupt: bool = False, timeout: float = 60) -> Through:  # fmt: skip
    """Run an argument list in the box with standard input a pipe holding `given` (or closed),
    and say exactly what came out. With `interrupt`, the process is sent Ctrl-C's signal once
    the stand-in tool says it is waiting."""
    tool_log(box).unlink(missing_ok=True)
    for file in (box.audit_file, box.modules_file):
        file.unlink(missing_ok=True)
    box.audit_file.write_text("", encoding="utf-8")
    environ = box.environ(env)
    waiting = Path(box.harness) / "waiting"
    waiting.unlink(missing_ok=True)
    if interrupt:
        environ["F5_WAIT"] = str(waiting)
    began = time.monotonic()
    child = subprocess.Popen(
        list(command), cwd=str(box.project if cwd is None else cwd), env=environ,
        stdin=subprocess.PIPE if given is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )  # fmt: skip
    if interrupt:
        until = time.monotonic() + 30
        while not waiting.exists() and child.poll() is None and time.monotonic() < until:
            time.sleep(0.02)
        assert waiting.exists(), "the stand-in tool never started waiting"
        child.send_signal(signal.SIGINT)
    try:
        out, err = child.communicate(given, timeout=20 if interrupt else timeout)
    except subprocess.TimeoutExpired:
        child.kill()  # this test's own process, by its id
        out, err = child.communicate()
        pytest.fail(f"the command did not end: {out!r} {err!r}", pytrace=False)
    return Through(child.returncode, out, err, time.monotonic() - began, tool_runs(box), child.pid)


def through(box: Any, word: str, *args: str, form: str = "script", **how: Any) -> Through:
    """`poisson WORD ARGS…`, as the script, as `python -m poisson_labs`, or as `main(ARGS)`."""
    return run_bytes(box, box.command(form, (word, *args)), **how)


def direct(box: Any, word: str, *args: str, **how: Any) -> Through:
    """The tool's own script, run directly."""
    return run_bytes(box, [str(Path(box.env.scripts) / WORDS[word]), *args], **how)


def replaced(box: Any) -> list[list[str]]:
    """The argument list of each `os.exec` the last run made, with the file it named first."""
    found = []
    for event in box.audit("program"):
        if event["event"] == "os.exec":
            file, argv = event["args"][0], event["args"][1]
            found.append([str(file), *(str(a) for a in argv)])
    return found


def children(box: Any) -> list[list[str]]:
    """Each program the last run started as a child process (never `os.exec`)."""
    started = []
    for event in box.audit("program"):
        if event["event"] in ("subprocess.Popen", "os.posix_spawn", "os.spawn"):
            given = event["args"][1] if len(event["args"]) > 1 else None
            started.append([str(a) for a in given] if isinstance(given, list) else [str(given)])
        elif event["event"] in ("os.system", "os.fork", "os.forkpty", "pty.spawn", "os.startfile"):
            started.append([event["event"]])
    return started
