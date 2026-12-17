"""The team image with the real tools, as `team/image/make_image.py` builds it without
`--stand-ins`: the image a team runs.

The rest of the image lane is proven against an image whose tools are stand-ins. This file loads
the other one, named by `POISSON_TEAM_REAL_IMAGES` (a folder holding its file for this engine's
CPU type and the file's sha256), and holds what a stand-in image cannot show: the five tools are
the releases `team/pins.toml` names, and Prove with every one of its requirements is in the
image's wheelhouse, so a system's environment is built on the server with no network.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tomllib
from pathlib import Path
from typing import Any

import f14_support as s
import image_lane as il
import pytest

pytestmark = pytest.mark.image_lane

TOOLS = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "poisson-graph")
_LOADED: dict[str, str] = {}


def real_image() -> str:
    """The real-tools image, loaded after its sha256 is checked; its tag."""
    folder = os.environ.get("POISSON_TEAM_REAL_IMAGES")
    if not folder or not Path(folder).is_dir():
        pytest.fail("waiting: the image with the real tools (POISSON_TEAM_REAL_IMAGES names no folder; "
                    "`python team/image/make_image.py --out FOLDER` builds its file)")
    info = il.docker("info", "--format", "{{.Architecture}}", timeout=60)
    assert info.returncode == 0, "the image lane needs a Docker Engine: `docker info` did not answer"
    cpu = il.CPU.get(il.out(info).strip(), il.out(info).strip())
    files = [f for f in sorted(Path(folder).iterdir()) if (m := il.FILE.match(f.name)) and m.group("cpu") == cpu]
    if not files:
        pytest.fail(f"waiting: {folder} holds no image file for {cpu}")
    file = files[-1]
    tag = il.FILE.match(file.name).group("tag")
    if str(file) not in _LOADED:
        want = (file.parent / (file.name + ".sha256")).read_text().split()[0]
        assert hashlib.sha256(file.read_bytes()).hexdigest() == want, f"{file.name}: its sha256 is not the one written beside it"
        il.docker("load", "-i", str(file), check=True, timeout=1800)
        _LOADED[str(file)] = f"poisson-labs/team:{tag}"
    return _LOADED[str(file)]


def inside(image: str, *argv: str, entrypoint: str = "sh", tmp: bool = False) -> Any:
    """One command in a container of the image with no network."""
    return il.docker("run", "--rm", "--label", il.LABEL, "--network", "none", *(["--tmpfs", "/tmp:exec"] if tmp else []),
                     "--entrypoint", entrypoint, image, *argv, timeout=900)


def chosen() -> dict[str, dict[str, Any]]:
    return {p["name"]: p for p in tomllib.loads((s.TEAM_ROOT / "pins.toml").read_text())["pin"]}


def test_the_five_tools_are_the_releases_the_pins_name_and_none_is_a_stand_in() -> None:
    image = real_image()
    held = tomllib.loads(il.out(inside(image, "/opt/poisson/pins.toml", entrypoint="cat")))
    installed = {p["name"]: p for p in held["pin"] if p["env"] == "/opt/poisson/lab"}
    want = chosen()
    for tool in TOOLS:
        assert tool in installed, f"the image's lab environment holds no {tool}"
        assert installed[tool]["version"] == want[tool]["version"], f"{tool}: {installed[tool]['version']}, pinned {want[tool]['version']}"
        assert "+" not in installed[tool]["version"] and installed[tool]["mark"] == want[tool]["mark"], f"{tool} is not the release: {installed[tool]['mark']}"
    for tool in TOOLS:
        said = inside(image, "--version", entrypoint=tool)
        assert said.returncode == 0 and want[tool]["version"] in il.out(said), f"{tool} --version: {il.out(said)!r}"
    doctor = il.out(inside(image, "doctor", entrypoint="poisson"))
    for tool in TOOLS:
        assert re.search(rf"(?m)^{re.escape(tool)}\s+{re.escape(want[tool]['version'])}\b", doctor), f"poisson doctor does not print {tool} at its pin:\n{doctor}"


def test_the_wheelhouse_holds_prove_and_each_of_its_requirements_by_the_hash_written() -> None:
    image = real_image()
    lines = [ln for ln in il.out(inside(image, "/opt/poisson/prove-requirements.txt", entrypoint="cat")).splitlines() if ln.strip()]
    wanted = {}
    for line in lines:
        found = re.fullmatch(r"(\S+)==(\S+) --hash=sha256:([0-9a-f]{64})", line)
        assert found, f"not a pinned, hashed requirement: {line}"
        wanted[found.group(1)] = (found.group(2), found.group(3))
    assert wanted.get("poisson-prove", ("",))[0] == chosen()["poisson-prove"]["version"]
    assert len(wanted) > 1, "the real Prove has requirements, and each is listed"
    code = ("import hashlib, json, pathlib\n"
            "print(json.dumps({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in pathlib.Path('/opt/poisson/wheels').glob('*.whl')}))")
    held = json.loads(il.out(inside(image, "-c", code, entrypoint="python")))
    by_hash = {digest: name for name, digest in held.items()}
    for name, (version, digest) in wanted.items():
        assert digest in by_hash, f"the wheelhouse holds no wheel of {name} {version} with the hash written for it"
        assert f"-{version}-" in by_hash[digest]


def test_a_system_environment_gets_the_real_prove_from_the_wheelhouse_with_no_network() -> None:
    """What the lab does when it registers a system (`poisson_team.envs.build`'s first two steps),
    in a container with no network at all."""
    image = real_image()
    script = ("set -eu; export UV_CACHE_DIR=/tmp/uv-cache UV_PYTHON_DOWNLOADS=never; "
              "uv venv --quiet --python /usr/local/bin/python3 /tmp/env; "
              "uv pip install --quiet --python /tmp/env/bin/python --offline --no-index --find-links /opt/poisson/wheels "
              "--require-hashes -r /opt/poisson/prove-requirements.txt; "
              "/tmp/env/bin/poisson-prove --version; /tmp/env/bin/python -c 'import poisson_prove, numpy, pyarrow; print(poisson_prove.__file__)'")
    done = inside(image, "-c", script, tmp=True)
    assert done.returncode == 0, f"the environment was not built offline:\n{done.stderr.decode(errors='replace')[-2000:]}"
    assert chosen()["poisson-prove"]["version"] in il.out(done) and "/tmp/env/" in il.out(done)
