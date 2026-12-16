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


# ---- more of the same rules


def test_the_key_that_made_a_pin_answers_it_after_a_restart_and_no_other_call(world: Any) -> None:
    """After a restart the key answers the pin on the call that made it, marked as a replay,
    and is refused on another call."""
    job = _job(world)
    path, body = f"/systems/{world.s}/pins", {"from": job["name"]}
    first = world.api.post(path, body, key="srp-pin-key-two").must_be(201).json
    world.backend.restart()
    again = world.api.post(path, body, key="srp-pin-key-two")
    assert again.status == 201 and again.json["name"] == first["name"] and again.headers.get("idempotent-replayed") == "true"
    world.api.post(f"/systems/{world.s}/plans", body, key="srp-pin-key-two").must_be_error(409, "refused", "key_reused")
    world.api.post(path, {**body, "to": "spec"}, key="srp-pin-key-two").must_be_error(409, "refused", "key_reused")


def test_what_holds_a_pins_key_is_not_copied_into_the_repo(world: Any) -> None:
    """The key that made a pin is kept beside the folder the copy command copies, the person's
    alone to read, and the command a person runs brings none of it into the repo."""
    job = _job(world)
    record = world.api.post(f"/systems/{world.s}/pins", {"from": job["name"]}, key="srp-pin-key-three").must_be(201).json
    kept = world.home / "pins" / record["name"] / "made.json"
    assert kept.is_file() and stat.S_IMODE(kept.stat().st_mode) == 0o600
    done = world.copy_in(record)
    assert done.returncode == 0, done.stderr
    assert not [path for path in world.folder.rglob("made.json")], "the key's record was copied into the repo"
    assert "srp-pin-key-three" not in "".join(path.read_text(encoding="utf-8", errors="replace")
                                              for path in (world.folder / "tests").rglob("*") if path.is_file())


def test_every_folder_of_the_labs_copy_of_a_pin_is_the_persons_alone(world: Any) -> None:
    world.pinned()
    open_to_others = sorted(f"{path.relative_to(world.home)} {stat.S_IMODE(path.stat().st_mode):o}"
                            for path in (world.home / "pins").rglob("*") if path.is_dir() and stat.S_IMODE(path.stat().st_mode) != 0o700)
    assert open_to_others == [], open_to_others


def test_the_modules_list_of_a_pins_files_names_each_file_it_writes() -> None:
    """The module's own list of a pin's files names every file name it writes."""
    import importlib

    pins = importlib.import_module("poisson_labs.server._pins")
    listed = pins.__doc__.split("`<to>` is the repo folder")[0]
    for name in (pins.PIN_NAME, pins.TAPE_NAME, pins.BEFORE_NAME, pins.FACTS_NAME, pins.FINDING_NAME, pins.PRODUCTION_NAME, "made.json"):
        assert f"/{name} " in listed or f"/{name}\n" in listed, f"the list of a pin's files leaves out {name}"


@pytest.mark.parametrize("to", ["-", "--", "a/-b/c", "tests/--help"])
def test_no_part_of_a_folder_name_starts_with_a_dash(world: Any, to: str) -> None:
    reply = world.make(_job(world)["name"], to=to)
    reply.must_be_error(400, "bad_request", "to")
    assert "dash" in reply.json["sentence"]


def test_a_dash_inside_a_folder_name_is_taken_and_the_command_ends_its_options(world: Any) -> None:
    """`tests/pinned-tests` is a folder like any other; the command says where options end
    before every name, and a person who runs it gets the pin where it was meant for."""
    record = world.make(_job(world)["name"], to="tests/pinned-tests").must_be(201).json
    make, copy = record["copy"].split(" && ")
    assert make == "mkdir -p -- tests/pinned-tests" and copy.startswith('cp -R -- "') and copy.endswith(' tests/pinned-tests/'), record["copy"]
    done = world.copy_in(record)
    assert done.returncode == 0, done.stderr
    assert (world.folder / "tests/pinned-tests/pinned" / record["name"] / "pin.json").is_file()


def test_a_finding_that_is_not_there_inside_the_systems_folder_is_still_not_found(world: Any, tmp_path: Path) -> None:
    """Inside the system's own folder a finding that is not there is 404, as it was; outside it,
    a file that is no finding and a file that is not there are both 400 `finding`."""
    def asked(path: Path, client: str = "cli") -> tuple[int, Any]:
        reply = world.api.with_(client=client).post(f"/systems/{world.s}/plans", {"kind": "pin", "pin_of": {"finding": str(path)}, "cap_usd": "1.00"})
        return reply.status, (reply.json or {}).get("reason")

    inside = asked(world.folder / "findings" / "no-such-finding.toml")
    if inside[0] == 501:
        pytest.skip("Break is not installed here, so no finding is read")
    assert inside[0] == 404, inside
    there = tmp_path / "outside.txt"
    there.write_text("not a finding\n", encoding="utf-8")
    for client in ("cli", "mcp"):
        assert asked(there, client) == asked(tmp_path / "no-such-file.txt", client) == (400, "finding"), client


def test_a_pin_of_this_system_is_still_pinned_again(world: Any) -> None:
    """What the rule across systems leaves as it was: a system's own pin is planned again."""
    pin = world.pinned()
    reply = world.api.post(f"/systems/{world.s}/plans", {"kind": "pin", "pin_of": {"pin": pin["name"]}, "cap_usd": "1.00"})
    assert reply.status == 201 and reply.json["does"]["again_of"] == pin["name"], (reply.status, reply.json)
