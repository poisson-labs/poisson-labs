"""What `poisson approve` and `poisson init` take as "a person accepted this file": the lab's
home, asked through the server, and nothing a checkout holds.

A checkout keeps two records beside its setup file, `.poisson/lab/registration.json` and a
copy of the file as accepted, `.poisson/lab/accepted.toml`. A repository can bring both, or
change both with its file. So the commands ask the server whether the file as it stands is the
one accepted, show a walk against the checkout's copy only when that copy is the file the home
accepted, and send an agreement to where keys go together with the digest of the file it is
for, which the server refuses once the file has changed.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import re
from pathlib import Path
from typing import Any

import lab_hosts
import pp_support as pp

ACCEPT = "accept this block? [a/s]"
SEND_THEM = "Send them? [y/N]"
RUN_IT = "Run it? [y/N]"
WROTE = "wrote poisson.toml"
WALK_HEAD = "poisson.toml has not been accepted by a person as it stands."
NOTHING = "nothing was written and nothing was started."
UNSEEN = "\n# a line nobody was shown\n"


def _world(worlds: Any) -> Any:
    return worlds(system_options={"scenarios": pp.scenarios(pp.A)})


def _env(world: Any, tmp_path: Path) -> dict[str, str]:
    # Where a command finds the server that is running: the loader serves it without this file.
    (world.home / "service.address").write_text(world.api.address + "\n", encoding="utf-8")
    return {**world.backend.environment(), "TERM": "dumb", "NO_COLOR": "1", "PYTHONUTF8": "1", "BROWSER": "true",
            "XDG_STATE_HOME": str(tmp_path / "terminal-state")}


def _terminal(world: Any, tmp_path: Path, *args: str) -> Any:
    import f6p_world

    return f6p_world.Terminal(args, world.folder, _env(world, tmp_path))


def _setup(world: Any) -> dict:
    return world.api.get(f"/systems/{world.sys}/setup").must_be(200).json


def _file(world: Any) -> Path:
    return world.folder / "poisson.toml"


def _lab(world: Any, name: str) -> Path:
    return world.folder / ".poisson" / "lab" / name


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _kept(world: Any) -> list[dict]:
    return importlib.import_module("poisson_labs.server._setup").read_hosts_agreed(world.home, world.folder)


def _plan(world: Any) -> dict:
    reply = world.api.post(f"/systems/{world.sys}/plans", {"where": "this_machine", "kind": "smoke", "scenarios": [pp.A], "cap_usd": "5.00"})
    assert reply.status == 201, (reply.status, reply.json)
    return reply.json


def _reason(plan: dict) -> str | None:
    return (plan.get("not_ready") or {}).get("reason")


def _accepted_by_a_person(world: Any) -> str:
    """The file accepted through the server with one more line, so the checkout's copy of the
    accepted file and the home's record are both of this text. Gives the text."""
    text = _file(world).read_text(encoding="utf-8") + "\n# accepted by a person\n"
    world.api.put(f"/systems/{world.sys}/setup", {"text": text, "agreed_hosts": lab_hosts.asks(text)}).must_be(200)
    assert _setup(world)["sha256"] == _digest(_lab(world, "accepted.toml").read_bytes()), "the checkout's copy is not the accepted file"
    return text


