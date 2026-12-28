"""The one install's part of F1's tests (F1.21 to F1.39): one `pip install poisson-labs` brings
the five tools and the demo.

- **The letters.** The versions U, P, T, K, B, D and L are held in `f1_versions.json`, each
  `null` until that release is final on PyPI. A test that needs one fails and says which it
  waits on.
- **What is fixed without a letter**: the thirteen names, the form of each bound, the one
  marker, the four extras.
- **Stand-in wheels.** Until each tool has the release the one install needs and the demo
  wheel exists, the install and end-to-end tests are shown passing on an index of stand-ins,
  made here: one small wheel for each tool and the demo, each saying in its summary that it is
  a stand-in. `stand_ins_in` finds them again, and F1.39 fails while one is installed. A
  stand-in is never a release.

Settings, beside F1's own (`f1_support.py`):

- `POISSON_LABS_LETTERS`: a letters file to read in place of `f1_versions.json`. Only for a run
  against stand-ins; at a release it is unset, and F1.39 fails if it is set.
- `POISSON_LABS_PYTHON_3_14`: the Python 3.14 that F1.27 and F1.36 install into. Unset:
  `python3.14` on PATH.
"""

from __future__ import annotations

import ast
import base64
import hashlib
import json
import os
import shutil
import sys
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

import f1_support as s
from f1_support import Env, Lab

HERE = Path(__file__).resolve().parent
LETTERS_FILE = HERE / "f1_versions.json"

UPSTREAM, SDK, PROVE, TRACE, TASKS, BREAK, DEMO = (
    "poisson-graph", "mcp", "poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "poisson-labs-demo",
)  # fmt: skip
#: The open harness's six requirements, each a floor and no cap. The sixth records the steps of an
#: agent on the plain OpenAI client.
HARNESS = {"opentelemetry-api": ">=1.45", "opentelemetry-sdk": ">=1.45", "httpx": ">=0.29", "requests": ">=2.34.2",
           "openai": ">=3.60", "openinference-instrumentation-openai": ">=0.1.61"}  # fmt: skip
#: The plain install's thirteen requirements, in the order the project file writes them.
THIRTEEN = (UPSTREAM, SDK, *HARNESS, PROVE, TRACE, TASKS, BREAK, DEMO)
TOOLS = (PROVE, TRACE, TASKS, BREAK, UPSTREAM)
LETTER_OF = {UPSTREAM: "U", PROVE: "P", TRACE: "T", TASKS: "K", BREAK: "B", DEMO: "D"}
#: The one that carries the marker: on Python 3.14 the plain install leaves it out.
MARKED = (TASKS,)
MARKER = 'python_version < "3.14"'
#: The four extras, each bringing one package at a floor.
EXTRAS = {"anthropic": ("anthropic", ">=2.14.0"), "openai": ("openai", ">=3.59.0"), "deepeval": ("deepeval", ">=4.3"),
          "ragas": ("ragas", ">=0.4")}  # fmt: skip
#: The tested-with table's rows, top to bottom, and `TESTED`'s keys beside `python`: the
#: thirteen and `anthropic`. `openai` is one of the thirteen; `deepeval` and `ragas` have no row.
ROWS = (*THIRTEEN, "anthropic")
SCRIPTS = {PROVE: "poisson-prove", TRACE: "poisson-trace", TASKS: "poisson-tasks", BREAK: "poisson-break",
           UPSTREAM: "poisson-graph"}  # fmt: skip
#: The tools' and the demo's import packages, as folders of a file's path. Graph's three
#: (poisson_upstream, poisson_upstream_git, poisson_upstream_downstream) are one folder,
#: `poisson_graph`.
TOOL_PACKAGES = ("poisson_prove", "poisson_trace", "poisson_tasks", "poisson_break", "poisson_graph",
                 "poisson_labs_demo")  # fmt: skip
STAND_IN = "A stand-in made by poisson-labs's tests. Not a release of the real package."
#: F1.13's words: Prove, Trace, Tasks and Break work now, so they are not on the list.
UNBUILT = ("chat", "dashboard", "Poisson Cloud", "login")


# --- the letters ----------------------------------------------------------------------------------


def letters_file() -> Path:
    given = s.setting("POISSON_LABS_LETTERS")
    return Path(given).resolve() if given else LETTERS_FILE


def letters() -> dict[str, str | None]:
    return dict(json.loads(letters_file().read_text(encoding="utf-8"))["letters"])


def at_least() -> dict[str, str]:
    return dict(json.loads(LETTERS_FILE.read_text(encoding="utf-8"))["at_least"])


def letter(name: str) -> str:
    """A letter filled in, or a plain failure saying what the test waits on."""
    held = letters().get(name)
    if held is None:
        pytest.fail(
            f"waiting: the letter {name} is not filled in yet ({letters_file().name}). It is filled in "
            "once that release is on PyPI as a final release.",
            pytrace=False,
        )
    return held


