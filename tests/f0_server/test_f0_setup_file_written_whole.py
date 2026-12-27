"""The send setting goes into the setup file that is there when it is written: a file that somebody saved a moment
before keeps what they saved, a write that is not whole replaces nothing, and an empty `[cloud]` is a place for it
also where the file's last line has no end."""

from __future__ import annotations

import resource
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from f0_support import Lab

KEYED = '[cloud]\nsend = false\ntool_names = "keyed"\nkey_env = "DESK_KEY"\n'


def with_text(lab: Lab, text: str) -> Path:
    lab.api.put(f"/systems/{lab.s}/setup", {"text": text}).must_be(200)
    return lab.folder / "poisson.toml"


def without_cloud(lab: Lab) -> str:
    held = (lab.folder / "poisson.toml").read_text(encoding="utf-8")
    kept, inside = [], False
    for line in held.splitlines(keepends=True):
        inside = line.startswith("[cloud]") or (inside and not line.startswith("["))
        kept += [] if inside else [line]
    assert "cloud" not in tomllib.loads("".join(kept))
    return "".join(kept).rstrip("\n") + "\n\n"


def test_what_an_editor_saved_meanwhile_is_kept(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _lab

    before = without_cloud(lab)
    file = with_text(lab, before + "[cloud]\nsend = false\n")
    read, saved = _lab.Lab.registration, []

    def and_saves(self: Any, *args: Any, **more: Any) -> Any:
        if not saved:
            saved.append(True)
            file.write_text(before + KEYED + "# a teammate's note\n", encoding="utf-8")
        return read(self, *args, **more)

    monkeypatch.setattr(_lab.Lab, "registration", and_saves)
    reply = lab.api.put(f"/systems/{lab.s}/send", {"send": True, "by": "Sam Tester"}).must_be(200)
    assert saved and {key: reply.json[key] for key in ("send", "tool_names", "key_env")} == {"send": True, "tool_names": "keyed", "key_env": "DESK_KEY"}
    assert file.read_text(encoding="utf-8") == before + KEYED.replace("send = false", "send = true") + "# a teammate's note\n"


@contextmanager
def no_file_over(size: int) -> Iterator[None]:
    """The disk is full, for whatever this process writes past this many bytes of a file."""
    before = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, before[1]))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, before)


def test_a_write_that_is_not_whole_replaces_nothing(tmp_path: Path) -> None:
    from poisson_labs.server import _files as files

    file = tmp_path / "poisson.toml"
    file.write_bytes(b"as it was\n")
    with no_file_over(1024), pytest.raises(OSError):
        files.write_atomic(file, b"x" * 1025)
    assert file.read_bytes() == b"as it was\n" and [one.name for one in tmp_path.iterdir()] == ["poisson.toml"]
    with no_file_over(1024):
        files.write_atomic(file, b"x" * 1024)
    assert file.read_bytes() == b"x" * 1024


@pytest.mark.parametrize("header", ["[cloud]", "[cloud] # ours", "  [ cloud ]"])
@pytest.mark.parametrize("ending", ["\n", "\r\n"])
def test_an_empty_table_at_the_very_end_of_the_file_takes_the_setting(lab: Lab, header: str, ending: str) -> None:
    before = without_cloud(lab).replace("\n", ending) + header
    file = with_text(lab, before)
    assert file.read_bytes().decode("utf-8") == before
    lab.api.put(f"/systems/{lab.s}/send", {"send": True, "by": "Sam Tester"}).must_be(200)
    assert file.read_bytes().decode("utf-8") == before + f"{ending}send = true{ending}"
