"""The README's first block, typed as it is written on a machine whose own Python takes no packages.

Homebrew's Python on a Mac, and the system's on Debian, answer `pip install` with
`externally-managed-environment`. The block is read from the built wheel's README and given to a shell
whose `pip` answers so, and `poisson` must then run. A `python3.13` here is the Python running the
tests: the lane runs on each of the three the README names.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import f1_one_install as s5
import f1_support as s
from f1_support import Lab

NEEDS = "Needs Python 3.11, 3.12 or 3.13."
REFUSED = "error: externally-managed-environment"


def install_section(readme: str) -> str:
    found = re.search(r"^## Install\n(.*?)^## ", readme, re.M | re.S)
    assert found is not None, "the README has no Install section"
    return found.group(1)


def blocks(section: str) -> list[list[str]]:
    """The section's blocks of commands: runs of lines indented by four spaces."""
    return [[line[4:] for line in run.splitlines()] for run in re.findall(r"(?:^    .+\n)+", section, re.M)]


def test_which_pythons_and_the_environment_come_before_the_install_line(lab: Lab) -> None:
    section = install_section(lab.wheel.readme)
    assert blocks(section)[0] == ["python3.13 -m venv .venv", "source .venv/bin/activate", "pip install poisson-labs"]
    assert section.index(NEEDS) < section.index("python3.13 -m venv .venv")
    # Left to itself, uv takes the newest Python it finds, and Tasks is left out of an install on 3.14.
    assert blocks(section)[1] == ["uv tool install --python 3.13 poisson-labs"]


def test_the_first_block_typed_as_it_is_written_gives_a_poisson_that_runs(lab: Lab, tmp_path: Path) -> None:
    ours, here, home = tmp_path / "bin", tmp_path / "work", s.new_home(tmp_path)
    ours.mkdir()
    here.mkdir()
    for name, text in {"python3.13": f'exec "{sys.executable}" "$@"\n', "pip": f'echo "{REFUSED}" >&2\nexit 1\n'}.items():
        (ours / name).write_text("#!/bin/sh\n" + text, encoding="utf-8")
        (ours / name).chmod(0o755)
    env = {"HOME": str(home), "PATH": f"{ours}:/usr/bin:/bin", "PIP_DISABLE_PIP_VERSION_CHECK": "1", **s5.index_environ(lab)}
    typed = "\n".join(["set -e", *blocks(install_section(lab.wheel.readme))[0], "poisson --version"])
    done = s.run(["/bin/bash", "-c", typed], env=env, cwd=here)
    assert done.code == 0 and REFUSED not in str(done), str(done)
    assert lab.wheel.version in done.out.splitlines()[-1], done.out[-400:]
