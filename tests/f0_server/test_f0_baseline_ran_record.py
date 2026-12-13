"""The baseline's sweep line is a record of what ran, printed as a shell comment.

O31's `ran` is the command the baseline's job ran Prove with. That sweep spent money and ran with
`--yes`, and Prove reads `./prove.toml` when no spec is named, so the line as typed would run a
person's own spec at once if pasted in a folder that holds one. The server prints it as a shell
comment, `# poisson-prove sweep ...`: it still says what ran, it is still one non-empty line, and
pasted into a shell it runs nothing.
"""

from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path

from f0_support import Lab, shared_support


def baseline_ran(lab: Lab) -> tuple[str, str]:
    _, job = shared_support.run_to_end(lab.api, lab.fx, "baseline")
    held = lab.api.get(f"/systems/{lab.s}/baseline").must_be(200).json
    assert held["run"]["name"] == job["name"], "the job just run is not the baseline"
    return held["ran"], job["name"]


def test_the_baselines_ran_is_one_comment_line_naming_its_sweep(lab: Lab) -> None:
    ran, name = baseline_ran(lab)
    assert isinstance(ran, str) and ran.strip() and "\n" not in ran, repr(ran)
    assert ran.startswith("# poisson-prove sweep "), ran
    words = shlex.split(ran[len("# "):])
    assert words[:3] == ["poisson-prove", "sweep", "--yes"], ran
    assert "--name" in words and words[words.index("--name") + 1] == name, ran
    assert "--json" in words, ran


def test_the_baselines_ran_pasted_where_a_prove_toml_sits_runs_nothing(lab: Lab, tmp_path: Path) -> None:
    ran, _ = baseline_ran(lab)
    folder = tmp_path / "pasted"
    folder.mkdir()
    (folder / "prove.toml").write_text('[target]\nkind = "python"\n', encoding="utf-8")
    called = tmp_path / "called"
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("poisson-prove", "poisson-trace", "poisson-graph"):
        script = tools / name
        script.write_text(f'#!/bin/sh\necho "$0 $*" >> "{called}"\n', encoding="utf-8")
        script.chmod(0o755)
    env = {"PATH": f"{tools}{os.pathsep}/usr/bin{os.pathsep}/bin", "HOME": str(tmp_path)}
    done = subprocess.run(["/bin/sh", "-c", ran], cwd=folder, env=env, capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    assert not called.exists(), called.read_text(encoding="utf-8")