def wanted_lines() -> list[str]:
    """F1.21's seventeen lines, with the letters filled in."""
    return [
        f"{UPSTREAM}>={letter('U')}",
        "mcp>=2.3,<3",
        *(f"{name}{bound}" for name, bound in HARNESS.items()),
        f"{PROVE}>={letter('P')}",
        f"{TRACE}>={letter('T')}",
        f"{TASKS}>={letter('K')}; {MARKER}",
        f"{BREAK}>={letter('B')}",
        f"{DEMO}=={letter('D')}",
        *(f'{package}{bound}; extra == "{extra}"' for extra, (package, bound) in EXTRAS.items()),
    ]


def same_line(found: Requirement, wanted: str) -> bool:
    other = Requirement(wanted)
    return (canonicalize_name(found.name), found.specifier, str(found.marker or ""), found.extras, found.url) == (
        canonicalize_name(other.name), other.specifier, str(other.marker or ""), other.extras, other.url)  # fmt: skip


def plain_lines(wheel: s.Wheel) -> dict[str, Requirement]:
    """The plain install's requirements by name. A name twice is a failure."""
    found: dict[str, Requirement] = {}
    for one in wheel.requires:
        if s.for_an_extra(one):
            continue
        name = canonicalize_name(one.name)
        assert name not in found, f"{name} is required twice"
        found[name] = one
    return found


def tested(wheel: s.Wheel) -> dict[str, Any]:
    """`TESTED` from `poisson_labs/_tested.py` in the wheel, read as text and never run."""
    raw = wheel.files.get(f"{s.PACKAGE}/_tested.py")
    assert raw is not None, "the wheel holds no poisson_labs/_tested.py"
    for node in ast.parse(raw.decode("utf-8")).body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        if any(isinstance(target, ast.Name) and target.id == "TESTED" for target in targets):
            assert node.value is not None
            try:
                return dict(ast.literal_eval(node.value))
            except ValueError:
                pytest.fail("TESTED is not plain text: it is computed", pytrace=False)
    pytest.fail("poisson_labs/_tested.py assigns no TESTED", pytrace=False)


# --- stand-in wheels ------------------------------------------------------------------------------

_TOOL_CLI = '''"""A stand-in for {name}'s command, made by poisson-labs's tests."""

import platform
import signal
import sys
import time

NAME = {name!r}
VERSION = {version!r}
VERBS = {verbs!r}


def main():
    args = sys.argv[1:]
    if args[:1] == ["--version"]:
        print(f"{{NAME}} {{VERSION}} (stand-in, Python {{platform.python_version()}})")
        return 0
    if args[:1] in (["--help"], ["-h"]):
        print(f"{{NAME}} [--version] VERB ...\\n\\n  the verbs: {{', '.join(VERBS)}}\\n  a stand-in, made by poisson-labs's tests.")
        return 0
    if not args:
        if {bare_fails!r}:
            sys.stderr.write({bare_line!r} + "\\n")
            return 2
        if sys.stdin.isatty() and sys.stdout.isatty():
            signal.signal(signal.SIGINT, lambda *_: (print(f"\\n{{NAME}}: stopped"), sys.exit(130)))
            print(f"{{NAME}}: the stand-in's own app. Ctrl-C ends it.", flush=True)
            time.sleep(120)
            return 3
        sys.stderr.write("error: no verb given\\nnext: " + NAME + " --help\\n")
        return 2
    if args[0] not in VERBS:
        sys.stderr.write({bare_line!r} + "\\n" if {bare_fails!r} else f'error: "{{args[0]}}" is not a verb of {{NAME}}\\n')
        return 2
    print(f"{{NAME}} {{' '.join(args)}}: done (stand-in)")
    return 0
'''

VERBS = {
    PROVE: ("init", "sweep", "diff", "check", "report", "paired", "serve", "inspect", "runs", "ui", "where"),
    TRACE: ("init", "runs", "name", "where", "compare", "fix-check", "changes", "import", "doctor", "handover", "ui", "report"),
    BREAK: ("init", "doctor", "hunt", "confirm", "findings", "replay", "recheck", "catalog"),
    TASKS: ("init", "generate", "run", "card", "verify", "export", "doctor"),
    UPSTREAM: ("deploy", "downstream"),
}
UPSTREAM_LINE = "poisson-graph: the subcommands are deploy and downstream"


def _record(files: Mapping[str, bytes], info: str) -> bytes:
    lines = []
    for name, raw in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode()
        lines.append(f"{name},sha256={digest},{len(raw)}")
    return ("\n".join([*lines, f"{info}/RECORD,,", ""])).encode()


