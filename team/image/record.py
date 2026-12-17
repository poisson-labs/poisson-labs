"""Run inside the team image's build (team/Dockerfile), as its last step, with the image's own
Python. It finishes the image and writes its records:

1. Each tool whose pins do not resolve beside the lab's environment gets its own environment
   under `/opt/poisson/tools/<tool>`, its commands linked into `/opt/poisson/bin`.
2. `poisson_team` is put on the lab environment's path (a `.pth` file: it is no distribution and
   not in the poisson-labs wheel), with `/opt/poisson/bin/poisson-team` and the Prove shim
   `/opt/poisson/bin/poisson-prove`.
3. `/opt/poisson/pins.toml`: one `[[pin]]` a distribution of every environment, with its exact
   version, its environment, whether it is one of the five tools, its mark, and the sha256 of
   every file it installed, read from the installed metadata itself; the build fails when a
   version is not the one asked for, or when `uv pip check` is not clean.
4. `/opt/poisson/tested-with.txt` (the tested-with table's `name | version` rows, a
   pre-release or from-commit one marked, and one Python row) and
   `/opt/poisson/sbom.spdx.json` (every pin, and Debian's packages at the base image's digest).
5. `/opt/poisson/prove-requirements.txt`: Prove and its requirements, each by the hash of its
   file in the wheelhouse, for a system's environment. A wheel the wheelhouse does not hold yet
   (Prove from PyPI, and each of its requirements) is downloaded into it here, from PyPI, at
   the version the lab's environment holds, for this image's CPU type. A running container
   downloads none: a system's environment is built from the wheelhouse offline.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

OPT = Path("/opt/poisson")
LAB = OPT / "lab"
TOOLS = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "poisson-graph")
UV = str(OPT / "bin" / "uv")
LOOK = r'''
import hashlib, importlib.metadata as md, json, os
out = {}
for d in md.distributions():
    files = {}
    for f in d.files or []:
        p = d.locate_file(f)
        if os.path.isfile(p) and not str(f).endswith(".pyc") and "__pycache__" not in str(f):
            files[str(f)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    out[d.metadata["Name"].lower().replace("_", "-")] = {"version": d.version, "files": files,
        "requires": d.requires or []}
print(json.dumps(out))
'''


def run(*argv: str) -> str:
    done = subprocess.run(list(argv), capture_output=True, text=True, check=False)
    if done.returncode != 0:
        sys.stderr.write(f"record: {' '.join(argv)} failed:\n{done.stdout}\n{done.stderr}\n")
        raise SystemExit(1)
    return done.stdout


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def script(path: Path, module: str) -> None:
    path.write_text(f"#!{LAB}/bin/python\nimport sys\nfrom {module} import main\nsys.exit(main(sys.argv[1:]))\n", encoding="utf-8")
    path.chmod(0o755)


def download(name: str, version: str) -> Path | None:
    """One wheel from PyPI into the wheelhouse, at exactly `version`, for this image's Python
    and CPU type; `None` when PyPI has none."""
    done = subprocess.run(["/usr/local/bin/python3", "-m", "pip", "download", "--quiet", "--disable-pip-version-check", "--no-deps",
                           "--only-binary=:all:", "--dest", str(OPT / "wheels"), f"{name}=={version}"],
                          capture_output=True, text=True, check=False)
    if done.returncode != 0:
        sys.stderr.write(done.stderr[-2000:])
        return None
    for wheel in (OPT / "wheels").glob("*.whl"):
        parts = wheel.name.split("-")
        if norm(parts[0]) == name and parts[1] == version:
            return wheel
    return None


def toml_string(value: str) -> str:
    return json.dumps(value)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True)
    parser.add_argument("--stage", required=True)
    args = parser.parse_args()
    stage = Path(args.stage)
    tools = json.loads((stage / "tools.json").read_text())
    marks = json.loads((stage / "marks.json").read_text())
    asked = {}
    for line in (stage / "requirements.txt").read_text().splitlines() + (stage / "constraints.txt").read_text().splitlines():
        found = re.match(r"^\s*([A-Za-z0-9_.-]+)==([^\s;#]+)", line)
        if found:
            asked.setdefault(norm(found.group(1)), found.group(2))

    # 1. the tools' own environments
    for tool, how in tools.items():
        env = OPT / "tools" / tool
        run(UV, "venv", "--quiet", "--python", "/usr/local/bin/python3", str(env))
        run(UV, "pip", "install", "--quiet", "--python", str(env / "bin" / "python"), "--find-links", str(OPT / "wheels"),
            "-c", str(stage / "constraints.txt"), *how["requirements"])
        for command in how.get("commands", []):
            link = OPT / "bin" / command
            if link.exists() or link.is_symlink():
                link.unlink()
            link.symlink_to(env / "bin" / command)
        for req in how["requirements"]:
            found = re.match(r"^\s*([A-Za-z0-9_.-]+)==([^\s;#]+)", req)
            if found:
                asked.setdefault(norm(found.group(1)), found.group(2))

    # 2. poisson_team, its command and the shim
    site = Path(run(str(LAB / "bin" / "python"), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])").strip())
    (site / "poisson_team.pth").write_text(str(OPT / "team" / "src") + "\n", encoding="utf-8")
    script(OPT / "bin" / "poisson-team", "poisson_team.__main__")
    script(OPT / "bin" / "poisson-prove", "poisson_team.shim")
    run(str(LAB / "bin" / "python"), "-m", "compileall", "-q", str(OPT / "team" / "src"))

    # 3. pins.toml, read from what is installed
    envs = [LAB] + sorted(p for p in (OPT / "tools").iterdir() if (p / "bin" / "python").exists())
    found_envs = {}
    for env in envs:
        found_envs[str(env)] = json.loads(run(str(env / "bin" / "python"), "-c", LOOK))
        run(UV, "pip", "check", "--quiet", "--python", str(env / "bin" / "python"))
    seen_version: dict[str, str] = {}
    lines = ['# The team image\'s pins, read from the installed',
             f'# metadata of every environment of poisson-labs/team:{args.tag}. Changed only by a new image.',
             'schema = "poisson.team.pins/1"', f"image = {toml_string('poisson-labs/team:' + args.tag)}", ""]
    for env, dists in found_envs.items():
        for name in sorted(dists):
            dist = dists[name]
            want = asked.get(norm(name))
            if want is not None and want != dist["version"]:
                sys.stderr.write(f"record: {name} in {env} is {dist['version']}, not the pinned {want}\n")
                return 1
            if seen_version.setdefault(name, dist["version"]) != dist["version"]:
                sys.stderr.write(f"record: {name} is {seen_version[name]} in one environment and {dist['version']} in another\n")
                return 1
            mark = marks.get(name, "final")
            lines += ["[[pin]]", f"name = {toml_string(name)}", f"version = {toml_string(dist['version'])}",
                      f"env = {toml_string(env)}", f"tool = {'true' if name in TOOLS else 'false'}", f"mark = {toml_string(mark)}",
                      "[pin.files]"]
            lines += [f"{toml_string(path)} = {toml_string(digest)}" for path, digest in sorted(dist["files"].items())]
            lines.append("")
    missing = [t for t in TOOLS if t not in seen_version]
    if missing:
        sys.stderr.write(f"record: the image holds no {', '.join(missing)}\n")
        return 1
    (OPT / "pins.toml").write_text("\n".join(lines), encoding="utf-8")

    # 4. tested-with.txt and the bill of materials
    python = run("/usr/local/bin/python3", "-c", "import platform; print(platform.python_version())").strip()
    rows = []
    for name in sorted(seen_version):
        suffix = {"pre-release": " (pre-release)", "from-commit": " (from-commit)"}.get(marks.get(name, "final"), "")
        rows.append(f"{name} | {seen_version[name]}{suffix}")
    rows.append(f"Python | {python}")
    (OPT / "tested-with.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    debs = []
    for line in run("dpkg-query", "-W", "-f", "${Package}\t${Version}\n").splitlines():
        package, _, version = line.partition("\t")
        if package:
            debs.append((package, version))
    packages = []
    for i, (name, version) in enumerate(sorted(seen_version.items())):
        packages.append({"SPDXID": f"SPDXRef-Python-{i}", "name": name, "versionInfo": version, "downloadLocation": "NOASSERTION",
                         "filesAnalyzed": False, "externalRefs": [{"referenceCategory": "PACKAGE-MANAGER", "referenceType": "purl",
                                                                   "referenceLocator": f"pkg:pypi/{name}@{version}"}]})
    for i, (name, version) in enumerate(debs):
        packages.append({"SPDXID": f"SPDXRef-Debian-{i}", "name": name, "versionInfo": version, "downloadLocation": "NOASSERTION",
                         "filesAnalyzed": False, "externalRefs": [{"referenceCategory": "PACKAGE-MANAGER", "referenceType": "purl",
                                                                   "referenceLocator": f"pkg:deb/debian/{name}@{version}"}]})
    packages.append({"SPDXID": "SPDXRef-Python-runtime", "name": "python", "versionInfo": python, "downloadLocation": "NOASSERTION",
                     "filesAnalyzed": False})
    sbom = {"spdxVersion": "SPDX-2.3", "dataLicense": "CC0-1.0", "SPDXID": "SPDXRef-DOCUMENT",
            "name": f"poisson-labs/team:{args.tag}", "documentNamespace": f"https://spdx.org/spdxdocs/poisson-labs-team-{args.tag}",
            "creationInfo": {"creators": ["Tool: team/image/record.py"], "created": "1970-01-01T00:00:00Z"},
            "packages": packages}
    (OPT / "sbom.spdx.json").write_text(json.dumps(sbom, indent=1) + "\n", encoding="utf-8")

    # 5. what a system's environment takes from the wheelhouse: Prove, and what it requires
    lab = found_envs[str(LAB)]
    wheels = {}
    for wheel in (OPT / "wheels").glob("*.whl"):
        parts = wheel.name.split("-")
        wheels[(norm(parts[0]), parts[1])] = wheel
    # Prove and everything it requires, each requirement with the extras it is asked with: a
    # requirement written `name[extra]` brings what `name` requires under that extra too.
    wanted: list[tuple[str, frozenset[str]]] = [("poisson-prove", frozenset())]
    seen: set[tuple[str, frozenset[str]]] = set()
    listed: dict[str, str] = {}
    while wanted:
        name, extras = wanted.pop()
        if (name, extras) in seen:
            continue
        seen.add((name, extras))
        dist = lab.get(name)
        if dist is None:
            continue
        if name not in listed:
            wheel = wheels.get((name, dist["version"])) or download(name, dist["version"])
            if wheel is None:
                sys.stderr.write(f"record: the wheelhouse holds no {name} {dist['version']}, which Prove needs, "
                                 "and PyPI gave no wheel of it for this image\n")
                return 1
            listed[name] = f"{name}=={dist['version']} --hash=sha256:{hashlib.sha256(wheel.read_bytes()).hexdigest()}"
        for req in dist["requires"]:
            spec, _, marker = req.partition(";")
            under = {norm(e) for e in re.findall(r"""extra\s*==\s*['"]([^'"]+)['"]""", marker)}
            if under and not under & extras:
                continue
            found = re.match(r"^\s*([A-Za-z0-9_.-]+)\s*(?:\[([^\]]*)\])?", spec)
            if found:
                wanted.append((norm(found.group(1)), frozenset(norm(e) for e in (found.group(2) or "").split(",") if e.strip())))
    out = list(listed.values())
    (OPT / "prove-requirements.txt").write_text("\n".join(sorted(out)) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
