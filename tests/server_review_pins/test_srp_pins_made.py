"""Making a pin: the key that made it is held across a restart, a finding's path tells a client
nothing of the machine's files, a folder's name is never read as an option, and the lab's copy of
a pin is the person's alone to read."""

from __future__ import annotations

import re
import stat
from pathlib import Path
from typing import Any

import pytest

pytestmark = [pytest.mark.server, pytest.mark.recorder, pytest.mark.wire]


def _job(world: Any) -> dict:
    plan, job = world.recorded()
    assert job["status"] == "done", world.log(job["name"])
    return job


def test_a_pin_made_with_a_key_is_made_once_across_a_restart(world: Any) -> None:
    """O51 sent again with its key and its body after the server started again: the pin it
    made, and no second pin."""
    job = _job(world)
    path, body = f"/systems/{world.s}/pins", {"from": job["name"]}
    first = world.api.post(path, body, key="srp-pin-key").must_be(201).json
    world.backend.restart()
    again = world.api.post(path, body, key="srp-pin-key")
    names = [pin["name"] for pin in world.pins()]
    assert names == [first["name"]], f"the same key and body after a restart answered {again.status} and left the pins {names}"


def test_a_findings_path_says_the_same_whether_or_not_a_file_is_there(world: Any, tmp_path: Path) -> None:
    """A pin plan asked by the MCP client with a finding at a path outside the system's folder:
    the answer is the same for a file that is there and for one that is not, so the call tells
    nothing of which files the machine holds."""
    there = tmp_path / "some-private-file.txt"
    there.write_text("not a finding\n", encoding="utf-8")
    mcp = world.api.with_(client="mcp")
    said = []
    for path in (there, tmp_path / "no-such-file.txt"):
        reply = mcp.post(f"/systems/{world.s}/plans", {"kind": "pin", "pin_of": {"finding": str(path)}, "cap_usd": "1.00"})
        said.append((reply.status, (reply.json or {}).get("error"), (reply.json or {}).get("reason")))
    assert said[0] == said[1], f"a file that is there answers {said[0]}, one that is not answers {said[1]}"


@pytest.mark.parametrize("to", ["-rf", "tests/-v", "-p"])
def test_a_folder_name_that_starts_with_a_dash_is_not_taken(world: Any, to: str) -> None:
    """`to` is written into the copy command a person pastes. A part of it that starts with a
    dash is 400 `bad_request`, or is written so that `mkdir` and `cp` cannot read it as an option."""
    reply = world.make(_job(world)["name"], to=to)
    command = (reply.json or {}).get("copy") if reply.status == 201 else None
    safe = reply.status == 400 or (command is not None and f"mkdir -p -- " in command and " -- " in command.split("&&")[1])
    assert safe, f"`to` {to!r} answered {reply.status} with the copy command {command!r}"


def test_the_labs_copy_of_a_pin_is_the_persons_alone_to_read(world: Any) -> None:
    """Every file the lab keeps of a pin under its home's pins folder, its recorded conversation
    among them, is readable by its owner only."""
    world.pinned()
    kept = [path for path in (world.home / "pins").rglob("*") if path.is_file()]
    assert kept, "no pin was kept"
    open_to_others = sorted(f"{path.relative_to(world.home)} {stat.S_IMODE(path.stat().st_mode):o}" for path in kept
                            if stat.S_IMODE(path.stat().st_mode) & 0o077)
    assert open_to_others == [], f"home is {stat.S_IMODE(world.home.stat().st_mode):o}; readable by others: {open_to_others}"


def test_a_pin_of_one_system_is_not_pinned_again_from_another(world: Any, tmp_path: Path) -> None:
    """A second system on the machine asks for a pin plan that pins again a pin of the first:
    refused or not found, as a run of another system is when a plan names it."""
    import shutil

    pin = world.pinned()
    other = tmp_path / "another-system"
    shutil.copytree(world.folder, other, symlinks=True)
    setup = other / "poisson.toml"
    text = setup.read_text(encoding="utf-8")
    renamed = re.sub(rf'(?ms)(^\[system\].*?^name\s*=\s*)"{world.s}"', r'\1"another-system"', text, count=1)
    assert renamed != text, "the system's name is not in its setup file as the test expects"
    setup.write_text(renamed, encoding="utf-8")
    made = world.api.post("/systems", {"dir": str(other)})
    assert made.status in (200, 201), (made.status, made.json)
    slug = made.json["system"] if "system" in made.json else made.json["name"]
    assert slug != world.s, f"the copy registered as the same system: {slug}"
    reply = world.api.post(f"/systems/{slug}/plans", {"kind": "pin", "pin_of": {"pin": pin["name"]}, "cap_usd": "1.00"})
    assert reply.status != 201, (
        f"system {slug} was given a plan ({reply.status}, ready {reply.json.get('ready')}) that pins again {pin['name']}, a pin of {world.s}")
