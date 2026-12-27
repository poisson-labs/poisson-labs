"""Build the team image's files.

    DOCKER_HOST=<a Linux Docker Engine> python team/image/make_image.py \\
        --out FOLDER [--wheels WHEELS] [--tags 0.1.4-t1,0.1.4-t2] [--cpus amd64,arm64] [--stand-ins]

For each tag and each CPU type it builds `poisson-labs/team:<tag>` from `team/Dockerfile` and
writes `poisson-team-<tag>-linux-<cpu>.tar.gz` with `<file>.sha256` beside it, as they are
handed over. One tag holds one CPU type's image at a time in an engine, so each is saved and
removed before the next. Without `--tags` the one tag is `<the lab's version>-t1`; without
`--cpus` the one CPU type is the Docker engine's own. It needs `uv` and `docker` on PATH, and
reaches PyPI, Debian's archive and the base image's registry.

Without `--wheels` it downloads the folder of wheels itself, from PyPI: hatchling and what it
needs, each row of the README's tested-with table, and poisson-graph at its pin.

The build installs the five tools from PyPI at `team/pins.toml`'s versions, and puts Prove's
wheel and each of its requirements in the image's wheelhouse, from which a system's environment
is built on the server with no network.

The context holds:
- `wheels/`: poisson-labs built from this tree (`uv build`, offline, with hatchling from
  `--wheels`), and every wheel `team/pins.toml` marks `from-commit` (in a stand-in build,
  poisson-graph's too), taken from `--wheels`;
- `requirements.txt` and `tools.json`: the lab's environment and the tools' own, from
  `team/pins.toml`; `constraints.txt`: the lab's requirements at the tested-with versions, the
  versions in `--wheels`, and each distribution `team/pins.toml` pins at its pin; `marks.json`;
- `team/` (the package and `compose.template.yaml`), `record.py`, `uv-requirements.txt`.

With `--stand-ins` four tools are stand-ins under their own names, built here (poisson-graph is
the real one, from `--wheels`):
Prove is the shared contract tests' own stand-in (`tests/contract/standins/prove_cli.py` and its
store reader), with the documents the contract fixture gives it, each rollout taking two
seconds and $0.04; Trace, Tasks and Break answer their version and nothing more. The image's
records say so: each is marked `from-commit` with a `+standin` version.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

TEAM = Path(__file__).resolve().parents[1]
REPO = TEAM.parent
CONTRACT_STANDINS = REPO / "tests" / "contract" / "standins"
FIXTURE = REPO / "contract-tests" / "src" / "poisson_contract_tests" / "fixture"
STANDIN = "+standin"


def lab_version() -> str:
    text = (REPO / "src" / "poisson_labs" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]+)"', text).group(1)


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


# ---------------------------------------------------------------- wheels written here


def wheel(out: Path, name: str, version: str, files: dict[str, bytes], scripts: dict[str, str], summary: str) -> Path:
    """A pure-Python wheel, written whole (PEP 427), with fixed times so two builds agree."""
    dist = re.sub(r"[-_.]+", "_", name)
    info = f"{dist}-{version}.dist-info"
    meta = (f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\nSummary: {summary}\nLicense: MIT\n"
            "Requires-Python: >=3.11\n").encode()
    entries = dict(files)
    entries[f"{info}/METADATA"] = meta
    entries[f"{info}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: team/image/make_image.py\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    if scripts:
        entries[f"{info}/entry_points.txt"] = ("[console_scripts]\n" + "".join(f"{k} = {v}\n" for k, v in scripts.items())).encode()
    record = io.StringIO()
    writer = csv.writer(record, lineterminator="\n")
    for path, data in entries.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        writer.writerow([path, f"sha256={digest}", len(data)])
    writer.writerow([f"{info}/RECORD", "", ""])
    entries[f"{info}/RECORD"] = record.getvalue().encode()
    target = out / f"{dist}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for path, data in entries.items():
            item = zipfile.ZipInfo(path, date_time=(2026, 11, 1, 0, 0, 0))
            item.external_attr = 0o644 << 16
            z.writestr(item, data, zipfile.ZIP_DEFLATED)
    return target


PROVE_CLI = '''"""The team image's stand-in Prove command: the shared contract tests' stand-in,
`prove_cli.py`, copied whole beside this file, reading the documents packed with it. It runs no
model, reads no key, spends nothing, and records nothing of its own."""

import sys
from pathlib import Path

from . import _contract_standin as standin

VERSION = "{version}"
standin.DATA = Path(__file__).resolve().parent / "data"
standin._record = lambda tool: None


def main():
    if sys.argv[1:2] in (["--version"], ["version"]):
        print(f"poisson-prove {{VERSION}}")
        return 0
    return standin.main(sys.argv[1:])


def entry():
    sys.exit(main())
'''

TOOL_CLI = '''"""The team image's stand-in {tool}: it answers its version, and nothing more."""

