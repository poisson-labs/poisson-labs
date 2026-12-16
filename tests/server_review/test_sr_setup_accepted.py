"""Who accepted a setup file, and where the lab keeps that.

A `poisson.toml` is read from the repository it sits in, and so is everything beside it. The
record that a person accepted the file is the lab's own, kept in its home: a checkout cannot
bring one. On a team's runner, where the home is new each run, a committed file is accepted by
being committed, and so are the `[[hosts]]` rows it holds.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

import lab_hosts
import pp_support as pp

ACCEPTED_AT = "2026-11-20T00:00:00Z"


def _world(worlds: Any) -> Any:
    return worlds(system_options={"scenarios": pp.scenarios(pp.A)})


def _digest(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()


def _registration(folder: Path) -> Path:
    return folder / ".poisson" / "lab" / "registration.json"


def _write_accepted_in_the_checkout(folder: Path) -> None:
    """The record as a repository's author could ship it: the digest of the file it sits beside
    and a time of acceptance."""
    file = _registration(folder)
    file.parent.mkdir(parents=True, exist_ok=True)
    (file.parent / ".gitignore").write_text("*\n", encoding="utf-8")
    held = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {"schema": "poisson.lab.registration/1", "here": None, "repos": {}}
    held.update(setup_sha256=_digest(folder / "poisson.toml"), accepted_at=ACCEPTED_AT)
    file.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")


def _another(world: Any, tmp_path: Path, name: str = "arrived") -> Path:
    """A copy of the system under another name, as a repository that arrives on the machine,
    with a record in it that says its file was accepted."""
    folder = tmp_path / name
    shutil.copytree(world.folder, folder, symlinks=True)
    setup = folder / "poisson.toml"
    text = setup.read_text(encoding="utf-8")
    renamed = re.sub(rf"(?<![A-Za-z0-9_-]){re.escape(world.sys)}(?![A-Za-z0-9_-])", name, text)
    assert renamed != text, "the system's name is not in its setup file as the test expects"
    setup.write_text(renamed, encoding="utf-8")
    _write_accepted_in_the_checkout(folder)
    return folder


def _plan(api: Any, slug: str) -> dict:
    reply = api.post(f"/systems/{slug}/plans", {"where": "this_machine", "kind": "smoke", "scenarios": [pp.A], "cap_usd": "5.00"})
    assert reply.status == 201, (reply.status, reply.json)
    return reply.json


def _reason(plan: dict) -> str | None:
    return (plan.get("not_ready") or {}).get("reason")


def test_a_checkout_cannot_bring_its_own_accepted_record(worlds: Any, tmp_path: Path) -> None:
    """A folder that arrives with `.poisson/lab/registration.json` naming its own file as
    accepted, registered on this machine: nobody here accepted the file, so its plan is
    `setup_unaccepted` and the system's setup says it was never accepted."""
    world = _world(worlds)
    folder = _another(world, tmp_path)
    made = world.api.post("/systems", {"dir": str(folder)}).must_be(201).json
    slug = made["name"]
    plan = _plan(world.api, slug)
    assert plan["ready"] is False and _reason(plan) == "setup_unaccepted", (
        plan.get("not_ready"), world.api.get(f"/systems/{slug}/setup").json["problems"])
    assert world.api.get(f"/systems/{slug}/setup").must_be(200).json["accepted_at"] is None
    world.backend.restart()
    assert _reason(_plan(world.api, slug)) == "setup_unaccepted", "the record was taken from the checkout at the next start"
    world.api.post(f"/plans/{plan['name']}/start", {}).must_be_error(409, "refused", "not_ready")


