"""`poisson doctor` on a setup file a run cannot load, and in a second copy of a folder that is
already a system.

A file a run reads (it holds `schema = "poisson.setup/2"` or an `[entry]`) is held to the loader
a run uses, as the setup check and the server's accept hold it: doctor says the line and the
reason on its `poisson.toml` line, its document says `poisson_toml` is `refused`, and it is not
ready. In a folder whose `poisson.toml` names a system another folder already is, doctor says the
folder is not registered, and is not ready. Doctor still reads only, and its exit code is still
about what is installed.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import f9_repos as repos
import f9_support as s

READY = "ready  ask your coding agent"
NOT_LOADED = "a run cannot load it"
ELSEWHERE = "another folder is already a system under this poisson.toml's [system] name"


def _doctor(lab, folder: Path, *args: str):
    return s.poisson("doctor", "--dir", str(folder), *args, env=lab.environ(), cwd=folder)


def _line(screen: str, label: str) -> str:
    return next(line for line in screen.splitlines() if line.startswith(label))


def _set_up(lab, tmp_path: Path) -> tuple[repos.Repo, str]:
    repo = repos.chat(tmp_path / repos.SYSTEM)
    lab.up(repo.folder)
    return repo, (repo.folder / "poisson.toml").read_text(encoding="utf-8")


def test_doctor_is_not_ready_on_a_run_file_the_loader_refuses_and_says_the_line_and_reason(served, tmp_path: Path) -> None:
    lab = served()
    repo, text = _set_up(lab, tmp_path)
    control = _doctor(lab, repo.folder)
    assert NOT_LOADED not in control.stdout, control.stdout
    assert json.loads(_doctor(lab, repo.folder, "--json").stdout)["poisson_toml"] == "found"
    assert 'type = "categorical"' in text
    refused = text.replace('type = "categorical"', 'type = "continuous"')
    (repo.folder / "poisson.toml").write_text(refused, encoding="utf-8")
    at = repos.line_of(refused, 'type = "continuous"')
    before = s.snapshot(repo.folder)
    ran = _doctor(lab, repo.folder)
    said = _line(ran.stdout, "poisson.toml")
    assert NOT_LOADED in said and f"line {at}:" in said and "must be categorical" in said, said
    assert "continuous" not in ran.stdout, "a value of the file's is printed"
    last = ran.stdout.rstrip("\n").splitlines()[-1]
    assert last.startswith("not ready"), last
    if control.stdout.rstrip("\n").splitlines()[-1].startswith(READY):
        # Nothing else is in the way on this machine: the file is the next step said.
        assert f"line {at}:" in last and "must be categorical" in last and "poisson doctor again" in last, last
    doc = json.loads(_doctor(lab, repo.folder, "--json").stdout)
    assert doc["ready"] is False and doc["poisson_toml"] == "refused" and doc["system"] == repos.SYSTEM, doc
    assert ran.returncode == control.returncode, "the exit code is about what is installed"
    assert s.snapshot(repo.folder) == before, "doctor wrote into the folder"


def test_doctor_does_not_hold_a_file_no_run_reads_to_the_loader(served, tmp_path: Path) -> None:
    """A file that only names the system and what depends on what is the downstream tool's: it
    has no `schema` and no `[entry]`, no run is planned from it, and the loader is not asked."""
    lab = served()
    folder = tmp_path / "declared"
    folder.mkdir()
    (folder / ".git").mkdir()
    (folder / "poisson.toml").write_text(
        '[system]\nname = "declared"\nid = "declared"\n\n[depends.declared]\nkind = "agent"\nrepo = "declared"\n'
        'version_from = "git"\ncited = ["declared:agent.py:1"]\n', encoding="utf-8")
    ran = _doctor(lab, folder)
    assert NOT_LOADED not in ran.stdout and _line(ran.stdout, "poisson.toml").endswith("system declared"), ran.stdout
    assert json.loads(_doctor(lab, folder, "--json").stdout)["poisson_toml"] == "found"


def test_doctor_in_a_second_copy_of_a_system_says_it_is_not_registered(served, tmp_path: Path) -> None:
    lab = served()
    repo, _ = _set_up(lab, tmp_path)
    first = _doctor(lab, repo.folder)
    assert ELSEWHERE not in first.stdout, first.stdout
    copy = tmp_path / "copy" / repos.SYSTEM
    shutil.copytree(repo.folder, copy)
    ran = _doctor(lab, copy)
    assert "not registered" in _line(ran.stdout, "this checkout") and ELSEWHERE in _line(ran.stdout, "this checkout"), ran.stdout
    last = ran.stdout.rstrip("\n").splitlines()[-1]
    assert last.startswith("not ready"), last
    if first.stdout.rstrip("\n").splitlines()[-1].startswith(READY):
        assert ELSEWHERE in last, last
    doc = json.loads(_doctor(lab, copy, "--json").stdout)
    assert doc["ready"] is False and doc["poisson_toml"] == "found", doc
