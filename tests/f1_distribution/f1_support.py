"""What F1's tests share: where the built files are, how they are read, the environments they are
installed into, and the stand-ins the tests make.

Nothing here reads the lab's source tree to learn what the package is. The wheel and the sdist
are read as data (lane U) or installed into a fresh environment (lane I). The one thing taken
from the source folder is a copy of it, to build from with markers planted (F1.5).

Three settings, all environment variables:

- `POISSON_LABS_DIST`: the folder holding the built wheel and sdist. Unset: `dist/` at the
  repo's root.
- `POISSON_LABS_INDEX`: where lane I's requirements and the build's own requirements come from.
  A folder of wheels (nothing else is asked, anywhere), or an index address at the release.
  Unset: the tests that need it fail and say so.
- `POISSON_LABS_PREVIOUS`: a folder holding the wheel of the release before this one (F1.18).
  Unset while the built version is 0.1.0a1: the 0.0.1 placeholder, stood in by `placeholder()`.
- `POISSON_LABS_SOURCE`: the folder the build was made from. Unset: the repo's root.
"""

from __future__ import annotations

import ast
import base64
import configparser
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from email.message import Message
from email.parser import BytesParser
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Any, NoReturn

import pytest
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CHILDREN = HERE / "f1_children"
RECORDS = HERE / "records"

# --- what the distribution is ---------------------------------------------------------------------

