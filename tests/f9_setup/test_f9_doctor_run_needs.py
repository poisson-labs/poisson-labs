"""`poisson doctor` in a folder whose agent a run could not record, or could not call its model.

Two things a run needs are not in the repo: the package that records the agent's steps, and the key
its model is called with. With either missing the folder is not ready, and the last line says what to
do. Only a file a run reads is asked about; a demo's recorded replies need no key.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import poisson_labs

import f9_repos as repos
import f9_support as s

READY = "ready  ask your coding agent"
KEY = "OPENAI_API_KEY"
LANGCHAIN = "openinference-instrumentation-langchain==0.1.76"


@pytest.fixture
def desk(tmp_path: Path) -> Any:
    """A folder set up for a run, its key in its `.env`, on a machine whose keychain holds none.
    Doctor runs with this environment's own tools and nothing of this shell's."""
    repo = repos.chat(tmp_path / repos.SYSTEM)
    (repo.folder / "poisson.toml").write_text(s.accepted_text(s.propose(repo.folder)), encoding="utf-8")
    (tmp_path / "bin").mkdir()
    (tmp_path / "nobody").mkdir()
    keychain = tmp_path / "bin" / "security"
    keychain.write_text("#!/bin/sh\nexit 44\n", encoding="utf-8")
    keychain.chmod(0o755)

    class Desk:
        folder = repo.folder
        file = repo.folder / "poisson.toml"
        env = {"HOME": str(tmp_path / "nobody"), "PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", "NO_COLOR": "1",
               "PYTHONPATH": str(Path(poisson_labs.__file__).resolve().parents[1]), "PYTHONDONTWRITEBYTECODE": "1"}

        def screen(self, **env: str) -> str:
            return s.poisson("doctor", env={**self.env, **env}, cwd=self.folder).stdout

        def last(self, **env: str) -> str:
            return self.screen(**env).rstrip("\n").splitlines()[-1]

        def facts(self, **env: str) -> dict[str, Any]:
            return json.loads(s.poisson("doctor", "--json", env={**self.env, **env}, cwd=self.folder).stdout)

        def instrument(self, *names: str) -> None:
            text = self.file.read_text(encoding="utf-8")
            line = next(one for one in text.splitlines() if one.startswith("instrument = "))
            self.file.write_text(text.replace(line, f"instrument = {json.dumps(list(names))}"), encoding="utf-8")

        def no_key(self) -> None:
            (self.folder / ".env").unlink()

    return Desk()


def test_with_both_there_the_folder_is_ready(desk: Any) -> None:
    assert desk.last().startswith(READY), desk.screen()
    facts = desk.facts()
    assert facts["ready"] is True and "capture_missing" not in facts and "keys_missing" not in facts


def test_a_missing_capture_package_is_said_with_the_line_that_installs_it(desk: Any) -> None:
    desk.instrument("langchain")
    last = desk.last()
    assert last.startswith("not ready  the package that records this agent's steps is not installed. run: "), last
    assert LANGCHAIN in last, last
    facts = desk.facts()
    assert facts["ready"] is False and facts["capture_missing"] == ["langchain"]


def test_a_name_no_known_package_provides_is_said_by_its_place_in_the_file(desk: Any) -> None:
    desk.instrument("my_own_recorder")
    last = desk.last()
    assert last == ("not ready  no installed package provides my_own_recorder, which [capture] instrument in poisson.toml names. "
                    "install the one that does, then run poisson doctor again"), last


def test_a_missing_key_is_said_with_where_to_put_it(desk: Any) -> None:
    desk.no_key()
    assert desk.last() == (f"not ready  the key {KEY} was not found. set it in your shell or in this folder's .env, "
                           "then run poisson doctor again"), desk.screen()
    facts = desk.facts()
    assert facts["ready"] is False and facts["keys_missing"] == [KEY]


@pytest.mark.parametrize("where", ["the shell", "the keys folder"])
def test_a_key_found_anywhere_a_run_looks_is_enough(desk: Any, tmp_path: Path, where: str) -> None:
    desk.no_key()
    if where == "the shell":
        found = {KEY: "PLANTED-value"}
    else:
        (tmp_path / "keys").mkdir()
        (tmp_path / "keys" / KEY).write_text("PLANTED-value\n", encoding="utf-8")
        found = {"POISSON_LAB_KEYS_DIR": str(tmp_path / "keys")}
    screen = desk.screen(**found)
    assert screen.rstrip("\n").splitlines()[-1].startswith(READY) and "PLANTED-value" not in screen, screen


def test_the_package_is_said_before_the_key(desk: Any) -> None:
    desk.no_key()
    desk.instrument("langchain")
    assert LANGCHAIN in desk.last()
    facts = desk.facts()
    assert facts["capture_missing"] == ["langchain"] and facts["keys_missing"] == [KEY]


def test_a_file_no_run_reads_is_asked_about_neither(desk: Any) -> None:
    desk.no_key()
    desk.file.write_text('[system]\nname = "declared"\nid = "declared"\n\n[depends.declared]\nkind = "agent"\nrepo = "declared"\n'
                         'version_from = "git"\ncited = ["declared:agent/app.py:1"]\n', encoding="utf-8")
    assert desk.last().startswith(READY), desk.screen()
