"""The `setup` tool's `accepted` is the server's word, read from the lab's home.

Whether a person accepted `poisson.toml` is kept in the lab's home. The server's setup read
gives the file's digest (`sha256`) and the digest of the file the home holds as accepted
(`accepted_sha256`); the file as it stands is accepted only when the two are equal. The
checkout's own record, `.poisson/lab/registration.json`, arrives with a repository and can be
rewritten by it, so it says nothing of what a person on this machine accepted: the tool never
reads it to decide `accepted`.

Lane S, through the lab's own local server and `poisson mcp` in a child process; and the
tool against the stand-in backend, whose setup read gives both digests as the server does.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

import pytest

import f6p_backend as b
from f6p_support import Lab

UNSEEN = "\n# a line nobody was shown\n"


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _changed_with_its_record(world: Any, text: str) -> None:
    """What a checkout can do to itself: a new setup file, with the registration's digest and
    accept time rewritten to name it, and the copy of "the accepted file" rewritten to it."""
    data = text.encode("utf-8")
    lab = world.folder / ".poisson" / "lab"
    (world.folder / "poisson.toml").write_bytes(data)
    (lab / "accepted.toml").write_bytes(data)
    record = json.loads((lab / "registration.json").read_text(encoding="utf-8"))
    record.update(setup_sha256=_digest(data), accepted_at="2026-11-20T00:00:00Z")
    (lab / "registration.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


@pytest.mark.server
def test_a_changed_file_is_not_accepted_for_what_its_checkout_says(world: Any) -> None:
    """A file edited after its accept, with the checkout's registration rewritten to name the
    edited file: the server says it is another file than the one accepted, and so does the
    tool, with `result` `unaccepted` and `next` the step that walks it."""
    text = (world.folder / "poisson.toml").read_text(encoding="utf-8")
    _changed_with_its_record(world, text + UNSEEN)
    held = world.setup()
    assert held["accepted_at"] is not None and held["accepted_sha256"] != held["sha256"], held
    doc = world.mcp(("setup", {}))[0].doc
    assert doc["accepted"] is False, doc["accepted"]
    assert doc["result"] == "unaccepted" and doc["answer"]["next"] == "poisson setup", (doc["result"], doc["answer"])


@pytest.mark.server
def test_the_accepted_file_untouched_is_accepted_with_no_record_in_the_checkout(world: Any) -> None:
    """What the home holds is enough: the accepted file, untouched, is accepted even when the
    checkout holds no registration of it."""
    (world.folder / ".poisson" / "lab" / "registration.json").unlink()
    held = world.setup()
    assert held["accepted_sha256"] == held["sha256"], held
    doc = world.mcp(("setup", {}))[0].doc
    assert doc["accepted"] is True and doc["result"] == "set_up", (doc["accepted"], doc["result"])


def test_the_tool_reads_the_two_digests_of_the_setup_read(lab: Lab) -> None:
    """Against the stand-in backend: a file with an accept time whose digest is not the
    accepted one is unaccepted, whatever the folder's own record says; the same file whose
    digest is the accepted one is set up; a read with no accepted digest (a server from before
    it gave one) is unaccepted."""
    document = lab.backend.setups[b.SYSTEM]
    other = dict(document, accepted_sha256=_digest(b"another file"))
    lab.backend.setups[b.SYSTEM] = other
    doc = lab.one("setup", {}).doc
    assert doc["accepted"] is False and doc["result"] == "unaccepted", (doc["accepted"], doc["result"])
    lab.backend.setups[b.SYSTEM] = dict(document, accepted_sha256=document["sha256"])
    doc = lab.one("setup", {}).doc
    assert doc["accepted"] is True and doc["result"] == "set_up", (doc["accepted"], doc["result"])
    lab.backend.setups[b.SYSTEM] = {key: value for key, value in document.items() if key != "accepted_sha256"}
    doc = lab.one("setup", {}).doc
    assert doc["accepted"] is False and doc["result"] == "unaccepted", (doc["accepted"], doc["result"])