import sys

VERSION = "{version}"


def entry():
    if sys.argv[1:2] in (["--version"], ["version"]):
        print(f"{tool} {{VERSION}}")
        sys.exit(0)
    sys.stderr.write("{tool}: this is the team image check's stand-in; it answers nothing but its version.\\n")
    sys.exit(2)
'''


def prove_standin(out: Path, version: str) -> Path:
    site = CONTRACT_STANDINS / "site" / "poisson_prove"
    files = {
        "poisson_prove/__init__.py": (site / "__init__.py").read_text(encoding="utf-8").replace('"0.5.0+standin"', json.dumps(version)).encode(),
        "poisson_prove/store.py": (site / "store.py").read_bytes(),
        "poisson_prove/_contract_standin.py": (CONTRACT_STANDINS / "prove_cli.py").read_bytes(),
        "poisson_prove/cli.py": PROVE_CLI.format(version=version).encode(),
    }
    manifest = json.loads((FIXTURE / "fixture.json").read_text(encoding="utf-8"))
    first = manifest["prove"]["comparisons"][0]
    scenarios = list(manifest["system"]["scenarios"])
    data = {
        "sweep.json": (FIXTURE / manifest["prove"]["documents"]["sweep"]).read_bytes(),
        "diff_default.json": (FIXTURE / first["diff"]).read_bytes(),
        "check_default.json": (FIXTURE / first["check"]).read_bytes(),
        "scenarios.json": (json.dumps(scenarios, indent=2) + "\n").encode(),
        "config_hashes.json": b"{}\n",
        # Two seconds and $0.04 a rollout: a sweep of the sandbox's 12 rollouts runs about 24
        # seconds, long enough to be stopped part way, and spends $0.48.
        "script.json": (json.dumps({"default": {"outcome": "resolved", "cost_usd": "0.04", "delay_ms": 2000, "failure": None},
                                    "replicates": 3}, indent=2) + "\n").encode(),
    }
    for name, body in data.items():
        files[f"poisson_prove/data/{name}"] = body
    return wheel(out, "poisson-prove", version, files, {"poisson-prove": "poisson_prove.cli:entry"},
                 "The team image check's stand-in Prove.")


def tool_standin(out: Path, tool: str, version: str) -> Path:
    module = tool.replace("-", "_")
    files = {f"{module}/__init__.py": f'__version__ = "{version}"\nSTAND_IN = True\n'.encode(),
             f"{module}/cli.py": TOOL_CLI.format(tool=tool, version=version).encode()}
    return wheel(out, tool, version, files, {tool: f"{module}.cli:entry"}, f"The team image check's stand-in {tool}.")


# ---------------------------------------------------------------- the context


def constraints(wheels: Path, pinned: dict[str, str]) -> list[str]:
    """The tested-with versions: one exact version a distribution, the newest in `wheels`.

    A distribution team/pins.toml pins is held at its pin instead (in a build with the tools
    stood in, its `+standin` version): poisson-labs requires the tools, so they are installed in
    the lab's environment too, and every environment holds them at the image's pins."""
    found: dict[str, tuple[tuple[int, ...], str]] = {}
    for f in wheels.glob("*.whl"):
        name, version = f.name.split("-")[:2]
        key = tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.]", re.sub(r"[^0-9.]", ".", version)) if x != "")
        if norm(name) not in found or key > found[norm(name)][0]:
            found[norm(name)] = (key, version)
    skip = {"hatchling", "pathspec", "pluggy", "trove-classifiers", "editables", "trustme"}
    held = {n: v for n, (_, v) in found.items() if n not in skip}
    held.update({norm(n): v for n, v in pinned.items()})
    return [f"{n}=={v}" for n, v in sorted(held.items())]


def context(folder: Path, wheels_in: Path, stand_ins: bool) -> dict[str, str]:
    pins = tomllib.loads((TEAM / "pins.toml").read_text(encoding="utf-8"))
    wheels = folder / "wheels"
    wheels.mkdir(parents=True)
    version = lab_version()
    subprocess.run(["uv", "build", "--wheel", "--offline", "--find-links", str(wheels_in), "--out-dir", str(wheels), str(REPO)],
                   check=True, env={**os.environ, "UV_NO_CACHE": "1"}, capture_output=True)
    marks: dict[str, str] = {}
    lab: list[str] = []
    tools: dict[str, dict] = {}
    pinned: dict[str, str] = {}
    for pin in pins["pin"]:
        name, ver, env, mark = pin["name"], pin["version"], pin["env"], pin.get("mark", "final")
        if stand_ins and pin.get("tool") and name != "poisson-graph":
            ver, mark = ver.split("+")[0] + STANDIN, "from-commit"
            (prove_standin if name == "poisson-prove" else lambda o, v: tool_standin(o, name, v))(wheels, ver)
        elif (mark == "from-commit" or (stand_ins and pin.get("tool"))) and name != "poisson-labs":
            # A wheel that is not installed from PyPI: one built from a commit, and in a
            # stand-in build the one real tool, whose wheel is in the folder of wheels.
            dist = re.sub(r"[-_.]+", "_", name)
            found = sorted(wheels_in.glob(f"{dist}-{ver}-*.whl"))
            if not found:
                raise SystemExit(f"make_image: {wheels_in} holds no {name} {ver}")
            shutil.copy(found[0], wheels / found[0].name)
        marks[name] = mark
        pinned[name] = ver
        line = f"{name}=={ver}"
        if env == "/opt/poisson/lab":
            lab.append(line)
        else:
            tool = env.rsplit("/", 1)[-1]
            tools.setdefault(tool, {"requirements": [], "commands": [name] if pin.get("tool") else []})["requirements"].append(line)
    (folder / "requirements.txt").write_text("\n".join(lab) + "\n", encoding="utf-8")
    (folder / "constraints.txt").write_text("\n".join(constraints(wheels_in, pinned)) + "\n", encoding="utf-8")
    (folder / "tools.json").write_text(json.dumps(tools, indent=2) + "\n", encoding="utf-8")
    (folder / "marks.json").write_text(json.dumps(marks, indent=2) + "\n", encoding="utf-8")
    shutil.copytree(TEAM / "src", folder / "team" / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy(TEAM / "compose.template.yaml", folder / "team" / "compose.template.yaml")
    # The licence and the notice travel with the code they cover, the EFF wordlist among it.
    for name in ("LICENSE", "NOTICE"):
        shutil.copy(REPO / name, folder / "team" / name)
    shutil.copy(TEAM / "image" / "record.py", folder / "record.py")
    shutil.copy(TEAM / "uv-requirements.txt", folder / "uv-requirements.txt")
    shutil.copy(TEAM / "Dockerfile", folder / "Dockerfile")
    return {"version": version}


def image_python() -> str:
    """The image's Python, `3.12`, read from the base image team/Dockerfile names."""
    return re.search(r"(?m)^ARG BASE=python:(\d+\.\d+)", (TEAM / "Dockerfile").read_text(encoding="utf-8")).group(1)


def tested_with() -> list[str]:
    """The README's tested-with table, one `name==version` a row."""
    rows = re.findall(r"(?m)^\|\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*\|\s*([0-9][^|\s]*)\s*\|\s*$", (REPO / "README.md").read_text(encoding="utf-8"))
    return [f"{name}=={version}" for name, version in rows if name != "Python"]


def download_wheels(folder: Path) -> None:
    """The folder `--wheels` names, made here from PyPI: hatchling and what it needs (the lab's
    wheel is built with it), the tested-with table's rows (the versions the lab's own requirements
    are held to) and poisson-graph at its pin (a stand-in build copies its wheel in). Every one
    is a wheel for any platform, asked for as the image's Python would."""
    pins = tomllib.loads((TEAM / "pins.toml").read_text(encoding="utf-8"))
    graph = [f"{p['name']}=={p['version']}" for p in pins["pin"] if p["name"] == "poisson-graph"]
    try:
        import pip  # noqa: F401
        pip_line = [sys.executable, "-m", "pip"]
    except ImportError:
        pip_line = ["uv", "tool", "run", "pip"]
    base = [*pip_line, "download", "--quiet", "--disable-pip-version-check", "--only-binary=:all:", "--python-version", image_python(),
            "--platform", "any", "--dest", str(folder)]
    for line in ([*base, "hatchling"], [*base, "--no-deps", *tested_with()], [*base, "--no-deps", *graph]):
        done = subprocess.run(line, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            raise SystemExit("make_image: the folder of wheels could not be downloaded from PyPI:\n" + done.stderr[-2000:])


def engine_cpu() -> str:
    """The Docker engine's own CPU type, as an image's platform names it."""
    done = subprocess.run(["docker", "info", "--format", "{{.Architecture}}"], capture_output=True, text=True, check=False)
    found = done.stdout.strip()
    if done.returncode != 0 or not found:
        raise SystemExit("make_image: `docker info` did not answer: DOCKER_HOST must name a Linux Docker Engine")
    return {"x86_64": "amd64", "aarch64": "arm64"}.get(found, found)


def docker(*args: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], check=True, **kw)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--wheels", default="", help="a folder of wheels: hatchling, poisson-graph, the tested-with versions; "
                                                     "downloaded from PyPI when not given")
    parser.add_argument("--tags", default="")
    parser.add_argument("--cpus", default="", help="amd64, arm64 or both; the Docker engine's own when not given")
    parser.add_argument("--stand-ins", action="store_true")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tags = [t for t in args.tags.split(",") if t] or [f"{lab_version()}-t1"]
    for needed in ("uv", "docker"):
        if shutil.which(needed) is None:
            raise SystemExit(f"make_image: {needed} is not on PATH, and the build needs it")
    cpus = [c for c in args.cpus.split(",") if c] or [engine_cpu()]
    with tempfile.TemporaryDirectory(prefix="poisson-team-context-") as held:
        folder = Path(held) / "context"
        folder.mkdir()
        wheels = Path(args.wheels) if args.wheels else Path(held) / "wheels"
        if not args.wheels:
            wheels.mkdir()
            download_wheels(wheels)
        context(folder, wheels, args.stand_ins)
        for tag in tags:
            image = f"poisson-labs/team:{tag}"
            for cpu in cpus:
                docker("build", "--quiet", "--platform", f"linux/{cpu}", "--build-arg", f"TAG={tag}", "-t", image, str(folder),
                       stdout=subprocess.DEVNULL)
                target = out / f"poisson-team-{tag}-linux-{cpu}.tar.gz"
                with open(target, "wb") as sink:
                    save = subprocess.Popen(["docker", "save", image], stdout=subprocess.PIPE)
                    gzip = subprocess.run(["gzip", "-n", "-6"], stdin=save.stdout, stdout=sink, check=True)
                    save.stdout.close()
                    if save.wait() != 0 or gzip.returncode != 0:
                        raise SystemExit(f"make_image: saving {image} for {cpu} failed")
                digest = hashlib.sha256(target.read_bytes()).hexdigest()
                (out / (target.name + ".sha256")).write_text(f"{digest}  {target.name}\n", encoding="utf-8")
                docker("rmi", image, stdout=subprocess.DEVNULL)
                print(f"{target.name}  {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
