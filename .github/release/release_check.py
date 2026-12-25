"""What a release must agree with, checked by the release workflow (.github/workflows/release.yml).

    python .github/release/release_check.py tag TAG
    python .github/release/release_check.py dist DIR
    python .github/release/release_check.py index INDEX DIR VERSION
    python .github/release/release_check.py pip INDEX VERSION COMMAND [ARGUMENT...]

``tag``: the tag ``vVERSION`` (a final ``X.Y.Z`` or a pre-release such as ``0.1.0a1``) names the
version ``poisson_labs.__version__`` carries, which ``pyproject.toml`` reads as the version, and ``CHANGELOG.md`` has an
entry headed ``## VERSION — `` and a date or ``pre-release``.

``dist``: DIR holds one wheel and one sdist of that version, built from this tree. Their
metadata agree; every requirement is one an index can serve (no direct reference, no URL) and
is the one ``pyproject.toml`` declares; each requirement is a floor with no cap (the oldest
release that holds what the lab reads), except ``mcp``, which carries the one cap, and the
demo, ``poisson-labs-demo``, required at one exact version; the wheel holds the package and its
metadata only (no test, no ``.env``); and neither file holds an absolute home or temporary path
or anything shaped like an API key.

``index``: the files INDEX (``pypi`` or ``testpypi``) serves for VERSION are DIR's files, byte
for byte (sha256), no more and no fewer; it waits up to ten minutes for the index to list them.

``pip``: run COMMAND, a pip command that asks INDEX for this package at VERSION, and run it again
while pip answers that there is no such version, for up to fifteen minutes. The page pip reads can
list an upload some minutes after the index's JSON does. A command that fails for any other
reason is not run again, and its exit code is this one's.

Prints each problem; exits 1 if there is any.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import subprocess
import sys
import tarfile
import time
import tomllib
import urllib.request
import zipfile
from email.parser import Parser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME, MODULE = "poisson-labs", "poisson_labs"
#: The one requirement with a cap, and the one at an exact version; every other is a floor.
CAPPED, EXACT = "mcp", "poisson-labs-demo"
VERSION = re.compile(r"\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?")
INDEXES = {"pypi": "https://pypi.org", "testpypi": "https://test.pypi.org"}
#: How long to wait before an index is asked again, and for how long in all: for its JSON to list
#: an upload, and then for the page pip reads. A copy of that page may be served for ten minutes.
PAUSE_SECONDS: float = 15
INDEX_LIMIT_SECONDS: float = 10 * 60
PIP_LIMIT_SECONDS: float = 15 * 60
# An absolute path on a machine, and the shapes API keys take. Each pattern is joined from parts
# so that this file, which ships in the sdist, does not match itself.
SLASH = rb"/"
PATHS = re.compile(
    SLASH + rb"Users" + SLASH + rb"(?!user\b)[A-Za-z]"
    + rb"|" + SLASH + rb"home" + SLASH + rb"(?:runner|[a-z]+" + SLASH + rb"code)" + SLASH
    + rb"|" + SLASH + rb"private" + SLASH + rb"(?:var" + SLASH + rb"folders|tmp)" + SLASH
)
KEYS = re.compile(
    rb"s[k]-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}|lsv2_(?:pt|sk)_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}"
    rb"|gh[pousr]_[A-Za-z0-9]{30,}|pyp[i]-[A-Za-z0-9_-]{50,}"
    rb"|(?:OPENAI|LANGSMITH|LANGCHAIN|BRAINTRUST|WANDB)_API_KE[Y]\s*=\s*['\"]?[A-Za-z0-9_-]{8,}"
)
# A match holding one of these says in its own text that it is not a key.
FAKES = (b"placeholder",)


def pyproject() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def declared_version() -> str | None:
    """``__version__``, as the build reads it: the line in the package's ``__init__.py``."""
    init = (ROOT / "src" / MODULE / "__init__.py").read_text(encoding="utf-8")
    said = re.search(r'^__version__ = "([^"]+)"', init, re.MULTILINE)
    return said.group(1) if said else None