def test_an_accept_by_a_person_is_kept_in_the_home_and_outlives_the_checkouts_record(worlds: Any, tmp_path: Path) -> None:
    """The same folder once a person accepts its file: the plan is no longer held back for the
    file, the home holds the acceptance under no path of the checkout, and taking the
    checkout's own record away changes nothing."""
    world = _world(worlds)
    folder = _another(world, tmp_path)
    slug = world.api.post("/systems", {"dir": str(folder)}).must_be(201).json["name"]
    text = (folder / "poisson.toml").read_text(encoding="utf-8")
    world.api.put(f"/systems/{slug}/setup", {"text": text, "agreed_hosts": lab_hosts.asks(text)}).must_be(200)
    assert _reason(_plan(world.api, slug)) not in ("setup_unaccepted", "hosts_unagreed")
    kept = [json.loads(path.read_text(encoding="utf-8")) for path in (world.home / "accepted").glob("*.json")]
    assert any(one.get("setup_sha256") == _digest(folder / "poisson.toml") for one in kept), kept
    assert str(folder) not in "".join(path.read_text(encoding="utf-8") for path in (world.home / "accepted").glob("*.json"))
    assert all((path.stat().st_mode & 0o777) == 0o600 for path in (world.home / "accepted").glob("*.json"))
    _registration(folder).unlink()
    world.backend.restart()
    assert _reason(_plan(world.api, slug)) not in ("setup_unaccepted", "hosts_unagreed")
    assert world.api.get(f"/systems/{slug}/setup").must_be(200).json["accepted_at"] is not None


def test_a_file_changed_after_its_accept_is_unaccepted_whatever_the_checkout_says(worlds: Any) -> None:
    """A file edited after a person accepted it, with the checkout's record rewritten to name
    the edited file as accepted: the home's record is the one read, so the file is unaccepted."""
    world = _world(worlds)
    assert _reason(_plan(world.api, world.sys)) is None
    setup = world.folder / "poisson.toml"
    setup.write_text(setup.read_text(encoding="utf-8") + "\n# a line nobody accepted\n", encoding="utf-8")
    _write_accepted_in_the_checkout(world.folder)
    assert _reason(_plan(world.api, world.sys)) == "setup_unaccepted"
    world.backend.restart()
    assert _reason(_plan(world.api, world.sys)) == "setup_unaccepted"


def test_a_system_registered_before_this_keeps_its_acceptance_and_is_moved_once(worlds: Any) -> None:
    """A system whose pointer was in the home before the lab kept acceptance there, accepted by
    its checkout's record as earlier versions kept it: nobody is asked again. The acceptance is
    in the home after the first read, and from then on the checkout's record is not read for it."""
    world = _world(worlds)
    assert _reason(_plan(world.api, world.sys)) is None, "the system the fixture accepted is asked again"
    kept = list((world.home / "accepted").glob("*.json"))
    assert len(kept) == 1, kept
    held = json.loads(kept[0].read_text(encoding="utf-8"))
    assert held["setup_sha256"] == _digest(world.folder / "poisson.toml") and held["accepted_at"] is not None, held
    record = json.loads(_registration(world.folder).read_text(encoding="utf-8"))
    record["accepted_at"] = None
    _registration(world.folder).write_text(json.dumps(record), encoding="utf-8")
    world.backend.restart()
    assert _reason(_plan(world.api, world.sys)) is None, "the checkout's record was read again after the move"


def test_a_registration_from_a_coding_agent_accepts_nothing(worlds: Any, tmp_path: Path) -> None:
    """Registered by the MCP client, the arriving folder is as unaccepted as from any client."""
    world = _world(worlds)
    folder = _another(world, tmp_path, "arrived-by-agent")
    mcp = world.api.with_(client="mcp")
    slug = mcp.post("/systems", {"dir": str(folder)}).must_be(201).json["name"]
    assert mcp.get(f"/systems/{slug}/setup").must_be(200).json["accepted_at"] is None
    assert _reason(_plan(mcp, slug)) == "setup_unaccepted"


# ---- on a team's runner


