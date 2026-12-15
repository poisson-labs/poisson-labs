"""`poisson mcp install` and `poisson doctor` say one name for a checkout, and the README says
what the plain install writes.

Run on the demo laid down in a folder: a real repo with an accepted `poisson.toml`, the real
downstream layer and no made-up answer.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import kd_support as s


def run(world: Any, *args: str) -> str:
    env = world._chat_environ()
    (Path(env["HOME"]) / ".claude").mkdir(parents=True, exist_ok=True)          # Claude Code is on this machine
    ran = subprocess.run([sys.executable, "-m", "poisson_labs", *args], cwd=world.folder, env=env, capture_output=True, text=True,
                         timeout=120, check=False)
    assert ran.returncode == 0, ran.stdout + ran.stderr
    return ran.stdout


def files(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file() and ".git/" not in p.relative_to(folder).as_posix() + "/"}


def doctors_checkout(out: str) -> str:
    [line] = [line for line in out.splitlines() if line.startswith("this checkout")]
    return line[len("this checkout"):].strip()


def test_the_doctor_says_the_name_the_install_says(world: Any) -> None:
    world.lay()
    installed = run(world, "mcp", "install", "--for", "claude-code")
    named = re.search(r"^    this checkout is ([^ .]+)\.", installed, re.M)
    assert named is not None, installed
    checkout = doctors_checkout(run(world, "doctor"))
    assert checkout.split(" · ")[0] == named.group(1), (checkout, installed)
    assert "no repo name yet" not in checkout
    # Both say the name is not a recorded one, and how to record another.
    assert "--here NAME records another" in checkout and "--here NAME records another" in installed
    # The document still says what is recorded: nothing.
    assert json.loads(run(world, "doctor", "--json"))["here"] is None


def test_a_recorded_name_is_said_by_both_with_no_more_words(world: Any) -> None:
    world.lay()
    named = re.search(r"^    this checkout is ([^ .]+)\.", run(world, "mcp", "install", "--for", "claude-code"), re.M)
    assert named is not None
    installed = run(world, "mcp", "install", "--here", named.group(1))
    assert f"    this checkout is {named.group(1)}." in installed.splitlines(), installed
    assert doctors_checkout(run(world, "doctor")) == named.group(1)


def test_the_plain_install_writes_the_agents_config_and_nothing_else(world: Any) -> None:
    """What the README says of it: one file, the coding agent's config. The lab's own record of
    the checkout is written with `--here`, `--repo` or `--accept`."""
    world.lay()
    before = files(world.folder)
    run(world, "mcp", "install", "--for", "claude-code")
    after = files(world.folder)
    assert {name for name in after if after[name] != before.get(name)} == {".mcp.json"}
    run(world, "mcp", "install", "--accept")
    assert {name for name in files(world.folder) if files(world.folder)[name] != after.get(name)} == {".poisson/lab/registration.json"}
    readme = " ".join((s.REPO / "README.md").read_text(encoding="utf-8").split())
    assert ("`poisson mcp install --for claude-code` writes your coding agent's config file in the project (`.mcp.json` for Claude Code) "
            "and nothing else. With `--here`, `--repo` or `--accept` it also writes the lab's own record of the checkout under "
            "`.poisson/lab/` beside `poisson.toml`.") in readme