def check_tag(tag: str) -> list[str]:
    found = re.fullmatch(r"v(.+)", tag)
    if not found or not VERSION.fullmatch(found.group(1)):
        return [f"the tag {tag} is not vX.Y.Z or vX.Y.Z followed by aN, bN or rcN"]
    version, out = found.group(1), []
    project = pyproject()
    reads = project.get("tool", {}).get("hatch", {}).get("version", {}).get("path")
    if "version" not in project["project"].get("dynamic", []) or reads != f"src/{MODULE}/__init__.py":
        out.append(f"pyproject.toml does not read the version from src/{MODULE}/__init__.py")
    said = declared_version()
    if said != version:
        out.append(f"__version__ is {said or 'missing'}, the tag {tag}")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entry = re.search(rf"^## {re.escape(version)} — (\S+)$", changelog, re.MULTILINE)
    if not entry:
        out.append(f"CHANGELOG.md has no entry headed '## {version} — '")
    elif entry.group(1) != "pre-release" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry.group(1)):
        out.append(f"the CHANGELOG entry for {version} is headed {entry.group(1)}, "
                   "not a date or pre-release")
    return out


def requirement_name(line: str) -> str:
    return re.split(r"[\s;\[<>=!~@(]", line.strip(), maxsplit=1)[0].lower().replace("_", "-")


def plain(line: str) -> str:
    """A requirement line made one way, to compare: no spaces, its marker's quotes double, and
    its version clauses in one order (metadata may list them in another than pyproject.toml)."""
    spec, sep, marker = line.replace(" ", "").replace("'", '"').partition(";")
    name = requirement_name(spec)
    clauses = ",".join(sorted(c for c in spec[len(name):].split(",") if c))
    return name + clauses + sep + marker


def check_bounds(declared: list[str]) -> list[str]:
    """Each requirement a floor with no cap; mcp's one cap; the demo at one exact version."""
    out = []
    for line in declared:
        name, spec = requirement_name(line), line.split(";")[0].replace(" ", "")
        version = r"\d+(?:\.\d+)*"
        if name == EXACT:
            shape = rf"{re.escape(name)}=={version}"
        elif name == CAPPED:
            shape = rf"{re.escape(name)}>={version},<{version}"
        else:
            shape = rf"{re.escape(name)}>={version}"
        if not re.fullmatch(shape, spec):
            what = ("an exact version" if name == EXACT else "a floor and one cap" if name == CAPPED
                    else "a floor with no cap")
            out.append(f"pyproject.toml requires {spec}, not {what}")
    return out


def check_dist(folder: Path) -> list[str]:
    version = declared_version()
    stem = f"{MODULE}-{version}"
    wheels, sdists = sorted(folder.glob("*.whl")), sorted(folder.glob("*.tar.gz"))
    others = [p.name for p in folder.iterdir() if p not in (*wheels, *sdists)]
    out = []
    named = ([p.name for p in wheels], [p.name for p in sdists])
    if named != ([f"{stem}-py3-none-any.whl"], [f"{stem}.tar.gz"]) or others:
        held = sorted(p.name for p in folder.iterdir())
        return [f"{folder} holds {held}, not one wheel and one sdist of {version}"]
    wheel, sdist = wheels[0], sdists[0]
    with zipfile.ZipFile(wheel) as zf:
        members = {n: zf.read(n) for n in zf.namelist()}
    with tarfile.open(sdist) as tf:
        sd = {m.name: tf.extractfile(m).read() for m in tf.getmembers() if m.isfile()}  # type: ignore[union-attr]
    metas = {"wheel": Parser().parsestr(members[f"{stem}.dist-info/METADATA"].decode("utf-8")),
             "sdist": Parser().parsestr(sd[f"{stem}/PKG-INFO"].decode("utf-8"))}
    declared = pyproject()["project"]["dependencies"]
    out += check_bounds(declared)
    want = sorted(plain(r) for r in declared)
    for kind, meta in metas.items():
        if meta["Name"] != NAME or meta["Version"] != version:
            out.append(f"the {kind} says {meta['Name']} {meta['Version']}")
        requires = meta.get_all("Requires-Dist") or []
        for line in requires:
            if "@" in line.split(";")[0] or "://" in line or line.lower().startswith("git+"):
                out.append(f"the {kind} requires {line!r}, which no index can serve")
        # the plain install's requirements: an extra's are marked `extra == "..."`
        got = sorted(plain(r) for r in requires if "extra ==" not in r)
        if got != want:
            out.append(f"the {kind} requires {got}, pyproject.toml declares {want}")
    requires_of = {kind: meta.get_all("Requires-Dist") or [] for kind, meta in metas.items()}
    if requires_of["wheel"] != requires_of["sdist"]:
        out.append("the wheel and the sdist do not require the same packages")
    stray = [n for n in members
             if not (n.startswith(f"{MODULE}/") or n.startswith(f"{stem}.dist-info/"))]
    if stray:
        out.append(f"the wheel holds files outside the package: {stray[:10]}")
    for n in members:
        low = n.lower()
        if "/tests/" in f"/{low}" or "fixture" in low or low.endswith(".env") or "/.env" in low:
            out.append(f"the wheel holds {n}")
    for n in sd:
        if n.endswith("/.env") or "/.env." in n:
            out.append(f"the sdist holds {n}")
    for kind, files in (("wheel", members), ("sdist", sd)):
        for n, data in files.items():
            if PATHS.search(data):
                out.append(f"the {kind}'s {n} holds an absolute path")
            if any(not any(f in m.group(0) for f in FAKES) for m in KEYS.finditer(data)):
                out.append(f"the {kind}'s {n} holds something shaped like an API key")
    if not out:
        print(f"{wheel.name} and {sdist.name}: {NAME} {version}, "
              f"requires {', '.join(requires_of['wheel'])}")
        print(f"the wheel holds {len(members)} files, the sdist {len(sd)}")
    return out


