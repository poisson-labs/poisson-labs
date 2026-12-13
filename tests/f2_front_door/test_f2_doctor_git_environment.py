"""What `poisson doctor` hands the one program it starts.

`doctor` starts `git version` to read git's version. That child needs to be found and to print
one line: it is given `PATH`, `HOME`, and `LANG` and `LC_ALL` when they are set, and nothing
else of the environment `poisson` was started in. A key in the shell is never handed to a
program that does not need it.
"""

from __future__ import annotations

import pytest
from f2_support import SCENES, Box

#: A value that would be a secret, under names shaped like the keys a shell holds.
VALUE = "sk-F2-PLANTED-KEY-VALUE-7f3a"
PLANTED = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "POISSON_LAB_TOKEN", "AWS_SECRET_ACCESS_KEY", "MY_OWN_SERVICE_KEY")
#: What the child is given, and the three names a shell writes into its own environment.
GIVEN = {"PATH", "HOME", "LANG", "LC_ALL"}
SHELLS_OWN = {"PWD", "OLDPWD", "SHLVL", "_"}


def _git_that_notes_its_environment(box: Box) -> None:
    """A `git` on PATH that writes the environment it was started with, then answers."""
    program = box.bin / "git"
    program.write_text(
        f"#!/bin/sh\n/usr/bin/env > '{box.harness / 'git.env'}'\nprintf '%s\\n' 'git version 2.44.0'\n", encoding="utf-8"
    )
    program.chmod(0o755)


def _handed(box: Box) -> dict[str, str]:
    lines = (box.harness / "git.env").read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


@pytest.mark.parametrize("line", [("doctor",), ("doctor", "--json")], ids=["doctor", "doctor --json"])
def test_doctor_hands_git_no_variable_named_like_a_key(box: Box, line: tuple[str, ...]) -> None:
    SCENES["installed"][0](box)
    _git_that_notes_its_environment(box)
    ran = box.run(*line, env={name: VALUE for name in PLANTED})
    assert ran.code in (0, 1), ran.said
    assert "2.44.0" in ran.out, "the planted git was not the one asked"
    handed = _handed(box)
    for name in PLANTED:
        assert name not in handed, f"git version was started with {name}"
    assert VALUE not in "\n".join(handed.values()), "a planted value reached git version under another name"


def test_doctor_hands_git_the_path_the_home_and_the_locale_and_nothing_else(box: Box) -> None:
    SCENES["installed"][0](box)
    _git_that_notes_its_environment(box)
    ran = box.run("doctor", env={"LANG": "en_GB.UTF-8", "LC_ALL": "C", "LC_MESSAGES": "fr_FR.UTF-8", "EDITOR": "vi",
                                 **{name: VALUE for name in PLANTED}})
    assert ran.code in (0, 1), ran.said
    handed = _handed(box)
    assert set(handed) - SHELLS_OWN == GIVEN, sorted(handed)
    assert handed["PATH"] == str(box.bin) and handed["HOME"] == str(box.home)
    assert (handed["LANG"], handed["LC_ALL"]) == ("en_GB.UTF-8", "C")


def test_doctor_hands_git_no_locale_when_none_is_set(box: Box) -> None:
    SCENES["installed"][0](box)
    _git_that_notes_its_environment(box)
    ran = box.run("doctor")
    assert ran.code in (0, 1), ran.said
    assert set(_handed(box)) - SHELLS_OWN == {"PATH", "HOME"}, sorted(_handed(box))
