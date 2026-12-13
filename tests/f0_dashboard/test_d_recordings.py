"""The stand-in's recordings are the recorder's own, whole, and hold nothing of the machine.

`standin/record.py` writes every recording in `standin/recorded/` from a local server and, beside
them, `SHA256SUMS`: one line a recording, its SHA-256 and its file name. A recording edited by hand
no longer matches its line, and a recording the recorder did not write has none. Paths in the
recordings are placeholders; the one path-like text the contract fixture plants on purpose is the
fixture's own.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

RECORDED = Path(__file__).resolve().parent / "standin" / "recorded"
SUMS = RECORDED / "SHA256SUMS"
#: The fixture's planted path, held on purpose so that a client showing a tool's path is caught.
PLANTED = re.compile(r"/PCT-PATH-MARKER-[0-9a-f]+/home/someone")
#: What a path of a machine starts with, on the systems the lab runs on.
MACHINE = ("/Users/", "/home/", "/var/folders/", "/private/", "/tmp/", "/root/", "C:\\\\", "~/")


def sums() -> dict[str, str]:
    assert SUMS.is_file(), "the recordings have no SHA256SUMS beside them"
    held: dict[str, str] = {}
    for line in SUMS.read_text(encoding="utf-8").splitlines():
        found = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+\.json)", line)
        assert found, f"a line of SHA256SUMS is not `<sha256>  <file>`: {line!r}"
        held[found.group(2)] = found.group(1)
    return held


def test_every_recording_has_a_checksum_and_matches_it() -> None:
    held = sums()
    present = sorted(p.name for p in RECORDED.glob("*.json"))
    assert sorted(held) == present, f"SHA256SUMS names {sorted(held)}, the folder holds {present}"
    for name, digest in held.items():
        assert hashlib.sha256((RECORDED / name).read_bytes()).hexdigest() == digest, f"{name} is not as the recorder wrote it"


def test_the_recordings_are_the_three_scenes_and_no_file_made_by_hand() -> None:
    assert sorted(p.name for p in RECORDED.glob("*.json")) == ["base.json", "behind.json", "worded.json"]


def test_no_recording_holds_a_path_of_the_machine_it_was_made_on() -> None:
    for path in sorted(RECORDED.glob("*.json")):
        text = PLANTED.sub("", path.read_text(encoding="utf-8"))
        found = sorted({machine for machine in MACHINE if machine in text})
        assert found == [], f"{path.name} holds a path of a machine: {found}"