def _wheel(folder: Path, name: str, version: str, files: dict[str, bytes], *, requires: tuple[str, ...] = (),
           requires_python: str = ">=3.11", scripts: Mapping[str, str] | None = None) -> Path:  # fmt: skip
    file_name = name.replace("-", "_")
    info = f"{file_name}-{version}.dist-info"
    meta = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\nSummary: {STAND_IN}\nRequires-Python: {requires_python}\n"
    meta += "".join(f"Requires-Dist: {line}\n" for line in requires)
    files = dict(files)
    files[f"{info}/METADATA"] = meta.encode()
    files[f"{info}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: f1-stage-5-tests\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    if scripts:
        files[f"{info}/entry_points.txt"] = ("[console_scripts]\n" + "".join(f"{k} = {v}\n" for k, v in scripts.items())).encode()
    path = folder / f"{file_name}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as made:
        for one, raw in files.items():
            made.writestr(one, raw)
        made.writestr(f"{info}/RECORD", _record(files, info))
    return path


def tool_wheel(folder: Path, name: str, version: str, *, requires: tuple[str, ...] = (), requires_python: str = ">=3.11") -> Path:
    package = name.replace("-", "_")
    cli = _TOOL_CLI.format(name=name, version=version, verbs=VERBS[name], bare_fails=False, bare_line="")
    files = {f"{package}/__init__.py": f'"""A stand-in."""\n\n__version__ = {version!r}\n'.encode(), f"{package}/cli.py": cli.encode()}
    return _wheel(folder, name, version, files, requires=requires, requires_python=requires_python,
                  scripts={SCRIPTS[name]: f"{package}.cli:main"})  # fmt: skip


def upstream_wheel(folder: Path, real: Path, version: str) -> Path:
    """poisson-graph as its own wheel holds it, with a command that also answers `--version`.
    The packages are the real ones, so the lab runs on them."""
    with zipfile.ZipFile(real) as held:
        files = {one.filename: held.read(one) for one in held.infolist()
                 if not one.is_dir() and ".dist-info/" not in one.filename}  # fmt: skip
    wrap = (
        '"""A stand-in for poisson-graph\'s command that also answers --version."""\n\nimport sys\n\n\n'
        f"def main():\n    if sys.argv[1:2] == ['--version']:\n        print('poisson-graph {version} (stand-in)')\n"
        "        return 0\n    from poisson_graph.cli import main as real\n\n    return real()\n"
    )
    files["poisson_graph_stand_in.py"] = wrap.encode()
    return _wheel(folder, UPSTREAM, version, files, scripts={"poisson-graph": "poisson_graph_stand_in:main"})


def demo_wheel(folder: Path, version: str, *, a_side: int = 4) -> Path:
    files: dict[str, bytes] = {"poisson_labs_demo/__init__.py": b'"""A stand-in for the keyless demo. It runs nothing."""\n'}
    sides: dict[str, Any] = {}
    # As the demo's wheel lays it down: a tape is named by its bare file name, the same on both
    # sides, and lies in `tapes/<side>/`; a side's `tree` is an object.
    commit, patch = "0" * 40, hashlib.sha256(b"the planted change\n").hexdigest()
    for side in ("base", "change"):
        tapes = []
        for at in range(a_side):
            name = f"{at:016x}-{1171197225 + at}.jsonl.gz"
            raw = json.dumps({"stand_in": True, "side": side, "at": at}).encode() + b"\n"
            files[f"poisson_labs_demo/tapes/{side}/{name}"] = raw
            tapes.append({"file": name, "sha256": hashlib.sha256(raw).hexdigest()})
        tree = {"commit": commit} if side == "base" else {"commit": commit, "patch_sha256": patch}
        sides[side] = {"tree": tree, "count": a_side, "tapes": tapes}
    manifest = {"schema": "poisson.demo/1", "system": "airline-agents",
                "source": {"repo": "example/airline", "commit": commit}, "scenarios": ["refund_request"],
                "replicates": a_side, "sides": sides,
                "change": {"label": "a planted change", "file": "prompts/refunds.md", "patch_sha256": patch}}  # fmt: skip
    files["poisson_labs_demo/demo.json"] = (json.dumps(manifest, indent=2) + "\n").encode()
    return _wheel(folder, DEMO, version, files)


def stand_in_index(out: Path, base: Path, versions: Mapping[str, str], *, more: tuple[Path, ...] = ()) -> Path:
    """A folder of wheels to install from: everything in `base` (F1's folder of wheels) and in
    `more` but the real poisson-graph, and a stand-in for each tool and for the demo at the
    versions given. Of the stand-ins only Tasks' leaves Python 3.14 out."""
    out.mkdir(parents=True, exist_ok=True)
    real = None
    for folder in (base, *more):
        for wheel in sorted(folder.glob("*.whl")):
            if wheel.name.startswith("poisson_graph-"):
                real = wheel
                continue
            if not (out / wheel.name).exists():
                os.symlink(wheel, out / wheel.name)
    assert real is not None, f"{base} holds no poisson-graph wheel to make the stand-in from"
    prove, trace = versions[PROVE], versions[TRACE]
    tool_wheel(out, PROVE, prove)
    tool_wheel(out, TRACE, trace, requires=(f"{PROVE}>={prove}",))
    tool_wheel(out, TASKS, versions[TASKS], requires_python=">=3.11,<3.14")
    tool_wheel(out, BREAK, versions[BREAK], requires=(f"{PROVE}>={prove}", f"{TRACE}>={trace}"))
    upstream_wheel(out, real, versions[UPSTREAM])
    demo_wheel(out, versions[DEMO])
    return out


def stand_ins_in(env: Env) -> list[str]:
    """The installed distributions of an environment that are stand-ins."""
    code = (
        "import importlib.metadata as m, json;"
        "print(json.dumps(sorted(d.metadata['Name'] for d in m.distributions() "
        f"if (d.metadata['Summary'] or '') == {STAND_IN!r})))"
    )
    done = env.py("-c", code)
    assert done.code == 0, str(done)
    return list(json.loads(done.out))


# --- lane I and E: the index with the lab in it, and the other Pythons -----------------------------


def folder_index() -> Path | None:
    given = s.setting("POISSON_LABS_INDEX")
    if given is None or "://" in given:
        s.index_args()  # fails, and says so, when it is not set
        return None
    return Path(given).resolve()


def with_the_lab(lab: Lab) -> list[str]:
    """How an installer is pointed at an index that also holds this release of the lab and the
    one before it, so that `pip install --pre poisson-labs` by name has both to choose from
    (F1.27). At the release the index is PyPI and holds them already."""
    folder = folder_index()
    if folder is None:
        return s.index_args()

    def make() -> Path:
        made = lab.folder("index-with-the-lab")
        for wheel in sorted(folder.glob("*.whl")):
            if not wheel.name.startswith(f"{s.FILE_NAME}-"):
                os.symlink(wheel, made / wheel.name)
        shutil.copyfile(lab.wheel.path, made / lab.wheel.path.name)
        before = lab.previous()
        if not (made / before.name).exists():
            shutil.copyfile(before, made / before.name)
        return made

    return ["--no-index", "--find-links", str(lab.once("index-with-the-lab", make))]


def index_environ(lab: Lab) -> dict[str, str]:
    """The same, as the settings pip and uv read, so a command `doctor` prints can be run as it
    is printed."""
    args = with_the_lab(lab)
    if args[0] == "--index-url":
        return {"PIP_INDEX_URL": args[1], "UV_INDEX_URL": args[1]}
    # uv does not read UV_NO_INDEX from the environment: left at that, `uv tool install` asks PyPI
    # too and takes a newer release than the folder holds. UV_OFFLINE keeps it to the folder.
    return {"PIP_NO_INDEX": "1", "PIP_FIND_LINKS": args[2], "UV_NO_INDEX": "1", "UV_OFFLINE": "1",
            "UV_FIND_LINKS": args[2], "PIP_ONLY_BINARY": ":all:"}  # fmt: skip


def python_3_14() -> str:
    given = s.setting("POISSON_LABS_PYTHON_3_14") or shutil.which("python3.14")
    if given is None:
        pytest.fail("no Python 3.14: F1.27 and F1.36 install into a real one. Put python3.14 on PATH or set "
                    "POISSON_LABS_PYTHON_3_14.", pytrace=False)  # fmt: skip
    said = s.run([given, "-c", "import sys; print(sys.version_info[:2])"], env={"PATH": "/usr/bin:/bin"})
    assert said.out.strip() == "(3, 14)", f"{given} is not Python 3.14: {said.out}"
    return given


def venv_of(python: str, folder: Path) -> Env:
    """A fresh environment of another Python, with its own empty home folder."""
    folder.mkdir(parents=True, exist_ok=True)
    env = Env(folder / "env", s.new_home(folder))
    made = s.run([python, "-m", "venv", env.folder], env=env.environ(path_first=False))
    assert made.code == 0, f"the fresh environment could not be made\n{made}"
    return env


def requires_of(env: Env, name: str) -> list[str]:
    done = env.py("-c", "import importlib.metadata as m, json, sys; print(json.dumps(m.requires(sys.argv[1]) or []))", name)
    assert done.code == 0, str(done)
    return list(json.loads(done.out))


def running() -> str:
    return f"{sys.version_info.major}.{sys.version_info.minor}"


def final(version: str) -> bool:
    return s.is_final(version) and Version(version).local is None