#: The distribution's name as PyPI holds it, and as a file name writes it.
NAME = "poisson-labs"
FILE_NAME = "poisson_labs"
PACKAGE = "poisson_labs"
#: F1.1. Each release changes this line and adds its row to `f1_releases.json`. The letter L of
#: `f1_versions.json` is not read here: it is the newest release already final on PyPI, so while
#: a release is being made it is still the one before it.
VERSION = "0.1.4"
SCRIPT = "poisson"
ENTRY_POINT = "poisson_labs.cli:main"
PYTHONS = ("3.11", "3.12", "3.13")
REQUIRES_PYTHON = ">=3.11"
#: F1.4. `U` is 0.1.0, the first poisson-graph release that holds the downstream package.
#: The change library's distribution is `poisson-graph` (it was named `poisson-upstream`, hence
#: the constant's name). F1.4, F1.8, F1.9 and F1.15 read it; for F1.15 it is the name always
#: among the requirements, and the lab's first two names are `poisson-graph` and `mcp`.
UPSTREAM = "poisson-graph"
UPSTREAM_BOUND = ">=0.1.0"
SDK = "mcp"
SDK_BOUND = ">=2.3,<3"
#: The two requirement names the lab started with. A name outside these was added later (F1.19).
STAGE_1 = frozenset({UPSTREAM, SDK})
#: The thirteen the plain install requires, and the one that carries the Python marker.
STAGE_5 = frozenset({UPSTREAM, SDK, "opentelemetry-api", "opentelemetry-sdk", "httpx", "requests", "openai",
                     "openinference-instrumentation-openai", "poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "poisson-labs-demo"})
MARKED = frozenset({"poisson-tasks"})
MARKER = 'python_version < "3.14"'
#: F1.16: the names that may carry an upper bound.
CAPPED = frozenset({SDK})
#: The one name required at one exact version: the demo's wheel, which the lab is released
#: beside. An exact version is no cap on a range, and it is on no list of caps.
PINNED = frozenset({"poisson-labs-demo"})
#: F1.9, for a one-install release: the environment holds all five tools and the demo;
#: `poissonlocal` is still absent.
OTHER_TOOLS = ("poissonlocal",)
ONE_INSTALL = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "poisson-labs-demo")
#: F1.7: the two packages of poisson-graph that F7 names.
UPSTREAM_PACKAGES = ("poisson_graph.downstream", "poisson_graph.map")
#: The 0.0.1 placeholder PyPI holds under the name.
PLACEHOLDER_VERSION = "0.0.1"

#: F1.2: no licence classifier beside the licence expression.
CLASSIFIERS = frozenset(
    {
        "Development Status :: 3 - Alpha",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
    }
)
#: F1.13: named by the README or the card's summary, each of these promises what is not built.
# Prove, Trace, Tasks and Break work now, so they are not on the list.
UNBUILT = ("chat", "dashboard", "Poisson Cloud", "login")
#: The chat and the dashboard work in 0.1.0a1, the first release that holds them, so from that
#: version on the two words may be said.
WORK_FROM = {"chat": "0.1.0a1", "dashboard": "0.1.0a1"}


def still_unbuilt(word: str, version: str) -> bool:
    """Whether a word of `UNBUILT` still promises what this version does not have."""
    return word not in WORK_FROM or Version(version) < Version(WORK_FROM[word])

#: Modules that open a connection or speak a network protocol (F1.7's "an HTTP client or a
#: network module"). A name here bars the module and everything under it.
NETWORK_MODULES = (
    "socket", "socketserver", "ssl", "http", "urllib.request", "ftplib", "smtplib", "smtpd",
    "poplib", "imaplib", "nntplib", "telnetlib", "xmlrpc", "asyncore", "asynchat",
)  # fmt: skip

#: Folder and file names that mark a test, an example, a fixture or the shared contract tests.
NOT_PACKAGED_PARTS = frozenset(
    {
        "tests", "test", "testing", "examples", "example", "fixtures", "fixture", "harness",
        "contract-tests", "contract_tests", "poisson_contract_tests", "records", "docs",
    }
)  # fmt: skip
NOT_PACKAGED_FILES = re.compile(r"^(test_.*\.py|.*_test\.py|conftest\.py)$")
COMPILED = frozenset(
    {".so", ".pyd", ".dylib", ".dll", ".o", ".a", ".lib", ".c", ".h", ".cc", ".cpp", ".pyx",
     ".pxd", ".pyc", ".pyo", ".rs", ".exe"}
)  # fmt: skip

#: What a key, a token or a home-folder path looks like (F1.5). Each is a kind and a pattern.
PRIVATE = (
    ("a key", re.compile(rb"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}")),
    ("a key", re.compile(rb"(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}")),
    ("a key", re.compile(rb"(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{30,}")),
    ("a key", re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("a token", re.compile(rb"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{20,}")),
    ("a token", re.compile(rb"(?<![A-Za-z0-9])github_pat_[A-Za-z0-9_]{20,}")),
    ("a token", re.compile(rb"(?<![A-Za-z0-9])pypi-AgE[A-Za-z0-9_-]{20,}")),
    ("a token", re.compile(rb"(?<![A-Za-z0-9])xox[abpors]-[A-Za-z0-9-]{10,}")),
    ("a token", re.compile(rb"(?<![A-Za-z0-9])hf_[A-Za-z0-9]{30,}")),
    ("a home-folder path", re.compile(rb"/Users/[^/\s\"'<>{}$]+")),
    ("a home-folder path", re.compile(rb"/home/[^/\s\"'<>{}$]+")),
    ("a home-folder path", re.compile(rb"[A-Za-z]:\\+Users\\+[^\\\s\"']+")),
)

#: The markers planted beside the package before a build (F1.5). None is a real key: each is
#: the kind's shape with a made-up body.
PLANTED_KEY = "sk-" + "f1planted0key0marker0AAAAAAAAAAAAAAAA"
PLANTED_TOKEN = "ghp" + "_f1plantedTokenMarker000000000000000"
PLANTED_HOME = "/Users/f1-planted-person/Documents/notes"
PLANTED_WORD = "F1-PLANTED-BESIDE-THE-PACKAGE"


def no_build(why: str) -> NoReturn:
    pytest.fail(f"no build: {why}", pytrace=False)


def setting(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None


# --- the built files -------------------------------------------------------------------------------


def dist_folder() -> Path:
    given = setting("POISSON_LABS_DIST")
    return Path(given).resolve() if given else REPO / "dist"


def source_folder() -> Path:
    given = setting("POISSON_LABS_SOURCE")
    return Path(given).resolve() if given else REPO


def headers(raw: bytes) -> Message:
    return BytesParser().parsebytes(raw)


def body(message: Message) -> str:
    payload = message.get_payload(decode=True)
    assert isinstance(payload, bytes)
    return payload.decode("utf-8")


@dataclass(frozen=True)
class Wheel:
    path: Path

    @cached_property
    def files(self) -> dict[str, bytes]:
        with zipfile.ZipFile(self.path) as held:
            return {one.filename: held.read(one) for one in held.infolist() if not one.is_dir()}

    @property
    def names(self) -> list[str]:
        return sorted(self.files)

    @cached_property
    def dist_info(self) -> str:
        folders = {name.split("/")[0] for name in self.files if name.split("/")[0].endswith(".dist-info")}
        assert len(folders) == 1, f"the wheel holds not one metadata folder: {sorted(folders)}"
        return folders.pop()

    def meta_file(self, name: str) -> bytes | None:
        return self.files.get(f"{self.dist_info}/{name}")

    @cached_property
    def metadata(self) -> Message:
        raw = self.meta_file("METADATA")
        assert raw is not None, "the wheel has no METADATA"
        return headers(raw)

    @cached_property
    def wheel_file(self) -> Message:
        raw = self.meta_file("WHEEL")
        assert raw is not None, "the wheel has no WHEEL file"
        return headers(raw)

    @cached_property
    def entry_points(self) -> dict[str, dict[str, str]]:
        raw = self.meta_file("entry_points.txt")
        if raw is None:
            return {}
        parser = configparser.ConfigParser(delimiters=("=",), interpolation=None)
        parser.optionxform = str  # type: ignore[method-assign, assignment]
        parser.read_string(raw.decode("utf-8"))
        return {section: dict(parser[section]) for section in parser.sections()}

    @property
    def version(self) -> str:
        return str(self.metadata["Version"])

    @property
    def requires(self) -> list[Requirement]:
        return [Requirement(line) for line in self.metadata.get_all("Requires-Dist") or []]

    @property
    def requirement_names(self) -> set[str]:
        """The names the plain install requires: no line that only an extra brings in."""
        return {canonicalize_name(one.name) for one in self.requires if not for_an_extra(one)}

    @property
    def readme(self) -> str:
        return body(self.metadata)

    @property
    def summary(self) -> str:
        return str(self.metadata["Summary"] or "")

    def sources(self) -> dict[str, str]:
        return {
            name: raw.decode("utf-8")
            for name, raw in self.files.items()
            if name.startswith(f"{PACKAGE}/") and name.endswith(".py")
        }

    def unpack(self, into: Path) -> Path:
        with zipfile.ZipFile(self.path) as held:
            held.extractall(into)
        return into


@dataclass(frozen=True)
class Sdist:
    path: Path

    @cached_property
    def files(self) -> dict[str, bytes]:
        found: dict[str, bytes] = {}
        with tarfile.open(self.path, "r:gz") as held:
            for one in held.getmembers():
                if one.isfile():
                    reader = held.extractfile(one)
                    assert reader is not None
                    found[one.name] = reader.read()
                elif not one.isdir():
                    found[one.name] = b""
        return found

    @property
    def names(self) -> list[str]:
        return sorted(self.files)

    @cached_property
    def root(self) -> str:
        tops = {name.split("/")[0] for name in self.files}
        assert len(tops) == 1, f"the sdist does not unpack to one folder: {sorted(tops)}"
        return tops.pop()

    def inside(self) -> dict[str, bytes]:
        """Each file by its path under the sdist's one folder."""
        return {name.split("/", 1)[1]: raw for name, raw in self.files.items() if "/" in name}

    @cached_property
    def metadata(self) -> Message:
        raw = self.inside().get("PKG-INFO")
        assert raw is not None, "the sdist has no PKG-INFO at its top"
        return headers(raw)

    def unpack(self, into: Path) -> Path:
        with tarfile.open(self.path, "r:gz") as held:
            held.extractall(into, filter="data")
        return into / self.root


@dataclass(frozen=True)
class Built:
    folder: Path
    wheels: tuple[Path, ...]
    sdists: tuple[Path, ...]

    @cached_property
    def wheel(self) -> Wheel:
        assert len(self.wheels) == 1, f"not one wheel in {self.folder}: {[p.name for p in self.wheels]}"
        return Wheel(self.wheels[0])

    @cached_property
    def sdist(self) -> Sdist:
        assert len(self.sdists) == 1, f"not one sdist in {self.folder}: {[p.name for p in self.sdists]}"
        return Sdist(self.sdists[0])


def the_build() -> Built:
    """The built files, or a plain failure saying there is no build."""
    folder = dist_folder()
    if not folder.is_dir():
        no_build(f"{folder} is not there. Build the wheel and the sdist, or set POISSON_LABS_DIST.")
    wheels = tuple(sorted(folder.glob("*.whl")))
    sdists = tuple(sorted(folder.glob("*.tar.gz")))
    if not wheels and not sdists:
        no_build(f"{folder} holds no wheel and no sdist.")
    return Built(folder, wheels, sdists)


def wheel_requirement(wheel: Wheel, name: str) -> Requirement:
    found = [one for one in wheel.requires if canonicalize_name(one.name) == name]
    assert len(found) == 1, f"{name} is not required exactly once"
    return found[0]


def for_an_extra(requirement: Requirement) -> bool:
    return requirement.marker is not None and "extra" in str(requirement.marker)


def has_upper_bound(requirement: Requirement) -> bool:
    """`<`, `<=`, `==`, `~=` and `===` each stop a later version; a URL pins one file."""
    if requirement.url:
        return True
    return any(one.operator in {"<", "<=", "==", "~=", "==="} for one in requirement.specifier)


def same_bound(requirement: Requirement, bound: str) -> bool:
    return requirement.specifier == SpecifierSet(bound)


def releases() -> dict[str, Any]:
    return json.loads((HERE / "f1_releases.json").read_text(encoding="utf-8"))


# --- reading files for what must not be in them ---------------------------------------------------


def not_packaged(name: str) -> str | None:
    """Why a file's path marks it as a test, an example or a fixture, or None."""
    path = PurePosixPath(name)
    for part in path.parts[:-1]:
        if part.lower() in NOT_PACKAGED_PARTS:
            return f"it is under {part}/"
    if NOT_PACKAGED_FILES.match(path.name):
        return "it is a test file"
    return None


def not_packaged_but_the_open_harness(name: str) -> str | None:
    """`not_packaged`, with the open harness let through: the one folder `harness/` directly
    under the package (`poisson_labs/harness/` in the wheel, and in the sdist under `src/` too)
    is the lab's own code, the open harness of the local runs,
    and not the shared contract tests' harness. Nothing else moves: every other marked word,
    and the test file names, mark a file below that folder as anywhere else, and a `harness/`
    folder anywhere else (`poisson_labs/other/harness/`, `poisson_labs/harness/harness/`, a
    `harness/` beside the package) is still refused."""
    path = PurePosixPath(name)
    folders = path.parts[:-1]
    top = 1 if folders[:2] == ("src", PACKAGE) else 0 if folders[:1] == (PACKAGE,) else None
    lab_harness = None if top is None else top + 1
    for at, part in enumerate(folders):
        if at == lab_harness and part == HARNESS.split("/")[1]:
            continue
        if part.lower() in NOT_PACKAGED_PARTS:
            return f"it is under {part}/"
    if NOT_PACKAGED_FILES.match(path.name):
        return "it is a test file"
    return None


def private_finds(files: Mapping[str, bytes]) -> list[str]:
    found = []
    for name, raw in sorted(files.items()):
        for kind, pattern in PRIVATE:
            hit = pattern.search(raw)
            if hit:
                found.append(f"{name}: {kind} ({hit.group(0)[:12].decode('ascii', 'replace')}…)")
    home = str(Path.home()).encode()
    if len(home) > 1:
        found += [f"{name}: this machine's home folder" for name, raw in sorted(files.items()) if home in raw]
    return found


def word_pattern(word: str) -> re.Pattern[str]:
    """A whole word, whatever its case; the space in a two-word name may be any white space."""
    inner = r"\s+".join(re.escape(part) for part in word.split())
    return re.compile(rf"(?<![A-Za-z0-9]){inner}(?![A-Za-z0-9])", re.IGNORECASE)


def table_rows(text: str) -> list[list[str]]:
    """Every row of every `|` table in a text, as its cells. A row of dashes is left out, and so
    is the row above one: that is a heading."""
    lines = [line.strip() for line in text.splitlines()]
    rows: list[list[str]] = []
    for at, line in enumerate(lines):
        if "|" not in line:
            continue
        cells = [cell.strip().strip("`").strip() for cell in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
            continue
        after = lines[at + 1] if at + 1 < len(lines) else ""
        if "|" in after and all(
            re.fullmatch(r":?-{2,}:?", cell.strip()) for cell in after.strip("|").split("|")
        ):
            continue
        rows.append(cells)
    return rows


def tested_section(text: str) -> str:
    """The README's "Tested with" section, which holds the tested-with table: the README has one,
    and its other sections may hold tables of their own. A text with no section heading is read
    whole."""
    if not re.search(r"^## ", text, re.MULTILINE):
        return text
    parts = re.split(r"^## Tested with[ \t]*$", text, flags=re.MULTILINE)
    assert len(parts) == 2, "the README does not have one section named Tested with"
    return re.split(r"^## ", parts[1], maxsplit=1, flags=re.MULTILINE)[0]


def tested_with(text: str) -> dict[str, str]:
    """The tested-with table as name to value: one row per requirement and
    one for Python, cells split by `|`."""
    rows = table_rows(tested_section(text))
    assert rows, "the README holds no table of `|` rows"
    table: dict[str, str] = {}
    for cells in rows:
        assert len(cells) == 2, f"a row of the tested-with table is not a name and a value: {cells}"
        name = "Python" if cells[0].lower() == "python" else canonicalize_name(cells[0])
        assert name not in table, f"the tested-with table names {name} twice"
        table[name] = cells[1]
    return table


def python_versions(value: str) -> list[str]:
    return re.findall(r"\d+\.\d+", value)


# --- imports, read from source (F1.7) --------------------------------------------------------------


def imported(source: str) -> Iterator[tuple[int, str]]:
    """Every module a source names in an import, with its line: `import a.b`, `from a.b import
    c` (as `a.b` and `a.b.c`), and a text handed to `import_module` or `__import__`."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                continue
            assert node.module is not None
            yield node.lineno, node.module
            for alias in node.names:
                if alias.name != "*":
                    yield node.lineno, f"{node.module}.{alias.name}"
        elif isinstance(node, ast.Call):
            func = node.func
            called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if called in {"import_module", "__import__"} and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    if not first.value.startswith("."):
                        yield node.lineno, first.value


def under(module: str, package: str) -> bool:
    return module == package or module.startswith(package + ".")


#: The lab's local server: the one folder of the wheel whose files may import the standard
#: library's network modules, and Prove's and Trace's own packages.
SERVER = f"{PACKAGE}/server/"
SERVER_TOOLS = ("poisson_prove", "poisson_trace")
#: The lab's model access: the other folder of the wheel whose files may import the standard
#: library's network modules (Ollama is spoken to on this machine), and may name a provider's
#: own package and the HTTP library both are built on.
#: tests/f1_distribution/test_f1_extras.py holds how they may be named.
MODEL = f"{PACKAGE}/model/"
MODEL_PROVIDERS = ("anthropic", "openai", "httpx2")
#: The lab's API client: the one file outside those two folders that may import the standard
#: library's network modules. It reads the local server over loopback.
CLIENT = f"{PACKAGE}/client.py"
#: The open harness's three folders. The local runs ship them, and exactly these three are
#: exempt from F1.7's rules, each to its own list and no further. A folder is the folder and
#: what is under it: `harness.py`, `harness_x/` and another folder's `harness/` are not it.
HARNESS = f"{PACKAGE}/harness/"
TAPE = f"{PACKAGE}/tape/"
RUNS = f"{PACKAGE}/runs/"
#: What each may import beyond the standard library and the lab's own, and nothing else: the
#: MCP SDK and poisson-graph's two are not on any list, so none of the three may import them.
#: An entry is a module and everything under it: `opentelemetry` covers `opentelemetry.sdk`.
#: `runs/` also takes `poisson_graph.map`, for Graph's `core_paths`, and nothing else of
#: Graph's: not `poisson_graph` alone, not its downstream package.
OPEN_THIRD_PARTY = {
    HARNESS: ("poisson_prove", "opentelemetry", "httpx", "requests", "openai", "agents", "deepeval", "ragas"),
    TAPE: (),
    RUNS: ("poisson_prove", "poisson_graph.map"),
}
#: The two of the three that may import the standard library's network modules. `runs/` may not
#: (the arms and the store reader open no connection).
OPEN_NETWORK = (HARNESS, TAPE)
#: GitHub's API: the one file that talks to it, and the
#: three standard-library modules it may import for that, and no other. The file is the file:
#: the rest of `github/`, a file beside it and another folder's `_hub.py` are not it, and no
#: third-party client is on its list.
HUB = f"{PACKAGE}/github/_hub.py"
HUB_NETWORK = ("http.client", "ssl", "urllib")


def hub_lets(module: str, file: str) -> bool:
    """Whether `file` is `github/_hub.py` and `module` one of the three it may import."""
    return file == HUB and any(under(module, let) for let in HUB_NETWORK)


#: Poisson Cloud's address: the one file that calls it, and the two standard-library modules it may
#: import for that, and no other. `urllib.request` is not one of them: it follows redirects and
#: reads proxy variables of its own accord. The file is the file: the rest of `cloud/`, a file
#: beside it and another folder's `_http.py` are not it, and no third-party client is on its list.
CLOUD = f"{PACKAGE}/cloud/"
CLOUD_CLIENT = f"{CLOUD}_http.py"
CLOUD_NETWORK = ("http.client", "ssl")


def cloud_lets(module: str, file: str) -> bool:
    """Whether `file` is `cloud/_http.py` and `module` one of the two it may import."""
    return file == CLOUD_CLIENT and any(under(module, let) for let in CLOUD_NETWORK)


def the_cloud_clients_place(found: Iterable[tuple[str, str]]) -> None:
    """`cloud/_http.py` is in the package and imports an HTTP client, so leaving it out of a rule is
    leaving out a file that is there. Its list is held here, so that a change to it is seen.
    `found` is each file of the package with a module it imports."""
    assert any(name == CLOUD_CLIENT and under(module, "http.client") for name, module in found), f"{CLOUD_CLIENT} imports no HTTP client"
    assert CLOUD_CLIENT == f"{PACKAGE}/cloud/_http.py" and CLOUD_NETWORK == ("http.client", "ssl")
    lets = ("http.client", "http.client.HTTPSConnection", "ssl", "ssl.SSLContext")
    assert [m for m in lets if not cloud_lets(m, CLOUD_CLIENT)] == []
    barred = ("http", "http.server", "socket", "socketserver", "xmlrpc.client", "urllib.request", "urllib.error", "httpx", "requests")
    assert [m for m in barred if cloud_lets(m, CLOUD_CLIENT)] == []
    beside = ("cloud/_keep.py", "cloud/__init__.py", "cloud/deep/_http.py", "_http.py", "cloud_http.py", "server/cloud/_http.py", "cloud.py")
    assert [f for f in beside if cloud_lets("http.client", f"{PACKAGE}/{f}") or cloud_lets("ssl", f"{PACKAGE}/{f}")] == []


def third_party(module: str, file: str | None = None) -> bool:
    """A module outside the standard library, the lab, the MCP SDK and poisson-graph's two.
    In a file of the server's, Prove's and Trace's packages are not third parties either.
    In a file of the harness's, the tape's or the runs' folder the rule is that folder's own
    list, exactly: the SDK and poisson-graph's two are third parties there, as is every module
    the list does not name."""
    top = module.split(".")[0]
    if top in sys.stdlib_module_names or top in {"__future__", PACKAGE}:
        return False
    if file is not None:
        for folder, listed in OPEN_THIRD_PARTY.items():
            if file.startswith(folder):
                return not any(under(module, allowed) for allowed in listed)
    if top == SDK:
        return False
    if file is not None and file.startswith(SERVER) and top in SERVER_TOOLS:
        return False
    if file is not None and file.startswith(MODEL) and top in MODEL_PROVIDERS:
        return False
    if any(under(module, package) for package in UPSTREAM_PACKAGES):
        return False
    # `import poisson_graph` alone loads the package that holds `map`, and nothing else.
    return module != "poisson_graph"


def network(module: str, file: str | None = None) -> bool:
    """A network module of the standard library, named in a file that is not the server's, the
    model access's, the lab's API client, the harness's or the tape's (`runs/` is not one)."""
    if file is not None and (file.startswith((SERVER, MODEL, *OPEN_NETWORK)) or file == CLIENT):
        return False
    return any(under(module, barred) for barred in NETWORK_MODULES)


# --- running things --------------------------------------------------------------------------------


@dataclass
class Ran:
    args: list[str]
    code: int
    out: str
    err: str

    def __str__(self) -> str:
        return f"$ {' '.join(self.args)}\nexit {self.code}\n--- out\n{self.out}\n--- err\n{self.err}"


def run(
    args: Sequence[str | Path],
    *,
    env: Mapping[str, str],
    cwd: Path | None = None,
    given: str | None = None,
    timeout: float = 600,
) -> Ran:
    done = subprocess.run(
        [str(one) for one in args], env=dict(env), cwd=cwd, input=given, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False,
    )  # fmt: skip
    return Ran([str(one) for one in args], done.returncode, done.stdout, done.stderr)


def index_args() -> list[str]:
    """How an installer is pointed at the index of the setting, and at nothing else."""
    given = setting("POISSON_LABS_INDEX")
    if given is None:
        pytest.fail(
            "POISSON_LABS_INDEX is not set. Name a folder of wheels holding poisson-graph, "
            "mcp, what they need and what the build needs, or, at the release, an index address.",
            pytrace=False,
        )
    if "://" in given:
        return ["--index-url", given]
    folder = Path(given).resolve()
    assert folder.is_dir(), f"POISSON_LABS_INDEX names no folder: {folder}"
    return ["--no-index", "--find-links", str(folder)]


def canonical(names: Iterable[str]) -> set[str]:
    return {canonicalize_name(name) for name in names}


@dataclass
class Env:
    """A Python environment in pytest's temporary folder."""

    folder: Path
    home: Path
    log: list[Ran] = field(default_factory=list)

    @property
    def bin(self) -> Path:
        return self.folder / ("Scripts" if os.name == "nt" else "bin")

    @property
    def python(self) -> Path:
        return self.bin / "python"

    @property
    def script(self) -> Path:
        return self.bin / SCRIPT

    def environ(self, more: Mapping[str, str] | None = None, *, path_first: bool = True) -> dict[str, str]:
        path = "/usr/bin:/bin:/usr/sbin:/sbin"
        made = {
            "PATH": f"{self.bin}{os.pathsep}{path}" if path_first else path,
            "HOME": str(self.home),
            "TMPDIR": str(self.home / "tmp"),
            "LANG": "en_US.UTF-8",
            "PYTHONUTF8": "1",
            "PIP_CONFIG_FILE": os.devnull,
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "PIP_NO_INPUT": "1",
            "PIP_NO_CACHE_DIR": "1",
            "PIP_NO_PYTHON_VERSION_WARNING": "1",
            "UV_NO_CONFIG": "1",
            "UV_CACHE_DIR": str(self.home / "uv-cache"),
            "UV_PYTHON_DOWNLOADS": "never",
            "UV_NO_PROGRESS": "1",
            "NO_COLOR": "1",
        }
        made.update(more or {})
        return made

    def pip(self, *args: str | Path) -> Ran:
        done = run([self.python, "-m", "pip", *args], env=self.environ())
        self.log.append(done)
        return done

    def poisson(self, *args: str, cwd: Path | None = None, more: Mapping[str, str] | None = None) -> Ran:
        return run([self.script, *args], env=self.environ(more), cwd=cwd or self.home, timeout=120)

    def py(self, *args: str | Path, cwd: Path | None = None, more: Mapping[str, str] | None = None) -> Ran:
        return run([self.python, *args], env=self.environ(more), cwd=cwd or self.home, timeout=120)

    def versions(self) -> dict[str, str]:
        """Every distribution in the environment, by its name as PyPI writes it."""
        code = (
            "import importlib.metadata as m, json;"
            "print(json.dumps({d.metadata['Name']: d.version for d in m.distributions()}))"
        )
        done = self.py("-c", code)
        assert done.code == 0, str(done)
        return {canonicalize_name(name): version for name, version in json.loads(done.out).items()}

    def requires_python(self, name: str) -> str | None:
        code = "import importlib.metadata as m, sys; print(m.metadata(sys.argv[1])['Requires-Python'] or '')"
        done = self.py("-c", code, name)
        assert done.code == 0, str(done)
        return done.out.strip() or None


def new_home(folder: Path) -> Path:
    home = folder / "home"
    (home / "tmp").mkdir(parents=True, exist_ok=True)
    return home


def venv(folder: Path) -> Env:
    """A fresh environment of the running Python, made by the standard library, with its pip."""
    folder.mkdir(parents=True, exist_ok=True)
    env = Env(folder / "env", new_home(folder))
    made = run([sys.executable, "-m", "venv", env.folder], env=env.environ(path_first=False))
    assert made.code == 0, f"the fresh environment could not be made\n{made}"
    return env


def uv() -> str:
    found = shutil.which("uv")
    if found is None:
        pytest.fail("uv is not on PATH. F1.11 installs the wheel with uv, and as a uv tool.", pytrace=False)
    return found


# --- the stand-in placeholder ---------------------------------------------------------------------


def _record_line(name: str, raw: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).rstrip(b"=").decode()
    return f"{name},sha256={digest},{len(raw)}"


def placeholder(folder: Path) -> Path:
    """A wheel of the shape of the 0.0.1 placeholder PyPI holds under the name: the import
    package, MIT, no requirement, no script. Made here; the real one is never fetched."""
    folder.mkdir(parents=True, exist_ok=True)
    info = f"{FILE_NAME}-{PLACEHOLDER_VERSION}.dist-info"
    files = {
        f"{PACKAGE}/__init__.py": b'"""Part of Poisson Labs. Not released yet."""\n\n__version__ = "0.0.1"\n',
        f"{info}/METADATA": (
            f"Metadata-Version: 2.1\nName: {NAME}\nVersion: {PLACEHOLDER_VERSION}\n"
            "Summary: Part of Poisson Labs. Not released yet.\nLicense: MIT\n"
            "Requires-Python: >=3.9\n\nA stand-in for the placeholder, made by F1's tests.\n"
        ).encode(),
        f"{info}/WHEEL": b"Wheel-Version: 1.0\nGenerator: f1-tests\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    record = "\n".join([*(_record_line(name, raw) for name, raw in files.items()), f"{info}/RECORD,,", ""])
    path = folder / f"{FILE_NAME}-{PLACEHOLDER_VERSION}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as made:
        for name, raw in files.items():
            made.writestr(name, raw)
        made.writestr(f"{info}/RECORD", record)
    return path


# --- building, with no network (F1.5, F1.6) --------------------------------------------------------


def build_requires(source: Path) -> list[str]:
    project = source / "pyproject.toml"
    if not project.is_file():
        no_build(f"{source} holds no pyproject.toml, so there is nothing to build from.")
    system = tomllib.loads(project.read_text(encoding="utf-8")).get("build-system", {})
    return list(system.get("requires", ["setuptools>=40.8.0"]))


def comparable(wheel: Wheel) -> dict[str, bytes]:
    """A wheel's files for comparing two builds: the list of hashes is left out, since it holds
    the WHEEL file's, and the line naming the tool that built it is taken from the WHEEL file."""
    held = {}
    for name, raw in wheel.files.items():
        if name.endswith(".dist-info/RECORD"):
            continue
        if name.endswith(".dist-info/WHEEL"):
            raw = b"\n".join(line for line in raw.splitlines() if not line.startswith(b"Generator:"))
        held[name] = raw
    return held


def copy_source(source: Path, into: Path) -> Path:
    """A copy of the folder the build is made from, without git's folder, earlier builds,
    environments and caches."""
    top_only = {".git", "dist", "build", ".venv", "venv", ".tox", "node_modules"}
    anywhere = shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.egg-info", ".mypy_cache", ".ruff_cache")

    def ignore(folder: str, names: list[str]) -> set[str]:
        left_out = set(anywhere(folder, names))
        if Path(folder) == source:
            left_out |= top_only & set(names)
        return left_out

    shutil.copytree(source, into, symlinks=True, ignore=ignore)
    return into


def package_folder(source: Path) -> Path:
    for candidate in (source / "src" / PACKAGE, source / PACKAGE):
        if (candidate / "__init__.py").is_file():
            return candidate
    no_build(f"{source} holds no {PACKAGE} package at its top or under src/.")


def plant(source: Path) -> None:
    """Put a marker of each kind beside the package: a key, a token, a home-folder path, and a
    test, an example, a fixture, a harness and a note, each holding the planted word."""
    beside = package_folder(source).parent
    word = PLANTED_WORD
    plants = {
        source / ".env": f"POISSON_API_KEY={PLANTED_KEY}\n# {word}\n",
        source / ".pypirc": f"[pypi]\npassword = {PLANTED_TOKEN}\n# {word}\n",
        source / "notes" / "where.txt": f"{PLANTED_HOME}\n{word}\n",
        source / "notes" / "design.md": f"# {word}\n",
        source / "tests" / "f1_planted" / "test_planted.py": f'MARK = "{word}"\n',
        source / "tests" / "f1_planted" / "fixtures" / "planted.json": f'{{"mark": "{word}"}}\n',
        source / "examples" / "f1-planted" / "run.py": f'MARK = "{word}"\n',
        source / "contract-tests" / "harness" / "f1_planted.py": f'MARK = "{word}"\n',
        source / "f1_planted.py": f'MARK = "{word}"\n',
        beside / ".env": f"POISSON_API_KEY={PLANTED_KEY}\n# {word}\n",
        beside / "f1_planted_package" / "__init__.py": f'MARK = "{word}"\n',
        beside / "tests" / "test_f1_planted.py": f'MARK = "{word}"\n',
    }
    for path, text in plants.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def planted_finds(files: Mapping[str, bytes]) -> list[str]:
    marks = [PLANTED_KEY, PLANTED_TOKEN, PLANTED_HOME, PLANTED_WORD, "f1_planted", "f1-planted"]
    found = []
    for name, raw in sorted(files.items()):
        for mark in marks:
            if mark.encode() in raw or mark in name:
                found.append(f"{name}: {mark}")
    return found


# --- the records 0.1.0a1 writes (F1.18) ------------------------------------------------------------

#: Each coding agent's config as 0.1.0a1 writes it: the fixture, where it sits under
#: the project's top, and where the setup file is.
CONFIGS = {
    "claude-code": ("claude-code.mcp.json", ".mcp.json", "poisson.toml"),
    "cursor": ("cursor.mcp.json", ".cursor/mcp.json", "poisson.toml"),
    "codex": ("codex.config.toml", ".codex/config.toml", "poisson.toml"),
    "claude-code, setup below the top": ("claude-code.setup-below.mcp.json", ".mcp.json", "agent/poisson.toml"),
    "cursor, setup below the top": ("cursor.setup-below.mcp.json", ".cursor/mcp.json", "agent/poisson.toml"),
    "codex, setup below the top": ("codex.setup-below.config.toml", ".codex/config.toml", "agent/poisson.toml"),
}
RECORD_HERE = "helpdesk"
RECORD_REPOS = {"helpdesk-tools": "/srv/poisson-f1-fixture/helpdesk-tools"}
RECORD_ACCEPTED = "2026-11-20T15:04:00Z"
RECORD_SYSTEM = "helpdesk"


def records(version: str = "0.1.0a1") -> Path:
    return RECORDS / version


def entry_of(config: Path) -> dict[str, Any]:
    """The `poisson` entry a config file holds, whichever client's it is."""
    text = config.read_text(encoding="utf-8")
    if config.suffix == ".toml":
        return dict(tomllib.loads(text)["mcp_servers"]["poisson"])
    return dict(json.loads(text)["mcpServers"]["poisson"])


def lay_project(top: Path, case: str, *, version: str = "0.1.0a1", setup: bool = True) -> Path:
    """A project as 0.1.0a1 left it: the setup file, the lab's record beside it, and one coding
    agent's config. Returns the config's path. With `setup` false the setup file and the record
    are left out, and the config is all there is."""
    fixture, where, setup_at = CONFIGS[case]
    held = records(version)
    (top / ".git").mkdir(parents=True, exist_ok=True)
    config = top / where
    config.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(held / fixture, config)
    if setup:
        setup_file = top / setup_at
        lab = setup_file.parent / ".poisson" / "lab"
        lab.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(held / "poisson.toml", setup_file)
        shutil.copyfile(held / "registration.json", lab / "registration.json")
        shutil.copyfile(held / "lab.gitignore", lab / ".gitignore")
    return config


def snapshot(folder: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }



# --- one run's environments, each made once --------------------------------------------------------

STAND_INS = ("mcp", "mcp_types", "poisson_graph", "poisson_graph/downstream", "anyio",
             "pydantic", "httpx", "httpx2", "starlette", "jsonschema", "click")  # fmt: skip


class Lab:
    """Everything a run makes once: the unpacked wheel, the environments the wheel is installed
    into, the builds. Each is made the first time a test asks, inside that test's own call, and
    kept; one that failed fails the same way for every test that asks again."""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self._made: dict[str, tuple[bool, Any]] = {}

    def once(self, key: str, make: Any) -> Any:
        if key not in self._made:
            try:
                self._made[key] = (True, make())
            except BaseException as error:  # noqa: BLE001 - kept, and raised again each time
                self._made[key] = (False, error)
        fine, value = self._made[key]
        if not fine:
            raise value
        return value

    def folder(self, name: str) -> Path:
        made = self.tmp / name
        made.mkdir(parents=True, exist_ok=True)
        return made

    @property
    def built(self) -> Built:
        return self.once("built", the_build)

    @property
    def wheel(self) -> Wheel:
        return self.built.wheel

    @property
    def sdist(self) -> Sdist:
        return self.built.sdist

    # --- lane U ---

    def unpacked(self) -> Path:
        return self.once("unpacked", lambda: self.wheel.unpack(self.folder("unpacked-wheel")))

    def stand_ins(self) -> Path:
        def make() -> Path:
            folder = self.folder("stand-ins")
            for name in STAND_INS:
                (folder / name).mkdir()
                (folder / name / "__init__.py").write_text("", encoding="utf-8")
            (folder / "poisson_graph" / "map.py").write_text("", encoding="utf-8")
            return folder

        return self.once("stand-ins", make)

    def probe(self, folder: Path | None = None, more: Mapping[str, str] | None = None) -> dict[str, Any]:
        """Import the package from the unpacked wheel in a bare Python, and say what that did."""
        target = self.unpacked() if folder is None else folder
        env = {"PATH": "/usr/bin:/bin", "HOME": str(new_home(self.folder("probe"))), **(more or {})}
        done = run(
            [sys.executable, "-I", "-S", "-B", "-X", "utf8", CHILDREN / "f1_probe.py", target,
             PACKAGE, self.stand_ins()],
            env=env, cwd=self.folder("probe"), timeout=120,
        )  # fmt: skip
        assert done.code == 0, f"importing {PACKAGE} from the wheel failed\n{done}"
        return dict(json.loads(done.out))

    def the_import(self) -> dict[str, Any]:
        return self.once("the-import", self.probe)

    # --- building ---

    def build_env(self, source: Path) -> Env:
        requires = build_requires(source)

        def make() -> Env:
            env = venv(self.folder(f"build-env-{len(self._made)}"))
            done = env.pip("install", *index_args(), "--only-binary", ":all:", *requires)
            assert done.code == 0, f"the build's requirements did not install from the index\n{done}"
            asked = self._backend(env, "requires", source, self.folder("build-scratch"))
            more = json.loads(asked.out)
            if more:
                done = env.pip("install", *index_args(), "--only-binary", ":all:", *more)
                assert done.code == 0, f"the build's further requirements did not install\n{done}"
            return env

        return self.once("build-env:" + "|".join(sorted(requires)), make)

    def _backend(self, env: Env, mode: str, source: Path, out: Path) -> Ran:
        record = out / f"network-{mode}.txt"
        record.write_text("", encoding="utf-8")
        done = env.py("-I", CHILDREN / "f1_build.py", mode, source, out, record, cwd=source)
        tried = record.read_text(encoding="utf-8")
        assert not tried, f"the build reached for the network:\n{tried}\n{done}"
        assert done.code == 0, f"the build failed ({mode})\n{done}"
        return done

    def build(self, source: Path, kind: str, out: Path) -> Path:
        """Build a wheel or an sdist from a folder with no network, and return the file."""
        out.mkdir(parents=True, exist_ok=True)
        done = self._backend(self.build_env(source), kind, source, out)
        return out / json.loads(done.out.strip().splitlines()[-1])

    def wheel_from_the_sdist(self) -> Wheel:
        def make() -> Wheel:
            source = self.sdist.unpack(self.folder("sdist-unpacked"))
            return Wheel(self.build(source, "wheel", self.folder("sdist-built")))

        return self.once("wheel-from-sdist", make)

    def planted_build(self) -> tuple[Wheel, Sdist]:
        def make() -> tuple[Wheel, Sdist]:
            source = source_folder()
            build_requires(source)
            copy = copy_source(source, self.folder("planted") / "source")
            plant(copy)
            out = self.folder("planted") / "out"
            sdist = Sdist(self.build(copy, "sdist", out))
            wheel = Wheel(self.build(copy, "wheel", out))
            return wheel, sdist

        return self.once("planted-build", make)

    # --- lane I ---

    def install(self, env: Env, *what: str | Path) -> Ran:
        """Install into an environment with pip, requirements from the index, nothing built."""
        return env.pip("install", *index_args(), "--only-binary", ":all:", *what)

    def pip_env(self) -> Env:
        """A fresh environment with the built wheel installed by pip (F1.8)."""

        def make() -> Env:
            wheel, args = self.wheel.path, index_args()
            env = venv(self.folder("pip"))
            done = self.install(env, wheel)
            assert done.code == 0, f"the wheel did not install with {' '.join(args)}\n{done}"
            return env

        return self.once("pip-env", make)

    def uv_env(self) -> Env:
        def make() -> Env:
            wheel, args, tool = self.wheel.path, index_args(), uv()
            folder = self.folder("uv")
            env = Env(folder / "env", new_home(folder))
            made = run([tool, "venv", "--python", sys.executable, env.folder], env=env.environ(path_first=False))
            assert made.code == 0, f"uv could not make an environment\n{made}"
            done = run(
                [tool, "pip", "install", "--python", env.python, *args, "--only-binary", ":all:", wheel],
                env=env.environ(path_first=False),
            )
            env.log.append(done)
            assert done.code == 0, f"the wheel did not install with uv\n{done}"
            return env

        return self.once("uv-env", make)

    def uv_tool(self) -> Env:
        """The wheel installed as a uv tool. The environment's `bin` is the folder uv puts a
        tool's commands in, which is what a developer has on PATH."""

        def make() -> Env:
            wheel, args, tool = self.wheel.path, index_args(), uv()
            folder = self.folder("uv-tool")
            env = Env(folder / "shim", new_home(folder))
            env.bin.mkdir(parents=True)
            where = {"UV_TOOL_DIR": str(folder / "tools"), "UV_TOOL_BIN_DIR": str(env.bin)}
            done = run(
                [tool, "tool", "install", "--python", sys.executable, *args, wheel],
                env=env.environ(where, path_first=False),
            )
            env.log.append(done)
            assert done.code == 0, f"the wheel did not install as a uv tool\n{done}"
            return env

        return self.once("uv-tool", make)

    def previous(self) -> Path:
        """The wheel of the release before this one (F1.18)."""
        given = setting("POISSON_LABS_PREVIOUS")
        if given is not None:
            wheels = sorted(Path(given).resolve().glob(f"{FILE_NAME}-*.whl"))
            assert len(wheels) == 1, f"POISSON_LABS_PREVIOUS holds not one wheel of the lab: {given}"
            return wheels[0]
        if self.wheel.version != "0.1.0a1":
            pytest.fail(
                "POISSON_LABS_PREVIOUS is not set. From the release after 0.1.0a1 on, name the "
                "folder holding the wheel of the release before this one.",
                pytrace=False,
            )
        return self.once("placeholder", lambda: placeholder(self.folder("placeholder")))

    def upgraded(self) -> Env:
        """An environment that held the previous release, with the built wheel installed over it."""

        def make() -> Env:
            wheel, before = self.wheel.path, self.previous()
            env = venv(self.folder("upgraded"))
            first = self.install(env, before)
            assert first.code == 0, f"the previous release did not install\n{first}"
            was = env.versions().get(NAME)
            assert was == Wheel(before).version != self.wheel.version, (was, self.wheel.version)
            done = self.install(env, wheel)
            assert done.code == 0, f"the wheel did not install over {NAME} {was}\n{done}"
            return env

        return self.once("upgraded", make)

    def bare(self) -> Env:
        """A fresh environment with nothing installed: pip, to ask what it would choose."""
        return self.once("bare", lambda: venv(self.folder("bare")))

    def two_versions(self) -> Path:
        """A local folder standing for the index: the placeholder and the built wheel, and
        nothing else. No test of the pre-release rule asks anything but this folder."""

        def make() -> Path:
            folder = self.folder("two-versions")
            shutil.copyfile(self.wheel.path, folder / self.wheel.path.name)
            placeholder(folder)
            return folder

        return self.once("two-versions", make)

    def would_install(self, *args: str) -> str | None:
        """The version of the lab pip chooses for a command line, from its own report."""
        report = self.folder("reports") / f"report-{len(list(self.folder('reports').iterdir()))}.json"
        done = self.bare().pip(
            "install", "--dry-run", "--ignore-installed", "--no-deps", "--no-index", "--find-links",
            self.two_versions(), "--report", report, "--quiet", *args,
        )  # fmt: skip
        assert done.code == 0, str(done)
        chosen = [one["metadata"] for one in json.loads(report.read_text(encoding="utf-8"))["install"]]
        versions = [one["version"] for one in chosen if canonicalize_name(one["name"]) == NAME]
        return versions[0] if versions else None

    # --- the server, started from a config (F1.18) ---

    def serve(self, env: Env, config: Path, *, top: Path, cwd: Path, ask: Mapping[str, Any],
              more: Mapping[str, str] | None = None) -> dict[str, Any]:
        """Start the server as the coding agent whose config this is would, and ask it once."""
        entry = entry_of(config)
        args = [str(arg).replace("${workspaceFolder}", str(top)) for arg in entry["args"]]
        environ = env.environ(more)
        spec = {"command": entry["command"], "args": args, "cwd": str(cwd), "env": environ, "ask": dict(ask)}
        done = run([env.python, CHILDREN / "f1_mcp_client.py", json.dumps(spec)], env=environ, cwd=cwd, timeout=180)
        assert done.code == 0, f"the server did not start from {config.name} with {args}\n{done}"
        return dict(json.loads(done.out.strip().splitlines()[-1]))


def started_as(case: str, top: Path, elsewhere: Path) -> tuple[Path, dict[str, str]]:
    """The folder a coding agent starts the server in, and what it sets. Claude Code sets
    `CLAUDE_PROJECT_DIR`; Cursor fills in `${workspaceFolder}`; Codex starts the server in the
    folder it runs in. The first two are started somewhere else, so
    only what the config carries can lead the server to the project."""
    if case.startswith("claude-code"):
        return elsewhere, {"CLAUDE_PROJECT_DIR": str(top)}
    if case.startswith("cursor"):
        return elsewhere, {}
    return top, {}


def is_final(version: str) -> bool:
    parsed = Version(version)
    return not (parsed.is_prerelease or parsed.is_devrelease)


def admits_every_python(requires_python: str | None) -> bool:
    if not requires_python:
        return True
    allowed = SpecifierSet(requires_python)
    return all(allowed.contains(f"{minor}.{patch}") for minor in PYTHONS for patch in ("0", "9"))
