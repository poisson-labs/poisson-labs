"""Accepting a setup file (`PUT /systems/{system}/setup`) runs the same loader check as the setup
check (`POST /setup/check`): a file the harness's loader refuses is not accepted, so no accepted
file is one a run refuses.

The file here holds its cap in an older form, `[sweep] cap_usd` with a bare `[cap]`. The loader
does not read `[sweep] cap_usd`, so a run of that file fails to load; it is refused at accept as
the check refuses it, and nothing is written.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import f9_repos as repos
import f9_support as s


def _stage_3_text(folder: Path) -> str:
    """A proposal accepted as typed, with its cap moved from `[cap] usd` to `[sweep] cap_usd`."""
    text = s.accepted_text(s.propose(folder))
    text, moved = re.subn(r"^(\[cap\][ \t]*\r?\n)usd = 2\.00\r?\n", r"\1", text, count=1, flags=re.M)
    assert moved == 1, "the accepted text holds no [cap] usd = 2.00 to move"
    text, moved = re.subn(r"^(\[sweep\][ \t]*\r?\n)", '\\1cap_usd = "2.00"\n', text, count=1, flags=re.M)
    assert moved == 1, "the accepted text has no [sweep] table"
    return text


def test_accept_refuses_a_file_the_loader_refuses_as_the_check_does(served, tmp_path: Path) -> None:
    """The check names the loader's refusal of the file; accepting the same text is 400
    `invalid_setup`, and neither the file nor the registration moves."""
    lab = served()
    repo = repos.chat(tmp_path / "stage-3-cap")
    lab.up(repo.folder)
    name = s.system_name(repo.folder)
    text = _stage_3_text(repo.folder)
    problems = lab.api.post("/setup/check", {"system": name, "text": text}).must_be(200).json["problems"]
    assert problems, "the check passes a file the loader refuses"
    file = repo.folder / "poisson.toml"
    before = file.read_bytes() if file.exists() else None
    registration = repo.folder / ".poisson" / "lab" / "registration.json"
    held = registration.read_bytes() if registration.exists() else None
    refused = lab.accept(name, text)
    assert refused.status == 400, refused.text
    assert (refused.json["error"], refused.json["reason"]) == ("bad_request", "invalid_setup"), refused.json
    assert (file.read_bytes() if file.exists() else None) == before, "a refused accept wrote the file"
    assert (registration.read_bytes() if registration.exists() else None) == held, "a refused accept moved the registration"


def test_accept_takes_a_file_the_loader_loads(served, tmp_path: Path) -> None:
    """The same file with its cap in `[cap] usd`, as the check passes it, is accepted."""
    lab = served()
    repo = repos.chat(tmp_path / "typed-cap")
    lab.up(repo.folder)
    name = s.system_name(repo.folder)
    text = s.accepted_text(s.propose(repo.folder))
    assert lab.api.post("/setup/check", {"system": name, "text": text}).must_be(200).json["problems"] == []
    accepted: Any = lab.accept(name, text).must_be(200).json
    assert json.dumps(accepted)