def _changed_with_its_records(world: Any, text: str) -> None:
    """What a checkout can do to itself: a new setup file, with the copy of "the accepted
    file" and the registration's digest both rewritten to it."""
    data = text.encode("utf-8")
    _file(world).write_bytes(data)
    _lab(world, "accepted.toml").write_bytes(data)
    record = json.loads(_lab(world, "registration.json").read_text(encoding="utf-8"))
    record.update(setup_sha256=_digest(data), accepted_at="2026-11-20T00:00:00Z")
    _lab(world, "registration.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def _walked(term: Any, answer: str, most: int = 8) -> int:
    """Answer each block of a walk the same way until something else is asked or the command
    ends. Gives how many blocks were asked about."""
    asked, at = 0, 0
    stop = re.compile("|".join(re.escape(one) for one in (ACCEPT, SEND_THEM, RUN_IT, NOTHING, "not ready", "nothing was written")))
    for _ in range(most):
        assert term.until(stop, 120, after=at), term.text[-3000:]
        if ACCEPT not in term.text[at:]:
            break
        asked += 1
        at = term.type(answer)
        if answer != "a":
            break
    return asked


# ---- the setup read


def test_the_setup_read_gives_the_digest_of_the_file_the_home_holds_as_accepted(worlds: Any) -> None:
    """`accepted_sha256` is the digest of the file a person accepted. It equals `sha256` while
    the file is that one, stays when the file changes, and is null where nobody accepted."""
    world = _world(worlds)
    held = _setup(world)
    assert held["accepted_at"] is not None and held["accepted_sha256"] == held["sha256"] == _digest(_file(world).read_bytes())
    _changed_with_its_records(world, _file(world).read_text(encoding="utf-8") + UNSEEN)
    after = _setup(world)
    assert after["sha256"] == _digest(_file(world).read_bytes()) != after["accepted_sha256"] == held["accepted_sha256"], \
        "the checkout's own records moved what the server says was accepted"


def test_the_accepted_copy_is_shown_against_only_when_it_is_the_file_the_home_accepted(tmp_path: Path) -> None:
    """The rule both walks share, the command's and the chat's: the checkout's copy is the
    text to show changes against only when its digest is the accepted one."""
    cli = importlib.import_module("poisson_labs.setup_cli")
    copy = tmp_path / ".poisson" / "lab" / "accepted.toml"
    copy.parent.mkdir(parents=True)
    copy.write_bytes(b'[system]\nname = "sr"\n')
    digest = _digest(copy.read_bytes())
    document = {"accepted_at": "2026-11-20T00:00:00Z", "accepted_sha256": digest}
    assert cli.accepted_text(tmp_path, document) == '[system]\nname = "sr"\n'
    assert cli.accepted_text(tmp_path, {**document, "accepted_sha256": "0" * 64}) is None
    assert cli.accepted_text(tmp_path, {**document, "accepted_sha256": None}) is None
    assert cli.accepted_text(tmp_path, {"accepted_at": "2026-11-20T00:00:00Z"}) is None, "a server that names no digest"
    assert cli.accepted_text(tmp_path, {**document, "accepted_at": None}) is None
    assert cli.accepted_text(None, document) is None
    copy.write_bytes(copy.read_bytes() + b"# changed in the checkout\n")
    assert cli.accepted_text(tmp_path, document) is None


# ---- the walk of `poisson approve`


def test_approve_shows_only_what_changed_against_the_copy_a_person_accepted(worlds: Any, tmp_path: Path) -> None:
    """What holds already: after a person's accept, an edit of one block is the one block
    `poisson approve` asks about."""
    world = _world(worlds)
    text = _accepted_by_a_person(world)
    _file(world).write_text(text + UNSEEN, encoding="utf-8")
    plan = _plan(world)
    assert _reason(plan) == "setup_unaccepted"
    term = _terminal(world, tmp_path, "approve", plan["name"])
    asked = _walked(term, "a")
    assert asked == 1, f"{asked} blocks were asked about:\n{term.text[-3000:]}"
    assert term.until(re.compile(re.escape(RUN_IT) + "|" + re.escape(SEND_THEM)), 120), term.text[-2000:]
    term.type("n")
    term.end(30)
    assert WROTE in term.text


def test_approve_shows_every_block_of_a_file_whose_checkout_changed_its_accepted_copy_too(worlds: Any, tmp_path: Path) -> None:
    """A checkout that changes its setup file and, with it, the copy of "the accepted file":
    the copy is not what the home accepted, so nothing is taken as seen. Every block is asked
    about, and stopping at the first writes nothing and leaves the file unaccepted."""
    world = _world(worlds)
    text = _accepted_by_a_person(world)
    _changed_with_its_records(world, text + UNSEEN)
    plan = _plan(world)
    assert _reason(plan) == "setup_unaccepted"
    before = _file(world).read_bytes()
    term = _terminal(world, tmp_path, "approve", plan["name"])
    asked = _walked(term, "s")
    assert asked == 1, f"no block was asked about, and the file was taken as seen:\n{term.text[-3000:]}"
    done = term.end(30)
    assert done.code == 1 and NOTHING in done.out and WROTE not in done.out, done.out
    assert " 1 of 4 " in done.out, "the walk did not start at the first block"
    assert _file(world).read_bytes() == before
    held = _setup(world)
    assert held["accepted_sha256"] != held["sha256"]
    assert _reason(_plan(world)) == "setup_unaccepted"


def test_approve_asks_about_all_four_blocks_of_such_a_file_before_it_writes(worlds: Any, tmp_path: Path) -> None:
    """The same file accepted block by block: four questions, then the file is written."""
    world = _world(worlds)
    text = _accepted_by_a_person(world)
    _changed_with_its_records(world, text + UNSEEN)
    plan = _plan(world)
    term = _terminal(world, tmp_path, "approve", plan["name"])
    asked = _walked(term, "a")
    assert asked == 4, f"{asked} of the 4 blocks were asked about:\n{term.text[-3000:]}"
    assert term.until(re.compile(re.escape(RUN_IT) + "|" + re.escape(SEND_THEM)), 120), term.text[-2000:]
    term.type("n")
    term.end(30)
    assert WROTE in term.text and term.text.index(ACCEPT) < term.text.index(WROTE)


# ---- `poisson init` on a file that is there


def test_init_does_not_call_a_changed_file_accepted_for_what_its_checkout_says(worlds: Any, tmp_path: Path) -> None:
    """A file edited after its accept, with the checkout's registration rewritten to name the
    edited file: `poisson init` asks the server, so it walks the file and does not say it is
    accepted as it stands."""
    world = _world(worlds)
    text = _file(world).read_text(encoding="utf-8")
    _changed_with_its_records(world, text + UNSEEN)
    _lab(world, "accepted.toml").unlink()
    assert _reason(_plan(world)) == "setup_unaccepted"
    term = _terminal(world, tmp_path, "init")
    stop = re.compile(re.escape(ACCEPT) + "|accepted as it stands")
    assert term.until(stop, 120), term.text[-3000:]
    assert "accepted as it stands" not in term.text.replace("no person has accepted it as it stands", ""), \
        f"a file nobody accepted was called accepted:\n{term.text[-2000:]}"
    assert "no person has accepted it as it stands" in term.text and ACCEPT in term.text
    term.type("s")
    done = term.end(30)
    assert "nothing was written" in done.out, done.out
    assert _reason(_plan(world)) == "setup_unaccepted"


def test_init_says_a_file_accepted_as_it_stands_is_up_to_date(worlds: Any, tmp_path: Path) -> None:
    """What holds already: the accepted file, untouched, is said to be accepted."""
    world = _world(worlds)
    term = _terminal(world, tmp_path, "init")
    done = term.end(120)
    assert done.code == 0 and "up to date  poisson.toml is accepted as it stands" in done.out and ACCEPT not in done.out, done.out


# ---- where keys go: the question, and what its yes is sent with


def _held_back(world: Any) -> dict:
    lab_hosts.forget(world.home, world.folder)
    plan = world.planned(kind="smoke")
    assert plan["not_ready"]["reason"] == "hosts_unagreed", plan["not_ready"]
    return plan


def test_approve_walks_a_file_edited_after_the_plan_before_it_asks_where_keys_go(worlds: Any, tmp_path: Path) -> None:
    """A plan held back for its `[[hosts]]` rows, and the file edited after the plan was made:
    the file is checked against the home's acceptance first, so the edit is walked before the
    question about addresses, and stopping there agrees to nothing and accepts nothing."""
    world = _world(worlds)
    plan = _held_back(world)
    _file(world).write_text(_file(world).read_text(encoding="utf-8") + UNSEEN, encoding="utf-8")
    term = _terminal(world, tmp_path, "approve", plan["name"])
    assert term.until(re.compile(re.escape(ACCEPT) + "|" + re.escape(SEND_THEM)), 120), term.text[-3000:]
    assert SEND_THEM not in term.text, f"the addresses were asked about before the changed file was shown:\n{term.text[-2000:]}"
    assert WALK_HEAD in term.text
    term.type("s")
    done = term.end(30)
    assert done.code == 1 and NOTHING in done.out and SEND_THEM not in done.out, done.out
    assert _kept(world) == []
    held = _setup(world)
    assert held["accepted_sha256"] != held["sha256"]
    assert _reason(_plan(world)) == "setup_unaccepted"


def test_a_yes_to_the_addresses_accepts_no_file_changed_since_the_question(worlds: Any, tmp_path: Path) -> None:
    """The file is edited while the question about addresses stands on the screen: the `y` is
    sent for the file the plan was made from, the server refuses it for the file that is there
    now, and the edit is accepted by nobody."""
    world = _world(worlds)
    plan = _held_back(world)
    term = _terminal(world, tmp_path, "approve", plan["name"])
    assert term.until(SEND_THEM, 120), term.text[-3000:]
    _file(world).write_text(_file(world).read_text(encoding="utf-8") + UNSEEN, encoding="utf-8")
    at = term.type("y")
    done = term.end(60)
    after = done.out[at:] if len(done.out) > at else done.out
    assert done.code == 1 and RUN_IT not in after, f"the run was offered on a file nobody was shown:\n{after}"
    assert "poisson.toml changed after this plan was made" in done.out, done.out
    assert _kept(world) == [], "rows were agreed for a file that changed under the question"
    held = _setup(world)
    assert held["accepted_sha256"] != held["sha256"], "the edited file was accepted with no walk"
    assert _reason(_plan(world)) == "setup_unaccepted"


def test_an_agreement_sent_with_a_files_digest_is_refused_once_the_file_changed(worlds: Any) -> None:
    """`PUT /systems/{system}/setup` with `setup_sha256`: an accept of that file and no other.
    It is refused, 409 `setup_changed`, when the file as it stands is another, and when the
    text sent is another; nothing is written, accepted or agreed. For the file as it stands it
    keeps the agreement."""
    world = _world(worlds)
    plan = _held_back(world)
    rows = plan["not_ready"]["hosts"]
    path = f"/systems/{world.sys}/setup"
    was = _setup(world)
    old, digest = was["text"], was["sha256"]
    world.api.put(path, {"text": old, "agreed_hosts": rows, "setup_sha256": "not-a-digest"}).must_be_error(400, "bad_request", "bad_value")
    world.api.put(path, {"text": old + UNSEEN, "agreed_hosts": rows, "setup_sha256": digest}).must_be_error(409, "refused", "setup_changed")
    assert _file(world).read_text(encoding="utf-8") == old and _kept(world) == []
    edited = old + UNSEEN
    _file(world).write_text(edited, encoding="utf-8")
    for text in (edited, old):
        world.api.put(path, {"text": text, "agreed_hosts": rows, "setup_sha256": digest}).must_be_error(409, "refused", "setup_changed")
    assert _file(world).read_text(encoding="utf-8") == edited, "a refused accept wrote the file"
    assert _kept(world) == []
    assert _setup(world)["accepted_sha256"] == digest != _setup(world)["sha256"]
    assert _reason(_plan(world)) == "setup_unaccepted"
    _file(world).write_text(old, encoding="utf-8")
    world.api.put(path, {"text": old, "agreed_hosts": rows, "setup_sha256": digest}).must_be(200)
    assert [(row["name"], row["env"]) for row in _kept(world)] == [(row["name"], row["env"]) for row in rows]
    assert _reason(_plan(world)) is None
