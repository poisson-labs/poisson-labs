"""How the pin plan reads a Break finding: `poisson_break.reapply.chosen(path)`, asked of Break in a
child process, so that Break is never loaded into the server's own process.

The server imports only the standard library, Prove's and Trace's packages and the lab's own
(tests/f1_distribution: `test_f1_7_no_file_imports_a_third_party_module_but_mcp_and_poisson_graphs_two`
and `test_f1_s3_the_server_imports_only_the_standard_library_the_tools_and_the_labs_own`). It reaches
Break the way it reaches Prove's `config_hash`: in a child of the lab's own Python.

Each test runs `server._pinjob.read_finding` in a fresh interpreter of its own, so that what that
process has loaded afterwards is the read's doing and nothing else's.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import f17_documents as docs

pytestmark = pytest.mark.unit

#: Every field of Break's answer that the plan reads.
FIELDS = ("finding", "hunt", "condition", "cases", "judged_by", "case", "seed", "seed_from", "pinnable", "why_not")

READ = r'''
import json, sys
sys.dont_write_bytecode = True
from poisson_labs.server import _pinjob
from poisson_labs.server import _wire as wire
said = {}
try:
    got = _pinjob.read_finding(sys.argv[1])
    said["read"] = {name: getattr(got, name) for name in json.loads(sys.argv[2])}
except wire.Refuse as refused:
    said["refused"] = [refused.error, refused.reason]
said["loaded"] = sorted(name for name in sys.modules if name == "poisson_break" or name.startswith("poisson_break."))
print(json.dumps(said, default=list))
'''

CHOSEN = r'''
import dataclasses, json, sys
sys.dont_write_bytecode = True
from poisson_break.reapply import chosen
print(json.dumps(dataclasses.asdict(chosen(sys.argv[1])), default=list))
'''


def _python(script: str, *args: str, environ: dict[str, str] | None = None) -> Any:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(environ or {})}
    done = subprocess.run([sys.executable, "-c", script, *args], capture_output=True, text=True, timeout=180, env=env, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def _read(path: Path, environ: dict[str, str] | None = None) -> dict[str, Any]:
    return _python(READ, str(path), json.dumps(FIELDS), environ=environ)


@pytest.mark.parametrize("condition", [docs.CONDITION, "input:customer_text=empty"], ids=["pinnable", "not-pinnable"])
def test_a_finding_is_read_as_break_reads_it_and_break_stays_out_of_the_servers_process(tmp_path: Path, condition: str) -> None:
    """The plan reads every field Break's `chosen(path)` gives, as Break gives it, and the process
    that read it has loaded no module of Break's."""
    finding = docs.write_finding(tmp_path / "loose" / "3.toml", judged_by="break", condition=condition)
    said = _read(finding)
    assert "refused" not in said, said
    assert said["read"] == _python(CHOSEN, str(finding)), said["read"]
    assert said["loaded"] == [], f"the server's process loaded {said['loaded']}"


@pytest.mark.parametrize("problem", ["not_toml", "other_schema"])
def test_a_finding_break_cannot_read_is_a_bad_request_naming_the_finding(tmp_path: Path, problem: str) -> None:
    """A file Break refuses (its `ReapplyError`) is 400 `bad_request`, `finding`, as before; the
    process loaded none of Break."""
    file = tmp_path / "findings" / "9.toml"
    file.parent.mkdir(parents=True)
    text = "this is { not toml" if problem == "not_toml" else docs.finding_toml().replace("poisson_break.finding/1", "poisson_break.finding/9")
    file.write_text(text, encoding="utf-8")
    said = _read(file)
    assert said["refused"] == ["bad_request", "finding"], said
    assert said["loaded"] == [], said


def test_a_missing_finding_file_is_not_found_and_break_is_not_asked(tmp_path: Path) -> None:
    said = _read(tmp_path / "nowhere" / "3.toml")
    assert said["refused"][0] == "not_found", said
    assert said["loaded"] == [], said


def test_with_no_break_installed_a_finding_is_not_in_this_version(tmp_path: Path) -> None:
    """Where Break cannot be imported, a finding plan is `not_in_this_version`, as before. A
    stand-in package that refuses to import is put first on the path of the reader and its child."""
    shadow = tmp_path / "shadow" / "poisson_break"
    shadow.mkdir(parents=True)
    (shadow / "__init__.py").write_text('raise ImportError("no Break here")\n', encoding="utf-8")
    finding = docs.write_finding(tmp_path / "loose" / "3.toml", judged_by="break")
    path = os.pathsep.join(p for p in (str(shadow.parent), os.environ.get("PYTHONPATH", "")) if p)
    said = _read(finding, environ={"PYTHONPATH": path})
    assert said["refused"][0] == "not_in_this_version", said