def spent(since: float) -> str:
    seconds = time.monotonic() - since
    return f"{seconds / 60:.0f} minutes" if seconds >= 120 else f"{seconds:.0f} seconds"


def check_index(index: str, folder: Path, version: str) -> list[str]:
    url = f"{INDEXES[index]}/pypi/{NAME}/{version}/json"
    want = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())}
    began, asked = time.monotonic(), 0
    while True:
        asked += 1
        got: dict[str, str] = {}
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                got = {f["filename"]: f["digests"]["sha256"] for f in json.load(r)["urls"]}
        except (OSError, http.client.HTTPException, ValueError):
            pass  # no answer, half of one, or one that is not JSON: not listed yet
        missing = sorted(set(want) - set(got))
        if not missing:
            break
        if time.monotonic() - began + PAUSE_SECONDS > INDEX_LIMIT_SECONDS:
            return [f"{index} still does not list {', '.join(missing)}: asked {asked} times over "
                    f"{spent(began)}, at {url}"]
        time.sleep(PAUSE_SECONDS)
    if got != want:
        return [f"{url} lists {got}, the files are {want}"]
    for name, digest in want.items():
        print(f"{index}: {name} sha256 {digest}")
    return []


def run_pip(index: str, version: str, command: list[str]) -> int:
    """The command's exit code, once pip is shown the version or fails for a reason of its own."""
    page = f"{INDEXES[index]}/simple/{NAME}/"
    # pip's last line when an index's page lists no file of the version it was asked for
    unlisted = re.compile(rf"No matching distribution found for {re.escape(NAME)}=={re.escape(version)}\s*$",
                          re.MULTILINE)
    began, asked = time.monotonic(), 0
    while True:
        asked += 1
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        print(done.stdout, end="", flush=True)
        print(done.stderr, end="", file=sys.stderr, flush=True)
        if done.returncode == 0 or not unlisted.search(done.stderr):
            return done.returncode
        if time.monotonic() - began + PAUSE_SECONDS > PIP_LIMIT_SECONDS:
            print(f"::error::{index} still does not show pip {NAME} {version}: asked {asked} times over "
                  f"{spent(began)}, at {page}. This job uploads nothing and can be run again.")
            return 1
        print(f"{index} does not show pip {NAME} {version} yet, after {spent(began)}; asking again "
              f"in {PAUSE_SECONDS:g} seconds", flush=True)
        time.sleep(PAUSE_SECONDS)


def main(argv: list[str]) -> int:
    if argv[:1] == ["pip"] and len(argv) >= 4 and argv[1] in INDEXES:
        return run_pip(argv[1], argv[2], argv[3:])
    if argv[:1] == ["tag"] and len(argv) == 2:
        wrong = check_tag(argv[1])
        ok = f"{argv[1]}: the version and the CHANGELOG entry agree"
    elif argv[:1] == ["dist"] and len(argv) == 2:
        wrong, ok = check_dist(Path(argv[1])), "the files are ready for an index"
    elif argv[:1] == ["index"] and len(argv) == 4 and argv[1] in INDEXES:
        wrong, ok = check_index(argv[1], Path(argv[2]), argv[3]), f"{argv[1]} serves these files"
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print("\n".join(wrong) if wrong else ok)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
