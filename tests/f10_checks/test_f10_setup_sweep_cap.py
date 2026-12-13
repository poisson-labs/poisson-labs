"""`poisson github setup` on a setup file that holds its cap only as `[sweep] cap_usd`.

That form is no cap: a file accepted before accepting ran the loader check can still hold it, and
it counts as having none. So the cap question offers no default from it, and an empty answer
ends setup with nothing written, as for a file with no cap at all.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import f10_support as s


def checkout_with_sweep_cap(tmp: Path) -> Path:
    repo = s.checkout_for_setup(tmp, cap=False)
    file = repo / "poisson.toml"
    text, put = re.subn(r"(\[sweep\]\n(?:[^\[\n][^\n]*\n)*)", lambda m: m.group(1) + 'cap_usd = "60.00"\n', file.read_text(encoding="utf-8"), count=1)
    assert put == 1 and "[cap]" not in text, "the fixture's file has no [sweep] table, or still a [cap]"
    file.write_text(text, encoding="utf-8")
    s.git(repo, "commit", "-q", "-am", "The cap only in [sweep] cap_usd")
    subprocess.run(["git", "push", "-q", "origin", "main"], cwd=repo, check=True, capture_output=True)
    return repo


def test_a_sweep_cap_usd_alone_is_offered_as_no_cap_and_an_empty_answer_ends_setup(tmp_path: Path) -> None:
    repo = checkout_with_sweep_cap(tmp_path)
    asked = s.setup(repo, {"cap": ""})
    assert "60.00" not in asked.text_of("cap"), asked.text_of("cap")
    assert "write" not in asked.order and not (repo / ".github").exists()