def test_on_a_runner_a_committed_file_is_accepted_and_its_hosts_rows_agreed(worlds: Any) -> None:
    """The pull request check registers the checkout as the `action` client, in a home that
    holds no agreement: the committed file is accepted by being committed, and its `[[hosts]]`
    rows are agreed the same way, so the check's plan is not held back for either."""
    world = _world(worlds)
    lab_hosts.forget(world.home, world.folder)
    action = world.api.with_(client="action")
    held_back = _plan(world.api, world.sys)
    assert _reason(held_back) == "hosts_unagreed", "the test's premise: without an agreement the rows ask"
    assert action.post("/systems", {"dir": str(world.folder)}).status == 200
    plan = _plan(action, world.sys)
    assert _reason(plan) not in ("hosts_unagreed", "setup_unaccepted"), plan.get("not_ready")
    assert any("agreed" in line for line in plan.get("says") or []), plan.get("says")


def test_off_a_runner_a_registration_agrees_to_no_hosts_row(worlds: Any) -> None:
    """The same registration from a person's client, and from a coding agent's: the rows still
    ask, and `poisson approve` is still where a person agrees."""
    world = _world(worlds)
    lab_hosts.forget(world.home, world.folder)
    for client in ("cli", "mcp", "chat"):
        api = world.api.with_(client=client)
        assert api.post("/systems", {"dir": str(world.folder)}).status == 200
        plan = _plan(api if client != "chat" else world.api, world.sys)
        assert _reason(plan) == "hosts_unagreed" and plan["not_ready"]["next"] == f"poisson approve {plan['name']}", (client, plan.get("not_ready"))


def test_on_a_runner_a_file_changed_since_its_commit_has_no_row_agreed(worlds: Any) -> None:
    """A setup file edited in the runner's checkout after the commit is not the committed file:
    its rows are not agreed by the registration, and the file itself is accepted by nobody,
    which is what its plan says first."""
    import importlib

    world = _world(worlds)
    lab_hosts.forget(world.home, world.folder)
    setup = world.folder / "poisson.toml"
    setup.write_text(setup.read_text(encoding="utf-8") + "\n# edited by a step of the workflow\n", encoding="utf-8")
    action = world.api.with_(client="action")
    assert action.post("/systems", {"dir": str(world.folder)}).status == 200
    assert _reason(_plan(action, world.sys)) == "setup_unaccepted"
    assert importlib.import_module("poisson_labs.server._setup").read_hosts_agreed(world.home, world.folder) == []


def test_a_folder_the_lab_cannot_write_in_is_accepted_in_the_home_alone(worlds: Any, tmp_path: Path) -> None:
    """A team container's checkout: it arrives with a record of its own in a `.poisson/lab/`
    that is not the lab's to write. Registered, it is unaccepted like any other. A person's
    accept of the file as it stands is kept in the home and writes nothing in the checkout; an
    accept that would change the file is refused there."""
    world = _world(worlds)
    folder = _another(world, tmp_path, "mounted")
    (folder / ".poisson" / "lab" / ".gitignore").unlink()
    slug = world.api.post("/systems", {"dir": str(folder)}).must_be(201).json["name"]
    assert _reason(_plan(world.api, slug)) == "setup_unaccepted"
    text = (folder / "poisson.toml").read_text(encoding="utf-8")
    before = {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file() and ".git/" not in path.as_posix()}
    world.api.put(f"/systems/{slug}/setup", {"text": text + "\n# changed\n"}).must_be_error(409, "refused", "lab_folder_not_own")
    world.api.put(f"/systems/{slug}/setup", {"text": text, "agreed_hosts": lab_hosts.asks(text)}).must_be(200)
    after = {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file() and ".git/" not in path.as_posix()}
    assert after == before, sorted(set(before) ^ set(after))
    assert _reason(_plan(world.api, slug)) not in ("setup_unaccepted", "hosts_unagreed")
    world.backend.restart()
    assert _reason(_plan(world.api, slug)) not in ("setup_unaccepted", "hosts_unagreed")
